"""Test-day report (CLAUDE.md 00.3 phase 5, 00.8): every call of this อสม.'s elders in the last
N days with what was measured on it: length, turns, response time, errors, AI fallback, cost.

No transcript or summary. 4 Dec: each call also carries why it got its colour (the reasons
compute_status gives for that call, for the อสม. on the page only, never in the CSV, as they can
name 2Q) and the percent of the elder's lines that were misheard.
"""

from datetime import datetime, timedelta
from statistics import mean
from typing import Any

from app.domain.models import Osm
from app.domain.status import compute_status
from app.repo.base import Repo
from app.services.cost import call_cost_thb
from app.services.dashboard import visible_elders

MAX_DAYS = 30


def _pct(values: list[int], q: float) -> int | None:
    if not values:
        return None
    s = sorted(values)
    return s[min(len(s) - 1, int(len(s) * q))]


def build(repo: Repo, osm: Osm, days: int, now: datetime) -> dict[str, Any]:
    since = now - timedelta(days=max(1, min(days, MAX_DAYS)))
    rows: list[dict[str, Any]] = []
    for elder in visible_elders(repo, osm.id):
        calls = repo.list_calls(elder.id, 200)  # newest first
        for i, call in enumerate(calls):
            if call.started_at < since or call.outcome == "no_answer":
                continue
            colour = compute_status(calls[i:], [])  # this call with the ones before it
            m = call.metrics or {}
            usage = {k: float(v) for k, v in m.items() if k.startswith("u_")}
            rows.append(
                {
                    "started_at": call.started_at.isoformat(),
                    "elder_id": elder.id,
                    "elder_name": elder.name,
                    "call_id": call.id,
                    "source": "test" if call.id.startswith("demo_") else "call",
                    "duration_sec": m.get("duration_sec", call.duration_sec),
                    "turns": m.get("turns"),
                    "answer_ms": m.get("answer_ms"),
                    "fillers": m.get("v_filler", 0),
                    "topic_acks": m.get("v_ack_topic", 0),
                    "nudges": m.get("v_nudge", 0) + m.get("v_check", 0),
                    "first_ms_avg": m.get("first_ms_avg"),
                    "first_ms_p90": m.get("first_ms_p90"),
                    "full_ms_avg": m.get("full_ms_avg"),
                    "full_ms_max": m.get("full_ms_max"),
                    "errors": {k[4:]: v for k, v in m.items() if k.startswith("err_") and v},
                    "risk_level": call.analysis.risk_level if call.analysis else None,
                    "status": colour.status,
                    "color_reasons": colour.reasons,
                    "unclear_pct": call.analysis.unclear_pct if call.analysis else None,
                    # 5 Dec: lines heard per speech-to-text engine (None = not measured)
                    "stt_transcribe": m.get("stt_transcribe"),
                    "stt_webspeech": m.get("stt_webspeech"),
                    "ai_status": call.analysis.ai_status if call.analysis else None,
                    "cost_thb": round(call_cost_thb(usage), 2) if usage else None,
                }
            )
    rows.sort(key=lambda r: str(r["started_at"]), reverse=True)
    measured = [r for r in rows if r["first_ms_avg"] is not None]
    firsts = [int(r["first_ms_avg"]) for r in measured]
    errors: dict[str, int] = {}
    for r in rows:
        for k, v in r["errors"].items():
            errors[k] = errors.get(k, 0) + int(v)
    costs = [float(r["cost_thb"]) for r in rows if r["cost_thb"] is not None]
    answers = [int(r["answer_ms"]) for r in rows if r["answer_ms"] is not None]
    summary = {
        "days": max(1, min(days, MAX_DAYS)),
        "calls": len(rows),
        "test_calls": sum(1 for r in rows if r["source"] == "test"),
        "elders": len({r["elder_id"] for r in rows}),
        "avg_duration_sec": round(mean(int(r["duration_sec"]) for r in rows)) if rows else None,
        "fillers": sum(int(r["fillers"]) for r in rows),
        "topic_acks": sum(int(r["topic_acks"]) for r in rows),
        "nudges": sum(int(r["nudges"]) for r in rows),
        "answer_ms_avg": round(mean(answers)) if answers else None,
        "answer_ms_p90": _pct(answers, 0.9),
        "first_ms_avg": round(mean(firsts)) if firsts else None,
        "first_ms_p90": _pct(firsts, 0.9),
        "full_ms_avg": (
            round(mean(int(r["full_ms_avg"]) for r in measured if r["full_ms_avg"] is not None))
            if any(r["full_ms_avg"] is not None for r in measured)
            else None
        ),
        "calls_with_errors": sum(1 for r in rows if r["errors"]),
        "errors": dict(sorted(errors.items(), key=lambda kv: -kv[1])),
        "ai_fallback": sum(1 for r in rows if r["ai_status"] == "fallback"),
        "colors": {k: sum(1 for r in rows if r["status"] == k) for k in ("red", "yellow", "green")},
        "misheard_calls": sum(1 for r in rows if (r["unclear_pct"] or 0) > 0),
        # Calls that heard at least one line through each engine; unknown = not measured
        "stt_calls": {
            "transcribe": sum(1 for r in rows if r["stt_transcribe"]),
            "webspeech": sum(1 for r in rows if r["stt_webspeech"]),
            "unknown": sum(
                1 for r in rows if r["stt_transcribe"] is None and r["stt_webspeech"] is None
            ),
        },
        "cost_thb_total": round(sum(costs), 2) if costs else None,
        "cost_thb_avg": round(mean(costs), 2) if costs else None,
    }
    return {"summary": summary, "rows": rows}
