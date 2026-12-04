"""How often น้องหลาน has asked each health check in this call, and a note that keeps her a companion.

Feedback 28 Nov (มายมิ้น): she asked about medicine every turn when the elder did not answer.
Rules (counted in code, not left to the prompt):
- medicine: ask once in the call, then at most once more, gently, near the end; then stop and the
  summary says the medicine was not confirmed (med_taken = None, "ไม่ได้ยืนยัน" on the card)
- sleep and food checks: at most 2 times per call
Danger-symptom questions (chest pain, breathing, ...) are never limited: safety comes first.
Copy of backend/app/domain/call_guide.py (the website's fallback uses that one); keep the two in step.
Here history is a list of (speaker, text) pairs.
"""

import re
from collections.abc import Iterable
from typing import Literal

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


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[?!])\s+|\s{2,}|(?<=ครับ)\s+|(?<=คะ)\s+|(?<=ค่ะ)\s+", text) if s.strip()]


def asked(history: Iterable[tuple[str, str]]) -> dict[Topic, int]:
    """Number of น้องหลาน's lines that ask about each topic (one line counts once per topic)."""
    counts: dict[Topic, int] = dict.fromkeys(_TOPICS, 0)
    for speaker, text in history:
        if speaker != "ai":
            continue
        questions = [s for s in _sentences(text) if _QUESTION.search(s)]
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


# ---- listen first (4 Dec, มายมิ้น: "ถามจี้เกินไป อยากให้ฟังเยอะๆ"). Same rules as
# backend/app/ai/listening.py, which also enforces them on what the model writes; keep alike.
TELLING_CHARS = 18
_CLOSING = re.compile(
    r"^(ก็)?(ดี|โอเค|เรื่อยๆ|เรื่อย ๆ|สบายดี|ปกติ|เหมือนเดิม|ไม่มีอะไร|อือ|อืม|อื้อ|จ้ะ|จ้า|ค่ะ|ครับ|"
    r"เออ|ใช่|ไม่|ไม่รู้|ไม่ได้ทำอะไร|ก็งั้นแหละ|ก็งั้นๆ|ก็งั้น ๆ)(นะ|แหละ|จ้ะ|จ้า|ค่ะ|ครับ|ๆ|\s)*$"
)
_ASKS_BACK = re.compile(
    r"(ไหม|มั้ย|หรือยัง|หรือเปล่า|รึเปล่า|บ้าง|อะไร|ยังไง|ทำไม|เมื่อไร|ที่ไหน|ใคร|เหรอ|หรอ)\s*(จ๊ะ|จ้ะ|ล่ะ|นะ)?\s*\??\s*$|\?"
)
_NEGATIVE = re.compile(
    r"ปวด|เจ็บ|ไม่สบาย|ป่วย|เหนื่อย|นอนไม่หลับ|เวียน|ไข้|ล้ม|เหงา|เศร้า|ตาย|ร้องไห้|ทุกข์|กลุ้ม|"
    r"เครียด|เสียใจ|คิดถึง|ไม่มีใคร|อยู่คนเดียว|ห่วง|กังวล|แย่|ลำบาก|เบื่อ|จากไป|โดนโกง|ทะเลาะ"
)


def _elder_since_ai(lines: list[tuple[str, str]]) -> str:
    said: list[str] = []
    for speaker, text in reversed(lines):
        if speaker == "ai":
            break
        said.insert(0, text)
    return " ".join(said).strip()


def listen_note(lines: list[tuple[str, str]]) -> str | None:
    """What the next reply should do with the elder's last words: listen, open a new topic, or
    keep the mood. None for the opening (it always asks how the elder is)."""
    if not any(speaker == "ai" for speaker, _ in lines):
        return None
    said = _elder_since_ai(lines)
    if not said:
        return None
    compact = re.sub(r"\s+", "", said)
    notes: list[str] = []
    if _CLOSING.match(said) or len(compact) <= 6:
        notes.append("ผู้สูงอายุตอบสั้นแบบจบเรื่อง ชวนคุยเรื่องใหม่ที่เบา ๆ ด้วยคำถามสั้น ๆ 1 คำถาม")
    elif _ASKS_BACK.search(said):
        notes.append("ผู้สูงอายุถามกลับ ตอบสั้น ๆ ตามจริงก่อน")
    elif len(compact) > TELLING_CHARS:
        recent = [t for sp, t in lines if sp == "ai"][-2:]
        if any(_QUESTION.search(q) for line in recent for q in _sentences(line)):
            notes.append("ผู้สูงอายุกำลังเล่าเรื่อง รอบนี้ห้ามถาม ให้ตอบรับหรือสะท้อนสิ่งที่เล่า 1 ประโยคสั้น ๆ")
        else:
            notes.append("ผู้สูงอายุกำลังเล่าเรื่อง ตอบรับหรือสะท้อนสั้น ๆ ถามได้ไม่เกิน 1 คำถามต่อจากเรื่องที่เล่า")
    if _NEGATIVE.search(said) and not re.search(r"(ไม่|บ่)(ได้)?(ปวด|เจ็บ|เหงา|เศร้า)", said):
        if _ASKS_BACK.search(said):  # a question first gets its answer (eval_health, 4 Dec)
            notes.append("ห้ามใช้คำดีใจ")
        else:
            notes.append("เรื่องที่เล่าไม่สบายใจหรือไม่สบาย ห้ามใช้คำดีใจ ตอบรับด้วยความเป็นห่วง")
    if notes:
        notes.append("ต้องพูดตอบอย่างน้อย 1 ประโยคเสมอ แม้จะเรียกเครื่องมือ")
    return " · ".join(notes) or None


def guide_note(history: Iterable[tuple[str, str]]) -> str | None:
    """A short Thai instruction for the next reply, or None when nothing needs saying."""
    lines = list(history)
    counts = asked(lines)
    ai_turns = sum(1 for speaker, _ in lines if speaker == "ai")
    notes: list[str] = []
    listen = listen_note(lines)
    if listen:
        notes.append(listen)
    med = counts["medicine"]
    if med and medicine_answered(lines):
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
