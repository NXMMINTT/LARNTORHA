"""When น้องหลาน may bring up an old story (decided by Mymint, 3 Dec), in code, not only in the prompt.

An old story from memory reaches the model only
  - in the greeting (น้องหลาน has spoken at most twice) while the elder is not telling something new, or
  - when what the elder just said shares a word with that story.
While the elder is telling a new story, the old ones are left out, so they cannot be slipped in.
"Topics the elder does not want to talk about" are always kept.

The same rules live in backend/app/ai/recall_gate.py (the backend's own fallback path); keep them alike.
"""
import re

GREETING_AI_TURNS = 2  # น้องหลาน's first two lines are the greeting
NEW_STORY_CHARS = 20  # the elder's line (no spaces) longer than this = telling something

STORY_PREFIXES = ("เรื่องที่จำได้", "เรื่องที่เคยคุย")
# Joining words of the memory notes ("เล่าเรื่องปลูกหรือดูแลผักบุ้ง"): never a reason to call a line related.
_STOP = ("เล่าเรื่อง", "เรื่อง", "หรือ", "ดูแล", "เล่นกับ", "ให้อาหาร", "ที่", "และ", "กับ", "ของ", "ไปมาหาสู่",
         "ใช้ได้ไม่เกิน2เรื่องเมื่อเข้ากับบทสนทนา")
# Everyday 4-letter pieces that say nothing about which story it is ("ปลูกอ้อย" is not "ปลูกผักบุ้ง").
_GENERIC = {"ปลูก", "เล่น", "ไปหา", "ไปเท", "กินข", "ทำกั", "ลูกห", "หลาน", "วันน", "เมื่", "ไปตล"}
_SPACE = re.compile(r"[\s​]+")


def _compact(text: str) -> str:
    return _SPACE.sub("", text)


def keywords(story: str) -> set[str]:
    """Words of a story: chunks between the joining words; a short chunk (a noun like แมว) is a keyword
    itself, a long one gives its 4-letter pieces (minus everyday ones)."""
    text = _compact(story)
    for w in sorted(_STOP, key=len, reverse=True):
        text = text.replace(w, "|")
    out: set[str] = set()
    for chunk in text.split("|"):
        if len(chunk) < 3:
            continue
        if len(chunk) <= 5:
            out.add(chunk)
        else:
            out |= {chunk[i:i + 4] for i in range(len(chunk) - 3)} - _GENERIC
    return out


def related(said: str, story: str) -> bool:
    text = _compact(said)
    return any(k in text for k in keywords(story))


def _split(history: list) -> tuple[int, str]:
    """(how many times น้องหลาน has spoken, what the elder said since her last line)."""
    turns = [t for t in history if isinstance(t, dict) and t.get("speaker") in ("ai", "elder")]
    said: list[str] = []
    for t in reversed(turns):
        if t["speaker"] == "ai":
            break
        said.insert(0, str(t.get("text", "")))
    return sum(1 for t in turns if t["speaker"] == "ai"), " ".join(said)


def allowed(story: str, history: list) -> bool:
    ai_turns, said = _split(history)
    if said and related(said, story):
        return True
    telling = len(_compact(said)) > NEW_STORY_CHARS
    return ai_turns <= GREETING_AI_TURNS and not telling


def gate_story(last_story: str | None, history: list) -> str | None:
    """The profile's last_story with the old stories this turn may not use taken out."""
    if not last_story:
        return last_story
    kept: list[str] = []
    held_back = False
    for part in last_story.split(" · "):
        prefix = next((p for p in STORY_PREFIXES if part.startswith(p)), None)
        if prefix is None:  # e.g. the topics the elder does not want to talk about: always kept
            kept.append(part)
            continue
        head, _, items = part.partition(": ")
        sep = "; " if "; " in items else ", "
        ok = [s for s in items.split(sep) if s.strip() and allowed(s, history)]
        if ok:
            kept.append(f"{head}: {sep.join(ok)}")
        else:
            held_back = True
    if held_back and not any(p.startswith(STORY_PREFIXES) for p in kept):
        # Not "no stories" (eval 3 Dec: the female voice then took the call as done and hung up).
        kept.insert(0, HELD_BACK)
    return " · ".join(kept) or None


HELD_BACK = "มีเรื่องเก่า แต่ตอนนี้ยังไม่พูดถึง ให้คุยต่อจากเรื่องที่ยายเพิ่งเล่า ยังไม่ต้องลา"
