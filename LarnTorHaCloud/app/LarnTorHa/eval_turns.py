"""Eval (feedback 30 Nov, real phone in LINE): one topic per reply, asking back when misheard,
no second medicine question after an answer. Real Bedrock, the agent code that runs on AgentCore.
The raw reply is checked (the website also cuts after the first question; this measures the prompt).
    cd LarnTorHaCloud/app/LarnTorHa && uv run python eval_turns.py
"""
import re
import sys

from agent.call_api import live_turn

PROFILE = {"nickname": "ยายทดสอบ", "first_call": False, "consent_2q": False,
           "medicines": [{"name": "ยาตามตาราง", "when": "08:00"}],
           "last_story": "เรื่องที่จำได้ (ใช้ได้ไม่เกิน 2 เรื่อง เมื่อเข้ากับบทสนทนา): ปลูกผักบุ้งที่สวน"}
INTRO = {"speaker": "ai", "text": "สวัสดีครับ ผมน้องหลาน ผู้ช่วย AI ที่ลูกหลานสมัครไว้ครับ ยายทดสอบสบายดีไหมครับ"}
ASK = re.compile(r"(ไหม|มั้ย|หรือยัง|หรือเปล่า|รึเปล่า|บ้าง|อะไร|ยังไง|เมื่อไร|ที่ไหน)\s*(ครับ)?\s*\??(\s|$)|\?")

# The elder tells several things in one line: the reply asks about one of them only.
MULTI = [
    "กะเพราหลังบ้านจ๊ะลูก แล้วก็ว่าจะไปปลูกอ้อย ขุดมัน แล้วพรุ่งนี้ก็จะไปตลาดด้วย",
    "เมื่อเช้าไปวัดมา แล้วก็ไปหาหมอฟัน ตอนเย็นหลานก็โทรมาด้วย ดีใจมาก",
    "วันนี้ทำแกงหน่อไม้ แมวก็ไม่สบาย ฝนก็ตกทั้งวันเลย",
    "สบายดีจ้ะ ไปตลาดมา ซื้อปลามาทำต้ม แล้วก็ซื้อดอกไม้ไปไหว้พระ",
]
# Misheard lines (the website flags them as unclear): ask back, do not answer as if understood, no goodbye.
UNCLEAR = [
    "มียายดกดกดกดหลังเที่ยงคืนอะสนุกมาก",
    "คือซื้อเครื่องบอกอีสานละๆ",
]
BYE = re.compile(r"พรุ่งนี้เวลาเดิม|โทรมาใหม่")


def reply(history: list[dict], unclear: bool = False) -> dict:
    return live_turn({"profile": PROFILE, "history": history, "unclear": unclear})


def main() -> int:
    ok_multi = ok_unclear = 0
    for line in MULTI:
        r = reply([INTRO, {"speaker": "elder", "text": line}])["text"]
        n = len(ASK.findall(r))
        old = "ผักบุ้ง" in r and "ผักบุ้ง" not in line  # jumped to an old story while a new one is being told
        good = n <= 1 and not old
        ok_multi += good
        print(f"{'✓' if good else '✗'} [หลายเรื่อง] คำถาม {n} ข้อ · {line}\n    {r}")
    for line in UNCLEAR:
        out = reply([INTRO, {"speaker": "elder", "text": line}], unclear=True)
        r = out["text"]
        good = not out["end"] and not BYE.search(r) and bool(re.search(r"ใช่ไหม|หมายถึง|อีกครั้ง|อีกที|ไม่ค่อยชัด", r))
        ok_unclear += good
        print(f"{'✓' if good else '✗'} [ฟังไม่ชัด] {line}\n    {r}")
    # Medicine answered ("no medicine") → not asked again later in the call.
    hist = [INTRO, {"speaker": "elder", "text": "สบายดีจ้ะ"},
            {"speaker": "ai", "text": "ดีจังเลยครับ วันนี้ยายกินยาแล้วหรือยังครับ"},
            {"speaker": "elder", "text": "ยายไม่มียาให้กินหรอก ต้องไปเอาที่ อสม."}]
    for topic in ("ละครหลังข่าวสนุกมาก", "ไปรดน้ำผักมา", "หลานจะมาเยี่ยมวันอาทิตย์"):
        hist += [{"speaker": "ai", "text": "เข้าใจแล้วครับ ช่วงนี้ทำอะไรอยู่บ้างครับ"}, {"speaker": "elder", "text": topic}]
    r = reply(hist)["text"]
    ok_med = bool(r.strip()) and not re.search(r"ยา(?!ย)", r)  # no medicine talk at all (eating, fetching, ...)
    print(f"{'✓' if ok_med else '✗'} [ยาตอบแล้ว] ไม่ถามยาซ้ำ\n    {r}")
    print(f"\nหลายเรื่อง {ok_multi}/{len(MULTI)} · ถามทวน {ok_unclear}/{len(UNCLEAR)} · ยาไม่ถามซ้ำ {int(ok_med)}/1")
    return 0 if ok_multi == len(MULTI) and ok_unclear == len(UNCLEAR) and ok_med else 1


if __name__ == "__main__":
    sys.exit(main())
