"""Memory across days for each elder, in AgentCore Memory (ElderMemory, short-term events only, no LLM extraction).

After each call the app saves ONE event per elder: the date, the call summary story, the medicine answer, whether the
elder felt low, whether the weekly screening was asked, and the status. The next call reads them back, so the agent
can say "เมื่อวานคุณยายเล่าว่า..." and the 🟡 rules (missed medicine 3 days in a row, low mood 3 days in a row,
screening every 7 days) count real days instead of only the seed data.

What is never stored (product.md): the conversation itself, screening answers or results, medicine names or doses.
Nothing is stored unless the elder consented to recording the conversation (consent.record_audio).
Events expire after 30 days (agentcore.json). Seed data only until Gate G5.
"""
import json
import logging
import os
from datetime import datetime, timezone

REGION = "ap-southeast-1"
MEMORY_ENV = "MEMORY_ELDERMEMORY_ID"  # set on the runtime by `agentcore deploy`
HISTORY_SESSION = "daily-calls"  # one memory session per elder holds every finished call, oldest first
MAX_EVENTS = 100

log = logging.getLogger(__name__)


class ElderMemory:
    def __init__(self, memory_id: str, client=None):
        if client is None:
            import boto3
            from botocore.config import Config

            client = boto3.client("bedrock-agentcore", region_name=REGION,
                                  config=Config(connect_timeout=3, read_timeout=5, retries={"total_max_attempts": 2}))
        self.memory_id, self.client = memory_id, client

    def load(self, elder_id: str) -> list[dict]:
        """This elder's past calls, oldest first."""
        records = []
        pages = self.client.get_paginator("list_events").paginate(
            memoryId=self.memory_id, actorId=elder_id, sessionId=HISTORY_SESSION, includePayloads=True,
            PaginationConfig={"MaxItems": MAX_EVENTS})
        for page in pages:
            for event in page.get("events", []):
                for part in event.get("payload", []):
                    record = parse_record(part.get("blob"))
                    if record is not None:
                        records.append((event["eventTimestamp"], record))
        return [record for _, record in sorted(records, key=lambda r: r[0])]

    def save(self, elder_id: str, record: dict) -> None:
        # Stored as JSON text: a dict blob comes back from ListEvents as "{key=value, ...}" text, which loses types.
        self.client.create_event(memoryId=self.memory_id, actorId=elder_id, sessionId=HISTORY_SESSION,
                                 eventTimestamp=datetime.now(timezone.utc),
                                 payload=[{"blob": json.dumps(record, ensure_ascii=False)}])


def parse_record(blob) -> dict | None:
    """One saved call, or None if the event is not one (or was saved in an older format)."""
    if isinstance(blob, dict):
        return blob
    if isinstance(blob, str):
        try:
            value = json.loads(blob)
        except ValueError:
            return None
        return value if isinstance(value, dict) else None
    return None


def from_env() -> ElderMemory | None:
    """The memory the runtime was deployed with, or None (local runs without it use the seed data only)."""
    memory_id = os.environ.get(MEMORY_ENV, "")
    return ElderMemory(memory_id) if memory_id else None


def load_history(memory: ElderMemory | None, elder_id: str) -> tuple[list[dict], str]:
    """(past calls, what happened). A memory error never stops the call: it goes ahead on the seed data."""
    if memory is None:
        return [], "off"
    try:
        return memory.load(elder_id), "loaded"
    except Exception as err:  # the call must still happen; the page shows the reason
        log.warning("memory load failed for %s: %s", elder_id, err)
        return [], f"error: {type(err).__name__}"


def save_call(memory: ElderMemory | None, elder: dict, record: dict) -> str:
    """Save one finished call if the elder consented. Returns what happened, for the page."""
    if memory is None:
        return "off"
    if not elder.get("consent", {}).get("record_audio"):
        return "not saved: no consent to record the conversation"
    try:
        memory.save(elder["id"], record)
        return "saved"
    except Exception as err:
        log.warning("memory save failed for %s: %s", elder["id"], err)
        return f"error: {type(err).__name__}"
