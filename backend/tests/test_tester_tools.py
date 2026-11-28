"""User-test days (§00.3 phase 5): tester consent, and deleting a tester's data in one go."""

import json
import sys
from datetime import UTC, datetime
from typing import Any
from unittest.mock import patch

import boto3

from app.domain.models import Guardian
from app.repo.dynamo import DynamoRepo
from app.repo.osm_accounts import create_in_repo
from tests.test_api import H, env, repo  # noqa: F401 - fixtures


def login_as(c: Any, phone: str, password: str) -> dict[str, str]:
    r = c.post("/v1/osm/login", json={"phone": phone, "password": password}, headers=H)
    assert r.status_code == 200, r.text
    return {**H, "Authorization": f"Bearer {r.json()['session']}"}


def test_tester_consent_give_and_withdraw(env: dict[str, Any]) -> None:  # noqa: F811
    c, repo_ = env["client"], env["repo"]
    create_in_repo(repo_, "ผู้ทดสอบ 1", "0990000001", "ต.ทดสอบ", "tester-pass-001")
    auth = login_as(c, "0990000001", "tester-pass-001")
    first = c.get("/v1/osm/tester-consent", headers=auth).json()
    assert first["is_tester"] and not first["consented"]
    assert c.post("/v1/osm/tester-consent", json={"agree": False}, headers=auth).status_code == 422
    assert (
        c.post(
            "/v1/osm/tester-consent", json={"agree": True, "contact_ok": True}, headers=auth
        ).status_code
        == 200
    )
    now = c.get("/v1/osm/tester-consent", headers=auth).json()
    assert now["consented"] and now["contact_ok"]
    assert c.delete("/v1/osm/tester-consent", headers=auth).status_code == 200
    assert not c.get("/v1/osm/tester-consent", headers=auth).json()["consented"]
    demo = c.get("/v1/osm/tester-consent", headers=login_as(c, "0812345678", "demo-password"))
    assert not demo.json()["is_tester"]


def test_delete_tester_removes_only_that_tester(env: dict[str, Any]) -> None:  # noqa: F811
    repo_ = env["repo"]
    if not isinstance(repo_, DynamoRepo):
        return  # the script works on DynamoDB only
    t1 = create_in_repo(repo_, "ผู้ทดสอบ 1", "0990000001", "ต.ทดสอบ", "tester-pass-001")
    create_in_repo(repo_, "ผู้ทดสอบ 2", "0990000002", "ต.ทดสอบ", "tester-pass-002")
    base = repo_.get_elder("eld_somsri")
    assert base is not None
    mine = base.model_copy(update={"id": "eld_tester01a", "osm_id": t1.id})
    repo_.create_registration(
        mine,
        Guardian(
            id="gdn_tester01a",
            elder_id=mine.id,
            name="ลูกหลานทดสอบ",
            phone="0992000100",
            relation="ลูกสาว",
            line_link_code="LTH-900010",
            created_at=datetime.now(UTC),
        ),
    )
    repo_.add_usage("call_t1", {"tts_chars": 10})
    sm = boto3.client("secretsmanager", region_name="ap-southeast-1")
    sm.create_secret(
        Name="larntorha/testers",
        SecretString=json.dumps({"0990000001": "x", "0990000002": "y"}),
    )
    from scripts import delete_tester

    argv = ["x", "--table", repo_.table_name, "--phone", "0990000001", "--yes"]
    with patch.object(sys, "argv", argv):
        assert delete_tester.main() == 0
    assert repo_.get_osm_by_phone("0990000001") is None
    assert repo_.get_elder("eld_tester01a") is None
    assert repo_.get_guardian_by_link_code("LTH-900010") is None
    assert repo_.get_osm_by_phone("0990000002") is not None  # the other tester stays
    assert repo_.get_elder("eld_somsri") is not None  # and the demo
    left = json.loads(sm.get_secret_value(SecretId="larntorha/testers")["SecretString"])
    assert left == {"0990000002": "y"}
