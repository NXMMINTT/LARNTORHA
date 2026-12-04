"""TTS adapter: credit rules and 'the call never hangs on TTS' (CLAUDE.md §00.1)."""

import json
from typing import Any

import httpx
import pytest

from app.ai.tts import (
    ElevenLabsTts,
    FakeTts,
    MemoryCache,
    S3Cache,
    TtsError,
    TtsService,
    call_ref,
    make_tts,
)

SENTENCE = "สวัสดีครับคุณยาย ผมน้องหลาน ผู้ช่วย AI ครับ"


class CountingTts(FakeTts):
    def __init__(self, fail: bool = False) -> None:
        super().__init__()
        self.calls: list[str] = []
        self.fail = fail

    def synthesize(self, text: str) -> bytes:
        self.calls.append(text)
        if self.fail:
            raise TtsError("http_500")
        return b"AUDIO:" + text.encode()


def test_fake_returns_playable_wav() -> None:
    audio = FakeTts().synthesize("สวัสดี")
    assert audio[:4] == b"RIFF" and audio[8:12] == b"WAVE"


def test_repeat_sentence_is_cached_and_not_billed() -> None:
    p = CountingTts()
    svc = TtsService(p, MemoryCache())
    first = svc.speak("call_aaaa1111", SENTENCE)
    second = svc.speak("call_bbbb2222", "  " + SENTENCE.replace(" ", "  ") + " ")
    assert first.reason == "ok" and first.billed_chars == len(SENTENCE)
    assert second.reason == "cached" and second.cached and second.billed_chars == 0
    assert second.audio == first.audio
    assert p.calls == [SENTENCE]  # whitespace-normalized text hits the same cache entry


def test_cache_key_depends_on_voice_and_model() -> None:
    a = TtsService(FakeTts(voice_id="v1"), MemoryCache())
    b = TtsService(FakeTts(voice_id="v2"), MemoryCache())
    c = TtsService(FakeTts(voice_id="v1", model_id="other"), MemoryCache())
    assert len({a.cache_key("x"), b.cache_key("x"), c.cache_key("x")}) == 3


def test_provider_failure_returns_text_only() -> None:
    svc = TtsService(CountingTts(fail=True), MemoryCache())
    s = svc.speak("call_aaaa1111", SENTENCE)
    assert s.audio is None and s.reason == "provider_error" and s.billed_chars == 0
    assert svc.billed_for("call_aaaa1111") == 0


def test_per_call_cap_stops_billing_but_keeps_cache() -> None:
    p = CountingTts()
    svc = TtsService(p, MemoryCache(), max_chars_per_call=20)
    assert svc.speak("call_cap00001", "ก" * 15).reason == "ok"
    over = svc.speak("call_cap00001", "ข" * 10)
    assert over.audio is None and over.reason == "call_cap"
    assert svc.speak("call_cap00001", "ก" * 15).reason == "cached"  # free, so still spoken
    assert svc.speak("call_other001", "ข" * 10).reason == "ok"  # the cap is per call
    assert svc.billed_for("call_cap00001") == 15


@pytest.mark.parametrize("text,reason", [("   ", "empty"), ("ก" * 301, "too_long")])
def test_rejects_empty_and_long_text(text: str, reason: str) -> None:
    p = CountingTts()
    s = TtsService(p, MemoryCache()).speak("call_aaaa1111", text)
    assert s.audio is None and s.reason == reason and p.calls == []


def test_log_has_chars_and_no_text_or_call_id(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO", logger="larntorha.tts")
    svc = TtsService(CountingTts(), MemoryCache())
    svc.speak("call_secret_id", SENTENCE)
    svc.speak("call_secret_id", "ไปนะครับ")
    text = caplog.text
    assert f"chars={len(SENTENCE)}" in text and f"call_total={len(SENTENCE) + 8}" in text
    assert SENTENCE not in text and "call_secret_id" not in text
    assert call_ref("call_secret_id") in text


def test_elevenlabs_request_shape_and_key_header() -> None:
    seen: dict[str, Any] = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen["url"] = str(req.url)
        seen["key"] = req.headers.get("xi-api-key")
        seen["body"] = json.loads(req.content)
        return httpx.Response(200, content=b"MP3")

    tts = ElevenLabsTts(
        api_key="k-test",
        voice_id="voice123",
        model_id="eleven_v4_turbo",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    assert tts.synthesize("สวัสดี") == b"MP3"
    assert seen["url"].startswith("https://api.elevenlabs.io/v1/text-to-speech/voice123")
    assert "output_format=mp3_22050_32" in seen["url"]
    assert seen["key"] == "k-test"
    assert seen["body"] == {"text": "สวัสดี", "model_id": "eleven_v4_turbo"}


@pytest.mark.parametrize(
    "response",
    [httpx.Response(401, text="invalid api key k-test"), httpx.Response(200, content=b"")],
)
def test_elevenlabs_errors_raise_without_body(response: httpx.Response) -> None:
    tts = ElevenLabsTts(
        api_key="k-test",
        voice_id="v",
        model_id="m",
        client=httpx.Client(transport=httpx.MockTransport(lambda _: response)),
    )
    with pytest.raises(TtsError) as e:
        tts.synthesize("สวัสดี")
    assert "k-test" not in str(e.value)


def test_elevenlabs_timeout_becomes_text_only() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=req)

    tts = ElevenLabsTts(
        api_key="k",
        voice_id="v",
        model_id="m",
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    s = TtsService(tts, MemoryCache()).speak("call_aaaa1111", SENTENCE)
    assert s.audio is None and s.reason == "provider_error"


class FakeS3:
    def __init__(self, fail: bool = False) -> None:
        self.objects: dict[str, bytes] = {}
        self.fail = fail

    def get_object(self, Bucket: str, Key: str) -> dict[str, Any]:
        if self.fail or Key not in self.objects:
            raise KeyError(Key)

        class Body:
            def __init__(self, data: bytes) -> None:
                self.data = data

            def read(self) -> bytes:
                return self.data

        return {"Body": Body(self.objects[Key])}

    def put_object(self, Bucket: str, Key: str, Body: bytes, ContentType: str) -> None:
        if self.fail:
            raise ConnectionError("down")
        self.objects[Key] = Body


def test_s3_cache_round_trip_and_errors_are_misses() -> None:
    s3 = FakeS3()
    p = CountingTts()
    svc = TtsService(p, S3Cache("bucket", s3))
    svc.speak("call_aaaa1111", SENTENCE)
    assert list(s3.objects) == ["tts/" + svc.cache_key(SENTENCE)]
    assert svc.speak("call_bbbb2222", SENTENCE).cached
    broken = TtsService(CountingTts(), S3Cache("bucket", FakeS3(fail=True)))
    assert broken.speak("call_aaaa1111", SENTENCE).reason == "ok"  # cache down ≠ call down


def test_make_tts_requires_key_and_voice_for_elevenlabs() -> None:
    with pytest.raises(RuntimeError):
        make_tts("elevenlabs", api_key="k", voice_id="", model_id="m")
    assert make_tts("fake").provider.name == "fake"


def test_call_longer_than_cap_stops_speaking() -> None:
    now = [0.0]
    svc = TtsService(CountingTts(), MemoryCache(), max_call_sec=600, clock=lambda: now[0])
    assert svc.speak("call_long_0001", "สวัสดีครับ").reason == "ok"
    now[0] = 599
    assert svc.speak("call_long_0001", "ยังคุยได้ครับ").reason == "ok"
    now[0] = 601
    late = svc.speak("call_long_0001", "เกินเวลาแล้วครับ")
    assert late.audio is None and late.reason == "call_too_long"
    assert svc.speak("call_new_00001", "สายใหม่ครับ").reason == "ok"  # per call


def test_s3_cache_upload_can_run_after_the_audio_is_returned() -> None:
    """5 Dec (speed): on the live service the S3 upload does not hold the audio back."""
    s3 = FakeS3()
    cache = S3Cache("bucket", s3, background=True)
    svc = TtsService(CountingTts(), cache)
    assert svc.speak("call_aaaa1111", SENTENCE).reason == "ok"
    cache.flush()
    assert list(s3.objects) == ["tts/" + svc.cache_key(SENTENCE)]
    broken = S3Cache("bucket", FakeS3(fail=True), background=True)
    broken.put("k", b"x", "audio/mpeg")
    broken.flush()  # a failed background upload is only logged


def test_elevenlabs_keeps_one_client_for_every_sentence() -> None:
    svc = make_tts("elevenlabs", api_key="k", voice_id="v", model_id="m")
    first = svc.provider
    assert isinstance(first, ElevenLabsTts) and first.client is not None
    second = svc.voice("v2")
    assert isinstance(second, ElevenLabsTts) and second.client is first.client
