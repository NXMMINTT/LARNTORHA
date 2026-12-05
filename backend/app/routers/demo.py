"""/v1/demo/* (CLAUDE.md §6.5). Mounted only when DEMO_MODE=true. Production runs with
DEMO_MODE=true too (§00.6: the /demo page and the web call /call use these routes), so every
route here is behind the internal token and must be safe on production data."""

import json
import logging
import re
import secrets
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeout
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import boto3
from botocore.exceptions import BotoCoreError
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field, model_validator

from app import metrics
from app.ai.agentcore import build_profile
from app.ai.analyzer import AnalysisContext
from app.ai.demo_cue import choose_demo_cue
from app.ai.demo_voice_grant import issue_demo_voice_grant, verify_demo_voice_grant
from app.ai.live_call import (
    LiveCallSettings,
    LiveTurn,
    ScenarioBrief,
    agent_turn,
    agent_turn_stream,
    intro_line,
    is_intro,
    next_turn,
    sentences,
)
from app.ai.transcribe import presign_transcribe_url
from app.deps import Deps
from app.domain.assistant_settings import AssistantSettings, voice_presets
from app.domain.models import Elder, TranscriptTurn
from app.domain.osm_notice import notice_text
from app.domain.red_flags import check_transcript
from app.repo.dynamo import DynamoRepo
from app.repo.memory import MemoryRepo
from app.repo.osm_accounts import load_into
from app.repo.seed import OSM_ID as DEMO_OSM_ID
from app.repo.seed import link_demo_line, seed
from app.routers.common import DepsDep, client_key, require_internal
from app.services import dashboard as dash
from app.services import usage
from app.services.alerts import (
    demo_call_id,
    notify_reach,
    raise_alert,
    urgent_in_last_line,
)
from app.services.calls import CallError, CallIn, bangkok_day, gender_for, process_call
from app.services.calls import _context as call_context

FIXTURES = Path(__file__).resolve().parent.parent / "fixtures" / "transcripts"


def limit_demo(request: Request, deps: DepsDep) -> None:
    """30 requests a minute per user across /v1/demo/* (each may call Bedrock, AgentCore,
    ElevenLabs or Transcribe). In memory per task: AWS WAF is the shared limit (README).
    Not the hang-up (/calls): a busy call must never lose its summary to a 429 (code review R9);
    a repeated call_id is a no-op there."""
    if request.url.path.endswith("/calls"):
        return
    if not deps.demo_limiter.allow(client_key(request)):
        metrics.count("rate_limited", route="demo")
        raise HTTPException(429, "rate_limited")


router = APIRouter(prefix="/v1/demo", dependencies=[Depends(require_internal), Depends(limit_demo)])


@router.post("/stt/session", response_model=None)
def stt_session(deps: DepsDep) -> dict[str, str | int] | JSONResponse:
    try:
        credentials = boto3.Session().get_credentials()
        if credentials is None:
            return JSONResponse({"error": "stt_unavailable"}, status_code=503)
        url = presign_transcribe_url(
            credentials.get_frozen_credentials(),
            deps.settings.aws_region,
            datetime.now(UTC),
            deps.settings.transcribe_vocabulary,
        )
    except BotoCoreError:
        return JSONResponse({"error": "stt_unavailable"}, status_code=503)
    return {"url": url, "expires_in": 300, "sample_rate": 16000, "language": "th-TH"}


@lru_cache
def scenarios() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for p in sorted(FIXTURES.glob("*.json")):
        data = json.loads(p.read_text(encoding="utf-8"))
        out[data["id"]] = data
    return out


class ClientMetrics(BaseModel):
    """What the /call page measured at hang-up: numbers only, for cost and the test report."""

    duration_sec: int = Field(default=0, ge=0, le=3600)
    stt_seconds: int = Field(default=0, ge=0, le=3600)  # time streamed to Amazon Transcribe
    first_ms: list[int] = Field(default_factory=list, max_length=60)  # first sentence, per turn
    full_ms: list[int] = Field(default_factory=list, max_length=60)  # whole reply, per turn
    errors: dict[str, int] = Field(default_factory=dict, max_length=12)  # kind -> count
    # From the tap on "รับสาย" to the first sound of น้องหลาน (or the first line on screen
    # when there is no audio). Target: under 1 s.
    answer_ms: int | None = Field(default=None, ge=0, le=120_000)
    # How น้องหลาน filled silences: filler, ack_topic (about what was said), nudge, check.
    voice: dict[str, int] = Field(default_factory=dict, max_length=8)
    # 5 Dec: lines heard per speech-to-text engine (transcribe, webspeech = browser fallback).
    stt: dict[str, int] = Field(default_factory=dict, max_length=4)


VOICE_KINDS = ("filler", "ack_topic", "nudge", "check")
STT_ENGINES = ("transcribe", "webspeech")


def summarize(c: ClientMetrics) -> dict[str, int]:
    out = {"duration_sec": c.duration_sec, "stt_seconds": c.stt_seconds, "turns": len(c.full_ms)}
    if c.answer_ms is not None:
        out["answer_ms"] = c.answer_ms
    for name, values in (("first_ms", c.first_ms), ("full_ms", c.full_ms)):
        vals = sorted(v for v in values if 0 <= v <= 120_000)
        if vals:
            out[f"{name}_avg"] = round(sum(vals) / len(vals))
            out[f"{name}_p90"] = vals[min(len(vals) - 1, int(len(vals) * 0.9))]
            out[f"{name}_max"] = vals[-1]
    for kind, n in c.errors.items():
        if kind.replace("_", "").isalnum() and len(kind) <= 24:
            out[f"err_{kind}"] = max(0, min(int(n), 999))
    for kind, n in c.voice.items():
        if kind in VOICE_KINDS:
            out[f"v_{kind}"] = max(0, min(int(n), 999))
    for engine, n in c.stt.items():
        if engine in STT_ENGINES:
            out[f"stt_{engine}"] = max(0, min(int(n), 999))
    return out


class DemoCallIn(BaseModel):
    elder_id: str
    scenario_id: str | None = None
    transcript: list[TranscriptTurn] | None = Field(default=None, min_length=1, max_length=200)
    # The /call page sends its own id so that "send again" after a network drop cannot send a
    # second LINE card for the same call (process_call skips a call_id it already has).
    call_id: str | None = Field(
        default=None, min_length=8, max_length=48, pattern=r"^[A-Za-z0-9_-]+$"
    )

    client: ClientMetrics | None = None

    @model_validator(mode="after")
    def _one(self) -> "DemoCallIn":
        if (self.scenario_id is None) == (self.transcript is None):
            raise ValueError("give exactly one of scenario_id or transcript")
        return self


@router.get("/scenarios")
def list_scenarios() -> list[dict[str, Any]]:
    # transcript lets /demo play a scenario back turn by turn before "hanging up" (seed data only).
    return [
        {
            "id": s["id"],
            "title": s["title"],
            "expected_risk": s["expected_risk"],
            "transcript": [{"speaker": t["speaker"], "text": t["text"]} for t in s["transcript"]],
        }
        for s in scenarios().values()
    ]


def _call_allowed(elder: Elder) -> None:
    if dash.demo_call_blocked(elder):
        raise HTTPException(409, "voice_consent_pending")


@router.post("/calls")
def demo_call(body: DemoCallIn, deps: DepsDep) -> dict[str, Any]:
    elder = deps.repo.get_elder(body.elder_id)
    if elder is not None:
        _call_allowed(elder)
    if body.scenario_id is not None:
        sc = scenarios().get(body.scenario_id)
        if sc is None:
            raise HTTPException(404, "scenario_not_found")
        turns = [TranscriptTurn(**t) for t in sc["transcript"]]
    else:
        turns = body.transcript or []
    now = datetime.now(UTC)
    raw_id = body.call_id or secrets.token_hex(8)
    duration = body.client.duration_sec if body.client and body.client.duration_sec else 0
    duration = min(3600, duration or 30 * len(turns))
    req = CallIn(
        call_id=f"demo_{raw_id}",
        elder_id=body.elder_id,
        # saved at hang-up: the call started `duration` seconds ago (same time as a mid-call card)
        started_at=now - timedelta(seconds=duration),
        duration_sec=duration,
        outcome="answered",
        transcript=turns,
    )
    try:
        with usage.recording(deps.repo, raw_id):
            if body.client:
                usage.add(stt_seconds=body.client.stt_seconds)
            result = process_call(deps, req, now)
    except CallError as e:
        raise HTTPException(e.status, e.code) from e
    if result.get("duplicate"):
        raise HTTPException(409, "already_sent")
    attach_metrics(deps, body.elder_id, req.call_id, raw_id, body.client)
    analysis = result.pop("_analysis")
    cards = result.pop("_cards")
    return {
        **result,
        "call_id": req.call_id,
        "transcript": [t.model_dump() for t in turns],
        "analysis": analysis.model_dump(mode="json") if analysis else None,
        "cards": cards,
    }


def attach_metrics(
    deps: Deps, elder_id: str, call_id: str, raw_id: str, client: ClientMetrics | None
) -> None:
    """Usage counters of the whole call (all its turns) + the page's measurements, on the call."""
    call = deps.repo.get_call(elder_id, call_id)
    if call is None:
        return
    found = {f"u_{k}": int(v) for k, v in deps.repo.get_usage(raw_id).items()}
    if client:
        found.update(summarize(client))
        # 5 Dec: which speech-to-text each call used, in the log too (ids and counts only).
        engines = {e: found.get(f"stt_{e}", 0) for e in STT_ENGINES}
        logging.getLogger("larntorha.demo").info(
            "call_stt call=%s transcribe=%d webspeech=%d",
            call_id,
            engines["transcribe"],
            engines["webspeech"],
        )
        if engines["webspeech"]:
            metrics.count("stt_webspeech_call")
    if found:
        call.metrics = found
        deps.repo.put_call(call)


CALL_ID = Field(default=None, min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


class LiveTurnIn(BaseModel):
    call_id: str | None = CALL_ID  # the /call page's id: usage is counted per call
    voice_call_id: str | None = CALL_ID  # /demo audio only; never changes alert handling
    elder_id: str = Field(min_length=1, max_length=64)
    role: Literal["ai", "elder"]
    scenario_id: str | None = Field(default=None, max_length=64)
    history: list[TranscriptTurn] = Field(default_factory=list, max_length=60)


@router.post("/live/turn")
def live_turn(body: LiveTurnIn, deps: DepsDep) -> dict[str, Any]:
    """Next line of the /demo live call: น้องหลาน (role=ai) or the simulated elder (role=elder)."""
    elder = deps.repo.get_elder(body.elder_id)
    if elder is None:
        raise HTTPException(404, "elder_not_found")
    _call_allowed(elder)
    brief = None
    if body.scenario_id is not None:
        sc = scenarios().get(body.scenario_id)
        if sc is None:
            raise HTTPException(404, "scenario_not_found")
        brief = ScenarioBrief(
            title=sc["title"],
            elder_lines=[t["text"] for t in sc["transcript"] if t["speaker"] == "elder"],
        )
    if body.role == "ai":
        alert_if_urgent(deps, elder, body.call_id, body.history)
    with usage.recording(deps.repo, body.call_id or body.voice_call_id):
        turn = _live_turn(body, deps, elder, brief)
    if turn.get("agent_flagged") and not turn.get("urgent"):
        alert_from_agent(deps, elder, body.call_id, body.history)
    if body.voice_call_id and body.role == "ai" and turn["speaker"] == "ai" and not turn["end"]:
        # Apply existing red rules without changing escalation. Unknown status is not consent.
        urgent = (
            "urgent" not in turn
            or turn["urgent"] is not None
            or check_transcript(body.history).risk == "red"
        )
        cue = choose_demo_cue(turn["text"], urgent=urgent)
        if cue:
            grant = issue_demo_voice_grant(
                deps.settings.session_secret, body.voice_call_id, turn["text"], cue
            )
            if grant:
                turn["voice_grant"] = grant
    return turn


def osm_notice(deps: Deps, elder: Elder, history: Sequence[TranscriptTurn]) -> str | None:
    """The อสม.'s notice of the day for this call (4 Dec), until น้องหลาน has said it once."""
    if not elder.osm_id:
        return None
    try:
        key = deps.repo.get_osm_notice(elder.osm_id, bangkok_day(datetime.now(UTC)))
    except Exception:  # never in the way of the call
        return None
    return notice_text(key, history)


def _live_turn(
    body: LiveTurnIn, deps: Deps, elder: Elder, brief: ScenarioBrief | None
) -> dict[str, Any]:
    ctx, memories = live_context(
        deps, elder, body.call_id or body.voice_call_id, allow_recall=body.role == "ai"
    )
    if body.role == "ai" and deps.agent_runtime is not None:
        # น้องหลาน on AgentCore Runtime; on any failure the in-process path below answers instead.
        profile = build_profile(
            elder,
            [] if deps.settings.rolling_memory_enabled else ctx.recent_topics,
            deps.repo.list_calls(elder.id, 14),
            deps.repo.list_open_tasks(elder.id),
            datetime.now(UTC),
            memories,
            ctx.family_question,
            deps.repo.get_assistant_settings(elder.id),
            ctx.gender,
        )
        profile["osm_notice"] = osm_notice(deps, elder, body.history)
        profile["notify"] = notify_reach(deps.repo, elder)
        hosted = agent_turn(deps.agent_runtime, elder.id, profile, body.history)
        if hosted is not None:
            return hosted.as_dict()
    s = deps.settings
    live_settings = (
        LiveCallSettings(s.bedrock_model_id, s.bedrock_guardrail_id, s.bedrock_guardrail_version)
        if deps.live_client is not None
        else None
    )
    turn = next_turn(deps.live_client, live_settings, body.role, ctx, body.history, brief)
    return turn.as_dict()


log = logging.getLogger("larntorha.demo")
# Warm-up pings run here so the ringing page gets its answer without waiting for them.
_WARM_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="warm")


class WarmIn(BaseModel):
    call_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    elder_id: str = Field(min_length=1, max_length=64)


@router.post("/live/warm")
def live_warm(body: WarmIn, deps: DepsDep) -> dict[str, str]:
    """While the phone rings (before anyone answers): wake the elder's AgentCore session and
    fetch their memory. Returns the fixed first piece of the opening (greeting + "I am an AI")."""
    elder = deps.repo.get_elder(body.elder_id)
    if elder is None:
        raise HTTPException(404, "elder_not_found")
    _call_allowed(elder)
    return warm_call(deps, elder, body.call_id)


def warm_call(deps: Deps, elder: Elder, call_id: str) -> dict[str, str]:
    """No call record, no model call. The ping runs in the background; the memory recall is
    cached per call_id (ElderMemoryStore), so the opening turn that follows does not wait for it."""
    if deps.agent_runtime is not None:
        _WARM_POOL.submit(deps.agent_runtime.warm, elder.id)
    try:
        recall(deps, elder, call_id)
    except Exception as e:  # memory down: the call goes on without it
        log.warning("warm_recall_failed error=%s", type(e).__name__)
    chosen = deps.repo.get_assistant_settings(elder.id)
    gender = gender_for(deps, elder.id)
    address = chosen.address_as if chosen and chosen.address_as else elder.name
    # A bare given name is not how a grandchild greets: "คุณ…" unless it starts with ยาย/ตา…
    if not (chosen and chosen.address_as) and not re.match(r"^(คุณ|ยาย|ตา|ป้า|ลุง|แม่|พ่อ)", address):
        address = f"คุณ{address}"
    # A shorter AI greeting after the first answered call (4 Dec); the first call says it in full.
    returning = any(c.outcome == "answered" for c in deps.repo.list_calls(elder.id, 5))
    return {
        "intro": intro_line(chosen.assistant_name if chosen else None, gender, returning, address),
        # The page picks its fixed lines (fillers, nudges, fallbacks) for this voice.
        "gender": gender,
        # How the family wants the elder addressed, for the page's nudges ("ไม่รีบนะครับยาย…").
        "address": (chosen.address_as if chosen and chosen.address_as else elder.name),
    }


class LiveStreamIn(BaseModel):
    call_id: str | None = CALL_ID
    elder_id: str = Field(min_length=1, max_length=64)
    history: list[TranscriptTurn] = Field(default_factory=list, max_length=60)


@router.post("/live/turn/stream", response_model=None)
def live_turn_stream(body: LiveStreamIn, deps: DepsDep) -> StreamingResponse:
    """น้องหลาน's next line for the /call page as NDJSON, one sentence per line as it is written:
    {"type": "sentence", "text"} … then {"type": "done", "turn": LiveTurn}. The page speaks each
    sentence while the rest is still coming (§00.7: answer within ~2 s)."""
    elder = deps.repo.get_elder(body.elder_id)
    if elder is None:
        raise HTTPException(404, "elder_not_found")
    _call_allowed(elder)
    alert_if_urgent(deps, elder, body.call_id, body.history)
    ctx, memories = live_context(deps, elder, body.call_id)
    s = deps.settings
    live_settings = (
        LiveCallSettings(s.bedrock_model_id, s.bedrock_guardrail_id, s.bedrock_guardrail_version)
        if deps.live_client is not None
        else None
    )

    def fallback() -> LiveTurn:
        return next_turn(deps.live_client, live_settings, "ai", ctx, body.history, None)

    runtime = deps.agent_runtime
    if runtime is not None:
        profile = build_profile(
            elder,
            [] if deps.settings.rolling_memory_enabled else ctx.recent_topics,
            deps.repo.list_calls(elder.id, 14),
            deps.repo.list_open_tasks(elder.id),
            datetime.now(UTC),
            memories,
            ctx.family_question,
            deps.repo.get_assistant_settings(elder.id),
            ctx.gender,
        )
        profile["osm_notice"] = osm_notice(deps, elder, body.history)
        profile["notify"] = notify_reach(deps.repo, elder)

        def hosted_then_fallback() -> LiveTurn:
            # The one-piece AgentCore call first (e.g. a runtime without streaming), then Converse.
            return agent_turn(runtime, elder.id, profile, body.history) or fallback()

        events = agent_turn_stream(runtime, elder.id, profile, body.history, hosted_then_fallback)
    else:
        turn = fallback()
        events = iter(
            [*({"type": "sentence", "text": p} for p in sentences(turn.text)), done_event(turn)]
        )

    def checked(events: Any) -> Any:
        for e in events:
            t = e.get("turn") if e.get("type") == "done" else None
            if t and t.get("agent_flagged") and not t.get("urgent"):
                alert_from_agent(deps, elder, body.call_id, body.history)
            yield e

    lines = (json.dumps(e, ensure_ascii=False) + "\n" for e in checked(events))
    return StreamingResponse(
        lines,
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


def alert_if_urgent(
    deps: Deps, elder: Elder, call_id: str | None, history: list[TranscriptTurn]
) -> None:
    """§00.2: a red line from the elder sends the red card NOW (once per call), not at hang-up."""
    if not call_id:
        return
    hit = urgent_in_last_line(history)
    if hit:
        _send_alert(deps, elder, call_id, hit[0], hit[1])


AGENT_FLAG_REASON = "น้องหลานพบสัญญาณเร่งด่วนระหว่างสาย"


def alert_from_agent(
    deps: Deps, elder: Elder, call_id: str | None, history: list[TranscriptTurn]
) -> None:
    """The agent raised 🔴 on words the rules do not know (code review E9). The card gets a fixed
    reason, never the agent's text (it may quote the elder)."""
    if call_id:
        self_harm = check_transcript(history[-1:]).self_harm if history else False
        _send_alert(deps, elder, call_id, AGENT_FLAG_REASON, self_harm)


# The red card is sent off the request thread and waited for at most this long, so a slow LINE
# retry or a DynamoDB error never holds back or breaks the 1669 reply (code review E8).
ALERT_WAIT_SEC = 3.0
_ALERT_POOL = ThreadPoolExecutor(max_workers=4, thread_name_prefix="alert")


def _send_alert(deps: Deps, elder: Elder, call_id: str, reason: str, self_harm: bool) -> None:
    job = _ALERT_POOL.submit(raise_alert, deps, elder, demo_call_id(call_id), reason, self_harm)
    try:
        job.result(timeout=ALERT_WAIT_SEC)
    except FuturesTimeout:
        metrics.count("urgent_alert_slow")
        log.warning("urgent_alert_slow call=%s", call_id)
    except Exception as e:
        metrics.count("urgent_alert_failed")
        log.error("urgent_alert_failed error=%s", type(e).__name__)


def live_context(
    deps: Deps, elder: Elder, call_id: str | None, *, allow_recall: bool = True
) -> tuple[AnalysisContext, dict[str, list[str]]]:
    ctx = call_context(deps, elder)
    memories = (
        recall(deps, elder, call_id)
        if allow_recall and (deps.settings.rolling_memory_enabled or deps.agent_runtime)
        else {}
    )
    if deps.settings.rolling_memory_enabled:
        # Losing AgentCore must not bring back older/sensitive call topics through the fallback.
        ctx.recent_topics = memories.get("stories", [])
    elif not elder.consents.record_conversation:
        ctx.recent_topics = []
    return ctx, memories


def recall(deps: Deps, elder: Elder, call_id: str | None) -> dict[str, list[str]]:
    """≤ 2 remembered stories for the profile (fetched once per call, see ElderMemoryStore)."""
    if not elder.consents.record_conversation:
        return {}
    if deps.settings.rolling_memory_enabled:
        if deps.rolling is None:
            return {}
        try:
            notes = deps.rolling.read(elder.id, call_id=call_id or "")
            return {"stories": list(dict.fromkeys(n.text for n in notes))[:2]}
        except Exception as exc:
            log.warning("rolling note lookup failed: %s", type(exc).__name__)
            return {}
    return deps.memory.recall(elder.id, call_id) if deps.memory else {}


def voice_for(deps: Deps, elder_id: str | None) -> str | None:
    """The preset voice the family picked for this elder (None = default voice)."""
    if not elder_id:
        return None
    chosen = deps.repo.get_assistant_settings(elder_id)
    if chosen is None or chosen.voice == "default":
        return None
    s = deps.settings
    preset = voice_presets(s.tts_voice_presets, s.elevenlabs_voice_id).get(chosen.voice)
    return preset["voice_id"] if preset else None


def done_event(turn: LiveTurn) -> dict[str, Any]:
    return {"type": "done", "turn": turn.as_dict()}


class TtsIn(BaseModel):
    # Made up by the /call page per call; used only to count billed characters per call.
    call_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    text: str = Field(min_length=1, max_length=600)
    elder_id: str | None = Field(default=None, max_length=64)  # picks the family's voice


@router.post("/tts", response_model=None)
def tts(body: TtsIn, deps: DepsDep) -> Response:
    """One sentence of น้องหลาน as audio. 204 = say it as text (the call never waits on TTS)."""
    return _tts_response(body, deps)


class DemoVoiceTtsIn(TtsIn):
    opening: bool = False
    voice_grant: str = Field(default="", max_length=120)


@router.post("/voice/tts", response_model=None)
def demo_voice_tts(body: DemoVoiceTtsIn, deps: DepsDep) -> Response:
    """Only the fixed greeting or an exact server-authorized reply gets a cue."""
    cue: str | None
    if body.opening and is_intro(body.text):  # the full or the short intro (4 Dec)
        cue = "warm"
    else:
        cue = verify_demo_voice_grant(
            deps.settings.session_secret, body.call_id, body.text, body.voice_grant
        )
    # Never pass arbitrary caller markup to the experimental renderer.
    if "[" in body.text or "]" in body.text:
        return Response(status_code=204)
    return _tts_response(body, deps, cue)


def _tts_response(body: TtsIn, deps: Deps, cue: str | None = None) -> Response:
    with usage.recording(deps.repo, body.call_id):
        speech = deps.tts.speak(
            body.call_id,
            body.text,
            voice_for(deps, body.elder_id),
            audio_cue=cue,
            urgent=cue is None,
        )
    if speech.audio is None:
        return Response(status_code=204, headers={"X-TTS-Reason": speech.reason})
    return Response(
        content=speech.audio,
        media_type=speech.mime,
        headers={
            "Cache-Control": "no-store",
            "X-TTS-Cached": "1" if speech.cached else "0",
            "X-TTS-Reason": speech.reason,
        },
    )


def _demo_elder_ids(deps: Deps) -> set[str]:
    return {e.id for e in deps.repo.list_elders_by_osm(DEMO_OSM_ID)}


@router.get("/voices")
def demo_voices(deps: DepsDep) -> dict[str, Any]:
    """The ready-made voices (never a cloned one) and the one each demo elder uses now.
    Only the demo อสม.'s elders: a real family's choice is changed in /family/settings only."""
    s = deps.settings
    presets = voice_presets(s.tts_voice_presets, s.elevenlabs_voice_id)
    current = {}
    for eid in sorted(_demo_elder_ids(deps)):
        chosen = deps.repo.get_assistant_settings(eid)
        key = chosen.voice if chosen else "default"
        current[eid] = key if key in presets else "default"
    return {
        "voices": [
            {"key": k, "label": v["label"], "gender": v["gender"]} for k, v in presets.items()
        ],
        "current": current,
    }


class DemoVoiceIn(BaseModel):
    elder_id: str = Field(min_length=1, max_length=64)
    voice: str = Field(min_length=1, max_length=40)


@router.post("/voice")
def set_demo_voice(body: DemoVoiceIn, deps: DepsDep) -> dict[str, Any]:
    """The presenter switches น้องหลาน's voice (male / female words follow it) for a demo elder."""
    if body.elder_id not in _demo_elder_ids(deps):
        raise HTTPException(404, "elder_not_found")
    s = deps.settings
    if body.voice not in voice_presets(s.tts_voice_presets, s.elevenlabs_voice_id):
        raise HTTPException(422, "unknown_voice")
    current = deps.repo.get_assistant_settings(body.elder_id) or AssistantSettings()
    deps.repo.put_assistant_settings(
        body.elder_id, current.model_copy(update={"voice": body.voice})
    )
    return {"ok": True, "voice": body.voice}


@router.post("/reset")
def reset(deps: DepsDep) -> dict[str, bool]:
    if not isinstance(deps.repo, (MemoryRepo, DynamoRepo)):
        raise HTTPException(409, "reset_only_for_memory_repo")
    # The demo elders keep fixed ids, so their rolling notes (in AgentCore, not in the table)
    # would come back after the reset: forget them first. Never blocks the reset.
    if deps.rolling is not None:
        for e in deps.repo.list_elders_by_osm(DEMO_OSM_ID):
            try:
                deps.rolling.forget(e.id)
            except Exception as exc:
                log.warning("demo reset: rolling notes not cleared: %s", type(exc).__name__)
    # Only the demo account's data (§00.6): testers' and real sign-ups' data stay.
    deps.repo.clear_demo(DEMO_OSM_ID)
    seed(deps.repo, password=deps.settings.demo_osm_password)
    # On purpose in production too: the presenter's LINE is linked again as ยายสำลี's guardian,
    # so the demo works right after a reset (docs/DEMO-SCRIPT.md). Only the demo elder.
    link_demo_line(deps.repo, deps.settings.line_to_user_ids)
    load_into(deps.repo, Path(deps.settings.osm_accounts_file))
    # Not the login/register limiters: anyone could clear them to keep guessing passwords (S1).
    deps.demo_limiter.reset()
    return {"ok": True}
