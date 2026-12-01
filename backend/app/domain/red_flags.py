"""Deterministic safety rules (CLAUDE.md §5A.4). Works on its own (team option A) or as a
safety net under Bedrock (option B). Only turns spoken by the elder are checked."""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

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
    ],
    "เลือดออกมาก": [
        "เลือดออกมาก",
        "เลือดไหลไม่หยุด",
        "เลือดออกบ่หยุด",
        "อาเจียนเป็นเลือด",
        "ถ่ายเป็นเลือด",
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


def _hits(text: str) -> list[_Hit]:
    text = compose_thai(text)
    _, norm, idx = _normalize_with_map(text)
    # compact index -> index in text (compact = text without spaces)
    orig = [i for i, ch in enumerate(text) if not _SPACE.match(ch)]
    found: list[_Hit] = []
    for level, table in (("red", RED_TERMS), ("yellow", YELLOW_TERMS)):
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
    for turn in turns:
        if turn.speaker != "elder":
            continue
        for h in _hits(turn.text):
            flag = f"negated:{h.label}" if h.negated else h.label
            if flag not in result.flags:
                result.flags.append(flag)
            if h.negated:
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
    for t in reversed(turns):
        if t.speaker == "ai":
            break
        if t.speaker == "elder":
            tail.append(t.text)
    if not tail:
        return None
    r = check_transcript([TranscriptTurn(speaker="elder", text=" ".join(reversed(tail)))])
    if r.risk != "red" or not r.urgent_term:
        return None
    return r.urgent_term, r.self_harm
