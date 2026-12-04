"""Was a line heard clearly? (4 Dec: test calls were almost never green because misheard lines
were counted as something wrong.)

One check for the live call and the summary after it:
- clear line: the elder's words can be evidence for yellow;
- unclear line (low Transcribe word confidence, or no meaning): "unknown", never evidence for
  yellow. Danger words are still red in any line (safety first, red_flags.py);
- gibberish (no meaning at all, e.g. "ดกดกดก"): not sent to the agent; น้องหลาน asks again.
"""

import re
from collections.abc import Sequence

from app.domain.models import TranscriptTurn

# Mean of Transcribe streaming's per-word Confidence for the line (useSpeech.ts sends it).
UNCLEAR_CONFIDENCE = 0.55
# More than this share of the elder's lines unclear: the card says the line was bad today.
MOSTLY_UNCLEAR = 0.5

# The same 1-3 characters three times or more ("ดกดกดก", "อะอะอะ", 30 Nov).
_GARBLED = re.compile(r"(.{1,3})\1{2,}")
_LAUGH = re.compile(r"^(?:ฮ่?า|ฮ่?ะ|5|ฮิ|คิ)+$")
# Thai vowels and tone marks: a run of 6+ Thai letters with none of them is not a sentence.
_VOWEL = re.compile(r"[ะ-ฺเ-๎]")
_CONSONANT = re.compile("[" + chr(0x0E01) + "-" + chr(0x0E2E) + "]")  # ก-ฮ ("555" is laughing)
_NOISE = re.compile(r"[\s.…,!?\-–—\"'()]+")


def is_gibberish(text: str) -> bool:
    """No meaning at all: empty, a garbled repeat, or Thai letters without a single vowel."""
    s = _NOISE.sub("", text)
    if not s:
        return True
    if _LAUGH.match(s):
        return False  # laughing is an answer
    # A garbled run that is much of the line ("ดกดกดก ม่าย"), not a word said three times inside
    # a clear sentence ("ไปวัดมา ดีจ้าจ้าจ้า หลานมาด้วย").
    runs = list(_GARBLED.finditer(s))
    vowelless = sum(len(m.group(0)) for m in runs if not _VOWEL.search(m.group(1)))
    if vowelless * 5 >= len(s) * 2 or sum(len(m.group(0)) for m in runs) * 5 >= len(s) * 4:
        return True  # 40%+ of the line is a vowel-less run, or 80%+ is any run ("อะอะอะ")
    thai = re.sub(r"[^฀-๿]", "", s)
    return len(thai) >= 6 and not _VOWEL.search(thai)


def has_garbled_run(text: str) -> bool:
    """A run like "ดกดกดก" anywhere in the line: a repeated piece without a vowel (a real word
    said three times, "จ้าจ้าจ้า", has one and is fine)."""
    s = _NOISE.sub("", text)
    return any(
        _CONSONANT.search(m.group(1)) and not _VOWEL.search(m.group(1))
        for m in _GARBLED.finditer(s)
    )


def is_unclear(turn: TranscriptTurn) -> bool:
    """Low word confidence, a garbled run, or no meaning. Only the elder's lines are judged."""
    if turn.speaker != "elder":
        return False
    low = turn.asr_confidence is not None and turn.asr_confidence < UNCLEAR_CONFIDENCE
    return low or has_garbled_run(turn.text) or is_gibberish(turn.text)


def unclear_ratio(turns: Sequence[TranscriptTurn]) -> float | None:
    """Share of the elder's lines that were unclear (None: the elder said nothing)."""
    elder = [t for t in turns if t.speaker == "elder"]
    if not elder:
        return None
    return round(sum(is_unclear(t) for t in elder) / len(elder), 2)


def clear_elder_text(turns: Sequence[TranscriptTurn]) -> str:
    """What the elder said clearly, without spaces (for checking evidence)."""
    return "".join(
        re.sub(r"\s+", "", t.text) for t in turns if t.speaker == "elder" and not is_unclear(t)
    )
