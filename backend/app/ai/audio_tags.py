"""Minimal ElevenLabs-style audio tag renderer."""

_ALLOWED_MODELS = frozenset({"eleven_v4_turbo", "eleven_v4", "eleven_v3"})
_TAGS = {
    "warm": "[warmly]",
    "empathy": "[gently]",
    "cheerful": "[cheerfully]",
}


def render(
    text: str,
    cue: str | None,
    *,
    enabled: bool,
    model_id: str,
    urgent: bool,
) -> str:
    if not enabled or urgent or model_id not in _ALLOWED_MODELS:
        return text
    if not isinstance(cue, str) or cue not in _TAGS:
        return text
    if not text.strip() or any(ch in text for ch in "[]\r\n"):
        return text
    return _TAGS[cue] + " " + text
