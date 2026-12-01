"""How often น้องหลาน asked each health check in this call, and a note that keeps her a companion.

Feedback 28 Nov (มายมิ้น): she asked about medicine every turn when the elder did not answer.
Rules (counted in code, not left to the prompt):
- medicine: ask once in the call, then at most once more, gently, near the end; then stop and the
  summary says the medicine was not confirmed (med_taken = None, "ไม่ได้ยืนยัน" on the card)
- sleep and food checks: at most 2 times per call
Danger-symptom questions (chest pain, breathing, ...) are never limited: safety comes first.
The same function lives in LarnTorHaCloud/app/LarnTorHa/agent/guide.py for the AgentCore agent
(a separate deployable); keep the two in step.
"""

import re
from collections.abc import Iterable
from typing import Literal, Protocol

Topic = Literal["medicine", "sleep", "food"]

_QUESTION = re.compile(r"(ไหม|มั้ย|หรือยัง|หรือเปล่า|รึเปล่า|บ้าง|ยังครับ|แล้วครับ\s*\?|\?)")
_TOPICS: dict[Topic, re.Pattern[str]] = {
    # Not a bare "ยา": ยาย (grandma), ยาว, ยาก would count. Medicine phrases only.
    "medicine": re.compile(r"(กิน|ทาน|เรื่อง|ลืม)ยา|ยา(ตาม|ประจำ|เช้า|เย็น|ก่อน|หลัง|แล้ว|หรือ|วันนี้)"),
    "sleep": re.compile(r"นอน|หลับ"),
    "food": re.compile(r"กินข้าว|ทานข้าว|อาหาร|มื้อ"),
}
_LABEL: dict[Topic, str] = {
    "medicine": "ยา",
    "sleep": "การนอน",
    "food": "การกิน",
}
MAX_ASKS = 2  # medicine (1 + 1 gentle), sleep and food, per call
LATE_AI_TURNS = 6  # from here on the second, gentle medicine question is allowed


class Line(Protocol):
    @property
    def speaker(self) -> str: ...
    @property
    def text(self) -> str: ...


def _sentences(text: str) -> list[str]:
    return [
        s
        for s in re.split(r"(?<=[?!])\s+|\s{2,}|(?<=ครับ)\s+|(?<=คะ)\s+|(?<=ค่ะ)\s+", text)
        if s.strip()
    ]


def asked(history: Iterable[Line]) -> dict[Topic, int]:
    """Number of น้องหลาน's lines that ask about each topic (one line counts once per topic)."""
    counts: dict[Topic, int] = dict.fromkeys(_TOPICS, 0)
    for line in history:
        if line.speaker != "ai":
            continue
        questions = [s for s in _sentences(line.text) if _QUESTION.search(s)]
        for topic, pattern in _TOPICS.items():
            if any(pattern.search(q) for q in questions):
                counts[topic] += 1
    return counts


# The elder's next line after a medicine question that is about medicine at all (took it, not yet,
# forgot, has none): an answer. Feedback 30 Nov: "ยายไม่มียาให้กินหรอก" and she asked again.
_MED_ANSWER = re.compile(r"ยา(?!ย)|กินแล้ว|ทานแล้ว|ยังไม่ได้กิน|ลืม|ไม่มี")


def medicine_answered(pairs: list[tuple[str, str]]) -> bool:
    """True when the elder answered a medicine question (in any way) in this call."""
    for i, (speaker, text) in enumerate(pairs):
        if speaker != "ai":
            continue
        questions = [s for s in _sentences(text) if _QUESTION.search(s)]
        if not any(_TOPICS["medicine"].search(q) for q in questions):
            continue
        nxt = pairs[i + 1] if i + 1 < len(pairs) else None
        if nxt is not None and nxt[0] != "ai" and _MED_ANSWER.search(nxt[1]):
            return True
    return False


def guide_note(history: Iterable[Line]) -> str | None:
    """A short Thai instruction for the next reply, or None when nothing needs saying."""
    lines = list(history)
    counts = asked(lines)
    ai_turns = sum(1 for t in lines if t.speaker == "ai")
    notes: list[str] = []
    med = counts["medicine"]
    if med and medicine_answered([(t.speaker, t.text) for t in lines]):
        notes.append(
            "ผู้สูงอายุตอบเรื่องยาแล้ว ห้ามพูดหรือถามเรื่องยาอีกในสายนี้ (รวมถึงการไปรับยา) "
            "ให้บันทึก record_medication ตามคำตอบนั้น"
        )
    elif med == 1 and ai_turns < LATE_AI_TURNS:
        notes.append(
            "ถามเรื่องยาไปแล้ว ห้ามถามซ้ำตอนนี้ ให้คุยเรื่องที่ผู้สูงอายุเล่าต่อแบบเพื่อน "
            "ถ้ายังไม่ได้คำตอบ ถามซ้ำได้อีกครั้งเดียวแบบนุ่ม ๆ ตอนใกล้ลา"
        )
    elif med == 1:
        notes.append("ถ้ายังไม่ได้คำตอบเรื่องยา ถามซ้ำได้อีกครั้งเดียวแบบนุ่ม ๆ ก่อนลา")
    elif med >= MAX_ASKS:
        notes.append(
            "ถามเรื่องยาครบแล้ว ห้ามถามเรื่องยาอีกในสายนี้ "
            "ถ้ายังไม่ได้คำตอบชัด ให้ถือว่าไม่ได้ยืนยันเรื่องยา (record_medication เป็น unsure)"
        )
    for topic in ("sleep", "food"):
        if counts[topic] >= MAX_ASKS:
            notes.append(f"ถามเรื่อง{_LABEL[topic]}ไปแล้ว {counts[topic]} ครั้ง ห้ามถามเรื่องนี้อีกในสายนี้")
    return " · ".join(notes) or None
