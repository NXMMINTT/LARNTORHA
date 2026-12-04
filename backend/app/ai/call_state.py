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

Danger words skip all of this (red_flags.py and live_call: 1669 first, safety questions are never
dropped). This module has no app imports, so the agent's eval (LarnTorHaCloud) loads this file.
"""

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
ENOUGH_AI_TURNS = 8  # and from here on, a checklist that is mostly known closes the call
ENOUGH_KNOWN = 4
LONG_TELLING = 40  # an elder line longer than this (no spaces) is a story: listen, do not ask
RECENT_ACKS = 3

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
    r"ไปก่อน(นะ|จ้ะ|จ้า)|ไว้คุยกันใหม่|ไว้ค่อยคุย|พรุ่งนี้ค่อยคุย|ต้องไปแล้ว|ขอไปทำ|จะไปทำ.{0,12}ก่อน"
)
# Brushing a question off: annoyed, does not want to answer, asked too often.
_REFUSE = re.compile(
    r"ไม่อยาก(คุย|ตอบ|พูด|บอก)|ไม่ต้องถาม|อย่าถาม|เลิกถาม|ถามทำไม|ถามอยู่ได้|ถามอีกแล้ว|ถามบ่อย|"
    r"ถามทุกวัน|รำคาญ|น่ารำคาญ|พอแล้ว(เรื่อง|ไม่)|ไม่บอก|เรื่องของ(ยาย|ฉัน|ข้า|แม่)|ช่างมัน|"
    r"บ่อยาก(เว้า|ตอบ)|บ่ต้องถาม"
)
_SAD = re.compile(
    r"เหงา|เศร้า|ร้องไห้|ทุกข์|กลุ้ม|เครียด|เสียใจ|คิดถึง|ไม่มีใคร|อยู่คนเดียว|ท้อ|จากไป|เสียแล้ว|"
    r"ตายแล้ว|ไม่สบายใจ|น้อยใจ|เบื่อ|ห่วง|กังวล|ลำบาก"
)
_NOT_SAD = re.compile(r"(ไม่|บ่)(ได้)?(เหงา|เศร้า|เบื่อ|เครียด|กังวล)")

# ---------------------------------------------------------------- what น้องหลาน asks

QUESTION = re.compile(
    r"(ไหม|มั้ย|หรือยัง|หรือเปล่า|รึเปล่า|บ้าง|อะไร|ยังไง|เมื่อไร|ที่ไหน|ใช่ไหม)\s*(ครับ|คะ|ค่ะ)?\s*"
    r"(ยาย|ตา|คุณ\S{0,10}|แม่\S{0,6}|พ่อ\S{0,6})?\s*[?]?\s*$|\?\s*$"
)
_ASKED: dict[Item, re.Pattern[str]] = {
    "food": re.compile(r"(กิน|ทาน)ข้าว|อาหาร|มื้อ|หิว|อิ่ม|อร่อย|(กิน|ทาน)(อะไร|แล้ว)(?!.{0,6}ยา)"),
    "sleep": re.compile(r"นอน|หลับ|ตื่น"),
    # Not a bare "ยา": ยาย (grandma), ยาว, ยาก would count. Medicine phrases only (guide.py).
    "medicine": re.compile(
        r"(กิน|ทาน|เรื่อง|ลืม)ยา|ยา(ตาม|ตอน|ประจำ|เช้า|เย็น|ก่อน|หลัง|แล้ว|หรือ|วันนี้|เรียบร้อย|มื้อ)"
    ),
    "symptom": re.compile(r"ปวด|เจ็บ|ไม่สบาย|เวียน|ป่วย|เมื่อย|แข็งแรง|สุขภาพ|ร่างกาย|ไข้|ไอ"),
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


def is_question(sentence: str) -> bool:
    return bool(QUESTION.search(sentence.strip()))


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

    def unknown(self) -> list[Item]:
        return [i for i in ITEMS if not self.known[i] and i not in self.refused]

    def may_ask_health(self) -> bool:
        return (
            self.phase == "health_weave"
            and not self.long_telling
            and not self.silence
            and not self.refused  # once brushed off, no more health questions in this call
            and not self.sad
            and self.health_asks < MAX_HEALTH_ASKS
        )


def state(history: Sequence[Any]) -> CallState:
    lines = _pairs(history)
    known: dict[Item, bool] = dict.fromkeys(ITEMS, False)
    asked: dict[Item, int] = dict.fromkeys(ITEMS, 0)
    refused: set[Item] = set()
    ack_history: list[set[str]] = []
    health_asks = 0
    elder_turns = 0
    ai_turns = 0
    blocks: list[str] = []  # what the elder said in each turn
    last_asked: list[Item] = []
    prev = ""
    for speaker, text in lines:
        if speaker == "ai":
            ai_turns += 1
            ack_history.append(ack_words(text))
            last_asked = []
            for s in sentences(text):
                items = asked_items(s)
                if items and not DANGER_ASK.search(s):
                    health_asks += 1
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
    if elder_turns == 0:
        phase: Phase = "greeting"
    elif (
        wants_end
        or ai_turns >= CLOSE_AI_TURNS
        or (ai_turns >= ENOUGH_AI_TURNS and sum(known.values()) >= ENOUGH_KNOWN)
    ):
        phase = "closing"
    elif elder_turns <= CHAT_ELDER_TURNS:
        phase = "chat"  # the replies to the elder's 1st and 2nd turns
    else:
        phase = "health_weave"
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
    )


def elder_since_ai(lines: Sequence[tuple[str, str]]) -> str:
    said: list[str] = []
    for speaker, text in reversed(lines):
        if speaker == "ai":
            break
        said.insert(0, text)
    return " ".join(said).strip()


# ---------------------------------------------------------------- the note for the model


def note(st: CallState, me: str = "ผม", r: str = "ครับ") -> str:
    """The hidden context for this reply ([ระบบ] note): phase, checklist and the rules of the
    moment. Thai, short; the agent prompt explains the words."""
    q = "คะ" if r == "ค่ะ" else r  # a question ends with คะ in the female voice
    na = "นะคะ" if r == "ค่ะ" else f"นะ{r}"
    parts: list[str] = []
    known = [LABEL[i] for i in ITEMS if st.known[i]]
    unknown = [LABEL[i] for i in st.unknown()]
    if st.phase == "greeting":
        parts.append("ช่วงทักทาย: เปิดเรื่องคุยเบา ๆ จากเรื่องที่จำได้ถ้ามี ห้ามถามเรื่องสุขภาพหรือยา")
    elif st.phase == "chat":
        parts.append("ช่วงคุยเล่น: คุยต่อจากเรื่องที่ผู้สูงอายุเล่า ห้ามถามเรื่องสุขภาพ การกิน การนอน หรือยาในรอบนี้")
    elif st.phase == "health_weave":
        if st.may_ask_health() and unknown:
            parts.append(
                "ช่วงแทรกเรื่องสุขภาพ: ถ้าเข้ากับเรื่องที่คุยอยู่ ถามได้ 1 ข้อจากที่ยังไม่รู้ ("
                + ", ".join(unknown)
                + ") แบบเป็นสะพานจากเรื่องที่คุย ห้ามถามโต้ง ๆ"
            )
        else:
            parts.append("ช่วงคุยต่อ: รอบนี้ห้ามถามเรื่องสุขภาพหรือยา คุยต่อจากเรื่องที่เล่า")
    else:
        parts.append(
            f"ช่วงลา: ลาอย่างอบอุ่น เอ่ยถึงเรื่องดี ๆ 1 เรื่องที่ผู้สูงอายุเล่าวันนี้ "
            f"แล้วพูดว่า 'พรุ่งนี้{me}โทรมาใหม่{na}' ห้ามถามอะไรเพิ่ม"
        )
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
    if st.recent_acks:
        parts.append("คำรับที่เพิ่งใช้ ห้ามใช้ซ้ำ: " + ", ".join(dict.fromkeys(st.recent_acks)))
    parts.append("รับคำหรือสะท้อนสิ่งที่ผู้สูงอายุพูดแบบเจาะจงก่อน แล้วค่อยต่อ ตอบ 1–2 ประโยค คำถามไม่เกิน 1 ข้อ")
    return " · ".join(parts)


# ---------------------------------------------------------------- guards on what the model wrote


def keep(sentence: str, st: CallState, first: bool) -> bool:
    """Whether one sentence of the model's reply may be spoken in this state. Safety lines and
    danger-symptom questions always pass (callers never send 1669/1323 here)."""
    if DANGER_ASK.search(sentence):
        return True
    items = asked_items(sentence)
    if items:
        if not st.may_ask_health():
            return False
        if any(st.known[i] or i in st.refused for i in items):
            return False
    if st.sad and _HAPPY.search(sentence):
        return False
    # a bare acknowledgement ("ดีเลยครับ") that one of the last 3 replies already used
    bare = first and len(_compact(_ENDINGS.sub("", sentence.strip()))) <= 16
    return not (bare and set(_ACK.findall(sentence)) & set(st.recent_acks))


def filter_reply(text: str, st: CallState) -> tuple[str, bool]:
    """(what may be said, whether anything was dropped). At most one health question per reply;
    after a dropped question nothing else of the reply is said (it led up to that question)."""
    kept: list[str] = []
    dropped = False
    health = 0
    for s in sentences(text):
        ok = keep(s, st, first=not kept)
        if ok and asked_items(s) and not DANGER_ASK.search(s):
            health += 1
            ok = health <= 1
        if not ok:
            dropped = True
            if is_question(s):
                break
            continue
        kept.append(s)
    return " ".join(kept), dropped
