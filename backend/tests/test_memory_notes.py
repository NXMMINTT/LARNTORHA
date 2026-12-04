import json
from datetime import UTC, datetime, timedelta
from typing import Any

import boto3
import pytest
from botocore.stub import ANY, Stubber

from app.ai.agentcore import AgentRuntime
from app.ai.memory_notes import DynamoPolicy, LocalPolicy, Policy, RollingNotes, choose_topic
from app.domain.models import CallAnalysis, CallResult, TranscriptTurn
from app.routers.demo import live_context, recall
from tests.test_agentcore import FakeRuntime
from tests.test_api import H, env, put_elder, repo  # noqa: F401


class FakeAgentCore:
    def __init__(self) -> None:
        self.items: dict[str, dict[str, Any]] = {}
        self.reads = 0
        self.failure = False
        self.fail_delete = False

    def batch_create_memory_records(self, **kwargs: Any) -> dict[str, Any]:
        assert kwargs["recordExpirySpecification"] == {"recordExpiryDurationDays": 31}
        (item,) = kwargs["records"]
        assert kwargs["clientToken"] == item["requestIdentifier"]
        key = "mock_" + item["requestIdentifier"]
        self.items[key] = {**item, "memoryRecordId": key}
        return {"successfulRecords": [{"memoryRecordId": key}]}

    def list_memory_records(self, **kwargs: Any) -> dict[str, Any]:
        self.reads += 1
        if self.failure:
            raise TimeoutError
        return {
            "memoryRecordSummaries": [
                r for r in self.items.values() if kwargs["namespace"] in r["namespaces"]
            ]
        }

    def delete_memory_record(self, **kwargs: Any) -> None:
        assert kwargs["namespace"] in self.items[kwargs["memoryRecordId"]]["namespaces"]
        if self.fail_delete:
            raise TimeoutError
        self.items.pop(kwargs["memoryRecordId"])


@pytest.mark.parametrize(
    "text,topic",
    [
        ("ยายปลูกผักบุ้งไว้หลังบ้าน", "water_spinach"),
        ("ไม่ได้ปลูกผักบุ้ง", None),
        ("พรุ่งนี้จะปลูกผักบุ้ง", None),
        ("ถ้าปลูกผักบุ้งได้ก็ดี", None),
        ("เจ็บหน้าอกตอนปลูกผักบุ้ง", None),
    ],
)
def test_summary_requires_nonclinical_evidence(text: str, topic: str | None) -> None:
    now = datetime.now(UTC)
    a = CallAnalysis(
        summary_family="คุยแล้ว", summary_osm="คุยแล้ว", risk_level="green", good_moment="ปลูกผักบุ้ง"
    )
    call = CallResult(
        id="fixture",
        elder_id="elder",
        started_at=now,
        received_at=now,
        duration_sec=90,
        outcome="answered",
        analysis=a,
    )
    turns = [
        TranscriptTurn(speaker="ai", text="ปลูกผักบุ้งไหม"),
        TranscriptTurn(speaker="elder", text=text),
    ]
    assert choose_topic(call, turns) == topic
    a.transcript_quality = "poor"
    assert choose_topic(call, turns) is None


def test_boundary_cache_and_cross_worker_forget() -> None:
    provider = FakeAgentCore()
    policy = LocalPolicy()
    a, b = RollingNotes(provider, "test", policy), RollingNotes(provider, "test", policy)
    now = datetime.now(UTC)
    yesterday = now - timedelta(days=1)
    assert a.save("A", "call-1", yesterday, "water_spinach")
    assert a.save("A", "call-1", yesterday, "water_spinach")
    assert len(provider.items) == 1
    assert b.read("B", call_id="same") == []
    records = b.read("A", call_id="same", now=yesterday + timedelta(days=29, hours=23))
    assert records[0].text == "เล่าเรื่องปลูกหรือดูแลผักบุ้ง"
    r = provider.reads
    assert b.read("A", call_id="same", now=yesterday + timedelta(days=30)) == []
    assert provider.reads == r
    provider.fail_delete = True
    with pytest.raises(TimeoutError):
        a.delete("A", records[0].id)
    assert b.read("A", call_id="same") == []  # logical delete even during cloud failure
    assert not a.save("A", "old-delayed", yesterday, "water_spinach")
    assert a.save("A", "fresh", datetime.now(UTC), "music")
    with pytest.raises(TimeoutError):
        a.forget("A")
    assert b.read("A", call_id="same") == []


def test_two_calls_with_real_finalize_route(env: dict[str, Any]) -> None:  # noqa: F811
    deps = env["deps"]
    deps.settings.rolling_memory_enabled = True
    provider = FakeAgentCore()
    deps.rolling = RollingNotes(provider, "test", LocalPolicy())
    elder = deps.repo.get_elder("eld_somsri")
    assert elder is not None
    assert recall(deps, elder, "call-1") == {"stories": []}
    data = {
        "elder_id": elder.id,
        "call_id": "call_simulated101",
        "transcript": [
            {"speaker": "ai", "text": "วันนี้ทำอะไรครับ"},
            {"speaker": "elder", "text": "วันนี้ยายปลูกผักบุ้งไว้หลังบ้าน"},
        ],
    }
    assert env["client"].post("/v1/demo/calls", json=data, headers=H).status_code == 200
    assert len(provider.items) == 1
    (payload,) = provider.items.values()
    assert set(json.loads(payload["content"]["text"])) == {"topic", "at", "call"}
    assert recall(deps, elder, "call-2") == {"stories": ["เล่าเรื่องปลูกหรือดูแลผักบุ้ง"]}
    runtime = FakeRuntime()
    deps.agent_runtime = AgentRuntime(runtime, "arn:aws:bedrock-agentcore:x:1:runtime/r")
    for actual in ("สายใหม่ครั้งแรก", "สายอื่นไม่มีข้อความก่อนหน้า"):
        response = env["client"].post(
            "/v1/demo/live/turn",
            headers=H,
            json={
                "elder_id": elder.id,
                "role": "ai",
                "voice_call_id": "call_mem_" + str(len(actual)),
                "history": [{"speaker": "elder", "text": actual}],
            },
        )
        assert response.status_code == 200
        sent = json.loads(runtime.calls[-1]["payload"])
        assert "ผักบุ้ง" in sent["profile"]["last_story"]
        assert [line["text"] for line in sent["history"]] == [actual]
    assert recall(deps, elder.model_copy(update={"id": "different"}), "call-2") == {"stories": []}
    elder.consents.record_conversation = False
    put_elder(deps.repo, elder)
    assert recall(deps, elder, "call-2") == {}
    assert (
        env["client"]
        .post("/v1/demo/calls", json={**data, "call_id": "call_simulated102"}, headers=H)
        .status_code
        == 403
    )
    assert len(provider.items) == 1
    elder.consents.record_conversation = True
    provider.failure = True
    assert recall(deps, elder, "call-3") == {}
    ctx, _ = live_context(deps, elder, "call-3")
    assert ctx.recent_topics == []  # emergency/fallback must not use unfiltered past topics


def test_installed_agentcore_sdk_accepts_batch_ttl_request() -> None:
    client = boto3.client(
        "bedrock-agentcore",
        region_name="ap-southeast-1",
        aws_access_key_id="synthetic",
        aws_secret_access_key="synthetic",
    )
    with Stubber(client) as stub:
        stub.add_response(
            "batch_create_memory_records",
            {
                "successfulRecords": [
                    {
                        "requestIdentifier": "fixture",
                        "memoryRecordId": "mem-" + "a" * 40,
                        "status": "SUCCEEDED",
                    }
                ],
                "failedRecords": [],
            },
            {
                "memoryId": "Fixture-abcdefghij",
                "records": ANY,
                "clientToken": ANY,
                "recordExpirySpecification": {"recordExpiryDurationDays": 31},
            },
        )
        provider = RollingNotes(client, "Fixture-abcdefghij", LocalPolicy())
        assert provider.save("A", "call-test", datetime.now(UTC), "music")
        stub.assert_no_pending_responses()


def test_dynamo_deletion_fence_is_strong_and_scoped(repo: Any) -> None:  # noqa: F811
    if not hasattr(repo, "table_name"):
        return
    now = datetime.now(UTC)
    other = now - timedelta(minutes=5)
    first = DynamoPolicy(repo.client, repo.table_name)
    second = DynamoPolicy(repo.client, repo.table_name)
    assert first.get("test-a") == Policy()
    first.advance("test-a", now, "water_spinach")
    second.advance("test-a", other, "water_spinach")  # a stale writer cannot roll cutoff back
    second.advance("test-a", now)
    assert first.get("test-a") == Policy(now, (("water_spinach", now),))
    assert first.get("test-b") == Policy()


def test_demo_reset_forgets_rolling_notes(env: dict[str, Any]) -> None:  # noqa: F811
    """Demo elders keep fixed ids: notes from an earlier run must not come back after a reset."""
    deps = env["deps"]
    deps.settings.rolling_memory_enabled = True
    provider = FakeAgentCore()
    deps.rolling = RollingNotes(provider, "test", LocalPolicy())
    past = datetime.now(UTC) - timedelta(minutes=5)
    assert deps.rolling.save("eld_somsri", "call-old", past, "water_spinach")
    assert len(provider.items) == 1
    assert env["client"].post("/v1/demo/reset", headers=H).status_code == 200
    assert provider.items == {}
    elder = deps.repo.get_elder("eld_somsri")
    assert elder is not None
    assert recall(deps, elder, "call-new") == {"stories": []}


def test_life_stories_are_topics_for_the_next_call() -> None:
    """5 Dec: what the elder did in her life, only when she said it herself."""
    import re as _re

    from app.ai.memory_notes import RULES

    def topic(line: str) -> str | None:
        for name, (pattern, _) in RULES.items():
            if _re.search(pattern, line.replace(" ", "")):
                return name
        return None

    assert topic("ขายด้วย ส่งลูกเรียนจบมาได้ก็เพราะผักนี่แหละ") == "children_school"
    assert topic("ทำนามาทั้งชีวิต สี่สิบปีแล้ว") == "farming"
    assert topic("เมื่อก่อนเคยเป็นครูอยู่โรงเรียนวัด") == "past_work"
