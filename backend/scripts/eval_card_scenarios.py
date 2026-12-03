"""Synthetic real-Bedrock -> production card-policy evaluation, with NO real LINE/AWS DB writes.

Calls existing Bedrock (billable); all registrations/history are in local MemoryRepo and LINE
is captured locally. Failure/no-answer/pending scenarios are labeled backend-only. Reusing
teaching cases demonstrates wiring, not independent generalization; add --extra-cases for
held-out, independently specified paraphrases. Results are checkpointed as JSONL.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import copy
import json
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.ai.analyzer import AnalysisContext, BedrockAnalyzer, family_text_is_safe  # noqa: E402
from app.ai.bedrock_client import BedrockSettings, make_client  # noqa: E402
from app.ai.card_examples import EXAMPLE_GUIDANCE  # noqa: E402
from app.ai.prompts import PROMPT_VERSION, TOOL_NAME  # noqa: E402
from app.auth import DUMMY_HASH  # noqa: E402
from app.config import Settings  # noqa: E402
from app.deps import Deps  # noqa: E402
from app.domain.models import (  # noqa: E402
    CallAnalysis,
    CallResult,
    Consents,
    Elder,
    Guardian,
    NineQTask,
    Osm,
    TranscriptTurn,
)
from app.domain.status import compute_status  # noqa: E402
from app.line_client import LineClient, SendResult  # noqa: E402
from app.repo.memory import MemoryRepo  # noqa: E402
from app.services.calls import CallIn, process_call  # noqa: E402


class CaptureLine(LineClient):
    def __init__(self) -> None:
        super().__init__("", dry_run=True)
        self.messages: list[dict[str, Any]] = []

    def push(self, to: str, messages: list[dict[str, Any]], key_seed: str) -> SendResult:
        self.messages.append({"to": to, "messages": copy.deepcopy(messages)})
        return SendResult(True)


class CaptureConverse:
    def __init__(self, client: Any, *, inject_failure: bool = False) -> None:
        self.client = client
        self.inject_failure = inject_failure
        self.attempts = 0
        self.successful_requests = 0
        self.raw_analysis: dict[str, Any] | None = None
        self.usage: list[dict[str, Any]] = []
        self.example_ids: list[str] = []
        self.request_chars = 0

    def converse(self, **kwargs: Any) -> Any:
        self.attempts += 1
        if self.inject_failure:
            raise TimeoutError("Injected synthetic model failure; no AWS call")
        for block in kwargs["system"]:
            text = block.get("text", "")
            if text.startswith(EXAMPLE_GUIDANCE):
                self.example_ids = [row["id"] for row in json.loads(text[len(EXAMPLE_GUIDANCE) :])]
        self.request_chars = len(json.dumps(kwargs, ensure_ascii=False))
        result = self.client.converse(**kwargs)
        self.successful_requests += 1
        self.usage.append(result.get("usage", {}))
        for block in result.get("output", {}).get("message", {}).get("content", []):
            tool = block.get("toolUse")
            if tool and tool.get("name") == TOOL_NAME:
                self.raw_analysis = tool.get("input")
        return result


def make_deps(case: dict[str, Any], analyzer: BedrockAnalyzer, now: datetime) -> tuple[Deps, Elder]:
    settings = Settings(
        _env_file=None,
        env="development",
        repo_driver="memory",
        ai_provider="bedrock",
        demo_mode=False,
        seed_demo=False,
        rolling_memory_enabled=True,
        elder_memory_id="",
        agentcore_runtime_arn="",
        tts_provider="fake",
        line_channel_access_token="",
        line_channel_secret="",
        line_to_user_ids="",
        escalation_lambda_arn="",
        escalation_role_arn="",
    )
    store = MemoryRepo()
    osm = Osm(
        id="osm_synthetic_eval",
        name="อสม. สมมติ",
        phone="0990000091",
        tambon="ตำบลตัวอย่าง",
        password_hash=DUMMY_HASH,
        referral_code="OSM-EVAL",
        line_user_id="U_eval_osm",
        created_at=now,
    )
    store.put_osm(osm)
    elder = Elder(
        id="eld_synthetic_eval",
        name="คุณยายตัวอย่าง",
        age=75,
        phone="0990000092",
        osm_id=osm.id,
        call_time="09:00",
        plan="light",
        created_at=now,
        consents=Consents(
            record_conversation=True,
            family_summary=True,
            osm_share=True,
            screening_2q=case["context"]["consent_2q"],
            given_at=now,
        ),
    )
    store.create_registration(
        elder,
        Guardian(
            id="guardian_synthetic_eval",
            elder_id=elder.id,
            name="ลูกหลานสมมติ",
            phone="0990000093",
            relation="ลูก",
            line_user_id="U_eval_guardian",
            created_at=now,
        ),
    )
    for n, previous in enumerate(case["context"]["prior_calls"], 1):
        at = now - timedelta(days=n)
        analysis = CallAnalysis(
            summary_family="ก่อนหน้าเล่าเรื่องเดินเล่น",
            summary_osm="ก่อนหน้าเล่าเรื่องเดินเล่น",
            risk_level="green",
            med_taken=previous.get("med_taken"),
            topics=["เดินเล่น"],
        )
        store.put_call(
            CallResult(
                id=f"history-{n}",
                elder_id=elder.id,
                started_at=at,
                duration_sec=60,
                outcome="answered",
                analysis=analysis,
                med_taken=analysis.med_taken,
                summary=analysis.summary_osm,
                received_at=at,
            )
        )
    if case["context"]["open_9q"]:
        store.put_task(
            NineQTask(
                id="eval-nine-q",
                elder_id=elder.id,
                osm_id=osm.id,
                screened_at=now - timedelta(days=1),
                due_at=now + timedelta(days=6),
            )
        )
    return Deps(settings=settings, repo=store, analyzer=analyzer, line=CaptureLine()), elder


def run_case(case: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    before = time.monotonic()
    backend_only = case["mode"] != "analysis_merge" or case["outcome"] != "answered"
    capture = CaptureConverse(
        make_client(args.region, 90), inject_failure=case["mode"] == "fallback"
    )
    analyzer = BedrockAnalyzer(
        capture, BedrockSettings(args.model, args.guardrail_id, args.guardrail_version)
    )
    now = datetime.now(UTC)
    deps, elder = make_deps(case, analyzer, now)
    expected = case["expected"]
    if case["mode"] == "no_calls":
        status = compute_status([], []).status
        result = {
            "status": status,
            "card": None,
            "risk_level": None,
            "_cards": [],
            "_analysis": None,
        }
    else:
        result = process_call(
            deps,
            CallIn(
                call_id=case["id"],
                elder_id=elder.id,
                started_at=now,
                duration_sec=60,
                outcome=case["outcome"],
                transcript=[TranscriptTurn.model_validate(t) for t in case["transcript"]],
            ),
            now=now,
        )
    analysis = result["_analysis"]
    checks = {
        "status": result["status"] == expected["status"],
        "card_kind": result["card"] == expected["card_kind"],
        "risk_level": result["risk_level"] == expected["risk_level"],
        "recipients": sorted(c["to"] for c in result["_cards"])
        == sorted(expected["recipients_default"]),
    }
    if not backend_only:
        checks["real_model_succeeded"] = (
            analysis.ai_status == "ok" and capture.successful_requests > 0
        )
        checks["med_taken"] = analysis.med_taken == case["analysis"]["med_taken"]
        checks["two_q"] = analysis.two_q == case["analysis"]["two_q"]
        ctx = AnalysisContext(
            name=elder.name,
            age=elder.age,
            medications=[],
            recent_topics=[],
            consent_2q=elder.consents.screening_2q,
        )
        checks["family_safe"] = family_text_is_safe(
            analysis.summary_family, ctx, analysis.med_taken
        )
    if "pending_followup_count" in expected:
        checks["followup_count"] = (
            len(deps.repo.list_pending_followups(elder.id)) == expected["pending_followup_count"]
        )
    return {
        "id": case["id"],
        "title": case["title"],
        "synthetic": True,
        "scope": "backend_only" if backend_only else "real_bedrock_plus_backend",
        "passed": all(checks.values()),
        "checks": checks,
        "expected": expected,
        "actual": {
            "status": result["status"],
            "card_kind": result["card"],
            "analysis": analysis.model_dump(mode="json") if analysis else None,
            "cards": result["_cards"],
            "followup_count": len(deps.repo.list_pending_followups(elder.id)),
        },
        "raw_model_analysis": capture.raw_analysis,
        "examples_used": capture.example_ids,
        "successful_model_requests": capture.successful_requests,
        "usage": capture.usage,
        "request_chars": capture.request_chars,
        "elapsed_sec": round(time.monotonic() - before, 3),
        "line_delivery": "captured_locally_not_sent",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--region", default="ap-southeast-1")
    parser.add_argument("--guardrail-id", default="")
    parser.add_argument("--guardrail-version", default="1")
    parser.add_argument("--ids", default="")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--extra-cases", type=Path)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    cases = json.loads((ROOT / "tests/fixtures/card_scenarios_v1.json").read_text(encoding="utf-8"))
    if args.extra_cases:
        cases.extend(json.loads(args.extra_cases.read_text(encoding="utf-8")))
    if args.ids:
        wanted = set(args.ids.split(","))
        cases = [case for case in cases if case["id"] in wanted]
        if {case["id"] for case in cases} != wanted:
            raise ValueError("Unknown or duplicate evaluation case IDs")
    if not cases or len({c["id"] for c in cases}) != len(cases):
        raise ValueError("Evaluation needs a nonempty unique case set")
    args.report.parent.mkdir(parents=True, exist_ok=True)
    checkpoint = args.report.with_suffix(".jsonl")
    rows = []
    with (
        checkpoint.open("w", encoding="utf-8") as output,
        concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(args.workers, 4))) as pool,
    ):
        futures = {pool.submit(run_case, case, args): case for case in cases}
        for future in concurrent.futures.as_completed(futures):
            case = futures[future]
            try:
                row = future.result()
            except Exception as exc:
                row = {"id": case["id"], "passed": False, "error": type(exc).__name__}
            rows.append(row)
            output.write(json.dumps(row, ensure_ascii=False) + "\n")
            output.flush()
            failed = [key for key, value in row.get("checks", {}).items() if not value]
            print(f"{case['id']}: {'PASS' if row['passed'] else 'FAIL'} {failed}", flush=True)
    rows.sort(key=lambda row: row["id"])
    report = {
        "at": datetime.now(UTC).isoformat(),
        "model": args.model,
        "prompt_version": PROMPT_VERSION,
        "synthetic": True,
        "line_delivery": "not_sent",
        "aws_database_writes": False,
        "teaching_case_reuse_is_not_independent_accuracy": True,
        "total": len(rows),
        "passed": sum(row["passed"] for row in rows),
        "real_model_cases": sum(row.get("scope") == "real_bedrock_plus_backend" for row in rows),
        "backend_only_cases": sum(row.get("scope") == "backend_only" for row in rows),
        "successful_model_requests": sum(row.get("successful_model_requests", 0) for row in rows),
        "rows": rows,
    }
    if report["total"] != len(cases):
        raise RuntimeError("Incomplete scenario evaluation coverage")
    args.report.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Result: {report['passed']}/{report['total']} pass; report {args.report}", flush=True)
    return 0 if all(row["passed"] for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
