"""/v1/elder/* — the call in LINE for the elder (§00.1: "น้องหลานโทรมา" -> full-screen call in LIFF).

The elder opens the LIFF page from the LINE message; LINE's ID token proves who they are and must
belong to an elder whose LINE is linked (code LTE-xxxxxx from the อสม.) with consent (1).
Everything after that is the same pipeline as /call: the turns, the voice, the red alert during
the call, the summary at hang-up. Needs the internal token (Next.js only), rate limited per elder.
"""

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from app import metrics
from app.auth import issue_elder_session, verify_elder_session
from app.domain.models import Elder, TranscriptTurn
from app.routers import demo
from app.routers.common import DepsDep, client_ip, require_internal
from app.services import auto_call

log = logging.getLogger(__name__)

router = APIRouter(prefix="/v1/elder", dependencies=[Depends(require_internal)])

CALL_ID = Field(min_length=8, max_length=48, pattern=r"^[A-Za-z0-9_-]+$")


class LoginIn(BaseModel):
    id_token: str = Field(min_length=1, max_length=4000)


def current_elder(
    request: Request, deps: DepsDep, authorization: Annotated[str | None, Header()] = None
) -> Elder:
    token = (authorization or "").removeprefix("Bearer ").strip()
    elder_id = verify_elder_session(token, deps.settings.session_secret) if token else None
    elder = deps.repo.get_elder(elder_id) if elder_id else None
    if elder is None or not elder.consents.record_conversation:
        raise HTTPException(401, "unauthorized")
    # The hang-up (/calls) is not counted: its summary must never get a 429 (code review R9).
    if not request.url.path.endswith("/calls") and not deps.demo_limiter.allow(f"elder:{elder.id}"):
        metrics.count("rate_limited", route="elder")
        raise HTTPException(429, "rate_limited")
    return elder


ElderDep = Annotated[Elder, Depends(current_elder)]


@router.post("/login")
def login(body: LoginIn, request: Request, deps: DepsDep) -> dict[str, str]:
    if not deps.login_limiter.allow(f"{client_ip(request)}|elder"):
        raise HTTPException(429, "rate_limited")
    user = deps.line.verify_id_token(body.id_token, deps.settings.line_login_channel_id)
    if user is None:
        raise HTTPException(401, "invalid_id_token")
    elder_id = deps.repo.get_elder_by_line(user)
    elder = deps.repo.get_elder(elder_id) if elder_id else None
    if elder is None:
        raise HTTPException(403, "not_linked")
    if not elder.consents.record_conversation:
        raise HTTPException(403, "no_consent")
    token, exp = issue_elder_session(elder.id, deps.settings.session_secret)
    return {"session": token, "expires_at": exp.isoformat(), "name": elder.name}


@router.get("/me")
def me(elder: ElderDep) -> dict[str, str]:
    return {"id": elder.id, "name": elder.name}


@router.post("/stt/session", response_model=None)
def stt_session(elder: ElderDep, deps: DepsDep) -> dict[str, str | int] | JSONResponse:
    return demo.stt_session(deps)


class TurnIn(BaseModel):
    call_id: str = CALL_ID
    history: list[TranscriptTurn] = Field(default_factory=list, max_length=60)


@router.post("/live/turn")
def live_turn(body: TurnIn, elder: ElderDep, deps: DepsDep) -> dict[str, Any]:
    return demo.live_turn(
        demo.LiveTurnIn(call_id=body.call_id, elder_id=elder.id, role="ai", history=body.history),
        deps,
    )


@router.post("/live/turn/stream", response_model=None)
def live_turn_stream(body: TurnIn, elder: ElderDep, deps: DepsDep) -> StreamingResponse:
    return demo.live_turn_stream(
        demo.LiveStreamIn(call_id=body.call_id, elder_id=elder.id, history=body.history), deps
    )


class WarmIn(BaseModel):
    call_id: str = CALL_ID


@router.post("/live/warm")
def live_warm(body: WarmIn, elder: ElderDep, deps: DepsDep) -> dict[str, str]:
    """The LINE call page is open and ringing: wake the session, fetch memory, get the intro.
    The elder tapped "รับสาย" on the card: no more automatic rings today (4 Dec)."""
    try:
        auto_call.mark_answered(deps, elder.id)
    except Exception as e:  # never in the way of the call
        log.warning("auto_call_mark_failed error=%s", type(e).__name__)
    return demo.warm_call(deps, elder, body.call_id)


class TtsIn(BaseModel):
    call_id: str = CALL_ID
    text: str = Field(min_length=1, max_length=600)


@router.post("/tts", response_model=None)
def tts(body: TtsIn, elder: ElderDep, deps: DepsDep) -> Response:
    return demo.tts(demo.TtsIn(call_id=body.call_id, text=body.text, elder_id=elder.id), deps)


class HangUpIn(BaseModel):
    call_id: str = CALL_ID
    transcript: list[TranscriptTurn] = Field(min_length=1, max_length=200)
    client: demo.ClientMetrics | None = None


@router.post("/calls")
def hang_up(body: HangUpIn, elder: ElderDep, deps: DepsDep) -> dict[str, Any]:
    """The same pipeline as every call (Bedrock summary, LINE card, memory)."""
    if not any(t.speaker == "elder" for t in body.transcript):
        raise HTTPException(422, "no_elder_turn")
    return demo.demo_call(
        demo.DemoCallIn(
            elder_id=elder.id,
            transcript=body.transcript,
            call_id=body.call_id,
            client=body.client,
        ),
        deps,
    )
