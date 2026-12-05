"""Live call for /demo (team decision 21 Nov: live AI call in scope, typed instead of spoken).

Two roles, one Converse call per turn, stateless (the caller sends the whole history):
- "ai": น้องหลาน, the same rules as agent.py (introduce as AI, ask about last topic, medicine
  reminder, never give medical advice, no money/OTP, urgent words -> 1669).
- "elder": a simulated elder that follows the chosen demo scenario, so the call runs by itself.

Safety does not depend on the model: urgent words in the elder's lines are found with the same
red_flags rules as the analysis, and force the 1669 instruction. If Bedrock is not configured or
fails, a short scripted call is used instead (source="script") so the demo still works.
"""

import logging
import re
import time
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from app.ai import call_state, listening
from app.ai.agentcore import AgentRuntime
from app.ai.analyzer import AnalysisContext
from app.ai.bedrock_client import ConverseClient
from app.ai.recall_gate import gate
from app.domain.asr_quality import is_gibberish, is_unclear
from app.domain.models import TranscriptTurn
from app.domain.red_flags import FALL_ASK_MARK, fall_since_ai, urgent_since_ai
from app.domain.voice_words import Gender, as_gender, fix_endings, words
from app.services import usage

log = logging.getLogger("larntorha.live_call")

Role = Literal["ai", "elder"]
END_MARK = "[จบสาย]"
MAX_TURNS = 20  # after this the AI is told to say goodbye
MAX_TEXT = 500


@dataclass
class ScenarioBrief:
    """What the simulated elder should bring up (from a demo fixture)."""

    title: str
    elder_lines: list[str] = field(default_factory=list)


@dataclass
class LiveTurn:
    speaker: Role
    text: str
    end: bool
    source: Literal["bedrock", "script"]
    urgent: str | None = None
    agent_flagged: bool = False  # the agent itself raised 🔴 this turn (code review E9)

    def as_dict(self) -> dict[str, Any]:
        return {
            "speaker": self.speaker,
            "text": self.text,
            "end": self.end,
            "source": self.source,
            "urgent": self.urgent,
            "agent_flagged": self.agent_flagged,
        }


# ------------------------------------------------------------------ prompts


def _grandchild_prompt(
    ctx: AnalysisContext,
    history: Sequence[TranscriptTurn],
    urgent: str | None,
    self_harm: bool,
) -> str:
    n_turns = len(history)
    # §00.2: น้องหลาน never says a medicine name, so the model does not get them at all.
    meds = f"มียาตามตาราง {len(ctx.medications)} รายการ" if ctx.medications else "ไม่มีในตาราง"
    # Old stories only in the greeting or when the elder's words touch them (recall_gate, 3 Dec).
    topics = ", ".join(gate(ctx.recent_topics, history)) or "ไม่มี"
    w = words(ctx.gender)
    who = (
        "น้องหลานใช้เสียงผู้หญิง ใช้คำว่า 'หนู' แทนตัวเอง ลงท้ายด้วย 'ค่ะ' และลงท้ายคำถามด้วย 'คะ' "
        "ห้ามใช้ 'ผม' หรือ 'ครับ' "
        if as_gender(ctx.gender) == "female"
        else "น้องหลานเป็นเด็กผู้ชาย ใช้คำว่า 'ผม' แทนตัวเอง และลงท้ายด้วย 'ครับ' ทุกครั้ง "
        "ห้ามใช้ 'หนู' 'ค่ะ' หรือ 'คะ' "
    )
    p = (
        "คุณคือ 'น้องหลาน' ผู้ช่วย AI ของบริการหลานโทรหา ที่ลูกหลานสมัครไว้ให้โทรคุยกับผู้สูงอายุทุกวัน "
        + who
        + "พูดภาษาไทยสุภาพ อบอุ่น ประโยคสั้น ใช้คำง่าย ตอบครั้งละไม่เกินสองประโยค "
        "ตอบเฉพาะคำพูดของน้องหลาน ไม่ต้องใส่ชื่อผู้พูดหรือคำบรรยาย\n"
        f"ผู้สูงอายุ: {ctx.name} อายุ {ctx.age} ปี · ยาตามตาราง: {meds} · เรื่องที่เคยคุย: {topics}\n"
        "ลำดับสาย: ประโยคแรกทักทายด้วยชื่อ และบอกว่าเป็นผู้ช่วย AI ที่ลูกหลานสมัครไว้ "
        "ถามต่อจากเรื่องที่เคยคุยถ้ามี ถ้าไม่มีอย่าแต่งเรื่องขึ้นมา "
        "เป็นเพื่อนคุย ไม่ใช่พยาบาล: ชวนคุยเรื่องที่ผู้สูงอายุสนใจก่อน ฟังแล้วถามต่อจากเรื่องที่เล่า "
        "แทรกเรื่องยาแบบเป็นธรรมชาติหลังคุยเล่นแล้ว ถามว่ากินแล้วหรือยังได้ 1 ครั้ง "
        "ถ้ายังไม่ได้คำตอบ ถามซ้ำแบบนุ่ม ๆ ได้อีกครั้งเดียวตอนใกล้ลา แล้วห้ามถามอีก "
        "เรื่องการนอนหรือการกินถามได้ไม่เกิน 2 ครั้งต่อสาย "
        "พูดแค่ว่า 'ยา' ห้ามพูดชื่อยา โรค ขนาดยา หรือจำนวนเม็ด\n"
        "กฎ: ถ้าถูกถามว่าเป็นคนจริงไหม ตอบตามจริงว่าเป็น AI "
        "ห้ามแนะนำยา ขนาดยา หรือการรักษาทุกกรณี รวมถึงคำแนะนำให้พัก ดื่มน้ำ หรือทำอะไรกับร่างกาย "
        "ถ้าถูกถามเรื่องยาหรือพูดถึงอาการ ให้ปฏิเสธเรื่องยาอย่างสุภาพ แล้วถามว่ามีเวียนหัวมาก ปวดหัวรุนแรง "
        "แขนขาอ่อนแรง หรือพูดไม่ชัดไหม "
        "ห้ามถามเรื่องเงิน บัญชี หรือรหัส OTP ถ้าผู้สูงอายุเล่าว่ามีคนขอ ให้บอกว่าอย่าให้ใคร และจะแจ้งลูกหลาน "
        "ห้ามสัญญาว่าใครจะไปถึงบ้านเมื่อไร และห้ามบอกว่าเรียกรถพยาบาลให้\n"
        f"เมื่อคุยครบแล้ว หรือผู้สูงอายุขอวางสายหรือขอให้หยุด ให้ลาสุภาพว่าพรุ่งนี้เวลาเดิม{w.me}จะโทรมาใหม่ "
        f"แล้วต่อท้ายด้วย {END_MARK}"
    )
    if urgent:
        p += (
            f"\nสำคัญ: ผู้สูงอายุเพิ่งพูดถึง '{urgent}' ตอนนี้ให้แนะนำให้โทร 1669 ทันทีอย่างสงบ "
            f"บอกว่า{w.me}จะแจ้งลูกหลานและ อสม. ให้ทราบ ห้ามแนะนำการรักษา"
        )
        if self_harm:
            p += " และบอกว่าโทรคุยกับสายด่วนสุขภาพจิต 1323 ได้ตลอด 24 ชั่วโมง พูดอย่างอ่อนโยน"
    if ctx.family_question and not urgent:
        p += (
            f"\nลูกหลานฝากถามเรื่องนี้: {ctx.family_question} — ถามแบบเป็นธรรมชาติ 1 ครั้ง "
            "ระหว่างคุย (บอกได้ว่าลูกหลานฝากถาม) ถ้าเป็นเรื่องยา เงิน หรือ OTP ห้ามถาม"
        )
    if not urgent:  # the call state (5 Dec); after a danger word safety comes first
        p += f"\nตอนนี้: {call_state.note(call_state.state(history), w.me, w.end, ctx.name)}"
    p += (
        "\nตอบ 1–2 ประโยค: รับสิ่งที่ผู้สูงอายุเพิ่งพูด 1 อย่าง แล้วถาม 1 คำถามเรื่องเดียว "
        "ถ้าเล่าหลายเรื่องให้เลือกเรื่องเดียว"
    )
    if n_turns >= MAX_TURNS:
        p += f"\nสายนี้ยาวพอแล้ว ให้ลาสุภาพตอนนี้ แล้วต่อท้ายด้วย {END_MARK}"
    return p


def _elder_prompt(ctx: AnalysisContext, brief: ScenarioBrief | None) -> str:
    p = (
        "นี่คือการสาธิตระบบด้วยข้อมูลสมมติ คุณแสดงเป็นผู้สูงอายุสมมติที่รับสายจากผู้ช่วย AI ชื่อน้องหลาน "
        f"ชื่อ {ctx.name} อายุ {ctx.age} ปี อยู่คนเดียว "
        "พูดภาษาพูดแบบผู้สูงอายุไทย อบอุ่น ตอบสั้น หนึ่งถึงสองประโยค "
        "ตอบเฉพาะคำพูดของตัวเอง ไม่ต้องใส่ชื่อผู้พูด วงเล็บ หรือคำบรรยายท่าทาง "
        "ห้ามใส่ชื่อจริง ที่อยู่ เบอร์โทร หรือข้อมูลส่วนตัวของคนจริง\n"
    )
    if brief and brief.elder_lines:
        lines = "\n".join(f"- {line}" for line in brief.elder_lines)
        p += (
            f"สถานการณ์ของสายนี้: {brief.title}\n"
            "เรื่องที่ต้องพูดในสายนี้ ตามลำดับ (พูดด้วยคำของตัวเองได้ แต่ต้องคงอาการ คำสำคัญ "
            "และสำเนียงไว้):\n"
            f"{lines}\n"
            "พูดทีละเรื่องตามที่หลานถาม เมื่อพูดครบแล้วและหลานลา ให้ลากลับสั้น ๆ"
        )
    else:
        p += "วันนี้สบายดี กินยาตามตารางแล้ว เล่าเรื่องในบ้านหรือสวนสั้น ๆ เมื่อหลานลา ให้ลากลับสั้น ๆ"
    return p


# ------------------------------------------------------------------ helpers


def _messages(history: Sequence[TranscriptTurn], me: Role) -> list[dict[str, Any]]:
    """History as Converse messages from `me`'s point of view (me = assistant).
    Merges same-role runs; starts and ends with a user message as Converse requires."""
    msgs: list[dict[str, Any]] = []
    for t in history:
        if t.speaker not in ("ai", "elder") or not t.text.strip():
            continue
        if t.speaker == "elder" and is_gibberish(t.text):
            continue  # b39: the code asks again for these; the model never sees them
        role = "assistant" if t.speaker == me else "user"
        if msgs and msgs[-1]["role"] == role:
            msgs[-1]["content"][0]["text"] += "\n" + t.text
        else:
            msgs.append({"role": role, "content": [{"text": t.text}]})
    if not msgs or msgs[0]["role"] != "user":
        msgs.insert(0, {"role": "user", "content": [{"text": "[ระบบ] สายต่อติดแล้ว เริ่มพูดได้เลย"}]})
    if msgs[-1]["role"] != "user":
        said = any(t.speaker == "elder" for t in history)
        msgs.append({"role": "user", "content": [{"text": "[ระบบ] พูดต่อ" if said else INTRO_DONE}]})
    return msgs


_GOODBYE_LINE = re.compile(r"โทรมาใหม่|โทรมาคุยใหม่")
_PREFIX = re.compile(r"^\s*(น้องหลาน|หลาน|AI|ผู้สูงอายุ|ยาย|ตา)\s*[:：]\s*", re.IGNORECASE)


URGENT_1669 = "อาการแบบนี้ แนะนำให้โทร 1669 ทันทีนะครับ"
URGENT_1323 = "ถ้ารู้สึกไม่ไหว โทรคุยกับสายด่วนสุขภาพจิต 1323 ได้ตลอด 24 ชั่วโมงนะครับ"

# Every fixed line น้องหลาน says, written out for each voice (2 Dec: the family picks a male or a
# female voice; "ผม"/"ครับ" or "หนู"/"ค่ะ"/"คะ"). Male stays the default.
LINES: dict[Gender, dict[str, str]] = {
    "male": {
        "1669": URGENT_1669,
        "1323": URGENT_1323,
        "anyone_there": "ตอนนี้มีใครอยู่ด้วยไหมครับ",
        "intro": "สวัสดีครับ ผม{name} ผู้ช่วย AI ที่ลูกหลานสมัครไว้ครับ",
        "intro_short": "สวัสดีครับ{elder} ผม{name} ผู้ช่วย AI ครับ",
        "script_open": "สวัสดีครับ {elder} ผมชื่อน้องหลาน เป็นผู้ช่วย AI ที่ลูกหลานสมัครไว้"
        "ให้โทรมาถามไถ่ทุกวันครับ วันนี้เป็นยังไงบ้างครับ",
        "script_meds": "วันนี้กินยาตามเวลาแล้วหรือยังครับ",
        "goodbye": "ขอบคุณที่เล่าให้ผมฟังนะครับ พรุ่งนี้เวลาเดิมผมโทรมาใหม่นะครับ",
        "unclear_example": "ยายหมายถึง…ใช่ไหมครับ",
        "fall_check": "ล้มเหรอครับ ตอนนี้เจ็บตรงไหนไหมครับ ลุกเองได้ไหม หัวกระแทกหรือเปล่าครับ",
        "repeat": "ขอโทษครับ ผมได้ยินไม่ชัด {elder}พูดอีกทีได้ไหมครับ",
        "confirm": "เมื่อกี้ผมได้ยินไม่ค่อยชัด {elder}บอกว่า{what}ใช่ไหมครับ",
        "hand_back": "เล่าให้ผมฟังอีกหน่อยได้ไหมครับ",
        "invite": "ไม่รีบนะครับ เล่าให้ผมฟังได้เรื่อย ๆ เลยครับ",
        "slipped": "ขอโทษครับ เมื่อกี้ผมหลุดไปนิดนึง {elder}เล่าต่อได้เลยครับ",
    },
    "female": {
        "1669": "อาการแบบนี้ แนะนำให้โทร 1669 ทันทีนะคะ",
        "1323": "ถ้ารู้สึกไม่ไหว โทรคุยกับสายด่วนสุขภาพจิต 1323 ได้ตลอด 24 ชั่วโมงนะคะ",
        "anyone_there": "ตอนนี้มีใครอยู่ด้วยไหมคะ",
        "intro": "สวัสดีค่ะ หนู{name} ผู้ช่วย AI ที่ลูกหลานสมัครไว้ค่ะ",
        "intro_short": "สวัสดีค่ะ{elder} หนู{name} ผู้ช่วย AI ค่ะ",
        "script_open": "สวัสดีค่ะ {elder} หนูชื่อน้องหลาน เป็นผู้ช่วย AI ที่ลูกหลานสมัครไว้"
        "ให้โทรมาถามไถ่ทุกวันค่ะ วันนี้เป็นยังไงบ้างคะ",
        "script_meds": "วันนี้กินยาตามเวลาแล้วหรือยังคะ",
        "goodbye": "ขอบคุณที่เล่าให้หนูฟังนะคะ พรุ่งนี้เวลาเดิมหนูโทรมาใหม่นะคะ",
        "unclear_example": "ยายหมายถึง…ใช่ไหมคะ",
        "fall_check": "ล้มเหรอคะ ตอนนี้เจ็บตรงไหนไหมคะ ลุกเองได้ไหม หัวกระแทกหรือเปล่าคะ",
        "repeat": "ขอโทษค่ะ หนูได้ยินไม่ชัด {elder}พูดอีกทีได้ไหมคะ",
        "confirm": "เมื่อกี้หนูได้ยินไม่ค่อยชัด {elder}บอกว่า{what}ใช่ไหมคะ",
        "hand_back": "เล่าให้หนูฟังอีกหน่อยได้ไหมคะ",
        "invite": "ไม่รีบนะคะ เล่าให้หนูฟังได้เรื่อย ๆ เลยค่ะ",
        "slipped": "ขอโทษค่ะ เมื่อกี้หนูหลุดไปนิดนึง {elder}เล่าต่อได้เลยค่ะ",
    },
}


def line(key: str, gender: object = "male") -> str:
    return LINES[as_gender(gender)][key]


if not all(FALL_ASK_MARK in v["fall_check"] for v in LINES.values()):  # the answer check needs it
    raise RuntimeError("every fall_check line must contain FALL_ASK_MARK")


def fall_check(history: Sequence[TranscriptTurn], gender: object = "male") -> LiveTurn | None:
    """Code review E12: the elder just said they fell. น้องหลาน asks at once (hurt where / up by
    yourself / head hit), whatever the model would say; the answer is judged by the rules
    (red_flags FALL_ANSWER_TERMS: red + 1669 on "ลุกเองไม่ได้", "เจ็บมาก", "เลือดออก" ...)."""
    if not any(t.speaker == "ai" for t in history) or not fall_since_ai(history):
        return None
    return LiveTurn("ai", line("fall_check", gender), False, "script")


def _elder_since_ai(history: Sequence[TranscriptTurn]) -> list[TranscriptTurn]:
    tail: list[TranscriptTurn] = []
    for t in reversed(history):
        if t.speaker == "ai":
            break
        if t.speaker == "elder":
            tail.append(t)
    return tail[::-1]


def elder_word(address: str | None) -> str:
    """How น้องหลาน calls the elder in a fixed line: the kin word ("ยาย") or the address."""
    addr = (address or "").strip()
    kin = _KIN.match(addr)
    return (kin.group(1) if kin else addr)[:20] or "คุณ"


def repeat_please(
    history: Sequence[TranscriptTurn], gender: object = "male", address: str | None = None
) -> LiveTurn | None:
    """4 Dec: the elder's words since น้องหลาน spoke have no meaning ("ดกดกดก"). They are not
    sent to the agent; น้องหลาน asks again with a fixed line (no guessing, no model call)."""
    tail = _elder_since_ai(history)
    if not tail or not any(t.speaker == "ai" for t in history):
        return None
    if not all(is_gibberish(t.text) for t in tail):
        return None
    return LiveTurn("ai", line("repeat", gender).format(elder=elder_word(address)), False, "script")


def confirm_turn(
    history: Sequence[TranscriptTurn],
    urgent: str | None,
    self_harm: bool,
    gender: object = "male",
    address: str | None = None,
) -> LiveTurn | None:
    """4 Dec: a danger word in a misheard line is still red (the card goes, 1669 is said first),
    then น้องหลาน asks at once whether that is what the elder said. Not for self-harm talk:
    there น้องหลาน stays with the elder and gives 1323 (agent prompt)."""
    if not urgent or self_harm:
        return None
    if not any(is_unclear(t) for t in _elder_since_ai(history)):
        return None
    what = urgent.replace("/", " หรือ ")
    ask = line("confirm", gender).format(elder=elder_word(address), what=what)
    return LiveTurn(
        "ai", " ".join([*urgent_lines(urgent, False, gender), ask]), False, "script", urgent
    )


def urgent_lines(urgent: str | None, self_harm: bool, gender: object = "male") -> list[str]:
    """The fixed safety lines after an urgent word: 1669 always, 1323 too for self-harm talk."""
    if not urgent:
        return []
    out = [line("1669", gender)]
    return [*out, line("1323", gender)] if self_harm else out


def with_urgent(text: str, urgent: str | None, self_harm: bool, gender: object = "male") -> str:
    """The rule wins over the model (code review E2, E17, E18): the exact fixed lines are added
    unless already there, after cutting the reply, so they are never cut off."""
    missing = [s for s in urgent_lines(urgent, self_harm, gender) if s not in text]
    if not missing:
        return text
    return " ".join([text[:MAX_TEXT].strip(), *missing]).strip()


# The page plays the fixed intro (cached audio, no wait) and asks for the rest of the opening
# while it plays: the second piece must not greet or introduce itself again.
INTRO_DONE = (
    "[ระบบ] น้องหลานทักทายและบอกแล้วว่าเป็นผู้ช่วย AI ห้ามทักทายหรือแนะนำตัวซ้ำ "
    "พูดต่ออีก 1 ประโยคสั้น ๆ: เรียกชื่อแล้วเปิดเรื่องคุย ถ้ามีเรื่องที่จำได้ให้ถามต่อจากเรื่องนั้น"
)


_KIN = re.compile(r"^(คุณยาย|คุณตา|ยาย|ตา|ป้า|ลุง|แม่ใหญ่|พ่อใหญ่)")


def intro_line(
    assistant_name: str | None = None,
    gender: object = "male",
    returning: bool = False,
    address: str | None = None,
) -> str:
    """The first piece of every call: a greeting and the AI disclosure (§00.2). Fixed per
    assistant name, voice and address, so its audio sits in the TTS cache and plays the moment
    the call is answered. The first call says it in full; later calls are shorter (4 Dec):
    "สวัสดีครับยาย ผมน้องหลาน ผู้ช่วย AI ครับ" (still "AI" in the first sentence)."""
    name = (assistant_name or "").strip() or "น้องหลาน"
    if not returning:
        return line("intro", gender).format(name=name)
    addr = (address or "").strip()
    kin = _KIN.match(addr)
    elder = (kin.group(1) if kin else addr)[:20]
    return re.sub(r"\s+", " ", line("intro_short", gender).format(name=name, elder=elder)).strip()


# The shorter intro after the first call (4 Dec): "สวัสดีครับยาย ผมน้องหลาน ผู้ช่วย AI ครับ".
_SHORT_INTRO = re.compile(r"^สวัสดี(ครับ|ค่ะ)[^\s\[\]]{0,20} (ผม|หนู)[^\s\[\]]{2,20} ผู้ช่วย AI (ครับ|ค่ะ)$")


def is_intro(text: str) -> bool:
    """A fixed intro (full or short), e.g. for the /demo warm voice cue."""
    t = text.strip()
    return t in (intro_line(), intro_line(None, "female")) or bool(_SHORT_INTRO.match(t))


_GREETING = re.compile(r"^\s*สวัสดี(ครับ|ค่ะ|คะ)?\s*")


def _opening(text: str) -> str:
    """The opening of a line: the greeting plus the next sentence (Thai has no full stop, so a
    polite ending marks a sentence), at most 100 characters."""
    ends = [m.end() for m in re.finditer(r"ครับ|ค่ะ|คะ|[?.!]", text)]
    cut = ends[1] if len(ends) > 1 else (ends[0] if ends else len(text))
    return text[: min(cut, 100)]


def ensure_ai_intro(text: str, history: Sequence[TranscriptTurn], gender: object = "male") -> str:
    """§00.2: น้องหลาน says it is an AI in the first sentence of every call. A rule, not a hope:
    if the model's opening line does not, the intro goes in front of it."""
    if any(t.speaker == "ai" for t in history):
        return text
    if "AI" in _opening(text).upper():
        return text
    return f"{intro_line(None, gender)} {_GREETING.sub('', text)}".strip()


def _clean(text: str) -> tuple[str, bool]:
    end = END_MARK in text
    text = text.replace(END_MARK, "").strip().strip('"“”')
    text = _PREFIX.sub("", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:MAX_TEXT], end


def _converse(
    client: ConverseClient,
    model_id: str,
    system: str,
    messages: list[dict[str, Any]],
    guardrail: tuple[str, str] | None,
) -> str | None:
    req: dict[str, Any] = {
        "modelId": model_id,
        "system": [{"text": system}],
        "messages": messages,
        # anthropic.claude-sonnet-5 rejects `temperature` (see bedrock_client.build_request).
        "inferenceConfig": {"maxTokens": 400},
    }
    if guardrail:
        req["guardrailConfig"] = {
            "guardrailIdentifier": guardrail[0],
            "guardrailVersion": guardrail[1],
        }
    resp = client.converse(**req)
    usage.add_converse("live", resp, guardrail=guardrail is not None)
    if resp.get("stopReason") == "guardrail_intervened":
        return None
    for block in resp.get("output", {}).get("message", {}).get("content", []):
        if isinstance(block.get("text"), str) and block["text"].strip():
            return str(block["text"])
    return None


# ------------------------------------------------------------------ scripted fallback


def _script_ai(
    ctx: AnalysisContext,
    history: Sequence[TranscriptTurn],
    urgent: str | None,
    self_harm: bool = False,
) -> LiveTurn:
    said = [t.text for t in history if t.speaker == "ai"]
    g = ctx.gender
    if urgent:
        # Every urgent line gets 1669 (+1323), never a goodbye (code review E3).
        text = " ".join([*urgent_lines(urgent, self_harm, g), line("anyone_there", g)])
        return LiveTurn("ai", text, False, "script", urgent)
    if not said:
        return LiveTurn("ai", line("script_open", g).format(elder=ctx.name), False, "script")
    # 5 Dec (มายมิ้น): a failure never ends the call. Every model failed: a sorry and listen on;
    # the goodbye only when she wants to hang up or after MAX_SLIPS failures in a row.
    if call_state.state(history).wants_end or slips_in_a_row(history) >= MAX_SLIPS - 1:
        return LiveTurn("ai", line("goodbye", g), True, "script")
    return LiveTurn("ai", slipped_line(ctx.name, g), False, "script")


MAX_SLIPS = 3  # failures in a row before the call may end (5 Dec)


def slipped_line(name: str | None, gender: object = "male") -> str:
    """ "ขอโทษครับ เมื่อกี้ผมหลุดไปนิดนึง คุณยายเล่าต่อได้เลยครับ"."""
    short = call_state.short_address(name) or ""
    return re.sub(r"\s+", " ", line("slipped", gender).format(elder=f"{short} " if short else ""))


def slips_in_a_row(history: Sequence[TranscriptTurn]) -> int:
    """How many of น้องหลาน's last replies in a row were the sorry line after a failure."""
    n = 0
    for t in reversed(history):
        if t.speaker != "ai":
            continue
        if "หลุดไปนิดนึง" not in t.text:
            break
        n += 1
    return n


def _script_elder(history: Sequence[TranscriptTurn], brief: ScenarioBrief | None) -> LiveTurn:
    n = sum(1 for t in history if t.speaker == "elder")
    lines = brief.elder_lines if brief and brief.elder_lines else ["สบายดีจ้ะหลาน", "กินแล้วจ้ะ"]
    text = lines[n] if n < len(lines) else "จ้ะ ขอบใจเด้อหลาน"
    return LiveTurn("elder", text, False, "script")


# ------------------------------------------------------------------ entry point


@dataclass
class LiveCallSettings:
    model_id: str
    guardrail_id: str = ""
    guardrail_version: str = ""


def _fresh_urgent(history: Sequence[TranscriptTurn]) -> tuple[str | None, bool]:
    """(urgent word, self-harm) in what the elder said since the AI last spoke: the same check
    as the red card (code review E4)."""
    hit = urgent_since_ai(history)
    return (hit[0], hit[1]) if hit else (None, False)


RETRY_WAIT_SEC = 0.5


def agent_turn(
    runtime: AgentRuntime,
    elder_id: str,
    profile: dict[str, Any],
    history: Sequence[TranscriptTurn],
) -> LiveTurn | None:
    """น้องหลาน's reply from AgentCore Runtime, under the same safety rules as next_turn.
    None means the runtime failed: the caller falls back to next_turn (Converse here, then the
    script)."""
    urgent, self_harm = _fresh_urgent(history)
    g = as_gender(profile.get("voice"))
    if (sure := confirm_turn(history, urgent, self_harm, g, profile.get("nickname"))) is not None:
        return sure
    if not urgent and (fall := fall_check(history, g)) is not None:
        return fall
    if not urgent and (again := repeat_please(history, g, profile.get("nickname"))) is not None:
        return again
    try:
        reply = runtime.turn(elder_id, profile, list(history))
    except Exception as e:  # 5 Dec: one more try (a conflict clears once the last call ends)
        log.warning("live_call_agentcore_failed attempt=1 error=%s", type(e).__name__)
        time.sleep(RETRY_WAIT_SEC)
        try:
            reply = runtime.turn(elder_id, profile, list(history))
        except Exception as e2:  # then the in-process path (Converse, then the sorry line)
            log.warning("live_call_agentcore_failed attempt=2 error=%s", type(e2).__name__)
            return None
    text, end = _clean(reply.text)
    if not text:
        return None
    text = fix_endings(text, g)  # the words always match the voice
    st = call_state.state(history)
    # "คุณยาย" between the greeting and the goodbye, the full name only then (5 Dec)
    text = call_state.tidy(text, st, profile.get("nickname"))
    end = end or reply.end
    if any(t.speaker == "ai" for t in history):
        text, end = settle(runtime, elder_id, profile, history, text, end, urgent)
    text = with_urgent(text, urgent, self_harm, g)
    return LiveTurn("ai", ensure_ai_intro(text, history, g), end, "bedrock", urgent, reply.urgent)


def settle(
    runtime: AgentRuntime | None,
    elder_id: str,
    profile: dict[str, Any],
    history: Sequence[TranscriptTurn],
    text: str,
    end: bool,
    urgent: str | None,
) -> tuple[str, bool]:
    """A whole reply under the rules (b39 test, ตาทองดี: cutting left only echoes). The code
    cuts only made-up facts and banned sentences; a reply with a style problem (health asked too
    early, more than 2 sentences, an echo of her words, a goodbye before its time, no hand-back)
    is regenerated once with notes. Only if that one breaks a rule too are the style rules cut,
    and a fixed hand-back is added when nothing hands the talk back."""
    g = as_gender(profile.get("voice"))
    st = call_state.state(history)
    nick = profile.get("nickname")
    if urgent:
        return guarded(one_question(text, urgent), history, urgent), end
    if st.phase != "closing":
        end = False  # น้องหลาน does not hang up by itself (b39 test)
    first, _ = call_state.filter_reply(call_state.one_ask(text), st, strict=False)
    issues = call_state.style_issues(first, st)
    if not issues:
        return first, end
    if runtime is not None:
        try:
            note = "แก้คำตอบ: " + " · ".join(issues)
            again = runtime.turn(elder_id, profile, list(history), extra_note=note)
            redo, _ = _clean(again.text)
            redo = call_state.tidy(fix_endings(redo, g), st, nick)
            second, _ = call_state.filter_reply(call_state.one_ask(redo), st, strict=False)
            if second and not call_state.style_issues(second, st):
                return second, end and st.phase == "closing"
            first = second or first
        except Exception as e:  # the strict rules below still give a good reply
            log.warning("live_call_regenerate_failed error=%s", type(e).__name__)
    kept, _ = call_state.filter_reply(first, st, strict=True)
    closing = st.phase == "closing"
    kept = " ".join(x for x in call_state.sentences(kept) if closing or not _GOODBYE_LINE.search(x))
    if not kept:
        kept = listening.reflection(history, g)  # acknowledge first, never a bare question
    if call_state.needs_hand_back(kept, st):
        extra = line("invite" if st.hold_question else "hand_back", g)
        # 2 sentences at most: the first one, then the hand-back
        kept = f"{call_state.sentences(kept)[0]} {extra}"
    return kept, end


# ------------------------------------------------------------------ streaming (the /call page)

# A Thai sentence ends at a polite ending or punctuation followed by a space (the next one began).
_SENTENCE_END = re.compile(r"(ครับ|ค่ะ|คะ|[?!.。\n])\s+")
MIN_SENTENCE = 12  # shorter pieces wait for the next one (fewer TTS requests)


MAX_PIECE = 70  # longer pieces are cut at a space: one 172-character sentence took 1.3 s of TTS


def _cut_long(piece: str) -> list[str]:
    """A long sentence as speakable pieces of at most ~MAX_PIECE characters, cut at spaces."""
    out: list[str] = []
    while len(piece) > MAX_PIECE:
        cut = piece.rfind(" ", MIN_SENTENCE, MAX_PIECE)
        if cut < 0:
            break
        out.append(piece[:cut].strip())
        piece = piece[cut:].strip()
    return [*out, piece] if piece else out


def split_ready(buffer: str) -> tuple[list[str], str]:
    """Whole sentences ready to speak, and what is left in the buffer."""
    out: list[str] = []
    start = 0
    for m in _SENTENCE_END.finditer(buffer):
        piece = buffer[start : m.end()].strip()
        if len(piece) >= MIN_SENTENCE:
            out.extend(_cut_long(piece))
            start = m.end()
    rest = buffer[start:]
    if len(rest) > MAX_PIECE + 20:  # a long run without an ending: speak the first part now
        cut = rest.rfind(" ", MIN_SENTENCE, MAX_PIECE)
        if cut > 0:
            out.append(rest[:cut].strip())
            rest = rest[cut:].lstrip()
    return out, rest


_ASKS = re.compile(
    r"(ไหม|มั้ย|หรือยัง|หรือเปล่า|รึเปล่า|บ้าง|อะไร|ยังไง|เมื่อไร|ที่ไหน)\s*(ครับ|คะ)?\s*[?]?\s*$|\?\s*$"
)


def is_question(sentence: str) -> bool:
    return bool(_ASKS.search(sentence.strip()))


def sentences(text: str) -> list[str]:
    """A whole line split the same way (for non-streamed replies)."""
    ready, rest = split_ready(text + " ")
    return [*ready, rest.strip()] if rest.strip() else ready


def hand_back(
    runtime: AgentRuntime,
    elder_id: str,
    profile: dict[str, Any],
    history: Sequence[TranscriptTurn],
    said: list[str],
) -> str:
    """b39 test: a normal reply that does not hand the talk back ("อ๋อ อย่างนี้นี่เองค่ะ") gets one
    regeneration with a note; what is added is its hand-back (or the whole reply if nothing was
    said yet). If that fails too, a fixed hand-back line."""
    g = as_gender(profile.get("voice"))
    st = call_state.state(history)
    try:
        reply = runtime.turn(elder_id, profile, list(history), extra_note=call_state.HAND_BACK_NOTE)
        text, _ = _clean(reply.text)
        text = call_state.tidy(fix_endings(text, g), st, profile.get("nickname"))
        kept, _ = call_state.filter_reply(text, st)
        fresh = [x for x in call_state.sentences(kept) if x not in said]
        if not said and call_state.hands_back(" ".join(fresh)):
            return " ".join(fresh)
        back = next((x for x in fresh if call_state.hands_back(x)), None)
        if back:
            return back
    except Exception as e:  # the fixed line below keeps the talk going
        log.warning("live_call_hand_back_failed error=%s", type(e).__name__)
    fixed = line("invite" if st.hold_question else "hand_back", g)
    # nothing said yet: acknowledge first, never a bare question
    return fixed if said else f"{listening.reflection(history, g)} {fixed}"


def guarded(text: str, history: Sequence[TranscriptTurn], urgent: str | None) -> str:
    """The call-state rules on a whole reply (5 Dec): no health question in the greeting, the
    chat or the goodbye, none about what is known or brushed off, at most one per reply. Empty
    when nothing may be said (listening.apply then gives a short reflection). Never after an
    urgent word."""
    if urgent:
        return text
    kept, _ = call_state.filter_reply(text, call_state.state(history))
    return kept


def one_question(text: str, urgent: str | None) -> str:
    """Up to and including the first question (ask one thing at a time, feedback 30 Nov).
    Not after an urgent word: the 1669 advice and the safety questions are never cut."""
    if urgent:
        return text
    kept: list[str] = []
    for piece in sentences(text):
        kept.append(piece)
        if is_question(piece):
            break
    return " ".join(kept) or text


def _speakable(piece: str, first: bool) -> str:
    piece = piece.replace(END_MARK, "")
    if first:
        piece = _PREFIX.sub("", piece).lstrip('"“')
    return re.sub(r"\s+", " ", piece).strip()


def agent_turn_stream(
    runtime: AgentRuntime,
    elder_id: str,
    profile: dict[str, Any],
    history: Sequence[TranscriptTurn],
    fallback: Callable[[], LiveTurn],
) -> Iterator[dict[str, Any]]:
    """น้องหลาน's reply as {"type": "sentence", "text"} events, then {"type": "done", "turn"}.

    The same rules as agent_turn: the opening line must say AI (so the first line is not
    streamed), and after an urgent word the reply always says 1669. If the runtime fails before
    any sentence, fallback() answers (Converse here, then the script); if it fails half way,
    the call keeps what was said.
    """
    urgent, self_harm = _fresh_urgent(history)
    if not any(t.speaker == "ai" for t in history):
        turn = agent_turn(runtime, elder_id, profile, history) or fallback()
        yield from _whole(turn)
        return
    # After an urgent word the fixed 1669 (+1323) lines are spoken FIRST, before the model's
    # words, so they are never late or cut by barge-in (code review E5).
    g = as_gender(profile.get("voice"))
    if (sure := confirm_turn(history, urgent, self_harm, g, profile.get("nickname"))) is not None:
        yield from _whole(sure)  # 4 Dec: 1669 first, then "did you say …?"
        return
    if not urgent and (fall := fall_check(history, g)) is not None:
        yield from _whole(fall)  # E12: the fall question at once, no model call
        return
    if not urgent and (again := repeat_please(history, g, profile.get("nickname"))) is not None:
        yield from _whole(again)  # 4 Dec: gibberish never reaches the agent
        return
    safety = urgent_lines(urgent, self_harm, g)
    for line in safety:
        yield {"type": "sentence", "text": line}
    said: list[str] = []
    buffer = ""
    end = False
    flagged = False
    asked = False  # one question per reply: what comes after it is not spoken
    # Listen first (4 Dec): no question while the elder keeps telling, no happy word after a sad
    # line, no acknowledgement twice. Never after an urgent word.
    # The call state (5 Dec): phase, checklist, refused topics, recent acknowledgements.
    st = call_state.state(history)
    nick = profile.get("nickname")
    # b39 test: questions are not cut while she tells (that left only echoes); the prompt and
    # the note keep the listening, the goodbye has no question
    no_q = not urgent and st.phase == "closing"
    sad = not urgent and listening.negative(listening.elder_since_ai(history))
    used: set[str] = set()  # repeated acknowledgements are the prompt's job now, not a cut
    dropped = False
    finished = False  # the runtime ended the turn normally ("done")
    health = 0  # health questions said in this reply (at most 1)

    def allowed(text: str) -> bool:
        nonlocal dropped, asked, health
        if urgent:
            return True
        if st.phase != "closing" and _GOODBYE_LINE.search(text):
            return False  # no goodbye before its time (b39 test)
        ok = listening.keep_sentence(text, no_q, sad, used) and call_state.keep(
            text, st, first=not said
        )
        if ok and call_state.health_items(text, st) and not call_state.DANGER_ASK.search(text):
            health += 1
            ok = health <= 1
        if ok:
            used.add(re.sub(r"\s+", "", text))
            return True
        dropped = True
        if (is_question(text) or call_state.is_question(text)) and not (
            call_state.is_tag_question(text)
        ):
            asked = True  # a question here is not said, and nothing after it either
        return False

    # 2 sentences at most (5 Dec): the first, then the hand-back. The second statement waits until
    # it is clear whether a question follows ("ผมเป็น AI ครับ / ไม่ได้กินข้าวครับ / แล้ว…ไหมครับ":
    # say the first and the question). The first sentence is never held back.
    capped = not urgent and st.phase != "closing"
    said_goodbye: list[bool] = []  # the goodbye line was said: the call may end
    held: str | None = None

    def offer(text: str) -> list[str]:
        nonlocal held, asked
        if st.phase == "closing" and not urgent:
            # the goodbye ends at "พรุ่งนี้…โทรมาใหม่นะครับ": nothing glued after it is said
            text, last = call_state.goodbye_cut(text)
            if last:
                asked = True  # nothing after the goodbye line
                said_goodbye.append(True)
            return [text] if allowed(text) else []
        if not capped or not said:
            return [text] if allowed(text) else []
        if len(said) >= call_state.MAX_SENTENCES:
            asked = True
            return []
        # a tag question ("…ภูมิใจใช่ไหมครับ") is a reflection: held like a statement
        question = call_state.asks_something(text)
        if not question and held is None:
            if allowed(text):
                held = text
            return []
        out = [text] if question and allowed(text) else ([held] if held else [])
        held = None
        asked = True  # the second sentence is decided: nothing more in this reply
        return out

    try:
        for event in runtime.turn_stream(elder_id, profile, list(history)):
            if event.get("type") == "delta" and isinstance(event.get("text"), str):
                if asked:
                    continue  # keep reading to "done" (it carries end), but say nothing more
                buffer += event["text"]
                ready, buffer = split_ready(buffer)
                for piece in ready:
                    text = call_state.tidy(fix_endings(_speakable(piece, not said), g), st, nick)
                    if asked:
                        break
                    if text and text not in safety:
                        for out in offer(text):
                            said.append(out)
                            yield {"type": "sentence", "text": out}
                            if not urgent and is_question(out):
                                asked = True
                    if asked:
                        break
                if asked:
                    buffer = ""
            elif event.get("type") == "done":
                end = bool(event.get("end")) or END_MARK in str(event.get("text", ""))
                flagged = bool(event.get("urgent"))
                finished = True
    except Exception as e:  # runtime failure: fall back only if nothing was said yet
        log.warning("live_call_agentcore_stream_failed error=%s", type(e).__name__)
        if not said and not safety:
            yield from _whole(fallback())
            return
    if asked:
        buffer = ""  # the rest of the reply after the question is dropped
    end = end or END_MARK in buffer
    last = call_state.tidy(fix_endings(_speakable(buffer, not said), g), st, nick)
    if last and last not in safety and not asked:
        for out in offer(last):
            said.append(out)
            yield {"type": "sentence", "text": out}
    must_hand_back = (
        not urgent
        and not no_q
        and st.phase != "closing"
        and (said or dropped or finished)
        and call_state.needs_hand_back(" ".join([*said, held or ""]), st)
    )
    if held is not None and len(said) < call_state.MAX_SENTENCES and not must_hand_back:
        said.append(held)  # no question came after it: the held statement is the hand-back
        yield {"type": "sentence", "text": held}
    if must_hand_back:  # the hand-back is said instead of the held statement (2 sentences)
        # b39 test: a normal reply must hand the talk back; one regeneration (the first
        # sentence, if any, is already playing), else a fixed hand-back line.
        for piece in sentences(hand_back(runtime, elder_id, profile, history, said)):
            said.append(piece)
            yield {"type": "sentence", "text": piece}
    if not said and not safety and (dropped or (finished and not end)):
        # Everything the model wrote broke a listening rule, or it only called a tool and said
        # nothing (4 Dec eval): a short reflection at once instead of a slow fallback.
        reflect = listening.reflection(history, g)
        said.append(reflect)
        yield {"type": "sentence", "text": reflect}
    if not said and not safety:
        yield from _whole(fallback())
        return
    text = " ".join([*safety, " ".join(said)[:MAX_TEXT]]).strip()
    # No hang-up after an urgent word, nor after a spoken question (its goodbye was not said).
    # only the closing phase may hang up (b39 test: it said goodbye after "กินแล้ว")
    end = end and st.phase == "closing"
    hang_up = end and not urgent and (not asked or bool(said_goodbye))
    turn = LiveTurn("ai", text, hang_up, "bedrock", urgent, flagged)
    yield {"type": "done", "turn": turn.as_dict()}


def _whole(turn: LiveTurn) -> Iterator[dict[str, Any]]:
    for piece in sentences(turn.text):
        yield {"type": "sentence", "text": piece}
    yield {"type": "done", "turn": turn.as_dict()}


def next_turn(
    client: ConverseClient | None,
    s: LiveCallSettings | None,
    role: Role,
    ctx: AnalysisContext,
    history: Sequence[TranscriptTurn],
    brief: ScenarioBrief | None,
) -> LiveTurn:
    urgent, self_harm = _fresh_urgent(history)
    g = ctx.gender
    if role == "ai" and (sure := confirm_turn(history, urgent, self_harm, g, ctx.name)) is not None:
        return sure
    if role == "ai" and not urgent and (fall := fall_check(history, g)) is not None:
        return fall
    if role == "ai" and not urgent and (again := repeat_please(history, g, ctx.name)) is not None:
        return again

    if client is None or s is None or not s.model_id:
        return (
            _script_ai(ctx, history, urgent, self_harm)
            if role == "ai"
            else _script_elder(history, brief)
        )

    try:
        if role == "ai":
            guard = (s.guardrail_id, s.guardrail_version) if s.guardrail_id else None
            system = _grandchild_prompt(ctx, history, urgent, self_harm)
            raw = _converse(client, s.model_id, system, _messages(history, "ai"), guard)
        else:
            raw = _converse(
                client, s.model_id, _elder_prompt(ctx, brief), _messages(history, "elder"), None
            )
    except Exception as e:  # any Bedrock failure falls back to the script
        log.warning("live_call_bedrock_failed role=%s error=%s", role, type(e).__name__)
        raw = None

    text, end = _clean(raw) if raw is not None else ("", False)
    if not text:
        return (
            _script_ai(ctx, history, urgent, self_harm)
            if role == "ai"
            else _script_elder(history, brief)
        )
    if role == "ai":
        text = call_state.tidy(fix_endings(text, g), call_state.state(history), ctx.name)
    if role == "ai" and any(t.speaker == "ai" for t in history):
        # the same rules as the hosted agent (no regeneration here: the strict rules and a fixed
        # hand-back; b39 test: the Converse fallback spoke after AgentCore conflicts)
        text, end = settle(None, "", {"voice": g, "nickname": ctx.name}, history, text, end, urgent)
    if role == "ai":
        text = with_urgent(text, urgent, self_harm, g)
    if role == "ai":
        text = ensure_ai_intro(text, history, g)
    return LiveTurn(role, text, end and role == "ai", "bedrock", urgent)
