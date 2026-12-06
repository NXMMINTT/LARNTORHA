"""Conversation -> analysis -> status -> card contracts (synthetic, LLM and LINE stubbed).

This checks the shipped deterministic policy, not Bedrock's language understanding.
"""

import json
import socket
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from app.ai.analyzer import (
    AiOutput,
    AnalysisContext,
    AnalysisOutcome,
    fallback,
    merge,
    transcript_is_poor,
)
from app.auth import DUMMY_HASH
from app.config import Settings
from app.deps import Deps
from app.domain.models import (
    CallAnalysis,
    CallResult,
    Consents,
    Elder,
    Guardian,
    NineQTask,
    Osm,
    TranscriptTurn,
)
from app.domain.red_flags import check_transcript, urgent_since_ai
from app.domain.status import CARD_FOR_STATUS, compute_status
from app.repo.base import Repo
from app.services.calls import CallIn, process_call
from tests.test_api import BANNED, RecordingLine, repo  # noqa: F401

CASES_PATH = Path(__file__).parent / "fixtures" / "card_scenarios_v1.json"
CASES: list[dict[str, Any]] = json.loads(CASES_PATH.read_text(encoding="utf-8"))
NOW = datetime(2026, 12, 3, 3, tzinfo=UTC)


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def blocked(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("Scenario contracts must not make external network calls")

    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket.socket, "connect_ex", blocked)


class ScenarioAnalyzer:
    """A fixed LLM response, passed through the real merge/fallback before finalization."""

    def __init__(self, case: dict[str, Any]) -> None:
        self.case = case

    def analyze(self, turns: list[TranscriptTurn], ctx: AnalysisContext) -> AnalysisOutcome:
        rules = check_transcript(turns)
        poor = transcript_is_poor(turns)
        if self.case["mode"] == "fallback":
            return AnalysisOutcome(fallback(ctx, rules, poor, "synthetic_timeout", 0, "fixture"))
        return merge(
            AiOutput.model_validate(self.case["analysis"]),
            turns,
            ctx,
            rules,
            poor,
            "synthetic-model-response",
            0,
        )


@pytest.fixture
def contract_env(repo: Repo) -> tuple[Deps, Elder]:  # noqa: F811
    """Tiny synthetic registration: no seeded history and no actual notification recipients."""
    settings = Settings(
        _env_file=None,
        env="development",
        repo_driver="memory",
        ai_provider="fake",
        demo_mode=True,
        seed_demo=False,
        rolling_memory_enabled=True,
        elder_memory_id="",
        agentcore_runtime_arn="",
        line_channel_access_token="",
        line_channel_secret="",
        line_to_user_ids="",
        tts_provider="fake",
        escalation_lambda_arn="",
        escalation_role_arn="",
    )
    osm = Osm(
        id="osm_contract",
        name="อสม. สมมติ",
        phone="0990000091",
        tambon="ตำบลตัวอย่าง",
        password_hash=DUMMY_HASH,
        referral_code="OSM-CONTRACT",
        line_user_id="U_contract_osm",
        created_at=NOW,
    )
    repo.put_osm(osm)
    elder = Elder(
        id="eld_contract",
        name="คุณยายตัวอย่าง",
        age=75,
        phone="0990000092",
        osm_id=osm.id,
        call_time="09:00",
        plan="light",
        created_at=NOW,
        consents=Consents(
            record_conversation=True,
            family_summary=True,
            osm_share=True,
            screening_2q=False,
            given_at=NOW,
        ),
    )
    guardian = Guardian(
        id="guardian_contract",
        elder_id=elder.id,
        name="ลูกหลานสมมติ",
        phone="0990000093",
        relation="ลูก",
        line_user_id="U_contract_guardian",
        created_at=NOW,
    )
    repo.create_registration(elder, guardian)
    deps = Deps(
        settings=settings, repo=repo, analyzer=ScenarioAnalyzer(CASES[0]), line=RecordingLine()
    )
    return deps, elder


def test_card_contract_data_invariants() -> None:
    assert len(CASES) == len({case["id"] for case in CASES}) == 32
    for case in CASES:
        assert case["synthetic"] is True
        expected = case["expected"]
        assert expected["card_kind"] == CARD_FOR_STATUS[expected["status"]]
        assert expected["urgent"] == (expected["status"] == "red")
        if case["analysis"]:
            elder_text = [t["text"] for t in case["transcript"] if t["speaker"] == "elder"]
            assert all(any(e in t for t in elder_text) for e in case["analysis"]["evidence"])
        if expected["status"] == "unreachable":
            assert case["outcome"] == "no_answer"
            assert case["analysis"] is None and case["transcript"] == []


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["id"])
def test_scenario_card_pipeline(case: dict[str, Any], contract_env: tuple[Deps, Elder]) -> None:
    deps, elder = contract_env
    store = deps.repo
    elder.consents.screening_2q = case["context"]["consent_2q"]
    elder.consents.voice_confirmed_at = NOW  # 2Q is only asked after the voice confirmation
    store.update_elder_consents(elder)
    for n, previous in enumerate(case["context"]["prior_calls"], 1):
        at = NOW - timedelta(days=n)
        analysis = CallAnalysis(
            summary_family="ก่อนหน้าเล่าเรื่องเดินเล่น",
            summary_osm="ก่อนหน้าเล่าเรื่องเดินเล่น",
            risk_level="green",
            med_taken=previous.get("med_taken"),
            topics=["เดินเล่น"],
        )
        store.put_call(
            CallResult(
                id=f"previous-{n}",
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
        assert elder.osm_id
        store.put_task(
            NineQTask(
                id="contract-nine-q",
                elder_id=elder.id,
                osm_id=elder.osm_id,
                screened_at=NOW - timedelta(days=1),
                due_at=NOW + timedelta(days=6),
            )
        )
    if case["mode"] == "no_calls":
        assert compute_status([], []).status == case["expected"]["status"]
        assert case["expected"]["card_kind"] is None
        return
    deps.analyzer = ScenarioAnalyzer(case)
    request = CallIn(
        call_id=case["id"],
        elder_id=elder.id,
        started_at=NOW,
        duration_sec=60,
        outcome=case["outcome"],
        transcript=[TranscriptTurn.model_validate(t) for t in case["transcript"]],
    )
    result = process_call(deps, request, now=NOW)
    expected = case["expected"]
    assert result["risk_level"] == expected["risk_level"]
    assert result["status"] == expected["status"]
    assert result["card"] == expected["card_kind"]
    assert sorted(c["to"] for c in result["_cards"]) == sorted(expected["recipients_default"])
    family = json.dumps([c for c in result["_cards"] if c["to"] == "guardian"], ensure_ascii=False)
    assert not any(word.lower() in family.lower() for word in BANNED)
    turns = request.transcript or []
    in_call_urgent = any(
        urgent_since_ai(turns[: n + 1]) is not None
        for n, turn in enumerate(turns)
        if turn.speaker == "elder"
    )
    assert in_call_urgent is expected["urgent"]
    if case["mode"] == "analysis_merge" and case["analysis"] is not None:
        assert result["_analysis"].med_taken == case["analysis"]["med_taken"]
        assert result["_analysis"].two_q == case["analysis"]["two_q"]
    if "pending_followup_count" in expected:
        assert len(store.list_pending_followups(elder.id)) == expected["pending_followup_count"]
