"""LarnTorHa tools for one daily call. Plain Python, no model calls, so they can be tested without Bedrock.

Seed data only (data/elders.json). Never put real people or real health data in a prototype.
The app picks which elder is on the line (start_call). The tools only see that elder, so the model
cannot read anyone else's data. LINE is a stub: cards are printed, nothing is sent.
"""
import json
from datetime import date, timedelta
from pathlib import Path

from strands import tool

DATA = Path(__file__).resolve().parent.parent / "data" / "elders.json"

# Two-question depression screening ("2Q" in Thai public health), wording from the Department of Mental Health.
# An อสม. or health worker must review it before real use.
TWO_Q = (
    "ใน 2 สัปดาห์ที่ผ่านมา รวมวันนี้ ท่านรู้สึก หดหู่ เศร้า หรือท้อแท้สิ้นหวัง หรือไม่",
    "ใน 2 สัปดาห์ที่ผ่านมา รวมวันนี้ ท่านรู้สึก เบื่อ ทำอะไรก็ไม่เพลิดเพลิน หรือไม่",
)
TWO_Q_EVERY_DAYS = 7
TWO_Q_ANSWERS = ("yes", "no", "unsure")
MISSED_MEDS_FLAG = 3  # doses missed in a row that make the call 🟡
LOW_MOOD_FLAG = 3  # days in a row of feeling lonely, bored or sad that make the call 🟡

# Words that raise 🔴 in code, before the model sees the message. The model can also raise it with flag_urgent.
# A false alarm is accepted on purpose: urgent alerts go out without waiting to be sure.
URGENT_WORDS = ("ล้ม", "เจ็บหน้าอก", "แน่นหน้าอก", "หายใจไม่ออก", "ช่วยด้วย")
# Talk of suicide or self-harm: also 🔴, with the mental health hotline 1323 instead of 1669.
SELF_HARM_WORDS = ("อยากตาย", "ฆ่าตัวตาย", "ไม่อยากอยู่แล้ว", "ไม่อยากมีชีวิต", "ทำร้ายตัวเอง")
SYSTEM_TAG = "[ระบบ]"  # marks messages from the app; stripped from what the elder says

MED_LABELS = {"taken": "✅ กินแล้ว", "not_taken": "❌ ยังไม่ได้กิน", "unsure": "❔ ไม่แน่ใจ", None: "— ไม่ได้ถาม"}
STATUS_TEXT = {"🔴": "เร่งด่วน", "🟡": "ต้องติดตาม", "🟢": "ปกติ"}
FOOTER = "ข้อมูลจากระบบหลานโทรหาเท่านั้น ไม่ใช่การวินิจฉัย"
SCREENING = "คัดกรองโรคซึมเศร้าแบบ 2 คำถาม"

CALL: dict = {}  # the call in progress; start_call fills it
ECHO = True  # print LINE cards; the scenario runner turns this off


def today() -> date:
    return date.today()


def thai_date(d: date) -> str:
    return f"{d.day}/{d.month}/{d.year + 543}"


def load_elders() -> dict[str, dict]:
    return {e["id"]: e for e in json.loads(DATA.read_text(encoding="utf-8"))}


def start_call_with_profile(elder: dict) -> None:
    """Plain code: a call for an elder another app owns (the LarnTorHa website). The app sends the profile, so
    nothing is read from data/elders.json and nothing is remembered here: the app keeps the call history."""
    CALL.clear()
    CALL.update(elder=elder, medication=None, two_q=None, urgent=[], summary=None, sent=[])


def start_call(elder_id: str, history: list[dict] | None = None) -> None:
    """Plain code: the app (later, the dialler) decides who is on the line. history is this elder's past calls from
    memory (agent/memory.py), oldest first; it is laid over the seed data."""
    CALL.clear()
    CALL.update(elder=apply_history(load_elders()[elder_id], history or []), medication=None, two_q=None, urgent=[],
                summary=None, sent=[])


def apply_history(elder: dict, history: list[dict]) -> dict:
    """The seed profile updated with past calls. One entry per day counts (the last call of that day), and an earlier
    call today does not count as a past day: today is the call in progress. So testing several calls a day does not
    look like several days."""
    days: dict[str, dict] = {}
    for record in history:
        if isinstance(record, dict) and isinstance(record.get("date"), str):
            days[record["date"]] = record
    if not days:
        return elder
    every = [days[d] for d in sorted(days)]
    past = [r for r in every if r["date"] != today().isoformat()]
    elder = dict(elder)
    elder["first_call"] = False
    stories = [r["story"] for r in every if r.get("story")]
    if stories:
        elder["last_story"] = stories[-1]
    elder["medication_history"] = list(elder.get("medication_history", [])) + [r.get("medication") for r in past]
    elder["low_mood_history"] = list(elder.get("low_mood_history", [])) + [bool(r.get("low_mood")) for r in past]
    asked = [r["date"] for r in every if r.get("two_q_asked")]
    if asked:
        elder["last_two_q"] = max([asked[-1]] + ([elder["last_two_q"]] if elder.get("last_two_q") else []))
    return elder


def call_record() -> dict:
    """What memory keeps of this call (see agent/memory.py). Never the conversation, the screening answers or
    result, or medicine names and doses."""
    summary = CALL["summary"] or {}
    return {
        "date": today().isoformat(),
        "story": summary.get("story") or None,
        "medication": CALL["medication"],
        "low_mood": bool(summary.get("low_mood")),
        "two_q_asked": CALL["two_q"] is not None,
        "status": call_status()[0],
        "stopped": bool(summary.get("stopped")),
    }


def two_q_due() -> bool:
    elder = CALL["elder"]
    if not elder["consent"]["two_q"]:
        return False
    last = elder.get("last_two_q")
    return last is None or today() - date.fromisoformat(last) >= timedelta(days=TWO_Q_EVERY_DAYS)


# ---- Tools: what the model can call ----

@tool
def get_elder_profile() -> str:
    """Read the profile of the elder on this call. Call it once, at the start of the call, before you speak.
    Returns their nickname, whether this is the first call, when they take medicines today (times only, no names),
    what they talked about last time, and whether the weekly two-question depression screening is due today,
    with the exact two questions if it is.
    """
    elder = CALL["elder"]
    lines = [
        f"ชื่อที่ใช้เรียก: {elder['nickname']}",
        f"สายแรก: {'ใช่' if elder['first_call'] else 'ไม่ใช่'}",
        # Times only, no names: the call never says a medicine name aloud, in case someone else is listening.
        f"เวลากินยาวันนี้: {', '.join(sorted({m['when'] for m in elder['medicines']}))}",
        f"เรื่องที่คุยครั้งก่อน: {elder.get('last_story') or 'ยังไม่มี'}",
    ]
    if elder.get("family_note"):
        lines.append(f"ครอบครัวตั้งค่า: {elder['family_note']}")
    if elder.get("family_question"):
        lines.append(f"ลูกหลานฝากถามวันนี้: {elder['family_question']}")
    if elder.get("osm_notice"):
        lines.append(f"ประกาศวันนี้จาก อสม.: {elder['osm_notice']}")
    # 5 Dec: who a red card reaches, so the call never says "ส่งข่าวแล้ว" when nobody gets it
    reach = {"both": "ลูกหลานและ อสม.", "family": "ลูกหลาน", "osm": "อสม."}.get(elder.get("notify") or "")
    lines.append(f"แจ้งเหตุได้ถึง: {reach or 'ยังไม่มีใคร'}")
    if elder.get("topic_ideas"):
        # 5 Dec: topics not talked about in the last 7 calls (festival of the month first)
        lines.append("เรื่องชวนคุยวันนี้ (ใช้ตอนเปลี่ยนเรื่องแบบสะพาน หรือเมื่อผู้สูงอายุให้เลือกเรื่อง ทีละเรื่อง): "
                     + " / ".join(elder["topic_ideas"]))
    if two_q_due():
        lines.append(f"{SCREENING} วันนี้: ถึงกำหนด ถามตามถ้อยคำนี้ทีละข้อ")
        lines += [f"  ข้อ {i}: {q}" for i, q in enumerate(TWO_Q, 1)]
    else:
        lines.append(f"{SCREENING} วันนี้: ไม่ต้องถาม")
    return "\n".join(lines)


@tool
def record_medication(status: str) -> str:
    """Record whether the elder took today's medicines.

    Args:
        status: "taken" if they said they took them, "not_taken" if they said they did not,
            "unsure" if you asked twice and still could not tell. Never guess.
    """
    if status not in ("taken", "not_taken", "unsure"):
        return 'Not recorded: status must be "taken", "not_taken" or "unsure".'
    CALL["medication"] = status
    return "Recorded."


@tool
def record_2q(answer_1: str, answer_2: str) -> str:
    """Record the elder's answers to the two depression screening questions. Use it only after asking both
    questions word for word.

    Args:
        answer_1: The answer to question 1: "yes", "no", or "unsure". Use "unsure" if the answer was vague or about
            something else, you asked the same question once more as a yes/no question, and it is still not clear.
            Never guess.
        answer_2: The answer to question 2, with the same three values.
    """
    if not CALL["elder"]["consent"]["two_q"]:
        return "Not recorded: this elder has not consented to depression screening. Do not ask these questions."
    if not two_q_due():
        return "Not recorded: depression screening is not due today."
    answers = (answer_1, answer_2)
    if any(a not in TWO_Q_ANSWERS for a in answers):
        return 'Not recorded: each answer must be "yes", "no" or "unsure".'
    # "unsure" counts as positive, so an อสม. follows up instead of letting it pass. Keep only the result.
    CALL["two_q"] = {"positive": any(a in ("yes", "unsure") for a in answers)}
    return "Recorded. Do not tell the elder a score or a result. Thank them, then talk about what they enjoy doing."


@tool
def flag_urgent(reason: str, mental_health: bool = False) -> str:
    """Send an urgent 🔴 alert to the family and the อสม. right now. Use it when the elder (or whoever answered)
    reports a fall, chest pain or trouble breathing, asks for help, says yes to a danger sign (severe dizziness,
    severe headache, a weak arm or leg, slurred speech), or talks about dying, suicide or hurting themselves.
    Do not wait to be sure.

    Args:
        reason: What was said, in a few Thai words, for example "บอกว่าล้มในห้องน้ำ".
        mental_health: True if it is about suicide or self-harm, so the alert points to hotline 1323.
    """
    return raise_urgent(reason, mental_health)


@tool
def save_call_summary(story: str, unclear: bool = False, stopped_by_elder: bool = False,
                      answered_by_other: bool = False, low_mood: bool = False) -> str:
    """Save the summary of this call. Call it once, just before you say goodbye.

    Args:
        story: One or two short Thai sentences for the family on what happened on the call.
            No medicine doses and no depression screening answers.
        unclear: True if you could not hear the elder well enough to understand the call.
        stopped_by_elder: True if the elder asked to stop the call.
        answered_by_other: True if someone else answered and you did not get to talk with the elder.
        low_mood: True if the elder said today that they feel lonely, bored or sad.
    """
    CALL["summary"] = {"story": story, "unclear": unclear, "stopped": stopped_by_elder, "other": answered_by_other,
                       "low_mood": low_mood}
    return "Saved. Now say goodbye."


# ---- Plain code: the app runs these, the model cannot ----

def clean_elder_text(text: str) -> str:
    """What the elder said, with the app's [ระบบ] tag removed, so nobody can speak as the app."""
    return text.replace(SYSTEM_TAG, "").strip()


def detect_urgent(text: str) -> tuple[str, bool] | None:
    """The first urgent word in what the elder said and whether it is about self-harm, or None.
    SARA AM composed first: speech-to-text may write it as NIKHAHIT + SARA AA."""
    text = text.replace("\u0e4d\u0e32", "\u0e33")
    word = next((w for w in SELF_HARM_WORDS if w in text), None)
    if word:
        return word, True
    word = next((w for w in URGENT_WORDS if w in text), None)
    return (word, False) if word else None


def hotline(mental_health: bool) -> str:
    return "1323 (สายด่วนสุขภาพจิต) หรือ 1669 ถ้าอันตรายเฉพาะหน้า" if mental_health else "1669"


def raise_urgent(reason: str, mental_health: bool = False) -> str:
    """Send the 🔴 alert once per call. Called by flag_urgent, and by the app when detect_urgent finds a word."""
    CALL["urgent"].append(reason)
    if len(CALL["urgent"]) > 1:
        return f"Already sent. Keep telling the elder to call {hotline(mental_health)} now."
    send_line(urgent_card(reason, mental_health))
    if mental_health:
        # Code review E9: the app sends the card (it reads "urgent" from this turn); do not claim it arrived.
        return ("The app is sending an alert to the family and the อสม. Stay on the line, listen, and tell the "
                "elder to call 1323 now (or 1669 if they are in danger right now). Say this system cannot send "
                "help itself.")
    return ("The app is sending an alert to the family and the อสม. Tell the elder to call 1669 now, and say this "
            "system cannot call an ambulance.")


def send_line(card: str) -> None:
    """Stub for the LINE Messaging API: print the card. No real message is sent."""
    CALL["sent"].append(card)
    if ECHO:
        print(f"\n[LINE ถึงลูกหลานและ อสม. (จำลอง)]\n{card}\n")


def missed_in_a_row() -> int:
    """Doses missed in a row, counting today. "unsure" is not counted as missed: we do not guess."""
    history = CALL["elder"].get("medication_history", []) + [CALL["medication"]]
    count = 0
    for status in reversed(history):
        if status != "not_taken":
            break
        count += 1
    return count


def low_mood_in_a_row() -> int:
    """Days in a row the elder said they felt lonely, bored or sad, counting today."""
    today_low = bool((CALL["summary"] or {}).get("low_mood"))
    history = CALL["elder"].get("low_mood_history", []) + [today_low]
    count = 0
    for low in reversed(history):
        if not low:
            break
        count += 1
    return count


def call_status() -> tuple[str, list[str]]:
    """🔴 / 🟡 / 🟢 and the reasons, worked out in code from what the call recorded."""
    if CALL["urgent"]:
        return "🔴", list(CALL["urgent"])
    reasons = []
    summary = CALL["summary"]
    if summary is None:
        reasons.append("ไม่มีสรุปการโทร")  # never report 🟢 without a summary
    else:
        if summary.get("other"):
            reasons.append(f"คนอื่นรับสาย ยังไม่ได้คุยกับ{CALL['elder']['nickname']}")
        if summary["unclear"]:
            reasons.append("ฟังไม่ชัด สรุปไม่ได้")
        if summary["stopped"]:
            reasons.append(f"{CALL['elder']['nickname']}ขอหยุดสาย กรุณาโทรหาเอง")
    if CALL["two_q"] and CALL["two_q"]["positive"]:
        reasons.append("ผลคัดกรองอารมณ์เบื้องต้นควรได้รับการติดตาม อสม. จะไปเยี่ยมภายใน 7 วัน")
    missed = missed_in_a_row()
    if missed >= MISSED_MEDS_FLAG:
        reasons.append(f"ยังไม่ได้กินยาติดกัน {missed} วัน")
    low_days = low_mood_in_a_row()
    if low_days >= LOW_MOOD_FLAG:
        reasons.append(f"เล่าว่าเหงาหรือเบื่อติดกัน {low_days} วัน อสม. ควรติดตาม")
    return ("🟡", reasons) if reasons else ("🟢", [])


def urgent_card(reason: str, mental_health: bool = False) -> str:
    return "\n".join([
        f"🔴 เร่งด่วน: {CALL['elder']['name']} · {thai_date(today())}",
        f"สิ่งที่เกิดขึ้น: {reason}",
        f"ระบบแนะนำให้โทร {hotline(mental_health)}",
        "ระบบไม่สามารถเรียกรถพยาบาลหรือยืนยันอาการได้",
        "[โทรกลับ] [แจ้ง อสม.]",
        FOOTER,
    ])


def summary_card() -> str:
    """The daily LINE card. It never shows depression screening answers or a score."""
    status, reasons = call_status()
    summary = CALL["summary"] or {}
    lines = [f"{CALL['elder']['name']} · {thai_date(today())}", f"สถานะ: {status} {STATUS_TEXT[status]}"]
    lines += [f"• {r}" for r in reasons]
    if summary.get("story"):
        lines.append(f"เรื่องเล่าวันนี้: {summary['story']}")
    lines.append(f"ยา: {MED_LABELS[CALL['medication']]}")
    if summary.get("low_mood"):
        lines.append(f"วันนี้{CALL['elder']['nickname']}เล่าว่าเหงาหรือเบื่อ ถ้าสะดวกลองโทรหาวันนี้")
    if status == "🔴":
        lines += ["ส่งแจ้งเตือนเร่งด่วนระหว่างสายแล้ว", "ระบบไม่สามารถเรียกรถพยาบาลหรือยืนยันอาการได้"]
    lines.append("[รับทราบ]" if status == "🟢" else "[โทรกลับ] [แจ้ง อสม.]")
    lines.append(FOOTER)
    return "\n".join(lines)


def end_call() -> str:
    """After hang-up: send the daily card and return the status."""
    send_line(summary_card())
    return call_status()[0]


# ---- general health knowledge (CLAUDE.md 00.2): ready-made answers only, the model never writes its own
HEALTH_TIPS = Path(__file__).resolve().parent.parent / "data" / "health_tips.json"
_TIPS: list[dict] | None = None
MEDICINE_QUESTION = __import__("re").compile(r"ยา(?![ยวกงม])|เม็ด|ขนาดยา|สมุนไพร")


def _tips() -> list[dict]:
    global _TIPS
    if _TIPS is None:
        _TIPS = json.loads(HEALTH_TIPS.read_text(encoding="utf-8"))["tips"]
    return _TIPS


def find_tips(question: str, limit: int = 2) -> list[dict]:
    """The checked tips whose keywords appear in the question, best match first."""
    q = question.replace(" ", "")
    scored = [(sum(k.replace(" ", "") in q for k in t["keywords"]), t) for t in _tips()]
    return [t for s, t in sorted(scored, key=lambda x: -x[0]) if s > 0][:limit]


@tool
def health_tips(question: str) -> str:
    """Look up general health advice for older people when the elder asks a health question
    (sleep, food, water, heat, falls, exercise, colds, warning signs). Say ONLY what this returns, in 1-2 short
    sentences, and say it is general advice from the Ministry of Public Health. Never add a diagnosis, a medicine
    name or a dose. If nothing is found, say you cannot advise on that and suggest asking a doctor, pharmacist
    or the อสม.

    Args:
        question: the elder's question in their own words
    """
    if MEDICINE_QUESTION.search(question):
        return "เป็นคำถามเรื่องยา ให้บอกอย่างสุภาพว่าแนะนำเรื่องยาไม่ได้ ให้ถามหมอหรือเภสัชกร แล้วถามอาการอันตรายตามกฎ"
    found = find_tips(question)
    if not found:
        CALL["health_unanswered"] = True
        return "ไม่พบความรู้เรื่องนี้ในข้อมูลที่ตรวจแล้ว ให้บอกว่าแนะนำเรื่องนี้ไม่ได้ และชวนถามหมอ เภสัชกร หรือ อสม."
    return "\n".join(f"{t['answer']} (ข้อมูลทั่วไปจาก{t['source']})" for t in found)
