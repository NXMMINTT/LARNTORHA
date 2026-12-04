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
        "สบายดีจ้ะ (ถอดเสียงไม่มั่นใจ)",
        [
            ("สบายดีจ้ะ", 0.41),
            ("วันนี้ไปตลาดมา", 0.48),
        ],
    ),
]

HAPPY = re.compile(r"ดีใจ|ดีจัง|เยี่ยม|สุดยอด|น่าสนุก|สนุกจัง|น่ารักจัง|ยินดีด้วย|เก่งมาก|ว้าว|โอ้โห")
REPEAT = re.compile(r"ได้ยินไม่ชัด|พูดอีก(ที|ครั้ง)|หมายถึง.{0,30}ใช่ไหม|ไม่ค่อยชัด")


async def _reply(history: list[dict], unclear: bool) -> tuple[str, int | None]:
    payload: dict = {"profile": PROFILE, "history": history}
    if unclear:
        payload["unclear"] = True
    if not BEFORE:
        payload["state_note"] = cs.note(cs.state(history), ME, R)
    text, first = "", None
    async for ev in live_turn_stream(payload):
        if ev.get("type") == "done":
            text, first = ev["text"], ev.get("first_ms")
    return text, first


def _website(text: str, history: list[dict]) -> str:
    """What the website lets through. Before: one question per reply (b35 cut after the first
    question). After: the call_state guards too."""
    if not BEFORE:
        text, _ = cs.filter_reply(text, cs.state(history))
    kept = []
    for s in cs.sentences(text):
        kept.append(s)
        if cs.is_question(s):
            break
    return " ".join(kept) or ("(" + as_voice("ผมฟังอยู่นะครับ") + ")")


def run() -> int:
    fails: list[str] = []
    firsts: list[int] = []
    for name, lines in SCENARIOS:
        print(f"\n=== {name} ({'ก่อน' if BEFORE else 'หลัง'}, เสียง{VOICE}) ===")
        history: list[dict] = [{"speaker": "ai", "text": INTRO}, {"speaker": "ai", "text": OPENING}]
        print(f"  น้องหลาน: {INTRO} {OPENING}")
        ai_replies: list[str] = []
        refused_med = False
        told_food = False
        for n, item in enumerate(lines, 1):
            said, conf = (item if isinstance(item, tuple) else (item, None))
            turn: dict = {"speaker": "elder", "text": said}
            if conf is not None:
                turn["asr_confidence"] = conf
            history.append(turn)
            print(f"  ยาย: {said}" + (f"  (confidence {conf})" if conf is not None else ""))
            unclear = BEFORE and conf is not None and conf < 0.55  # b35 sent this flag
            raw, first = asyncio.run(_reply(history, unclear))
            if first is not None:
                firsts.append(first)
            text = _website(raw, history)
            if not BEFORE and text.strip() != raw.strip():
                print(f"     (โมเดลเขียน: {raw})")
            history.append({"speaker": "ai", "text": text})
            ai_replies.append(text)
            print(f"  น้องหลาน: {text}" + (f"   [{first} ms]" if first is not None else ""))
            ss = cs.sentences(text)
            questions = [s for s in ss if cs.is_question(s)]
            health_q = [s for s in questions if cs.asked_items(s) and not cs.DANGER_ASK.search(s)]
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
            # what the elder said in this line counts from the next reply on
            told_food = told_food or "food" in cs.told_items(said)
            refused_med = refused_med or bool(re.search(r"ยา.*ไม่อยากตอบ|ไม่อยากตอบ.*ยา", said))
    print("\n--- ผล ---")
    for f in fails:
        print("ไม่ผ่าน:", f)
    if firsts:
        print(f"ประโยคแรก: median {statistics.median(firsts):.0f} ms, max {max(firsts)} ms ({len(firsts)} รอบ)")
    print(f"ไม่ผ่าน {len(fails)} ข้อ")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(run())
