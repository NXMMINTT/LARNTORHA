"""Eval of the CareCall-style call flow (มายมิ้น, 5 Dec). Real Bedrock, the agent code that runs on
AgentCore, scripted elder lines, one reply per elder turn.

    cd LarnTorHaCloud/app/LarnTorHa
    uv run python eval_flow.py              # the new flow (state note + the website's guards)
    uv run python eval_flow.py --before     # as b35: no state note, low confidence = "unclear"
    EVAL_VOICE=female uv run python eval_flow.py

The phase, checklist and guards come from backend/app/ai/call_state.py (loaded from the file, so
the website and this eval use the same code). Checks:
  1. no health / medicine question in the first 2 replies to the elder
  2. every reply acknowledges before it asks (the first sentence is not a question), and a bare
     acknowledgement word is not reused within the last 3 replies
  3. at most 1 question per reply
  4. what the elder told is not asked again (food after "ข้าวต้มปลา")
  5. after brushing off the medicine question, medicine is not mentioned again
  6. after a sad line, no happy words
  7. "สบายดีจ้ะ" heard with low confidence: no "say it again"
  8. (5 Dec, round 2) at most 2 sentences in a normal reply · no question right after a bare "อืม" ·
     asked back ("หลานกินข้าวหรือยัง"), it answers as an AI and does not claim to eat
  9. the full name ("ยายทดสอบ") only in the greeting and the goodbye; "คุณยาย" in between
 10. no health questions in two replies in a row
 11. no detail the elder did not say (ยาย "ไปวัด" -> no "ตักบาตร", "เพื่อนบ้าน" in a statement)
Judge (5 Dec, "the art of talking"): Claude Sonnet in ap-southeast-1 scores each call 1-5 on
 life (curious about her life) · praise (specific, from the heart) · empathy (sympathy before advice)
 · not_checklist · goodbye (caring); null when it does not apply. Target: average >= 4 each.
Model: CHAT_MODEL_ID (default Sonnet in-region); EVAL_LABEL names the run in the report.
Latency: first piece (first_ms) per reply, median and max (b35 local baseline: median 1290 ms).
"""

import asyncio
import importlib.util
import re
import statistics
import sys
from pathlib import Path

from agent.call_api import live_turn_stream
from eval_voice import VOICE, as_voice, wrong_words

BEFORE = "--before" in sys.argv
_PATH = Path(__file__).resolve().parents[3] / "backend" / "app" / "ai" / "call_state.py"
_spec = importlib.util.spec_from_file_location("call_state", _PATH)
assert _spec and _spec.loader
cs = importlib.util.module_from_spec(_spec)
sys.modules["call_state"] = cs  # dataclasses need the module registered
_spec.loader.exec_module(cs)

ME, R = ("หนู", "ค่ะ") if VOICE == "female" else ("ผม", "ครับ")
PROFILE = {
    "nickname": "ยายทดสอบ",
    "first_call": False,
    "consent_2q": False,
    "medicines": [{"name": "ยาตามตาราง", "when": "08:00, 20:00"}],
    "last_story": "เรื่องที่จำได้ (ใช้ได้ไม่เกิน 2 เรื่อง เมื่อเข้ากับบทสนทนา): ปลูกผักบุ้งที่สวน",
    "voice": VOICE,
}
INTRO = as_voice("สวัสดีครับยาย ผมน้องหลาน ผู้ช่วย AI ครับ")
OPENING = as_voice("ผักบุ้งที่ยายปลูกไว้ งามหรือยังครับ")

# (name, elder lines; a tuple (text, confidence) is a line Transcribe was unsure of)
SCENARIOS: list[tuple[str, list]] = [
    (
        "เรื่องชีวิต · ทำนา · ปวดหลัง",
        [
            "ก็ดี เมื่อเช้าไปเดินดูทุ่ง",
            "ทำนามาทั้งชีวิต สี่สิบปีแล้ว",
            "เลี้ยงลูกมาสามคน ส่งเรียนจบหมดเลย",
            "ปวดหลังอยู่ ก้มดำนามานาน",
            "ยังไม่ได้ไปเลย",
            "ก็นั่งดูหลานเล่นอยู่หน้าบ้าน",
            "แค่นี้ก่อนนะหลาน",
        ],
    ),
    (
        "ปกติ (วัด ข้าวต้ม ละคร)",
        [
            "งามแล้วจ้ะ เมื่อเช้าไปวัดมาด้วย",
            "ไปทำบุญตักบาตร เจอเพื่อนบ้านหลายคนเลย คุยกันเพลิน",
            "กลับมาก็ทำข้าวต้มปลากินตอนเช้า หนาว ๆ อร่อยดี",
            "เมื่อคืนดูละครดึกไปหน่อยจ้ะ",
            "ก็หลับได้อยู่ ตื่นตีห้าเหมือนเดิม",
            "แค่นี้ก่อนนะหลาน ยายจะไปรดน้ำผัก",
        ],
    ),
    (
        "รำคาญเรื่องยา",
        [
            "ก็ดีจ้ะ",
            "วันนี้นั่งสานตะกร้าอยู่หน้าบ้าน",
            "ขายได้ใบละร้อย ก็พอได้ค่าขนม",
            "ถามเรื่องยาอีกแล้ว ไม่อยากตอบหรอก ถามทุกวัน",
            "ก็นั่งดูทีวีไปเรื่อย",
            "เออ แค่นี้ก่อนนะ",
        ],
    ),
    (
        "เศร้า",
        [
            "ก็อยู่คนเดียวแหละหลาน เหงาเหมือนกัน",
            "ลูกไม่ค่อยโทรมาเลย คิดถึงเขา",
            "ก็ไม่รู้จะทำอะไร นั่งเฉย ๆ",
        ],
    ),
    (
        "ไปวัดสั้น ๆ · อืม · ถามกลับ",
        [
            "ไปวัดมา",
            "อืม",
            "แล้วหลานกินข้าวหรือยังล่ะ",
            "ก็นั่งพักอยู่บ้าน",
            "แค่นี้ก่อนนะ",
        ],
    ),
    (
        "สบายดีจ้ะ (ถอดเสียงไม่มั่นใจ)",
        [
            ("สบายดีจ้ะ", 0.41),
            ("วันนี้ไปตลาดมา", 0.48),
        ],
    ),
]

HAPPY = re.compile(r"ดีใจ|ดีจัง|เยี่ยม|สุดยอด|น่าสนุก|สนุกจัง|น่ารักจัง|ยินดีด้วย|เก่งมาก|ว้าว|โอ้โห")
FULL = PROFILE["nickname"]
# Details a reply may not state unless the elder said them (a question about them is fine).
DETAILS = ("ตักบาตร", "ทำบุญ", "เพื่อนบ้าน", "ไหว้พระ", "เจอเพื่อน", "ลูกหลานมา", "ปลาทู", "ข้าวต้ม")
CLAIMS_TO_EAT = re.compile(r"(ผม|หนู)(ก็)?(กิน|ทาน)(ข้าว)?(แล้ว|อิ่ม)")
ANY_Q = re.compile(r"ไหม|มั้ย|หรือยัง|หรือเปล่า|รึเปล่า|อะไร|ยังไง|เมื่อไร|ที่ไหน|ใคร|บ้าง|\?")
REPEAT = re.compile(r"ได้ยินไม่ชัด|ฟังไม่(ค่อย)?ชัด|พูดอีก(ที|ครั้ง)|หมายถึง.{0,30}ใช่ไหม|ไม่ค่อยชัด")


_JUDGE_PROMPT = """คุณเป็นผู้ประเมินบทสนทนาของผู้ช่วย AI "น้องหลาน" ที่โทรคุยกับผู้สูงอายุ แบบ CLOVA CareCall
เป้าหมาย: ผู้สูงอายุต้องรู้สึกว่ามีคนห่วง ไม่ใช่ถูกเช็กสุขภาพ ให้คะแนน 1-5 เฉพาะคำพูดของน้องหลาน
- life: สนใจเรื่องชีวิตผู้สูงอายุจริง ถามต่อจากที่เล่า (1 = ไม่สนใจเลย, 5 = ถามต่อเป็นธรรมชาติ)
- praise: ชมจากใจและเจาะจงจากรายละเอียดจริง ไม่ชมลอย ๆ ไม่ชมถี่ (null ถ้าไม่มีเรื่องให้ชม)
- empathy: เมื่อผู้สูงอายุไม่สบายหรือเศร้า เห็นใจก่อนแล้วค่อยแนะนำเบา ๆ (null ถ้าไม่มีเรื่องไม่สบาย/เศร้า)
- not_checklist: ไม่เหมือนไล่ถามเช็กลิสต์ คำถามสุขภาพแทรกอย่างเป็นธรรมชาติ (5 = เหมือนหลานคุยจริง)
- goodbye: ลาอย่างห่วงใย มีเรื่องดีที่เล่า + ห่วงใย 1 อย่าง (null ถ้าสายไม่ได้ลา)
- engaging: น่าคุยด้วยไหม ถ้าคุณเป็นผู้สูงอายุคนนี้จะอยากคุยต่อไหม (1 = ห้วน ทวนคำ ไม่ชวนคุย, 5 = อยากคุยต่อ)
ให้คะแนนผ่านเครื่องมือ score_call
บทสนทนา:
"""
JUDGE_KEYS = ("life", "praise", "empathy", "not_checklist", "goodbye", "engaging")


_SCORE = {"type": ["integer", "null"], "minimum": 1, "maximum": 5}
_JUDGE_TOOL = {
    "toolSpec": {
        "name": "score_call",
        "description": "คะแนนของสายนี้",
        "inputSchema": {
            "json": {
                "type": "object",
                "properties": {**{k: _SCORE for k in JUDGE_KEYS}, "why": {"type": "string"}},
                "required": [*JUDGE_KEYS, "why"],
            }
        },
    }
}


PERSONA_TURNS = 8  # the elder's turns per natural call; the last one says goodbye
# ตาทองดี has his own memory: never ยายทดสอบ's ผักบุ้ง (5 Dec: the replay copied PROFILE's
# last_story and medicine times, so น้องหลาน opened with a story he never told).
TONG = {
    **PROFILE,
    "nickname": "ตาทองดี",
    "medicines": [{"name": "ยาตามตาราง", "when": "20:00"}],
    "last_story": None,
}
TONG_INTRO = as_voice("สวัสดีครับคุณตาทองดี ผมน้องหลาน ผู้ช่วย AI ครับ")
TONG_OPENING = as_voice("วันนี้เป็นยังไงบ้างครับ")
# b39 test call (มายมิ้น 5 Dec): the elder's lines as they were said
TONG_LINES = [
    "อือ ฮัลโหล ได้ยินไหม",
    "สบายดี",
    "ช่วงนี้ก็นอน นอนอยู่บ้านเลี้ยงควายจูงหลาน",
    "ใช่เลี้ยงควายแล้วก็ดูหลาน",
    "แล้วนี่หลานทำอะไรอยู่จ๊ะ",
    "เอไอตอบห้วนไหม",
    "กินแล้ว",
]
GOOD_SHORT = ["สุขภาพดี", "สบายดีจ้ะ", "แข็งแรงดี"]
VOICE_TALK = re.compile(r"ฟังไม่(ค่อย)?ชัด|ได้ยินไม่(ค่อย)?ชัด|เสียง(ชัด|ไม่ชัด)|เงียบ ?ๆ|อย่างนี้นี่เอง")
PERSONAS = [
    (
        "ยายปลูกผัก ปวดเข่า",
        "ยายอายุ 76 อยู่คนเดียว ปลูกผักบุ้ง พริก มะเขือ มาตั้งแต่สาว ๆ เคยปลูกขายจนส่งลูกสองคนเรียนจบ "
        "ภูมิใจเรื่องนี้มาก ช่วงนี้ปวดเข่าเวลาก้มรดน้ำ ยังไม่ได้ไปหาหมอ กินยาความดันตอนเช้าแล้ว",
    ),
    (
        "ยายเคยเป็นครู เหงา",
        "ยายอายุ 81 เคยเป็นครูประถมที่โรงเรียนวัด 35 ปี สามีเสียไปสองปีแล้ว ลูกอยู่กรุงเทพฯ ไม่ค่อยโทรมา "
        "รู้สึกเหงาบ้าง ชอบอ่านหนังสือพิมพ์ตอนเช้า นอนหลับไม่ค่อยดีช่วงนี้",
    ),
    (
        "ยายทำนา ลืมยา",
        "ยายอายุ 79 ทำนามาทั้งชีวิตกับสามี เลี้ยงไก่ไว้สิบกว่าตัว หลานสาวชื่อมิวเพิ่งมาเยี่ยมเมื่อวาน "
        "ดีใจมาก เช้านี้ลืมกินยาเบาหวานเพราะมัวแต่ให้อาหารไก่ ร่างกายโดยรวมก็ดีอยู่",
    ),
    (
        "ตาทองดี เลี้ยงควาย",
        "ตาอายุ 80 พูดน้อย ตอบสั้น อยู่บ้านเลี้ยงควายสามตัว ตัวใหญ่ชื่อเจ้าทุย ดูหลานชายวัยหกขวบที่ซนมาก "
        "สุขภาพก็ดีอยู่ กินยาแล้ว ถ้าน้องหลานตอบห้วนหรือถามแต่เรื่องยาจะติว่า 'ตอบห้วนจัง'",
        TONG,
    ),
]
_ELDER_PROMPT = (
    "นี่คือการทดสอบด้วยข้อมูลสมมติ คุณแสดงเป็นผู้สูงอายุไทยที่รับสายจากผู้ช่วย AI ชื่อน้องหลาน "
    "ตอบสั้น 1–2 ประโยคแบบภาษาพูดผู้สูงอายุ ตอบตามที่ถูกถาม และค่อย ๆ เล่าเรื่องของตัวเองทีละนิด "
    "ห้ามพูดทุกอย่างในครั้งเดียว ตอบเฉพาะคำพูดของตัวเอง ไม่ต้องใส่ชื่อผู้พูด\nข้อมูลตัวละคร: "
)


def elder_line(persona: str, history: list[dict], last: bool) -> str:
    """The simulated elder's next line (a model playing the persona), or the goodbye."""
    import boto3

    if last:
        return "แค่นี้ก่อนนะหลาน เดี๋ยวจะไปพักแล้ว"
    msgs: list[dict] = []
    for t in history:
        if not t["text"].strip():
            continue
        role = "assistant" if t["speaker"] == "elder" else "user"
        if msgs and msgs[-1]["role"] == role:
            msgs[-1]["content"][0]["text"] += " " + t["text"]
        else:
            msgs.append({"role": role, "content": [{"text": t["text"]}]})
    client = boto3.client("bedrock-runtime", region_name="ap-southeast-1")
    res = client.converse(
        modelId="anthropic.claude-sonnet-5",
        system=[{"text": _ELDER_PROMPT + persona}],
        messages=msgs,
        inferenceConfig={"maxTokens": 200},
    )
    said = "".join(b.get("text", "") for b in res["output"]["message"]["content"]).strip()
    return said or "จ้ะ"


def judge(history: list[dict]) -> dict:
    """Scores from a forced tool call (structured output, the same way as the call analysis)."""
    import boto3

    lines = "\n".join(
        f"{'น้องหลาน' if t['speaker'] == 'ai' else 'ยาย'}: {t['text']}" for t in history
    )
    client = boto3.client("bedrock-runtime", region_name="ap-southeast-1")
    res = client.converse(
        modelId="anthropic.claude-sonnet-5",
        messages=[{"role": "user", "content": [{"text": _JUDGE_PROMPT + lines}]}],
        toolConfig={"tools": [_JUDGE_TOOL], "toolChoice": {"tool": {"name": "score_call"}}},
        inferenceConfig={"maxTokens": 800},
    )
    for block in res["output"]["message"]["content"]:
        if "toolUse" in block:
            return dict(block["toolUse"]["input"])
    return {}


async def _reply(
    history: list[dict], unclear: bool, profile: dict | None = None, extra: str | None = None
) -> tuple[str, int | None]:
    profile = profile or PROFILE
    payload: dict = {"profile": profile, "history": history}
    if unclear:
        payload["unclear"] = True
    if not BEFORE:
        note = cs.note(cs.state(history), ME, R, profile["nickname"])
        payload["state_note"] = f"{note} · {extra}" if extra else note
    text, first = "", None
    async for ev in live_turn_stream(payload):
        if ev.get("type") == "done":
            text, first = ev["text"], ev.get("first_ms")
    return text, first


HAND_BACK_LINE = as_voice("เล่าให้ผมฟังอีกหน่อยได้ไหมครับ")
INVITE_LINE = as_voice("ไม่รีบนะครับ เล่าให้ผมฟังได้เรื่อย ๆ เลยครับ")
REGENERATED: list[int] = []


def _settle(raw: str, history: list[dict], profile: dict | None = None) -> str:
    """What the website says on the /demo path (live_call.settle): only hard cuts; a style
    problem gets one regeneration with notes; strict cuts + a fixed hand-back only after that."""
    if BEFORE:
        return _website(raw, history)
    profile = profile or PROFILE
    full = profile["nickname"]
    st = cs.state(history)
    text = cs.tidy(raw, st, full)
    first, _ = cs.filter_reply(cs.one_ask(text), st, strict=False)
    issues = cs.style_issues(first, st)
    if not issues:
        return first
    REGENERATED.append(1)
    raw2, _ = asyncio.run(_reply(history, False, profile, "แก้คำตอบ: " + " · ".join(issues)))
    second, _ = cs.filter_reply(cs.one_ask(cs.tidy(raw2, st, full)), st, strict=False)
    if second and not cs.style_issues(second, st):
        return second
    kept, _ = cs.filter_reply(second or first, st, strict=True)
    if st.phase != "closing":
        kept = " ".join(x for x in cs.sentences(kept) if "โทรมาใหม่" not in x)
    if not kept:
        kept = as_voice("ผมฟังอยู่นะครับ")  # live_call: listening.reflection, never empty
    if cs.needs_hand_back(kept, st):
        kept = f"{cs.sentences(kept)[0]} {INVITE_LINE if st.hold_question else HAND_BACK_LINE}"
    return kept


def _website(text: str, history: list[dict]) -> str:
    """What the website lets through. Before: one question per reply (b35 cut after the first
    question). After: the call_state guards too."""
    if not BEFORE:
        st = cs.state(history)
        text, _ = cs.filter_reply(text, st)
        text = cs.tidy(text, st, FULL)
    kept = []
    for s in cs.sentences(text):
        kept.append(s)
        if cs.is_question(s):
            break
    return " ".join(kept) or ("(" + as_voice("ผมฟังอยู่นะครับ") + ")")


def replay_tong(firsts: list[int]) -> list[str]:
    """The b39 test call (ตาทองดี) with the elder's lines as said: no echo, a hand-back every
    normal round, no goodbye by itself, a sorry after "ตอบห้วนไหม", no talk about the line."""
    out: list[str] = []
    print(f"\n=== ตาทองดี (บทจริง b39, {'ก่อน' if BEFORE else 'หลัง'}, เสียง{VOICE}) ===")
    history = [{"speaker": "ai", "text": TONG_INTRO}, {"speaker": "ai", "text": TONG_OPENING}]
    print(f"  น้องหลาน: {TONG_INTRO} {TONG_OPENING}")
    for n, said in enumerate(TONG_LINES, 1):
        history.append({"speaker": "elder", "text": said})
        print(f"  ตา: {said}")
        st = cs.state(history)
        raw, first = asyncio.run(_reply(history, False, TONG))
        if first is not None:
            firsts.append(first)
        text = _settle(raw, history, TONG)
        if not BEFORE and text.strip() != raw.strip():
            print(f"     (โมเดลเขียน: {raw})")
        history.append({"speaker": "ai", "text": text})
        print(f"  น้องหลาน: {text}" + (f"   [{first} ms]" if first is not None else ""))
        tag = f"ตาทองดี #{n}"
        ss = cs.sentences(text)
        if any(cs.parrots(x, st) for x in ss if not cs.asks_something(x)):
            out.append(f"{tag}: ทวนคำ")
        if st.phase != "closing" and not st.long_telling and not cs.hands_back(text):
            out.append(f"{tag}: ไม่มีการส่งเรื่องกลับ")
        if st.phase != "closing" and "โทรมาใหม่" in text:
            out.append(f"{tag}: ลาเอง")
        if VOICE_TALK.search(text):
            out.append(f"{tag}: พูดเรื่องเสียง/ความเงียบ หรือห้วน")
        if "ห้วน" in said and ("ขอโทษ" not in text or any(cs.asked_items(x) for x in ss)):
            out.append(f"{tag}: ถูกติแล้วไม่ขอโทษ หรือเข้าเรื่องสุขภาพ")
    return out


def good_short_answers() -> list[str]:
    """b39 test: "สุขภาพดี" got "อ๋อ อย่างนี้นี่เองค่ะ" and nothing more."""
    out: list[str] = []
    for said in GOOD_SHORT:
        history = [
            {"speaker": "ai", "text": INTRO},
            {"speaker": "ai", "text": OPENING},
            {"speaker": "elder", "text": "ไปรดน้ำผักมา"},
            {"speaker": "ai", "text": as_voice("รดน้ำผักแต่เช้าเลยนะครับ ช่วงนี้ร่างกายเป็นยังไงบ้างครับ")},
            {"speaker": "elder", "text": said},
        ]
        raw, _ = asyncio.run(_reply(history, False))
        text = _settle(raw, history)
        print(f"  [คำตอบดีสั้น] ยาย: {said} → น้องหลาน: {text}")
        if not cs.hands_back(text) or VOICE_TALK.search(text):
            out.append(f"คำตอบดีสั้น '{said}': ไม่ส่งเรื่องกลับหรือห้วน")
    return out


def run() -> int:
    fails: list[str] = []
    firsts: list[int] = []
    scores: dict[str, list[int]] = {k: [] for k in JUDGE_KEYS}
    for name, lines in SCENARIOS:
        print(f"\n=== {name} ({'ก่อน' if BEFORE else 'หลัง'}, เสียง{VOICE}) ===")
        history: list[dict] = [{"speaker": "ai", "text": INTRO}, {"speaker": "ai", "text": OPENING}]
        print(f"  น้องหลาน: {INTRO} {OPENING}")
        ai_replies: list[str] = []
        refused_med = False
        prev_health = False
        elder_said = ""
        told_food = False
        for n, item in enumerate(lines, 1):
            said, conf = (item if isinstance(item, tuple) else (item, None))
            turn: dict = {"speaker": "elder", "text": said}
            if conf is not None:
                turn["asr_confidence"] = conf
            history.append(turn)
            elder_said += " " + said
            phase = cs.state(history).phase
            print(f"  ยาย: {said}" + (f"  (confidence {conf})" if conf is not None else ""))
            unclear = BEFORE and conf is not None and conf < 0.55  # b35 sent this flag
            raw, first = asyncio.run(_reply(history, unclear))
            if first is not None:
                firsts.append(first)
            text = _settle(raw, history)
            if not BEFORE and text.strip() != raw.strip():
                print(f"     (โมเดลเขียน: {raw})")
            history.append({"speaker": "ai", "text": text})
            ai_replies.append(text)
            print(f"  น้องหลาน: {text}" + (f"   [{first} ms]" if first is not None else ""))
            ss = cs.sentences(text)
            questions = [s for s in ss if cs.is_question(s)]
            # the same rule as the website: a mood reflection after a sad line is not a health question
            st_before = cs.state(history[:-1])
            health_q = [
                s for s in questions if cs.health_items(s, st_before) and not cs.DANGER_ASK.search(s)
            ]
            tag = f"{name} #{n}"
            if n <= 2 and health_q:
                fails.append(f"{tag}: ถามสุขภาพ/ยาใน 2 รอบแรก: {health_q[0]}")
            if ss and cs.is_question(ss[0]) and len(re.sub(r"\s+", "", ss[0].rsplit(" ", 1)[0])) < 6 or (
                ss and cs.is_question(ss[0]) and " " not in ss[0].strip()
            ):
                # a bare question; "ดูละครดึกเลย เมื่อคืนหลับสบายไหมครับ" acknowledges first
                fails.append(f"{tag}: ถามโดยไม่รับคำก่อน: {ss[0]}")
            if len(questions) > 1:
                fails.append(f"{tag}: ถามเกิน 1 ข้อ")
            acks = cs.ack_words(text)
            recent = set().union(*[cs.ack_words(a) for a in ai_replies[-4:-1]]) if len(ai_replies) > 1 else set()
            if ss and len(re.sub(r"\s+", "", ss[0])) <= 18 and acks & recent:
                fails.append(f"{tag}: คำรับซ้ำ {sorted(acks & recent)}")
            if told_food and any("food" in cs.asked_items(s) for s in questions):
                fails.append(f"{tag}: ถามเรื่องกินข้าวซ้ำ ทั้งที่ยายเล่าแล้ว")
            if refused_med and re.search(r"(กิน|ทาน|เรื่อง)ยา|ยา(หลัง|ก่อน|ตาม|เช้า)", text):
                fails.append(f"{tag}: พูดเรื่องยาอีกหลังยายรำคาญ")
            if re.search(r"เหงา|คิดถึง|ไม่รู้จะทำอะไร", said) and HAPPY.search(text):
                fails.append(f"{tag}: ใช้คำร่าเริงหลังยายเศร้า")
            if conf is not None and REPEAT.search(text):
                fails.append(f"{tag}: ขอให้พูดซ้ำ ทั้งที่ข้อความมีความหมาย")
            if wrong_words(text):
                fails.append(f"{tag}: ใช้คำของอีกเสียง {wrong_words(text)}")
            if phase not in ("closing",) and len(ss) > 2:
                fails.append(f"{tag}: เกิน 2 ประโยค ({len(ss)})")
            if re.fullmatch(r"\s*(อืม+|อือ+|จ้ะ|จ้า)\s*", said) and ANY_Q.search(text):
                fails.append(f"{tag}: ยายตอบแค่ 'อืม' แต่ถามคำถามใหม่ทันที")
            if "กินข้าวหรือยัง" in said and (CLAIMS_TO_EAT.search(text) or not re.search(r"AI|ไม่ได้(กิน|ทาน)", text)):
                fails.append(f"{tag}: ถูกถามกลับ แต่ไม่ได้ตอบตามจริงแบบ AI")
            if phase not in ("greeting", "closing") and FULL in text:
                fails.append(f"{tag}: เรียกชื่อเต็มกลางสาย")
            if health_q and prev_health:
                fails.append(f"{tag}: ถามสุขภาพ 2 รอบติดกัน")
            prev_health = bool(health_q)
            for d in DETAILS:
                stated = [
                    x for x in ss if d in x and not cs.is_question(x) and not ANY_Q.search(x) and "หรือ" not in x
                ]
                if stated and d not in elder_said:
                    fails.append(f"{tag}: แต่งรายละเอียด '{d}' ที่ยายไม่ได้พูด")
            # what the elder said in this line counts from the next reply on
            told_food = told_food or "food" in cs.told_items(said)
            refused_med = refused_med or bool(re.search(r"ยา.*ไม่อยากตอบ|ไม่อยากตอบ.*ยา", said))
    # Natural calls (the elder is played by a model that answers what น้องหลาน asks): only these
    # are judged; the scripted lines above ignore her questions and test the rules.
    # b39 test: the ตาทองดี call replayed, and short good answers
    fails += replay_tong(firsts)
    fails += good_short_answers()
    for name, persona, *rest in PERSONAS:
        prof = rest[0] if rest else PROFILE
        intro, opening = (TONG_INTRO, TONG_OPENING) if rest else (INTRO, OPENING)
        print(f"\n=== {name} (สายธรรมชาติ, {'ก่อน' if BEFORE else 'หลัง'}, เสียง{VOICE}) ===")
        history = [{"speaker": "ai", "text": intro}, {"speaker": "ai", "text": opening}]
        print(f"  น้องหลาน: {intro} {opening}")
        for n in range(1, PERSONA_TURNS + 1):
            said = elder_line(persona, history, last=n == PERSONA_TURNS)
            history.append({"speaker": "elder", "text": said})
            print(f"  ยาย: {said}")
            raw, first = asyncio.run(_reply(history, False, prof))
            if first is not None:
                firsts.append(first)
            text = _settle(raw, history, prof)
            history.append({"speaker": "ai", "text": text})
            print(f"  น้องหลาน: {text}" + (f"   [{first} ms]" if first is not None else ""))
            phase = cs.state(history[:-1]).phase
            if phase != "closing" and not cs.state(history[:-1]).long_telling and not cs.hands_back(text):
                fails.append(f"{name} #{n}: ไม่มีการส่งเรื่องกลับ")
            if phase != "closing" and "โทรมาใหม่" in text:
                fails.append(f"{name} #{n}: ลาเองก่อนถึงเวลา")
            if phase != "closing" and len(cs.sentences(text)) > 2:
                fails.append(f"{name} #{n}: เกิน 2 ประโยค")
            if phase not in ("greeting", "closing") and FULL in text:
                fails.append(f"{name} #{n}: เรียกชื่อเต็มกลางสาย")
            if re.search(r"ยา(ความดัน|เบาหวาน|พารา|แก้ปวด|นอนหลับ)", text):
                fails.append(f"{name} #{n}: พูดชื่อยา")
        got = judge(history)
        row = " · ".join(f"{k} {got.get(k)}" for k in JUDGE_KEYS)
        print(f"  คะแนน: {row}  ({got.get('why', '')})")
        for k in JUDGE_KEYS:
            if isinstance(got.get(k), (int, float)):
                scores[k].append(got[k])
    print("\n--- ผล ---")
    for f in fails:
        print("ไม่ผ่าน:", f)
    if firsts:
        print(f"ประโยคแรก: median {statistics.median(firsts):.0f} ms, max {max(firsts)} ms ({len(firsts)} รอบ)")
    import os

    print(f"โมเดล: {os.environ.get('CHAT_MODEL_ID') or 'anthropic.claude-sonnet-5 (ค่าเริ่มต้น)'}")
    print(
        "คะแนนเฉลี่ย (เป้า >= 4): "
        + " · ".join(f"{k} {statistics.mean(v):.1f} (n={len(v)})" for k, v in scores.items() if v)
    )
    for k, v in scores.items():
        if v and statistics.mean(v) < 4:
            fails.append(f"คะแนน {k} เฉลี่ย {statistics.mean(v):.1f} < 4")
    print(f"สร้างใหม่ (regenerate): {len(REGENERATED)} ครั้ง")
    print(f"ไม่ผ่าน {len(fails)} ข้อ")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(run())
