"""Consent (1) withdrawn (Mymint approved 3 Dec): calls stop, every store of the conversation is
emptied, only "when and by whom" stays, and the family and the อสม. are told on LINE."""

import json
from datetime import UTC, datetime, timedelta
from typing import Any

from app.ai.memory import ElderMemoryStore
from app.ai.memory_notes import LocalPolicy, RollingNotes
from app.domain.models import TranscriptTurn
from tests.test_api import H, env, fam, fam_login, link_osm, login, repo  # noqa: F401
from tests.test_memory import MEM, StubMemory
from tests.test_memory_notes import FakeAgentCore

EID = "eld_samlee"


def _fill(deps: Any) -> tuple[StubMemory, FakeAgentCore]:
    """Something in every store: AgentCore records + events, a rolling note, a kept transcript,
    the family's question, and quotes inside a saved call."""
    stub = StubMemory()
    stub.add_record(EID, "facts", "r1", "ปลูกผักบุ้งหลังบ้าน")
    stub.create_event(actorId=EID, sessionId="call-1", payload=[])
    deps.memory = ElderMemoryStore(stub, MEM)
    provider = FakeAgentCore()
    deps.rolling = RollingNotes(provider, "test", LocalPolicy())
    assert deps.rolling.save(EID, "call-1", datetime.now(UTC) - timedelta(minutes=5), "gardening")
    repo_ = deps.repo
    repo_.put_transcript(EID, "c-1", [TranscriptTurn(speaker="elder", text="สบายดี")], 9_999_999_999)
    assert repo_.put_family_question(EID, "2026-12-03", "กินข้าวหรือยัง", "g1")
    call = repo_.list_calls(EID, 1)[0]
    assert call.analysis is not None
    call.analysis.evidence = ["ยายเล่าว่าปลูกผัก"]
    call.analysis.family_answer = "กินแล้ว"
    repo_.put_call(call)
    return stub, provider


def _assert_erased(deps: Any, stub: StubMemory, provider: FakeAgentCore) -> None:
    repo_ = deps.repo
    assert stub.records.get(f"/elders/{EID}/facts/", []) == []
    assert not any(evs for (actor, _), evs in stub.events.items() if actor == EID)
    assert provider.items == {}
    assert repo_.get_transcript(EID, "c-1") is None
    assert repo_.get_family_question(EID, "2026-12-03") is None
    for c in repo_.list_calls(EID, 100):
        if c.analysis:
            assert c.analysis.evidence == [] and c.analysis.family_answer is None
            assert c.analysis.summary_osm  # the อสม.'s care record stays


def test_guardian_withdraws_everything_goes_and_calls_stop(fam: dict[str, Any]) -> None:  # noqa: F811
    c, deps = fam["client"], fam["deps"]
    line = deps.line  # the fam fixture swaps in a LiffLine
    link_osm(deps.repo)
    stub, provider = _fill(deps)
    auth = {**H, "Authorization": f"Bearer {fam_login(c, 'tok-family').json()['session']}"}
    url = f"/v1/family/elders/{EID}/withdraw-consent"
    assert c.post(url, json={}, headers=auth).status_code == 422  # must confirm
    assert (
        c.post(url.replace(EID, "eld_somsri"), json={"confirm": True}, headers=auth).status_code
        == 404
    )
    before = len(line.pushes)
    r = c.post(url, json={"confirm": True}, headers=auth)
    assert r.status_code == 200, r.text
    assert r.json()["ok"] and not r.json()["erased"]["failed"]
    _assert_erased(deps, stub, provider)
    elder = deps.repo.get_elder(EID)
    assert elder and not elder.consents.record_conversation
    assert elder.consents.record_withdrawn_at and elder.consents.record_withdrawn_by.startswith(
        "guardian:"
    )
    # LINE: the family and the อสม., once each, no health data
    sent = line.pushes[before:]
    assert {to for to, _ in sent} == {"Ufamily", "Uosm"}
    assert all("ถอนความยินยอม" in json.dumps(m, ensure_ascii=False) for _, m in sent)
    # calls stop: ringing, the call page, a call sent in
    osm = login(c)
    assert c.post(f"/v1/osm/elders/{EID}/ring", headers=osm).status_code == 404
    res = c.post(
        "/v1/demo/calls",
        json={"elder_id": EID, "transcript": [{"speaker": "elder", "text": "สบายดี"}]},
        headers=H,
    )
    assert res.status_code == 403
    # again: deletes again, no second message
    assert c.post(url, json={"confirm": True}, headers=auth).status_code == 200
    assert len(line.pushes) == before + 2
    s = c.get(f"/v1/family/settings/{EID}", headers=auth).json()["consent"]
    assert s["record"] is False and s["withdrawn_by"] == "guardian" and s["withdrawn_at"]


def test_osm_withdraws_only_for_own_elder(fam: dict[str, Any]) -> None:  # noqa: F811
    c, deps = fam["client"], fam["deps"]
    stub, provider = _fill(deps)
    osm = login(c)
    url = f"/v1/osm/elders/{EID}/withdraw-consent"
    assert c.post(url, json={"confirm": True}, headers=H).status_code == 401  # no session
    r = c.post(url, json={"confirm": True}, headers=osm)
    assert r.status_code == 200, r.text
    _assert_erased(deps, stub, provider)
    elder = deps.repo.get_elder(EID)
    assert (
        elder
        and elder.consents.record_withdrawn_by
        and elder.consents.record_withdrawn_by.startswith("osm:")
    )
    assert (
        c.post(
            "/v1/osm/elders/eld_nobody/withdraw-consent", json={"confirm": True}, headers=osm
        ).status_code
        == 404
    )


def test_a_failed_store_is_reported_not_hidden(fam: dict[str, Any]) -> None:  # noqa: F811
    c, deps = fam["client"], fam["deps"]
    _, provider = _fill(deps)
    provider.fail_delete = True
    r = c.post(f"/v1/osm/elders/{EID}/withdraw-consent", json={"confirm": True}, headers=login(c))
    assert r.status_code == 200
    assert r.json()["ok"] is False and r.json()["erased"]["failed"] == ["rolling_notes"]
