"""The /demo live call through น้องหลาน on AgentCore Runtime (app/ai/agentcore.py).
Fake client, no AWS."""

import io
import json
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.ai.agentcore import AgentRuntime, build_profile, session_id, two_q_due
from app.ai.fake import FakeAnalyzer
from app.config import Settings
from app.deps import Deps
from app.line_client import LineClient
from app.main import create_app
from app.repo.memory import MemoryRepo
from app.repo.seed import seed
from tests import factories as f

TOKEN = "i" * 32
H = {"X-Internal-Token": TOKEN}


class FakeRuntime:
    def __init__(self, reply: dict[str, Any] | None = None, fail: bool = False) -> None:
        self.reply = reply or {"text": "สวัสดีค่ะคุณยาย หนูน้องหลานค่ะ", "end": False}
        self.fail = fail
        self.calls: list[dict[str, Any]] = []

    def invoke_agent_runtime(self, **kw: Any) -> dict[str, Any]:
        self.calls.append(kw)
        if self.fail:
            raise TimeoutError("runtime down")
        return {"response": io.BytesIO(json.dumps(self.reply, ensure_ascii=False).encode())}


@pytest.fixture
def make() -> Any:
    def build(runtime: FakeRuntime) -> tuple[TestClient, MemoryRepo]:
        settings = Settings(
            _env_file=None, internal_api_token=TOKEN, session_secret="s" * 32, demo_mode=True
        )
        repo = MemoryRepo()
        seed(repo)
        deps = Deps(
            settings=settings,
            repo=repo,
            analyzer=FakeAnalyzer(),
            line=LineClient("", dry_run=True),
            agent_runtime=AgentRuntime(runtime, "arn:aws:bedrock-agentcore:x:1:runtime/r"),
        )
        return TestClient(create_app(settings, deps)), repo

    return build


def a_seed_elder(repo: MemoryRepo) -> str:
    return next(iter(repo.elders))


def turn(client: TestClient, elder_id: str, history: list[dict[str, str]]) -> dict[str, Any]:
    r = client.post(
        "/v1/demo/live/turn",
        headers=H,
        json={"elder_id": elder_id, "role": "ai", "history": history},
    )
    assert r.status_code == 200, r.text
    out: dict[str, Any] = r.json()
    return out


def test_ai_turn_comes_from_the_runtime_with_a_profile_but_no_personal_data(make: Any) -> None:
    rt = FakeRuntime()
    client, repo = make(rt)
    eid = a_seed_elder(repo)
    out = turn(client, eid, [])
    assert out["speaker"] == "ai"
    assert out["text"].startswith("สวัสดีครับ ผมน้องหลาน ผู้ช่วย AI")  # §00.2 intro rule
    sent = rt.calls[0]
    assert sent["runtimeSessionId"] == session_id(eid) and len(sent["runtimeSessionId"]) >= 33
    payload = json.loads(sent["payload"])
    assert payload["action"] == "live_turn" and payload["history"] == []
    elder = repo.elders[eid]
    blob = sent["payload"].decode()
    assert elder.phone not in blob and eid not in blob and elder.osm_id not in blob
    assert all(g.name not in blob for g in repo.list_guardians(eid))
    assert payload["profile"]["nickname"] == elder.name


def test_the_rule_still_forces_1669_after_an_urgent_word(make: Any) -> None:
    client, repo = make(FakeRuntime({"text": "หนูจะแจ้งลูกหลานให้นะคะ", "end": False}))
    out = turn(
        client,
        a_seed_elder(repo),
        [{"speaker": "ai", "text": "สวัสดีค่ะ"}, {"speaker": "elder", "text": "เจ็บหน้าอกมาก"}],
    )
    assert "1669" in out["text"] and out["urgent"]


def test_goodbye_from_the_agent_ends_the_call(make: Any) -> None:
    client, repo = make(FakeRuntime({"text": "พรุ่งนี้เวลาเดิมหนูโทรมาใหม่นะคะ", "end": True}))
    out = turn(client, a_seed_elder(repo), [{"speaker": "ai", "text": "สวัสดีค่ะ"}])
    assert out["end"] is True


def test_a_runtime_failure_falls_back_to_the_in_process_call(make: Any) -> None:
    rt = FakeRuntime(fail=True)
    client, repo = make(rt)
    out = turn(client, a_seed_elder(repo), [])
    assert rt.calls and out["speaker"] == "ai" and out["source"] == "script" and out["text"]


def test_two_q_is_due_weekly_with_consent_and_no_open_task() -> None:
    e = f.elder()
    assert two_q_due(e, [], [], f.NOW)
    asked = f.call(days_ago=3, a=f.analysis(two_q="negative"))
    assert not two_q_due(e, [asked], [], f.NOW)
    old = f.call(days_ago=8, a=f.analysis(two_q="negative"))
    assert two_q_due(e, [old], [], f.NOW)
    assert not two_q_due(e, [], [f.task()], f.NOW)
    assert not two_q_due(f.elder(screening_2q=False), [], [], f.NOW)


def test_profile_has_times_topics_and_first_call() -> None:
    e = f.elder(medications=[{"name": "ยาความดัน", "times": ["08:00", "20:00"]}])
    p = build_profile(e, ["ผักบุ้ง"], [], [], f.NOW + timedelta(days=1))
    assert p["first_call"] is True
    # §00.2: no medicine name leaves the backend, only the times
    assert p["medicines"] == [{"name": "ยาตามตาราง", "when": "08:00, 20:00"}]
    assert "ยาความดัน" not in str(p)
    assert p["last_story"] == "เรื่องที่เคยคุย: ผักบุ้ง" and "phone" not in p and "id" not in p


def test_first_line_always_says_ai_and_1669_line_is_male() -> None:
    from app.ai.live_call import URGENT_1669, ensure_ai_intro
    from app.domain.models import TranscriptTurn

    opened = ensure_ai_intro("สวัสดีครับ ผมโทรมาหายายสมศรีนะครับ", [])
    assert opened.startswith("สวัสดีครับ ผมน้องหลาน ผู้ช่วย AI") and opened.count("สวัสดี") == 1
    already = "สวัสดีครับยาย ผมน้องหลาน ผู้ช่วย AI ครับ วันนี้เป็นไงบ้างครับ"
    assert ensure_ai_intro(already, []) == already
    later = [TranscriptTurn(speaker="ai", text=already), TranscriptTurn(speaker="elder", text="จ้ะ")]
    assert ensure_ai_intro("กินข้าวหรือยังครับ", later) == "กินข้าวหรือยังครับ"
    assert URGENT_1669.endswith("นะครับ") and "ค่ะ" not in URGENT_1669 and "คะ" not in URGENT_1669
