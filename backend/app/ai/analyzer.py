"""transcript -> CallAnalysis: Bedrock + deterministic rules + post-validation + fallback
(CLAUDE.md §5A.3–§5A.5)."""

import logging
import re
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol

from pydantic import BaseModel, Field, ValidationError

from app.ai.bedrock_client import (
    BadModelOutput,
    BedrockSettings,
    ConverseClient,
    GuardrailBlocked,
    invoke_tool,
)
from app.ai.card_examples import load_catalog, render_card_examples
from app.ai.prompts import PROMPT_VERSION
from app.domain.asr_quality import MOSTLY_UNCLEAR, clear_elder_text, is_unclear, unclear_ratio
from app.domain.models import (
    CallAnalysis,
    Mood,
    RiskLevel,
    TranscriptTurn,
    TwoQ,
    compose_thai,
    max_risk,
)
from app.domain.red_flags import RuleResult, check_transcript
from app.domain.voice_words import fix_endings
from app.metrics import count

log = logging.getLogger("larntorha.ai")

FAMILY_BANNED = ("2q", "9q", "ซึมเศร้า", "คะแนน")
# Guessing about health (CLAUDE.md §5A.3 rule 2, §00.2): the family summary reports what was said,
# never a cause or a disease.
FAMILY_GUESS = ("เป็นโรค", "น่าจะเป็น", "อาจเป็น", "อาจจะเป็น", "วินิจฉัย", "สาเหตุ", "เพราะความดัน")
# Drug names that must never appear in the family summary (§00.2: no medicine names at all,
# the elder's own scheduled medicines included; the summary says "ยา" or "ยาตามตาราง").
COMMON_DRUGS = (
    "พารา",
    "พาราเซตามอล",
    "แอสไพริน",
    "ไอบูโพรเฟน",
    "ยาแก้ปวด",
    "ยานอนหลับ",
    "ยาแก้อักเสบ",
    "ยาปฏิชีวนะ",
    "ยาฆ่าเชื้อ",
    "อินซูลิน",
    "เมตฟอร์มิน",
    "เมทฟอร์มิน",
    "ยาลดความดัน",
    "อัมโลดิปีน",
    "แอมโลดิปีน",
    "ลอซาร์แทน",
    "เอนาลาพริล",
    "ซิมวาสแตติน",
    "อะทอร์วาสแตติน",
    "กลิพิไซด์",
    "วาร์ฟาริน",
    "โคลพิโดเกรล",
    "ไดอะซีแพม",
    "โอเมพราโซล",
    "ยาลดน้ำตาล",
    "ยาขับปัสสาวะ",
)
# A dose ("2 เม็ด", "500 มก.") is never for the family summary either.
DOSE = re.compile(r"\d+\s*(เม็ด|มก|มิลลิกรัม|mg|ซีซี|cc|หน่วย|ช้อน)|(หนึ่ง|สอง|สาม|ครึ่ง)\s*เม็ด", re.I)
DRUG_WORD = re.compile(r"[A-Za-z]{2,}\w*(ine|pril|artan|statin|zole|pam|fen|mol|cin)\b", re.I)
SAID_TAKEN = re.compile(r"(?<!ไม่ได้)(?<!ยังไม่)(?<!ไม่)กินยา\S{0,8}(แล้ว|เรียบร้อย|ครบ)")


@dataclass
class AnalysisContext:
    name: str
    age: int
    medications: list[str]
    recent_topics: list[str]
    consent_2q: bool
    # Last 7 calls, one short line each (date, topics, mood, medicine): to notice what changed.
    history: list[str] = field(default_factory=list)
    # The family's question for today (already checked: no medicine, money or OTP).
    family_question: str | None = None
    # The voice the family picked: "male" (ผม/ครับ, default) or "female" (หนู/ค่ะ/คะ).
    gender: str = "male"


@dataclass
class AnalysisOutcome:
    analysis: CallAnalysis
    warnings: list[str] = field(default_factory=list)


class Analyzer(Protocol):
    def analyze(self, turns: Sequence[TranscriptTurn], ctx: AnalysisContext) -> AnalysisOutcome: ...


class AiOutput(BaseModel):
    """What the model must return (validated with Pydantic, CLAUDE.md §5A.3)."""

    summary_family: str = Field(min_length=1, max_length=300)
    summary_osm: str = Field(min_length=1, max_length=500)
    topics: list[str] = Field(max_length=5)
    med_taken: bool | None
    risk_level: RiskLevel
    risk_reasons: list[str] = Field(max_length=3)
    evidence: list[str] = Field(max_length=3)
    urgent_reason: str | None
    two_q: TwoQ
    mood: Mood
    transcript_quality: str
    self_harm: bool = False
    good_moment: str | None = Field(default=None, max_length=150)
    change_note: str | None = Field(default=None, max_length=150)
    change_suggests_yellow: bool = False
    family_answer: str | None = Field(default=None, max_length=200)


# ---------------------------------------------------------------- helpers shared with fake.py


# Technical words about speech recognition never reach the อสม. (5 Dec review): "(asr/การฟัง
# มีปัญหาบางคำ)" is dropped; the plain-language note about unclear lines is added separately.
_TECH = re.compile(
    r"\s*[(\[][^()\[\]]*?(?<![A-Za-z])(?:asr|stt|transcri\w*|confidence)(?![A-Za-z])[^()\[\]]*[)\]]",
    re.I,
)
_TECH_WORD = re.compile(r"(?<![A-Za-z])(?:asr|stt)(?![A-Za-z])\s*/?\s*", re.I)


_TWO_Q_NORMAL = re.compile(r"2Q[^·.]{0,20}?(ปกติ|ผลลบ|ไม่พบ|ตอบไม่ทั้ง|ไม่มีทั้ง)")
TWO_Q_RECHECK = "ผล 2Q ในสายนี้ไม่ชัด ควรถามซ้ำ"


def plain_words(text: str) -> str:
    return _TECH_WORD.sub("", _TECH.sub("", text)).strip()


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", text)


def render_user_text(turns: Sequence[TranscriptTurn], ctx: AnalysisContext) -> str:
    """Only nickname, age, medicine names, recent topics and 2Q consent (no phone/ids/family)."""
    labels = {"ai": "AI", "elder": "ผู้สูงอายุ", "other": "คนอื่น"}
    # 4 Dec: misheard lines are marked, so the model never uses them as evidence for yellow.
    lines = [f"{UNCLEAR_LABEL if is_unclear(t) else labels[t.speaker]}: {t.text}" for t in turns]
    meds = ", ".join(ctx.medications) or "ไม่มี"
    topics = ", ".join(ctx.recent_topics) or "ไม่มี"
    consent = "ยินยอม" if ctx.consent_2q else "ไม่ยินยอม (ต้องตอบ two_q = not_asked)"
    history = "\n".join(f"  - {h}" for h in ctx.history[:7]) or "  - ไม่มี"
    question = ctx.family_question or "ไม่มี"
    voice = "ผู้หญิง (ลงท้าย ค่ะ/คะ)" if ctx.gender == "female" else "ผู้ชาย (ลงท้าย ครับ)"
    return (
        "บริบทของผู้สูงอายุ:\n"
        f"- ชื่อเรียก: {ctx.name}\n- อายุ: {ctx.age} ปี\n"
        f"- ยาตามตาราง: {meds}\n- เรื่องที่คุยใน 3 สายล่าสุด: {topics}\n"
        f"- การคัดกรอง 2Q: {consent}\n"
        f"- 7 สายก่อนหน้า (ใหม่ไปเก่า):\n{history}\n"
        f"- จำนวนสายก่อนหน้าที่เข้าเกณฑ์ในบริบทนี้: {len(ctx.history[:7])}\n"
        f"- เรื่องที่ลูกหลานฝากถามวันนี้: {question}\n"
        f"- เสียงน้องหลาน: {voice}\n\n"
        "<transcript>\n" + "\n".join(lines) + "\n</transcript>\n\n"
        "บันทึกผลด้วยเครื่องมือ record_call_analysis"
    )


UNCLEAR_LABEL = "ผู้สูงอายุ (ถอดเสียงไม่ชัด)"
# 4 Dec: what the family and the อสม. read when misheard lines changed nothing (not yellow).
NOTE_SOME_UNCLEAR = "บางช่วงฟังไม่ชัด"


def note_mostly_unclear(name: str) -> str:
    return f"วันนี้สัญญาณไม่ชัด แนะนำโทรหา{name}สักครั้ง"


def transcript_is_poor(turns: Sequence[TranscriptTurn]) -> bool:
    """More than half of the elder's lines were misheard (asr_quality). Not a sign of trouble:
    it only adds a line to the card (4 Dec)."""
    ratio = unclear_ratio(turns)
    return ratio is not None and ratio > MOSTLY_UNCLEAR


def family_template(ctx: AnalysisContext, risk: RiskLevel) -> str:
    if risk == "green":
        return f"วันนี้ได้คุยกับ{ctx.name}แล้ว ไม่พบสัญญาณผิดปกติในสายนี้"
    return f"วันนี้ได้คุยกับ{ctx.name}แล้ว มีบางเรื่องที่ควรติดตาม อสม. ในพื้นที่จะช่วยดู"


def family_text_is_safe(text: str, ctx: AnalysisContext, med_taken: bool | None = None) -> bool:
    """No screening words, no medicine names or doses (scheduled ones included), no guessing."""
    text = compose_thai(text)  # "ำ" written either way still matches the word lists
    low = text.lower()
    if any(b in low for b in FAMILY_BANNED + FAMILY_GUESS):
        return False
    names = [m.strip() for m in ctx.medications if len(m.strip()) >= 3 and m.strip() != "ยา"]
    if any(d in text for d in (*COMMON_DRUGS, *names)):
        return False
    if DOSE.search(text) or DRUG_WORD.search(text):
        return False
    # "took the medicine" only when the call says so (med_taken is the model's own reading).
    return med_taken is True or not SAID_TAKEN.search(text)


def keep_real_evidence(evidence: Sequence[str], turns: Sequence[TranscriptTurn]) -> list[str]:
    whole = _squash("".join(t.text for t in turns))
    return [e[:80] for e in evidence if e.strip() and _squash(e) in whole][:3]


def clear_evidence(evidence: Sequence[str], turns: Sequence[TranscriptTurn]) -> list[str]:
    """Evidence the elder said clearly (4 Dec): a quote from an elder line that was not
    misheard. Only this can make a call yellow."""
    clear = clear_elder_text(turns)
    return [e[:80] for e in evidence if len(_squash(e)) >= 2 and _squash(e) in clear][:3]


def fallback(
    ctx: AnalysisContext,
    rules: RuleResult,
    poor: bool,
    reason: str,
    latency_ms: int,
    model: str | None,
) -> CallAnalysis:
    log.warning("bedrock_fallback reason=%s", reason)
    count("bedrock_fallback", reason=reason)  # CloudWatch metric + alarm (§5A.5)
    flags = ", ".join(f for f in rules.flags if not f.startswith(("negated:", "unclear:")))
    risk = max_risk(rules.risk, "yellow")
    reasons = [rules.urgent_term] if rules.urgent_term else []
    reasons.append("สรุปอัตโนมัติไม่สำเร็จ — ต้องให้คนตรวจสอบ")
    return CallAnalysis(
        summary_family=f"วันนี้คุยกับ{ctx.name}แล้ว ระบบสรุปอัตโนมัติไม่สำเร็จ อสม. จะช่วยตรวจสอบ",
        summary_osm="สรุปอัตโนมัติล้มเหลว — โปรดโทรตรวจสอบ" + (f" (กฎพบ: {flags})" if flags else ""),
        topics=[],
        med_taken=None,
        risk_level=risk,
        risk_reasons=reasons[:3],
        evidence=[],
        urgent_reason=rules.urgent_term if risk == "red" else None,
        two_q="not_asked",
        mood="unclear",
        transcript_quality="poor" if poor else "good",
        ai_status="fallback",
        rule_flags=rules.flags,
        self_harm=rules.self_harm,
        model_id=model,
        prompt_version=PROMPT_VERSION,
        latency_ms=latency_ms,
    )


def merge(
    out: AiOutput,
    turns: Sequence[TranscriptTurn],
    ctx: AnalysisContext,
    rules: RuleResult,
    poor: bool,
    model_id: str | None,
    latency_ms: int,
) -> AnalysisOutcome:
    """Post-validation + rule merge. Rules may raise the level, never lower it. The model's
    yellow stands only on a clear quote from the elder (4 Dec); red is never lowered."""
    warnings: list[str] = []
    # 4 Dec (มายมิ้น): green by default. Misheard or missing = "unknown", never yellow by itself.
    # Yellow from the model needs a quote the elder said clearly; without one the call is green
    # with "บางช่วงฟังไม่ชัด". Red is never changed (rules or model, clear or not).
    poor = poor or out.transcript_quality == "poor"
    ai_risk = out.risk_level
    reasons = [r for r in out.risk_reasons if r.strip()]
    unverified = False
    if ai_risk == "yellow" and not clear_evidence(out.evidence, turns):
        ai_risk, unverified = "green", True
        reasons = []
        warnings.append("yellow_without_clear_evidence")
    risk = max_risk(ai_risk, rules.risk)
    if risk == "yellow" and not reasons:  # the rules found it in a clear line: their words
        reasons = [f for f in rules.flags if not f.startswith(("negated:", "unclear:"))][:3]

    if rules.urgent_term and rules.risk == "red" and out.risk_level != "red":
        reasons.insert(0, rules.urgent_term)
    if risk == "green":
        reasons = []
    ratio = unclear_ratio(turns)
    listen_note = None
    if risk != "red" and poor:
        listen_note = note_mostly_unclear(ctx.name)
    elif risk != "red" and unverified:
        listen_note = NOTE_SOME_UNCLEAR

    urgent = out.urgent_reason if risk == "red" else None
    if risk == "red" and not urgent:
        urgent = rules.urgent_term or (reasons[0] if reasons else None)

    two_q = out.two_q
    osm_extra: str | None = None
    if not ctx.consent_2q and two_q != "not_asked":
        two_q = "not_asked"
        warnings.append("ignored_2q_without_consent")
    elif two_q == "positive" and _TWO_Q_NORMAL.search(out.summary_osm):
        # 5 Dec review: "2Q ตอบปกติดีทั้งสองข้อ" with two_q = positive opened a 9Q task. The
        # result contradicts itself: record no result and ask a person to ask again.
        two_q = "not_asked"
        osm_extra = TWO_Q_RECHECK
        warnings.append("two_q_contradicts_summary")

    # The family's texts speak in น้องหลาน's voice: endings follow the voice they picked (2 Dec).
    family = fix_endings(out.summary_family, ctx.gender)
    if family != out.summary_family:
        warnings.append("family_endings_fixed")  # the prompt missed the voice (eval counts it)
    if unverified and risk == "green":
        # The summary was written for a yellow call that rested on misheard words.
        family = family_template(ctx, risk)
    if not family_text_is_safe(family, ctx, out.med_taken):
        family = family_template(ctx, risk)
        warnings.append("family_summary_replaced")

    good = fix_endings(out.good_moment.strip(), ctx.gender) if out.good_moment else None
    if good and not family_text_is_safe(good, ctx, out.med_taken):
        good = None
        warnings.append("good_moment_dropped")
    answer = (
        fix_endings(out.family_answer.strip(), ctx.gender)
        if out.family_answer and ctx.family_question
        else None
    )
    if answer and not family_text_is_safe(answer, ctx, out.med_taken):
        answer = None
        warnings.append("family_answer_dropped")
    note = out.change_note.strip() if out.change_note and ctx.history else None

    osm = plain_words(out.summary_osm) or out.summary_osm
    if osm_extra:
        osm = f"{osm} · {osm_extra}"
    analysis = CallAnalysis(
        summary_family=family,
        summary_osm=(f"{osm} · {listen_note}" if listen_note else osm)[:500],
        topics=[t[:30] for t in out.topics][:5],
        med_taken=out.med_taken,
        risk_level=risk,
        risk_reasons=reasons[:3],
        evidence=(
            keep_real_evidence(out.evidence, turns)
            if risk == "red"
            else clear_evidence(out.evidence, turns)
        ),
        urgent_reason=urgent,
        two_q=two_q,
        mood=out.mood,
        transcript_quality="poor" if poor else "good",
        unclear_pct=None if ratio is None else round(ratio * 100),
        listen_note=listen_note,
        ai_status="ok",
        rule_flags=rules.flags,
        self_harm=out.self_harm or rules.self_harm,
        good_moment=good if risk == "green" else None,
        change_note=note,
        change_suggests_yellow=bool(note) and out.change_suggests_yellow,
        family_question=ctx.family_question,
        family_answer=answer,
        model_id=model_id,
        prompt_version=PROMPT_VERSION,
        latency_ms=latency_ms,
    )
    return AnalysisOutcome(analysis, warnings)


# ---------------------------------------------------------------- Bedrock analyzer


class BedrockAnalyzer:
    def __init__(self, client: ConverseClient, settings: BedrockSettings) -> None:
        load_catalog()  # fail startup if the reviewed examples were not packaged completely
        self.client = client
        self.settings = settings

    def analyze(self, turns: Sequence[TranscriptTurn], ctx: AnalysisContext) -> AnalysisOutcome:
        rules = check_transcript(turns)
        poor = transcript_is_poor(turns)
        user_text = render_user_text(turns, ctx)
        examples_text = render_card_examples(
            turns, consent_2q=ctx.consent_2q, prior_calls=len(ctx.history[:7])
        )
        model = self.settings.model_id
        t0 = time.monotonic()

        def ms() -> int:
            return int((time.monotonic() - t0) * 1000)

        out: AiOutput | None = None
        for attempt in range(2):  # schema failure → retry once (§5A.3)
            try:
                raw = invoke_tool(
                    self.client, self.settings, user_text, examples_text=examples_text
                )
                out = AiOutput.model_validate(raw)
                break
            except GuardrailBlocked:
                return AnalysisOutcome(
                    fallback(ctx, rules, poor, "guardrail", ms(), model), ["guardrail_intervened"]
                )
            except (ValidationError, BadModelOutput) as e:
                log.warning("bedrock schema invalid attempt=%d: %s", attempt + 1, type(e).__name__)
            except Exception as e:  # timeout, throttling after retries, auth, network
                log.warning("bedrock call failed: %s", type(e).__name__)
                return AnalysisOutcome(
                    fallback(ctx, rules, poor, type(e).__name__, ms(), model), ["bedrock_error"]
                )
        if out is None:
            return AnalysisOutcome(
                fallback(ctx, rules, poor, "schema", ms(), model), ["bedrock_schema_invalid"]
            )
        return merge(out, turns, ctx, rules, poor, model, ms())
