"""Call state for a smooth, CareCall-style call (มายมิ้น, 5 Dec): the code decides the phase of the
call and the health checklist; the model only words a natural line for that phase.

Worked out from the transcript every turn (the website sends the whole history; nothing is
stored), so the same history always gives the same state.

- phase: greeting -> chat -> health_weave -> closing
  - greeting: น้องหลาน has not answered the elder yet (the intro + the opening line)
  - chat: before the elder's 2nd answer, no health or medicine question
  - health_weave: ask only items still unknown, 1 health question per reply at most, and at most
    MAX_HEALTH_ASKS direct health questions per call
  - closing: time is up (~4 minutes, counted in replies), the checklist is enough, or the elder
    wants to hang up
- checklist (5 items): food / sleep / medicine / symptom / mood, known or unknown. What the
  elder tells by herself counts ("กินข้าวต้มแล้ว" -> food known) and is not asked again. Unknown at
  the end of the call = "ไม่ทราบ" (green is the default, docs/TRIAGE-CRITERIA.md).
- refused topics: the elder brushed a topic off ("ถามอีกแล้ว ไม่อยากตอบ") -> never asked again in
  this call; a short sorry and a new topic. Not evidence for yellow.
- acknowledgements: the opening words of น้องหลาน's last 3 replies; the next one must differ.
- topic (5 Dec, round 5, revised the same day after the บัวลอย test: 5-6 rounds on one topic was
  too long): the story she is telling and how many follow-up questions น้องหลาน asked on it. At most
  MAX_FOLLOW_UPS (2), then a bridge to a nearby topic not talked about yet (routine, food, family,
  the past, community, likes), using a word of the old one. 2 short answers in a row also move on.
  No health question during those 2 follow-ups (unless she speaks of being unwell herself; danger
  words are red in code anyway).
- example-only words: the prompt's examples (ควาย, ผักบุ้ง, บัวลอย, ขนมชั้น, เจ้าทุย) are how to talk,
  not anyone's life: never said unless the elder said them first.

Danger words skip all of this (red_flags.py and live_call: 1669 first, safety questions are never
dropped). This module has no app imports, so the agent's eval (LarnTorHaCloud) loads this file.
"""

import difflib
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

Phase = Literal["greeting", "chat", "health_weave", "closing"]
Item = Literal["food", "sleep", "medicine", "symptom", "mood"]
ITEMS: tuple[Item, ...] = ("food", "sleep", "medicine", "symptom", "mood")
LABEL: dict[Item, str] = {
    "food": "กินข้าว",
    "sleep": "การนอน",
    "medicine": "ยา",
    "symptom": "อาการไม่สบาย",
    "mood": "อารมณ์",
}

CHAT_ELDER_TURNS = 2  # the elder answers at least twice before any health question
MAX_HEALTH_ASKS = 2  # direct health questions per call (what she tells herself is free)
CLOSE_AI_TURNS = 12  # ~4 minutes: one exchange is ~20 s on a real phone (30 Nov test calls)
CLOSE_GRACE = 3  # replies past CLOSE_AI_TURNS kept open while she asks something back
ENOUGH_AI_TURNS = 8  # and from here on, a checklist that is mostly known closes the call
ENOUGH_KNOWN = 4
LONG_TELLING = 40  # an elder line longer than this (no spaces) is a story: listen, do not ask
RECENT_ACKS = 3
MAX_FOLLOW_UPS = 2  # follow-up questions on one topic, then a bridge to a new one (มายมิ้น 5 Dec)
SHORT_TO_SWITCH = 2  # short answers in a row ("อืม", "ก็งั้น") before a new topic
MAX_SENTENCES = 2  # a normal reply (5 Dec): acknowledge + hand the topic back; not the goodbye

# ---------------------------------------------------------------- what the elder says

# What the elder tells about each item (any mention makes it known; "ไม่ได้กิน" is known too).
_TOLD: dict[Item, re.Pattern[str]] = {
    "food": re.compile(
        r"ข้าว|อาหาร|มื้อ|หิว|อิ่ม|แกง|ต้ม|ผัด|ทอด|ปลา|โจ๊ก|ก๋วยเตี๋ยว|ส้มตำ|ขนม|ผลไม้|"
        r"(กิน|ทาน|กิ๋น)(?!ยา)(แล้ว|อยู่|ไป|มา|ได้|ไม่|น้อย|เยอะ|อร่อย|ข้าว)"
    ),
    "sleep": re.compile(r"นอน|หลับ|ตื่น|ฝัน|ง่วง"),
    "medicine": re.compile(r"ยา(?!ย|ว|ก|ม)|ลืมกิน"),
    "symptom": re.compile(
        r"ปวด|เจ็บ|ไข้|ไอ|เวียน|ไม่สบาย|สบายดี|แข็งแรง|ป่วย|เมื่อย|มึน|จาม|ท้องเสีย|ท้องผูก|"
        r"หายแล้ว|ไม่เป็นไร|ปกติดี|บ่เป็นหยัง|สบายดีบ่"
    ),
    "mood": re.compile(
        r"เหงา|เศร้า|เบื่อ|ดีใจ|สนุก|มีความสุข|สบายใจ|กลุ้ม|เครียด|คิดถึง|หัวเราะ|ขำ|555|"
        r"เพลิน|ม่วน|ชื่นใจ|ใจดี|ห่วง|กังวล|ท้อ|ร้องไห้"
    ),
}
# The elder wants to end the call (not "เท่านี้ก่อน" said about a story: whole short phrases only).
_WANTS_END = re.compile(
    r"(วาง|วางสาย)(ก่อน|แล้ว|นะ)|แค่นี้(ก่อน)?(นะ|จ้ะ|จ้า|ละ)|เท่านี้(ก่อน)?(นะ|จ้ะ|จ้า|ละ)|"
    r"ไปก่อน(นะ|จ้ะ|จ้า)|ไว้คุยกันใหม่|ไว้ค่อยคุย|พรุ่งนี้ค่อยคุย|ต้องไปแล้ว|ขอไปทำ|จะไปทำ.{0,12}ก่อน|"
    # she asks to stop: น้องหลาน says goodbye (b39: it may only hang up in the closing phase)
    r"ไม่อยากคุยแล้ว|พอแค่นี้|หยุดโทร|ไม่ต้องโทร|วางเถอะ|วางได้แล้ว"
)
# Brushing a question off: annoyed, does not want to answer, asked too often.
_REFUSE = re.compile(
    r"ไม่อยาก(คุย|ตอบ|พูด|บอก)|ไม่ต้องถาม|อย่าถาม|เลิกถาม|ถามทำไม|ถามอยู่ได้|ถามอีกแล้ว|ถามบ่อย|"
    r"ถามทุกวัน|รำคาญ|น่ารำคาญ|พอแล้ว(เรื่อง|ไม่)|ไม่บอก|เรื่องของ(ยาย|ฉัน|ข้า|แม่)|ช่างมัน|"
    r"บ่อยาก(เว้า|ตอบ)|บ่ต้องถาม"
)
# Just a sound of listening ("อืม", "จ้ะ"): no new question right after it (5 Dec).
_MINIMAL = re.compile(
    r"^(อืม+|อือ+|อื้อ+|อ้อ|อ๋อ|เออ|ฮื่อ|ฮึ|จ้ะ|จ้า|ค่ะ|คะ|ครับ|ใช่|เหรอ|หรอ)(\s*(จ้ะ|จ้า|ค่ะ|ครับ|นะ|ๆ))*\s*[.…]*$"
)
# A question word anywhere ("ไปทำอะไรที่วัดครับ"): after a bare "อืม" no question at all.
_ANY_QUESTION = re.compile(r"ไหม|มั้ย|หรือยัง|หรือเปล่า|รึเปล่า|อะไร|ยังไง|เมื่อไ(?:ร|หร่)|ที่ไหน|ใคร|กี่|บ้าง|\?")
# The elder asks น้องหลาน something back (same idea as listening._ASKS_BACK).
# "แกงส้มบ้าง" is a statement: "บ้าง" asks only after a question word ("หลานทำอะไรบ้าง").
_ASKS_BACK = re.compile(
    r"(ไหม|มั้ย|หรือยัง|หรือเปล่า|รึเปล่า|(อะไร|ไหน|ยังไง|ใคร)\S{0,10}บ้าง|อะไร|ยังไง|ทำไม|"
    r"เมื่อไ(?:ร|หร่)|ที่ไหน|ใคร|เหรอ|หรอ)"
    r"\s*(จ๊ะ|จ้ะ|ล่ะ|นะ|ลูก|หลาน)?\s*\??\s*$|\?"
)
# How น้องหลาน calls the elder between the greeting and the goodbye (5 Dec): the full name
# ("ยายสำลี") only then, "คุณยาย" in between.
_KIN_SHORT = (
    ("คุณยาย", "คุณยาย"),
    ("คุณตา", "คุณตา"),
    ("แม่ใหญ่", "แม่ใหญ่"),
    ("พ่อใหญ่", "พ่อใหญ่"),
    ("แม่อุ้ย", "แม่อุ้ย"),
    ("พ่ออุ้ย", "พ่ออุ้ย"),
    ("ยาย", "คุณยาย"),
    ("ตา", "คุณตา"),
    ("ป้า", "คุณป้า"),
    ("ลุง", "คุณลุง"),
)


def short_address(full: str | None) -> str | None:
    """ "ยายสำลี" -> "คุณยาย". None when there is nothing shorter (no kin word, or the kin word
    alone): then the name is used as it is."""
    name = (full or "").strip()
    for kin, short in _KIN_SHORT:
        if name.startswith(kin) and len(name) > len(kin):
            return short
    return None


def tidy(text: str, st: "CallState", full: str | None) -> str:
    """What น้องหลาน says is always: without a medicine name, with the right name for the phase,
    and without quote marks (5 Dec review: 'มากเลย" เสียง…' echoed her words with a stray ")."""
    return _QUOTES.sub("", fix_name(strip_med_names(text), st, full))


_QUOTES = re.compile(r'["“”„]')


def fix_name(text: str, st: "CallState", full: str | None) -> str:
    """Between the greeting and the goodbye the full name becomes the short form."""
    short = short_address(full)
    if not full or not short or st.phase in ("greeting", "closing"):
        return text
    return re.sub(r"(คุณ)?" + re.escape(full.strip()), short, text)


# Praise (5 Dec, CareCall "the art of talking"): from the heart and specific, at most once in any
# 3 replies, never bare ("เก่งมากเลยครับ" alone).
_PRAISE = re.compile(r"เก่ง|เยี่ยม|สุดยอด|ขยัน|ภูมิใจ|นับถือ|ยอดเยี่ยม")
PRAISE_WINDOW = 3
# The elder tells she is unwell (not a danger word: those are red, red_flags.py): sympathy first,
# then a gentle question ("ได้ไปให้หมอที่อนามัยดูหรือยังครับ"); asking about it follows her lead.
_AILMENT = re.compile(r"ปวด|เจ็บ|เมื่อย|ไม่สบาย|บ่สบาย|ไข้|ไอ|เวียน|นอนไม่หลับ|ท้องผูก|ท้องเสีย|เหนื่อย|ชา|บวม")
_NOT_AILMENT = re.compile(r"(ไม่|บ่)(ได้|ค่อย)?(ปวด|เจ็บ|เมื่อย|เป็นอะไร)|หายแล้ว|หายดี")

# A tag question that confirms a feeling ("…คงภูมิใจใช่ไหมครับ", "…เนอะ"): a reflection, not the
# hand-back question of the reply.
_TAG_Q = re.compile(r"(ใช่ไหม|ใช่มั้ย|เนอะ|เนาะ|นะ|ล่ะ)\s*(ครับ|คะ|ค่ะ|จ๊ะ)?\s*[?]?\s*$")
# A list of danger symptoms asked at once ("เวียนหัวมาก ปวดหัวรุนแรง หรือแขนขาอ่อนแรงไหม"): feels
# like a check; only when the elder said one of them herself (danger words are red in code anyway).
_DANGER_TERMS = ("เวียนหัว", "ปวดหัว", "อ่อนแรง", "พูดไม่ชัด", "เจ็บหน้าอก", "แน่นหน้าอก", "หายใจ")
_GOODBYE = re.compile(r"โทรมาใหม่|โทรมาคุยใหม่")
# The end of "พรุ่งนี้…โทรมาใหม่นะครับ" inside a sentence: anything glued after it is cut.
_GOODBYE_END = re.compile(r"โทรมา(คุย)?ใหม่\S{0,4}?(นะครับ|นะคะ|ครับ|ค่ะ|คะ)")
# Medicine names (§00.2): น้องหลาน says only "ยา", even after the elder named it ("ยาเบาหวาน").
_MED_NAME = re.compile(
    r"ยา(ความดัน|เบาหวาน|หัวใจ|ไขมัน|คอเลสเตอรอล|ไทรอยด์|พารา\S*|แก้ปวด|นอนหลับ|ลดน้ำตาล|ลดความดัน|"
    r"ละลายลิ่มเลือด|ขยายหลอดเลือด|ขับปัสสาวะ|โรคกระเพาะ|ลดกรด|แก้อักเสบ|ฆ่าเชื้อ|ปฏิชีวนะ)"
)
# Comforting words that may read as "no need to see a doctor" (agent prompt, safety): never said.
_FALSE_COMFORT = re.compile(r"ไม่เป็นไร|สบายใจได้|ไม่ต้องห่วง|ไม่ต้องกังวล|ปลอดภัยแล้ว")
# A reminder to take the medicine ("อย่าลืมกินยานะครับ"): once per call.
_MED_REMIND = re.compile(r"(อย่าลืม|ลืม|ต้อง|ควร)?(กิน|ทาน)ยา")


# "ยา" the medicine, not ยาย / พยายาม / ยาว / ยาก / ยาม / สวนยาง.
_MED_WORD = re.compile(r"(?<!พ)ยา(?![ยวกมง])")
# Times and amounts a model likes to add to a medicine line ("กินยาตอนบ่ายโมงด้วยไหม", 5 Dec):
# never said unless the elder said that word herself, even in a question.
_MED_DETAIL = re.compile(
    r"\d+|[๐-๙]+|โมง|ทุ่ม|เที่ยง|เช้า|บ่าย|เย็น|ค่ำ|ก่อนนอน|หลังอาหาร|ก่อนอาหาร|หลังข้าว|ก่อนข้าว|"
    r"มื้อ|เม็ด|ช้อน|วันละ|ครั้งละ|หนึ่ง|สอง|สาม|สี่|ห้า|หก|เจ็ด|แปด|เก้า|สิบ"
)


# "กินยาเรียบร้อยแล้วนะครับ": a statement that she took it.
_MED_TAKEN = re.compile(r"(กิน|ทาน)ยา\S{0,12}(แล้ว|เรียบร้อย)")


def made_up_med_detail(sentence: str, elder_text: str) -> bool:
    """A medicine line with a time or amount the elder never said ("ตอนบ่ายโมง"), or saying she
    took it when she never spoke of medicine ("กินแล้ว" -> "กินยาเรียบร้อยแล้วนะครับ", 5 Dec)."""
    compact = _compact(sentence)
    if not _MED_WORD.search(compact):
        return False
    asking = is_question(sentence) or bool(_ANY_QUESTION.search(sentence))
    if not asking and _MED_TAKEN.search(compact) and not _MED_WORD.search(elder_text):
        return True
    return any(m.group(0) not in elder_text for m in _MED_DETAIL.finditer(compact))


def leaks_example(sentence: str, st: "CallState") -> bool:
    """A word that is only in the prompt's examples (ควาย, ผักบุ้ง, …) and this elder never said
    (nor is it in her memory from earlier calls). Not in the greeting: an opening from her
    memory may name it (the agent checks the memory)."""
    if st.phase == "greeting":
        return False
    compact = _compact(sentence)
    return any(
        w in compact and w not in st.elder_text and w not in st.ai_text and w not in st.memory_text
        for w in EXAMPLE_ONLY
    )


def strip_med_names(text: str) -> str:
    """ "อย่าลืมกินยาเบาหวานนะครับ" -> "อย่าลืมกินยานะครับ"."""
    return _MED_NAME.sub("ยา", text)


# She has not seen a doctor and will wait ("ยังไม่ได้ไป", "รอให้หายเอง"): one gentle nudge.
_NO_DOCTOR = re.compile(r"ยังไม่ได้ไป|ไม่ได้ไปหาหมอ|ยังไม่ไป|รอให้(มัน)?หายเอง|เดี๋ยว(ก็)?หาย|ไม่อยากไปหาหมอ")


def asks_something(sentence: str) -> bool:
    """A real question to hand the topic back ("…ปลูกกินเอง หรือปลูกขายด้วยครับ"), not a tag
    question that only confirms a feeling ("…คงภูมิใจใช่ไหมครับ")."""
    asking = is_question(sentence) or _ANY_QUESTION.search(sentence) or "หรือ" in sentence
    return bool(asking) and not is_tag_question(sentence)


# "…ใช่ไหมครับ" only confirms when it guesses a feeling ("คงภูมิใจใช่ไหมครับ"); "ต้องตื่นแต่เช้ามืด
# เลยใช่ไหมครับ" asks her something real (story eval, 5 Dec round 5).
_FEELING_GUESS = re.compile(r"คง|ภูมิใจ|ดีใจ|สนุก|อบอุ่น|ชื่นใจ|มีความสุข|อร่อย|เพลิน|น่ารัก")


def is_tag_question(sentence: str) -> bool:
    s = sentence.strip()
    if not _TAG_Q.search(s) or re.search(r"(อะไร|ยังไง|ไหน|ใคร|กี่|เมื่อไ(?:ร|หร่)|หรือ)", s):
        return False
    return not re.search(r"(ใช่ไหม|ใช่มั้ย)\s*(ครับ|คะ|ค่ะ|จ๊ะ)?\s*[?]?\s*$", s) or bool(
        _FEELING_GUESS.search(s)
    )


# น้องหลาน never says by itself that it misheard (b39 test, 5 Dec): a line with meaning goes on as
# said, a line without meaning gets the fixed line from the code (live_call.repeat_please).
_MISHEARD = re.compile(r"ฟังไม่(ค่อย)?ชัด|ได้ยินไม่(ค่อย)?ชัด|ฟังไม่ทัน|ไม่ค่อยได้ยิน|ได้ยินไม่ถนัด|พูดอีก(ที|ครั้ง)|พูดใหม่")
# A flat filler answer to a short reply ("อ๋อ อย่างนี้นี่เองค่ะ" to "สุขภาพดี"): never.
_FLAT = re.compile(r"อย่างนี้นี่เอง|แบบนี้นี่เอง")
# A good short answer ("สุขภาพดี", "สบายดีจ้ะ"): glad, specifically, then keep the talk going.
_GOOD_NEWS = re.compile(r"สุขภาพดี|สบายดี|แข็งแรง|ปกติดี|ไม่เป็นอะไร|บ่เป็นหยัง|ดีจ้ะ|ดีจ้า|ก็ดี")
# An invitation to tell more without a question ("เล่าต่อได้เลยครับ"); no fixed line is ever added
# (5 Dec: the forced question and "เล่าให้ผมฟังอีกหน่อยได้ไหมครับ" are gone).
_INVITE = re.compile(r"เล่า\S{0,8}ฟัง|เล่าต่อ|ไม่รีบ|ได้เรื่อย")

# b39 test (ตาทองดี): talk about the line or the elder's silence ("วันนี้เงียบๆ หน่อยนะครับ",
# "เสียงชัดดีครับ") is never said.
_VOICE_TALK = re.compile(
    r"เสียง(ชัด|ไม่ชัด|ดัง|เบา|ขาด|แตก)|ได้ยินชัด|ฟังชัด|(วันนี้|ดู|คุณ\S{0,6})เงียบ|เงียบ ?ๆ ?(หน่อย|จัง|ไป)"
)
# Greetings and line checks ("อือ ฮัลโหล ได้ยินไหม") are not a life story turn.
_SMALL_TALK = re.compile(
    r"ฮัลโหล|ได้ยินไหม|ได้ยินมั้ย|ได้ยินบ่|ใครนะ|ใครพูด|สวัสดี|ว่าไง|อือ|อืม|ครับ|ค่ะ|จ้ะ|จ้า|จ๊ะ|นะ"
)
# The elder criticises the talk ("เอไอตอบห้วนไหม", "ถามแต่ยา"): a short sincere sorry, no excuse.
_CRITIC = re.compile(r"ห้วน|ถามแต่|ถามอยู่นั่น|ไม่ฟัง|ไม่ตั้งใจ|น่าเบื่อ|พูดไม่รู้เรื่อง|ถามซ้ำ|ถามบ่อย")
# A short how-are-you answer ("สบายดี", "ก็ดี") tells nothing about her life (b41 replay: it
# counted, so the health questions came one round early).
_STATUS_ONLY = re.compile(r"(ก็)?(สบายดี|ดี|ปกติ(ดี)?|เรื่อย ?ๆ|เหมือนเดิม|ไม่เป็นไร|บ่เป็นหยัง)(แหละ|อยู่)?")
# A short answer that ends a story ("อืม", "ก็งั้น", "ไม่รู้สิ"): two in a row -> a new topic.
_SHORT_ANSWER = re.compile(
    r"(ก็)?(งั้น|งั้นๆ|อย่างงั้น|เรื่อยๆ|เหมือนเดิม|ไม่รู้(สิ|ซิ|เหมือนกัน)?|ไม่มีอะไร|ไม่ค่อย|นิดหน่อย|"
    r"แค่นั้น|เท่านั้น|ทั่วไป|ธรรมดา|ไม่แน่ใจ|ใช่|ไม่ใช่|ได้|ไม่ได้|มี|ไม่มี|ดี|ก็ดี|โอเค)"
    r"(แหละ|น่ะ|นะ|ล่ะ|อยู่|หรอก|เลย)*"
)
# She opens a new story herself ("อ้อ แล้วก็…", "อีกเรื่อง…"): the topic starts over.
_NEW_TOPIC = re.compile(r"^(อ้อ ?(จริง ?ๆ|นี่)|เออ ?นี่|ว่าแต่|อีกเรื่อง|อีกอย่าง|เปลี่ยนเรื่อง|ส่วนเรื่อง|แล้วก็นะ)")
# Fillers around the topic label ("ก็ทำขนมอยู่จ้ะ" -> "ทำขนม").
_LABEL_HEAD = re.compile(r"^(ใช่|ก็|ช่วงนี้|ตอนนี้|วันนี้|อ้อ|เออ|อือ|อืม|นี่|แล้วก็|ยาย|ตา)+")
_LABEL_TAIL = re.compile(r"(อยู่|อยู่น่ะ|แหละ|น่ะ|นะ|จ้ะ|จ้า|จ๊ะ|ค่ะ|ครับ|หลาน|ลูก)+$")
# The question ladder on one story (มายมิ้น 5 Dec): what -> how -> who -> the past -> feelings.
Step = Literal["what", "how", "who", "past", "feeling"]
LADDER: tuple[Step, ...] = ("what", "how", "who", "past", "feeling")
STEP_LABEL: dict[Step, str] = {
    "what": "อะไร (เช่น ทำอะไร มีอะไรบ้าง กี่ตัว)",
    "how": "ยังไง (เช่น ทำยังไง ยากไหม ใช้เวลานานไหม)",
    "who": "ใคร (เช่น ทำให้ใคร ทำกับใคร ใครชอบ)",
    "past": "เรื่องเล่าความหลัง (เช่น หัดมาจากใคร เริ่มตั้งแต่เมื่อไร ตอนเด็ก ๆ เป็นยังไง)",
    "feeling": "ความรู้สึก (เช่น ชอบตรงไหน ทำแล้วสนุกไหม ภูมิใจไหม)",
}
_STEP_ASK: dict[Step, re.Pattern[str]] = {
    "what": re.compile(r"อะไร|กี่(ตัว|อย่าง|ชนิด|ถาด|ไร่|ต้น|คน)|มีเยอะไหม"),
    "how": re.compile(r"ยังไง|อย่างไร|ทำไง|วิธี|แบบไหน|ยากไหม|นานไหม|เหนื่อยไหม"),
    "who": re.compile(r"ใคร"),
    "past": re.compile(r"ตอนเด็ก|สมัย|เมื่อก่อน|แต่ก่อน|ตั้งแต่|หัด|เริ่ม|กี่ปี|ครั้งแรก|เคย|มานาน"),
    "feeling": re.compile(r"รู้สึก|ชอบ|ภูมิใจ|สนุก|มีความสุข|ดีใจ|ชื่นใจ|เพลิน|คิดถึง"),
}
# Mood words that make a question a mood check even inside her story ("เหงาไหม").
_MOOD_CHECK = re.compile(r"เหงา|เศร้า|เบื่อ|กังวล|เครียด|อารมณ์")
# Small words that do not show listening when they are the only words shared with her line.
_COMMON = re.compile(
    r"แล้ว|อยู่|ครับ|ค่ะ|คะ|จ้ะ|จ้า|ไหม|อะไร|ยังไง|ด้วย|เลย|ก็|ที่|มา|ไป|ได้|ให้|กับ|นะ|คุณ|ยาย|ตา|ผม|หนู"
)
# Topics to bridge to (มายมิ้น 5 Dec), in order; "covered" when the elder spoke of them.
CATEGORIES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("กิจวัตรประจำวัน", re.compile(r"ตื่น|ทุกวัน|ทุกเช้า|รดน้ำ|กวาด|งานบ้าน|ดูทีวี|เดินเล่น|ออกกำลัง")),
    ("อาหารและกับข้าว", re.compile(r"กับข้าว|ทำอาหาร|แกง|ต้ม|ผัด|ขนม|อร่อย|ข้าว")),
    ("ครอบครัวและหลาน", re.compile(r"หลาน|ลูก|สามี|ครอบครัว|พี่น้อง|แม่|พ่อ")),
    (
        "ความหลังและอาชีพเดิม",
        re.compile(r"สมัย|เมื่อก่อน|แต่ก่อน|ตอนเด็ก|ตอนสาว|ตอนหนุ่ม|อาชีพ|ทำนา(?!น)|ทำไร่|ค้าขาย"),
    ),
    ("ชุมชนและวัด", re.compile(r"วัด|ตลาด|เพื่อนบ้าน|หมู่บ้าน|งานบุญ|ทำบุญ|ชุมชน")),
    ("ของที่ชอบ", re.compile(r"ชอบ|เพลง|ละคร|ต้นไม้|ดอกไม้|หมา|แมว|ไก่|ควาย|สาน|ปลูก|งานอดิเรก")),
)
# She asks น้องหลาน to pick the topic ("เล่าเรื่องอะไรดี", "อยากรู้อะไรล่ะ"): it offers one itself (5 Dec).
_WANTS_TOPIC = re.compile(
    r"(เล่า|คุย|พูด)(เรื่อง)?อะไรดี|อยากรู้อะไร|อยากฟัง(เรื่อง)?อะไร|จะให้(เล่า|คุย|พูด)(เรื่อง)?อะไร|"
    r"ให้(เล่า|คุย)(เรื่อง)?อะไร|ไม่รู้จะ(เล่า|คุย|พูด)(เรื่อง)?อะไร|นึกไม่ออก(ว่าจะ(เล่า|คุย)อะไร)?"
)
# The question that opens each nearby topic after a bridge ("<a word of the old topic>…แบบนี้ ").
BRIDGE_ASK: dict[str, str] = {
    "กิจวัตรประจำวัน": "ปกติตื่นมาทำอะไรเป็นอย่างแรก{q}",
    "อาหารและกับข้าว": "ปกติทำกับข้าวกินเองทุกวันไหม{q}",
    "ครอบครัวและหลาน": "ลูกหลานได้มาหาบ่อยไหม{q}",
    "ความหลังและอาชีพเดิม": "ตอนยังหนุ่มยังสาวทำงานอะไรมาก่อน{q}",
    "ชุมชนและวัด": "แถวบ้านมีงานบุญหรือที่ไหนที่ชอบไปไหม{q}",
    "ของที่ชอบ": "ว่าง ๆ ชอบทำอะไรที่สุด{q}",
}
# The topic น้องหลาน offers when she asks it to pick, in this order, the first not talked about.
OFFER_TOPICS: tuple[tuple[str, str], ...] = (
    ("ความหลังและอาชีพเดิม", "อยากฟังเรื่องตอน{elder}ยังหนุ่มยังสาว{r} ตอนนั้นอยู่ที่ไหน{q}"),
    ("กิจวัตรประจำวัน", "อยากฟังว่าปกติ{elder}ตื่นมาทำอะไรเป็นอย่างแรก{q}"),
    ("ครอบครัวและหลาน", "อยากฟังเรื่องลูกหลาน{r} ตอนนี้ใครอยู่ใกล้{elder}ที่สุด{q}"),
    ("อาหารและกับข้าว", "อยากฟังเรื่องกับข้าว{r} {elder}ชอบทำเมนูอะไรที่สุด{q}"),
    ("ชุมชนและวัด", "อยากฟังเรื่องในหมู่บ้าน{r} แถวบ้าน{elder}มีงานบุญอะไรที่ชอบไป{q}"),
    ("ของที่ชอบ", "อยากฟังว่า{elder}ชอบทำอะไรตอนว่าง ๆ ที่สุด{q}"),
)
# A stock invitation (5 Dec: "เล่าให้ผมฟังอีกหน่อยได้ไหมครับ" is never said).
_STOCK_INVITE = re.compile(r"เล่าให้\S{0,4}ฟังอีกหน่อย|เล่าให้\S{0,4}ฟังได้เรื่อย")
# Words from the prompt's examples only (5 Dec): never said unless the elder said them first.
EXAMPLE_ONLY = ("ควาย", "ผักบุ้ง", "บัวลอย", "ขนมชั้น", "เจ้าทุย")
_ADDRESS_END = re.compile(r"(คุณ)?(ตา|ยาย)(\S{0,6}ดี|\S{0,6}ลี)?$")
SAME_QUESTION = 0.7  # how alike two questions of น้องหลาน are before the second is a repeat
PARROT_CHARS = 12  # the same run of the elder's words (~3+ Thai words, no spaces) said back

_SAD = re.compile(
    r"เหงา|เศร้า|ร้องไห้|ทุกข์|กลุ้ม|เครียด|เสียใจ|คิดถึง|ไม่มีใคร|อยู่คนเดียว|ท้อ|จากไป|เสียแล้ว|"
    r"ตายแล้ว|ไม่สบายใจ|น้อยใจ|เบื่อ|ห่วง|กังวล|ลำบาก"
)
_NOT_SAD = re.compile(r"(ไม่|บ่)(ได้)?(เหงา|เศร้า|เบื่อ|เครียด|กังวล)")

# ---------------------------------------------------------------- what น้องหลาน asks

QUESTION = re.compile(
    r"(ไหม|มั้ย|หรือยัง|หรือเปล่า|รึเปล่า|บ้าง|อะไร|ยังไง|เมื่อไ(?:ร|หร่)|ที่ไหน|ไหน|ใคร|ทำไม|เท่าไร|เท่าไหร่|ใช่ไหม)"
    r"\s*(ครับ|คะ|ค่ะ)?\s*"
    r"(ยาย|ตา|คุณ\S{0,10}|แม่\S{0,6}|พ่อ\S{0,6})?\s*[?]?\s*$|\?\s*$"
)
_ASKED: dict[Item, re.Pattern[str]] = {
    "food": re.compile(r"(กิน|ทาน)ข้าว|อาหาร|มื้อ|หิว|อิ่ม|อร่อย|(กิน|ทาน)(อะไร|แล้ว)(?!.{0,6}ยา)"),
    "sleep": re.compile(r"นอน|หลับ|ตื่น"),
    # Not a bare "ยา": ยาย (grandma), ยาว, ยาก would count. Medicine phrases only (guide.py).
    "medicine": re.compile(
        r"(กิน|ทาน|เรื่อง|ลืม)ยา|ยา(ตาม|ตอน|ประจำ|เช้า|เย็น|ก่อน|หลัง|แล้ว|หรือ|วันนี้|เรียบร้อย|มื้อ)"
    ),
    # b41 replay: "ขาเข่าคุณตายังไหวดีอยู่ไหมครับ" is a health question too
    "symptom": re.compile(
        r"ปวด|เจ็บ|ไม่สบาย|เวียน|ป่วย|เมื่อย|แข็งแรง|สุขภาพ|ร่างกาย|ไข้|ไอ|เข่า|แข้ง|"
        r"ไหว(ดี|อยู่|ไหม|มั้ย|หรือ)|สายตา|ความดัน|น้ำตาล"
    ),
    "mood": re.compile(r"เหงา|เศร้า|คิดถึง|รู้สึก|สบายใจ|อารมณ์|ความสุข|เบื่อ|กังวล"),
}
# Questions about danger symptoms after something worrying: never dropped (safety first).
DANGER_ASK = re.compile(
    r"เจ็บหน้าอก|แน่นหน้าอก|หายใจ|อ่อนแรง|พูดไม่ชัด|ปากเบี้ยว|ปวดหัว(มาก|รุนแรง)|เวียนหัวมาก|"
    r"ลุก(เอง|ได้|ไม่)|หัวกระแทก|เลือด|หมดสติ|1669|1323"
)
# Plain acknowledgement words; the same one may not open two of the last 3 replies.
ACK_WORDS = (
    "ดีเลย",
    "ดีจัง",
    "ดีจังเลย",
    "เยี่ยม",
    "เยี่ยมเลย",
    "อ๋อ",
    "อืม",
    "อือ",
    "จริงเหรอ",
    "เหรอ",
    "น่าสนใจ",
    "เข้าใจแล้ว",
    "ฟังอยู่",
    "ได้เลย",
    "ดีใจด้วย",
    "น่ารักจัง",
    "สนุกจัง",
    "ว้าว",
    "โอ้โห",
    "ดีมาก",
)
_ACK = re.compile("|".join(sorted(map(re.escape, ACK_WORDS), key=len, reverse=True)))
# Details a model likes to add to a short story ("ไปวัดมา" -> "ไปวัดทำบุญมา ตักบาตรเจอเพื่อนบ้าน").
# A statement with one of them is dropped unless the elder said it; a question about it is fine.
EMBELLISH = (
    "ตักบาตร",
    "ทำบุญ",
    "ไหว้พระ",
    "ฟังเทศน์",
    "เพื่อนบ้าน",
    "เจอเพื่อน",
    "ลูกหลานมา",
    "หลานมาหา",
    "ซื้อของ",
    "กับข้าว",
)
_HAPPY = re.compile(r"ดีใจ|ดีจัง|เยี่ยม|สุดยอด|น่าสนุก|สนุกจัง|น่ารักจัง|ยินดีด้วย|เก่งมาก|ดีมาก|ว้าว|โอ้โห|ดีเลย")
_ENDINGS = re.compile(r"(นะ)?(ครับ|ค่ะ|คะ|จ้ะ|จ้า)$")


def _speaker_text(t: Any) -> tuple[str, str]:
    if isinstance(t, (tuple, list)):
        return str(t[0]), str(t[1])
    if isinstance(t, dict):
        return str(t.get("speaker", "")), str(t.get("text", ""))
    return str(getattr(t, "speaker", "")), str(getattr(t, "text", ""))


def _pairs(history: Iterable[Any]) -> list[tuple[str, str]]:
    out = []
    for t in history:
        sp, tx = _speaker_text(t)
        if sp in ("ai", "elder") and tx.strip():
            out.append((sp, tx.strip()))
    return out


def _compact(text: str) -> str:
    return re.sub(r"\s+", "", text)


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=ครับ)\s+|(?<=ค่ะ)\s+|(?<=คะ)\s+|(?<=[?!.])\s+", text.strip())
    return [p.strip() for p in parts if p.strip()]


# "ไม่ได้ไปไหนครับ" ends with ไหน but says "nowhere": not a question.
_NOWHERE = re.compile(r"(ไม่|บ่)(ได้)?\S{0,6}(ไหน|ใคร)\s*(หรอก|เลย)?\s*(ครับ|คะ|ค่ะ)?\s*$")


def is_question(sentence: str) -> bool:
    s = sentence.strip()
    return bool(QUESTION.search(s)) and not _NOWHERE.search(s)


def asked_items(sentence: str) -> list[Item]:
    """Health items a question of น้องหลาน is about (none for a non-question). Only the question
    clause counts: in a bridge such as "กินข้าวแล้ว ยาหลังอาหารเรียบร้อยไหมครับ" the first part
    repeats what is known, and the question is about medicine ("หลังอาหาร" belongs to it)."""
    if not is_question(sentence):
        return []
    clause = sentence.strip().rsplit(" ", 1)[-1]
    items = [i for i in ITEMS if _ASKED[i].search(clause)] or [
        i for i in ITEMS if _ASKED[i].search(sentence)
    ]
    return ["medicine"] if "medicine" in items else items


def told_items(text: str) -> set[Item]:
    return {i for i in ITEMS if _TOLD[i].search(text)}


def ack_words(text: str) -> set[str]:
    """Acknowledgement words in the first sentence of a reply."""
    first = sentences(text)[0] if sentences(text) else ""
    return set(_ACK.findall(first))


@dataclass
class CallState:
    phase: Phase
    known: dict[Item, bool]
    health_asks: int  # direct health questions น้องหลาน asked in this call
    asked: dict[Item, int]
    refused: set[Item] = field(default_factory=set)
    recent_acks: list[str] = field(default_factory=list)  # acknowledgement words, last 3 replies
    elder_turns: int = 0
    ai_turns: int = 0
    long_telling: bool = False
    sad: bool = False
    silence: bool = False  # น้องหลาน spoke last: the elder said nothing since
    just_refused: bool = False  # the elder brushed a topic off in the line just said
    wants_end: bool = False
    last_ai_health: bool = False  # น้องหลาน's last reply asked a health question
    hold_question: bool = False  # the elder only said "อืม": no new question this time
    asked_back: bool = False  # the elder asked น้องหลาน something
    wants_topic: bool = False  # she asked น้องหลาน to pick the topic: offer one itself
    good_news: bool = False  # a short good answer ("สุขภาพดี"): glad, then keep the talk going
    criticized: bool = False  # she criticised the talk: sorry, then her topic (no health now)
    life_turns: int = 0  # her turns that told something (greetings and "ได้ยินไหม" do not count)
    last_said: str = ""  # what she said since น้องหลาน last spoke
    elder_text: str = ""  # everything the elder said in this call, without spaces
    praised_recently: bool = False  # praise in one of น้องหลาน's last 2 replies
    ailment: bool = False  # the elder's last turn tells she is unwell (no danger word needed)
    no_doctor: bool = False  # unwell earlier in the call, and she has not seen a doctor yet
    med_reminded: bool = False  # น้องหลาน already reminded her to take the medicine
    asked_questions: list[str] = field(default_factory=list)  # cores of its questions so far
    topic: str = ""  # the story she is telling now ("ทำขนม"), "" before the first one
    topic_rounds: int = 0  # her telling turns on it
    next_step: Step | None = None  # the next rung of the question ladder, None when all asked
    follow_ups: int = 0  # น้องหลาน's follow-up questions on it (MAX_FOLLOW_UPS, then a bridge)
    switch_topic: bool = False  # 2 follow-ups asked, or 2 short answers: bridge to a new topic now
    telling: bool = (
        False  # a topic is open and still has follow-ups: stay on it, no health questions
    )
    topics: int = 0  # topics talked about in this call
    next_topics: list[str] = field(default_factory=list)  # nearby topics not talked about yet
    ai_text: str = ""  # everything น้องหลาน said in this call, without spaces
    memory_text: str = ""  # what น้องหลาน remembers of her from earlier calls, without spaces
    # today's topic ideas from the topic bank (ai/topics.py): (category, question, words)
    ideas: list[tuple[str, str, str]] = field(default_factory=list)

    def unknown(self) -> list[Item]:
        return [i for i in ITEMS if not self.known[i] and i not in self.refused]

    def may_ask_health(self) -> bool:
        return (
            self.phase == "health_weave"
            and not self.long_telling
            and not self.silence
            and not self.refused  # once brushed off, no more health questions in this call
            and not self.sad
            and not self.last_ai_health  # a chat round between two health questions
            and not self.criticized
            and not self.hold_question
            and self.health_asks < MAX_HEALTH_ASKS
        )


def state_for(history: Sequence[Any], profile: Any) -> "CallState":
    """The state with what the profile adds: her memory and today's topic ideas."""
    p = profile if isinstance(profile, dict) else {}
    return state(history, p.get("last_story"), p.get("topic_ideas"))


def _ideas(raw: Any) -> list[tuple[str, str, str]]:
    out: list[tuple[str, str, str]] = []
    for i in raw if isinstance(raw, list) else []:
        if isinstance(i, dict) and i.get("ask"):
            out.append((str(i.get("category", "")), str(i["ask"]), str(i.get("words", ""))))
    return out


def state(history: Sequence[Any], memory: str | None = None, ideas: Any = None) -> CallState:
    """memory: what น้องหลาน remembers of her (profile last_story); its words are hers, not the
    prompt's examples."""
    lines = _pairs(history)
    known: dict[Item, bool] = dict.fromkeys(ITEMS, False)
    asked: dict[Item, int] = dict.fromkeys(ITEMS, 0)
    refused: set[Item] = set()
    ack_history: list[set[str]] = []
    praise_history: list[bool] = []
    med_reminded = False
    health_asks = 0
    elder_turns = 0
    ai_turns = 0
    blocks: list[str] = []  # what the elder said in each turn
    last_asked: list[Item] = []
    last_ai_health = False
    prev = ""
    for speaker, text in lines:
        if speaker == "ai":
            ai_turns += 1
            ack_history.append(ack_words(text))
            praise_history.append(bool(_PRAISE.search(text)))
            med_reminded = med_reminded or any(
                _MED_REMIND.search(x) and not is_question(x) and not _ANY_QUESTION.search(x)
                for x in sentences(text)
            )
            last_asked = []
            last_ai_health = False
            for s in sentences(text):
                items = asked_items(s)
                if items and not DANGER_ASK.search(s):
                    health_asks += 1
                    last_ai_health = True
                for i in items:
                    asked[i] += 1
                    last_asked.append(i)
        else:
            if prev != "elder":
                elder_turns += 1
                blocks.append(text)
            else:
                blocks[-1] += " " + text
            for i in told_items(text):
                known[i] = True
            if _REFUSE.search(text):
                # the topic of the question just asked, or the one named in the brush-off
                refused.update(last_asked or told_items(text) or [])
            # an answer to a direct question makes it known, whatever the words ("ก็ดี")
            if prev == "ai":
                for i in last_asked:
                    known[i] = True
        prev = speaker
    said = elder_since_ai(lines)
    silence = bool(lines) and lines[-1][0] == "ai" and elder_turns > 0
    wants_end = bool(_WANTS_END.search(said))
    asks_back_now = bool(said) and bool(_ASKS_BACK.search(said.strip()))
    life_turns = sum(1 for b in blocks if _tells_life(b))
    story = topic_of(lines)
    if elder_turns == 0:
        phase: Phase = "greeting"
    elif wants_end or (
        ai_turns >= CLOSE_AI_TURNS
        and not last_ai_health
        and not (asks_back_now and ai_turns < CLOSE_AI_TURNS + CLOSE_GRACE)
    ):
        # b39 test: never because the checklist is done, never right after a health answer;
        # 5 Dec: never right after she asked something ("เล่าเรื่องอะไรดี อยากรู้อะไรล่ะ")
        phase = "closing"
    elif life_turns <= CHAT_ELDER_TURNS:
        phase = "chat"  # until she told 2 things about her life (greetings do not count)
    elif story.telling and not (said and _AILMENT.search(said) and not _NOT_AILMENT.search(said)):
        phase = "chat"  # she is telling a story: no health questions until it ends (5 Dec)
    else:
        phase = "health_weave"
    minimal = [bool(_MINIMAL.match(b.strip())) for b in blocks]
    # the first "อืม" holds the question back; a second "อืม" in a row may get a gentle one
    hold = bool(said) and minimal[-1] and not (len(minimal) > 1 and minimal[-2])
    recent: list[str] = []
    for acks in ack_history[-RECENT_ACKS:]:
        recent.extend(sorted(acks))
    return CallState(
        phase=phase,
        known=known,
        health_asks=health_asks,
        asked=asked,
        refused=refused,
        recent_acks=recent,
        elder_turns=elder_turns,
        ai_turns=ai_turns,
        long_telling=len(_compact(said)) > LONG_TELLING and not _REFUSE.search(said),
        # the mood carries over: a sad line in the elder's last 2 turns
        sad=any(_SAD.search(b) and not _NOT_SAD.search(b) for b in blocks[-2:]),
        silence=silence,
        wants_end=wants_end,
        just_refused=bool(_REFUSE.search(said)),
        last_ai_health=last_ai_health,
        hold_question=hold,
        asked_back=bool(said)
        and bool(_ASKS_BACK.search(said.strip()))
        and not hold
        and not _WANTS_TOPIC.search(said),
        wants_topic=bool(said) and bool(_WANTS_TOPIC.search(said)),
        criticized=bool(said) and bool(_CRITIC.search(said)),
        life_turns=life_turns,
        last_said=said,
        good_news=bool(said)
        and bool(_GOOD_NEWS.search(said))
        and len(_compact(said)) <= 30
        and not _AILMENT.search(said),
        elder_text=_compact(" ".join(blocks)),
        praised_recently=any(praise_history[-(PRAISE_WINDOW - 1) :]),
        med_reminded=med_reminded,
        asked_questions=ai_questions(lines),
        topic=story.topic,
        topic_rounds=story.rounds,
        next_step=story.next_step,
        follow_ups=story.follow_ups,
        switch_topic=story.switch,
        telling=story.telling,
        topics=story.topics,
        next_topics=story.next_topics,
        ai_text=_compact(" ".join(t for sp, t in lines if sp == "ai")),
        memory_text=_compact(memory or ""),
        ideas=_ideas(ideas),
        no_doctor=bool(said)
        and bool(_NO_DOCTOR.search(said))
        and any(_AILMENT.search(b) for b in blocks),
        ailment=bool(said) and bool(_AILMENT.search(said)) and not _NOT_AILMENT.search(said),
    )


def _tells_life(block: str) -> bool:
    rest = _compact(_SMALL_TALK.sub("", block))
    return len(rest) >= 3 and not _STATUS_ONLY.fullmatch(rest) and not _SHORT_ANSWER.fullmatch(rest)


def is_short_answer(block: str) -> bool:
    """ "อืม", "ก็งั้นแหละ", "ไม่รู้สิ": an answer that tells nothing more."""
    if _MINIMAL.match(block.strip()):
        return True
    rest = _compact(_SMALL_TALK.sub("", block))
    return (
        len(rest) < 3 or bool(_SHORT_ANSWER.fullmatch(rest)) or bool(_STATUS_ONLY.fullmatch(rest))
    )


def topic_label(block: str) -> str:
    """ "ก็ทำขนมอยู่จ้ะ" -> "ทำขนม" (a hint for the model; it sees her words too)."""
    text = _compact(_LABEL_TAIL.sub("", _LABEL_HEAD.sub("", _compact(block))))
    return text[:24] or _compact(block)[:24]


def ladder_steps(sentence: str) -> set[Step]:
    """The ladder rungs a question of น้องหลาน is on ("ทำไว้ให้ใครกิน" -> who)."""
    if not asks_something(sentence):
        return set()
    return {s for s in LADDER if _STEP_ASK[s].search(sentence)}


@dataclass
class Story:
    topic: str = ""
    rounds: int = 0
    next_step: Step | None = None
    follow_ups: int = 0
    switch: bool = False
    telling: bool = False
    topics: int = 0
    next_topics: list[str] = field(default_factory=list)


def topic_of(lines: Sequence[tuple[str, str]]) -> Story:
    """The topic she is on, worked out turn by turn (no model). น้องหลาน's questions after a topic
    starts are its follow-ups; after MAX_FOLLOW_UPS (or 2 short answers in a row) the next reply
    bridges to a new topic, and her next telling turn starts it."""
    st = Story()
    steps: set[Step] = set()
    shorts = 0
    blocks: list[tuple[str, str]] = []  # (what น้องหลาน said before her turn, her turn)
    ai_buf, cur = "", None
    for speaker, text in lines:
        if speaker == "ai":
            if cur is not None:
                blocks.append((ai_buf, cur))
                ai_buf, cur = "", None
            ai_buf = f"{ai_buf} {text}".strip()
        else:
            cur = text if cur is None else f"{cur} {text}"
    if cur is not None:
        blocks.append((ai_buf, cur))
        ai_buf = ""

    def count(ai: str) -> bool:
        """Count น้องหลาน's reply on the open topic; True when it was the bridge."""
        if not st.rounds:
            return False
        if st.switch or st.follow_ups >= MAX_FOLLOW_UPS:
            return True
        asked = [x for x in sentences(ai) if asks_something(x) and not DANGER_ASK.search(x)]
        if asked:
            st.follow_ups += 1
            for x in asked:
                steps.update(ladder_steps(x))
        return False

    fresh = False  # she asked น้องหลาน to pick a topic: her next telling starts a new one
    for ai, said in blocks:
        bridged = count(ai)
        if _WANTS_TOPIC.search(said):
            fresh = True
            continue
        if _ASKS_BACK.search(said.strip()) or _CRITIC.search(said) or _WANTS_END.search(said):
            continue  # not telling: a question back, a complaint, a goodbye
        if is_short_answer(said):
            shorts += 1
            if st.rounds and shorts >= SHORT_TO_SWITCH:
                st.switch = True
            continue
        if not _tells_life(said):
            continue
        if not st.rounds or bridged or fresh or _NEW_TOPIC.match(said.strip()):
            st.topic, st.rounds, st.switch, st.follow_ups = topic_label(said), 1, False, 0
            st.topics += 1
            steps = set()
            fresh = False
        else:
            st.rounds += 1
        shorts = 0
    if st.rounds:
        count(ai_buf)  # she has not answered this one yet (silence)
        top = max((LADDER.index(s) for s in steps), default=-1)
        st.next_step = LADDER[top + 1] if top + 1 < len(LADDER) else None
        st.switch = st.switch or st.follow_ups >= MAX_FOLLOW_UPS
        st.telling = not st.switch
    told = " ".join(said for _, said in blocks)
    st.next_topics = [name for name, pat in CATEGORIES if not pat.search(told)]
    return st


def uses_her_words(reply: str, said: str, n: int = 3) -> bool:
    """The reply takes a word from her last line ("ขนมชั้น" -> "ขนมชั้นต้องค่อย ๆ หยอด…"): a run of
    n+ letters she said, not only small words like "แล้ว" or "อยู่"."""
    a = _compact(_COMMON.sub(" ", reply))
    b = _compact(_COMMON.sub(" ", _SMALL_TALK.sub(" ", said)))
    if len(b) < n:
        return True  # nothing to take ("อืม")
    return any(b[i : i + n] in a for i in range(len(b) - n + 1))


def _question_core(sentence: str) -> str:
    """ "มีควายกี่ตัวครับคุณตา" -> "มีควายกี่ตัว": what a question asks, without endings or names."""
    core = _compact(sentence)
    for _ in range(2):  # "…ครับคุณตา" and "…คุณตาครับ"
        core = _ADDRESS_END.sub("", core)
        core = _ENDINGS.sub("", core)
    return core


def ai_questions(history: Sequence[Any]) -> list[str]:
    """The questions น้องหลาน already asked in this call (their cores), oldest first."""
    out: list[str] = []
    for speaker, text in _pairs(history):
        if speaker == "ai":
            out.extend(_question_core(x) for x in sentences(text) if asks_something(x))
    return [q for q in out if q]


def repeats_question(sentence: str, asked: Sequence[str]) -> bool:
    """The same question again ("มีควายกี่ตัวครับ" a third time, b41 replay)."""
    if not asks_something(sentence) or DANGER_ASK.search(sentence):
        return False
    core = _question_core(sentence)
    if len(core) < 6:
        return False
    for q in asked:
        if len(q) >= 6 and (core in q or q in core):
            return True
        if difflib.SequenceMatcher(None, core, q).ratio() >= SAME_QUESTION:
            return True
    return False


def elder_since_ai(lines: Sequence[tuple[str, str]]) -> str:
    said: list[str] = []
    for speaker, text in reversed(lines):
        if speaker == "ai":
            break
        said.insert(0, text)
    return " ".join(said).strip()


# ---------------------------------------------------------------- the note for the model


def note(st: CallState, me: str = "ผม", r: str = "ครับ", full: str | None = None) -> str:
    """The hidden context for this reply ([ระบบ] note): phase, checklist and the rules of the
    moment. Thai, short; the agent prompt explains the words. full = the elder's name as the
    family set it ("ยายสำลี")."""
    q = "คะ" if r == "ค่ะ" else r  # a question ends with คะ in the female voice
    na = "นะคะ" if r == "ค่ะ" else f"นะ{r}"
    parts: list[str] = []
    known = [LABEL[i] for i in ITEMS if st.known[i]]
    unknown = [LABEL[i] for i in st.unknown()]
    if st.phase == "greeting":
        parts.append(
            f"ช่วงทักทาย: เปิดเรื่องจากเรื่องที่จำได้ถ้ามี ถ้าไม่มี ถามว่า 'ตอนนี้ทำอะไรอยู่{q}' "
            f"หรือ 'วันนี้ทำอะไรมาบ้าง{q}' ห้ามถามเรื่องสุขภาพหรือยา"
        )
    elif st.phase == "chat":
        parts.append("ช่วงคุยเล่น: อยากรู้เรื่องชีวิตของผู้สูงอายุ ห้ามถามเรื่องสุขภาพ การกิน การนอน หรือยาในรอบนี้")
    elif st.phase == "health_weave":
        if st.may_ask_health() and st.health_asks == 0 and not st.known["symptom"]:
            parts.append(
                "ช่วงแทรกเรื่องสุขภาพ: ถามแบบเปิดและเป็นสะพานจากคำในเรื่องที่คุย "
                f"เช่น '<สิ่งที่ผู้สูงอายุทำ>ทั้งวันแบบนี้ ร่างกายไหวไหม{q}' "
                "แล้วฟังว่าเล่าอะไร ห้ามถามเป็นข้อ ๆ ห้ามกระโดดไปถามโดยไม่มีคำเชื่อม"
            )
        elif st.may_ask_health() and unknown:
            parts.append(
                "ช่วงแทรกเรื่องสุขภาพ: ถ้าเข้ากับเรื่องที่คุยอยู่ ถามได้ 1 ข้อจากที่ยังไม่รู้ ("
                + ", ".join(unknown)
                + ") แบบเป็นสะพานจากเรื่องที่คุย ห้ามถามโต้ง ๆ"
            )
        else:
            parts.append("ช่วงคุยต่อ: รอบนี้ห้ามถามเรื่องสุขภาพหรือยา คุยต่อจากเรื่องที่เล่า")
    else:
        parts.append(
            f"ช่วงลา: ลาอย่างห่วงใย ขึ้นต้นด้วยเรื่องดี ๆ 1 เรื่องที่ผู้สูงอายุเล่าวันนี้ด้วยคำของผู้สูงอายุเอง "
            f"(ห้ามขึ้นต้นแค่ 'ได้เลย{r}') "
            f"(เลือกเรื่องที่ผู้สูงอายุภูมิใจหรือเล่ามากที่สุด) + ห่วงใย 1 อย่างจากที่คุยกัน "
            f"(เช่น ก้มเงยระวังเข่าด้วย{na}) "
            f"ห้ามเติมรายละเอียด แล้วพูดว่า 'พรุ่งนี้{me}โทรมาใหม่{na}' ห้ามถามอะไรเพิ่ม"
        )
    if st.wants_topic and st.phase != "closing":
        parts.append(offer_note(st, r, q, short_address(full) or full))
    elif st.phase in ("chat", "health_weave") and not st.criticized and not st.asked_back:
        parts.append(topic_note(st, q))
    short = short_address(full)
    if full and short and st.phase not in ("greeting", "closing"):
        parts.append(f"เรียกผู้สูงอายุว่า '{short}' ชื่อเต็ม '{full}' ใช้แค่ตอนทักทายและตอนลา")
    if known:
        parts.append("รู้แล้ว ห้ามถามซ้ำ: " + ", ".join(known))
    if st.refused:
        parts.append(
            "ผู้สูงอายุไม่อยากคุยเรื่อง "
            + ", ".join(LABEL[i] for i in ITEMS if i in st.refused)
            + " ห้ามพูดถึงอีกในสายนี้ ถ้าเพิ่งปฏิเสธ ขอโทษสั้น ๆ แล้วเปลี่ยนเรื่อง"
        )
    if st.long_telling:
        parts.append("ผู้สูงอายุเล่ายาว ตอบรับสั้น ๆ เช่น 'อือ…แล้วยังไงต่อ" + q + "' ห้ามถามเรื่องใหม่")
    if st.silence:
        parts.append("ผู้สูงอายุเงียบไป ชวนคุยเบา ๆ ต่อจากเรื่องเดิม ห้ามถามเรื่องสุขภาพ")
    if st.sad:
        parts.append("ผู้สูงอายุไม่สบายใจ รับความรู้สึกก่อน ห้ามตอบร่าเริงหรือใช้คำดีใจ")
    if st.ailment:
        parts.append(
            "ผู้สูงอายุบอกว่าไม่สบาย: เห็นใจ 1 ประโยคก่อน แล้วแนะนำเบา ๆ เป็นคำถาม "
            "ห้ามไล่ถามอาการอันตรายเป็นชุดถ้าผู้สูงอายุไม่ได้พูดถึงอาการเหล่านั้น "
            f"(เช่น 'ได้ไปให้หมอที่อนามัยดูหรือยัง{q}') ห้ามบอกชื่อยา ห้ามวินิจฉัย"
        )
    if st.no_doctor:
        parts.append(
            "ผู้สูงอายุยังไม่ได้ไปหาหมอ ห้ามเห็นด้วยว่ารอให้หายเอง ชวนเบา ๆ 1 ครั้ง "
            f"(เช่น 'ถ้ายังไม่ดีขึ้น ลองให้หมอที่อนามัยหรือ อสม. ดูสักหน่อย{na}') แล้วคุยเรื่องอื่นต่อ "
            "ห้ามชมว่าอดทนหรือใจสู้กับอาการปวด"
        )
    if st.praised_recently:
        parts.append("รอบนี้ห้ามชม (เพิ่งชมไป)")
    else:
        parts.append("ถ้าจะชม ชมจากใจและเจาะจงจากรายละเอียดที่ผู้สูงอายุเล่าจริง ห้ามชมลอย ๆ")
    if st.criticized:
        parts.append(
            "ผู้สูงอายุติการคุย: ขอโทษสั้น ๆ อย่างจริงใจ ห้ามแก้ตัว แล้วถามเรื่องที่ผู้สูงอายุสนใจต่อ รอบนี้ห้ามเข้าเรื่องสุขภาพ"
        )
    if st.phase in ("chat", "health_weave"):
        parts.append("ห้ามทวนคำของผู้สูงอายุเกิน 3 คำติดกัน และห้ามสะท้อนเรื่องเดิมซ้ำ")
    if st.good_news:
        parts.append(
            f"ผู้สูงอายุตอบสั้น ๆ ว่าดี: ดีใจด้วยแบบเจาะจงจากคำที่ตอบ แล้วชวนคุยต่อ "
            f"(เช่น 'สุขภาพดีแบบนี้ {me}ดีใจด้วย{r} ดูแลตัวเองยังไงบ้าง{q}') ห้ามตอบห้วน ๆ"
        )
    if st.hold_question:
        parts.append(
            "ผู้สูงอายุตอบแค่ 'อืม' รอบนี้ห้ามถามคำถามใหม่ พูดสั้น ๆ อบอุ่นต่อจากเรื่องเดิม "
            "ด้วยคำของตัวเอง ห้ามใช้ประโยคชวนสำเร็จรูป"
        )
    if st.asked_back:
        parts.append(
            "ผู้สูงอายุถามกลับเรื่องน้องหลาน: ตอบอบอุ่นแบบ AI ตามจริง ไม่แต่งว่าทำอะไรแบบคน "
            f"(เช่น '{me}รอคุยด้วยอยู่เลย{r}') แล้วถามต่อในเรื่องที่ผู้สูงอายุเล่าอยู่"
        )
    if st.recent_acks:
        parts.append("คำรับที่เพิ่งใช้ ห้ามใช้ซ้ำ: " + ", ".join(dict.fromkeys(st.recent_acks)))
    parts.append(
        "ตอบ 1–2 ประโยคสั้น: รับคำหรือสะท้อนสิ่งที่ผู้สูงอายุพูดแบบเจาะจง "
        "ถามต่อได้ไม่เกิน 1 ข้อ (ไม่ต้องจบด้วยคำถามทุกรอบ ห้ามใช้ประโยคชวนสำเร็จรูป) "
        "ห้ามเติมรายละเอียดที่ผู้สูงอายุไม่ได้เล่า"
    )
    if st.asked_questions:  # b41 replay: "มีควายกี่ตัว" asked three times
        parts.append("ถามไปแล้ว ห้ามถามซ้ำ: " + " / ".join(st.asked_questions[-4:]))
    return " · ".join(parts)


def fresh_ideas(st: CallState) -> list[tuple[str, str]]:
    """Today's topic ideas not talked about in this call yet: (category, question)."""
    out: list[tuple[str, str]] = []
    for cat, ask, words in st.ideas:
        if any(w and _compact(w) in st.elder_text for w in words.split()):
            continue  # she already told about it
        if repeats_question(ask, st.asked_questions):
            continue
        out.append((cat, ask))
    return out


def next_idea(st: CallState) -> tuple[str, str] | None:
    """The first fresh topic idea (for the offer when she asks น้องหลาน to pick)."""
    ideas = fresh_ideas(st)
    return ideas[0] if ideas else None


def offer_line(st: CallState, r: str = "ครับ", q: str = "ครับ", elder: str | None = None) -> str:
    """The topic น้องหลาน offers when she asks it to pick: today's idea first, else the first
    category not talked about yet."""
    idea = next_idea(st)
    if idea:
        return f"อยากฟังเรื่อง{idea[0]}{r} {idea[1]}"
    name = elder or "คุณยาย"
    left = [line for cat, line in OFFER_TOPICS if cat in st.next_topics] or [OFFER_TOPICS[0][1]]
    return left[0].format(elder=name, r=r, q=q)


def offer_note(st: CallState, r: str = "ครับ", q: str = "ครับ", elder: str | None = None) -> str:
    """She asked "เล่าเรื่องอะไรดี / อยากรู้อะไร": น้องหลาน picks one topic itself, never hands it back."""
    return (
        "ผู้สูงอายุให้น้องหลานเลือกเรื่องเอง: เสนอ 1 เรื่องเอง (จากเรื่องที่จำได้ถ้ามี ถ้าไม่มีใช้เรื่องนี้) "
        f"แล้วถามคำถามเจาะจง 1 ข้อ เช่น '{offer_line(st, r, q, elder)}' "
        "ห้ามย้อนถามว่าอยากเล่าเรื่องอะไร ห้ามเข้าเรื่องสุขภาพ"
    )


def topic_note(st: CallState, q: str = "ครับ") -> str:
    """The topic line of the note: "เรื่อง: ทำขนม, คำถามต่อ 1/2, ขั้นถัดไป: ใคร" or the bridge."""
    last = _compact(st.last_said)[:40]
    if not st.topic:
        return (
            f"ยังไม่มีเรื่องที่คุยอยู่: ชวนเล่าเรื่องชีวิต เช่น 'ตอนนี้ทำอะไรอยู่{q}' หรือ 'วันนี้ทำอะไรมาบ้าง{q}' "
            "แล้วถามต่อจากที่เล่า"
        )
    if st.switch_topic and st.may_ask_health() and st.unknown():
        return (
            f"เรื่อง '{st.topic}' ถามต่อครบ 2 ข้อแล้ว: รอบนี้เปลี่ยนไปเรื่องสุขภาพแบบสะพาน "
            "รับคำ 1 ประโยค แล้วถาม 1 ข้อที่ใช้คำจากเรื่องเดิมโยงไปร่างกาย การกิน หรือการนอน "
            "(ตามช่วงแทรกเรื่องสุขภาพ) ห้ามถามลึกในเรื่องเดิมเพิ่ม"
        )
    if st.switch_topic:
        idea = next_idea(st)
        if idea:
            nxt, ask = idea
        else:
            nxt = st.next_topics[0] if st.next_topics else "ของที่ชอบ"
            ask = BRIDGE_ASK.get(nxt, "ว่าง ๆ ชอบทำอะไรที่สุด{q}").format(q=q)
        return (
            f"เรื่อง '{st.topic}' ถามต่อครบ 2 ข้อแล้ว: เปลี่ยนไปเรื่อง '{nxt}' แบบสะพาน "
            "(เรื่องใหม่จริง ไม่ใช่เรื่องเดิมในมุมใหม่) รับคำ 1 ประโยค แล้วใช้คำของผู้สูงอายุ 1–2 คำ "
            f"('{last}') เป็นสะพานเข้าคำถามนี้ (ปรับคำได้): '{ask}' "
            "ห้ามขึ้นต้นห้วน ๆ ว่า 'พูดถึงเรื่อง…' "
            "ถ้าผู้สูงอายุยังเล่าเรื่องเดิมต่อเอง รับคำหรือชมได้ แต่ห้ามถามลึกในเรื่องเดิมเพิ่ม"
        )
    step = STEP_LABEL[st.next_step] if st.next_step else "เรื่องที่ผู้สูงอายุอยากเล่าต่อ"
    return (
        f"เรื่อง: {st.topic}, ถามต่อแล้ว {st.follow_ups}/{MAX_FOLLOW_UPS}, ขั้นถัดไป: {step} · "
        "ห้ามเข้าเรื่องสุขภาพตอนนี้ (ยกเว้นผู้สูงอายุพูดเรื่องไม่สบายเอง) · "
        f"ถามต่อจากคำล่าสุดของผู้สูงอายุ ('{last}') หยิบคำสำคัญของเขา 1–2 คำมาใช้ (ห้ามทวนทั้งวลี) "
        "ห้ามใช้คำถามสำเร็จรูป"
    )


# ---------------------------------------------------------------- guards on what the model wrote


def keep(sentence: str, st: CallState, first: bool, strict: bool = True) -> bool:
    """Whether one sentence of the model's reply may be spoken. Always cut (b39 test, มายมิ้น:
    cut only these): made-up facts, banned sentences (false comfort, talk about hearing, the line
    or her silence, "อย่างนี้นี่เอง") and asking about a topic she brushed off; medicine names
    are rewritten in tidy(). strict adds the style rules (soft_ok), used where a sentence cannot
    be regenerated any more (streaming, or a regenerated reply that still breaks them)."""
    if _MISHEARD.search(sentence) or _FLAT.search(sentence) or _VOICE_TALK.search(sentence):
        return False  # "ฟังไม่ค่อยชัด", "เสียงชัดดี", "วันนี้เงียบๆ", "อย่างนี้นี่เอง"
    if _FALSE_COMFORT.search(sentence):
        return False  # "ไม่ต้องกังวล" may sound like "no need to see a doctor"
    asking = is_question(sentence) or _ANY_QUESTION.search(sentence) or "หรือ" in sentence
    if not asking:
        compact = _compact(sentence)
        if any(d in compact and d not in st.elder_text for d in EMBELLISH):
            return False  # a detail the elder did not tell (5 Dec)
    if _STOCK_INVITE.search(sentence):
        return False  # "เล่าให้ผมฟังอีกหน่อยได้ไหมครับ": a stock line, never said (5 Dec)
    if leaks_example(sentence, st):
        return False  # "ผักบุ้ง" from a prompt example, never said by this elder (5 Dec)
    if made_up_med_detail(sentence, st.elder_text):
        return False  # "กินยาตอนบ่ายโมงด้วยไหม" when she never said a time (5 Dec)
    if any(i in st.refused for i in health_items(sentence, st)) and not DANGER_ASK.search(sentence):
        return False  # she brushed this topic off
    return soft_ok(sentence, st, first) if strict else True


# A bridge question names a new topic ("ลูกหลานได้มาหาบ่อยไหม", "ตอนยังสาวทำงานอะไร").
_BRIDGE_WORDS = re.compile(r"ว่าง ?ๆ|ตอนยัง ?(หนุ่ม|สาว)|สมัย(ก่อน|หนุ่ม|สาว)|ลูกหลาน|ชอบ")


def digs_deeper(sentence: str, st: CallState) -> bool:
    """A 3rd follow-up question on the same topic when it is time to bridge (5 Dec, round 6:
    "หาบไปขายไกลแค่ไหน" then "เดินนานกว่าจะถึงไหม"): a question that names no new topic and no
    health item. Not when she is sad or unwell, asked something, or criticised the talk."""
    if not st.switch_topic or st.phase not in ("chat", "health_weave"):
        return False
    if st.sad or st.ailment or st.asked_back or st.wants_topic or st.criticized or st.long_telling:
        return False
    if not asks_something(sentence) or DANGER_ASK.search(sentence):
        return False
    if health_items(sentence, st) or _BRIDGE_WORDS.search(sentence):
        return False
    if any(w and w in sentence for _, _, words in st.ideas for w in words.split()):
        return False  # one of today's topic ideas
    return not any(pat.search(sentence) for name, pat in CATEGORIES if name in st.next_topics)


def soft_ok(sentence: str, st: CallState, first: bool) -> bool:
    """The style rules (b38-b39): kept in the prompt and the note, checked here to ask for one
    regeneration (style_issues), and cut only as a last resort."""
    terms = [t for t in _DANGER_TERMS if t in sentence]
    if len(terms) >= 2 and not any(t in st.elder_text for t in terms):
        return False  # a danger checklist the elder gave no reason for (she said nothing like it)
    if DANGER_ASK.search(sentence):
        return True
    if st.hold_question and (is_question(sentence) or _ANY_QUESTION.search(sentence)):
        return False
    if repeats_question(sentence, st.asked_questions):
        return False  # the same question again (b41 replay: "มีควายกี่ตัว" three times)
    if digs_deeper(sentence, st):
        return False  # 2 follow-ups asked: bridge to a new topic, no 3rd question on this one
    items = health_items(sentence, st)
    if items:
        if not st.may_ask_health():
            return False
        if any(st.known[i] or i in st.refused for i in items):
            return False
        # the open question first ("ช่วงนี้ร่างกายเป็นยังไงบ้าง"), then the checklist comes from what
        # she tells: one more direct question at most, and only about medicine
        if st.health_asks >= 1 and (items != ["medicine"] or st.asked["medicine"]):
            return False
    if st.sad and _HAPPY.search(sentence):
        return False
    if _PRAISE.search(sentence) and not st.sad:
        bare = len(_compact(_ENDINGS.sub("", sentence.strip()))) <= 14
        if st.praised_recently or bare:
            return False  # praise at most once in 3 replies, and never bare
    asking = is_question(sentence) or _ANY_QUESTION.search(sentence) or "หรือ" in sentence
    return not (not asking and st.med_reminded and _MED_REMIND.search(sentence))


def parrots(sentence: str, st: CallState) -> bool:
    """The sentence repeats a run of the elder's own words (~3+ words, b39: "เลี้ยงควายดูแลหลาน")."""
    a = _compact(_ENDINGS.sub("", sentence.strip()))
    b = _compact(st.last_said)
    if len(a) < PARROT_CHARS or len(b) < PARROT_CHARS:
        return False
    return any(a[i : i + PARROT_CHARS] in b for i in range(len(a) - PARROT_CHARS + 1))


def style_issues(text: str, st: CallState, urgent: bool = False) -> list[str]:
    """What a reply does wrong in style, as notes for one regeneration (b39 test: regenerate
    instead of cutting the reply down to an echo). Empty = fine."""
    if urgent:
        return []
    sents = sentences(text)
    issues: list[str] = []
    if any(not soft_ok(x, st, i == 0) for i, x in enumerate(sents)):
        issues.append(
            "มีประโยคที่ผิดจังหวะ (ถามสุขภาพเร็วหรือติดกันเกินไป ชมถี่เกินไป หรือถามหลังผู้สูงอายุตอบแค่ 'อืม')"
        )
    if st.phase != "closing" and len(sents) > MAX_SENTENCES:
        issues.append("ตอบเกิน 2 ประโยค")
    again = [x for x in sents if repeats_question(x, st.asked_questions)]
    if again:
        issues.append(f"ห้ามถามซ้ำคำถามที่ถามไปแล้ว ('{again[0]}') ให้ถามเรื่องใหม่ที่ต่อจากที่ผู้สูงอายุเพิ่งพูด")
    if any(parrots(x, st) for x in sents if not asks_something(x)):
        issues.append("ห้ามทวนคำของผู้สูงอายุ ให้ตอบด้วยคำของตัวเองแล้วถามต่อแบบเจาะจง")
    if any(digs_deeper(x, st) for x in sents):
        nxt = st.next_topics[0] if st.next_topics else "ของที่ชอบ"
        issues.append(
            f"ถามต่อเรื่อง '{st.topic}' ครบ 2 ข้อแล้ว ห้ามถามลึกในเรื่องเดิม "
            f"ให้เปลี่ยนไปเรื่อง '{nxt}' แบบสะพานด้วยคำจากเรื่องเดิม"
        )
    if st.phase != "closing" and any(_GOODBYE.search(x) for x in sents):
        issues.append("ยังไม่ถึงเวลาลา ห้ามลาและห้ามบอกว่าพรุ่งนี้จะโทรมา คุยต่อ")
    return issues


def health_items(sentence: str, st: CallState) -> list[Item]:
    """The health items a sentence asks about in this state. A mood reflection after the elder
    said she is sad ("…คงไม่ค่อยมีใครคุยด้วยใช่ไหมคะ") follows her lead: not a health question."""
    items = asked_items(sentence)
    if st.sad or (st.topic and not _MOOD_CHECK.search(sentence)):
        items = [i for i in items if i != "mood"]  # "ทำแล้วรู้สึกยังไง" about her story
    if st.ailment:  # she said she is unwell: asking about it is listening, not checking
        items = [i for i in items if i != "symptom"]
    return items


def filter_reply(text: str, st: CallState, strict: bool = True) -> tuple[str, bool]:
    """(what may be said, whether anything was dropped). At most one health question per reply;
    after a dropped question nothing else of the reply is said (it led up to that question)."""
    kept: list[str] = []
    dropped = False
    health = 0
    for s in sentences(text):
        ok = keep(s, st, first=not kept, strict=strict)
        if strict and ok and health_items(s, st) and not DANGER_ASK.search(s):
            health += 1
            ok = health <= 1
        if not ok:
            dropped = True
            if is_question(s) and not is_tag_question(s):
                break  # what came after a dropped question led up to it
            continue
        kept.append(s)
    if st.phase != "closing" and len(kept) > MAX_SENTENCES:
        # the first sentence, then the hand-back: a real question after it (not a tag question
        # like "…ใช่ไหมครับ"), else the second sentence
        rest = kept[1:]
        second = next((x for x in rest if asks_something(x)), rest[0])
        kept, dropped = [kept[0], second], True
    if st.phase == "closing":
        kept, cut = closing_lines(kept)
        dropped = dropped or cut
    return " ".join(kept), dropped


def goodbye_cut(sentence: str) -> tuple[str, bool]:
    """(the sentence up to "…โทรมาใหม่นะครับ", whether it is the goodbye line)."""
    end = _GOODBYE_END.search(sentence)
    if end:
        return sentence[: end.end()].strip(), True
    return sentence, bool(_GOODBYE.search(sentence))


def one_ask(text: str) -> str:
    """Up to and including the first real question (one question per reply; a tag question
    such as "…ใช่ไหมครับ" does not end it)."""
    kept: list[str] = []
    for x in sentences(text):
        kept.append(x)
        if asks_something(x):
            break
    return " ".join(kept)


def hands_back(text: str) -> bool:
    """The reply gives the talk back: a real question or an invitation to tell more."""
    return any(asks_something(x) or _INVITE.search(x) for x in sentences(text))


def closing_lines(kept: list[str]) -> tuple[list[str], bool]:
    """The goodbye: up to and including "พรุ่งนี้…โทรมาใหม่" once, at most 3 sentences (a good thing
    she told, one caring wish, tomorrow)."""
    out: list[str] = []
    for x in kept:
        if x in out:
            continue
        end = _GOODBYE_END.search(x)
        if end:
            out.append(x[: end.end()].strip())
            break
        out.append(x)
        if _GOODBYE.search(x):
            break
    if len(out) > 3:
        out = [out[0], out[-2], out[-1]]
    return out, out != kept
