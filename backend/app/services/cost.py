"""Cost of one call from its usage counters (services/usage.py) and the price table.

Prices: app/data/cost_prices.json (USD; "verify" marks list prices or assumptions to check against
the AWS bill). Used by scripts/cost_report.py (docs/COST.md) and the test report on the dashboard.
"""

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

PRICES = Path(__file__).resolve().parent.parent / "data" / "cost_prices.json"


@lru_cache
def load_prices(path: Path = PRICES) -> dict[str, Any]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {k: v["value"] for k, v in raw.items() if isinstance(v, dict) and "value" in v}


def call_cost(u: dict[str, float], p: dict[str, Any] | None = None) -> dict[str, float]:
    """USD per component for one call's counters (keys with or without the u_ prefix)."""
    p = p or load_prices()
    g = {k.removeprefix("u_"): float(v) for k, v in u.items()}
    inp = p["bedrock_sonnet5_input_per_mtok"] / 1e6
    out = p["bedrock_sonnet5_output_per_mtok"] / 1e6
    llm_agent = (
        g.get("agent_in", 0) * inp
        + g.get("agent_cache_read", 0) * inp * p["bedrock_cache_read_multiplier"]
        + g.get("agent_cache_write", 0) * inp * p["bedrock_cache_write_multiplier"]
        + g.get("agent_out", 0) * out
    )
    llm_other = (g.get("analysis_in", 0) + g.get("live_in", 0)) * inp + (
        g.get("analysis_out", 0) + g.get("live_out", 0)
    ) * out
    turns = g.get("agent_calls", 0) or g.get("live_calls", 0)
    wall_h = g.get("agent_ms", 0) / 3_600_000
    session_h = wall_h + p["agentcore_idle_minutes_after_call"] / 60 if g.get("agent_calls") else 0
    agentcore = (
        wall_h * p["agentcore_cpu_active_share"] * p["agentcore_vcpu_hour"]
        + session_h * p["agentcore_memory_gb"] * p["agentcore_gb_hour"]
    )
    units = max(g.get("guardrail_calls", 0), -(-g.get("guardrail_chars", 0) // 1000))
    guardrail = units * p["guardrail_policies_billed"] * p["guardrail_per_1k_text_units"] / 1000
    utterances = max(0.0, turns - 1)  # the greeting has no elder line before it
    stt_sec = max(g.get("stt_seconds", 0), utterances * p["transcribe_min_seconds_per_request"])
    stt = stt_sec / 60 * p["transcribe_streaming_per_min"]
    tts = g.get("tts_chars", 0) * p["elevenlabs_per_char"]
    return {
        "Bedrock (น้องหลานคุยสด)": llm_agent,
        "Bedrock (สรุปหลังวางสาย + สำรอง)": llm_other,
        "AgentCore Runtime": agentcore,
        "Bedrock Guardrails": guardrail,
        "Amazon Transcribe": stt,
        "ElevenLabs TTS": tts,
        "DynamoDB": p["dynamodb_per_call"],
    }


def call_cost_thb(u: dict[str, float]) -> float:
    p = load_prices()
    return float(sum(call_cost(u, p).values()) * float(p["usd_to_thb"]))
