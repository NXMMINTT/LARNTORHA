"""The call in LINE for the elder (§00.1): LTE code links the elder's LINE, "น้องหลานโทรมา" push,
LIFF login with the ID token, then the same call pipeline as /call."""

import json
from datetime import UTC, datetime
from typing import Any

import pytest

from app.auth import issue_family_session, issue_session
from tests.test_api import (  # noqa: F401 - fixtures
    SECRET,
    H,
    RecordingLine,
    env,
    hook,
    link_guardian,
    login,
    put_elder,
    repo,
    text_event,
)


class ElderLine(RecordingLine):
    def verify_id_token(self, id_token: str, channel_id: str) -> str | None:
        return {"tok-elder": "Uelder", "tok-stranger": "Ustranger"}.get(id_token)


@pytest.fixture
def el(env: dict[str, Any]) -> dict[str, Any]:  # noqa: F811
    env["deps"].line = line = ElderLine()
    env["deps"].settings.liff_id = "123-abc"
    env["line"] = line
    return env


def link(c: Any, osm: dict[str, str], elder_id: str = "eld_somsri") -> str:
    r = c.post(f"/v1/osm/elders/{elder_id}/line-link-code", headers=osm)
    assert r.status_code == 200, r.text
    code = str(r.json()["code"])
    assert code.startswith("LTE-")
    assert hook(c, text_event("Uelder", f"รหัส {code.lower()}")).status_code == 200
    return code


def elder_login(c: Any, token: str = "tok-elder") -> Any:  # noqa: S107 - fake token
    return c.post("/v1/elder/login", json={"id_token": token}, headers=H)


def test_link_ring_login_and_call(el: dict[str, Any]) -> None:
    c, line = el["client"], el["line"]
    osm = login(c)
    assert elder_login(c).status_code == 403  # not linked yet
    assert c.post("/v1/osm/elders/eld_somsri/ring", headers=osm).status_code == 409
    code = link(c, osm)
    assert c.get("/v1/osm/elders/eld_somsri/line", headers=osm).json()["linked"]
    # one use only
    other = el["repo"].link_elder_line(code, "Uother", datetime.now(UTC))
    assert other is None

    assert c.post("/v1/osm/elders/eld_somsri/ring", headers=osm).status_code == 200
    to, msgs = line.pushes[-1]
    assert to == "Uelder"
    assert "liff.line.me/123-abc/call" in str(msgs) and "AI" in str(msgs)

    assert elder_login(c, "bad").status_code == 401
    assert elder_login(c, "tok-stranger").status_code == 403
    r = elder_login(c)
    assert r.status_code == 200 and r.json()["name"]
    auth = {**H, "Authorization": f"Bearer {r.json()['session']}"}
    assert c.get("/v1/elder/me", headers=auth).json()["id"] == "eld_somsri"
    # the call page is open and ringing: warm-up gives the fixed intro (it says AI)
    warm = c.post("/v1/elder/live/warm", json={"call_id": "callabc123"}, headers=auth)
    assert warm.status_code == 200 and "ผู้ช่วย AI" in warm.json()["intro"]
    assert (
        c.post("/v1/elder/live/warm", json={"call_id": "callabc123"}, headers=H).status_code == 401
    )

    turn = c.post(
        "/v1/elder/live/turn", json={"call_id": "callabc123", "history": []}, headers=auth
    )
    assert turn.status_code == 200 and turn.json()["text"]
    hist = [
        {"speaker": "ai", "text": turn.json()["text"]},
        {"speaker": "elder", "text": "สบายดีจ้า วันนี้รดน้ำผัก"},
    ]
    done = c.post(
        "/v1/elder/calls", json={"call_id": "callabc123", "transcript": hist}, headers=auth
    )
    assert done.status_code == 200, done.text
    assert el["repo"].get_call("eld_somsri", "demo_callabc123") is not None
    again = c.post(
        "/v1/elder/calls", json={"call_id": "callabc123", "transcript": hist}, headers=auth
    )
    assert again.status_code == 409  # "send again" never sends a second card


def test_elder_session_is_its_own(el: dict[str, Any]) -> None:
    c = el["client"]
    osm_token, _ = issue_session("osm_x", SECRET)
    fam_token, _ = issue_family_session("Ufamily", SECRET)
    for t in (osm_token, fam_token, "garbage"):
        assert (
            c.get("/v1/elder/me", headers={**H, "Authorization": f"Bearer {t}"}).status_code == 401
        )
    link(c, login(c))
    session = elder_login(c).json()["session"]
    bearer = {**H, "Authorization": f"Bearer {session}"}
    assert c.get("/v1/osm/me", headers=bearer).status_code == 401
    assert c.get("/v1/family/dashboard", headers=bearer).status_code == 401
    assert c.get("/v1/elder/me", headers={"Authorization": f"Bearer {session}"}).status_code == 401


def test_elder_without_consent_cannot_call(el: dict[str, Any]) -> None:
    c, repo_ = el["client"], el["repo"]
    link(c, login(c))
    session = elder_login(c).json()["session"]
    e = repo_.get_elder("eld_somsri")
    e.consents.record_conversation = False
    put_elder(repo_, e)
    assert elder_login(c).status_code == 403
    assert (
        c.get("/v1/elder/me", headers={**H, "Authorization": f"Bearer {session}"}).status_code
        == 401
    )


def test_osm_cannot_link_someone_elses_elder(el: dict[str, Any]) -> None:
    c, repo_ = el["client"], el["repo"]
    e = repo_.get_elder("eld_somsri")
    put_elder(repo_, e.model_copy(update={"osm_id": "osm_other"}))
    osm = login(c)
    assert c.post("/v1/osm/elders/eld_somsri/line-link-code", headers=osm).status_code == 404
    assert c.post("/v1/osm/elders/eld_somsri/ring", headers=osm).status_code == 404


def test_wrong_elder_code_is_refused(el: dict[str, Any]) -> None:
    c = el["client"]
    assert hook(c, text_event("Uelder", "LTE-000000")).status_code == 200
    assert elder_login(c).status_code == 403


def test_barge_in_words_reach_the_rules_1669_and_red_card(el: dict[str, Any]) -> None:
    """Code review E7: the elder talks over น้องหลาน. The page now transcribes the held audio, so
    the history ends with น้องหลาน's sentence cut short and the elder's words; they must get the
    1669 line first and the red card at once, during the call."""
    c, r_, line = el["client"], el["repo"], el["line"]
    osm = login(c)
    link(c, osm)
    link_guardian(r_, "eld_somsri")
    auth = {**H, "Authorization": f"Bearer {elder_login(c).json()['session']}"}
    cut = "วันนี้ยายทำอะไรมาบ้างครับ เมื่อวานยายเล่าว่า"  # cut by the barge-in
    hist = [{"speaker": "ai", "text": cut}, {"speaker": "elder", "text": "เจ็บหน้าอกมากเลยลูก"}]
    pushes = len(line.pushes)
    r = c.post(
        "/v1/elder/live/turn/stream",
        json={"call_id": "callbarge01", "history": hist},
        headers=auth,
    )
    assert r.status_code == 200, r.text
    events = [json.loads(x) for x in r.text.splitlines() if x.strip()]
    said = [e["text"] for e in events if e["type"] == "sentence"]
    assert said and "1669" in said[0]
    assert events[-1]["turn"]["urgent"]
    assert r_.get_alert("eld_somsri", "demo_callbarge01") is not None
    red = [m for _, m in line.pushes[pushes:] if "1669" in str(m)]
    assert red, "the red card goes out during the call"
