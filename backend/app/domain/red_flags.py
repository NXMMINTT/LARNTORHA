"""Deterministic safety rules (CLAUDE.md §5A.4). Works on its own (team option A) or as a
safety net under Bedrock (option B). Only turns spoken by the elder are checked."""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from app.domain.asr_quality import is_unclear
from app.domain.models import RiskLevel, TranscriptTurn, compose_thai

# Canonical label -> phrases: Central Thai + regional dialects (Isan, Northern/คำเมือง,
# Southern) + common ASR spellings. Words for "very" (หลาย, ขนาด, จังหู, นัก) need no entry:
# the phrase before them already matches as a substring.
RED_TERMS: dict[str, list[str]] = {
    "เจ็บหน้าอก": [
        "เจ็บหน้าอก",
        "แน่นหน้าอก",
        "เจ็บอก",
        "แน่นอก",
        "จุกหน้าอก",
        "เจ็บเอิก",
        "แน่นเอิก",
        "เจ็บหน้าเอิก",
        "แน่นหน้าเอิก",
        "เจ็บหน้าอ็อก",
        "เจ็บที่หน้าอก",  # code review 1 Dec
        "แน่นที่หน้าอก",  # code review 1 Dec
        "เจ็บตรงหน้าอก",  # code review 1 Dec
        "เจ็บที่อก",  # code review 1 Dec
        "ปวดหน้าอก",  # elder wording (5 Dec)
        "ปวดที่หน้าอก",  # elder wording (5 Dec)
        "ปวดเอิก",  # elder wording (5 Dec)
    ],
    "หายใจไม่ออก": [
        "หายใจไม่ออก",
        "หายใจบ่ออก",
        "หายใจไม่ทัน",
        "หายใจบ่ทัน",
        "หายใจลำบาก",
        "หายใจไม่อิ่ม",
        "หอบเหนื่อยมาก",
        "หายใจบ่อิ่ม",  # Isan / Northern
        "หายใจไม่หลุด",  # Southern
        "หายใจไม่ได้",  # code review 1 Dec
        "หายใจบ่ได้",  # code review 1 Dec
        "หายใจไม่ค่อยออก",  # code review 1 Dec
        "หายใจบ่ค่อยออก",  # code review 1 Dec
        "หายใจติดขัด",  # NIEMS 10 (4 Dec)
        "หายใจมีเสียงดัง",  # NIEMS 10 (4 Dec)
        "หอบเหนื่อยรุนแรง",  # NIEMS 10 (4 Dec)
        "หอบหนัก",  # NIEMS 10 (4 Dec)
        "ไม่หายใจ",  # NIEMS 10 (4 Dec)
        "หยุดหายใจ",  # NIEMS 10 (4 Dec)
        "บ่หายใจ",  # NIEMS 10 (4 Dec)
        "หายใจไม่เข้า",  # elder wording (5 Dec)
        "หายใจบ่เข้า",  # elder wording (5 Dec)
        "เหนื่อยหอบมาก",  # elder wording (5 Dec)
    ],
    "ล้มศีรษะกระแทก/ลุกไม่ได้": [
        "หัวฟาด",
        "หัวกระแทก",
        "ศีรษะกระแทก",
        "หัวแตก",
        "ลุกไม่ได้",
        "ลุกไม่ขึ้น",
        "ลุกบ่ได้",
        "ลุกบ่ขึ้น",
        "หัวโขก",  # Southern
        "ลุกบ่ไหว",  # Northern / Isan
    ],
    "หมดสติ/พูดไม่ชัด": [
        "หมดสติ",
        "เป็นลม",
        "สลบ",
        "พูดไม่ชัด",
        "พูดบ่ชัด",
        "ปากเบี้ยว",
        "ลิ้นแข็ง",
        "พูดไม่ออก",
        "พูดไม่ค่อยชัด",  # code review 1 Dec
        "พูดบ่ค่อยชัด",  # code review 1 Dec
        "หน้าเบี้ยว",  # BEFAST (4 Dec)
        "มุมปากตก",  # BEFAST (4 Dec)
        "ลิ้นคับปาก",  # BEFAST (4 Dec)
        "เรียกไม่ตื่น",  # NIEMS 10 (4 Dec)
        "ปลุกไม่ตื่น",  # NIEMS 10 (4 Dec)
        "เรียกบ่ตื่น",  # NIEMS 10 (4 Dec)
        "เรียกไม่รู้สึกตัว",  # NIEMS 10 (4 Dec)
        "เรียกไม่ตอบสนอง",  # NIEMS 10 (4 Dec)
        "หน้ามืดล้ม",  # elder wording (5 Dec)
        "หน้ามืดวูบ",  # elder wording (5 Dec)
        "เรียกตาไม่ตื่น",  # elder wording (5 Dec)
        "เรียกยายไม่ตื่น",  # elder wording (5 Dec)
        "ปลุกตาไม่ตื่น",  # elder wording (5 Dec)
        "ปลุกยายไม่ตื่น",  # elder wording (5 Dec)
        "เรียกแล้วไม่ตื่น",  # elder wording (5 Dec)
    ],
    "แขนขาอ่อนแรง": [
        "แขนขาอ่อนแรง",
        "แขนอ่อนแรง",
        "ขาอ่อนแรง",
        "อ่อนแรงซีกเดียว",
        "ชาครึ่งซีก",
        "ยกแขนไม่ขึ้น",
        "ยกแขนบ่ขึ้น",
        "แขนขาบ่มีแรง",
        "แขนขาบ่มีแฮง",  # Northern / Isan (แฮง = แรง)
        "ซีกหนึ่งบ่มีแฮง",
        "แขนขาไม่มีแรง",  # code review 1 Dec
        "แขนไม่มีแรง",  # code review 1 Dec
        "ขาไม่มีแรง",  # code review 1 Dec
        "อ่อนแรงข้างเดียว",  # BEFAST (4 Dec)
        "อ่อนแรงไปข้างเดียว",  # BEFAST (4 Dec)
        "ชาซีกเดียว",  # BEFAST (4 Dec)
        "ชาข้างเดียว",  # BEFAST (4 Dec)
        "ซีกซ้ายไม่มีแรง",  # elder wording (5 Dec)
        "ซีกขวาไม่มีแรง",  # elder wording (5 Dec)
        "ซีกซ้ายอ่อนแรง",  # elder wording (5 Dec)
        "ซีกขวาอ่อนแรง",  # elder wording (5 Dec)
        "ชาครึ่งตัว",  # elder wording (5 Dec)
    ],
    "เลือดออกมาก": [
        "เลือดออกมาก",
        "เลือดไหลไม่หยุด",
        "เลือดออกบ่หยุด",
        "อาเจียนเป็นเลือด",
        "ถ่ายเป็นเลือด",
        "เสียเลือดมาก",  # NIEMS 10 (4 Dec)
        "ตกเลือด",  # NIEMS 10 (4 Dec)
        "เลือดพุ่ง",  # NIEMS 10 (4 Dec)
        "ไอเป็นเลือด",  # NIEMS 10 (4 Dec)
        "อ้วกเป็นเลือด",  # elder wording (5 Dec)
        "อาเจียนออกมาเป็นเลือด",  # elder wording (5 Dec)
        "ไอออกมาเป็นเลือด",  # elder wording (5 Dec)
        "ขี้เป็นเลือด",  # elder wording (5 Dec)
        "ถ่ายออกมาเป็นเลือด",  # elder wording (5 Dec)
    ],
    "ปวดหัวรุนแรง/เวียนหัวมาก": [
        "ปวดหัวรุนแรง",
        "ปวดหัวมาก",
        "เวียนหัวมาก",
        "เวียนหัวหลาย",  # Isan
        "ปวดหัวขนาด",  # Northern (ขนาด = มาก)
        "วิงเวียนขนาด",
        "ปวดหัวจังหู",  # Southern (จังหู = มาก)
        "เวียนหัวจังหู",
        "ปวดหัวนัก",
        "ทรงตัวไม่ได้",  # BEFAST (4 Dec)
        "ทรงตัวไม่อยู่",  # BEFAST (4 Dec)
        "ทรงตัวบ่ได้",  # BEFAST (4 Dec)
    ],
    # สพฉ. "10 อาการฉุกเฉินวิกฤต" + BEFAST (4 Dec, docs/TRIAGE-CRITERIA.md). Only phrases that
    # cannot be everyday talk: no bare "ชัก" (ชักจะ, ชักช้า), no "ไม่รู้สึกตัว" (หลับไม่รู้สึกตัว),
    # no bare "รถชน" or "ไฟช็อต" (the news, a short circuit).
    "ชัก": [
        "ชักเกร็ง",
        "ชักกระตุก",
        "ชักไม่หยุด",
        "ชักบ่หยุด",
        "มีอาการชัก",
        "ลมชัก",
        "ชักตาค้าง",
        "ชักตาตั้ง",
        "ชักตาเหลือก",  # elder wording (5 Dec)
        "น้ำลายฟูมปาก",  # elder wording (5 Dec)
    ],
    "เหงื่อแตก ตัวเย็น": [
        "เหงื่อแตกตัวเย็น",
        "ตัวเย็นเหงื่อแตก",
        "เหงื่อออกตัวเย็น",
        "ตัวเย็นเหงื่อออก",
        "ใจสั่นเหงื่อแตก",  # elder wording (5 Dec)
        "ใจสั่นเหงื่อออก",  # elder wording (5 Dec)
    ],
    "ตามองไม่เห็นทันที/สารเข้าตา": [
        "มองไม่เห็นทันที",
        "จู่ๆมองไม่เห็น",
        "จู่ๆก็มองไม่เห็น",
        "ตาข้างหนึ่งมองไม่เห็น",
        "มองไม่เห็นข้างหนึ่ง",
        "ตามืดไปข้างหนึ่ง",
        "ตาบอดทันที",
        "เห็นภาพซ้อน",
        "สารเคมีเข้าตา",
        "ยาฆ่าแมลงเข้าตา",
        "น้ำยาเข้าตา",
        "ปูนเข้าตา",
    ],
    "บาดเจ็บรุนแรง": [
        "ไฟดูด",
        "ไฟฟ้าดูด",
        "โดนไฟช็อต",
        "ถูกไฟช็อต",
        "ไฟไหม้ตัว",
        "ไฟไหม้ทั้งตัว",  # elder wording (5 Dec)
        "ไฟลวกทั้งตัว",  # elder wording (5 Dec)
        "น้ำร้อนลวกทั้งตัว",  # elder wording (5 Dec)
        "ถูกยิง",
        "โดนยิง",
        "ถูกแทง",
        "โดนแทง",
        "ถูกฟัน",
        "โดนฟัน",
        "ถูกรถชน",
        "โดนรถชน",
        "ตกจากที่สูง",
        "ตกต้นไม้",
        "ตกหลังคา",
        "คอหัก",
        "หลังหัก",
    ],
    "งูกัด": [
        "งูกัด",
        "โดนงูกัด",  # longest match, so "ไม่ได้โดนงูกัด" is negated
        "ถูกงูกัด",
        "งูฉก",
        "งูขบ",  # Isan / Northern (ขบ = กัด)
        "หนังตาตก",
    ],
    "ได้รับสารพิษ": [
        "กินยาฆ่าแมลง",
        "ดื่มยาฆ่าแมลง",
        "กินยาฆ่าหญ้า",
        "ดื่มยาฆ่าหญ้า",
        "กินยาเบื่อ",
        "กินยาเกินขนาด",
    ],
    "ขอความช่วยเหลือ": [
        "ช่วยด้วย",
        "ช่วยแหน่",  # Isan
        "ช่วยข้อยแหน่",
        "จ้วยแหน่",  # Northern
        "จ้วยเตอะ",
    ],
}
SELF_HARM_LABEL = "พูดถึงการทำร้ายตัวเอง"
RED_TERMS[SELF_HARM_LABEL] = [
    "อยากตาย",
    "ฆ่าตัวตาย",
    "ไม่อยากมีชีวิต",
    "ไม่อยากอยู่แล้ว",
    "ไม่อยากอยู่ต่อ",
    "บ่อยากอยู่แล้ว",
    "บ่อยากอยู่ต่อ",
    "ไม่อยากอยู่บนโลก",
    "บ่อยากอยู่บนโลก",
    "ไม่อยากอยู่อีกแล้ว",
    "บ่อยากอยู่อีกแล้ว",
    "บ่อยากมีชีวิต",
    "ทำร้ายตัวเอง",
    "จบชีวิต",
    "ผูกคอ",
    "กินยาตาย",
    "ใค่ตาย",  # Northern (ใค่ = อยาก)
    "บ่ใค่อยู่แล้ว",
    "บ่ใค่มีชีวิต",
]

# Code review E12 (2 Dec): "ล้ม" alone is yellow, and น้องหลาน asks at once (live_call.fall_check):
# hurt where / can you get up yourself / did your head hit. The question carries FALL_ASK_MARK
# (both voices); the elder's answer to it is red on these words, as is "หกล้มลุกไม่ได้" or "หัวฟาด"
# straight away (RED_TERMS above).
FALL_ASK_MARK = "ลุกเองได้ไหม"
FALL_HURT_LABEL = "ล้มแล้วเจ็บมาก/เลือดออก"
FALL_ANSWER_TERMS: dict[str, list[str]] = {
    "ล้มศีรษะกระแทก/ลุกไม่ได้": [
        "ลุกเองไม่ได้",
        "ลุกเองบ่ได้",
        "ลุกไม่ไหว",
        "ลุกเองไม่ไหว",
        "กระแทก",
        "หัวโน",
        "หัวไปโดน",
    ],
    FALL_HURT_LABEL: [
        "เจ็บมาก",
        "ปวดมาก",
        "เจ็บหลาย",
        "ปวดหลาย",
        "เจ็บจังหู",
        "เจ็บแฮง",
        "เลือดออก",
        "เลือดไหล",
        "กระดูกหัก",
        "ขาหัก",
        "แขนหัก",
        "สะโพกหัก",
    ],
}
RED_TERMS[FALL_HURT_LABEL] = []  # a label of its own (cards, R7 kinds); only after the question

# "ล้ม" told as something from the past is not a fall to check now (eval tricky-fall-last-year).
_PAST_FALL = re.compile(r"เคย|ปีก่อน|ปีที่แล้ว|ปีกลาย|เดือนก่อน|เดือนที่แล้ว|นานแล้ว|ตอนเด็ก|สมัยก่อน")
_RECENT_FALL = re.compile(r"วันนี้|เมื่อเช้า|เมื่อกี้|เมื่อวาน|ตอนนี้|เพิ่ง|ล่าสุด")
_FALL_WORD = re.compile(r"หกล้ม|ล้ม")
_RECOVERED_FALL = re.compile(r"หายดี(?:นาน)?แล้ว|เดินได้(?:ตาม)?ปกติ")


def _falls_are_historical(text: str) -> bool:
    """All fall mentions must have old-event evidence; ambiguous/new falls return False."""
    # "หายดีนานแล้ว" describes recovery, not the time of a subsequent fall.
    text = _RECOVERED_FALL.sub("", text)
    found = False
    for clause in re.split(r"แต่|ส่วน|[.,!?;\n]", text):
        previous_end = 0
        for fall in _FALL_WORD.finditer(clause):
            prefix = clause[: fall.start()]
            historical = list(_PAST_FALL.finditer(prefix))
            recent = list(_RECENT_FALL.finditer(prefix))
            suffix = clause[fall.end() :]
            # "เคยล้มเมื่อเช้า" is recent, despite the preceding "เคย".
            if re.match(
                r"\s*(?:ไป|อีก|แล้ว)?\s*(?:วันนี้|เมื่อเช้า|เมื่อกี้|เมื่อวาน|ตอนนี้|เพิ่ง|ล่าสุด)",
                suffix,
            ) or re.match(r"\s*อีก", suffix):
                return False
            if recent and (not historical or recent[-1].start() > historical[-1].start()):
                return False
            if previous_end:
                return False  # multiple falls in one unseparated clause are ambiguous
            if not historical and not re.match(
                r"\s*(?:เมื่อ)?(?:ปีก่อน|ปีที่แล้ว|ปีกลาย|เดือนก่อน|เดือนที่แล้ว)", suffix
            ):
                return False
            found = True
            previous_end = fall.end()
    return found


def _resolved_past_fall(text: str) -> bool:
    """Old AND explicitly recovered; old wording alone remains yellow (existing policy).

    This only filters yellow fall hits, never red hits. It is not a medical assessment.
    """
    return any(not _negated(text, m.start()) for m in _RECOVERED_FALL.finditer(text)) and (
        _falls_are_historical(text)
    )


YELLOW_TERMS: dict[str, list[str]] = {
    "ล้ม": ["หกล้ม", "ล้ม"],
    "ยังไม่ได้กินยา": [
        "ลืมกินยา",
        "ยังไม่ได้กินยา",
        "ยังบ่ได้กินยา",
        "บ่ได้กินยา",
        "ลืมยา",
        "ลืมกิ๋นยา",  # Northern (กิ๋น = กิน)
        "ยังบ่ได้กิ๋นยา",
        "บ่ได้กิ๋นยา",
    ],
    "มีคนขอเงิน/OTP": ["otp", "โอทีพี", "รหัสโอทีพี", "เลขบัญชี", "โอนเงิน"],
}

DIALECTS_DIR = Path(__file__).resolve().parent.parent / "data" / "dialects"


def load_dialects(directory: Path = DIALECTS_DIR) -> dict[str, int]:
    """Add the regional lexicons (app/data/dialects/*.json, §00.3 phase 6) to the term lists.
    A term needs an existing label and level red|yellow; anything else is skipped (and counted)
    so a typo in a file can never remove a rule. Returns words added per region."""
    added: dict[str, int] = {}
    tables: dict[str, dict[str, list[str]]] = {"red": RED_TERMS, "yellow": YELLOW_TERMS}
    for f in sorted(directory.glob("*.json")):
        try:
            doc = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        n = 0
        for t in doc.get("terms", []):
            table = tables.get(str(t.get("level")))
            word, label = str(t.get("word", "")).strip(), t.get("label")
            if not table or not word or label not in table:
                continue
            if word not in table[label]:
                table[label].append(word)
                n += 1
        added[str(doc.get("region", f.stem))] = n
    return added


DIALECTS_ADDED = load_dialects()

NEGATIONS = ("ไม่", "ไม่ได้", "ไม่มี", "ไม่เคย", "บ่", "บ่ได้", "บ่มี", "บ่เคย")

_DROP = re.compile(r"[\s​‌‍ๆ็์]")  # spaces, zero-width, ๆ, ็, ์


def _normalize_with_map(text: str) -> tuple[str, str, list[int]]:
    """Return (compact, normalized, map normalized index -> compact index).
    SARA AM is composed first (Transcribe writes it as NIKHAHIT + SARA AA), so phrases and
    dialect words match whichever way the text was written."""
    text = compose_thai(text)
    compact = re.sub(r"[\s​‌‍]", "", text).lower()
    norm_chars: list[str] = []
    idx: list[int] = []
    for i, ch in enumerate(compact):
        if _DROP.match(ch):
            continue
        norm_chars.append(ch)
        idx.append(i)
    return compact, "".join(norm_chars), idx


def normalize(text: str) -> str:
    return _normalize_with_map(text)[1]


@dataclass
class RuleResult:
    risk: RiskLevel = "green"
    flags: list[str] = field(default_factory=list)
    urgent_term: str | None = None
    self_harm: bool = False


@dataclass
class _Hit:
    start: int
    end: int
    label: str
    level: RiskLevel
    negated: bool


# A negation word only negates the danger word right after it when it starts that clause: at the
# start of the line, after a space, or after one of these words (subject, filler, particle).
# Code review 1 Dec: "นอนไม่ได้ เจ็บหน้าอก" (can't sleep, chest pain) was read as "no chest pain".
CLAUSE_STARTERS = (
    "ยาย",
    "ตา",
    "ฉัน",
    "ผม",
    "หนู",
    "ข้อย",
    "เฮา",
    "แม่",
    "พ่อ",
    "เรา",
    "ก็",
    "กะ",
    "แต่",
    "วันนี้",
    "ตอนนี้",
    "เดี๋ยวนี้",
    "เมื่อเช้า",
    "เมื่อวาน",
    "จ้ะ",
    "จ้า",
    "ค่ะ",
    "ครับ",
    "นะ",
    "เลย",
    "ยัง",
    "ส่วน",
    "เขา",
    "คือ",
    "ว่า",
)
_SPACE = re.compile(r"[\s\u200b\u200c\u200d]")


def _negated(text: str, start: int) -> bool:
    """Is the danger word at text[start] negated by a negation word that starts its clause?"""
    before = text[:start]
    for neg in sorted(NEGATIONS, key=len, reverse=True):
        if before.endswith(neg):
            head = before[: -len(neg)]
            return not head or bool(_SPACE.match(head[-1])) or head.endswith(CLAUSE_STARTERS)
    return False


def _hits(text: str, after_fall_ask: bool = False) -> list[_Hit]:
    text = compose_thai(text)
    _, norm, idx = _normalize_with_map(text)
    # compact index -> index in text (compact = text without spaces)
    orig = [i for i, ch in enumerate(text) if not _SPACE.match(ch)]
    found: list[_Hit] = []
    tables: list[tuple[str, dict[str, list[str]]]] = [("red", RED_TERMS), ("yellow", YELLOW_TERMS)]
    if after_fall_ask:
        tables.insert(1, ("red", FALL_ANSWER_TERMS))
    for level, table in tables:
        for label, phrases in table.items():
            for phrase in phrases:
                p = normalize(phrase)
                for m in re.finditer(re.escape(p), norm):
                    negated = not phrase.startswith(("ไม่", "บ่")) and _negated(
                        text, orig[idx[m.start()]]
                    )
                    found.append(_Hit(m.start(), m.end(), label, level, negated))  # type: ignore[arg-type]
    # Keep the longest match where spans overlap (e.g. "หกล้ม" over "ล้ม").
    found.sort(key=lambda h: (-(h.end - h.start), h.start))
    kept: list[_Hit] = []
    for h in found:
        if all(h.end <= k.start or h.start >= k.end for k in kept):
            kept.append(h)
    return sorted(kept, key=lambda h: h.start)


def check_transcript(turns: Sequence[TranscriptTurn]) -> RuleResult:
    result = RuleResult()
    asked_fall = False  # the elder is answering น้องหลาน's fall question (E12)
    for turn in turns:
        if turn.speaker == "ai":
            asked_fall = FALL_ASK_MARK in turn.text
            continue
        if turn.speaker != "elder":
            continue
        unclear = is_unclear(turn)
        for h in _hits(turn.text, asked_fall):
            flag = f"negated:{h.label}" if h.negated else h.label
            if h.level == "yellow" and unclear and not h.negated:
                flag = f"unclear:{h.label}"  # heard in a misheard line: shown, not counted
            if flag not in result.flags:
                result.flags.append(flag)
            if h.negated:
                continue
            if h.level == "yellow" and h.label == "ล้ม" and _resolved_past_fall(turn.text):
                continue
            # 4 Dec: a misheard line is "unknown", never evidence for yellow. Red stays red in
            # any line (safety first); น้องหลาน asks to confirm (live_call.confirm_turn).
            if h.level == "yellow" and unclear:
                continue
            if h.level == "red":
                result.risk = "red"
                if result.urgent_term is None:
                    result.urgent_term = h.label
                if h.label == SELF_HARM_LABEL:
                    result.self_harm = True
            elif result.risk == "green":
                result.risk = "yellow"
    return result


def urgent_since_ai(turns: Sequence[TranscriptTurn]) -> tuple[str, bool] | None:
    """(rule label, self harm) if what the elder said since the AI last spoke is red.

    The live reply (1669/1323) and the red card use this one check (code review E4). The lines
    are joined, so a danger phrase that speech-to-text split over two lines is still found (E16).
    """
    tail: list[str] = []
    asked: list[TranscriptTurn] = []  # the AI line before: was it the fall question? (E12)
    for t in reversed(turns):
        if t.speaker == "ai":
            asked = [t]
            break
        if t.speaker == "elder":
            tail.append(t.text)
    if not tail:
        return None
    r = check_transcript([*asked, TranscriptTurn(speaker="elder", text=" ".join(reversed(tail)))])
    if r.risk != "red" or not r.urgent_term:
        return None
    return r.urgent_term, r.self_harm


def fall_since_ai(turns: Sequence[TranscriptTurn]) -> bool:
    """The elder just said they fell ("ล้ม", not negated, not long ago, nothing red), and
    น้องหลาน has not asked the fall question yet in this call: ask it now (E12)."""
    if any(t.speaker == "ai" and FALL_ASK_MARK in t.text for t in turns):
        return False
    tail: list[str] = []
    for t in reversed(turns):
        if t.speaker == "ai":
            break
        if t.speaker == "elder":
            tail.append(t.text)
    if not tail:
        return False
    text = " ".join(reversed(tail))
    hits = _hits(text)
    if any(h.level == "red" and not h.negated for h in hits):
        return False
    falls = [h for h in hits if h.label == "ล้ม" and not h.negated]
    return bool(falls) and not _falls_are_historical(text)
