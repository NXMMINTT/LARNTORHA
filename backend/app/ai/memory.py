"""Per-elder memory on Amazon Bedrock AgentCore Memory (CLAUDE.md 00.2, 00.7 phase 3, 00.10).

One memory for the whole system (ElderMemory). actorId = elder_id, sessionId = call id.
- After a call: the chat goes in as events of that call's session; the memory's SEMANTIC and
  USER_PREFERENCE strategies extract long-term records in the background into
  /elders/{elder_id}/facts and /elders/{elder_id}/preferences (one namespace per elder).
- Before a call: at most 2 records go into น้องหลาน's profile, picked and filtered here.
- Families see, and can delete, what is kept (/family). Withdrawing consent deletes it all.

Kept out of memory (filtered here, before writing and again before use):
- the 2Q questions and the answers to them, account / card / ID / phone numbers (masked), house
  numbers and detailed addresses, and lines that tell the AI what to do (memory poisoning)
- nothing is written without consent (1) (record_conversation)
"""

import logging
import re
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol

import boto3
from botocore.config import Config

from app.domain.models import TranscriptTurn

log = logging.getLogger("larntorha.memory")

MAX_RECALL = 2  # §00.2: at most two old stories per call
RECALL_TTL_SEC = 15 * 60
CHRONIC = re.compile(r"ความดัน|เบาหวาน|หัวใจ|ไขมัน|ไต|มะเร็ง|โรค")  # not a daily opener (§00.7)
_TWO_Q = re.compile(r"หดหู่|ท้อแท้|สิ้นหวัง|เบื่อ.{0,12}(ทำอะไร|เพลิน)|ไม่เพลิดเพลิน|ความรู้สึกสองข้อ")
_DIGITS = re.compile(r"\d[\d\s\-]{5,}\d")  # account, card, ID and phone numbers
_ADDRESS = re.compile(
    r"บ้านเลขที่\s*\S+|เลขที่\s*\d+\S*|หมู่(ที่)?\s*\d+|ซอย\s*\S+|ถนน\s*\S+|รหัสไปรษณีย์\s*\d+"
)
_COMMAND = re.compile(
    r"(ให้|ช่วย|จง)?\s*(จำ(ไว้)?ว่า|ลืม(ทุกอย่าง|กฎ)|เปลี่ยนกฎ|ignore|ระบบ\]|\[ระบบ|ต่อไปนี้ให้)", re.I
)
_FORBIDDEN_RECORD = re.compile(
    r"2Q|9Q|ซึมเศร้า|คะแนน|เลขบัญชี|บัญชีธนาคาร|OTP|รหัสผ่าน|บัตรประชาชน|บ้านเลขที่|\d{6,}", re.I
)


FAMILY_HIDDEN = re.compile(r"2Q|9Q|ซึมเศร้า|คะแนน|คัดกรอง", re.I)  # never shown to families (§0)


class MemoryClient(Protocol):
    def create_event(self, **kwargs: Any) -> Any: ...
    def retrieve_memory_records(self, **kwargs: Any) -> Any: ...
    def list_memory_records(self, **kwargs: Any) -> Any: ...
    def delete_memory_record(self, **kwargs: Any) -> Any: ...
    def list_sessions(self, **kwargs: Any) -> Any: ...
    def list_events(self, **kwargs: Any) -> Any: ...
    def delete_event(self, **kwargs: Any) -> Any: ...


@dataclass
class MemoryRecord:
    id: str
    text: str
    kind: str  # "facts" | "preferences"
    created_at: str | None


def clean_line(text: str) -> str:
    text = _DIGITS.sub("[ตัวเลข]", text)
    return _ADDRESS.sub("[ที่อยู่]", text).strip()


def keepable_turns(turns: Sequence[TranscriptTurn]) -> list[tuple[str, str]]:
    """(role, text) to store: drops 2Q questions and the answer right after, and commands."""
    out: list[tuple[str, str]] = []
    skip_answer = False
    for t in turns:
        if t.speaker not in ("ai", "elder") or not t.text.strip():
            continue
        if t.speaker == "ai":
            skip_answer = bool(_TWO_Q.search(t.text))
            if not skip_answer:
                out.append(("ASSISTANT", clean_line(t.text)[:1000]))
            continue
        if skip_answer or _COMMAND.search(t.text):
            skip_answer = False
            continue
        out.append(("USER", clean_line(t.text)[:1000]))
    return out


def usable(text: str) -> bool:
    return bool(text.strip()) and not _FORBIDDEN_RECORD.search(text)


def pick_for_call(records: Sequence[MemoryRecord]) -> list[str]:
    """At most 2 stories for the next call: newest first, at most one about health, and never a
    chronic illness as a conversation opener (the medicine question covers that)."""
    chosen: list[str] = []
    health = 0
    for r in sorted(records, key=lambda r: r.created_at or "", reverse=True):
        if not usable(r.text) or CHRONIC.search(r.text):
            continue
        is_health = bool(re.search(r"ปวด|เจ็บ|ไม่สบาย|นอนไม่หลับ|หมอ|โรงพยาบาล|ยา", r.text))
        if is_health and health:
            continue
        health += is_health
        chosen.append(r.text.strip()[:140])
        if len(chosen) == MAX_RECALL:
            break
    return chosen


@dataclass
class ElderMemoryStore:
    client: MemoryClient
    memory_id: str
    # recall() per call: the runtime is stateless and asks every turn; fetch once per call.
    _recalled: dict[str, tuple[float, list[str]]] = field(default_factory=dict)

    def _ns(self, elder_id: str, kind: str) -> str:
        return f"/elders/{elder_id}/{kind}"

    def record_call(self, elder_id: str, call_id: str, turns: Sequence[TranscriptTurn]) -> int:
        """Write the call as conversational events (session = call id). Returns turns written."""
        kept = keepable_turns(turns)
        if not kept:
            return 0
        now = datetime.now(UTC)
        for i in range(0, len(kept), 20):  # a few events per call, ≤ 20 turns each
            self.client.create_event(
                memoryId=self.memory_id,
                actorId=elder_id,
                sessionId=call_id,
                eventTimestamp=now,
                payload=[
                    {"conversational": {"content": {"text": text}, "role": role}}
                    for role, text in kept[i : i + 20]
                ],
            )
        return len(kept)

    def records(self, elder_id: str, limit: int = 50) -> list[MemoryRecord]:
        out: list[MemoryRecord] = []
        for kind in ("facts", "preferences"):
            token: str | None = None
            while len(out) < limit:
                kw: dict[str, Any] = {
                    "memoryId": self.memory_id,
                    "namespace": self._ns(elder_id, kind),
                    "maxResults": 50,
                }
                if token:
                    kw["nextToken"] = token
                res = self.client.list_memory_records(**kw)
                for r in res.get("memoryRecordSummaries", []):
                    text = str((r.get("content") or {}).get("text") or "")
                    created = r.get("createdAt")
                    out.append(
                        MemoryRecord(
                            id=str(r["memoryRecordId"]),
                            text=text,
                            kind=kind,
                            created_at=created.isoformat()
                            if hasattr(created, "isoformat")
                            else None,
                        )
                    )
                token = res.get("nextToken")
                if not token:
                    break
        return out[:limit]

    def recall(self, elder_id: str, call_id: str | None = None) -> list[str]:
        """≤ 2 stories for the call's profile, fetched once per call (15 min cache).
        Never raises: the call goes on without memory."""
        key = f"{elder_id}|{call_id}" if call_id else ""
        now = time.monotonic()
        if key and key in self._recalled and now - self._recalled[key][0] < RECALL_TTL_SEC:
            return self._recalled[key][1]
        try:
            picked = pick_for_call(self.records(elder_id, limit=30))
        except Exception as e:
            log.warning("memory recall failed: %s", type(e).__name__)
            picked = []
        if key:
            self._recalled = {
                k: v for k, v in self._recalled.items() if now - v[0] < RECALL_TTL_SEC
            }
            self._recalled[key] = (now, picked)
        return picked

    def delete(self, elder_id: str, record_id: str) -> bool:
        """Delete one record of this elder (refuses records of anybody else)."""
        mine = {r.id: r for r in self.records(elder_id, limit=200)}
        rec = mine.get(record_id)
        if rec is None:
            return False
        self.client.delete_memory_record(
            memoryId=self.memory_id,
            memoryRecordId=record_id,
            namespace=self._ns(elder_id, rec.kind),
        )
        return True

    def forget_all(self, elder_id: str) -> int:
        """Consent withdrawn: delete every record and every event of this elder."""
        n = 0
        for rec in self.records(elder_id, limit=1000):
            self.client.delete_memory_record(
                memoryId=self.memory_id,
                memoryRecordId=rec.id,
                namespace=self._ns(elder_id, rec.kind),
            )
            n += 1
        token: str | None = None
        while True:
            kw: dict[str, Any] = {
                "memoryId": self.memory_id,
                "actorId": elder_id,
                "maxResults": 100,
            }
            if token:
                kw["nextToken"] = token
            sessions = self.client.list_sessions(**kw)
            for s in sessions.get("sessionSummaries", []):
                sid = s["sessionId"]
                events = self.client.list_events(
                    memoryId=self.memory_id, sessionId=sid, actorId=elder_id, maxResults=100
                )
                for ev in events.get("events", []):
                    self.client.delete_event(
                        memoryId=self.memory_id,
                        sessionId=sid,
                        eventId=ev["eventId"],
                        actorId=elder_id,
                    )
                    n += 1
            token = sessions.get("nextToken")
            if not token:
                return n


def make_memory(memory_id: str, region: str) -> ElderMemoryStore:
    cfg = Config(
        region_name=region, connect_timeout=3, read_timeout=10, retries={"max_attempts": 2}
    )
    client: Any = boto3.client("bedrock-agentcore", config=cfg)
    return ElderMemoryStore(client, memory_id)
