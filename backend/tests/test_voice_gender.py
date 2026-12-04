"""น้องหลาน's words follow the voice the family picked (2 Dec): male "ผม"/"ครับ" (default),
female "หนู"/"ค่ะ"/"คะ". Fixed lines, model text, 1669/1323, fallbacks and the family's summary."""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.ai.agentcore import AgentRuntime
from app.ai.analyzer import AnalysisContext, render_user_text
from app.ai.fake import FakeAnalyzer
from app.ai.live_call import LINES, intro_line, urgent_lines
from app.config import Settings
from app.deps import Deps
from app.domain.assistant_settings import AssistantSettings, voice_presets
from app.domain.voice_words import fix_endings, wrong_words
from app.line_client import LineClient
from app.main import create_app
from app.repo.memory import MemoryRepo
from app.repo.seed import seed
from tests.test_agentcore import FakeRuntime, FakeStreamRuntime

TOKEN = "i" * 32
H = {"X-Internal-Token": TOKEN}
PRESETS = json.dumps({"female": {"label": "เสียงผู้หญิง", "voice_id": "v_erin", "gender": "female"}})
ELDER = "eld_somsri"
HELLO = [{"speaker": "ai", "text": "สวัสดีค่ะ"}, {"speaker": "elder", "text": "สบายดีจ้ะ"}]


@pytest.fixture
def make() -> Any:
    def build(runtime: Any, voice: str = "female") -> tuple[TestClient, MemoryRepo]:
        settings = Settings(
            _env_file=None,
            internal_api_token=TOKEN,
            session_secret="s" * 32,
            demo_mode=True,
            tts_voice_presets=PRESETS,
        )
        repo = MemoryRepo()
        seed(repo)
        repo.put_assistant_settings(ELDER, AssistantSettings(voice=voice))
        rt = None if runtime is None else AgentRuntime(runtime, "arn:aws:bedrock-agentcore:x:1:r/r")
        deps = Deps(
            settings=settings,
            repo=repo,
            analyzer=FakeAnalyzer(),
            line=LineClient("", dry_run=True),
            agent_runtime=rt,
        )
        return TestClient(create_app(settings, deps)), repo

    return build


def turn(c: TestClient, history: list[dict[str, str]]) -> dict[str, Any]:
    r = c.post(
        "/v1/demo/live/turn", headers=H, json={"elder_id": ELDER, "role": "ai", "history": history}
    )
    assert r.status_code == 200, r.text
    out: dict[str, Any] = r.json()
    return out


def stream(c: TestClient, history: list[dict[str, str]]) -> list[dict[str, Any]]:
    r = c.post("/v1/demo/live/turn/stream", headers=H, json={"elder_id": ELDER, "history": history})
    assert r.status_code == 200, r.text
    return [json.loads(x) for x in r.text.splitlines() if x.strip()]


def test_fixed_lines_have_no_words_of_the_other_voice() -> None:
    for gender, lines in LINES.items():
        for key, text in lines.items():
            assert wrong_words(text, gender) == [], (gender, key, text)
    assert intro_line(None, "female") == "สวัสดีค่ะ หนูน้องหลาน ผู้ช่วย AI ที่ลูกหลานสมัครไว้ค่ะ"
    assert intro_line("มะลิ", "female").startswith("สวัสดีค่ะ หนูมะลิ")
    assert intro_line() == "สวัสดีครับ ผมน้องหลาน ผู้ช่วย AI ที่ลูกหลานสมัครไว้ครับ"
    assert all("1669" in s or "1323" in s for s in urgent_lines("x", True, "female"))


def test_fix_endings_both_ways() -> None:
    assert fix_endings("ผมดีใจด้วยนะครับ วันนี้กินข้าวแล้วหรือยังครับ", "female") == (
        "หนูดีใจด้วยนะคะ วันนี้กินข้าวแล้วหรือยังคะ"
    )
    assert fix_endings("ได้ค่ะ หนูรอฟังอยู่นะคะ ไปตลาดมาเหรอคะ", "male") == (
        "ได้ครับ ผมรอฟังอยู่นะครับ ไปตลาดมาเหรอครับ"
    )
    assert fix_endings("คะแนนดีครับ", "male") == "คะแนนดีครับ"  # not an ending
    assert fix_endings("ยายเห็นหนูวิ่งในครัว", "male") == "ยายเห็นหนูวิ่งในครัว"  # a mouse, not "I"
    assert fix_endings("เล่าให้ผมฟังได้ไหมครับ ยายไปสระผมมาเหรอครับ", "female") == (
        "เล่าให้หนูฟังได้ไหมคะ ยายไปสระผมมาเหรอคะ"
    )


def test_presets_carry_a_gender_and_default_is_male() -> None:
    p = voice_presets(PRESETS, "v_fee")
    assert p["default"]["gender"] == "male" and p["default"]["label"].startswith("เสียงผู้ชาย")
    assert p["female"] == {"label": "เสียงผู้หญิง", "voice_id": "v_erin", "gender": "female"}


def test_female_voice_turn_stream_urgent_and_script(make: Any) -> None:
    c, _ = make(FakeRuntime({"text": "ผมดีใจด้วยครับ วันนี้ไปไหนมาบ้างครับ", "end": False}))
    out = turn(c, HELLO)
    assert wrong_words(out["text"], "female") == [] and out["text"].endswith("คะ")

    urgent = [{"speaker": "ai", "text": "สวัสดีค่ะ"}, {"speaker": "elder", "text": "อยากตาย"}]
    out = turn(c, urgent)
    assert LINES["female"]["1669"] in out["text"] and LINES["female"]["1323"] in out["text"]
    assert wrong_words(out["text"], "female") == []

    c, _ = make(FakeStreamRuntime(["ผมรอฟังอยู่นะครับ ", "เล่าให้ผมฟังได้ไหมครับ"]))
    said = [e["text"] for e in stream(c, HELLO) if e["type"] == "sentence"]
    assert said and all(wrong_words(s, "female") == [] for s in said)

    c, _ = make(FakeRuntime(fail=True))  # AgentCore and Converse down: the script
    out = turn(c, urgent)
    assert out["source"] == "script" and wrong_words(out["text"], "female") == []
    first = turn(c, [])
    assert first["text"].startswith("สวัสดีค่ะ") and wrong_words(first["text"], "female") == []


def test_male_voice_never_says_female_words(make: Any) -> None:
    c, _ = make(FakeRuntime({"text": "หนูดีใจด้วยค่ะ วันนี้ไปไหนมาบ้างคะ", "end": False}), "default")
    out = turn(c, HELLO)
    assert wrong_words(out["text"], "male") == [] and out["text"].endswith("ครับ")


def test_warm_gives_the_intro_and_gender_and_the_agent_gets_the_voice(make: Any) -> None:
    rt = FakeRuntime({"text": "วันนี้เป็นยังไงบ้างคะ", "end": False})
    c, _ = make(rt)
    r = c.post(
        "/v1/demo/live/warm", headers=H, json={"call_id": "call_gender01", "elder_id": ELDER}
    )
    assert r.json()["gender"] == "female" and r.json()["intro"].startswith("สวัสดีค่ะ")
    assert " หนู" in r.json()["intro"] and r.json()["intro"].endswith("ค่ะ")
    turn(c, HELLO)
    assert json.loads(rt.calls[-1]["payload"])["profile"]["voice"] == "female"


def test_family_summary_follows_the_voice() -> None:
    ctx = AnalysisContext(
        name="ยาย", age=70, medications=[], recent_topics=[], consent_2q=False, gender="female"
    )
    assert "ผู้หญิง" in render_user_text([], ctx)
