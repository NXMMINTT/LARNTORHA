"""Process one finished call (CLAUDE.md §6.1). Steps run in the order the spec requires."""

import logging
import re
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from app.ai.analyzer import AnalysisContext
from app.ai.memory_notes import choose_topic
from app.deps import Deps
from app.domain.assistant_settings import voice_gender, voice_presets
from app.domain.line_cards import family_card, osm_alert
from app.domain.models import (
    CallAnalysis,
    CallOutcome,
    CallResult,
    CardKind,
    Elder,
    NineQTask,
    NotificationLog,
    PendingFollowUp,
    TranscriptTurn,
)
from app.domain.status import CARD_FOR_STATUS, compute_status, enough_history

log = logging.getLogger("larntorha.calls")


class CallIn(BaseModel):
    call_id: str = Field(min_length=1, max_length=128)
    elder_id: str = Field(min_length=1, max_length=64)
    started_at: datetime
    duration_sec: int = Field(ge=0, le=3600)
    outcome: CallOutcome
    transcript: list[TranscriptTurn] | None = Field(default=None, max_length=200)
    # Legacy fields: accepted only when ENV != production (checked in process_call).
    summary: str | None = Field(default=None, max_length=500)
    med_taken: bool | None = None
    urgent: str | None = Field(default=None, max_length=200)
    two_q_positive: bool | None = None

    @model_validator(mode="after")
    def _check(self) -> "CallIn":
        if self.started_at.tzinfo is None:
            raise ValueError("started_at must include a timezone offset")
        return self

    @property
    def has_legacy(self) -> bool:
        return any(
            v is not None for v in (self.summary, self.med_taken, self.urgent, self.two_q_positive)
        )


class CallError(Exception):
    def __init__(self, status: int, code: str, detail: Any = None) -> None:
        self.status, self.code, self.detail = status, code, detail


MOOD_TH = {"good": "ดี", "neutral": "ปกติ", "low": "ซึม/เหงา", "unclear": "ไม่ชัด"}


def history_lines(calls: list[CallResult]) -> list[str]:
    """Last 7 answered calls, one short line each, for noticing what changed (§00.7)."""
    out = []
    for c in calls[:7]:
        if c.outcome != "answered" or not c.analysis:
            continue
        med = {True: "กินยาแล้ว", False: "ยังไม่กินยา", None: "วันนี้ไม่ได้คุยเรื่องยา"}[c.med_taken]
        topics = ", ".join(c.analysis.topics) or "-"
        mood = MOOD_TH.get(c.analysis.mood, "-")
        out.append(f"{c.started_at.date().isoformat()}: เรื่อง {topics} · อารมณ์ {mood} · {med}")
    return out


def gender_for(deps: Deps, elder_id: str) -> str:
    """The voice the family picked in /family/settings: "male" (default) or "female"."""
    presets = voice_presets(deps.settings.tts_voice_presets, deps.settings.elevenlabs_voice_id)
    return voice_gender(deps.repo.get_assistant_settings(elder_id), presets)


_HEALED = re.compile(r"\s*(หายแล้ว|หายดีแล้ว|หายดี|หาย)$")


def open_topics(calls_newest_first: list[CallResult]) -> list[str]:
    """Topics of recent calls, newest first, without the ones the elder said are over (4 Dec,
    CareCall lesson: "หายแล้ว" ends that memory, no more "หายหรือยัง"). A healed topic is
    written "<อาการ>หายแล้ว" by the analysis; it drops itself and the older "<อาการ>"."""
    out: list[str] = []
    healed: list[str] = []
    for c in calls_newest_first:
        if not c.analysis:
            continue
        for t in c.analysis.topics:
            base = _HEALED.sub("", t).strip()
            if base != t.strip() and base:
                healed.append(base)
                continue
            if t in out or any(h and h in t for h in healed):
                continue
            out.append(t)
    return out


def _context(deps: Deps, elder: Elder, now: datetime | None = None) -> AnalysisContext:
    calls = deps.repo.list_calls(elder.id, 8)
    topics = open_topics(calls[:3])
    question = deps.repo.get_family_question(elder.id, bangkok_day(now or datetime.now(UTC)))
    return AnalysisContext(
        name=elder.name,
        age=elder.age,
        medications=[m.name for m in elder.medications],
        recent_topics=topics[:5],
        consent_2q=elder.consents.screening_2q,
        history=history_lines(calls),
        family_question=question,
        gender=gender_for(deps, elder.id),
    )


def bangkok_day(at: datetime) -> str:
    return (at.astimezone(UTC) + timedelta(hours=7)).date().isoformat()


def _legacy_analysis(req: CallIn, elder: Elder) -> tuple[CallAnalysis, list[str]]:
    warnings = ["legacy_fields_used"]
    two_q = "not_asked"
    if req.two_q_positive is not None:
        if elder.consents.screening_2q:
            two_q = "positive" if req.two_q_positive else "negative"
        else:
            warnings.append("ignored_2q_without_consent")
    risk: Literal["red", "yellow", "green"] = "green"
    reasons: list[str] = []
    if req.urgent:
        risk, reasons = "red", [req.urgent]
    elif two_q == "positive" or req.med_taken is False:
        risk = "yellow"
        reasons = (["2Q ผลบวก"] if two_q == "positive" else []) + (
            ["ยังไม่ได้กินยา"] if req.med_taken is False else []
        )
    summary = req.summary or "ไม่มีสรุป"
    return (
        CallAnalysis(
            summary_family=f"วันนี้คุยกับ{elder.name}แล้ว" if two_q == "positive" else summary[:300],
            summary_osm=summary,
            med_taken=req.med_taken,
            risk_level=risk,
            risk_reasons=reasons,
            urgent_reason=req.urgent,
            two_q=two_q,
            model_id="legacy",
            prompt_version="legacy",
        ),
        warnings,
    )


def process_call(deps: Deps, req: CallIn, now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now(UTC)
    repo, s = deps.repo, deps.settings

    # 1. elder exists
    elder = repo.get_elder(req.elder_id)
    if elder is None:
        raise CallError(404, "elder_not_found")

    # input shape (no Bedrock cost yet)
    turns = req.transcript or []
    if req.outcome != "no_answer" and not turns and (s.is_production or not req.has_legacy):
        raise CallError(422, "transcript_required")
    if req.has_legacy and s.is_production:
        raise CallError(422, "legacy_fields_not_allowed")

    # consent (1): no conversation is analysed or kept without it (code review S8)
    if req.outcome != "no_answer" and not elder.consents.record_conversation:
        raise CallError(403, "no_consent")

    # 2. duplicate check before calling Bedrock. A call whose cards all failed to send is
    # sent again (code review R1: before, a retry with the same call_id never sent the card).
    if repo.call_exists(req.call_id):
        saved = repo.get_call(elder.id, req.call_id)
        if saved is not None and saved.cards_pending:
            sent = _notify(deps, elder, saved)
            return {"ok": True, "duplicate": True, "resent": sent["notified"]}
        return {"ok": True, "duplicate": True}

    # 3. analysis
    warnings: list[str] = []
    analysis: CallAnalysis | None = None
    if req.outcome != "no_answer":
        if turns:
            result = deps.analyzer.analyze(turns, _context(deps, elder))
            analysis, warnings = result.analysis, result.warnings
        else:
            analysis, warnings = _legacy_analysis(req, elder)

    answered = req.outcome == "answered"
    if analysis and not answered:
        analysis.med_taken = None
    call = CallResult(
        id=req.call_id,
        elder_id=elder.id,
        started_at=req.started_at.astimezone(UTC),
        duration_sec=req.duration_sec,
        outcome=req.outcome,
        analysis=analysis,
        summary=analysis.summary_osm if analysis else None,
        med_taken=analysis.med_taken if analysis and answered else None,
        urgent_reason=analysis.urgent_reason if analysis else None,
        two_q_positive=(
            None
            if analysis is None or analysis.two_q == "not_asked"
            else analysis.two_q == "positive"
        ),
        received_at=now,
    )

    # 4. put-if-absent (concurrent duplicates)
    if not repo.put_call_if_absent(call):
        return {"ok": True, "duplicate": True}

    # 4a. transcript for the อสม. to read back (§5A.6): only when enabled and with consent (1),
    # and only for yellow and red calls (มายมิ้น 4 Dec): a green call keeps its summary only.
    risky = call.analysis is not None and call.analysis.risk_level in ("yellow", "red")
    if s.retain_transcript_days > 0 and turns and elder.consents.record_conversation and risky:
        ttl = int((now + timedelta(days=s.retain_transcript_days)).timestamp())
        repo.put_transcript(elder.id, call.id, list(turns), ttl)

    # 4b. per-elder memory (§00.10): the chat as events of this call, only with consent (1).
    # Never blocks the call: the LINE card matters more than the memory.
    if (
        not s.rolling_memory_enabled
        and deps.memory is not None
        and turns
        and elder.consents.record_conversation
    ):
        try:
            deps.memory.record_call(elder.id, call.id, turns)
        except Exception as e:
            log.warning("memory not written call=%s: %s", call.id, type(e).__name__)

    # 5. 2Q positive → one open 9Q task
    # (needs an อสม. to assess; an elder with no อสม. gets no task)
    if (
        analysis
        and analysis.two_q == "positive"
        and elder.osm_id
        and not repo.list_open_tasks(elder.id)
    ):
        repo.put_task(
            NineQTask(
                id=f"task_{secrets.token_hex(10)}",
                elder_id=elder.id,
                osm_id=elder.osm_id,
                screened_at=call.started_at,
                due_at=call.started_at + timedelta(days=7),
            )
        )

    sent = _notify(deps, elder, call)
    st, card_kind, notified, cards = sent["st"], sent["card"], sent["notified"], sent["cards"]

    # Save minimized notes after the existing notifications. Never redo analysis or enqueue audio.
    if deps.rolling is not None and elder.consents.record_conversation:
        try:
            if (
                (current := repo.get_elder(elder.id))
                and current.consents.record_conversation
                and (topic := choose_topic(call, turns))
            ):
                # Delayed finalization must not revive an earlier call after "forget".
                deps.rolling.save(elder.id, call.id, min(call.started_at, now), topic)
        except Exception as exc:
            log.warning("rolling note not saved: %s", type(exc).__name__)

    # This is for staff review only. Red escalation and 2Q/9Q keep their own paths.
    if (
        s.rolling_memory_enabled
        and answered
        and elder.consents.osm_share
        and elder.consents.record_conversation
        and analysis is not None
        and analysis.change_suggests_yellow
        and analysis.risk_level != "red"
        and not analysis.self_harm
        and not analysis.urgent_reason
        and analysis.two_q != "positive"
        and analysis.ai_status == "ok"
        and analysis.transcript_quality == "good"
    ):
        try:
            current = repo.get_elder(elder.id)
            if (
                current
                and current.consents.osm_share
                and current.consents.record_conversation
                and enough_history(repo.list_calls(elder.id, 14))
            ):
                repo.write_pending_followup(
                    PendingFollowUp(elder_id=elder.id, call_id=call.id, observed_at=now),
                    expected=None,
                )
        except Exception as exc:
            log.warning("follow-up review not saved: %s", type(exc).__name__)

    # 10. response
    return {
        "ok": True,
        "duplicate": False,
        "status": st.status,
        "reasons": st.reasons,
        "card": card_kind,
        "risk_level": analysis.risk_level if analysis else None,
        "ai_status": analysis.ai_status if analysis else None,
        "notified": notified,
        "warnings": warnings,
        "_analysis": analysis,
        "_cards": cards,
    }


def _notify(deps: Deps, elder: Elder, call: CallResult) -> dict[str, Any]:
    """Steps 6-9: status from history, then the family and อสม. cards for this call. If there
    were people to tell and no push went through, the call is marked cards_pending so that the
    same call_id sent again retries the cards."""
    repo, s = deps.repo, deps.settings
    # 6. status from history
    st = compute_status(repo.list_calls(elder.id, 14), repo.list_open_tasks(elder.id))
    card_kind = CARD_FOR_STATUS[st.status]

    # 7. guardians
    notified = 0
    targets = 0
    cards: list[dict[str, Any]] = []
    if card_kind and elder.consents.family_summary:
        msg = family_card(card_kind, elder, call, s.card_image_base_url or None)
        cards.append({"to": "guardian", "kind": card_kind, "message": msg})
        # Only the LINE accounts linked as this elder's guardians (no presenter fallback:
        # 1 Dec, one phone got every demo elder's cards).
        for user_id in guardian_lines(repo, elder, card_kind):
            targets += 1
            notified += _send(deps, elder, call.id, "guardian", card_kind, user_id, msg)

    # 8. อสม.
    if elder.osm_id and elder.consents.osm_share and st.status in ("red", "yellow", "unreachable"):
        osm = repo.get_osm(elder.osm_id)
        alert = osm_alert(
            elder, st.status, st.reasons, s.app_base_url, s.card_image_base_url or None
        )
        cards.append({"to": "osm", "kind": card_kind, "message": alert})
        if osm and osm.line_user_id and card_kind:
            targets += 1
            notified += _send(deps, elder, call.id, "osm", card_kind, osm.line_user_id, alert)

    pending = targets > 0 and notified == 0
    if pending != call.cards_pending:
        call.cards_pending = pending
        repo.put_call(call)
    return {"st": st, "card": card_kind, "notified": notified, "cards": cards}


def guardian_lines(repo: Any, elder: Elder, kind: str | None = None) -> list[str]:
    """LINE accounts that may get this elder's family cards: only guardians linked to THIS elder,
    once each, and only while the family-summary consent (2) is given (callers check it too).
    A green card skips guardians who turned it off; every other kind always goes to all."""
    if not elder.consents.family_summary:
        return []
    out: list[str] = []
    for g in repo.list_guardians(elder.id):
        if kind == "green" and not g.notify_green:
            continue
        if g.elder_id == elder.id and g.line_user_id and g.line_user_id not in out:
            out.append(g.line_user_id)
    return out


def _send(
    deps: Deps,
    elder: Elder,
    call_id: str,
    to: Literal["guardian", "osm"],
    kind: CardKind,
    user_id: str,
    message: dict[str, Any],
) -> int:
    # 9. log every send; never raise
    try:
        res = deps.line.push(user_id, [message], key_seed=f"{call_id}:{to}")
        ok, err = res.ok, res.error
    except Exception as e:  # pragma: no cover - defensive
        ok, err = False, type(e).__name__
    deps.repo.add_notification(
        NotificationLog(
            id=f"ntf_{secrets.token_hex(8)}",
            elder_id=elder.id,
            call_id=call_id,
            to=to,
            kind=kind,
            ok=ok,
            error=err,
            at=datetime.now(UTC),
        )
    )
    if not ok:
        log.warning("notify failed elder=%s call=%s to=%s", elder.id, call_id, to)
    return 1 if ok else 0
