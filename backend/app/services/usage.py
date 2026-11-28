"""What one call uses, for the cost per user (M3): tokens, AgentCore turns, TTS characters, ...

Code that calls a paid service adds counters with add(); a request handler that knows the call id
wraps its work in recording(store, call_id), which saves the counters for that call (DynamoDB ADD,
so the turns of one call add up across requests and tasks) and emits them as CloudWatch metrics.
Outside recording() add() does nothing, so tests and scripts need no setup.

Counters (all numbers; never text or personal data):
  analysis_calls/_in/_out   post-call Bedrock analysis (Converse, tokens in/out)
  live_calls/_in/_out       live-turn Converse fallback (when AgentCore is not used)
  agent_calls/_ms/_in/_out  AgentCore Runtime turns (wall time; tokens when the agent reports them)
  agent_cache_read/_write   prompt-cache tokens of those turns (read 0.1x, write 1.25x input)
  guardrail_calls, guardrail_chars   Converse requests with a guardrail, characters of the reply
  tts_requests, tts_cached, tts_chars   sentences asked for, served from cache, billed characters
  stt_seconds               listening time the browser streamed to Transcribe (sent at hang-up)
"""

import logging
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Protocol

from app import metrics

log = logging.getLogger("larntorha.usage")

_current: ContextVar[dict[str, float] | None] = ContextVar("usage", default=None)


class UsageStore(Protocol):
    def add_usage(self, call_id: str, counters: Mapping[str, float]) -> None: ...
    def get_usage(self, call_id: str) -> dict[str, float]: ...


def add(**counts: float) -> None:
    current = _current.get()
    if current is None:
        return
    for name, amount in counts.items():
        if amount:
            current[name] = current.get(name, 0) + amount


def add_converse(kind: str, response: Mapping[str, Any], guardrail: bool) -> None:
    """Tokens of one Converse response; kind = "analysis" or "live"."""
    u = response.get("usage") or {}
    add(
        **{
            f"{kind}_calls": 1,
            f"{kind}_in": int(u.get("inputTokens") or 0),
            f"{kind}_out": int(u.get("outputTokens") or 0),
        }
    )
    if guardrail:
        chars = 0
        for block in response.get("output", {}).get("message", {}).get("content", []):
            if isinstance(block.get("text"), str):
                chars += len(block["text"])
            elif isinstance(block.get("toolUse"), dict):
                chars += len(str(block["toolUse"].get("input", "")))
        add(guardrail_calls=1, guardrail_chars=chars)


@contextmanager
def recording(store: UsageStore | None, call_id: str | None) -> Iterator[dict[str, float]]:
    counters: dict[str, float] = {}
    token = _current.set(counters)
    try:
        yield counters
    finally:
        _current.reset(token)
        if counters:
            for name, amount in counters.items():
                metrics.value(f"usage_{name}", amount)
            if store is not None and call_id:
                try:
                    store.add_usage(call_id, counters)
                except Exception:  # never fail a call over bookkeeping
                    log.exception("usage not saved")
