"""Private, consented and bounded notes for the next call. No verbatim text is written."""

import hashlib
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from threading import Lock
from time import monotonic
from typing import Any, Protocol

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.ai.memory import keepable_turns
from app.domain.models import CallResult, TranscriptTurn

WINDOW = timedelta(days=30)
RULES: dict[str, tuple[str, str]] = {
    # Life stories first (5 Dec, CareCall "the art of talking"): what the elder did in her life,
    # only when she said it herself; the next call may open with it.
    "children_school": (
        r"(?:ส่งลูกเรียน|เลี้ยงลูก|ลูก\S{0,8}เรียนจบ)",
        "เล่าเรื่องเลี้ยงลูกและส่งลูกเรียน",
    ),
    "farming": (r"(?:ทำนา|ทำไร่|ทำสวนยาง|เลี้ยงวัว|เลี้ยงควาย|ปลูกข้าว)", "เล่าเรื่องทำนาทำไร่"),
    "past_work": (
        r"(?:เคยเป็นครู|เป็นครูมา|ค้าขาย|ขายของ|ขายผัก|ปลูกขาย|เย็บผ้า|ตัดผ้า|ทำงานโรงงาน)",
        "เล่าเรื่องงานที่เคยทำ",
    ),
    "water_spinach": (r"(?:ปลูก|รดน้ำ)ผักบุ้ง", "เล่าเรื่องปลูกหรือดูแลผักบุ้ง"),
    "gardening": (r"(?:ปลูกผัก|รดน้ำผัก|ทำสวน|ดูแลสวน|ปลูกต้นไม้)", "เล่าเรื่องทำสวนหรือดูแลต้นไม้"),
    "home_cooking": (r"(?:ทำกับข้าว|ทำอาหาร|ทำขนม|ต้มแกง)", "เล่าเรื่องทำอาหารที่บ้าน"),
    "pet_cat": (r"(?:เลี้ยงแมว|เล่นกับแมว|ให้อาหารแมว)", "เล่าเรื่องดูแลหรือเล่นกับแมว"),
    "pet_dog": (r"(?:เลี้ยงหมา|เล่นกับหมา|ให้อาหารหมา|พาหมาเดิน)", "เล่าเรื่องดูแลหรือเล่นกับสุนัข"),
    "music": (r"(?:ฟังเพลง|ร้องเพลง|เล่นดนตรี)", "เล่าเรื่องเพลงหรือดนตรี"),
    "craft": (r"(?:ถักไหมพรม|ถักผ้า|จักสาน|วาดรูป)", "เล่าเรื่องงานฝีมือ"),
    "family_visit": (r"(?:หลานมาเยี่ยม|ลูกมาเยี่ยม|ไปเยี่ยมหลาน)", "เล่าเรื่องไปมาหาสู่กับลูกหลาน"),
}
_EXCLUDE = re.compile(
    r"(?:[\d]|ไม่|เปล่า|เลิก|ถ้า|สมมติ|เคย|หรือ|จะ|อยาก|บอกว่า|สั่ง|จด|ลืม|บัญชี|เบอร์|ที่อยู่|"
    r"โรค|ปวด|เจ็บ|รพ\.|โรงพยาบาล|กินยา|ยาตาม|ชื่อยา|ขนาดยา|ฉุกเฉิน|ฆ่า|เสียชีวิต|ทำร้าย|เศร้า|2q|9q|[/\[\]<>])",
    re.I,
)


@dataclass(frozen=True)
class Note:
    id: str
    source_call_id: str
    observed_at: datetime
    topic: str

    @property
    def text(self) -> str:
        return RULES[self.topic][1]

    @property
    def kind(self) -> str:
        return "facts"

    @property
    def created_at(self) -> str:
        return self.observed_at.isoformat()


def choose_topic(call: CallResult, turns: Sequence[TranscriptTurn]) -> str | None:
    analysis = call.analysis
    if (
        not analysis
        or call.outcome != "answered"
        or analysis.risk_level != "green"
        or analysis.transcript_quality != "good"
        or analysis.ai_status != "ok"
    ):
        return None
    # Use the existing analysis to prioritize, but require an actual safe line from this call.
    hint = "".join((analysis.good_moment or "", *analysis.topics)).replace(" ", "")
    candidates: list[str] = []
    for role, line in reversed(keepable_turns(turns)):
        compact = re.sub(r"\s+", "", line)
        if role != "USER" or _EXCLUDE.search(compact):
            continue
        for topic, (pattern, _) in RULES.items():
            if re.search(pattern, compact):
                if re.search(pattern, hint):
                    return topic
                candidates.append(topic)
                break
    return candidates[0] if candidates else None


@dataclass(frozen=True)
class Policy:
    forget_before: datetime | None = None
    topics: tuple[tuple[str, datetime], ...] = ()

    def allows(self, note: Note, now: datetime) -> bool:
        if not now - WINDOW < note.observed_at <= now:
            return False
        boundaries = (self.forget_before, dict(self.topics).get(note.topic))
        return all(t is None or note.observed_at > t for t in boundaries)


def _advance(policy: Policy, stamp: datetime, topic: str | None) -> Policy:
    if topic is None:
        return Policy(max(stamp, policy.forget_before or stamp), policy.topics)
    topics = dict(policy.topics)
    topics[topic] = max(stamp, topics.get(topic, stamp))
    return Policy(policy.forget_before, tuple(sorted(topics.items())))


class PolicyStore(Protocol):
    def get(self, elder_id: str) -> Policy: ...
    def advance(self, elder_id: str, stamp: datetime, topic: str | None = None) -> None: ...


class LocalPolicy:
    def __init__(self) -> None:
        self._by_elder: dict[str, Policy] = {}
        self._lock = Lock()

    def get(self, elder_id: str) -> Policy:
        with self._lock:
            return self._by_elder.get(elder_id, Policy())

    def advance(self, elder_id: str, stamp: datetime, topic: str | None = None) -> None:
        with self._lock:
            self._by_elder[elder_id] = _advance(
                self._by_elder.get(elder_id, Policy()), stamp, topic
            )


class DynamoPolicy:
    """Only deletion cutoffs in DynamoDB; all note contents live in AgentCore."""

    def __init__(self, client: Any, table: str) -> None:
        self.client, self.table = client, table

    @staticmethod
    def _key(elder_id: str) -> dict[str, Any]:
        return {"PK": {"S": f"ELDER#{elder_id}"}, "SK": {"S": "MEMORY_POLICY#V1"}}

    def _raw(self, elder_id: str) -> str | None:
        item = self.client.get_item(
            TableName=self.table, Key=self._key(elder_id), ConsistentRead=True
        ).get("Item")
        return str(item["policy"]["S"]) if item else None

    @staticmethod
    def _decode(raw: str | None) -> Policy:
        if raw is None:
            return Policy()
        row = json.loads(raw)
        return Policy(
            datetime.fromisoformat(row["before"]) if row["before"] else None,
            tuple(sorted((k, datetime.fromisoformat(v)) for k, v in row["topics"].items())),
        )

    def get(self, elder_id: str) -> Policy:
        return self._decode(self._raw(elder_id))

    def advance(self, elder_id: str, stamp: datetime, topic: str | None = None) -> None:
        for _ in range(4):
            raw = self._raw(elder_id)
            new = _advance(self._decode(raw), stamp, topic)
            val = json.dumps(
                {
                    "before": new.forget_before.isoformat() if new.forget_before else None,
                    "topics": {k: v.isoformat() for k, v in new.topics},
                }
            )
            condition = (
                {"ConditionExpression": "attribute_not_exists(#p)"}
                if raw is None
                else {
                    "ConditionExpression": "#p = :p",
                    "ExpressionAttributeValues": {":p": {"S": raw}},
                }
            )
            try:
                self.client.put_item(
                    TableName=self.table,
                    Item={**self._key(elder_id), "policy": {"S": val}},
                    ExpressionAttributeNames={"#p": "policy"},
                    **condition,
                )
                return
            except ClientError as exc:
                if exc.response["Error"]["Code"] != "ConditionalCheckFailedException":
                    raise
        raise RuntimeError("memory deletion policy update conflicted")


class RollingNotes:
    def __init__(self, client: Any, memory_id: str, policy: PolicyStore) -> None:
        self.client, self.memory_id, self.policy = client, memory_id, policy
        self._cache: dict[tuple[str, str], tuple[float, Policy, list[Note]]] = {}
        self._lock = Lock()

    @staticmethod
    def _namespace(elder_id: str) -> str:
        # A fixed-width key also prevents a malformed actor ID from broadening namespace reads.
        return f"/elders/{hashlib.sha256(elder_id.encode()).hexdigest()}/rolling-v1/"

    def read(self, elder_id: str, *, call_id: str = "", now: datetime | None = None) -> list[Note]:
        now = now or datetime.now(UTC)
        policy = self.policy.get(elder_id)  # strong read before reusing a cached AgentCore page
        key = (elder_id, call_id)
        with self._lock:
            cached = self._cache.get(key) if call_id else None
        if cached and cached[0] > monotonic() and cached[1] == policy:
            rows = cached[2]
        else:
            rows = self._rows(elder_id)
            policy = self.policy.get(elder_id)  # a concurrent delete may have landed during I/O
            if call_id:
                with self._lock:
                    if len(self._cache) >= 512:
                        self._cache.clear()
                    self._cache[key] = (monotonic() + 600, policy, rows)
        return sorted(
            (n for n in rows if policy.allows(n, now)), key=lambda n: n.observed_at, reverse=True
        )

    def _rows(self, elder_id: str) -> list[Note]:
        notes: list[Note] = []
        params = {
            "memoryId": self.memory_id,
            "namespace": self._namespace(elder_id),
            "maxResults": 100,
        }
        while True:
            result = self.client.list_memory_records(**params)
            for row in result.get("memoryRecordSummaries", []):
                try:
                    value = json.loads(row["content"]["text"])
                    observed = datetime.fromisoformat(value["at"])
                    if value["topic"] not in RULES or observed.utcoffset() is None:
                        continue
                    notes.append(
                        Note(row["memoryRecordId"], value["call"], observed, value["topic"])
                    )
                except (KeyError, TypeError, ValueError):
                    continue
            if not result.get("nextToken"):
                return notes
            params["nextToken"] = result["nextToken"]

    def save(self, elder_id: str, call_id: str, observed: datetime, topic: str) -> bool:
        if topic not in RULES or observed.utcoffset() is None:
            return False
        observed = observed.astimezone(UTC)
        key = hashlib.sha256(f"rolling-v1:{elder_id}:{call_id}".encode()).hexdigest()
        note = Note("", call_id, observed, topic)
        if not self.policy.get(elder_id).allows(note, datetime.now(UTC)):
            return False
        result = self.client.batch_create_memory_records(
            memoryId=self.memory_id,
            clientToken=key,
            recordExpirySpecification={"recordExpiryDurationDays": 31},
            records=[
                {
                    "requestIdentifier": key,
                    "namespaces": [self._namespace(elder_id)],
                    "content": {
                        "text": json.dumps(
                            {"at": observed.isoformat(), "call": call_id, "topic": topic}
                        )
                    },
                    "timestamp": observed,
                }
            ],
        )
        if result.get("failedRecords") or not result.get("successfulRecords"):
            raise RuntimeError("AgentCore did not save the requested rolling note")
        if not self.policy.get(elder_id).allows(note, datetime.now(UTC)):
            for row in result["successfulRecords"]:
                self._delete(elder_id, row["memoryRecordId"])
            return False
        return True

    def _delete(self, elder_id: str, record_id: str) -> None:
        self.client.delete_memory_record(
            memoryId=self.memory_id, namespace=self._namespace(elder_id), memoryRecordId=record_id
        )

    def delete(self, elder_id: str, record_id: str) -> bool:
        rows = self._rows(elder_id)
        note = next((n for n in rows if n.id == record_id), None)
        if note is None:
            return False
        stamp = datetime.now(UTC)
        self.policy.advance(elder_id, stamp, note.topic)
        for row in rows:
            if row.topic == note.topic and row.observed_at <= stamp:
                self._delete(elder_id, row.id)
        return True

    def forget(self, elder_id: str) -> int:
        stamp = datetime.now(UTC)
        self.policy.advance(elder_id, stamp)
        rows = [n for n in self._rows(elder_id) if n.observed_at <= stamp]
        for row in rows:
            self._delete(elder_id, row.id)
        return len(rows)


def make_rolling_notes(memory_id: str, region: str, policy: PolicyStore) -> RollingNotes:
    cfg = Config(
        region_name=region, connect_timeout=2, read_timeout=3, retries={"total_max_attempts": 1}
    )
    return RollingNotes(boto3.client("bedrock-agentcore", config=cfg), memory_id, policy)
