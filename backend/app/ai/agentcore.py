"""น้องหลาน on Amazon Bedrock AgentCore Runtime for the /demo live call.

The agent (Strands + anthropic.claude-sonnet-5 in ap-southeast-1) is hosted on AgentCore Runtime
and called with IAM (the ECS task role). The call is stateless: every turn sends the elder's
profile and the chat so far, and the website keeps the transcript, the analysis and the history,
as CLAUDE.md section 3 requires.
What the agent gets (CLAUDE.md section 5A.2, 00.2): nickname, medicine times (no names), recent
topics, whether the 2Q screening is due. Never the phone number, guardians, the อสม. or
internal ids.
Safety never depends on the agent: the caller still runs red_flags on the elder's line and
forces 1669.
"""

import hashlib
import json
import logging
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

import boto3
from botocore.config import Config

from app.ai import call_state
from app.ai import topics as topic_bank
from app.domain.asr_quality import is_gibberish
from app.domain.assistant_settings import AssistantSettings, profile_note
from app.domain.models import CallResult, Elder, NineQTask, TranscriptTurn
from app.services import usage

log = logging.getLogger("larntorha.agentcore")

TWO_Q_EVERY_DAYS = 7
MAX_HISTORY = 60
MAX_OLD_STORIES = 2  # §00.2: old stories brought up per call


class InvokeClient(Protocol):
    def invoke_agent_runtime(self, **kwargs: Any) -> Any: ...


class AgentError(Exception):
    pass


@dataclass
class AgentReply:
    text: str
    end: bool
    # The agent raised 🔴 itself this turn (flag_urgent, or its own word list). Code review E9:
    # the backend sends the red card for it too, not only for the words red_flags.py knows.
    urgent: bool = False


def session_id(elder_id: str) -> str:
    """One warm runtime session per elder (the turns are stateless).
    Hashed, so no internal id leaves the backend."""
    return "larntorha-web-" + hashlib.sha256(elder_id.encode()).hexdigest()[:32]


def two_q_due(elder: Elder, calls: list[CallResult], tasks: list[NineQTask], now: datetime) -> bool:
    """Screen at most weekly, only with consent (4) already confirmed by voice (6 Dec QA: an
    elder still waiting to confirm is never asked 2Q), and not while a 9Q follow-up is open."""
    if not elder.consents.screening_2q or elder.consents.voice_confirmed_at is None or tasks:
        return False
    asked = [c.started_at for c in calls if c.analysis and c.analysis.two_q != "not_asked"]
    return not asked or now - max(asked) >= timedelta(days=TWO_Q_EVERY_DAYS)


def last_story(
    topics: list[str], memories: list[str], avoid: list[str] | None = None
) -> str | None:
    """What น้องหลาน may pick up from earlier calls: ≤ 2 remembered stories (AgentCore Memory,
    already filtered) and the topics of recent calls. ≤ 300 characters (the agent's limit)."""
    # §00.2: at most 2 old stories per call. The agent only gets 2 in total, remembered
    # stories first, then recent topics to fill (so it cannot bring up a third).
    stories = memories[:MAX_OLD_STORIES]
    fill = [t for t in topics if all(t not in s for s in stories)][: MAX_OLD_STORIES - len(stories)]
    parts = []
    if stories:
        parts.append("เรื่องที่จำได้ (ใช้ได้ไม่เกิน 2 เรื่อง เมื่อเข้ากับบทสนทนา): " + "; ".join(stories))
    if avoid:
        parts.append("เรื่องที่ผู้สูงอายุไม่อยากคุย ห้ามพูดถึง: " + "; ".join(avoid))
    if fill:
        parts.append("เรื่องที่เคยคุย: " + ", ".join(fill))
    return " · ".join(parts)[:300] or None


def build_profile(
    elder: Elder,
    topics: list[str],
    calls: list[CallResult],
    tasks: list[NineQTask],
    now: datetime,
    memories: dict[str, list[str]] | None = None,
    family_question: str | None = None,
    settings: AssistantSettings | None = None,
    gender: str = "male",
) -> dict[str, Any]:
    s = settings or AssistantSettings()
    female = gender == "female"
    avoid = [*s.avoid_topics, *(memories or {}).get("avoid", [])]
    ideas = topic_bank.pick(calls, now, avoid, seed=elder.id)
    return {
        "nickname": s.address_as or elder.name,
        "first_call": not calls,
        "consent_2q": two_q_due(elder, calls, tasks, now),
        # §00.2: น้องหลาน never says a medicine name, so only the times leave the backend.
        "medicines": [
            {"name": "ยาตามตาราง", "when": ", ".join(m.times)} for m in elder.medications
        ],
        "last_story": last_story(
            topics, (memories or {}).get("stories", []), (memories or {}).get("avoid", [])
        ),
        "family_question": family_question,
        "family_note": profile_note(s),
        # The voice the family picked: the agent speaks as "ผม"/"ครับ" or "หนู"/"ค่ะ" (2 Dec).
        "voice": "female" if female else "male",
        # 3 topic ideas from the topic bank not talked about in the last 7 calls (5 Dec)
        "topic_ideas": topic_bank.as_profile(ideas, "คะ" if female else "ครับ"),
    }


def unclear_line(history: list[TranscriptTurn]) -> bool:
    """The elder's last line has no meaning at all (empty, no vowel, "ดกดกดก"): น้องหลาน asks
    again. 5 Dec (มายมิ้น): a line with meaning goes on as said, even with low Transcribe
    confidence ("สบายดีจ้ะ" at 0.41 was answered "ได้ยินไม่ชัด"); confidence only decides the
    card's colour (domain/asr_quality.py). live_call.repeat_please catches these before the
    agent, so this is a second net."""
    last = history[-1] if history else None
    return last is not None and last.speaker == "elder" and is_gibberish(last.text)


CONFLICT_RETRY_SEC = 0.4


def agent_chat(history: list[TranscriptTurn]) -> list[dict[str, str]]:
    """What the agent sees of the call: speaker and text only (never a confidence or an
    "unclear" mark: those only decide the card colour), without lines that have no meaning
    at all (the code asks again for those with a fixed line, b39 test 5 Dec)."""
    return [
        {"speaker": t.speaker, "text": t.text}
        for t in history[-MAX_HISTORY:]
        if t.speaker in ("ai", "elder")
        and t.text.strip()
        and not (t.speaker == "elder" and is_gibberish(t.text))
    ]


def state_note(profile: dict[str, Any], history: list[TranscriptTurn]) -> str:
    """The call state (phase, checklist, refusals, recent acknowledgements) as the agent's
    hidden note for this reply (ai/call_state.py, 5 Dec)."""
    female = profile.get("voice") == "female"
    return call_state.note(
        call_state.state_for(history, profile),
        "หนู" if female else "ผม",
        "ค่ะ" if female else "ครับ",
        str(profile.get("nickname") or "") or None,
    )


def lines_as_they_come(body: Any) -> Iterator[bytes]:
    """The reply's lines as soon as each one arrives.

    botocore's StreamingBody.iter_lines() reads 1024 bytes at a time and waits until it has them,
    and a whole turn is often under 1 KB, so the first sentence only showed up when the turn was
    over. read1() returns whatever bytes have arrived. Bodies without it use iter_lines()."""
    raw = getattr(body, "_raw_stream", None)
    read1 = getattr(raw, "read1", None)
    if not callable(read1):
        yield from body.iter_lines()
        return
    pending = b""
    while True:
        chunk = read1(65536)
        if not chunk:
            break
        pending += chunk
        *lines, pending = pending.split(b"\n")
        for line in lines:
            yield line.rstrip(b"\r")
    if pending:
        yield pending.rstrip(b"\r")


def _count_turn(reply: Any, started: float) -> None:
    """Cost bookkeeping: one AgentCore turn, its wall time, and tokens if the agent reports them."""
    u = reply.get("usage") if isinstance(reply, dict) else None
    u = u if isinstance(u, dict) else {}
    usage.add(
        agent_calls=1,
        agent_ms=int((time.perf_counter() - started) * 1000),
        agent_in=int(u.get("inputTokens") or 0),
        agent_out=int(u.get("outputTokens") or 0),
        agent_cache_read=int(u.get("cacheReadInputTokens") or 0),
        agent_cache_write=int(u.get("cacheWriteInputTokens") or 0),
    )


@dataclass
class AgentRuntime:
    client: InvokeClient
    runtime_arn: str

    def turn(
        self,
        elder_id: str,
        profile: dict[str, Any],
        history: list[TranscriptTurn],
        extra_note: str | None = None,
    ) -> AgentReply:
        """extra_note: one more instruction for this reply (the one regeneration when a reply
        broke a style rule, live_call.settle)."""
        note = state_note(profile, history)
        payload = {
            "action": "live_turn",
            "profile": profile,
            "history": agent_chat(history),
            "unclear": False,  # b39: the agent never judges hearing (repeat_please does)
            "state_note": f"{note} · {extra_note}" if extra_note else note,
        }
        started = time.perf_counter()
        res = self._invoke(
            agentRuntimeArn=self.runtime_arn,
            runtimeSessionId=session_id(elder_id),
            payload=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        )
        data = json.loads(res["response"].read())
        _count_turn(data, started)
        if not isinstance(data, dict) or "error" in data or not isinstance(data.get("text"), str):
            raise AgentError(str(data.get("error") if isinstance(data, dict) else "bad reply"))
        text = data["text"].strip()
        if not text:
            raise AgentError("empty reply")
        return AgentReply(text=text, end=bool(data.get("end")), urgent=bool(data.get("urgent")))

    def _invoke(self, **kw: Any) -> Any:
        """invoke_agent_runtime, tried once more on RetryableConflictException (b39 test: two
        turns fell back to the Converse path because the session was still busy)."""
        try:
            return self.client.invoke_agent_runtime(**kw)
        except Exception as e:
            response = getattr(e, "response", None)
            code = response.get("Error", {}).get("Code", "") if isinstance(response, dict) else ""
            if "RetryableConflict" not in f"{code} {type(e).__name__}":
                raise
            log.info("agentcore_retry_conflict")
            time.sleep(CONFLICT_RETRY_SEC)
            return self.client.invoke_agent_runtime(**kw)

    def warm(self, elder_id: str) -> bool:
        """Wake this elder's runtime session while the phone rings ({"action": "warm"}: the agent
        answers at once, no model call, no call record). A failure only means a colder start."""
        started = time.perf_counter()
        try:
            res = self._invoke(
                agentRuntimeArn=self.runtime_arn,
                runtimeSessionId=session_id(elder_id),
                payload=json.dumps({"action": "warm"}).encode("utf-8"),
            )
            data = json.loads(res["response"].read())
        except Exception as e:
            log.info("agentcore_warm_failed error=%s", type(e).__name__)
            return False
        ok = isinstance(data, dict) and data.get("ok") is True
        log.info("agentcore_warm ok=%s ms=%d", ok, int((time.perf_counter() - started) * 1000))
        return ok

    def turn_stream(
        self, elder_id: str, profile: dict[str, Any], history: list[TranscriptTurn]
    ) -> Iterator[dict[str, Any]]:
        """The same turn as server-sent events from the runtime ({"stream": true}):
        {"type": "delta", "text"} pieces, then {"type": "done", "text", "end", ...}.
        Raises AgentError on an error event, a missing done or a non-stream reply."""
        payload = {
            "action": "live_turn",
            "stream": True,
            "profile": profile,
            "history": agent_chat(history),
            "unclear": False,  # b39: the agent never judges hearing (repeat_please does)
            "state_note": state_note(profile, history),
        }
        started = time.perf_counter()
        res = self._invoke(
            agentRuntimeArn=self.runtime_arn,
            runtimeSessionId=session_id(elder_id),
            payload=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        )
        if "text/event-stream" not in str(res.get("contentType", "")):
            raise AgentError("not a stream")
        done = False
        for raw in lines_as_they_come(res["response"]):
            line = raw.decode("utf-8") if isinstance(raw, bytes) else str(raw)
            if not line.startswith("data:"):
                continue
            event = json.loads(line[5:].strip())
            if isinstance(event, str):  # the runtime may JSON-encode the event twice
                event = json.loads(event)
            if not isinstance(event, dict) or event.get("type") == "error":
                raise AgentError(
                    str(event.get("error") if isinstance(event, dict) else "bad event")
                )
            if event.get("type") == "done":
                done = True
                _count_turn(event, started)
            yield event
        if not done:
            raise AgentError("stream ended without done")


def make_runtime(runtime_arn: str, region: str) -> AgentRuntime:
    cfg = Config(
        region_name=region,
        connect_timeout=5,
        read_timeout=60,  # a turn with tool calls can take ~10 s; a cold start adds a few more
        retries={"total_max_attempts": 2, "mode": "standard"},
        tcp_keepalive=True,
    )
    client: Any = boto3.client("bedrock-agentcore", config=cfg)
    return AgentRuntime(client, runtime_arn)


def now_utc() -> datetime:
    return datetime.now(UTC)
