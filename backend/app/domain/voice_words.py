"""น้องหลาน's words for the voice the family picked (2 Dec): a male voice says "ผม"/"ครับ", a female
voice says "หนู"/"ค่ะ" (questions "คะ"). The default is male (team decision 21 Nov).

fix_endings() is a safety net on what the model writes: it turns the other gender's polite
endings (and the pronoun in its common spots) into the chosen one, so the voice and the words
always match. The fixed lines (1669/1323, intro, fallbacks) are written per gender, not fixed.
"""

import re
from dataclasses import dataclass
from typing import Literal

Gender = Literal["male", "female"]
DEFAULT_GENDER: Gender = "male"


@dataclass(frozen=True)
class Words:
    me: str  # ผม / หนู
    end: str  # ending of a statement: ครับ / ค่ะ
    q: str  # ending of a question: ครับ / คะ
    na: str  # นะครับ / นะคะ


WORDS: dict[Gender, Words] = {
    "male": Words(me="ผม", end="ครับ", q="ครับ", na="นะครับ"),
    "female": Words(me="หนู", end="ค่ะ", q="คะ", na="นะคะ"),
}


def as_gender(value: object) -> Gender:
    return "female" if value == "female" else "male"


def words(gender: object) -> Words:
    return WORDS[as_gender(gender)]


# A question word right before the ending: the female ending is "คะ", not "ค่ะ".
_QUESTION_BEFORE = (
    r"(?:ไหม|มั้ย|หรือยัง|หรือเปล่า|รึเปล่า|บ้าง|อะไร|ยังไง|อย่างไร|เมื่อไร|เมื่อไหร่|ที่ไหน|ไหน|"
    r"เหรอ|หรอ|ใช่ไหม|ใช่มั้ย|กี่|ทำไม|ใคร|หรือ)"
)
_END = r"(?=$|[\s?!.,…\"'”)])"
# The pronoun everywhere ("ให้ผมฟัง" has no space), except where the word means something else:
# ผม = hair ("สระผม", "ผมหงอก"), หนู = a mouse ("ตัวหนู", "หนูวิ่ง").
_HAIR = re.compile(r"(?<!สระ)(?<!ตัด)(?<!หวี)(?<!ย้อม)(?<!เส้น)(?<!ทำ)ผม(?!ร่วง|หงอก|ยาว|สั้น|ขาว|ดำ|บาง)")
_MOUSE = re.compile(r"(?<!ตัว)(?<!ลูก)(?<!จับ)(?<!เห็น)(?<!มี)หนู(?!วิ่ง|กัด|แทะ|ตัว|นา|ท่อ|ใน)")


def fix_endings(text: str, gender: object) -> str:
    """The text with the chosen gender's endings and pronoun (see the module docstring)."""
    if as_gender(gender) == "male":
        text = re.sub(r"นะคะ" + _END, "นะครับ", text)
        text = re.sub(r"(ค่ะ|คะ)" + _END, "ครับ", text)
        text = re.sub(r"ค่ะ", "ครับ", text)  # "ค่ะ" is never part of another word
        return _MOUSE.sub("ผม", text)
    text = re.sub(r"นะครับ" + _END, "นะคะ", text)
    text = re.sub(r"(" + _QUESTION_BEFORE + r"\s?)ครับ" + _END, r"\1คะ", text)
    text = re.sub(r"ครับ", "ค่ะ", text)
    return _HAIR.sub("หนู", text)


def wrong_words(text: str, gender: object) -> list[str]:
    """The other gender's words found in the text (for tests and evals)."""
    bad = ("ผม", "ครับ") if as_gender(gender) == "female" else ("หนู", "ค่ะ")
    return [w for w in bad if w in text]
