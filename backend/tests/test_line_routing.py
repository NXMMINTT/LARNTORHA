# ruff: noqa: F811 - pytest fixtures imported from test_api
"""Who gets which LINE card (1 Dec, privacy): two elders, each with their own guardian, one of
them under another อสม. Every card type must reach exactly the right people, and nobody else.
Found in production: with no guardian LINE linked, every demo elder's family card went to the
presenter's LINE (LINE_TO_USER_IDS fallback). That fallback is gone."""

from typing import Any

from app.domain.models import Osm
from app.repo.seed import OSM_ID
from tests.test_api import (  # noqa: F401 - fixtures
    H,
    env,
    hook,
    link_guardian,
    login,
    post_call,
    postback,
    put_elder,
    repo,
)

A, B = "eld_somsri", "eld_thongdee"
OTHER_OSM = "osm_other0000000000000"


def setup(env: dict[str, Any], b_other_osm: bool = False) -> None:
    r = env["repo"]
    link_guardian(r, A, "Ufam_A")
    link_guardian(r, B, "Ufam_B")
    o = r.get_osm(OSM_ID)
    o.line_user_id = "Uosm_demo"
    r.put_osm(o)
    if b_other_osm:
        other = o.model_copy(
            update={
                "id": OTHER_OSM,
                "phone": "0899999999",
                "line_user_id": "Uosm_other",
                "referral_code": "OTHER1",
                "line_link_code": None,
            }
        )
        r.put_osm(Osm.model_validate(other.model_dump()))
        e = r.get_elder(B)
        put_elder(r, e.model_copy(update={"osm_id": OTHER_OSM}))
    env["deps"].settings.line_to_user_ids = "Upresenter"  # must never receive anyone's card


def sent_to(env: dict[str, Any]) -> list[str]:
    out = [to for to, _ in env["line"].pushes]
    env["line"].pushes.clear()
    return out


def test_after_call_cards_reach_only_that_elders_family_and_osm(env: dict[str, Any]) -> None:
    setup(env, b_other_osm=True)
    c = env["client"]
    post_call(c, call_id="call-A-green", elder_id=A)
    assert sent_to(env) == ["Ufam_A"]
    post_call(c, call_id="call-B-green", elder_id=B)
    # B has an open 9Q task in the seed (yellow): his own อสม. is told too, nobody of A's
    got = sent_to(env)
    assert "Ufam_B" in got and set(got) <= {"Ufam_B", "Uosm_other"}
    post_call(c, call_id="call-A-red", elder_id=A, say="เจ็บหน้าอกมาก")
    assert sorted(sent_to(env)) == ["Ufam_A", "Uosm_demo"]
    post_call(c, call_id="call-B-red", elder_id=B, say="เจ็บหน้าอกมาก")
    assert sorted(sent_to(env)) == ["Ufam_B", "Uosm_other"]


def test_unreachable_card_reaches_only_that_elder(env: dict[str, Any]) -> None:
    setup(env)
    c = env["client"]
    post_call(c, call_id="call-B-na1", elder_id=B, outcome="no_answer")
    post_call(c, call_id="call-B-na2", elder_id=B, outcome="no_answer")
    got = sent_to(env)
    assert got and set(got) <= {"Ufam_B", "Uosm_demo"} and "Ufam_A" not in got


def test_red_alert_during_the_call_reaches_only_that_elder(env: dict[str, Any]) -> None:
    setup(env, b_other_osm=True)
    r = env["client"].post(
        "/v1/demo/live/turn",
        headers=H,
        json={
            "elder_id": B,
            "role": "ai",
            "call_id": "call_live_B_0001",
            "history": [
                {"speaker": "ai", "text": "สวัสดีครับ ผมน้องหลาน ผู้ช่วย AI ครับ"},
                {"speaker": "elder", "text": "เจ็บหน้าอกมาก หายใจไม่ออก"},
            ],
        },
    )
    assert r.status_code == 200
    assert sorted(sent_to(env)) == ["Ufam_B", "Uosm_other"]


def test_no_linked_guardian_means_no_family_card_not_the_presenter(env: dict[str, Any]) -> None:
    env["deps"].settings.line_to_user_ids = "Upresenter"
    post_call(env["client"], call_id="call-nobody", elder_id=A, say="เจ็บหน้าอกมาก")
    assert "Upresenter" not in sent_to(env)


def test_withdrawn_family_consent_stops_family_cards(env: dict[str, Any]) -> None:
    setup(env)
    e = env["repo"].get_elder(A)
    put_elder(
        env["repo"],
        e.model_copy(update={"consents": e.consents.model_copy(update={"family_summary": False})}),
    )
    post_call(env["client"], call_id="call-A-noconsent", elder_id=A, say="เจ็บหน้าอกมาก")
    assert "Ufam_A" not in sent_to(env)


def test_family_request_to_osm_goes_to_that_elders_osm_only(env: dict[str, Any]) -> None:
    setup(env, b_other_osm=True)
    post_call(env["client"], call_id="call-B-yellow", elder_id=B, say="ช่วงนี้เหงามาก")
    sent_to(env)
    # another family's LINE cannot ask on B's behalf
    hook(env["client"], postback("Ufam_A", "notify_osm", elder=B, call="call-B-yellow"))
    assert sent_to(env) == []
    hook(env["client"], postback("Ufam_B", "notify_osm", elder=B, call="call-B-yellow"))
    assert sent_to(env) == ["Uosm_other"]


def test_ring_goes_to_the_elders_own_line_only(env: dict[str, Any]) -> None:
    setup(env)
    r = env["repo"]
    env["deps"].settings.liff_id = "123-abc"
    code = env["client"].post(f"/v1/osm/elders/{B}/line-link-code", headers=login(env["client"]))
    r.link_elder_line(
        code.json()["code"],
        "Uelder_B",
        __import__("datetime").datetime.now(__import__("datetime").UTC),
    )
    sent_to(env)
    assert (
        env["client"].post(f"/v1/osm/elders/{B}/ring", headers=login(env["client"])).status_code
        == 200
    )
    assert sent_to(env) == ["Uelder_B"]
    # A has no elder LINE: nothing is sent to anyone else
    assert (
        env["client"].post(f"/v1/osm/elders/{A}/ring", headers=login(env["client"])).status_code
        == 409
    )
    assert sent_to(env) == []
