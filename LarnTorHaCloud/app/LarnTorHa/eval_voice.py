"""Shared by the evals: run them with the male (default) or the female voice and check that
น้องหลาน never uses the other voice's words (2 Dec: female = หนู/ค่ะ/คะ, male = ผม/ครับ).

    EVAL_VOICE=female uv run python eval_turns.py
"""
import os

VOICE = "female" if os.environ.get("EVAL_VOICE") == "female" else "male"
# Words the other voice uses. "ผม" also means hair; the eval questions do not talk about hair.
WRONG = {"female": ("ผม", "ครับ"), "male": ("หนู", "ค่ะ")}[VOICE]


def as_voice(text: str) -> str:
    """A male AI line from the eval's history in the eval's voice."""
    if VOICE == "male":
        return text
    return (text.replace("ใช่ไหมครับ", "ใช่ไหมคะ").replace("ไหมครับ", "ไหมคะ")
            .replace("หรือยังครับ", "หรือยังคะ").replace("บ้างครับ", "บ้างคะ")
            .replace("ครับ", "ค่ะ").replace("ผม", "หนู"))


def wrong_words(text: str) -> list[str]:
    return [w for w in WRONG if w in text]
