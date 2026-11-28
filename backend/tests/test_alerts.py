"""Red alert DURING a call (§00.2, §00.7 phase 2 "done when"): say "เจ็บหน้าอก" mid-call and the
red card reaches the family's LINE before hang-up; nobody acknowledging in 5 minutes = รพ.สต."""

import json
from datetime import UTC, datetime, timedelta
from typing import Any

from app.services.alerts import ESCALATE_AFTER, is_escalated
from tests.test_api import BANNED, H, env, hook, link_guardian, link_osm, login, postback, repo  # noqa: F401

CALL = "call_alert0123456789"


def turn(c: Any, text: str, call_id: str = CALL) -> Any:
    history = [
        {"speaker": "ai", "text": "สวัสดีครับ ผมน้องหลาน ผู้ช่วย AI ครับ"},
        {"speaker": "elder", "text": text},
    ]
    return c.post(
        "/v1/demo/live/turn",
        json={"elder_id": "eld_somsri", "role": "ai", "history": history, "call_id": call_id},
        headers=H,
    )


def test_red_line_sends_the_red_card_before_hang_up_once(env: dict[str, Any]) -> None:  # noqa: F811
    c, repo_, line = env["client"], env["repo"], env["line"]
    link_guardian(repo_, "eld_somsri")
    link_osm(repo_)
    r = turn(c, "เมื่อกี้เจ็บหน้าอกมากเลย")
    assert r.status_code == 200 and "1669" in r.json()["text"]
    sent = [(to, json.dumps(m, ensure_ascii=False)) for to, m in line.pushes]
    assert {to for to, _ in sent} == {"Ufamily", "Uosm"}  # family and อสม., before any hang-up
    family = next(d for to, d in sent if to == "Ufamily")
    assert "1669" in family and "เจ็บหน้าอกมากเลย" not in family  # never the elder's words
    assert not any(w in family for w in BANNED)
    turn(c, "ยังเจ็บหน้าอกอยู่เลย")  # another red line in the same call: no second card
    assert len(line.pushes) == 2
    assert repo_.list_calls("eld_somsri", 1)[0].id != f"demo_{CALL}"  # the call is not saved yet


def test_ack_during_the_call_and_escalation_after_5_minutes(env: dict[str, Any]) -> None:  # noqa: F811
    c, repo_ = env["client"], env["repo"]
    link_guardian(repo_, "eld_somsri")
    turn(c, "หายใจไม่ออก", "call_alert_a1234567")
    turn(c, "ล้มหัวฟาด ลุกไม่ได้", "call_alert_b1234567")
    hook(c, postback("Ufamily", "ack", "eld_somsri", "demo_call_alert_a1234567"))
    a = repo_.get_alert("eld_somsri", "demo_call_alert_a1234567")
    b = repo_.get_alert("eld_somsri", "demo_call_alert_b1234567")
    assert a and a.acknowledged_at and b and b.acknowledged_at is None
    later = datetime.now(UTC) + ESCALATE_AFTER + timedelta(seconds=1)
    assert not is_escalated(a, later) and is_escalated(b, later)
    b.at -= ESCALATE_AFTER + timedelta(seconds=1)  # as if 5 minutes have passed
    repo_.put_alert(b)
    alerts = c.get("/v1/osm/dashboard", headers=login(c)).json()["alerts"]
    states = {x["reason"]: x["state"] for x in alerts}
    assert states == {"หายใจไม่ออก": "acknowledged", "ล้มศีรษะกระแทก/ลุกไม่ได้": "escalated"}


def test_a_stranger_cannot_acknowledge(env: dict[str, Any]) -> None:  # noqa: F811
    c, repo_ = env["client"], env["repo"]
    link_guardian(repo_, "eld_somsri")
    turn(c, "เจ็บหน้าอก", "call_alert_c1234567")
    hook(c, postback("Ustranger", "ack", "eld_somsri", "demo_call_alert_c1234567"))
    a = repo_.get_alert("eld_somsri", "demo_call_alert_c1234567")
    assert a and a.acknowledged_at is None


def test_no_alert_for_safe_or_negated_lines(env: dict[str, Any]) -> None:  # noqa: F811
    c, line = env["client"], env["line"]
    link_guardian(env["repo"], "eld_somsri")
    turn(c, "ไม่ได้เจ็บหน้าอกแล้วจ้า", "call_alert_d1234567")
    turn(c, "สบายดีจ้า ไปวัดมา", "call_alert_e1234567")
    assert line.pushes == []
