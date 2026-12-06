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
    bye = [{"speaker": "ai", "text": "สวัสดีค่ะ"}, {"speaker": "elder", "text": "แค่นี้ก่อนนะหลาน"}]
    out = turn(client, a_seed_elder(repo), bye)
    assert out["end"] is True


def test_the_agent_cannot_hang_up_before_its_time(make: Any) -> None:
    """b39 test: it said goodbye after "กินแล้ว" though the elder did not want to hang up."""
    reply = {"text": "ขอบคุณนะคะ พรุ่งนี้หนูโทรมาใหม่นะคะ", "end": True}
    client, repo = make(FakeRuntime(reply))
    mid = [{"speaker": "ai", "text": "สวัสดีค่ะ"}, {"speaker": "elder", "text": "กินแล้ว"}]
    out = turn(client, a_seed_elder(repo), mid)
    assert out["end"] is False and "โทรมาใหม่" not in out["text"]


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
    # 5 Dec: a chat question (a health question this early is dropped by the call state)
    rt = FakeStreamRuntime(["ดีใจที่ได้ยินว่าสบาย", "ดีครับ วันนี้ไปทำ", "อะไรมาบ้างครับ"])
    client, repo = make(rt)
    events = stream(client, a_seed_elder(repo), HELLO)
    said = [e["text"] for e in events if e["type"] == "sentence"]
    assert said == ["ดีใจที่ได้ยินว่าสบายดีครับ", "วันนี้ไปทำอะไรมาบ้างครับ"]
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


SELF_HARM = [{"speaker": "ai", "text": "สวัสดีครับ"}, {"speaker": "elder", "text": "ใค่ตายแล้วเจ้า"}]


def test_self_harm_forces_1323_in_every_path(make: Any) -> None:
    """Code review E2/T1: 1669 and 1323 after self-harm talk, whatever the model says."""
    from app.ai.live_call import URGENT_1323, URGENT_1669

    client, repo = make(FakeRuntime({"text": "ผมอยู่ตรงนี้ครับ", "end": False}))
    out = turn(client, a_seed_elder(repo), SELF_HARM)
    assert URGENT_1669 in out["text"] and URGENT_1323 in out["text"]

    client, repo = make(FakeStreamRuntime(["ผมอยู่ตรงนี้นะครับ เล่าให้ผมฟังได้ไหมครับ"]))
    events = stream(client, a_seed_elder(repo), SELF_HARM)
    said = [e["text"] for e in events if e["type"] == "sentence"]
    assert said[:2] == [URGENT_1669, URGENT_1323]  # first, before the model's words (E5)
    assert URGENT_1323 in events[-1]["turn"]["text"]

    client, repo = make(FakeRuntime(fail=True))  # AgentCore and Converse down: the script
    out = turn(client, a_seed_elder(repo), SELF_HARM)
    assert out["source"] == "script" and URGENT_1323 in out["text"] and not out["end"]


def test_script_answers_every_urgent_line_and_never_hangs_up(make: Any) -> None:
    """Code review E3: the second urgent line used to get a goodbye."""
    client, repo = make(FakeRuntime(fail=True))
    history = [
        {"speaker": "ai", "text": "สวัสดีครับ"},
        {"speaker": "elder", "text": "เจ็บหน้าอก"},
        {"speaker": "ai", "text": "อาการแบบนี้ แนะนำให้โทร 1669 ทันทีนะครับ"},
        {"speaker": "elder", "text": "หายใจไม่ออกเลย"},
    ]
    out = turn(client, a_seed_elder(repo), history)
    assert "1669" in out["text"] and out["end"] is False


def test_urgent_word_before_a_short_reply_still_forces_1669(make: Any) -> None:
    """Code review E4/E16: the danger word in an earlier line (or split over two lines)."""
    client, repo = make(FakeRuntime({"text": "ครับผม", "end": False}))
    eid = a_seed_elder(repo)
    ai = {"speaker": "ai", "text": "สวัสดีครับ"}
    two = [ai, {"speaker": "elder", "text": "เจ็บเอิกหลาย"}, {"speaker": "elder", "text": "ครับ"}]
    assert "1669" in turn(client, eid, two)["text"]
    split = [ai, {"speaker": "elder", "text": "เจ็บ"}, {"speaker": "elder", "text": "หน้าอก"}]
    assert "1669" in turn(client, eid, split)["text"]


def test_stream_reads_to_done_after_the_question(make: Any) -> None:
    """Code review R16: the stream is read to "done" after the question (urgent flag), and the
    call does not hang up on a goodbye that was never spoken."""
    rt = FakeStreamRuntime(["วันนี้ไปไหนมาบ้างครับ ", "พรุ่งนี้ผมโทรมาใหม่นะครับ"], end=True)
    client, repo = make(rt)
    events = stream(client, a_seed_elder(repo), HELLO)
    said = [e["text"] for e in events if e["type"] == "sentence"]
    assert said == ["วันนี้ไปไหนมาบ้างครับ"]
    assert events[-1]["turn"]["end"] is False  # the goodbye was not said: no hang-up


UNKNOWN_DANGER = [
    {"speaker": "ai", "text": "สวัสดีครับ"},
    {"speaker": "elder", "text": "รู้สึกแปลก ๆ ตัวเย็นไปหมดเลย"},
]


def live(client: TestClient, path: str, eid: str, history: list[dict[str, str]]) -> Any:
    body = {"elder_id": eid, "role": "ai", "history": history, "call_id": "call_agentflag01"}
    return client.post(path, headers=H, json=body)


def test_agent_urgent_flag_sends_the_red_card(make: Any) -> None:
    """Code review E9/T3: the agent raised 🔴 on words the rules do not know."""
    reply = {"text": "แนะนำให้โทร 1669 ทันทีนะครับ", "end": False, "urgent": "ลุกไม่ขึ้น"}
    client, repo = make(FakeRuntime(reply))
    eid = a_seed_elder(repo)
    assert live(client, "/v1/demo/live/turn", eid, UNKNOWN_DANGER).status_code == 200
    a = repo.get_alert(eid, "demo_call_agentflag01")
    assert a and a.reason == "น้องหลานพบสัญญาณเร่งด่วนระหว่างสาย"  # never the elder's words

    rt = FakeStreamRuntime(["แนะนำให้โทร 1669 ทันทีนะครับ"])
    client, repo = make(rt)
    real = rt.invoke_agent_runtime

    def with_flag(**kw: Any) -> dict[str, Any]:
        res = real(**kw)
        res["response"].events[-1]["urgent"] = "ลุกไม่ขึ้น"
        return res

    rt.invoke_agent_runtime = with_flag  # type: ignore[method-assign]
    eid = a_seed_elder(repo)
    assert live(client, "/v1/demo/live/turn/stream", eid, UNKNOWN_DANGER).status_code == 200
    assert repo.get_alert(eid, "demo_call_agentflag01")


def test_a_failing_alert_never_blocks_the_1669_reply(make: Any, monkeypatch: Any) -> None:
    """Code review E8/T3: DynamoDB or LINE trouble in raise_alert must not break the turn."""
    import app.routers.demo as demo

    def broken(*a: Any, **k: Any) -> None:
        raise RuntimeError("dynamodb down")

    monkeypatch.setattr(demo, "raise_alert", broken)
    client, repo = make(FakeRuntime({"text": "ผมอยู่ตรงนี้ครับ", "end": False}))
    urgent = [{"speaker": "ai", "text": "สวัสดีครับ"}, {"speaker": "elder", "text": "เจ็บหน้าอก"}]
    r = live(client, "/v1/demo/live/turn", a_seed_elder(repo), urgent)
    assert r.status_code == 200 and "1669" in r.json()["text"]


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
    rt = FakeRuntime({"text": "ดีใจด้วยครับ วันนี้ไปทำอะไรมาบ้างครับ", "end": False})
    client, repo = make(rt)  # no contentType: the runtime does not stream yet
    events = stream(client, a_seed_elder(repo), HELLO)
    assert events[-1]["turn"]["source"] == "bedrock" and len(rt.calls) == 2
    assert [e["text"] for e in events if e["type"] == "sentence"] == [
        "ดีใจด้วยครับ",
        "วันนี้ไปทำอะไรมาบ้างครับ",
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
    bye = [{"speaker": "ai", "text": "สวัสดีครับ"}, {"speaker": "elder", "text": "แค่นี้ก่อนนะหลาน"}]
    assert stream(client, a_seed_elder(repo), bye)[-1]["turn"]["end"] is True
    # before its time the runtime's "end" does not hang up (b39 test)
    rt2 = FakeStreamRuntime(["ดีใจด้วยครับ พรุ่งนี้ผมโทรมาใหม่นะครับ"], end=True)
    client2, repo2 = make(rt2)
    assert stream(client2, a_seed_elder(repo2), HELLO)[-1]["turn"]["end"] is False


def test_two_q_is_due_weekly_with_consent_and_no_open_task() -> None:
    e = f.elder()
    assert two_q_due(e, [], [], f.NOW)
    asked = f.call(days_ago=3, a=f.analysis(two_q="negative"))
    assert not two_q_due(e, [asked], [], f.NOW)
    old = f.call(days_ago=8, a=f.analysis(two_q="negative"))
    assert two_q_due(e, [old], [], f.NOW)
    assert not two_q_due(e, [], [f.task()], f.NOW)
    assert not two_q_due(f.elder(screening_2q=False), [], [], f.NOW)
    # 6 Dec QA: nobody still waiting to confirm by voice is asked 2Q
    assert not two_q_due(f.elder(voice_confirmed_at=None), [], [], f.NOW)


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
    # a seed elder already answered calls: the short intro (4 Dec), still "AI" in it
    intro = r.json()["intro"]
    assert intro.startswith("สวัสดีครับ") and "ผู้ช่วย AI ครับ" in intro and "สมัครไว้" not in intro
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
    # returning elder: the short intro with the chosen name (4 Dec)
    assert r.json()["intro"].endswith(" ผมหลานต้น ผู้ช่วย AI ครับ")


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


def test_stream_says_two_sentences_the_first_and_the_hand_back(make: Any) -> None:
    """5 Dec: at most 2 sentences; the second statement waits to see if a question follows."""
    asked_back = [
        {"speaker": "ai", "text": "สวัสดีครับ"},
        {"speaker": "elder", "text": "แล้วหลานกินข้าวหรือยังล่ะ"},
    ]
    rt = FakeStreamRuntime(["ผมเป็น AI ครับ ", "ไม่ได้กินข้าวครับ ", "แล้ววันนี้ไปไหนมาบ้างครับ"])
    client, repo = make(rt)
    said = [
        e["text"] for e in stream(client, a_seed_elder(repo), asked_back) if e["type"] == "sentence"
    ]
    assert said == ["ผมเป็น AI ครับ", "แล้ววันนี้ไปไหนมาบ้างครับ"]


def test_stream_a_held_statement_is_said_when_no_question_follows(make: Any) -> None:
    client, repo = make(FakeStreamRuntime(["ไปวัดมาเหรอครับ ", "ใจคงเบาสบายเลยครับ"]))
    said = [e["text"] for e in stream(client, a_seed_elder(repo), HELLO) if e["type"] == "sentence"]
    # 5 Dec: no question came, so the held statement is said; no fixed line is added
    assert said == ["ไปวัดมาเหรอครับ", "ใจคงเบาสบายเลยครับ"]


def test_stream_goodbye_ends_at_tomorrow(make: Any) -> None:
    bye = [
        {"speaker": "ai", "text": "สวัสดีครับ"},
        {"speaker": "elder", "text": "ไปวัดมา"},
        {"speaker": "ai", "text": "ไปวัดมาเหรอครับ"},
        {"speaker": "elder", "text": "แค่นี้ก่อนนะหลาน"},
    ]
    rt = FakeStreamRuntime(
        ["ไปวัดมาชื่นใจเลยครับ ", "พรุ่งนี้ผมโทรมาใหม่นะครับสวัสดีครับ ", "พักผ่อนเยอะ ๆ นะครับ"],
        end=True,
    )
    client, repo = make(rt)
    events = stream(client, a_seed_elder(repo), bye)
    said = [e["text"] for e in events if e["type"] == "sentence"]
    assert said == ["ไปวัดมาชื่นใจเลยครับ", "พรุ่งนี้ผมโทรมาใหม่นะครับ"]


# ---------------------------------------------------------------- 5 Dec: an error never hangs up


class FlakyRuntime(FakeRuntime):
    """Fails the first `fails` calls, then answers."""

    def __init__(self, fails: int) -> None:
        super().__init__({"text": "เลี้ยงควายด้วยเหรอครับ มีกี่ตัวครับ", "end": False})
        self.fails = fails

    def invoke_agent_runtime(self, **kw: Any) -> dict[str, Any]:
        self.calls.append(kw)
        if len(self.calls) <= self.fails:
            raise RuntimeError("RetryableConflictException")
        return {"response": io.BytesIO(json.dumps(self.reply, ensure_ascii=False).encode())}


CHAT = [
    {"speaker": "ai", "text": "สวัสดีครับยาย ผมน้องหลาน ผู้ช่วย AI ครับ ตอนนี้ทำอะไรอยู่ครับ"},
    {"speaker": "elder", "text": "เลี้ยงควายอยู่"},
    {"speaker": "ai", "text": "เลี้ยงควายแต่เช้าเลยนะครับ"},
    {"speaker": "elder", "text": "เล่าเรื่องอะไรดีล่ะ อยากรู้อะไรล่ะ"},
]


@pytest.fixture
def no_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.ai import live_call

    monkeypatch.setattr(live_call, "RETRY_WAIT_SEC", 0)


def test_one_runtime_error_is_retried_once(make: Any, no_wait: None) -> None:
    rt = FlakyRuntime(fails=1)
    client, repo = make(rt)
    out = turn(client, a_seed_elder(repo), CHAT)
    assert len(rt.calls) == 2 and out["source"] == "bedrock" and out["end"] is False


def test_errors_one_two_three_times_in_a_row(make: Any, no_wait: None) -> None:
    """AgentCore (and its retry) and Converse down: a sorry and listen on; never hung up after
    1 or 2 failures in a row, only the 3rd may end the call."""
    client, repo = make(FakeRuntime(fail=True))
    eid = a_seed_elder(repo)
    history = list(CHAT)
    for n in (1, 2):
        out = turn(client, eid, history)
        assert out["end"] is False, n
        assert "หลุดไปนิดนึง" in out["text"] and "โทรมาใหม่" not in out["text"]
        history += [{"speaker": "ai", "text": out["text"]}, {"speaker": "elder", "text": "จ้ะ"}]
    third = turn(client, eid, history)
    assert third["end"] is True and "โทรมาใหม่" in third["text"]


def test_a_stream_error_does_not_hang_up(make: Any, no_wait: None) -> None:
    client, repo = make(FakeRuntime(fail=True))
    events = stream(client, a_seed_elder(repo), CHAT)
    done = events[-1]["turn"]
    assert done["end"] is False and "หลุดไปนิดนึง" in done["text"]


def test_she_wants_to_hang_up_after_an_error(make: Any, no_wait: None) -> None:
    client, repo = make(FakeRuntime(fail=True))
    history = [
        *CHAT,
        {"speaker": "ai", "text": "ขอโทษครับ"},
        {"speaker": "elder", "text": "แค่นี้ก่อนนะ"},
    ]
    assert turn(client, a_seed_elder(repo), history)["end"] is True


def test_demo_refuses_to_call_the_no_call_yet_example(make: Any) -> None:
    # ยายคำ (demo, voice consent pending) stays "no call yet": no warm-up, no saved call
    client, repo = make(FakeRuntime({"ok": True}))
    r = client.post(
        "/v1/demo/live/warm", headers=H, json={"elder_id": "eld_kham", "call_id": "call_warm0009"}
    )
    assert (r.status_code, r.json()["error"]) == (409, "voice_consent_pending")
    body = {"elder_id": "eld_kham", "transcript": [{"speaker": "elder", "text": "สบายดี"}]}
    assert client.post("/v1/demo/calls", headers=H, json=body).status_code == 409
    assert not repo.list_calls("eld_kham", 5)
