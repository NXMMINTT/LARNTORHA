"""/v1/osm/* (CLAUDE.md §6.4). All routes need the internal token; all but login need a session."""

import logging
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app import metrics
from app.auth import DUMMY_HASH, issue_session, verify_password
from app.domain.models import (
    TESTER_CONSENT_VERSION,
    TESTER_PHONE_PREFIX,
    AiFeedback,
    FeedbackReason,
    FollowUp,
    FollowUpKind,
    PendingAction,
    PendingStatus,
    TesterConsent,
)
from app.domain.osm_notice import NOTICES
from app.routers.common import DepsDep, OsmDep, client_ip, require_internal
from app.services import auto_call
from app.services import dashboard as dash
from app.services import test_report as report
from app.services.calls import bangkok_day
from app.services.consent import withdraw_record_consent

log = logging.getLogger(__name__)

router = APIRouter(prefix="/v1/osm", dependencies=[Depends(require_internal)])


class LoginIn(BaseModel):
    phone: str = Field(max_length=20)
    password: str = Field(max_length=200)


class NoteIn(BaseModel):
    note: str | None = Field(default=None, max_length=300)


@router.post("/login")
def login(body: LoginIn, request: Request, deps: DepsDep) -> dict[str, str]:
    key = f"{client_ip(request)}|{body.phone}"
    if not deps.login_limiter.allow(key):
        raise HTTPException(429, "rate_limited")
    osm = deps.repo.get_osm_by_phone(body.phone)
    ok = verify_password(body.password, osm.password_hash if osm else DUMMY_HASH)
    if osm is None or not ok:
        raise HTTPException(401, "invalid_credentials")
    # Only wrong passwords count (the demo reset no longer clears this limiter: code review S1).
    deps.login_limiter.forget(key)
    token, exp = issue_session(osm.id, deps.settings.session_secret)
    return {"session": token, "expires_at": exp.isoformat()}


@router.get("/me")
def me(osm: OsmDep) -> dict[str, Any]:
    return dash.me(osm)


@router.get("/dashboard")
def dashboard(osm: OsmDep, deps: DepsDep) -> dict[str, Any]:
    return dash.dashboard(deps.repo, osm.id)


@router.get("/daily-digest")
def daily_digest(
    osm: OsmDep,
    deps: DepsDep,
    date: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
) -> dict[str, Any]:
    return dash.daily_digest(deps.repo, osm.id, date)


@router.get("/test-report")
def test_report(
    osm: OsmDep, deps: DepsDep, days: int = Query(default=7, ge=1, le=30)
) -> dict[str, Any]:
    """Test-day report: calls, length, response time, errors and cost (numbers only)."""
    return report.build(deps.repo, osm, days, datetime.now(UTC))


@router.get("/elders/{elder_id}/daily")
def elder_daily(
    elder_id: str, osm: OsmDep, deps: DepsDep, days: int = Query(default=14, ge=1, le=60)
) -> dict[str, Any]:
    elder = dash.owned_elder(deps.repo, osm.id, elder_id)
    if elder is None:
        raise HTTPException(404, "not_found")
    return dash.elder_daily(deps.repo, elder, days)


@router.post("/calls/{elder_id}/{call_id}/resolve")
def resolve(
    elder_id: str, call_id: str, body: NoteIn, osm: OsmDep, deps: DepsDep
) -> dict[str, bool]:
    if dash.owned_elder(deps.repo, osm.id, elder_id) is None:
        raise HTTPException(404, "not_found")
    call = deps.repo.get_call(elder_id, call_id)
    if call is None:
        raise HTTPException(404, "not_found")
    if call.resolved_at is None:
        call.resolved_at = datetime.now(UTC)
        call.resolved_by = osm.id
        call.resolve_note = body.note
        deps.repo.put_call(call)
    return {"ok": True}


@router.post("/tasks/{elder_id}/{task_id}/complete")
def complete_task(
    elder_id: str, task_id: str, body: NoteIn, osm: OsmDep, deps: DepsDep
) -> dict[str, bool]:
    if dash.owned_elder(deps.repo, osm.id, elder_id) is None:
        raise HTTPException(404, "not_found")
    task = deps.repo.get_task(elder_id, task_id)
    if task is None or task.osm_id != osm.id:
        raise HTTPException(404, "not_found")
    if task.status == "open":
        task.status = "done"
        task.done_at = datetime.now(UTC)
        task.note = body.note
        deps.repo.put_task(task)
    return {"ok": True}


@router.post("/line-link-code")
def line_link_code(osm: OsmDep, deps: DepsDep) -> dict[str, str]:
    for _ in range(20):
        code = f"LTH-{secrets.randbelow(1_000_000):06d}"
        if deps.repo.get_osm_by_link_code(code) is None and (
            deps.repo.get_guardian_by_link_code(code) is None
        ):
            break
    osm.line_link_code = code
    deps.repo.put_osm(osm)
    return {"code": code}


# ---------------------------------------------------------------- อสม. tools (§00.7 phase 3)

WEEK_KINDS = ("callback", "home_visit", "refer_rpst", "call_1669")


class FeedbackIn(BaseModel):
    reason: FeedbackReason
    note: str | None = Field(default=None, max_length=200)


class FollowUpIn(BaseModel):
    kind: FollowUpKind
    note: str | None = Field(default=None, max_length=300)
    call_id: str | None = Field(default=None, max_length=80)


@router.get("/elders/{elder_id}/calls/{call_id}/transcript")
def transcript(elder_id: str, call_id: str, osm: OsmDep, deps: DepsDep) -> dict[str, Any]:
    """Read a call back (only kept when RETAIN_TRANSCRIPT_DAYS > 0 and consent (1))."""
    if dash.owned_elder(deps.repo, osm.id, elder_id) is None:
        raise HTTPException(404, "not_found")
    call = deps.repo.get_call(elder_id, call_id)
    if call is None:
        raise HTTPException(404, "not_found")
    turns = deps.repo.get_transcript(elder_id, call_id)
    if turns is not None:
        # Who read which call, ids only (มายมิ้น 4 Dec: log every read of a conversation).
        log.info("transcript_read osm=%s elder=%s call=%s", osm.id, elder_id, call_id)
        metrics.count("transcript_read")
    return {
        "retained": turns is not None,
        "retain_days": deps.settings.retain_transcript_days,
        # which call this is (review 2026-12-05: the page had no date, time or length)
        "started_at": call.started_at.isoformat(),
        "duration_sec": call.duration_sec,
        "risk_level": call.analysis.risk_level if call.analysis else None,
        "turns": [{"speaker": t.speaker, "text": t.text} for t in turns or []],
    }


@router.post("/calls/{elder_id}/{call_id}/feedback")
def ai_feedback(
    elder_id: str, call_id: str, body: FeedbackIn, osm: OsmDep, deps: DepsDep
) -> dict[str, bool]:
    """ "AI สรุปไม่ตรง": wrong level, wrong summary or misheard (kept on the call, counted)."""
    if dash.owned_elder(deps.repo, osm.id, elder_id) is None:
        raise HTTPException(404, "not_found")
    call = deps.repo.get_call(elder_id, call_id)
    if call is None:
        raise HTTPException(404, "not_found")
    call.ai_feedback = AiFeedback(
        reason=body.reason, note=body.note, at=datetime.now(UTC), by=osm.id
    )
    deps.repo.put_call(call)
    metrics.count("ai_feedback", reason=body.reason)
    return {"ok": True}


@router.post("/elders/{elder_id}/followups")
def add_followup(elder_id: str, body: FollowUpIn, osm: OsmDep, deps: DepsDep) -> dict[str, Any]:
    if dash.owned_elder(deps.repo, osm.id, elder_id) is None:
        raise HTTPException(404, "not_found")
    f = FollowUp(
        id=f"fu_{secrets.token_hex(8)}",
        elder_id=elder_id,
        osm_id=osm.id,
        kind=body.kind,
        note=body.note,
        call_id=body.call_id,
        at=datetime.now(UTC),
    )
    deps.repo.add_followup(f)
    return {"ok": True, "followup": f.model_dump(mode="json")}


@router.get("/elders/{elder_id}/followups")
def list_followups(
    elder_id: str, osm: OsmDep, deps: DepsDep, days: int = Query(default=30, ge=1, le=90)
) -> dict[str, Any]:
    if dash.owned_elder(deps.repo, osm.id, elder_id) is None:
        raise HTTPException(404, "not_found")
    since = datetime.now(UTC) - timedelta(days=days)
    pending = (
        deps.repo.list_pending_followups(elder_id) if deps.settings.rolling_memory_enabled else []
    )
    return {
        "followups": [f.model_dump(mode="json") for f in deps.repo.list_followups(elder_id, since)],
        "pending": [
            f.model_dump(mode="json")
            for f in sorted(pending, key=lambda f: f.observed_at, reverse=True)
        ],
    }


class PendingActionIn(BaseModel):
    action: PendingAction


PENDING_TRANSITIONS: dict[tuple[PendingStatus, PendingAction], PendingStatus] = {
    ("needs_review", "confirm"): "open",
    ("needs_review", "cancel"): "cancelled",
    ("open", "complete"): "done",
    ("open", "cancel"): "cancelled",
}


@router.post("/elders/{elder_id}/followup-review/{call_id}")
def update_followup_review(
    elder_id: str, call_id: str, body: PendingActionIn, osm: OsmDep, deps: DepsDep
) -> dict[str, Any]:
    if not deps.settings.rolling_memory_enabled or not dash.owned_elder(
        deps.repo, osm.id, elder_id
    ):
        raise HTTPException(404, "not_found")
    item = deps.repo.get_pending_followup(elder_id, call_id)
    if item is None:
        raise HTTPException(404, "not_found")
    status = PENDING_TRANSITIONS.get((item.status, body.action))
    if status is None:
        raise HTTPException(409, "invalid_transition")
    successor = item.model_copy(
        update={
            "status": status,
            "updated_at": datetime.now(UTC),
            "updated_by": osm.id,
        }
    )
    if not deps.repo.write_pending_followup(successor, expected=item.status):
        raise HTTPException(409, "stale_review")
    return {"status": successor.status}


@router.get("/followups/weekly")
def weekly_followups(osm: OsmDep, deps: DepsDep) -> dict[str, Any]:
    """This week's (Mon-Sun, Bangkok) follow-ups of this อสม. by type, and last week's."""
    now = datetime.now(UTC)
    local = now + timedelta(hours=7)
    week_start = (local - timedelta(days=local.weekday())).replace(
        hour=0, minute=0, second=0, microsecond=0
    ) - timedelta(hours=7)
    last_start = week_start - timedelta(days=7)
    this_week = dict.fromkeys(WEEK_KINDS, 0)
    last_week = dict.fromkeys(WEEK_KINDS, 0)
    feedback = 0
    for e in dash.visible_elders(deps.repo, osm.id):
        for f in deps.repo.list_followups(e.id, last_start):
            if f.osm_id != osm.id:
                continue
            (this_week if f.at >= week_start else last_week)[f.kind] += 1
        feedback += sum(
            1
            for c in deps.repo.list_calls(e.id, 30)
            if c.ai_feedback and c.ai_feedback.at >= week_start
        )
    return {
        "week_start": week_start.isoformat(),
        "this_week": this_week,
        "last_week": last_week,
        "ai_feedback_this_week": feedback,
    }


# ---------------------------------------------------------------- tester consent (§00.3 phase 5)


class TesterConsentIn(BaseModel):
    agree: bool
    contact_ok: bool = False


def is_tester(osm: Any) -> bool:
    return str(osm.phone).startswith(TESTER_PHONE_PREFIX)


@router.get("/tester-consent")
def get_tester_consent(osm: OsmDep, deps: DepsDep) -> dict[str, Any]:
    c = deps.repo.get_tester_consent(osm.id)
    active = c is not None and c.withdrawn_at is None and c.version == TESTER_CONSENT_VERSION
    return {
        "is_tester": is_tester(osm),
        "version": TESTER_CONSENT_VERSION,
        "consented": active,
        "given_at": c.given_at.isoformat() if c and active else None,
        "contact_ok": bool(c and active and c.contact_ok),
    }


@router.post("/tester-consent")
def post_tester_consent(body: TesterConsentIn, osm: OsmDep, deps: DepsDep) -> dict[str, bool]:
    if not body.agree:
        raise HTTPException(422, "consent_required")
    deps.repo.put_tester_consent(
        TesterConsent(osm_id=osm.id, contact_ok=body.contact_ok, given_at=datetime.now(UTC))
    )
    return {"ok": True}


@router.delete("/tester-consent")
def withdraw_tester_consent(osm: OsmDep, deps: DepsDep) -> dict[str, bool]:
    """Withdraw: recorded here; the team then deletes the tester's data with
    scripts/delete_tester.py (one command)."""
    c = deps.repo.get_tester_consent(osm.id)
    if c is not None and c.withdrawn_at is None:
        c.withdrawn_at = datetime.now(UTC)
        deps.repo.put_tester_consent(c)
        metrics.count("tester_consent_withdrawn")
    return {"ok": True}


# ---------------------------------------------------------------- call in LINE (§00.1)


@router.post("/elders/{elder_id}/line-link-code")
def elder_line_link_code(elder_id: str, osm: OsmDep, deps: DepsDep) -> dict[str, str]:
    """A one-time code (7 days) the elder types in the OA chat to receive "น้องหลานโทรมา"."""
    elder = dash.owned_elder(deps.repo, osm.id, elder_id)
    if elder is None or not elder.consents.record_conversation:
        raise HTTPException(404, "not_found")
    code = f"LTE-{secrets.randbelow(1_000_000):06d}"
    expires = datetime.now(UTC) + timedelta(days=7)
    deps.repo.put_elder_link_code(elder_id, code, expires)
    return {"code": code, "expires_at": expires.isoformat()}


@router.get("/elders/{elder_id}/line")
def elder_line(elder_id: str, osm: OsmDep, deps: DepsDep) -> dict[str, Any]:
    elder = dash.owned_elder(deps.repo, osm.id, elder_id)
    if elder is None:
        raise HTTPException(404, "not_found")
    return {
        "linked": deps.repo.get_elder_line(elder_id) is not None,
        "liff": bool(deps.settings.liff_id),
        # calls by themselves at call_time (4 Dec); off by default for the demo account
        "auto_call": auto_call.auto_on(deps, elder),
        "call_time": elder.call_time,
    }


class NoticeIn(BaseModel):
    key: str | None = Field(default=None, max_length=20)


@router.get("/notice")
def get_notice(osm: OsmDep, deps: DepsDep) -> dict[str, Any]:
    """Today's notice for the elders of this อสม. and the ready-made choices (4 Dec)."""
    day = bangkok_day(datetime.now(UTC))
    return {
        "day": day,
        "key": deps.repo.get_osm_notice(osm.id, day),
        "choices": [{"key": k, "label": v[0], "text": v[1]} for k, v in NOTICES.items()],
    }


@router.put("/notice")
def put_notice(body: NoticeIn, osm: OsmDep, deps: DepsDep) -> dict[str, Any]:
    if body.key is not None and body.key not in NOTICES:
        raise HTTPException(422, "unknown_notice")
    day = bangkok_day(datetime.now(UTC))
    deps.repo.put_osm_notice(osm.id, day, body.key)
    metrics.count("osm_notice_set", notice=body.key or "none")
    return {"ok": True, "day": day, "key": body.key}


class AutoCallIn(BaseModel):
    enabled: bool


@router.post("/elders/{elder_id}/auto-call")
def elder_auto_call(elder_id: str, body: AutoCallIn, osm: OsmDep, deps: DepsDep) -> dict[str, Any]:
    """Turn calls by themselves at call_time on or off for one elder (Dashboard switch)."""
    elder = dash.owned_elder(deps.repo, osm.id, elder_id)
    if elder is None or not elder.consents.record_conversation:
        raise HTTPException(404, "not_found")
    auto_call.set_auto(deps, elder, body.enabled, "osm")
    return {"ok": True, "auto_call": body.enabled}


def ring_message(name: str, liff_id: str) -> dict[str, Any]:
    url = f"https://liff.line.me/{liff_id}/call"
    return {
        "type": "flex",
        "altText": "น้องหลานโทรมา 📞 กดเพื่อรับสาย",
        "contents": {
            "type": "bubble",
            "body": {
                "type": "box",
                "layout": "vertical",
                "spacing": "md",
                "contents": [
                    {"type": "text", "text": "📞 น้องหลานโทรมา", "weight": "bold", "size": "xxl"},
                    {
                        "type": "text",
                        "text": f"สวัสดี{name} กดปุ่มสีเขียวเพื่อรับสาย",
                        "wrap": True,
                        "size": "lg",
                    },
                    {
                        "type": "text",
                        "text": "น้องหลานเป็นผู้ช่วย AI · ฉุกเฉินโทร 1669",
                        "size": "sm",
                        "color": "#64748b",
                        "wrap": True,
                    },
                ],
            },
            "footer": {
                "type": "box",
                "layout": "vertical",
                "contents": [
                    {
                        "type": "button",
                        "style": "primary",
                        "color": "#16a34a",
                        "height": "md",
                        "action": {"type": "uri", "label": "รับสาย", "uri": url},
                    },
                ],
            },
        },
    }


@router.post("/elders/{elder_id}/ring")
def ring(elder_id: str, osm: OsmDep, deps: DepsDep) -> dict[str, Any]:
    """Send "น้องหลานโทรมา" to the elder's linked LINE (the call opens in LIFF)."""
    elder = dash.owned_elder(deps.repo, osm.id, elder_id)
    if elder is None or not elder.consents.record_conversation:
        raise HTTPException(404, "not_found")
    to = deps.repo.get_elder_line(elder_id)
    if to is None:
        raise HTTPException(409, "elder_line_not_linked")
    if not deps.settings.liff_id:
        raise HTTPException(503, "liff_not_configured")
    seed = f"ring_{elder_id}_{datetime.now(UTC):%Y%m%d%H%M}"  # one push per minute at most
    sent = deps.line.push(to, [ring_message(elder.name, deps.settings.liff_id)], seed)
    metrics.count("ring_sent", ok=str(sent.ok))
    if not sent.ok:
        raise HTTPException(502, "line_push_failed")
    return {"ok": True}


class WithdrawIn(BaseModel):
    confirm: Literal[True]  # the page asked twice; the request must say so


@router.post("/elders/{elder_id}/withdraw-consent")
def withdraw_consent(elder_id: str, body: WithdrawIn, osm: OsmDep, deps: DepsDep) -> dict[str, Any]:
    """Consent (1) withdrawn by the อสม. who looks after the elder (Mymint, 3 Dec)."""
    elder = dash.owned_elder(deps.repo, osm.id, elder_id)
    if elder is None:
        raise HTTPException(404, "not_found")
    out = withdraw_record_consent(deps, elder, "osm", osm.id)
    return {**out, "withdrawn_at": out["withdrawn_at"].isoformat()}
