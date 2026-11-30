"""Demo tone decisions, grant scope, and exact payload at the ElevenLabs boundary."""

from typing import Any

import httpx
import pytest

from app.ai.demo_cue import choose_demo_cue
from app.ai.demo_voice_grant import issue_demo_voice_grant, verify_demo_voice_grant
from app.ai.live_call import intro_line
from app.ai.tts import ElevenLabsTts, MemoryCache, TtsService
from app.routers import demo
from tests.test_api import H, env, repo  # noqa: F401

CALL = "call_tone_test_slot"
PATH = "/v1/demo/voice/tts"
EMPATHY = "ขอบคุณที่เล่าให้ฟังนะครับ"
CHEERFUL = "ดีใจด้วยนะครับ ผักขึ้นแล้ว"


@pytest.mark.parametrize(
    "text,urgent,expected",
    [
        (EMPATHY, False, "empathy"),
        (CHEERFUL, False, "cheerful"),
        ("วันนี้ทำอะไรครับ", False, None),
        (EMPATHY, True, None),
        ("ดีใจที่ได้ยินว่าไม่ได้ไป", False, None),
        ("ขอบคุณที่เล่าครับ โทร 1669", False, None),
        ("[gently] ขอฟังนะครับ", False, None),
    ],
)
def test_tone_only_when_clear(text: str, urgent: bool, expected: str | None) -> None:
    assert choose_demo_cue(text, urgent=urgent) == expected


def test_grant_is_for_the_exact_line_and_call_and_expires() -> None:
    grant = issue_demo_voice_grant("fixture", CALL, EMPATHY, "empathy", now=10)
    assert grant
    assert verify_demo_voice_grant("fixture", CALL, EMPATHY, grant, now=11) == "empathy"
    assert verify_demo_voice_grant("fixture", CALL, EMPATHY, grant, now=100) is None
    assert verify_demo_voice_grant("fixture", "another", EMPATHY, grant, now=11) is None
    assert verify_demo_voice_grant("fixture", CALL, CHEERFUL, grant, now=11) is None
    assert (
        verify_demo_voice_grant(
            "fixture", CALL, EMPATHY, grant.replace("empathy", "cheerful"), now=11
        )
        is None
    )


def test_demo_route_sends_tags_only_for_its_approved_lines(
    env: dict[str, Any],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import json

    sent: list[str] = []

    def elevenlabs(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content)["text"])
        return httpx.Response(200, content=b"synthetic-audio-fixture")

    with httpx.Client(transport=httpx.MockTransport(elevenlabs)) as provider_client:
        deps = env["deps"]
        deps.tts = TtsService(
            ElevenLabsTts("test-only", "test-voice", "eleven_v4_turbo", client=provider_client),
            MemoryCache(),
            audio_tags_enabled=True,
        )
        client = env["client"]

        def tts(text: str, *, path: str = PATH, **extra: Any) -> int:
            return client.post(
                path, json={"call_id": CALL, "text": text, **extra}, headers=H
            ).status_code

        def turn(reply: str, elder: str, urgent: str | None = None) -> dict[str, Any]:
            monkeypatch.setattr(
                demo,
                "_live_turn",
                lambda *_: {
                    "speaker": "ai",
                    "text": reply,
                    "end": False,
                    "urgent": urgent,
                    "source": "script",
                },
            )
            r = client.post(
                "/v1/demo/live/turn",
                headers=H,
                json={
                    "role": "ai",
                    "elder_id": "eld_somsri",
                    "voice_call_id": CALL,
                    "history": [{"speaker": "elder", "text": elder}],
                },
            )
            assert r.status_code == 200, r.text
            assert r.json()["text"] == reply
            return r.json()

        assert tts(intro_line(), opening=True) == 200
        assert tts(intro_line(), path="/v1/demo/tts", opening=True) == 200
        for text, elder in ((EMPATHY, "วันนี้บ้านเงียบจัง"), (CHEERFUL, "ปลูกผักขึ้นแล้วจ้า")):
            issued = turn(text, elder)
            assert tts(text, voice_grant=issued["voice_grant"]) == 200
        assert tts("วันนี้เป็นยังไงบ้างครับ", opening=True, voice_grant="forged") == 200
        urgent_reply = "ขอบคุณที่เล่านะครับ โทร 1669 เลยครับ"
        assert "voice_grant" not in turn(urgent_reply, "เจ็บหน้าอก", urgent="เจ็บหน้าอก")
        assert "voice_grant" not in turn(EMPATHY, "หายใจไม่ออก")  # even if the model misses it
        assert tts(urgent_reply) == 200
        assert tts("[cheerfully] พูดแบบนี้") == 204

    assert sent == [
        "[warmly] " + intro_line(),
        intro_line(),
        "[gently] " + EMPATHY,
        "[cheerfully] " + CHEERFUL,
        "วันนี้เป็นยังไงบ้างครับ",
        urgent_reply,
    ]
