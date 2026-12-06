import base64
import hashlib
import hmac
import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import boto3
import pytest
from fastapi.testclient import TestClient
from moto import mock_aws

from app.ai.fake import FakeAnalyzer
from app.auth import hash_password, issue_session, verify_password, verify_session
from app.config import Settings
from app.deps import Deps
from app.domain.models import Elder, Guardian, NotificationLog, Osm
from app.line_client import LineClient, SendResult
from app.main import create_app
from app.repo.base import Repo
from app.repo.dynamo import DynamoRepo, _encode, _model_item
from app.repo.memory import MemoryRepo
from app.repo.seed import OSM_ID, seed

TOKEN = "i" * 32
CALLS = "c" * 32
SECRET = "s" * 32
LINE_SECRET = "line-secret"
H = {"X-Internal-Token": TOKEN}
BANNED = ("2Q", "9Q", "ซึมเศร้า", "คะแนน")


class CountingAnalyzer(FakeAnalyzer):
    def __init__(self) -> None:
        self.calls = 0
        self.contexts: list[Any] = []

    def analyze(self, turns: Any, ctx: Any) -> Any:
        self.calls += 1
        self.contexts.append(ctx)
        return super().analyze(turns, ctx)


class RecordingLine(LineClient):
    def __init__(self, fail: bool = False) -> None:
        super().__init__("", dry_run=True)
        self.fail = fail
        self.pushes: list[tuple[str, list[dict[str, Any]]]] = []

    def push(self, to: str, messages: list[dict[str, Any]], key_seed: str) -> SendResult:
        self.pushes.append((to, messages))
        if self.fail:
            return SendResult(False, "http_500")
        return SendResult(True)


TABLE_SPEC = Path(__file__).resolve().parents[2] / "infra" / "dynamodb-table.json"


def put_elder(repo: Repo, e: Elder) -> None:
    """Tests change consents/ownership directly; the Repo protocol has no elder update."""
    if isinstance(repo, DynamoRepo):
        item = _model_item(
            f"ELDER#{e.id}", "PROFILE", e, GSI1PK=f"OSM#{e.osm_id}", GSI1SK=f"ELDER#{e.id}"
        )
        repo.client.put_item(TableName=repo.table_name, Item=_encode(item))
    else:
        assert isinstance(repo, MemoryRepo)
        repo.elders[e.id] = e


def notifications(repo: Repo, elder_id: str) -> list[NotificationLog]:
    """Notification log, oldest first, from either driver."""
    if isinstance(repo, DynamoRepo):
        items = repo._query(f"ELDER#{elder_id}", "NOTIF#")
        return [NotificationLog.model_validate(i["data"]) for i in items]
    assert isinstance(repo, MemoryRepo)
    return [n for n in repo.notifications if n.elder_id == elder_id]


@pytest.fixture(params=["memory", "dynamo"])
def repo(request: pytest.FixtureRequest) -> Iterator[Repo]:
    """Every API test runs on both drivers; DynamoDB is mocked with moto (CLAUDE.md §13)."""
    if request.param == "memory":
        yield MemoryRepo()
        return
    with mock_aws():
        spec = json.loads(TABLE_SPEC.read_text(encoding="utf-8"))
        spec.pop("SSESpecification", None)
        boto3.client("dynamodb", region_name="ap-southeast-1").create_table(**spec)
        yield DynamoRepo(spec["TableName"], "ap-southeast-1")


@pytest.fixture
def env(repo: Repo) -> dict[str, Any]:
    settings = Settings(
        _env_file=None,
        internal_api_token=TOKEN,
        calls_api_token=CALLS,
        session_secret=SECRET,
        line_channel_secret=LINE_SECRET,
        demo_mode=True,
        app_base_url="https://app.test",
    )
    seed(repo)
    analyzer = CountingAnalyzer()
    line = RecordingLine()
    deps = Deps(settings=settings, repo=repo, analyzer=analyzer, line=line)
    client = TestClient(create_app(settings, deps))
    return {"client": client, "repo": repo, "line": line, "analyzer": analyzer, "deps": deps}


def link_guardian(repo: Repo, elder_id: str, user: str = "Ufamily") -> None:
    g = repo.list_guardians(elder_id)[0]
    g.line_user_id = user
    repo.put_guardian(g)


def link_osm(repo: Repo, user: str = "Uosm") -> None:
    o = repo.get_osm(OSM_ID)
    assert o
    o.line_user_id = user
    repo.put_osm(o)


def post_call(client: TestClient, **kw: Any) -> Any:
    body = {
        "call_id": kw.pop("call_id", "call-1"),
        "elder_id": kw.pop("elder_id", "eld_somsri"),
        "started_at": datetime.now(UTC).isoformat(),
        "duration_sec": 200,
        "outcome": kw.pop("outcome", "answered"),
        **kw,
    }
    if "transcript" not in body and body["outcome"] != "no_answer":
        body["transcript"] = [
            {"speaker": "ai", "text": "วันนี้เป็นยังไงบ้างคะ"},
            {"speaker": "elder", "text": kw.get("say", "สบายดีจ้า กินยาแล้ว")},
        ]
    body.pop("say", None)
    return client.post("/v1/calls", json=body, headers={"Authorization": f"Bearer {CALLS}"})


def login(client: TestClient) -> dict[str, str]:
    r = client.post(
        "/v1/osm/login", json={"phone": "0812345678", "password": "demo-password"}, headers=H
    )
    assert r.status_code == 200
    return {**H, "Authorization": f"Bearer {r.json()['session']}"}


# ---------------------------------------------------------------- /v1/calls


def test_calls_requires_token(env: dict[str, Any]) -> None:
    r = env["client"].post("/v1/calls", json={}, headers={"Authorization": "Bearer nope"})
    assert r.status_code == 401
    assert r.json()["error"] == "unauthorized"


def test_unknown_elder_404(env: dict[str, Any]) -> None:
    r = post_call(env["client"], elder_id="eld_nope")
    assert (r.status_code, r.json()["error"]) == (404, "elder_not_found")


def test_green_goes_to_guardian_only(env: dict[str, Any]) -> None:
    link_guardian(env["repo"], "eld_somsri")
    link_osm(env["repo"])
    r = post_call(env["client"])
    assert r.status_code == 201
    j = r.json()
    assert (j["status"], j["card"], j["notified"]) == ("green", "green", 1)
    assert [to for to, _ in env["line"].pushes] == ["Ufamily"]


def test_red_goes_to_guardian_and_osm(env: dict[str, Any]) -> None:
    link_guardian(env["repo"], "eld_somsri")
    link_osm(env["repo"])
    r = post_call(env["client"], say="เมื่อเช้าเจ็บหน้าอกมาก")
    j = r.json()
    assert (j["status"], j["risk_level"], j["notified"]) == ("red", "red", 2)
    assert {to for to, _ in env["line"].pushes} == {"Ufamily", "Uosm"}


def test_duplicate_call_not_analyzed_or_sent_twice(env: dict[str, Any]) -> None:
    link_guardian(env["repo"], "eld_somsri")
    assert post_call(env["client"]).status_code == 201
    r = post_call(env["client"])
    assert r.status_code == 200
    assert r.json() == {"ok": True, "duplicate": True}
    assert env["analyzer"].calls == 1
    assert len(env["line"].pushes) == 1


def test_two_q_creates_one_task_with_due_date(env: dict[str, Any]) -> None:
    repo = env["repo"]
    started = datetime(2026, 11, 20, 2, 0, tzinfo=UTC)
    for i in range(2):
        r = env["client"].post(
            "/v1/calls",
            json={
                "call_id": f"q{i}",
                "elder_id": "eld_somsri",
                "started_at": (started + timedelta(minutes=i)).isoformat(),
                "duration_sec": 100,
                "outcome": "answered",
                "summary": "เล่าว่าเบื่อ",
                "two_q_positive": True,
            },
            headers={"Authorization": f"Bearer {CALLS}"},
        )
        assert r.status_code == 201
    tasks = repo.list_open_tasks("eld_somsri")
    assert len(tasks) == 1
    assert tasks[0].due_at == started + timedelta(days=7)


def test_family_card_has_no_banned_words(env: dict[str, Any]) -> None:
    link_guardian(env["repo"], "eld_somsri")
    env["client"].post(
        "/v1/calls",
        json={
            "call_id": "q-banned",
            "elder_id": "eld_somsri",
            "started_at": datetime.now(UTC).isoformat(),
            "duration_sec": 100,
            "outcome": "answered",
            "summary": "2Q ผลบวก ซึมเศร้า",
            "two_q_positive": True,
        },
        headers={"Authorization": f"Bearer {CALLS}"},
    )
    ((_to, msgs),) = env["line"].pushes
    dumped = json.dumps(msgs, ensure_ascii=False)
    assert not any(b in dumped for b in BANNED)


def test_no_family_consent_no_guardian_push(env: dict[str, Any]) -> None:
    repo = env["repo"]
    e = repo.get_elder("eld_somsri")
    assert e
    e.consents.family_summary = False
    put_elder(repo, e)
    link_guardian(repo, "eld_somsri")
    j = post_call(env["client"]).json()
    assert j["notified"] == 0
    assert env["line"].pushes == []


def test_no_2q_consent_drops_result(env: dict[str, Any]) -> None:
    repo = env["repo"]
    e = repo.get_elder("eld_somsri")
    assert e
    e.consents.screening_2q = False
    put_elder(repo, e)
    r = env["client"].post(
        "/v1/calls",
        json={
            "call_id": "q-noconsent",
            "elder_id": "eld_somsri",
            "started_at": datetime.now(UTC).isoformat(),
            "duration_sec": 100,
            "outcome": "answered",
            "summary": "คุยปกติ",
            "two_q_positive": True,
        },
        headers={"Authorization": f"Bearer {CALLS}"},
    )
    assert "ignored_2q_without_consent" in r.json()["warnings"]
    assert repo.list_open_tasks("eld_somsri") == []
    assert repo.get_call("eld_somsri", "q-noconsent").two_q_positive is None


def test_push_failure_does_not_crash(env: dict[str, Any]) -> None:
    env["deps"].line = RecordingLine(fail=True)
    link_guardian(env["repo"], "eld_somsri")
    r = post_call(env["client"])
    assert r.status_code == 201
    assert r.json()["notified"] == 0
    assert notifications(env["repo"], "eld_somsri")[-1].ok is False


def test_failed_cards_are_sent_again_on_retry(env: dict[str, Any]) -> None:
    """Code review R1: the same call_id sent again after every push failed retries the cards."""
    env["deps"].line = RecordingLine(fail=True)
    link_guardian(env["repo"], "eld_somsri")
    assert post_call(env["client"], call_id="call-retry").json()["notified"] == 0
    assert env["repo"].get_call("eld_somsri", "call-retry").cards_pending
    env["deps"].line = line = RecordingLine()
    j = post_call(env["client"], call_id="call-retry").json()
    assert j["duplicate"] and j["resent"] == 1 and [to for to, _ in line.pushes] == ["Ufamily"]
    assert not env["repo"].get_call("eld_somsri", "call-retry").cards_pending
    assert post_call(env["client"], call_id="call-retry").json().get("resent") is None
    assert len(line.pushes) == 1  # sent once, not on every retry


def test_call_without_record_consent_is_refused(env: dict[str, Any]) -> None:
    """Code review S8: no conversation is analysed or kept without consent (1)."""
    e = env["repo"].get_elder("eld_somsri")
    e.consents.record_conversation = False
    put_elder(env["repo"], e)
    r = post_call(env["client"], call_id="call-noconsent1")
    assert (r.status_code, r.json()["error"]) == (403, "no_consent")
    assert env["analyzer"].calls == 0
    assert (
        post_call(env["client"], call_id="call-noconsent2", outcome="no_answer").status_code == 201
    )


def test_one_line_as_guardian_and_osm_gets_both_cards(env: dict[str, Any]) -> None:
    """Code review R6: the retry key differs per role, so LINE does not drop the second card."""
    keys: list[str] = []

    class KeyLine(RecordingLine):
        def push(self, to: str, messages: list[dict[str, Any]], key_seed: str) -> SendResult:
            keys.append(key_seed)
            return super().push(to, messages, key_seed)

    env["deps"].line = line = KeyLine()
    link_guardian(env["repo"], "eld_somsri", "Usame")
    link_osm(env["repo"], "Usame")
    post_call(env["client"], call_id="call-same", say="ลืมกินยาเมื่อเช้า")
    assert [to for to, _ in line.pushes] == ["Usame", "Usame"]
    assert len(set(keys)) == 2


def test_no_answer_skips_analysis(env: dict[str, Any]) -> None:
    j = post_call(env["client"], outcome="no_answer").json()
    assert j["status"] == "unreachable"
    assert env["analyzer"].calls == 0


def test_answered_requires_transcript_or_legacy(env: dict[str, Any]) -> None:
    r = post_call(env["client"], transcript=[])
    assert (r.status_code, r.json()["error"]) == (422, "transcript_required")


# ---------------------------------------------------------------- webhook


def signed(body: dict[str, Any]) -> tuple[bytes, dict[str, str]]:
    raw = json.dumps(body).encode()
    sig = base64.b64encode(hmac.new(LINE_SECRET.encode(), raw, hashlib.sha256).digest()).decode()
    return raw, {"x-line-signature": sig, "content-type": "application/json"}


def hook(client: TestClient, *events: dict[str, Any]) -> Any:
    raw, headers = signed({"events": list(events)})
    return client.post("/v1/line/webhook", content=raw, headers=headers)


def text_event(user: str, msg: str) -> dict[str, Any]:
    return {
        "type": "message",
        "replyToken": "r",
        "source": {"userId": user},
        "message": {"type": "text", "text": msg},
    }


def postback(
    user: str, action: str, elder: str = "eld_somchai", call: str = "call_somchai_0"
) -> Any:
    return {
        "type": "postback",
        "replyToken": "r",
        "source": {"userId": user},
        "postback": {"data": f"action={action}&elder={elder}&call={call}"},
    }


def test_bad_signature_401(env: dict[str, Any]) -> None:
    r = env["client"].post("/v1/line/webhook", content=b"{}", headers={"x-line-signature": "x"})
    assert r.status_code == 401


def test_verify_with_empty_events_200(env: dict[str, Any]) -> None:
    assert hook(env["client"]).status_code == 200


def test_link_code_single_use(env: dict[str, Any]) -> None:
    repo, client = env["repo"], env["client"]
    code = repo.list_guardians("eld_somsri")[0].line_link_code
    hook(client, text_event("U1", f"รหัส {code.lower()}"))
    g = repo.list_guardians("eld_somsri")[0]
    assert g.line_user_id == "U1" and g.line_link_code is None
    hook(client, text_event("U2", code))
    assert repo.list_guardians("eld_somsri")[0].line_user_id == "U1"
    replies = [s["reply"]["messages"][0]["text"] for s in env["line"].sent if "reply" in s]
    assert "สำเร็จ" in replies[0] and "1669" in replies[0]
    assert "ไม่ถูกต้อง" in replies[1]


def test_expired_link_code_rejected(env: dict[str, Any]) -> None:
    repo = env["repo"]
    g: Guardian = repo.list_guardians("eld_somsri")[0]
    g.line_link_code_expires_at = datetime.now(UTC) - timedelta(seconds=1)
    repo.put_guardian(g)
    hook(env["client"], text_event("U1", g.line_link_code or ""))
    assert repo.list_guardians("eld_somsri")[0].line_user_id is None


def test_osm_link_code(env: dict[str, Any]) -> None:
    repo = env["repo"]
    o: Osm | None = repo.get_osm(OSM_ID)
    assert o
    o.line_link_code = "LTH-777777"
    repo.put_osm(o)
    hook(env["client"], text_event("Uosm", "LTH-777777"))
    o2 = repo.get_osm(OSM_ID)
    assert o2 and o2.line_user_id == "Uosm" and o2.line_link_code is None


def test_stranger_postback_rejected(env: dict[str, Any]) -> None:
    hook(env["client"], postback("Ustranger", "ack"))
    c = env["repo"].get_call("eld_somchai", "call_somchai_0")
    assert c.acknowledged_at is None
    assert "ไม่มีสิทธิ์" in env["line"].sent[-1]["reply"]["messages"][0]["text"]


def test_notify_osm_pushes_once(env: dict[str, Any]) -> None:
    repo = env["repo"]
    link_guardian(repo, "eld_somchai")
    link_osm(repo)
    hook(env["client"], postback("Ufamily", "notify_osm"), postback("Ufamily", "notify_osm"))
    hook(env["client"], postback("Ufamily", "notify_osm"))
    assert [to for to, _ in env["line"].pushes] == ["Uosm"]
    hook(env["client"], postback("Ufamily", "ack"))
    assert repo.get_call("eld_somchai", "call_somchai_0").acknowledged_at is not None


def test_notify_osm_failure_says_so_and_can_be_retried(env: dict[str, Any]) -> None:
    """Code review R8: a failed push is not reported as sent, and the next tap tries again."""
    repo = env["repo"]
    link_guardian(repo, "eld_somchai")
    link_osm(repo)
    env["deps"].line = RecordingLine(fail=True)
    hook(env["client"], postback("Ufamily", "notify_osm"))
    assert "ไม่สำเร็จ" in env["deps"].line.sent[-1]["reply"]["messages"][0]["text"]
    assert repo.get_call("eld_somchai", "call_somchai_0").osm_request_notified_at is None
    env["deps"].line = line = RecordingLine()
    hook(env["client"], postback("Ufamily", "notify_osm"))
    assert [to for to, _ in line.pushes] == ["Uosm"]
    assert repo.get_call("eld_somchai", "call_somchai_0").osm_request_notified_at is not None


def test_menu_elder_info_shows_medicine_times_not_names(env: dict[str, Any]) -> None:
    """Code review S5: §00.2, never a medicine name in LINE."""
    link_guardian(env["repo"], "eld_somsri")
    e = env["repo"].get_elder("eld_somsri")
    assert e.medications
    hook(env["client"], menu_tap("Ufamily", "elder"))
    reply = last_reply(env)[0]["text"]
    assert all(m.name not in reply for m in e.medications)
    assert e.medications[0].times[0] in reply


def menu_tap(user: str, key: str) -> dict[str, Any]:
    return {
        "type": "postback",
        "replyToken": "r",
        "source": {"userId": user},
        "postback": {"data": f"menu={key}"},
    }


def last_reply(env: dict[str, Any]) -> list[dict[str, Any]]:
    msgs: list[dict[str, Any]] = env["line"].sent[-1]["reply"]["messages"]
    return msgs


def test_menu_requires_linked_guardian(env: dict[str, Any]) -> None:
    for key in ("report", "history", "elder", "contact", "settings"):
        hook(env["client"], menu_tap("Ustranger", key))
        assert "LTH-" in last_reply(env)[0]["text"]
    hook(env["client"], menu_tap("Ustranger", "help"))
    assert "1669" in last_reply(env)[0]["text"]


def test_menu_report_resends_latest_card(env: dict[str, Any]) -> None:
    link_guardian(env["repo"], "eld_somchai")
    hook(env["client"], menu_tap("Ufamily", "report"))
    msg = last_reply(env)[0]
    assert msg["type"] == "flex" and "เร่งด่วน" in msg["altText"]


def test_menu_replies_have_no_banned_words(env: dict[str, Any]) -> None:
    repo = env["repo"]
    link_guardian(repo, "eld_samlee")  # forgot meds + 2Q positive in seed
    for key in ("report", "history", "elder", "contact"):
        hook(env["client"], menu_tap("Ufamily", key))
        dump = json.dumps(last_reply(env), ensure_ascii=False)
        assert not any(w in dump for w in BANNED), key
    hook(env["client"], menu_tap("Ufamily", "history"))
    assert "ประวัติการโทร" in last_reply(env)[0]["text"]


# ---------------------------------------------------------------- OSM


def test_login_and_wrong_password(env: dict[str, Any]) -> None:
    c = env["client"]
    bad = c.post("/v1/osm/login", json={"phone": "0812345678", "password": "x"}, headers=H)
    unknown = c.post("/v1/osm/login", json={"phone": "0800000000", "password": "x"}, headers=H)
    assert bad.status_code == unknown.status_code == 401
    assert bad.json() == unknown.json()
    me = c.get("/v1/osm/me", headers=login(c)).json()
    assert me["referral_code"] == "OSM-DEMO" and "password_hash" not in me


def test_only_wrong_passwords_count_and_demo_reset_keeps_them(env: dict[str, Any]) -> None:
    """Code review S1: /v1/demo/reset keeps the login limiter; good logins do not add up."""
    c = env["client"]
    for _ in range(6):
        login(c)  # more than the limit of 5, all correct
    wrong = {"phone": "0812345678", "password": "x"}
    for _ in range(5):
        assert c.post("/v1/osm/login", json=wrong, headers=H).status_code == 401
    assert c.post("/v1/demo/reset", headers=H).status_code == 200
    assert c.post("/v1/osm/login", json=wrong, headers=H).status_code == 429


def test_internal_token_required(env: dict[str, Any]) -> None:
    r = env["client"].post(
        "/v1/osm/login", json={"phone": "0812345678", "password": "demo-password"}
    )
    assert r.status_code == 401


def test_dashboard_order_and_visibility(env: dict[str, Any]) -> None:
    repo, c = env["repo"], env["client"]
    e = repo.get_elder("eld_somsri")
    assert e
    e.consents.osm_share = False
    put_elder(repo, e)
    other = repo.get_elder("eld_kham")
    assert other
    other.osm_id = "osm_other"
    put_elder(repo, other)
    data = c.get("/v1/osm/dashboard", headers=login(c)).json()
    names = [r["name"] for r in data["rows"]]
    assert "ยายสมศรี" not in names and "ยายคำ" not in names
    statuses = [r["status"] for r in data["rows"]]
    assert statuses == ["red", "yellow", "yellow", "yellow", "unreachable"]
    assert data["rows"][0]["name"] == "ตาสมชาย"
    assert data["counts"]["tasks_open"] == 3
    r = c.get("/v1/osm/elders/eld_somsri/daily", headers=login(c))
    assert r.status_code == 404


def test_resolve_and_daily(env: dict[str, Any]) -> None:
    c = env["client"]
    h = login(c)
    assert c.post(
        "/v1/osm/calls/eld_somchai/call_somchai_0/resolve", json={"note": "โทรแล้ว"}, headers=h
    ).json() == {"ok": True}
    rows = c.get("/v1/osm/dashboard", headers=h).json()["rows"]
    assert rows[0]["resolved"] is True
    daily = c.get("/v1/osm/elders/eld_somchai/daily?days=14", headers=h).json()
    # the seed skips today before 10:00 Bangkok (its last call is yesterday's): 13 or 14 days
    assert len(daily["days"]) in (13, 14)
    assert daily["days"][0]["risk_level"] == "red"
    digest = c.get("/v1/osm/daily-digest", headers=h).json()
    assert digest["visit_first"][0]["status"] in ("yellow", "unreachable")
    assert (
        c.post("/v1/osm/tasks/eld_bualoy/task_bualoy/complete", json={}, headers=h).status_code
        == 200
    )


def test_daily_digest_past_day_uses_that_days_calls(env: dict[str, Any]) -> None:
    """A past day is built from that day's calls, so it matches the 14-day trend (it used to
    repeat today's live status for every date)."""
    c = env["client"]
    h = login(c)
    trend = c.get("/v1/osm/dashboard", headers=h).json()["trend"]["days"]
    for day in trend[:-1]:  # every past day; today keeps the live status
        d = c.get(f"/v1/osm/daily-digest?date={day['date']}", headers=h).json()
        assert d["date"] == day["date"]
        assert d["counts"] == {k: day[k] for k in ("red", "yellow", "unreachable", "green")}
        assert d["total_calls"] == sum(d["counts"].values())
        assert len(d["visit_first"]) == d["total_calls"] - d["counts"]["green"]
        ranks = [{"red": 0, "yellow": 1, "unreachable": 2}[v["status"]] for v in d["visit_first"]]
        assert ranks == sorted(ranks)


def test_session_tokens() -> None:
    tok, _ = issue_session("osm_1", SECRET)
    assert verify_session(tok, SECRET) == "osm_1"
    assert verify_session(tok, "x" * 32) is None
    assert verify_session(tok[:-2] + "aa", SECRET) is None
    old, _ = issue_session("osm_1", SECRET, now=datetime.now(UTC) - timedelta(hours=13))
    assert verify_session(old, SECRET) is None
    h = hash_password("pw")
    assert h.startswith("scrypt$16384$8$1$")
    assert verify_password("pw", h) and not verify_password("nope", h)


# ---------------------------------------------------------------- register


def reg_body(**kw: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "guardian": {"name": "สุดา", "phone": "081-234-5678", "relation": "ลูกสาว"},
        "elder": {"name": "ยายทดสอบ", "age": 74, "phone": "+66891234567", "call_time": "09:00"},
        "referral_code": "osm-demo",
        "medications": [{"name": "ยาความดัน", "times": ["8.00"]}],
        "plan": "standard",
        "consents": {
            "record_conversation": True,
            "family_summary": True,
            "osm_share": True,
            "screening_2q": False,
        },
        "osm_explained": True,
    }
    body.update(kw)
    return body


def test_register_ok_and_normalizes(env: dict[str, Any]) -> None:
    r = env["client"].post("/v1/public/register", json=reg_body(), headers=H)
    assert r.status_code == 201
    assert r.json()["link_code"].startswith("LTH-")
    e = next(x for x in env["repo"].list_elders_by_osm(OSM_ID) if x.name == "ยายทดสอบ")
    assert e.phone == "0891234567"
    assert e.medications[0].times == ["08:00"]


def test_register_errors(env: dict[str, Any]) -> None:
    c = env["client"]
    assert (
        c.post(
            "/v1/public/register", json=reg_body(referral_code="OSM-NOPE"), headers=H
        ).status_code
        == 404
    )
    young = reg_body(elder={"name": "x", "age": 59, "phone": "0891234567", "call_time": "09:00"})
    assert c.post("/v1/public/register", json=young, headers=H).status_code == 422
    no_consent = reg_body(
        consents={
            "record_conversation": False,
            "family_summary": True,
            "osm_share": False,
            "screening_2q": False,
        }
    )
    assert c.post("/v1/public/register", json=no_consent, headers=H).status_code == 422


def test_register_without_osm_code(env: dict[str, Any]) -> None:
    """No อสม. code (2026-12-02): signs up for the family only, on no Dashboard, no อสม. card."""
    c, repo = env["client"], env["repo"]
    r = c.post(
        "/v1/public/register", json=reg_body(referral_code="", osm_explained=False), headers=H
    )
    assert r.status_code == 201
    g = repo.get_guardian_by_link_code(r.json()["link_code"])
    assert g is not None
    e = repo.get_elder(g.elder_id)
    assert e is not None and e.osm_id is None
    assert all(x.id != e.id for x in repo.list_elders_by_osm(OSM_ID))
    # a red call reaches the family only, and nothing breaks for the missing อสม.
    link_guardian(repo, e.id, "Ufam2")
    link_osm(repo)
    j = post_call(c, elder_id=e.id, call_id="call-noosm", say="เมื่อเช้าเจ็บหน้าอกมาก").json()
    assert (j["status"], j["notified"]) == ("red", 1)
    assert [to for to, _ in env["line"].pushes] == ["Ufam2"]


def test_register_with_osm_code_needs_osm_explained(env: dict[str, Any]) -> None:
    r = env["client"].post("/v1/public/register", json=reg_body(osm_explained=False), headers=H)
    assert r.status_code == 422


# ---------------------------------------------------------------- demo


def test_demo_scenario_runs_full_pipeline(env: dict[str, Any]) -> None:
    c = env["client"]
    scenarios = c.get("/v1/demo/scenarios", headers=H).json()
    assert any(s["id"] == "red-chest-isan" for s in scenarios)
    r = c.post(
        "/v1/demo/calls",
        json={"elder_id": "eld_somsri", "scenario_id": "red-chest-isan"},
        headers=H,
    )
    j = r.json()
    assert j["status"] == "red" and j["analysis"]["risk_level"] == "red"
    assert any(card["to"] == "guardian" and card["kind"] == "red" for card in j["cards"])
    rows = c.get("/v1/osm/dashboard", headers=login(c)).json()["rows"]
    assert rows[0]["name"] in ("ตาสมชาย", "ยายสมศรี") and rows[1]["status"] == "red"
    reset = c.post("/v1/demo/reset", headers=H).json()
    # deploy/aws: the cloud demo runs on DynamoDB, so reset works on both drivers.
    assert reset == {"ok": True}


def test_demo_call_sent_again_with_its_call_id_is_not_sent_twice(env: dict[str, Any]) -> None:
    c = env["client"]
    body = {
        "elder_id": "eld_somsri",
        "call_id": "call_0123456789abcdef",
        "transcript": [
            {"speaker": "ai", "text": "สวัสดีครับ ผมน้องหลาน ผู้ช่วย AI ครับ"},
            {"speaker": "elder", "text": "สบายดีจ้า ผักบุ้งขึ้นแล้ว"},
        ],
    }
    first = c.post("/v1/demo/calls", json=body, headers=H)
    assert first.status_code == 200 and first.json()["call_id"] == "demo_call_0123456789abcdef"
    again = c.post("/v1/demo/calls", json=body, headers=H)
    assert again.status_code == 409 and again.json()["error"] == "already_sent"
    bad = c.post("/v1/demo/calls", json={**body, "call_id": "x/../y"}, headers=H)
    assert bad.status_code == 422


def test_demo_line_user_linked_on_seed() -> None:
    from app.repo.seed import link_demo_line

    repo = MemoryRepo()
    seed(repo)
    link_demo_line(repo, " Ume , Uother")
    assert [g.line_user_id for g in repo.list_guardians_by_line_user("Ume")] == ["Ume"]
    link_demo_line(MemoryRepo(), "")  # empty / no seed: no-op


# ---------------------------------------------------------------- family dashboard (LIFF)


class LiffLine(RecordingLine):
    def verify_id_token(self, id_token: str, channel_id: str) -> str | None:
        return {"tok-family": "Ufamily", "tok-stranger": "Ustranger"}.get(id_token)


@pytest.fixture
def fam(env: dict[str, Any]) -> dict[str, Any]:
    env["deps"].line = LiffLine()
    link_guardian(env["repo"], "eld_samlee")
    return env


def fam_login(client: TestClient, token: str) -> Any:
    return client.post("/v1/family/login", json={"id_token": token}, headers=H)


def test_family_login_requires_linked_guardian(fam: dict[str, Any]) -> None:
    c = fam["client"]
    assert fam_login(c, "bad").status_code == 401
    assert fam_login(c, "tok-stranger").status_code == 403
    assert fam_login(c, "tok-family").status_code == 200
    assert c.post("/v1/family/login", json={"id_token": "tok-family"}).status_code == 401  # no H


def test_family_dashboard_is_family_safe(fam: dict[str, Any]) -> None:
    c = fam["client"]
    session = fam_login(c, "tok-family").json()["session"]
    r = c.get("/v1/family/dashboard", headers={**H, "Authorization": f"Bearer {session}"})
    assert r.status_code == 200
    elders = r.json()["elders"]
    assert [e["elder"]["name"] for e in elders] == ["ยายสำลี"]
    dump = json.dumps(r.json(), ensure_ascii=False)
    assert not any(w in dump for w in BANNED)
    for banned_key in ("evidence", "risk_reasons", "summary_osm", "mood", "reasons", "transcript"):
        assert f'"{banned_key}"' not in dump
    e = elders[0]
    assert e["status"] == "followup" and len(e["days"]) == 7
    # 7 calendar days, newest first; a day without a call is "none"
    assert [d["date"] for d in e["days"]] == sorted((d["date"] for d in e["days"]), reverse=True)
    # never medicine names (§00.2): only the times of the schedule
    elder = fam["repo"].get_elder("eld_samlee")
    assert "medications" not in e["elder"] and e["elder"]["med_times"]
    assert not any(m.name in dump for m in elder.medications)
    # the phone is the family's own elder only (the "โทรหายาย" button)
    assert e["elder"]["phone"] == elder.phone
    other = fam["repo"].get_elder("eld_somsri")
    assert other.phone not in dump and other.name not in dump


def test_family_daily_is_one_elder_and_family_safe(fam: dict[str, Any]) -> None:
    c = fam["client"]
    link_guardian(fam["repo"], "eld_somsri")  # this LINE now has two elders
    session = fam_login(c, "tok-family").json()["session"]
    auth = {**H, "Authorization": f"Bearer {session}"}
    d = c.get("/v1/family/daily?elder=eld_samlee", headers=auth).json()
    assert d["date"] == d["today"] and len(d["week"]) == 7
    assert d["week"][-1]["date"] == d["today"]  # never past today
    assert d["elder"]["name"] == "ยายสำลี"
    assert {e["name"] for e in d["elders"]} == {"ยายสำลี", "ยายสมศรี"}  # only to switch
    # only this elder's calls: no summary of the other one
    somsri = c.get("/v1/family/daily?elder=eld_somsri", headers=auth).json()
    assert somsri["elder"]["name"] == "ยายสมศรี"
    dump = json.dumps(d, ensure_ascii=False)
    for x in somsri["calls"]:
        if x.get("summary"):
            assert x["summary"] not in dump
    assert not any(w in dump for w in BANNED)
    for banned_key in ("evidence", "risk_reasons", "summary_osm", "mood", "reasons", "transcript"):
        assert f'"{banned_key}"' not in dump
    elder = fam["repo"].get_elder("eld_samlee")
    assert not any(m.name in dump for m in elder.medications)
    assert elder.phone not in dump
    # an elder of another family is never shown: falls back to their own
    other = c.get("/v1/family/daily?elder=eld_somchai", headers=auth).json()
    assert other["elder"]["name"] in ("ยายสำลี", "ยายสมศรี") and "ตาสมชาย" not in json.dumps(
        other, ensure_ascii=False
    )
    # a past day: the strip contains it and every call listed is of that day
    past = d["week"][0]["date"]
    p = c.get(f"/v1/family/daily?elder=eld_samlee&date={past}", headers=auth).json()
    assert p["date"] == past and past in [w["date"] for w in p["week"]]
    assert all(x["date"] == past for x in p["calls"])
    assert c.get("/v1/family/daily?date=2999-01-01", headers=auth).json()["date"] == d["today"]
    assert c.get("/v1/family/daily?date=nope", headers=auth).status_code == 422
    assert c.get("/v1/family/daily?date=2026-13-45", headers=auth).status_code == 422
    assert c.get("/v1/family/daily", headers=login(c)).status_code == 401


def test_family_dashboard_rejects_osm_session(fam: dict[str, Any]) -> None:
    c = fam["client"]
    osm_headers = login(c)
    assert c.get("/v1/family/dashboard", headers=osm_headers).status_code == 401
    session = fam_login(c, "tok-family").json()["session"]
    assert (
        c.get("/v1/osm/me", headers={**H, "Authorization": f"Bearer {session}"}).status_code == 401
    )


# ---------------------------------------------------------------- อสม. accounts (create_osm.py)


def test_create_osm_account_then_login(env: dict[str, Any], tmp_path: Any) -> None:
    import re

    from app.repo.osm_accounts import AccountError, create_account, load_into

    path = tmp_path / "osm.json"
    osm = create_account(path, " สมใจ ", "0891112222", "ต.บ้านดง", "secret-pass")
    assert re.fullmatch(r"OSM-[A-HJ-NP-Z2-9]{4}", osm.referral_code)
    assert osm.name == "สมใจ" and "secret-pass" not in path.read_text(encoding="utf-8")
    for bad in (
        ("0891112222", "secret-pass"),  # phone taken
        ("0812345678", "secret-pass"),  # demo อสม.
        ("12345", "secret-pass"),
        ("0893334444", "short"),
    ):
        with pytest.raises(AccountError):
            create_account(path, "ก", bad[0], "ต.ก", bad[1])

    assert load_into(env["repo"], path) == 1
    r = env["client"].post(
        "/v1/osm/login", json={"phone": "0891112222", "password": "secret-pass"}, headers=H
    )
    assert r.status_code == 200


def test_demo_tts_returns_audio_then_text_only_on_failure(env: dict[str, Any]) -> None:
    c = env["client"]
    body = {"call_id": "call_test_0001", "text": "สวัสดีครับคุณยาย"}
    assert c.post("/v1/demo/tts", json=body).status_code == 401  # internal token required
    res = c.post("/v1/demo/tts", headers=H, json=body)
    assert res.status_code == 200 and res.headers["content-type"] == "audio/wav"
    assert res.content[:4] == b"RIFF" and res.headers["x-tts-cached"] == "0"
    again = c.post("/v1/demo/tts", headers=H, json={**body, "call_id": "call_test_0002"})
    assert again.headers["x-tts-cached"] == "1"

    class Down:
        name, model_id, voice_id, mime = "down", "m", "v", "audio/mpeg"

        def synthesize(self, text: str) -> bytes:
            raise TimeoutError

    from app.ai.tts import MemoryCache, TtsService

    env["deps"].tts = TtsService(Down(), MemoryCache())
    down = c.post("/v1/demo/tts", headers=H, json=body)
    assert down.status_code == 204 and down.headers["x-tts-reason"] == "provider_error"
    bad = c.post("/v1/demo/tts", headers=H, json={"call_id": "../x", "text": "ก"})
    assert bad.status_code == 422


def test_demo_is_rate_limited_per_user(env: dict[str, Any]) -> None:
    c = env["client"]
    alice = {**H, "X-Client-Key": "alice-hash"}
    for _ in range(30):
        assert c.get("/v1/demo/scenarios", headers=alice).status_code == 200
    over = c.post("/v1/demo/tts", headers=alice, json={"call_id": "call_rate_0001", "text": "ก"})
    assert over.status_code == 429 and over.json()["error"] == "rate_limited"
    # another user (or the same IP without a key) still has its own budget
    assert c.get("/v1/demo/scenarios", headers={**H, "X-Client-Key": "bob-hash"}).status_code == 200
    # Code review R9: the hang-up still goes through when the budget is used up
    hist = [{"speaker": "ai", "text": "สวัสดีครับ"}, {"speaker": "elder", "text": "สบายดีจ้ะ"}]
    body = {"elder_id": "eld_somsri", "call_id": "call_rate_0002", "transcript": hist}
    assert c.post("/v1/demo/calls", headers=alice, json=body).status_code != 429


def test_call_usage_adds_up_across_requests_and_lands_on_the_call(env: dict[str, Any]) -> None:
    """Cost per user (M3): TTS, STT and the page's latencies of one call end up on that call."""
    c, repo = env["client"], env["repo"]
    cid = "call_usage0123456789"
    for text in ("สวัสดีครับ", "วันนี้เป็นยังไงบ้างครับ"):
        assert c.post(
            "/v1/demo/tts", json={"call_id": cid, "text": text}, headers=H
        ).status_code in (
            200,
            204,
        )
    body = {
        "elder_id": "eld_somsri",
        "call_id": cid,
        "transcript": [
            {"speaker": "ai", "text": "สวัสดีครับ ผมน้องหลาน ผู้ช่วย AI ครับ"},
            {"speaker": "elder", "text": "สบายดีจ้า"},
        ],
        "client": {
            "duration_sec": 185,
            "stt_seconds": 42,
            "first_ms": [1200, 1800, 900],
            "full_ms": [2000, 2600, 1500],
            "errors": {"mic": 1, "bad key!": 3},
            "stt": {"transcribe": 3, "webspeech": 1, "other": 9},
        },
    }
    r = c.post("/v1/demo/calls", json=body, headers=H)
    assert r.status_code == 200, r.text
    call = repo.get_call("eld_somsri", f"demo_{cid}")
    assert call is not None and call.metrics is not None
    m = call.metrics
    assert m["u_tts_requests"] == 2 and m["u_stt_seconds"] == 42
    assert m["duration_sec"] == 185 and call.duration_sec == 185
    assert m["first_ms_avg"] == 1300 and m["full_ms_max"] == 2600 and m["turns"] == 3
    assert m["err_mic"] == 1 and not any("bad" in k for k in m)
    # 5 Dec: which speech-to-text heard each line; unknown engines are dropped
    assert m["stt_transcribe"] == 3 and m["stt_webspeech"] == 1 and "stt_other" not in m


def test_demo_reset_keeps_other_accounts(env: dict[str, Any]) -> None:
    """§00.6: the reset button clears only the demo อสม. and their elders (testers stay)."""
    from app.repo.osm_accounts import create_in_repo

    c, repo = env["client"], env["repo"]
    tester = create_in_repo(repo, "ผู้ทดสอบ 1", "0990000001", "ต.ทดสอบ", "tester-password-1")
    demo_elder = repo.get_elder("eld_somsri")
    assert demo_elder is not None
    mine = demo_elder.model_copy(update={"id": "eld_tester1a", "osm_id": tester.id})
    g = Guardian(
        id="gdn_tester1a",
        elder_id=mine.id,
        name="ลูกหลานทดสอบ",
        phone="0800000099",
        relation="ลูกสาว",
        created_at=datetime.now(UTC),
    )
    repo.create_registration(mine, g)
    c.post(
        "/v1/demo/calls", json={"elder_id": "eld_somsri", "scenario_id": "green-garden"}, headers=H
    )
    assert c.post("/v1/demo/reset", headers=H).json() == {"ok": True}
    assert repo.get_osm_by_phone("0990000001") is not None
    assert repo.get_elder("eld_tester1a") is not None
    assert [x.id for x in repo.list_guardians("eld_tester1a")] == ["gdn_tester1a"]
    assert repo.get_osm(OSM_ID) is not None and repo.get_elder("eld_somsri") is not None
    # the demo call made before the reset is gone; seed calls are back
    assert all(not x.id.startswith("demo_") for x in repo.list_calls("eld_somsri", 50))


def test_test_report_lists_measured_calls_for_this_osm_only(env: dict[str, Any]) -> None:
    c = env["client"]
    body = {
        "elder_id": "eld_somsri",
        "call_id": "call_report0123456789",
        "transcript": [
            {"speaker": "ai", "text": "สวัสดีครับ ผมน้องหลาน ผู้ช่วย AI ครับ"},
            {"speaker": "elder", "text": "สบายดีจ้า"},
        ],
        "client": {
            "duration_sec": 170,
            "stt_seconds": 30,
            "first_ms": [1500, 2500],
            "full_ms": [2500, 3500],
            "errors": {"mic": 2},
            "answer_ms": 640,
            "stt": {"transcribe": 4},
        },
    }
    assert c.post("/v1/demo/calls", json=body, headers=H).status_code == 200
    r = c.get("/v1/osm/test-report?days=7", headers=login(c))
    assert r.status_code == 200
    data = r.json()
    test_rows = [x for x in data["rows"] if x["source"] == "test"]
    assert len(test_rows) == 1 and test_rows[0]["first_ms_avg"] == 2000
    assert test_rows[0]["answer_ms"] == 640 and data["summary"]["answer_ms_avg"] == 640
    assert test_rows[0]["errors"] == {"mic": 2} and test_rows[0]["cost_thb"] is not None
    s = data["summary"]
    assert s["test_calls"] == 1 and s["errors"]["mic"] == 2 and s["first_ms_avg"] == 2000
    # numbers only: no summary/transcript/2Q text in the export
    assert not any(k in test_rows[0] for k in ("summary", "transcript", "two_q", "risk_reasons"))
    # 4 Dec: why the call got its colour, and how much of it was misheard
    assert test_rows[0]["status"] == "green" and test_rows[0]["color_reasons"]
    assert test_rows[0]["unclear_pct"] == 0 and s["misheard_calls"] >= 0
    assert sum(s["colors"].values()) == s["calls"]
    # 5 Dec: the speech-to-text engine per call; seed calls were never measured
    assert test_rows[0]["stt_transcribe"] == 4 and test_rows[0]["stt_webspeech"] is None
    assert s["stt_calls"]["transcribe"] == 1 and s["stt_calls"]["webspeech"] == 0
    assert s["stt_calls"]["unknown"] == s["calls"] - 1
    assert c.get("/v1/osm/test-report", headers=H).status_code == 401  # needs a session


def test_wrong_link_codes_are_limited_per_line_user(env: dict[str, Any]) -> None:
    """Code review S4: 6 digits must not be guessable. 5 wrong codes, then a 15-minute wait
    (even for a right code); another LINE user is not affected; a right code clears the count."""
    repo, client = env["repo"], env["client"]
    code = repo.list_guardians("eld_somsri")[0].line_link_code
    for n in range(5):
        hook(client, text_event("Uguess", f"LTH-00000{n}"))
    hook(client, text_event("Uguess", code))
    assert repo.list_guardians("eld_somsri")[0].line_user_id is None
    replies = [s["reply"]["messages"][0]["text"] for s in env["line"].sent if "reply" in s]
    assert "รอ 15 นาที" in replies[-1]
    hook(client, text_event("Uother", "LTH-000009"))
    hook(client, text_event("Uother", code))  # 1 wrong, then right: linked
    assert repo.list_guardians("eld_somsri")[0].line_user_id == "Uother"
    assert env["deps"].link_limiter.allow("link|Uother")  # cleared on success


def test_demo_voice_switch_only_for_demo_elders(env: dict[str, Any]) -> None:
    """/demo voice picker: a preset key, only the demo อสม.'s elders, other settings kept."""
    from app.domain.assistant_settings import AssistantSettings
    from app.repo.osm_accounts import create_in_repo

    c, repo, deps = env["client"], env["repo"], env["deps"]
    deps.settings.tts_voice_presets = json.dumps(
        {"female": {"label": "เสียงผู้หญิง", "voice_id": "v_erin", "gender": "female"}}
    )
    repo.put_assistant_settings("eld_somsri", AssistantSettings(address_as="แม่ใหญ่"))
    got = c.get("/v1/demo/voices", headers=H).json()
    assert [v["key"] for v in got["voices"]] == ["default", "female"]
    assert got["current"]["eld_somsri"] == "default"

    r = c.post("/v1/demo/voice", json={"elder_id": "eld_somsri", "voice": "female"}, headers=H)
    assert r.status_code == 200
    saved = repo.get_assistant_settings("eld_somsri")
    assert saved is not None and saved.voice == "female" and saved.address_as == "แม่ใหญ่"
    assert c.get("/v1/demo/voices", headers=H).json()["current"]["eld_somsri"] == "female"

    bad = c.post("/v1/demo/voice", json={"elder_id": "eld_somsri", "voice": "clone"}, headers=H)
    assert bad.status_code == 422

    # a real อสม.'s elder is never changed from /demo
    tester = create_in_repo(repo, "ผู้ทดสอบ 2", "0990000002", "ต.ทดสอบ", "tester-password-2")
    demo_elder = repo.get_elder("eld_somsri")
    assert demo_elder is not None
    mine = demo_elder.model_copy(update={"id": "eld_tester2a", "osm_id": tester.id})
    g = Guardian(
        id="gdn_tester2a",
        elder_id=mine.id,
        name="ลูกหลานทดสอบ",
        phone="0800000098",
        relation="ลูกสาว",
        created_at=datetime.now(UTC),
    )
    repo.create_registration(mine, g)
    body = {"elder_id": "eld_tester2a", "voice": "female"}
    other = c.post("/v1/demo/voice", json=body, headers=H)
    assert other.status_code == 404 and repo.get_assistant_settings("eld_tester2a") is None
    assert "eld_tester2a" not in c.get("/v1/demo/voices", headers=H).json()["current"]
    assert c.get("/v1/demo/voices").status_code == 401
