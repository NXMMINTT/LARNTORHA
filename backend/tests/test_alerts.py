"""Red alert DURING a call (§00.2, §00.7 phase 2 "done when"): say "เจ็บหน้าอก" mid-call and the
red card reaches the family's LINE before hang-up; nobody acknowledging in 5 minutes = รพ.สต."""

import json
from datetime import UTC, datetime, timedelta
from typing import Any

from app.services.alerts import ESCALATE_AFTER, is_escalated
from tests.test_api import (  # noqa: F401
    BANNED,
    H,
    RecordingLine,
    env,
    hook,
    link_guardian,
    link_osm,
    login,
    postback,
    repo,
)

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


def test_failed_red_card_is_sent_on_the_next_red_line(env: dict[str, Any]) -> None:  # noqa: F811
    """Code review R2: if no push went through, the next red line of the call tries again."""
    c, repo_ = env["client"], env["repo"]
    link_guardian(repo_, "eld_somsri")
    env["deps"].line = RecordingLine(fail=True)
    turn(c, "เจ็บหน้าอกมาก", "call_alert_f1234567")
    a = repo_.get_alert("eld_somsri", "demo_call_alert_f1234567")
    assert a and not a.notified
    env["deps"].line = line = RecordingLine()
    turn(c, "ยังเจ็บหน้าอกอยู่", "call_alert_f1234567")
    assert [to for to, _ in line.pushes] == ["Ufamily"]
    a = repo_.get_alert("eld_somsri", "demo_call_alert_f1234567")
    assert a and a.notified
    turn(c, "เจ็บหน้าอกอีกแล้ว", "call_alert_f1234567")
    assert len(line.pushes) == 1


def test_self_harm_after_another_red_word_sends_its_own_card(env: dict[str, Any]) -> None:  # noqa: F811
    """Code review E15: self-harm talk later in the call is not swallowed by the first alert."""
    c, repo_, line = env["client"], env["repo"], env["line"]
    link_guardian(repo_, "eld_somsri")
    turn(c, "เจ็บหน้าอก", "call_alert_g1234567")
    r = turn(c, "อยากตายแล้ว", "call_alert_g1234567")
    assert "1323" in r.json()["text"]
    assert len(line.pushes) == 2
    a = repo_.get_alert("eld_somsri", "demo_call_alert_g1234567")
    assert a and a.self_harm
    turn(c, "อยากตาย", "call_alert_g1234567")
    assert len(line.pushes) == 2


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


def test_one_red_card_per_kind_and_the_after_call_card_names_them_all(env: dict[str, Any]) -> None:  # noqa: F811
    """Code review R7: the first card at once; the same kind again sends nothing; another kind
    (chest, breathing, self-harm) one card each; the card after hang-up lists every kind."""
    c, repo_, line = env["client"], env["repo"], env["line"]
    link_guardian(repo_, "eld_somsri")
    cid = "call_alert_r7123456"
    turn(c, "เจ็บหน้าอก", cid)
    assert len(line.pushes) == 1
    turn(c, "ยังเจ็บหน้าอกอยู่", cid)  # same kind
    assert len(line.pushes) == 1
    turn(c, "หายใจไม่ออกด้วย", cid)  # new kind: its own card
    assert len(line.pushes) == 2
    turn(c, "หายใจไม่ค่อยออกเลย หายใจไม่ออก", cid)
    assert len(line.pushes) == 2
    r = turn(c, "อยากตาย", cid)  # self-harm: its own card with 1323
    assert "1323" in r.json()["text"] and len(line.pushes) == 3
    assert "1323" in json.dumps(line.pushes[-1][1], ensure_ascii=False)
    a = repo_.get_alert("eld_somsri", f"demo_{cid}")
    assert a and a.sent == ["เจ็บหน้าอก", "หายใจไม่ออก", "พูดถึงการทำร้ายตัวเอง"] and a.self_harm

    # Hang-up: the after-call card names all kinds (a call without self-harm, so the card is
    # not the generic self-harm wording).
    transcript = [
        {"speaker": "ai", "text": "สวัสดีครับ ผมน้องหลาน ผู้ช่วย AI ครับ"},
        {"speaker": "elder", "text": "เจ็บหน้าอก"},
        {"speaker": "ai", "text": "อาการแบบนี้ แนะนำให้โทร 1669 ทันทีนะครับ"},
        {"speaker": "elder", "text": "หายใจไม่ออกด้วย"},
    ]
    before = len(line.pushes)
    res = c.post(
        "/v1/demo/calls",
        json={"elder_id": "eld_somsri", "call_id": "call_alert_r7999999", "transcript": transcript},
        headers=H,
    )
    assert res.status_code == 200, res.text
    card = json.dumps([m for to, m in line.pushes[before:] if to == "Ufamily"], ensure_ascii=False)
    assert "เรื่องที่พบระหว่างสาย: เจ็บหน้าอก · หายใจไม่ออก" in card
    assert not any(w in card for w in BANNED)


def test_urgent_count_counts_people_with_red_cards_not_cards(env: dict[str, Any]) -> None:  # noqa: F811
    """5 Dec: the overview's "เร่งด่วน" = red now OR a red card in the last 24 h, one per person
    (two cards for the same elder count once); `red` stays the status count."""
    c, repo_ = env["client"], env["repo"]
    link_guardian(repo_, "eld_somsri")
    link_osm(repo_)
    before = c.get("/v1/osm/dashboard", headers=login(c)).json()["counts"]
    assert before["urgent"] == before["red"]
    turn(c, "หายใจไม่ออก", "call_alert_u1234567")
    turn(c, "ล้มหัวฟาด ลุกไม่ได้", "call_alert_u2234567")
    after = c.get("/v1/osm/dashboard", headers=login(c)).json()["counts"]
    assert after["red"] == before["red"]  # the call is not saved yet: no red status
    assert after["urgent"] == before["urgent"] + 1  # one person, two cards
