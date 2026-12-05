"""One daily call as three requests: start, say, hangup. The AgentCore entrypoint (cloud/main.py) and the local test
page (web/server.py) both call handle() or handle_stream(), so the call works the same in the cloud and on your machine.

The call lives in this process (tools.CALL). On AgentCore Runtime every session runs in its own microVM, so one
runtime session is one call. A request from another session is refused, so one call never sees another's data.
Seed data only.
"""
import time

from agent import memory as elder_memory
from agent import tools
from agent.agent import CALL_STARTS, build_agent, prepare_turn
from agent.guide import guide_note
from agent.prompts import DEFAULT_VOICE, VOICES
from agent.recall_gate import gate_story

ACTIONS = ("start", "say", "hangup")
MAX_TEXT = 1000  # characters per turn; a spoken turn is far shorter

_CURRENT: dict = {"session": None, "agent": None, "memory": None}
_MEMORY: dict = {"store": None, "ready": False}


def memory_store():
    """AgentCore Memory if the runtime has it (MEMORY_ELDERMEMORY_ID), else None. Set once per process."""
    if not _MEMORY["ready"]:
        _MEMORY.update(store=elder_memory.from_env(), ready=True)
    return _MEMORY["store"]


def _ms(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)


def _error(message: str) -> dict:
    return {"error": message}


def _begin(payload: object, session_id: str, agent_factory) -> tuple[dict | None, dict | None]:
    """Check one request and do everything that comes before the model. Returns (error, None) or (None, step).

    step["prompt"] is what the model gets, or None for hangup. An urgent word has already raised 🔴 by now.
    """
    if not isinstance(payload, dict) or payload.get("action") not in ACTIONS:
        return _error('Send {"action": "start" | "say" | "hangup"}.'), None
    action, started = payload["action"], time.perf_counter()

    if action == "start":
        elder_id = payload.get("elder", "e1")
        if not isinstance(elder_id, str) or elder_id not in tools.load_elders():
            return _error("Unknown elder."), None
        tools.ECHO = False  # cards go back in the reply instead of being printed
        history, memory_note = elder_memory.load_history(memory_store(), elder_id)
        tools.start_call(elder_id, history)
        agent = agent_factory(tools.CALL["elder"].get("voice", DEFAULT_VOICE), quiet=True)
        _CURRENT.update(session=session_id, agent=agent, memory=memory_note)
        return None, {"action": action, "agent": agent, "prompt": CALL_STARTS, "sent_before": 0, "started": started,
                      "memory": {"read": memory_note, "past_days": len({r.get("date") for r in history})}}

    if _CURRENT["agent"] is None or _CURRENT["session"] != session_id:
        return _error("No call in progress for this session. Start a call first."), None
    step = {"action": action, "agent": _CURRENT["agent"], "prompt": None, "sent_before": len(tools.CALL["sent"]),
            "started": started}

    if action == "say":
        text = payload.get("text")
        if not isinstance(text, str) or not tools.clean_elder_text(text):
            return _error("Say something first."), None
        if len(text) > MAX_TEXT:
            return _error(f"Too long: at most {MAX_TEXT} characters per turn."), None
        step["prompt"] = prepare_turn(text)
    return None, step


def _hangup(step: dict) -> dict:
    status = tools.end_call()
    saved = elder_memory.save_call(memory_store(), tools.CALL["elder"], tools.call_record())
    _CURRENT.update(session=None, agent=None, memory=None)
    return {"status": status, "cards": tools.CALL["sent"][step["sent_before"]:], "agent_ms": _ms(step["started"]),
            "memory": {"write": saved}}


def handle(payload: object, session_id: str, agent_factory=build_agent) -> dict:
    """Run one request of a call and return what the page shows.

    payload: {"action": "start", "elder": "e1"}, {"action": "say", "text": "..."} or {"action": "hangup"}.
    Returns the agent's reply, the LINE cards sent during this request, the status after hang-up,
    and agent_ms: how long this request took inside the agent process.
    """
    error, step = _begin(payload, session_id, agent_factory)
    if error:
        return error
    if step["prompt"] is None:
        return _hangup(step)
    reply = str(step["agent"](step["prompt"])).strip()
    out = {"reply": reply, "cards": tools.CALL["sent"][step["sent_before"]:], "agent_ms": _ms(step["started"]),
           "call_over": call_over()}
    if "memory" in step:
        out["memory"] = step["memory"]
    return out


def call_over() -> bool:
    """True once the agent has saved the call summary: the prompt says to do that only just before goodbye.
    The app then hangs up, so the end of the call is decided in code, not by reading the goodbye text."""
    return tools.CALL.get("summary") is not None


PROFILE_TOOL_ID = "website-profile-0"
SAY_SOMETHING = "พูดตอบรับหรือสะท้อนสิ่งที่ผู้สูงอายุเพิ่งเล่า 1 ประโยคสั้น ๆ ตอนนี้เลย"
MAX_HISTORY = 30  # 4 Dec: a shorter replay is a faster turn; the guide still sees the medicine question
# The website saw low Transcribe confidence or a garbled run in the elder's last line (feedback 30 Nov).
UNCLEAR_NOTE = ("ระบบถอดเสียงประโยคล่าสุดไม่มั่นใจ อาจได้ยินผิด ห้ามตอบเหมือนเข้าใจแล้ว ห้ามลา "
                "ให้ถามทวนสั้น ๆ จากคำที่พอจับได้ เช่น 'ยายหมายถึง…ใช่ไหม{q}' หรือขอให้พูดอีกครั้ง")
INTRO_DONE = ("น้องหลานทักทายและบอกแล้วว่าเป็นผู้ช่วย AI ห้ามทักทายหรือแนะนำตัวซ้ำ พูดต่ออีก 1 ประโยคสั้น ๆ: "
              "เรียกชื่อแล้วเปิดเรื่องคุย ถ้ามีเรื่องที่จำได้ให้ถามต่อจากเรื่องนั้น ถ้าไม่มี ถามว่าตอนนี้ทำอะไรอยู่ "
              "หรือวันนี้ทำอะไรมาบ้าง")


def _profile(raw: object) -> dict | None:
    """The elder profile the LarnTorHa website sends (it owns the elders and their call history)."""
    if not isinstance(raw, dict):
        return None
    name = str(raw.get("nickname") or "").strip()[:60]
    if not name:
        return None
    meds = raw.get("medicines") if isinstance(raw.get("medicines"), list) else []
    medicines = [{"name": str(m.get("name", ""))[:60], "when": str(m.get("when", ""))[:40]}
                 for m in meds[:8] if isinstance(m, dict) and m.get("when")]
    last_two_q = raw.get("last_two_q") if isinstance(raw.get("last_two_q"), str) else None
    return {
        "id": str(raw.get("id") or "website")[:64],
        "name": name,
        "nickname": name,
        "first_call": bool(raw.get("first_call")),
        "medicines": medicines or [{"name": "", "when": "ตามตาราง"}],
        "last_story": (str(raw["last_story"])[:300] if raw.get("last_story") else None),
        "family_question": (str(raw["family_question"])[:120] if raw.get("family_question") else None),
        "family_note": (str(raw["family_note"])[:400] if raw.get("family_note") else None),
        # The อสม.'s notice of the day (4 Dec), a ready-made line; gone once said in this call.
        "osm_notice": (str(raw["osm_notice"])[:160] if raw.get("osm_notice") else None),
        # Who a red card reaches right now (5 Dec): "both" | "family" | "osm" | "none".
        "notify": raw.get("notify") if raw.get("notify") in ("both", "family", "osm", "none") else None,
        # 3 topic ideas from the website's topic bank (5 Dec): "หมวด: คำถาม"
        "topic_ideas": [f"{str(i.get('category', ''))[:30]}: {str(i.get('ask', ''))[:100]}"
                        for i in (raw.get("topic_ideas") or [])[:3]
                        if isinstance(i, dict) and i.get("ask")] if isinstance(raw.get("topic_ideas"), list) else [],
        # The voice the family picked (2 Dec): "female" = หนู/ค่ะ/คะ, anything else = male ผม/ครับ (default).
        "voice": "female" if raw.get("voice") == "female" else "male",
        "consent": {"two_q": bool(raw.get("consent_2q")), "record_audio": False},
        "last_two_q": last_two_q,
        "medication_history": [],
        "low_mood_history": [],
    }


def _replay(history: list, unclear: bool = False, state_note: str | None = None) -> tuple[list[dict], str]:
    """Website history [{speaker, text}] -> (Converse messages before the new prompt, the new prompt).
    The profile read is replayed as a tool call so the model does not read it again every turn."""
    turns = [(t["speaker"], str(t["text"]).strip()[:MAX_TEXT]) for t in history[-MAX_HISTORY:]
             if isinstance(t, dict) and t.get("speaker") in ("ai", "elder") and str(t.get("text", "")).strip()]
    said: list[str] = []
    while turns and turns[-1][0] == "elder":  # everything the elder said since น้องหลาน last spoke is the prompt
        said.insert(0, turns.pop()[1])
    if not turns:  # น้องหลาน has not spoken yet: a fresh call, she reads the profile herself
        return [], CALL_STARTS + ("\n" + prepare_turn(" ".join(said)) if said else "")
    if said:
        prompt = prepare_turn(" ".join(said))
        if unclear and not tools.CALL["urgent"]:
            voice = tools.CALL["elder"].get("voice", DEFAULT_VOICE)
            prompt += f"\n{tools.SYSTEM_TAG} {UNCLEAR_NOTE.format(q=VOICES[voice]['q'])}"
    elif all(speaker == "ai" for speaker, _ in turns):
        # The website already played the fixed intro (greeting + "I am an AI", cached audio) and asks for the
        # rest of the opening while it plays.
        prompt = f"{tools.SYSTEM_TAG} {INTRO_DONE}"
    else:
        prompt = f"{tools.SYSTEM_TAG} พูดต่อ"
    # urgent: safety questions come first. The website sends the call state (phase, checklist, 5 Dec);
    # without it (the local test page) the guide counts the health questions here.
    note = None if tools.CALL["urgent"] else (state_note or guide_note(turns))
    if note:
        prompt += f"\n{tools.SYSTEM_TAG} {note}"
    messages: list[dict] = [
        {"role": "user", "content": [{"text": CALL_STARTS}]},
        {"role": "assistant", "content": [{"toolUse": {"toolUseId": PROFILE_TOOL_ID, "name": "get_elder_profile",
                                                       "input": {}}}]},
        {"role": "user", "content": [{"toolResult": {"toolUseId": PROFILE_TOOL_ID, "status": "success",
                                                     "content": [{"text": tools.get_elder_profile()}]}}]},
    ]
    for speaker, text in turns:
        role = "assistant" if speaker == "ai" else "user"
        if speaker == "elder":
            text = tools.clean_elder_text(text)
        last = messages[-1]
        if last["role"] == role and "text" in last["content"][-1]:
            last["content"][-1]["text"] += "\n" + text
        elif last["role"] == role:  # an elder line right after the profile result: same user message
            last["content"].append({"text": text})
        else:
            messages.append({"role": role, "content": [{"text": text}]})
    return messages, prompt  # turns ends with an ai line, so the replay ends on the agent


MAX_STATE_NOTE = 1500


def _state_note(payload: dict) -> str | None:
    """The call state the website worked out for this reply (its call_state.py): a short Thai note."""
    raw = payload.get("state_note")
    if not isinstance(raw, str) or not raw.strip():
        return None
    return raw.replace(tools.SYSTEM_TAG, "").strip()[:MAX_STATE_NOTE]


def _usage(result: object) -> dict:
    """Tokens of this turn (all model calls, tool rounds included) for the website's cost report."""
    try:
        u = result.metrics.accumulated_usage  # type: ignore[attr-defined]
        keys = ("inputTokens", "outputTokens", "cacheReadInputTokens", "cacheWriteInputTokens")
        return {k: int(u.get(k, 0) or 0) for k in keys}
    except Exception:
        return {}


def live_turn(payload: dict, agent_factory=build_agent) -> dict:
    """One reply of น้องหลาน for a call the LarnTorHa website runs (stateless: the website sends the profile and
    the whole chat every turn, and keeps the transcript, the analysis and the history).
    Returns {"text", "end", "urgent", "agent_ms"}; end = the agent saved the summary, i.e. it said goodbye."""
    started = time.perf_counter()
    elder = _profile(payload.get("profile"))
    history = payload.get("history") if isinstance(payload.get("history"), list) else []
    if elder is None:
        return _error("Send a profile with a nickname.")
    tools.ECHO = False
    # Old stories only in the greeting or when the elder's words touch them (recall_gate, 3 Dec).
    elder["last_story"] = gate_story(elder["last_story"], history)
    tools.start_call_with_profile(elder)
    messages, prompt = _replay(history, payload.get("unclear") is True, _state_note(payload))
    agent = agent_factory(elder["voice"], quiet=True, messages=messages)
    result = agent(prompt)
    reply = str(result).strip()
    if not reply and not call_over():  # only a tool call, no words (4 Dec eval): one short line
        result = agent(f"{tools.SYSTEM_TAG} {SAY_SOMETHING}")
        reply = str(result).strip()
    urgent = tools.CALL["urgent"][0] if tools.CALL["urgent"] else None
    return {"text": reply, "end": call_over(), "urgent": urgent, "agent_ms": _ms(started),
            "usage": _usage(result)}


async def live_turn_stream(payload: dict, agent_factory=build_agent):
    """live_turn() as events while the model writes, so the website can speak the first sentence early:

    {"type": "delta", "text": "..."}   the next piece of the reply
    {"type": "done", "text", "end", "urgent", "agent_ms", "first_ms"}   text = every piece joined (what was said)
    {"type": "error", "error": "..."}
    """
    started = time.perf_counter()
    elder = _profile(payload.get("profile"))
    history = payload.get("history") if isinstance(payload.get("history"), list) else []
    if elder is None:
        yield {"type": "error", **_error("Send a profile with a nickname.")}
        return
    tools.ECHO = False
    # Old stories only in the greeting or when the elder's words touch them (recall_gate, 3 Dec).
    elder["last_story"] = gate_story(elder["last_story"], history)
    tools.start_call_with_profile(elder)
    messages, prompt = _replay(history, payload.get("unclear") is True, _state_note(payload))
    agent = agent_factory(elder["voice"], quiet=True, messages=messages)
    parts: list[str] = []
    first_ms = None
    result = None
    async for event in agent.stream_async(prompt):
        if isinstance(event, dict) and isinstance(event.get("data"), str) and event["data"]:
            if first_ms is None:
                first_ms = _ms(started)
            parts.append(event["data"])
            yield {"type": "delta", "text": event["data"]}
        elif isinstance(event, dict) and "result" in event:
            result = event["result"]
    text = "".join(parts).strip() or (str(result).strip() if result is not None else "")
    if not text and not call_over():  # only a tool call, no words (4 Dec eval): one short line
        async for event in agent.stream_async(f"{tools.SYSTEM_TAG} {SAY_SOMETHING}"):
            if isinstance(event, dict) and isinstance(event.get("data"), str) and event["data"]:
                if first_ms is None:
                    first_ms = _ms(started)
                parts.append(event["data"])
                yield {"type": "delta", "text": event["data"]}
            elif isinstance(event, dict) and "result" in event:
                result = event["result"]
        text = "".join(parts).strip()
    urgent = tools.CALL["urgent"][0] if tools.CALL["urgent"] else None
    yield {"type": "done", "text": text, "end": call_over(), "urgent": urgent, "agent_ms": _ms(started),
           "first_ms": first_ms, "usage": _usage(result)}


async def handle_stream(payload: object, session_id: str, agent_factory=build_agent):
    """The same request as handle(), as events while the model writes:

    {"type": "cards", "cards": [...]}   a 🔴 card raised in code, before the model starts
    {"type": "delta", "text": "..."}    the next piece of the reply
    {"type": "done", "reply", "cards", "agent_ms", "first_ms", "call_over"}   the final reply; first_ms is when the
        first piece came; call_over is True when the agent has said goodbye and the app should hang up
    {"type": "error", "error": "..."}
    """
    error, step = _begin(payload, session_id, agent_factory)
    if error:
        yield {"type": "error", **error}
        return
    if step["prompt"] is None:
        yield {"type": "done", **_hangup(step)}
        return
    shown = step["sent_before"]
    early = tools.CALL["sent"][shown:]
    if early:  # the 🔴 card goes out first, so the page shows it before the reply
        shown += len(early)
        yield {"type": "cards", "cards": early}
    result, parts, first_ms = None, [], None
    async for event in step["agent"].stream_async(step["prompt"]):
        if isinstance(event, dict) and isinstance(event.get("data"), str) and event["data"]:
            if first_ms is None:
                first_ms = _ms(step["started"])
            parts.append(event["data"])
            yield {"type": "delta", "text": event["data"]}
        elif isinstance(event, dict) and "result" in event:
            result = event["result"]
    reply = (str(result) if result is not None else "".join(parts)).strip()
    done = {"type": "done", "reply": reply, "cards": tools.CALL["sent"][shown:], "agent_ms": _ms(step["started"]),
            "first_ms": first_ms, "call_over": call_over()}
    if "memory" in step:
        done["memory"] = step["memory"]
    yield done
