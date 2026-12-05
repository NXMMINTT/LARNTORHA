"""/v1/family/* — guardian dashboard via LINE Login (LIFF). Needs the internal token (Next.js only).

Login: the LIFF ID token is verified with LINE, its `sub` (LINE userId) must belong to a linked
guardian. The session carries only that userId; the backend finds the elders itself.
"""

from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.ai.memory import CHRONIC, FAMILY_HIDDEN, MemoryRecord, usable
from app.ai.memory_notes import Note
from app.auth import issue_family_session, verify_family_session
from app.domain.assistant_settings import DIALECT_TH, AssistantSettings, voice_presets
from app.domain.family_question import check_question
from app.domain.models import Guardian
from app.routers.common import DepsDep, client_ip, require_internal
from app.services import auto_call
from app.services.calls import bangkok_day
from app.services.consent import withdraw_record_consent
from app.services.family import family_daily, family_dashboard, linked_elders
from app.services.registration import CALL_TIMES

router = APIRouter(prefix="/v1/family", dependencies=[Depends(require_internal)])


class FamilyLoginIn(BaseModel):
    id_token: str = Field(min_length=1, max_length=4000)


def current_line_user(deps: DepsDep, authorization: Annotated[str | None, Header()] = None) -> str:
    token = (authorization or "").removeprefix("Bearer ").strip()
    user = verify_family_session(token, deps.settings.session_secret) if token else None
    if user is None:
        raise HTTPException(401, "unauthorized")
    return user


@router.post("/login")
def login(body: FamilyLoginIn, request: Request, deps: DepsDep) -> dict[str, str]:
    if not deps.login_limiter.allow(f"{client_ip(request)}|family"):
        raise HTTPException(429, "rate_limited")
    user = deps.line.verify_id_token(body.id_token, deps.settings.line_login_channel_id)
    if user is None:
        raise HTTPException(401, "invalid_id_token")
    if not linked_elders(deps.repo, user):
        raise HTTPException(403, "not_linked")
    token, exp = issue_family_session(user, deps.settings.session_secret)
    return {"session": token, "expires_at": exp.isoformat()}


@router.get("/dashboard")
def dashboard(deps: DepsDep, user: Annotated[str, Depends(current_line_user)]) -> dict[str, Any]:
    return family_dashboard(deps.repo, user)


@router.get("/daily")
def daily(
    deps: DepsDep,
    user: Annotated[str, Depends(current_line_user)],
    date: Annotated[str | None, Query(pattern=r"^\d{4}-\d{2}-\d{2}$")] = None,
    elder: Annotated[str | None, Query(max_length=64)] = None,
) -> dict[str, Any]:
    try:
        if date is not None:
            datetime.fromisoformat(date)
    except ValueError as e:
        raise HTTPException(422, "invalid_date") from e
    return family_daily(deps.repo, user, date, elder)


@router.get("/memories")
def memories(deps: DepsDep, user: Annotated[str, Depends(current_line_user)]) -> dict[str, Any]:
    """§00.2 / 00.7: what น้องหลาน remembers about each elder this guardian is linked to."""
    out = []
    for elder in linked_elders(deps.repo, user):
        records: list[Note | MemoryRecord] = []
        if elder.consents.record_conversation:
            if deps.settings.rolling_memory_enabled:
                records.extend(deps.rolling.read(elder.id) if deps.rolling else [])
            elif deps.memory:
                records.extend(deps.memory.records(elder.id, limit=100))
        # §0: nothing about 2Q / depression ever reaches the family; "delete all" still removes it.
        shown = [r for r in records if not FAMILY_HIDDEN.search(r.text)]
        out.append(
            {
                "elder_id": elder.id,
                "elder_name": elder.name,
                "enabled": bool(deps.rolling or deps.memory) and elder.consents.record_conversation,
                "records": [
                    {
                        "id": r.id,
                        "text": r.text,
                        "kind": r.kind,
                        "created_at": r.created_at,
                        "used_in_calls": usable(r.text) and not CHRONIC.search(r.text),
                    }
                    for r in shown
                ],
                "hidden": len(records) - len(shown),
            }
        )
    return {"elders": out}


@router.delete("/memories/{elder_id}/{record_id}")
def delete_memory(
    elder_id: str,
    record_id: str,
    deps: DepsDep,
    user: Annotated[str, Depends(current_line_user)],
) -> dict[str, bool]:
    if deps.memory is None or elder_id not in {e.id for e in linked_elders(deps.repo, user)}:
        raise HTTPException(404, "not_found")
    deleted = deps.rolling.delete(elder_id, record_id) if deps.rolling else False
    if not deleted and not deps.memory.delete(elder_id, record_id):
        raise HTTPException(404, "not_found")
    return {"ok": True}


@router.delete("/memories/{elder_id}")
def delete_all_memories(
    elder_id: str, deps: DepsDep, user: Annotated[str, Depends(current_line_user)]
) -> dict[str, Any]:
    """Delete everything kept about this elder (records and the call events they came from)."""
    if deps.memory is None or elder_id not in {e.id for e in linked_elders(deps.repo, user)}:
        raise HTTPException(404, "not_found")
    notes_deleted = deps.rolling.forget(elder_id) if deps.rolling else 0
    return {"ok": True, "deleted": notes_deleted + deps.memory.forget_all(elder_id)}


class QuestionIn(BaseModel):
    elder_id: str = Field(min_length=1, max_length=64)
    text: str = Field(min_length=1, max_length=400)


@router.post("/question")
def ask_question(
    body: QuestionIn, deps: DepsDep, user: Annotated[str, Depends(current_line_user)]
) -> dict[str, Any]:
    """The family's question of the day (one per elder per day), asked in the next call."""
    elder = next((e for e in linked_elders(deps.repo, user) if e.id == body.elder_id), None)
    if elder is None:
        raise HTTPException(404, "not_found")
    text, why = check_question(body.text)
    if text is None:
        raise HTTPException(422, why)
    guardian = next(g for g in deps.repo.list_guardians(elder.id) if g.line_user_id == user)
    day = bangkok_day(datetime.now(UTC))
    if not deps.repo.put_family_question(elder.id, day, text, guardian.id):
        raise HTTPException(409, "already_asked_today")
    return {"ok": True, "day": day, "text": text}


@router.get("/question/{elder_id}")
def today_question(
    elder_id: str, deps: DepsDep, user: Annotated[str, Depends(current_line_user)]
) -> dict[str, Any]:
    if elder_id not in {e.id for e in linked_elders(deps.repo, user)}:
        raise HTTPException(404, "not_found")
    day = bangkok_day(datetime.now(UTC))
    return {"day": day, "text": deps.repo.get_family_question(elder_id, day)}


@router.get("/settings/{elder_id}")
def get_settings(
    elder_id: str, deps: DepsDep, user: Annotated[str, Depends(current_line_user)]
) -> dict[str, Any]:
    """§00.7: what the family set for the assistant, and the choices they have."""
    if elder_id not in {e.id for e in linked_elders(deps.repo, user)}:
        raise HTTPException(404, "not_found")
    current = deps.repo.get_assistant_settings(elder_id) or AssistantSettings()
    voices = voice_presets(deps.settings.tts_voice_presets, deps.settings.elevenlabs_voice_id)
    elder = deps.repo.get_elder(elder_id)
    c = elder.consents if elder else None
    at = c.record_withdrawn_at if c else None
    return {
        "consent": {
            "record": bool(c and c.record_conversation),
            "withdrawn_at": at.isoformat() if at else None,
            # the role only ("guardian" / "osm"), never whose account
            "withdrawn_by": ((c.record_withdrawn_by or "").split(":")[0] or None) if c else None,
        },
        "settings": current.model_dump(),
        "voices": [
            {"key": k, "label": v["label"], "gender": v["gender"]} for k, v in voices.items()
        ],
        "dialects": [{"key": k, "label": v} for k, v in DIALECT_TH.items()],
        # When น้องหลาน calls by itself (4 Dec): the time and the on/off switch
        "call_time": elder.call_time if elder else None,
        "auto_call": auto_call.auto_on(deps, elder) if elder else False,
        "call_times": sorted(CALL_TIMES),
        # This LINE account's own notification setting (5 Dec)
        "notify_green": all(g.notify_green for g in _my_guardians(deps, user, elder_id)),
    }


def _my_guardians(deps: Any, user: str, elder_id: str) -> list[Guardian]:
    return [g for g in deps.repo.list_guardians_by_line_user(user) if g.elder_id == elder_id]


class NotifyIn(BaseModel):
    notify_green: bool


@router.put("/notify/{elder_id}")
def put_notify(
    elder_id: str,
    body: NotifyIn,
    deps: DepsDep,
    user: Annotated[str, Depends(current_line_user)],
) -> dict[str, Any]:
    """LINE menu "ตั้งค่าการแจ้งเตือน" (5 Dec): this LINE account only, never other guardians.
    Only the green card can be turned off; red, follow-up and unreachable are always sent."""
    if elder_id not in {e.id for e in linked_elders(deps.repo, user)}:
        raise HTTPException(404, "not_found")
    for g in _my_guardians(deps, user, elder_id):
        if g.notify_green != body.notify_green:
            g.notify_green = body.notify_green
            deps.repo.put_guardian(g)
    return {"ok": True, "notify_green": body.notify_green}


@router.put("/settings/{elder_id}")
def put_settings(
    elder_id: str,
    body: AssistantSettings,
    deps: DepsDep,
    user: Annotated[str, Depends(current_line_user)],
) -> dict[str, Any]:
    if elder_id not in {e.id for e in linked_elders(deps.repo, user)}:
        raise HTTPException(404, "not_found")
    voices = voice_presets(deps.settings.tts_voice_presets, deps.settings.elevenlabs_voice_id)
    if body.voice not in voices:
        raise HTTPException(422, "unknown_voice")
    deps.repo.put_assistant_settings(elder_id, body)
    return {"ok": True, "settings": body.model_dump()}


class CallTimeIn(BaseModel):
    call_time: str = Field(pattern=r"^\d{2}:\d{2}$")
    auto_call: bool


@router.put("/call-time/{elder_id}")
def put_call_time(
    elder_id: str,
    body: CallTimeIn,
    deps: DepsDep,
    user: Annotated[str, Depends(current_line_user)],
) -> dict[str, Any]:
    """The family sets when น้องหลาน calls by itself, and turns it on or off (4 Dec)."""
    elders = {e.id: e for e in linked_elders(deps.repo, user)}
    elder = elders.get(elder_id)
    if elder is None:
        raise HTTPException(404, "not_found")
    if body.call_time not in CALL_TIMES:
        raise HTTPException(422, "bad_call_time")
    if body.call_time != elder.call_time:
        deps.repo.update_elder_call_time(elder_id, body.call_time)
    auto_call.set_auto(deps, elder, body.auto_call, "family")
    return {"ok": True, "call_time": body.call_time, "auto_call": body.auto_call}


class WithdrawIn(BaseModel):
    confirm: Literal[True]  # the page asked twice; the request must say so


@router.post("/elders/{elder_id}/withdraw-consent")
def withdraw_consent(
    elder_id: str,
    body: WithdrawIn,
    deps: DepsDep,
    user: Annotated[str, Depends(current_line_user)],
) -> dict[str, Any]:
    """Consent (1) withdrawn by a guardian (Mymint, 3 Dec): calls stop, conversation deleted."""
    elder = next((e for e in linked_elders(deps.repo, user) if e.id == elder_id), None)
    if elder is None:
        raise HTTPException(404, "not_found")
    guardian = next((g for g in deps.repo.list_guardians(elder_id) if g.line_user_id == user), None)
    out = withdraw_record_consent(deps, elder, "guardian", guardian.id if guardian else "unknown")
    return {**out, "withdrawn_at": out["withdrawn_at"].isoformat()}
