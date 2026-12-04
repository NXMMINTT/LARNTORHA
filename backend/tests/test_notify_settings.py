# ruff: noqa: F811 - pytest fixtures imported from test_api
"""LINE menu "ตั้งค่าการแจ้งเตือน" (5 Dec): a guardian may turn off the green "ปกติ" card for
their own LINE account. Red, follow-up and unreachable cards always go out."""

import json
from typing import Any

from app.services.calls import guardian_lines
from tests.test_api import (  # noqa: F401 - fixtures
    BANNED,
    H,
    env,
    fam,
    fam_login,
    hook,
    last_reply,
    link_guardian,
    menu_tap,
    post_call,
    repo,
)


def _green_off(repo: Any, elder_id: str) -> None:
    g = repo.list_guardians(elder_id)[0]
    g.notify_green = False
    repo.put_guardian(g)


def test_green_card_skipped_when_turned_off(env: dict[str, Any]) -> None:
    link_guardian(env["repo"], "eld_somsri")
    _green_off(env["repo"], "eld_somsri")
    r = post_call(env["client"])
    j = r.json()
    assert (r.status_code, j["status"], j["notified"]) == (201, "green", 0)
    assert env["line"].pushes == []
    # nobody to tell is not a failed push: the call is not left waiting to resend cards
    call = env["repo"].list_calls("eld_somsri", 1)[0]
    assert call.cards_pending is False


def test_red_card_still_sent_when_green_is_off(env: dict[str, Any]) -> None:
    link_guardian(env["repo"], "eld_somsri")
    _green_off(env["repo"], "eld_somsri")
    j = post_call(env["client"], say="เมื่อเช้าเจ็บหน้าอกมาก").json()
    assert j["status"] == "red"
    assert "Ufamily" in [to for to, _ in env["line"].pushes]


def test_only_green_is_filtered(env: dict[str, Any]) -> None:
    repo = env["repo"]
    link_guardian(repo, "eld_somsri")
    _green_off(repo, "eld_somsri")
    elder = repo.get_elder("eld_somsri")
    assert guardian_lines(repo, elder, "green") == []
    for kind in (None, "red", "followup", "unreachable"):
        assert guardian_lines(repo, elder, kind) == ["Ufamily"], kind


def test_family_sets_own_notifications(fam: dict[str, Any]) -> None:
    c, repo = fam["client"], fam["repo"]
    auth = {**H, "Authorization": f"Bearer {fam_login(c, 'tok-family').json()['session']}"}
    assert c.get("/v1/family/settings/eld_samlee", headers=auth).json()["notify_green"] is True
    r = c.put("/v1/family/notify/eld_samlee", json={"notify_green": False}, headers=auth)
    assert r.status_code == 200
    assert repo.list_guardians("eld_samlee")[0].notify_green is False
    assert c.get("/v1/family/settings/eld_samlee", headers=auth).json()["notify_green"] is False
    # another family's elder: not found, nothing changed
    r = c.put("/v1/family/notify/eld_somsri", json={"notify_green": False}, headers=auth)
    assert r.status_code == 404
    assert all(g.notify_green for g in repo.list_guardians("eld_somsri"))
    assert c.put("/v1/family/notify/eld_samlee", json={}, headers=auth).status_code == 422
    assert c.put("/v1/family/notify/eld_samlee", json={"notify_green": True}).status_code == 401


def test_menu_settings_opens_the_settings_page(env: dict[str, Any]) -> None:
    link_guardian(env["repo"], "eld_samlee")
    env["deps"].settings.liff_id = "1234567890-abcdefgh"
    hook(env["client"], menu_tap("Ufamily", "settings"))
    msg = last_reply(env)[0]
    assert msg["type"] == "template"
    assert len(msg["template"]["text"]) <= 160  # LINE buttons limit
    assert (
        msg["template"]["actions"][0]["uri"] == "https://liff.line.me/1234567890-abcdefgh/settings"
    )
    assert not any(w in json.dumps(msg, ensure_ascii=False) for w in BANNED)

    env["deps"].settings.liff_id = ""
    hook(env["client"], menu_tap("Ufamily", "settings"))
    assert "ส่งเสมอ" in last_reply(env)[0]["text"]
