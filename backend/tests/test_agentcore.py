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


class FakeStreamBody:
    def __init__(self, events: list[dict[str, Any]], cut: bool = False) -> None:
        self.events = events
        self.cut = cut

    def iter_lines(self) -> Any:
        for e in self.events:
            yield b"data: " + json.dumps(e, ensure_ascii=False).encode()
            yield b""
        if self.cut:
            raise ConnectionError("stream cut")


class FakeStreamRuntime:
    """invoke_agent_runtime with {"stream": true}: server-sent events like AgentCore."""

    def __init__(self, pieces: list[str], end: bool = False, cut: bool = False) -> None:
        self.pieces, self.end, self.cut = pieces, end, cut
        self.calls: list[dict[str, Any]] = []

    def invoke_agent_runtime(self, **kw: Any) -> dict[str, Any]:
        self.calls.append(kw)
        events: list[dict[str, Any]] = [{"type": "delta", "text": p} for p in self.pieces]
        if not self.cut:
            events.append({"type": "done", "text": "".join(self.pieces), "end": self.end})
        return {
            "contentType": "text/event-stream",
            "response": FakeStreamBody(events, cut=self.cut),
        }


class ChunkedRaw:
    """urllib3-like raw stream: read1() hands out whatever 'arrived', here in fixed pieces."""

    def __init__(self, data: bytes, size: int) -> None:
        self.pieces = [data[i : i + size] for i in range(0, len(data), size)]
        self.reads = 0

    def read1(self, amt: int = -1) -> bytes:
        self.reads += 1
        return self.pieces.pop(0) if self.pieces else b""


class RawBody:
    def __init__(self, raw: ChunkedRaw) -> None:
        self._raw_stream = raw

    def iter_lines(self) -> Any:  # must not be used when read1 is there
        raise AssertionError("iter_lines waits for 1024 bytes")


def test_stream_lines_come_out_before_the_reply_ends() -> None:
    from app.ai.agentcore import lines_as_they_come

    data = 'data: {"type": "delta", "text": "สวัสดีครับ"}\r\n\r\ndata: {"type": "done"}\n'.encode()
    raw = ChunkedRaw(data, 7)  # lines split across reads, multi-byte Thai split too
    it = lines_as_they_come(RawBody(raw))
    first = next(it)
    assert first.decode() == 'data: {"type": "delta", "text": "สวัสดีครับ"}'
    assert raw.pieces  # the rest has not been read yet
    assert [line for line in it] == [b"", b'data: {"type": "done"}']


def stream(client: TestClient, elder_id: str, history: list[dict[str, str]]) -> list[Any]:
    r = client.post(
        "/v1/demo/live/turn/stream", headers=H, json={"elder_id": elder_id, "history": history}
    )
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("application/x-ndjson")
    return [json.loads(line) for line in r.text.splitlines() if line.strip()]


HELLO = [{"speaker": "ai", "text": "สวัสดีครับ"}, {"speaker": "elder", "text": "สบายดีจ้ะ"}]


def test_stream_sends_whole_sentences_as_they_come(make: Any) -> None:
    rt = FakeStreamRuntime(["ดีใจที่ได้ยินว่าสบาย", "ดีครับ วันนี้กิน", "ยาตามเวลาแล้วหรือยังครับ"])
    client, repo = make(rt)
    events = stream(client, a_seed_elder(repo), HELLO)
    said = [e["text"] for e in events if e["type"] == "sentence"]
    assert said == ["ดีใจที่ได้ยินว่าสบายดีครับ", "วันนี้กินยาตามเวลาแล้วหรือยังครับ"]
    done = events[-1]
    assert done["type"] == "done" and done["turn"]["text"] == " ".join(said)
    assert json.loads(rt.calls[0]["payload"])["stream"] is True


def test_stream_still_says_1669_after_an_urgent_word(make: Any) -> None:
    client, repo = make(FakeStreamRuntime(["ผมจะแจ้งลูกหลานให้ทราบนะครับ"]))
    history = [{"speaker": "ai", "text": "สวัสดีครับ"}, {"speaker": "elder", "text": "เจ็บหน้าอกมาก"}]
    events = stream(client, a_seed_elder(repo), history)
    said = [e["text"] for e in events if e["type"] == "sentence"]
    assert any("1669" in s for s in said)
    assert events[-1]["turn"]["urgent"] and "1669" in events[-1]["turn"]["text"]


def test_stream_first_line_is_not_streamed_and_says_ai(make: Any) -> None:
    client, repo = make(FakeRuntime())  # the opening line uses the one-piece call
    events = stream(client, a_seed_elder(repo), [])
    assert events[0]["text"].startswith("สวัสดีครับ ผมน้องหลาน ผู้ช่วย AI")


def test_stream_failure_before_speaking_falls_back(make: Any) -> None:
    client, repo = make(FakeStreamRuntime([], cut=True))
    events = stream(client, a_seed_elder(repo), HELLO)
    assert events[-1]["type"] == "done" and events[-1]["turn"]["source"] == "script"
    assert any(e["type"] == "sentence" for e in events)


def test_stream_on_an_old_runtime_uses_its_one_piece_reply(make: Any) -> None:
    rt = FakeRuntime({"text": "ดีใจด้วยครับ วันนี้กินยาตามเวลาแล้วหรือยังครับ", "end": False})
    client, repo = make(rt)  # no contentType: the runtime does not stream yet
    events = stream(client, a_seed_elder(repo), HELLO)
    assert events[-1]["turn"]["source"] == "bedrock" and len(rt.calls) == 2
    assert [e["text"] for e in events if e["type"] == "sentence"] == [
        "ดีใจด้วยครับ",
        "วันนี้กินยาตามเวลาแล้วหรือยังครับ",
    ]


def test_stream_cut_half_way_keeps_what_was_said(make: Any) -> None:
    client, repo = make(FakeStreamRuntime(["ขอบคุณที่เล่าให้ผมฟังครับ ", "แล้ววันนี้"], cut=True))
    events = stream(client, a_seed_elder(repo), HELLO)
    said = [e["text"] for e in events if e["type"] == "sentence"]
    assert said[0] == "ขอบคุณที่เล่าให้ผมฟังครับ"
    assert events[-1]["turn"]["source"] == "bedrock"


def test_stream_goodbye_ends_the_call(make: Any) -> None:
    rt = FakeStreamRuntime(["พรุ่งนี้เวลาเดิมผมโทรมาใหม่นะครับ"], end=True)
    client, repo = make(rt)
    assert stream(client, a_seed_elder(repo), HELLO)[-1]["turn"]["end"] is True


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


# ---------------------------------------------------------------- ringing: warm-up + split opening


def test_warm_pings_the_elders_session_and_returns_the_intro(make: Any) -> None:
    rt = FakeRuntime({"ok": True})
    client, repo = make(rt)
    eid = a_seed_elder(repo)
    before = len(repo.calls)
    r = client.post(
        "/v1/demo/live/warm", headers=H, json={"elder_id": eid, "call_id": "call_warm0001"}
    )
    assert r.status_code == 200
    assert r.json()["intro"] == "สวัสดีครับ ผมน้องหลาน ผู้ช่วย AI ที่ลูกหลานสมัครไว้ครับ"
    import time

    for _ in range(50):  # the ping runs in the background
        if rt.calls:
            break
        time.sleep(0.02)
    sent = rt.calls[0]
    assert sent["runtimeSessionId"] == session_id(eid)  # the session the call will use
    assert json.loads(sent["payload"]) == {"action": "warm"}  # no profile, no history, no model
    assert len(repo.calls) == before  # no call record


def test_warm_uses_the_name_the_family_chose_and_still_says_ai(make: Any) -> None:
    from app.domain.assistant_settings import AssistantSettings

    client, repo = make(FakeRuntime({"ok": True}))
    eid = a_seed_elder(repo)
    repo.put_assistant_settings(eid, AssistantSettings(assistant_name="หลานต้น"))
    r = client.post(
        "/v1/demo/live/warm", headers=H, json={"elder_id": eid, "call_id": "call_warm0002"}
    )
    assert r.json()["intro"] == "สวัสดีครับ ผมหลานต้น ผู้ช่วย AI ที่ลูกหลานสมัครไว้ครับ"


def test_warm_works_when_the_runtime_is_down(make: Any) -> None:
    client, repo = make(FakeRuntime(fail=True))
    r = client.post(
        "/v1/demo/live/warm",
        headers=H,
        json={"elder_id": a_seed_elder(repo), "call_id": "call_warm0003"},
    )
    assert r.status_code == 200 and "AI" in r.json()["intro"]


def test_warm_rejects_unknown_elders_and_bad_call_ids(make: Any) -> None:
    client, repo = make(FakeRuntime({"ok": True}))
    assert (
        client.post(
            "/v1/demo/live/warm", headers=H, json={"elder_id": "nobody", "call_id": "call_warm0004"}
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/v1/demo/live/warm", headers=H, json={"elder_id": a_seed_elder(repo), "call_id": "x"}
        ).status_code
        == 422
    )


def test_the_rest_of_the_opening_streams_after_the_intro(make: Any) -> None:
    # The page already played the intro; the second piece is streamed (not held back for the
    # AI rule, which the intro satisfied) and is not given another intro in front.
    rt = FakeStreamRuntime(["คุณยายสมศรีครับ เมื่อวานเล่าว่า", "ปลูกผักบุ้ง ขึ้นแล้วหรือยังครับ"])
    client, repo = make(rt)
    intro = {"speaker": "ai", "text": "สวัสดีครับ ผมน้องหลาน ผู้ช่วย AI ที่ลูกหลานสมัครไว้ครับ"}
    events = stream(client, a_seed_elder(repo), [intro])
    said = [e["text"] for e in events if e["type"] == "sentence"]
    assert said and "ผู้ช่วย AI" not in " ".join(said)
    assert json.loads(rt.calls[0]["payload"])["stream"] is True


def test_converse_fallback_is_told_the_intro_was_said() -> None:
    from app.ai.live_call import INTRO_DONE, _messages
    from app.domain.models import TranscriptTurn

    intro = [TranscriptTurn(speaker="ai", text="สวัสดีครับ ผมน้องหลาน ผู้ช่วย AI ครับ")]
    assert _messages(intro, "ai")[-1]["content"][0]["text"] == INTRO_DONE
    later = [
        *intro,
        TranscriptTurn(speaker="elder", text="จ้ะ"),
        TranscriptTurn(speaker="ai", text="ครับ"),
    ]
    assert _messages(later, "ai")[-1]["content"][0]["text"] == "[ระบบ] พูดต่อ"
