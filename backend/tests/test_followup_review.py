from datetime import UTC, datetime, timedelta
from typing import Any

from app.auth import issue_session
from app.domain.models import PendingFollowUp
from app.repo.seed import OSM_ID
from tests.test_api import SECRET, H, env, login, post_call, put_elder, repo  # noqa: F401

ELDER = "eld_somsri"
BASE = f"/v1/osm/elders/{ELDER}"


def test_review_from_call_requires_confirmation_and_owner(env: dict[str, Any]) -> None:  # noqa: F811
    client, deps = env["client"], env["deps"]
    deps.settings.rolling_memory_enabled = True
    base_analyze = deps.analyzer.analyze

    def suggest(*args: Any) -> Any:
        result = base_analyze(*args)
        result.analysis.change_suggests_yellow = True
        return result

    deps.analyzer.analyze = suggest
    auth = login(client)
    data = post_call(client, call_id="candidate", say="วันนี้กินข้าวน้อย")
    assert data.status_code == 201
    assert post_call(client, call_id="candidate").json()["duplicate"]
    assert post_call(client, call_id="red", say="เจ็บหน้าอก หายใจไม่ออก").status_code == 201
    assert deps.repo.get_pending_followup(ELDER, "red") is None

    def current() -> dict[str, Any]:
        response = client.get(f"{BASE}/followups?days=1", headers=auth)
        assert response.status_code == 200
        return response.json()

    assert [r["call_id"] for r in current()["pending"]] == ["candidate"]
    assert set(current()["pending"][0]) == {
        "elder_id",
        "call_id",
        "observed_at",
        "status",
        "updated_at",
        "updated_by",
    }
    owner = deps.repo.get_osm(OSM_ID)
    assert owner
    deps.repo.put_osm(
        owner.model_copy(
            update={
                "id": "unassigned-osm",
                "phone": "0990000099",
                "referral_code": "SYNTHETIC-OTHER",
            }
        )
    )
    other_token, _ = issue_session("unassigned-osm", SECRET)
    assert (
        client.post(
            f"{BASE}/followup-review/candidate",
            headers={
                **H,
                "Authorization": f"Bearer {other_token}",
            },
            json={"action": "confirm"},
        ).status_code
        == 404
    )
    assert client.get("/v1/osm/elders/not-this-elder/followups", headers=auth).status_code == 404
    route = f"{BASE}/followup-review/candidate"
    assert client.post(route, headers=auth, json={"action": "complete"}).status_code == 409
    assert client.post(route, headers=auth, json={"action": "confirm"}).json() == {"status": "open"}
    assert client.post(route, headers=auth, json={"action": "confirm"}).status_code == 409
    assert current()["pending"][0]["status"] == "open"
    assert client.post(route, headers=auth, json={"action": "complete"}).json() == {
        "status": "done"
    }
    assert current() == {"followups": [], "pending": []}
    assert not deps.repo.write_pending_followup(
        PendingFollowUp(
            elder_id=ELDER,
            call_id="candidate",
            observed_at=datetime.now(UTC),
        ),
        expected=None,
    )


def test_old_open_review_does_not_expire_and_cancel_is_terminal(env: dict[str, Any]) -> None:  # noqa: F811
    client, deps = env["client"], env["deps"]
    deps.settings.rolling_memory_enabled = True
    auth = login(client)
    item = PendingFollowUp(
        elder_id=ELDER,
        call_id="older",
        status="open",
        observed_at=datetime.now(UTC) - timedelta(days=45),
    )
    assert deps.repo.write_pending_followup(item, expected=None)
    assert (
        client.get(f"{BASE}/followups?days=1", headers=auth).json()["pending"][0]["call_id"]
        == "older"
    )
    route = f"{BASE}/followup-review/older"
    assert client.post(route, headers=auth, json={"action": "cancel"}).json() == {
        "status": "cancelled"
    }
    assert client.post(route, headers=auth, json={"action": "complete"}).status_code == 409
    assert not client.get(f"{BASE}/followups", headers=auth).json()["pending"]
    elder = deps.repo.get_elder(ELDER)
    elder.consents.osm_share = False
    put_elder(deps.repo, elder)
    assert client.get(f"{BASE}/followups", headers=auth).status_code == 404
    assert client.post(route, headers=auth, json={"action": "cancel"}).status_code == 404
