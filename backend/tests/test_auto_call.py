"""Calls by themselves at call_time (4 Dec): ring -> 15 min ring again -> "ติดต่อไม่ได้" card."""

from datetime import UTC, datetime, timedelta
from typing import Any

from app.domain.auto_call import AutoCall, is_on, next_step, today_state
from app.services import auto_call
from tests.test_api import CALLS, H, env, login, repo  # noqa: F401 - fixtures
from tests.test_elder_call import el, elder_login, link  # noqa: F401 - fixtures

# 09:00 Bangkok = 02:00 UTC, on a day the seed has no call yet (the seed is relative to now: on
# 5 Dec 2026 after 10:00 it had today's call, so the elder had "answered" and nothing rang)
NINE = datetime(2030, 1, 7, 2, 0, tzinfo=UTC)
TICK = {"Authorization": f"Bearer {CALLS}"}


def test_next_step_rules() -> None:
    s = today_state(None, NINE.date())
    assert next_step(s, "09:00", NINE - timedelta(minutes=5), False) == "wait"
    assert next_step(s, "09:00", NINE, False) == "ring"
    assert next_step(s, "09:00", NINE + timedelta(minutes=31), False) == "wait"  # too late today
    s.rings = [NINE]
    assert next_step(s, "09:00", NINE + timedelta(minutes=10), False) == "wait"
    assert next_step(s, "09:00", NINE + timedelta(minutes=15), False) == "ring_again"
    s.rings.append(NINE + timedelta(minutes=15))
    assert next_step(s, "09:00", NINE + timedelta(minutes=25), False) == "wait"
    assert next_step(s, "09:00", NINE + timedelta(minutes=30), False) == "give_up"
    assert next_step(s, "09:00", NINE + timedelta(minutes=30), True) == "wait"  # answered
    # a new day starts with no rings, the switch stays
    old = AutoCall(
        enabled=True,
        day=(NINE - timedelta(days=1)).date().isoformat(),
        rings=[NINE - timedelta(days=1)],
    )
    new = today_state(old, NINE.date())
    assert new.rings == [] and new.enabled is True


def test_default_is_off_for_the_demo_account_only() -> None:
    assert is_on(None, demo=False) and not is_on(None, demo=True)
    assert is_on(AutoCall(enabled=True), demo=True)
    assert not is_on(AutoCall(enabled=False), demo=False)


def test_tick_rings_rings_again_then_unreachable(el: dict[str, Any]) -> None:  # noqa: F811
    c, line, deps = el["client"], el["line"], el["deps"]
    from tests.test_api import link_guardian

    osm = login(c)
    link(c, osm)
    link_guardian(el["repo"], "eld_somsri")
    elder = deps.repo.get_elder("eld_somsri")
    deps.repo.update_elder_call_time("eld_somsri", "09:00")
    # the seed elders belong to the demo account: off until the อสม. turns it on
    assert c.get("/v1/osm/elders/eld_somsri/line", headers=osm).json()["auto_call"] is False
    before = len(line.pushes)
    assert auto_call.tick(deps, NINE)["rang"] == 0
    r = c.post("/v1/osm/elders/eld_somsri/auto-call", headers=osm, json={"enabled": True})
    assert r.status_code == 200
    assert c.get("/v1/osm/elders/eld_somsri/line", headers=osm).json()["auto_call"] is True

    assert auto_call.tick(deps, NINE)["rang"] == 1
    assert "liff.line.me/123-abc/call" in str(line.pushes[-1][1])
    assert auto_call.tick(deps, NINE + timedelta(minutes=5))["rang"] == 0  # no double ring
    assert auto_call.tick(deps, NINE + timedelta(minutes=15))["rang_again"] == 1
    assert len(line.pushes) - before == 2
    assert auto_call.tick(deps, NINE + timedelta(minutes=30))["gave_up"] == 1
    latest = deps.repo.list_calls(elder.id, 1)[0]
    assert latest.outcome == "no_answer"
    family = [m for to, m in line.pushes if to == "Ufamily"]
    assert family and "ติดต่อไม่ได้" in str(family[-1])  # the family's card
    assert auto_call.tick(deps, NINE + timedelta(minutes=35))["gave_up"] == 0


def test_answering_stops_the_rings_and_no_consent_is_skipped(el: dict[str, Any]) -> None:  # noqa: F811
    c, deps = el["client"], el["deps"]
    osm = login(c)
    link(c, osm)
    deps.repo.update_elder_call_time("eld_somsri", "09:00")
    c.post("/v1/osm/elders/eld_somsri/auto-call", headers=osm, json={"enabled": True})
    assert auto_call.tick(deps, NINE)["rang"] == 1
    auto_call.mark_answered(deps, "eld_somsri", NINE + timedelta(minutes=2))
    out = auto_call.tick(deps, NINE + timedelta(minutes=15))
    assert out["rang_again"] == 0 and out["gave_up"] == 0
    # consent (1) withdrawn: never rung
    elder = deps.repo.get_elder("eld_somsri")
    elder.consents.record_conversation = False
    deps.repo.update_elder_consents(elder)
    assert auto_call.tick(deps, NINE + timedelta(days=1))["rang"] == 0


def test_tick_endpoint_needs_the_calls_token(el: dict[str, Any]) -> None:  # noqa: F811
    c = el["client"]
    assert c.post("/v1/calls/auto/tick").status_code == 401
    r = c.post("/v1/calls/auto/tick", headers=TICK)
    assert r.status_code == 200 and r.json()["ok"] is True


def test_family_sets_the_time_and_switch(el: dict[str, Any]) -> None:  # noqa: F811
    from app.auth import issue_family_session
    from tests.test_api import SECRET, link_guardian

    c, deps = el["client"], el["deps"]
    link_guardian(el["repo"], "eld_somsri")
    token, _ = issue_family_session("Ufamily", SECRET)
    fam = {**H, "Authorization": f"Bearer {token}"}
    r = c.put(
        "/v1/family/call-time/eld_somsri",
        headers=fam,
        json={"call_time": "10:30", "auto_call": True},
    )
    assert r.status_code == 200, r.text
    assert deps.repo.get_elder("eld_somsri").call_time == "10:30"
    got = c.get("/v1/family/settings/eld_somsri", headers=fam).json()
    assert got["auto_call"] is True and got["call_time"] == "10:30"
    bad = c.put(
        "/v1/family/call-time/eld_somsri",
        headers=fam,
        json={"call_time": "03:00", "auto_call": True},
    )
    assert bad.status_code == 422


def test_a_healed_topic_is_not_asked_again() -> None:
    from app.services.calls import open_topics
    from tests import factories as f

    old = f.call(call_id="c1")
    old.analysis.topics = ["ปวดขา", "ปลูกผักบุ้ง"]
    new = f.call(call_id="c2")
    new.analysis.topics = ["ปวดขาหายแล้ว", "หลานมาเยี่ยม"]
    assert open_topics([new, old]) == ["หลานมาเยี่ยม", "ปลูกผักบุ้ง"]


def test_osm_notice_of_the_day(el: dict[str, Any]) -> None:  # noqa: F811
    from app.domain.family_question import check_question
    from app.domain.models import TranscriptTurn
    from app.domain.osm_notice import NOTICES, notice_text

    for _label, text, _ in NOTICES.values():  # the same filter as the family's question
        assert check_question(text)[0] is not None
    c = el["client"]
    osm = login(c)
    got = c.get("/v1/osm/notice", headers=osm).json()
    assert got["key"] is None and {x["key"] for x in got["choices"]} == set(NOTICES)
    assert c.put("/v1/osm/notice", headers=osm, json={"key": "free text"}).status_code == 422
    assert c.put("/v1/osm/notice", headers=osm, json={"key": "pm25"}).status_code == 200
    assert c.get("/v1/osm/notice", headers=osm).json()["key"] == "pm25"
    # said once: not sent to the agent again in this call
    assert notice_text("pm25", []) is not None
    said = [TranscriptTurn(speaker="ai", text="วันนี้ฝุ่นเยอะนะครับยาย อยู่ในบ้านดีกว่าครับ")]
    assert notice_text("pm25", said) is None
    assert c.put("/v1/osm/notice", headers=osm, json={"key": None}).status_code == 200
    assert c.get("/v1/osm/notice", headers=osm).json()["key"] is None
