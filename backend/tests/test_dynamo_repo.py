import json
from collections.abc import Iterator
from datetime import timedelta, timezone
from pathlib import Path
from typing import Any
from unittest.mock import patch

import boto3
import pytest
from boto3.dynamodb.types import TypeDeserializer
from botocore.exceptions import ClientError
from botocore.stub import Stubber
from fastapi.testclient import TestClient
from moto import mock_aws
from mypy_boto3_dynamodb import DynamoDBClient

from app.config import Settings
from app.deps import build_deps
from app.domain.models import Guardian, NotificationLog, Osm
from app.main import create_app
from app.repo.base import Repo
from app.repo.dynamo import DYNAMO_CONFIG, DynamoRepo
from app.repo.memory import MemoryRepo
from app.repo.seed import DEMO_LINE_ELDER, OSM_ID, seed
from tests.factories import NOW, call, elder, task
from tests.test_api import CALLS, SECRET, TOKEN, H, login

REGION = "ap-southeast-1"
TABLE_SPEC = Path(__file__).resolve().parents[2] / "infra" / "dynamodb-table.json"
TABLE = json.loads(TABLE_SPEC.read_text(encoding="utf-8"))["TableName"]


@pytest.fixture
def dynamodb_client(monkeypatch: pytest.MonkeyPatch) -> Iterator[DynamoDBClient]:
    for name, value in {
        "AWS_ACCESS_KEY_ID": "testing",
        "AWS_SECRET_ACCESS_KEY": "testing",
        "AWS_SESSION_TOKEN": "testing",
        "AWS_DEFAULT_REGION": REGION,
        "AWS_EC2_METADATA_DISABLED": "true",
    }.items():
        monkeypatch.setenv(name, value)
    with mock_aws():
        client = boto3.client("dynamodb", region_name=REGION)
        client.create_table(**json.loads(TABLE_SPEC.read_text(encoding="utf-8")))
        yield client


@pytest.fixture
def repo(dynamodb_client: DynamoDBClient) -> DynamoRepo:
    return DynamoRepo(TABLE, REGION, client=dynamodb_client)


def osm(**updates: Any) -> Osm:
    return Osm(
        id="osm_x",
        name="Test OSM",
        phone="0812345678",
        tambon="Test",
        password_hash="test-hash",
        referral_code="OSM-TEST",
        line_link_code="LTH-111111",
        created_at=NOW,
    ).model_copy(update=updates)


def guardian(**updates: Any) -> Guardian:
    return Guardian(
        id="gdn_x",
        elder_id="eld_x",
        name="Test guardian",
        phone="0811111111",
        relation="daughter",
        line_link_code="LTH-222222",
        line_link_code_expires_at=NOW + timedelta(days=7),
        created_at=NOW,
    ).model_copy(update=updates)


def items(client: DynamoDBClient) -> list[dict[str, Any]]:
    decoder = TypeDeserializer()
    result = [
        {key: decoder.deserialize(value) for key, value in item.items()}
        for page in client.get_paginator("scan").paginate(TableName=TABLE)
        for item in page.get("Items", [])
    ]
    return sorted(result, key=lambda item: (item["PK"], item["SK"]))


def settings(**updates: Any) -> Settings:
    return Settings(
        **{
            "_env_file": None,
            "env": "development",
            "repo_driver": "dynamodb",
            "dynamodb_table": TABLE,
            "dynamodb_endpoint_url": None,
            "aws_region": REGION,
            "internal_api_token": TOKEN,
            "calls_api_token": CALLS,
            "session_secret": SECRET,
            "ai_provider": "fake",
            "line_channel_access_token": "",
            "line_to_user_ids": "",
            "seed_demo": True,
            "demo_mode": True,
            **updates,
        }
    )


def test_constructor_passes_configuration(dynamodb_client: DynamoDBClient) -> None:
    with patch("app.repo.dynamo.boto3.client", return_value=dynamodb_client) as factory:
        configured = DynamoRepo("custom-table", REGION, "http://localhost:8000")
        assert configured.table_name == "custom-table"
        factory.assert_called_once_with(
            "dynamodb",
            region_name=REGION,
            endpoint_url="http://localhost:8000",
            config=DYNAMO_CONFIG,  # short timeouts (code review R12)
        )
        factory.reset_mock()
        DynamoRepo(TABLE, REGION, client=dynamodb_client)
        factory.assert_not_called()


def test_empty_repo(repo: DynamoRepo) -> None:
    protocol: Repo = repo
    assert protocol.get_osm("missing") is None
    assert repo.get_osm_by_phone("missing") is None
    assert repo.get_osm_by_referral("missing") is None
    assert repo.get_osm_by_link_code("missing") is None
    assert repo.get_elder("missing") is None
    assert repo.list_elders_by_osm("missing") == []
    assert repo.list_guardians("missing") == []
    assert repo.get_guardian_by_link_code("missing") is None
    assert repo.list_guardians_by_line_user("missing") == []
    assert not repo.call_exists("missing")
    assert repo.get_call("eld_x", "missing") is None
    assert repo.list_calls("missing", 10) == []
    assert repo.get_task("eld_x", "missing") is None
    assert repo.list_open_tasks("missing") == []
    assert repo.list_open_tasks_by_osm("missing") == []


def test_osm_lookups_and_updates(repo: DynamoRepo) -> None:
    original = osm()
    repo.put_osm(original)
    assert repo.get_osm(original.id) == original
    assert repo.get_osm_by_phone(original.phone) == original
    assert repo.get_osm_by_referral(original.referral_code) == original
    assert repo.get_osm_by_link_code("LTH-111111") == original
    fetched = repo.get_osm(original.id)
    assert fetched is not None
    fetched.name = "changed locally"
    assert repo.get_osm(original.id) == original
    original.name = "mutated input"
    assert repo.get_osm(original.id) != original

    changed = osm(phone="0822222222", referral_code="OSM-NEW", line_link_code="LTH-333333")
    repo.put_osm(changed)
    assert repo.get_osm_by_phone("0812345678") is None
    assert repo.get_osm_by_referral("OSM-TEST") is None
    assert repo.get_osm_by_link_code("LTH-111111") is None
    assert repo.get_osm_by_phone(changed.phone) == changed
    assert repo.get_osm_by_referral(changed.referral_code) == changed
    assert repo.get_osm_by_link_code("LTH-333333") == changed
    changed.line_link_code = None
    changed.line_user_id = "Uosm"
    repo.put_osm(changed)
    repo.put_osm(changed)  # Unchanged lookups do not conflict with themselves.
    assert repo.get_osm_by_link_code("LTH-333333") is None
    assert repo.get_osm(changed.id) == changed


@pytest.mark.parametrize("field", ["phone", "referral_code", "line_link_code"])
def test_osm_lookup_collision_is_atomic(repo: DynamoRepo, field: str) -> None:
    first = osm()
    other = osm(
        id="osm_other",
        phone="0822222222",
        referral_code="OSM-OTHER",
        line_link_code="LTH-333333",
    )
    repo.put_osm(first)
    repo.put_osm(other)
    before = items(repo.client)
    setattr(other, field, getattr(first, field))
    with pytest.raises(ClientError, match="TransactionCanceledException"):
        repo.put_osm(other)
    assert items(repo.client) == before


def test_registration_without_osm_is_on_no_dashboard(repo: DynamoRepo) -> None:
    e = elder(id="eld_noosm", osm_id=None)
    g = guardian(elder_id="eld_noosm", line_user_id="Ufamily")
    repo.create_registration(e, g)
    assert repo.get_elder(e.id) == e
    assert repo.list_elders_by_osm("osm_x") == []
    item = repo.client.get_item(
        TableName=repo.table_name, Key={"PK": {"S": "ELDER#eld_noosm"}, "SK": {"S": "PROFILE"}}
    )["Item"]
    assert "GSI1PK" not in item and "GSI1SK" not in item


def test_registration_roundtrip_and_fresh_models(repo: DynamoRepo) -> None:
    e, g = elder(), guardian(line_user_id="Ufamily")
    repo.create_registration(e, g)
    assert repo.get_elder(e.id) == e
    assert repo.list_elders_by_osm("osm_x") == [e]
    assert repo.list_elders_by_osm("other") == []
    assert repo.list_guardians(e.id) == [g]
    assert repo.get_guardian_by_link_code("LTH-222222") == g
    assert repo.list_guardians_by_line_user("Ufamily") == [g]
    fetched = repo.list_elders_by_osm("osm_x")[0]
    fetched.consents.osm_share = False
    assert repo.get_elder(e.id) == e
    repo.list_guardians(e.id)[0].name = "not saved"
    assert repo.list_guardians(e.id) == [g]
    e.name = "changed input"
    g.name = "changed input"
    assert repo.get_elder(e.id) != e
    assert repo.get_guardian_by_link_code("LTH-222222") != g


@pytest.mark.parametrize("duplicate", ["elder", "guardian", "guardian_other_elder", "link"])
def test_duplicate_registration_rolls_back(repo: DynamoRepo, duplicate: str) -> None:
    repo.create_registration(elder(), guardian())
    before = items(repo.client)
    e = elder(id="eld_new")
    g = guardian(id="gdn_new", elder_id=e.id, line_link_code="LTH-444444")
    if duplicate == "elder":
        e.id = "eld_x"
        g.elder_id = e.id
    elif duplicate == "guardian":
        g.id = "gdn_x"
        g.elder_id = "eld_x"
    elif duplicate == "guardian_other_elder":
        g.id = "gdn_x"
    else:
        g.line_link_code = "LTH-222222"
    with pytest.raises(
        ValueError, match="duplicate link code" if duplicate == "link" else "duplicate id"
    ):
        repo.create_registration(e, g)
    assert items(repo.client) == before


def test_registration_without_link_code(repo: DynamoRepo) -> None:
    repo.create_registration(elder(), guardian(line_link_code=None))
    assert repo.list_guardians("eld_x") == [guardian(line_link_code=None)]
    assert not any(item["PK"].startswith("LOOKUP#LINK#") for item in items(repo.client))


def test_guardian_link_change_clear_and_collision(repo: DynamoRepo) -> None:
    g = guardian()
    repo.create_registration(elder(), g)
    g.line_link_code = "LTH-333333"
    repo.put_guardian(g)
    assert repo.get_guardian_by_link_code("LTH-222222") is None
    assert repo.get_guardian_by_link_code("LTH-333333") == g
    other = guardian(id="gdn_other", line_link_code="LTH-444444")
    repo.put_guardian(other)
    before = items(repo.client)
    with pytest.raises(ClientError, match="TransactionCanceledException"):
        repo.put_guardian(g.model_copy(update={"line_link_code": "LTH-444444"}))
    assert items(repo.client) == before
    g.line_link_code = None
    g.line_link_code_expires_at = None
    g.line_user_id = "Ufamily"
    repo.put_guardian(g)
    repo.put_guardian(g)
    assert repo.get_guardian_by_link_code("LTH-333333") is None
    assert repo.list_guardians_by_line_user("Ufamily") == [g]
    assert repo.list_guardians_by_line_user("Uother") == []


def test_guardian_upsert_moves_global_id(repo: DynamoRepo) -> None:
    g = guardian()
    repo.put_guardian(g)
    g.elder_id = "eld_other"
    repo.put_guardian(g)
    assert repo.list_guardians("eld_x") == []
    assert repo.list_guardians("eld_other") == [g]
    assert repo.get_guardian_by_link_code("LTH-222222") == g


def test_call_idempotency_is_global_and_atomic(repo: DynamoRepo) -> None:
    c = call()
    assert repo.put_call_if_absent(c)
    assert repo.call_exists(c.id)
    before = items(repo.client)
    assert not repo.put_call_if_absent(c)
    assert not repo.put_call_if_absent(
        c.model_copy(
            update={
                "elder_id": "eld_other",
                "started_at": NOW + timedelta(hours=1),
            }
        )
    )
    assert items(repo.client) == before
    assert repo.get_call(c.elder_id, c.id) == c
    assert repo.get_call("eld_other", c.id) is None
    assert repo.list_calls("eld_other", 10) == []


@pytest.mark.parametrize("limit", [0, 1, 3, 20, -1])
def test_call_ordering_and_limit_match_memory(repo: DynamoRepo, limit: int) -> None:
    memory = MemoryRepo()
    calls = [
        call(2, id="older"),
        call(0, id="a"),
        call(0, id="z"),
        call(1, id="middle"),
        call(0, id="b").model_copy(
            update={
                "started_at": NOW.astimezone(timezone(timedelta(hours=7))),
            }
        ),
        call(0, id="fractional").model_copy(
            update={
                "started_at": NOW + timedelta(microseconds=1),
            }
        ),
        call(0, id="other").model_copy(update={"elder_id": "eld_other"}),
    ]
    for c in calls:
        memory.put_call(c)
        repo.put_call(c)
    assert repo.list_calls("eld_x", limit) == memory.list_calls("eld_x", limit)


def test_call_update_and_copy_isolation(repo: DynamoRepo) -> None:
    c = call()
    repo.put_call(c)
    fetched = repo.get_call(c.elder_id, c.id)
    assert fetched is not None and fetched.analysis is not None
    fetched.analysis.topics.append("not saved")
    assert repo.get_call(c.elder_id, c.id) == c
    c.resolved_at = NOW
    c.resolved_by = "osm_x"
    c.resolve_note = "Followed up"
    repo.put_call(c)
    assert repo.get_call(c.elder_id, c.id) == c
    assert not repo.put_call_if_absent(c)
    c.started_at += timedelta(hours=1)
    repo.put_call(c)
    assert repo.list_calls(c.elder_id, 10) == [c]
    c.elder_id = "eld_other"
    repo.put_call(c)
    assert repo.get_call("eld_x", c.id) is None
    assert repo.list_calls("eld_x", 10) == []
    assert repo.list_calls("eld_other", 10) == [c]
    c.resolve_note = "mutated input"
    assert repo.get_call(c.elder_id, c.id) != c


def test_open_tasks_by_elder_and_osm(repo: DynamoRepo) -> None:
    late = task()
    early = late.model_copy(update={"id": "t2", "due_at": NOW + timedelta(days=1)})
    other_elder = late.model_copy(
        update={
            "id": "t3",
            "elder_id": "eld_other",
            "due_at": NOW + timedelta(days=3),
        }
    )
    other_osm = late.model_copy(update={"id": "t4", "osm_id": "osm_other"})
    done = late.model_copy(update={"id": "t5", "status": "done", "done_at": NOW})
    for t in [late, early, other_elder, other_osm, done]:
        repo.put_task(t)
    assert {t.id for t in repo.list_open_tasks("eld_x")} == {"t1", "t2", "t4"}
    assert repo.list_open_tasks_by_osm("osm_x") == [early, other_elder, late]
    assert repo.list_open_tasks_by_osm("osm_other") == [other_osm]
    assert repo.get_task("eld_x", "t1") == late
    assert repo.get_task("eld_other", "t1") is None
    repo.list_open_tasks_by_osm("osm_x")[0].note = "not saved"
    assert repo.get_task("eld_x", "t2") == early
    late.status = "done"
    late.done_at = NOW
    late.note = "Completed"
    repo.put_task(late)
    assert repo.get_task("eld_x", "t1") == late
    assert repo.list_open_tasks_by_osm("osm_x") == [early, other_elder]
    assert {t.id for t in repo.list_open_tasks("eld_x")} == {"t2", "t4"}
    early.elder_id = "eld_moved"
    early.osm_id = "osm_moved"
    repo.put_task(early)
    assert repo.get_task("eld_x", "t2") is None
    assert repo.list_open_tasks_by_osm("osm_x") == [other_elder]
    assert repo.list_open_tasks_by_osm("osm_moved") == [early]


def test_notifications_have_payload_and_180_day_ttl(repo: DynamoRepo) -> None:
    log = NotificationLog(
        id="n1",
        elder_id="eld_x",
        call_id="c1",
        to="guardian",
        kind="green",
        ok=True,
        at=NOW,
    )
    failed = log.model_copy(
        update={
            "id": "n2",
            "call_id": None,
            "to": "osm",
            "ok": False,
            "error": "http_500",
        }
    )
    repo.add_notification(log)
    repo.add_notification(failed)
    stored = items(repo.client)
    assert len(stored) == 2
    assert [NotificationLog.model_validate(item["data"]) for item in stored] == [log, failed]
    for item in stored:
        assert item["PK"] == "ELDER#eld_x"
        assert item["SK"].startswith("NOTIF#")
        assert item["ttl"] == int((NOW + timedelta(days=180)).timestamp())
    log.error = "mutated input"
    assert items(repo.client) == stored


def test_query_and_scan_pagination(repo: DynamoRepo) -> None:
    counts: dict[str, int] = {"Query": 0, "Scan": 0}

    def small_pages(params: dict[str, Any], model: Any, **kwargs: Any) -> None:
        params["Limit"] = 1
        counts[model.name] += 1

    repo.client.meta.events.register("before-parameter-build.dynamodb.Query", small_pages)
    repo.client.meta.events.register("before-parameter-build.dynamodb.Scan", small_pages)
    for i in range(4):
        e = elder(id=f"eld_{i}")
        g = guardian(id=f"gdn_{i}", elder_id=e.id, line_link_code=None, line_user_id="Ufamily")
        repo.create_registration(e, g)
        repo.put_call(call(i))
        repo.put_task(task().model_copy(update={"id": f"t{i}", "due_at": NOW + timedelta(days=i)}))
    # A scan's first page has no GUARDIAN item, so it must follow even empty filtered pages.
    repo.put_osm(osm())
    repo.put_guardian(guardian(id="gdn_extra", elder_id="eld_0", line_link_code="LTH-999999"))
    assert len(repo.list_elders_by_osm("osm_x")) == 4
    assert len(repo.list_guardians("eld_0")) == 2
    assert len(repo.list_guardians_by_line_user("Ufamily")) == 4
    assert [c.id for c in repo.list_calls("eld_x", 3)] == ["c0", "c1", "c2"]
    assert len(repo.list_open_tasks("eld_x")) == 4
    assert [t.id for t in repo.list_open_tasks_by_osm("osm_x")] == ["t0", "t1", "t2", "t3"]
    assert counts["Query"] > 6 and counts["Scan"] > 4
    with pytest.raises(ValueError, match="duplicate id"):
        repo.create_registration(elder(id="new"), guardian(id="gdn_3", elder_id="new"))
    repo.clear()
    assert items(repo.client) == []


def test_clear_and_reseed(repo: DynamoRepo) -> None:
    seed(repo, NOW)
    repo.add_notification(
        NotificationLog(
            id="extra",
            elder_id="eld_somsri",
            call_id=None,
            to="osm",
            kind="red",
            ok=True,
            at=NOW,
        )
    )
    repo.client.put_item(TableName=TABLE, Item={"PK": {"S": "EXTRA"}, "SK": {"S": "orphan"}})
    repo.clear()
    assert items(repo.client) == []
    seed(repo, NOW)
    memory = MemoryRepo()
    seed(memory, NOW)
    assert sorted(repo.list_elders_by_osm(OSM_ID), key=lambda e: e.id) == sorted(
        memory.list_elders_by_osm(OSM_ID), key=lambda e: e.id
    )
    assert len(repo.list_elders_by_osm(OSM_ID)) == 7
    for e in memory.list_elders_by_osm(OSM_ID):
        assert repo.list_guardians(e.id) == memory.list_guardians(e.id)
        assert repo.list_calls(e.id, 100) == memory.list_calls(e.id, 100)
    assert repo.list_open_tasks_by_osm(OSM_ID) == memory.list_open_tasks_by_osm(OSM_ID)
    assert sum(len(repo.list_calls(e.id, 100)) for e in repo.list_elders_by_osm(OSM_ID)) == 84


def test_startup_preserves_data_and_demo_line_link(repo: DynamoRepo) -> None:
    config = settings(line_to_user_ids=" Ufamily , Uother")
    deps = build_deps(config)
    assert isinstance(deps.repo, DynamoRepo)
    assert deps.repo.list_guardians(DEMO_LINE_ELDER)[0].line_user_id == "Ufamily"
    assert deps.repo.get_guardian_by_link_code("LTH-100006") is None
    account = deps.repo.get_osm(OSM_ID)
    assert account is not None
    account.name = "Saved change"
    deps.repo.put_osm(account)
    g = deps.repo.list_guardians(DEMO_LINE_ELDER)[0]
    g.line_user_id = "Uchanged"
    deps.repo.put_guardian(g)
    deps.repo.put_call(call())
    before = items(repo.client)
    with patch("app.deps.seed", side_effect=AssertionError("must not reseed")):
        restarted = build_deps(config)
    assert restarted.repo.get_osm(OSM_ID) == account
    assert restarted.repo.list_guardians(DEMO_LINE_ELDER)[0].line_user_id == "Uchanged"
    assert items(repo.client) == before


def test_startup_without_seed(repo: DynamoRepo) -> None:
    deps = build_deps(settings(seed_demo=False))
    assert isinstance(deps.repo, DynamoRepo)
    assert items(repo.client) == []


def test_fastapi_login_dashboard_and_demo_reset(repo: DynamoRepo) -> None:
    app = create_app(settings(line_to_user_ids="Ufamily"))
    assert isinstance(app.state.deps.repo, DynamoRepo)
    with TestClient(app) as client:
        headers = login(client)
        response = client.get("/v1/osm/dashboard", headers=headers)
        assert response.status_code == 200
        assert {row["elder_id"] for row in response.json()["rows"]} == {
            "eld_somchai",
            "eld_malee",
            "eld_bualoy",
            "eld_somsri",
            "eld_thongdee",
            "eld_samlee",
            "eld_kham",
        }
        repo.put_call(call(id="c_demo").model_copy(update={"elder_id": "eld_somsri"}))
        repo.put_call(call())  # an elder of another อสม. (eld_x): must survive the reset
        assert client.post("/v1/demo/reset").status_code == 401
        assert repo.call_exists("c_demo")
        reset = client.post("/v1/demo/reset", headers=H)
        assert reset.status_code == 200 and reset.json() == {"ok": True}
        assert not repo.call_exists("c_demo")
        assert repo.call_exists("c0")
        assert len(repo.list_elders_by_osm(OSM_ID)) == 7
        assert repo.list_guardians(DEMO_LINE_ELDER)[0].line_user_id == "Ufamily"
        assert len(client.get("/v1/osm/dashboard", headers=login(client)).json()["rows"]) == 7


def test_demo_reset_not_mounted_without_demo_mode(repo: DynamoRepo) -> None:
    with TestClient(create_app(settings(demo_mode=False, seed_demo=False))) as client:
        repo.put_call(call())
        before = items(repo.client)
        assert client.post("/v1/demo/reset", headers=H).status_code == 404
        assert items(repo.client) == before


def test_service_errors_are_not_reported_as_duplicates(repo: DynamoRepo) -> None:
    with Stubber(repo.client) as stub:
        stub.add_client_error("transact_write_items", service_error_code="InternalServerError")
        with pytest.raises(ClientError, match="InternalServerError"):
            repo.put_call_if_absent(call())
    with Stubber(repo.client) as stub:
        stub.add_response("scan", {"Items": []})
        stub.add_client_error(
            "transact_write_items", service_error_code="TransactionCanceledException"
        )
        with pytest.raises(ClientError, match="TransactionCanceledException"):
            repo.create_registration(elder(), guardian())
