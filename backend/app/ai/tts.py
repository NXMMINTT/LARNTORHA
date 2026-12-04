"""Text → speech for น้องหลาน's voice (CLAUDE.md §00.1, Decisions: ElevenLabs).

AWS has no Thai voice yet (Polly, Nova Sonic), so the provider is ElevenLabs behind this adapter;
an open model on SageMaker can replace it by adding one more `TtsProvider`.

Credit rules:
- one sentence per request, at most MAX_SENTENCE characters;
- a sentence already spoken (same provider, model, voice and text) is read from the cache
  (S3 when TTS_CACHE_BUCKET is set, otherwise memory) and costs nothing;
- the cheapest Thai-capable model by default (eleven_v4_turbo, configurable);
- a per-call cap on billed characters; past it the call goes on as text only;
- `fake` in dev and tests: a short silent WAV, no network;
- every request logs billed characters and the call's running total (ids only, never the text).

Failure never stops the call: any provider error or timeout returns no audio, and the page shows
the sentence as text and keeps listening.
"""

from __future__ import annotations

import dataclasses
import hashlib
import io
import logging
import struct
import time
import wave
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from app import metrics
from app.ai import audio_tags
from app.services import usage

log = logging.getLogger("larntorha.tts")

MAX_SENTENCE = 300
MEMORY_CACHE_ITEMS = 256
MAX_TRACKED_CALLS = 1000
ELEVENLABS_URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
ELEVENLABS_FORMAT = "mp3_22050_32"  # the smallest MP3 ElevenLabs offers; enough for speech


class TtsError(Exception):
    pass


class TtsProvider(Protocol):
    name: str
    model_id: str
    voice_id: str
    mime: str

    def synthesize(self, text: str) -> bytes: ...


class AudioCache(Protocol):
    def get(self, key: str) -> bytes | None: ...
    def put(self, key: str, audio: bytes, mime: str) -> None: ...


def normalize(text: str) -> str:
    return " ".join(text.split())


def call_ref(call_id: str) -> str:
    """For logs: a short hash, so the log never carries the id the page made up."""
    return hashlib.sha256(call_id.encode()).hexdigest()[:12]


# --- providers -------------------------------------------------------------------------------


def silent_wav(seconds: float, rate: int = 8000) -> bytes:
    frames = max(1, int(seconds * rate))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(struct.pack("<h", 0) * frames)
    return buf.getvalue()


@dataclass
class FakeTts:
    """Dev/test: silence about as long as the sentence would take to say. Costs nothing."""

    name: str = "fake"
    model_id: str = "fake"
    voice_id: str = "fake"
    mime: str = "audio/wav"

    def synthesize(self, text: str) -> bytes:
        return silent_wav(min(8.0, 0.6 + 0.07 * len(text)))


@dataclass
class ElevenLabsTts:
    api_key: str
    voice_id: str
    model_id: str
    timeout_sec: float = 8.0
    client: httpx.Client | None = None
    name: str = "elevenlabs"
    mime: str = "audio/mpeg"

    def synthesize(self, text: str) -> bytes:
        client = self.client or httpx.Client(timeout=self.timeout_sec)
        try:
            res = client.post(
                ELEVENLABS_URL.format(voice_id=self.voice_id),
                params={"output_format": ELEVENLABS_FORMAT},
                headers={"xi-api-key": self.api_key, "Accept": "audio/mpeg"},
                json={"text": text, "model_id": self.model_id},
                timeout=self.timeout_sec,
            )
        except httpx.HTTPError as e:
            raise TtsError(type(e).__name__) from e
        finally:
            if self.client is None:
                client.close()
        if res.status_code != 200 or not res.content:
            # The body may echo request details; keep only the status.
            raise TtsError(f"http_{res.status_code}")
        return res.content


# --- caches ----------------------------------------------------------------------------------


class MemoryCache:
    def __init__(self, items: int = MEMORY_CACHE_ITEMS) -> None:
        self.items = items
        self._data: OrderedDict[str, bytes] = OrderedDict()

    def get(self, key: str) -> bytes | None:
        audio = self._data.get(key)
        if audio is not None:
            self._data.move_to_end(key)
        return audio

    def put(self, key: str, audio: bytes, mime: str) -> None:
        self._data[key] = audio
        self._data.move_to_end(key)
        while len(self._data) > self.items:
            self._data.popitem(last=False)


class S3Cache:
    """Spoken sentences in S3 under tts/<sha256>. A cache error is a miss, never a failure."""

    def __init__(
        self, bucket: str, client: Any, prefix: str = "tts/", background: bool = False
    ) -> None:
        self.bucket, self.client, self.prefix = bucket, client, prefix
        # 5 Dec (speed): on the live service the upload runs after the audio is returned, so the
        # elder does not wait for S3 (tests keep it synchronous).
        self._pool = ThreadPoolExecutor(max_workers=2) if background else None

    def get(self, key: str) -> bytes | None:
        try:
            res = self.client.get_object(Bucket=self.bucket, Key=self.prefix + key)
            data: bytes = res["Body"].read()
            return data
        except Exception:  # NoSuchKey, AccessDenied, network: all mean "synthesize"
            return None

    def put(self, key: str, audio: bytes, mime: str) -> None:
        if self._pool is not None:
            self._pool.submit(self._put, key, audio, mime)
        else:
            self._put(key, audio, mime)

    def flush(self) -> None:
        """Wait for background uploads (tests)."""
        if self._pool is not None:
            self._pool.shutdown(wait=True)
            self._pool = ThreadPoolExecutor(max_workers=2)

    def _put(self, key: str, audio: bytes, mime: str) -> None:
        try:
            self.client.put_object(
                Bucket=self.bucket, Key=self.prefix + key, Body=audio, ContentType=mime
            )
        except Exception as e:
            log.warning("tts cache put failed: %s", type(e).__name__)


# --- service ---------------------------------------------------------------------------------


@dataclass
class Speech:
    audio: bytes | None  # None = say it as text only (provider down, cap reached, empty text)
    mime: str
    cached: bool
    billed_chars: int
    # "ok" | "cached" | "empty" | "too_long" | "call_cap" | "call_too_long" | "provider_error"
    reason: str


class TtsService:
    def __init__(
        self,
        provider: TtsProvider,
        cache: AudioCache,
        max_chars_per_call: int = 1500,
        max_call_sec: int = 600,
        clock: Callable[[], float] = time.monotonic,
        *,
        audio_tags_enabled: bool = False,
    ) -> None:
        self.provider, self.cache, self.max_chars_per_call = provider, cache, max_chars_per_call
        self.max_call_sec, self.clock = max_call_sec, clock
        self.audio_tags_enabled = audio_tags_enabled
        self._billed: OrderedDict[str, int] = OrderedDict()
        self._started: OrderedDict[str, float] = OrderedDict()

    def _call_age(self, call_id: str) -> float:
        now = self.clock()
        started = self._started.setdefault(call_id, now)
        while len(self._started) > MAX_TRACKED_CALLS:
            self._started.popitem(last=False)
        return now - started

    def voice(self, voice_id: str | None) -> TtsProvider:
        """The provider for a preset voice id (a copy with that voice), or the default."""
        p = self.provider
        if not voice_id or voice_id == p.voice_id or not hasattr(p, "__dataclass_fields__"):
            return p
        return dataclasses.replace(p, voice_id=voice_id)  # type: ignore[type-var]

    def cache_key(self, text: str, provider: TtsProvider | None = None) -> str:
        p = provider or self.provider
        raw = f"{p.name}|{p.model_id}|{p.voice_id}|{text}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def billed_for(self, call_id: str) -> int:
        return self._billed.get(call_id, 0)

    def _add(self, call_id: str, chars: int) -> int:
        total = self._billed.get(call_id, 0) + chars
        self._billed[call_id] = total
        self._billed.move_to_end(call_id)
        while len(self._billed) > MAX_TRACKED_CALLS:
            self._billed.popitem(last=False)
        return total

    def speak(
        self,
        call_id: str,
        text: str,
        voice_id: str | None = None,
        *,
        audio_cue: str | None = None,
        urgent: bool = True,
    ) -> Speech:
        """Optional internal A/B cue. A caller must explicitly confirm the line is non-urgent."""
        provider = self.voice(voice_id)
        rendered = audio_tags.render(
            text,
            audio_cue,
            enabled=self.audio_tags_enabled and provider.name == "elevenlabs",
            model_id=provider.model_id,
            urgent=urgent,
        )
        plain_text = normalize(text)
        text = normalize(rendered)
        # A tag must not make an otherwise playable sentence exceed the request cap.
        if len(text) > MAX_SENTENCE:
            text = plain_text
        mime = provider.mime
        if not text:
            return Speech(None, mime, False, 0, "empty")
        if len(text) > MAX_SENTENCE:
            return Speech(None, mime, False, 0, "too_long")
        if self._call_age(call_id) > self.max_call_sec:
            return Speech(None, mime, False, 0, "call_too_long")
        key = self.cache_key(text, provider)
        audio = self.cache.get(key)
        if audio is not None:
            self._log(call_id, 0, cached=True)
            return Speech(audio, mime, True, 0, "cached")
        if self.billed_for(call_id) + len(text) > self.max_chars_per_call:
            # Preserve plain playback when the optional markup alone would spend the call budget.
            if text != plain_text:
                return self.speak(call_id, plain_text, voice_id)
            metrics.count("tts_call_cap", provider=self.provider.name)
            log.info("tts call=%s over cap (%d chars)", call_ref(call_id), self.max_chars_per_call)
            return Speech(None, mime, False, 0, "call_cap")
        started = time.monotonic()
        try:
            audio = provider.synthesize(text)
        except Exception as e:  # any failure: the call goes on as text
            metrics.count("tts_fallback", provider=self.provider.name, error=type(e).__name__)
            log.warning("tts call=%s failed: %s", call_ref(call_id), e)
            return Speech(None, mime, False, 0, "provider_error")
        latency_ms = int((time.monotonic() - started) * 1000)
        self.cache.put(key, audio, mime)
        self._log(call_id, len(text), cached=False, latency_ms=latency_ms)
        return Speech(audio, mime, False, len(text), "ok")

    def _log(self, call_id: str, chars: int, cached: bool, latency_ms: int = 0) -> None:
        total = self._add(call_id, chars)
        usage.add(tts_requests=1, tts_cached=int(cached), tts_chars=chars)
        metrics.value("tts_chars", chars, provider=self.provider.name, cached=str(cached).lower())
        log.info(
            "tts call=%s provider=%s chars=%d cached=%s latency_ms=%d call_total=%d",
            call_ref(call_id),
            self.provider.name,
            chars,
            cached,
            latency_ms,
            total,
        )


def make_tts(
    provider: str,
    *,
    api_key: str = "",
    voice_id: str = "",
    model_id: str = "",
    timeout_sec: float = 8.0,
    cache_bucket: str = "",
    region: str = "ap-southeast-1",
    max_chars_per_call: int = 1500,
    max_call_sec: int = 600,
    audio_tags_enabled: bool = False,
) -> TtsService:
    p: TtsProvider
    if provider == "elevenlabs":
        if not api_key or not voice_id or not model_id:
            raise RuntimeError(
                "TTS_PROVIDER=elevenlabs needs ELEVENLABS_API_KEY, ELEVENLABS_VOICE_ID "
                "and ELEVENLABS_MODEL_ID"
            )
        # One client for the life of the service (5 Dec, speed): the connection to ElevenLabs stays
        # open between sentences instead of a new TLS handshake every time.
        p = ElevenLabsTts(
            api_key=api_key,
            voice_id=voice_id,
            model_id=model_id,
            timeout_sec=timeout_sec,
            client=httpx.Client(timeout=timeout_sec),
        )
    else:
        p = FakeTts()
    cache: AudioCache
    if cache_bucket:
        import boto3

        cache = S3Cache(cache_bucket, boto3.client("s3", region_name=region), background=True)
    else:
        cache = MemoryCache()
    return TtsService(
        p, cache, max_chars_per_call, max_call_sec, audio_tags_enabled=audio_tags_enabled
    )
