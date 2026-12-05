"""น้องหลาน listens first (มายมิ้น, 4 Dec: "AI ถามจี้เกินไป อยากให้ฟังเยอะๆ ถ้ายายเงียบค่อยถาม").

Principles from the CareCall research (docs/CARECALL-PRINCIPLES.md), written as rules in code so
they do not depend on the model:

- While the elder is telling a story, น้องหลาน acknowledges or reflects it in one sentence and
  does not ask. At most 1 question in any 3 of its replies while the elder keeps telling.
- A new question only when the elder went quiet, answered short and closed the topic ("ก็ดี",
  "อือ"), asked something back, or said a danger word (the safety lines are never touched).
- The acknowledgement matches the mood: after something sad, painful or worrying, never a happy
  word ("ดีใจ", "ดีจัง", "เยี่ยม").
- No acknowledgement twice in one call.

Pure functions over the transcript; the agent gets the same rules as a note (agent/guide.py) and
live_call applies them to whatever the model wrote.
"""

import re
from collections.abc import Sequence

from app.domain.models import TranscriptTurn
from app.domain.voice_words import Gender, as_gender

QUESTION_WINDOW = 3  # at most 1 question in any 3 replies while the elder keeps telling
TELLING_CHARS = 18  # an elder line longer than this (no spaces) is telling something

# A short reply that closes the topic: time for น้องหลาน to open a new one.
_CLOSING = re.compile(
    r"^(ก็)?(ดี|โอเค|เรื่อยๆ|เรื่อย ๆ|สบายดี|ปกติ|เหมือนเดิม|ไม่มีอะไร|อือ|อืม|อื้อ|จ้ะ|จ้า|ค่ะ|ครับ|"
    r"เออ|ใช่|ไม่|ไม่รู้|ไม่ได้ทำอะไร|ก็งั้นแหละ|ก็งั้นๆ|ก็งั้น ๆ)"
    r"(นะ|แหละ|จ้ะ|จ้า|ค่ะ|ครับ|ๆ|\s)*$"
)
# The elder asks น้องหลาน something.
_ASKS_BACK = re.compile(
    r"(ไหม|มั้ย|หรือยัง|หรือเปล่า|รึเปล่า|บ้าง|อะไร|ยังไง|ทำไม|เมื่อไ(?:ร|หร่)|ที่ไหน|ใคร|เหรอ|หรอ)\s*(จ๊ะ|จ้ะ|ล่ะ|นะ)?\s*\??\s*$|\?"
)
# A question in น้องหลาน's own line (same endings as live_call.is_question, anywhere in a sentence).
_AI_ASKS = re.compile(
    r"(ไหม|มั้ย|หรือยัง|หรือเปล่า|รึเปล่า|บ้าง|อะไร|ยังไง|เมื่อไ(?:ร|หร่)|ที่ไหน)\s*(ครับ|คะ)?\s*[?]?\s*$|\?\s*$"
)
# Sad, painful or worrying (the same family of words as the page's moodOf "bad").
NEGATIVE = re.compile(
    r"ปวด|เจ็บ|ไม่สบาย|ป่วย|เหนื่อย|นอนไม่หลับ|เวียน|ไข้|ล้ม|เหงา|เศร้า|ตาย|ร้องไห้|ทุกข์|กลุ้ม|"
    r"เครียด|เสียใจ|คิดถึง|ไม่มีใคร|อยู่คนเดียว|ห่วง|กังวล|แย่|ลำบาก|เบื่อ|หาย(ไป|หมด)|จากไป|โดนโกง|ทะเลาะ"
)
# Happy words that must not answer a sad line.
HAPPY = re.compile(r"ดีใจ|ดีจัง|เยี่ยม|สุดยอด|น่าสนุก|สนุกจัง|น่ารักจัง|ยินดีด้วย|เก่งมาก|ดีมาก")

# Short reflections น้องหลาน may say instead of a question (no model needed). Each is said at
# most once per call. {r} = the polite ending.
_REFLECT: dict[str, list[str]] = {
    "general": ["อือ เข้าใจเลย{r}", "{me}ฟังอยู่นะ{r}", "เล่าต่อได้เลยนะ{r}", "อืม เข้าใจแล้ว{r}"],
    "bad": ["ฟังแล้วเป็นห่วงเลย{r}", "คงไม่สบายใจเลยนะ{r}", "{me}รับฟังอยู่นะ{r}", "เหนื่อยเลยนะ{r}"],
}
_WORDS: dict[Gender, dict[str, str]] = {
    "male": {"me": "ผม", "r": "ครับ"},
    "female": {"me": "หนู", "r": "ค่ะ"},
}


def _compact(text: str) -> str:
    return re.sub(r"\s+", "", text)


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=ครับ)\s+|(?<=ค่ะ)\s+|(?<=คะ)\s+|(?<=[?!.])\s+", text.strip())
    return [p.strip() for p in parts if p.strip()]


def asks(line: str) -> bool:
    """True when one of น้องหลาน's sentences in this line is a question."""
    return any(_AI_ASKS.search(s) for s in _sentences(line))


def elder_since_ai(history: Sequence[TranscriptTurn]) -> str:
    """Everything the elder said after น้องหลาน last spoke."""
    said: list[str] = []
    for t in reversed(history):
        if t.speaker == "ai":
            break
        if t.speaker == "elder":
            said.insert(0, t.text)
    return " ".join(said).strip()


def closes_topic(said: str) -> bool:
    return bool(_CLOSING.match(said.strip())) or len(_compact(said)) <= 6


def asks_back(said: str) -> bool:
    return bool(_ASKS_BACK.search(said.strip()))


def is_telling(said: str) -> bool:
    """The elder is telling something: a longer line that does not close the topic or ask."""
    return len(_compact(said)) > TELLING_CHARS and not closes_topic(said) and not asks_back(said)


def negative(said: str) -> bool:
    return bool(NEGATIVE.search(said)) and not re.search(r"(ไม่|บ่)(ได้)?(ปวด|เจ็บ|เหงา|เศร้า)", said)


def questions_in_last(history: Sequence[TranscriptTurn], replies: int) -> int:
    """How many of น้องหลาน's last `replies` lines asked something."""
    ai = [t.text for t in history if t.speaker == "ai"]
    return sum(1 for line in ai[-replies:] if asks(line))


def listen_only(history: Sequence[TranscriptTurn]) -> bool:
    """True when this reply must not ask: the elder is telling a story and น้องหลาน already asked
    in one of its last 2 replies (so at most 1 question in any 3 replies while the elder tells)."""
    if not any(t.speaker == "ai" for t in history):
        return False  # the opening always asks how the elder is
    said = elder_since_ai(history)
    if not said or not is_telling(said):
        return False
    return questions_in_last(history, QUESTION_WINDOW - 1) >= 1


def said_before(history: Sequence[TranscriptTurn]) -> set[str]:
    """Every sentence น้องหลาน already said in this call (an acknowledgement is never repeated)."""
    out: set[str] = set()
    for t in history:
        if t.speaker == "ai":
            out.update(_compact(s) for s in _sentences(t.text))
    return out


def reflection(history: Sequence[TranscriptTurn], gender: object = "male") -> str:
    """A short acknowledgement of the right mood that was not said yet in this call."""
    g = as_gender(gender)
    mood = "bad" if negative(elder_since_ai(history)) else "general"
    used = said_before(history)
    # "นะ{r}" is "นะคะ" in the female voice, never "นะค่ะ" (5 Dec replay)
    pool = [line.format(**_WORDS[g]).replace("นะค่ะ", "นะคะ") for line in _REFLECT[mood]]
    for line in pool:
        if _compact(line) not in used:
            return line
    return pool[-1]


def keep_sentence(sentence: str, no_question: bool, sad: bool, used: set[str]) -> bool:
    """Whether one sentence of the model's reply may be spoken under the listening rules.
    Safety lines (1669 / 1323) are never passed here."""
    key = _compact(sentence)
    if no_question and _AI_ASKS.search(sentence):
        return False
    if sad and HAPPY.search(sentence):
        return False
    # The same acknowledgement twice in one call sounds like a machine (short lines only: a
    # longer sentence that repeats is the model's own business).
    return not (len(key) <= 24 and key in used)


def apply(
    text: str, history: Sequence[TranscriptTurn], gender: object = "male", urgent: str | None = None
) -> str:
    """The listening rules on a whole reply (the non-streamed paths): drop a question while the
    elder is telling, happy words after a sad line and repeated acknowledgements. If nothing is
    left, a short reflection of the right mood. Never after an urgent word: safety comes first."""
    if urgent or not any(t.speaker == "ai" for t in history):
        return text
    no_q = listen_only(history)
    sad = negative(elder_since_ai(history))
    used = said_before(history)
    kept = [s for s in _sentences(text) if keep_sentence(s, no_q, sad, used)]
    return " ".join(kept) if kept else reflection(history, gender)
