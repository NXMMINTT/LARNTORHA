"""When น้องหลาน may bring up an old story (Mymint, 3 Dec): only in the greeting (she has
spoken at most twice) while the elder is not telling something new, or when what the elder just
said shares a word with the story.

The agent applies the same rules (LarnTorHaCloud/app/LarnTorHa/agent/recall_gate.py); this copy
covers the backend's own fallback path (Converse, when AgentCore is down). Keep the two alike.
"""

import re
from collections.abc import Sequence

from app.domain.models import TranscriptTurn

GREETING_AI_TURNS = 2
NEW_STORY_CHARS = 20
_STOP = (
    "เล่าเรื่อง",
    "เรื่อง",
    "หรือ",
    "ดูแล",
    "เล่นกับ",
    "ให้อาหาร",
    "ที่",
    "และ",
    "กับ",
    "ของ",
    "ไปมาหาสู่",
)
_GENERIC = {"ปลูก", "เล่น", "ไปหา", "ไปเท", "กินข", "ทำกั", "ลูกห", "หลาน", "วันน", "เมื่", "ไปตล"}
_SPACE = re.compile(r"[\s​]+")


def _compact(text: str) -> str:
    return _SPACE.sub("", text)


def keywords(story: str) -> set[str]:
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
            out |= {chunk[i : i + 4] for i in range(len(chunk) - 3)} - _GENERIC
    return out


def allowed(story: str, history: Sequence[TranscriptTurn]) -> bool:
    said: list[str] = []
    for t in reversed(history):
        if t.speaker == "ai":
            break
        if t.speaker == "elder":
            said.insert(0, t.text)
    text = _compact(" ".join(said))
    if text and any(k in text for k in keywords(story)):
        return True
    ai_turns = sum(1 for t in history if t.speaker == "ai")
    return ai_turns <= GREETING_AI_TURNS and len(text) <= NEW_STORY_CHARS


def gate(stories: Sequence[str], history: Sequence[TranscriptTurn]) -> list[str]:
    return [s for s in stories if allowed(s, history)]
