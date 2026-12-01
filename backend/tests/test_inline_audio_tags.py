import json

import httpx
import pytest

from app.ai.tts import ElevenLabsTts, MemoryCache, TtsService

LINE = "สวัสดีครับคุณยาย วันนี้เป็นอย่างไรบ้างครับ"


def adapter(*, enabled=True, model="eleven_v4_turbo", cap=1500, status=200):
    seen = []

    def capture(req):
        seen.append(json.loads(req.content))
        return httpx.Response(status, content=b"MP3")

    provider = ElevenLabsTts(
        "synthetic-key",
        "test-voice",
        model,
        client=httpx.Client(transport=httpx.MockTransport(capture)),
    )
    return TtsService(
        provider, MemoryCache(), max_chars_per_call=cap, audio_tags_enabled=enabled
    ), seen


@pytest.mark.parametrize(
    ("cue", "tag"), [("warm", "[warmly]"), ("empathy", "[gently]"), ("cheerful", "[cheerfully]")]
)
def test_exact_provider_payload_and_independent_cache(cue, tag):
    svc, seen = adapter()
    assert svc.speak("same-call", LINE).reason == "ok"
    tagged = svc.speak("same-call", LINE, audio_cue=cue, urgent=False)
    assert tagged.reason == "ok" and tagged.billed_chars == len(tag + " " + LINE)
    assert svc.speak("other-call", LINE, audio_cue=cue, urgent=False).reason == "cached"
    assert seen == [
        {"text": LINE, "model_id": "eleven_v4_turbo"},
        {"text": tag + " " + LINE, "model_id": "eleven_v4_turbo"},
    ]


def test_plain_is_default_and_urgent_is_plain():
    for kw in ({"audio_cue": "warm"}, {"audio_cue": "warm", "urgent": True}, {"urgent": False}):
        svc, seen = adapter()
        svc.speak("call-code", LINE, **kw)
        assert seen[0]["text"] == LINE


def test_disabled_unsupported_and_invalid_cue_stay_plain():
    for flags, cue in (
        ({"enabled": False}, "warm"),
        ({"model": "eleven_flash_v2_5"}, "warm"),
        ({}, "[whispers]"),
    ):
        svc, seen = adapter(**flags)
        svc.speak("call-code", LINE, audio_cue=cue, urgent=False)
        assert seen[0]["text"] == LINE


def test_tag_does_not_push_an_otherwise_valid_line_past_caps():
    for line, cap in ((LINE, len(LINE)), ("ก" * 300, 1500)):
        svc, seen = adapter(cap=cap)
        speech = svc.speak("call-code", line, audio_cue="warm", urgent=False)
        assert speech.reason == "ok" and speech.billed_chars == len(line)
        assert seen[0]["text"] == line


def test_provider_error_keeps_existing_text_only_fallback():
    svc, seen = adapter(status=429)
    speech = svc.speak("call-code", LINE, audio_cue="warm", urgent=False)
    assert speech.reason == "provider_error" and speech.audio is None
    assert len(seen) == 1  # no surprise second provider charge/timeout
