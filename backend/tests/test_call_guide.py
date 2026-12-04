"""น้องหลาน is a companion: medicine once (+1 gentle near the end), sleep/food at most twice."""

from app.ai.analyzer import AnalysisContext
from app.ai.live_call import _grandchild_prompt
from app.domain.call_guide import asked, guide_note
from app.domain.models import TranscriptTurn


def t(speaker: str, text: str) -> TranscriptTurn:
    return TranscriptTurn(speaker=speaker, text=text)  # type: ignore[arg-type]


HELLO = t("ai", "สวัสดีครับ ผมน้องหลาน ผู้ช่วย AI ครับ วันนี้ทำอะไรอยู่ครับ")
MED_Q = t("ai", "น่าอร่อยจังครับ วันนี้กินยาแล้วหรือยังครับ")


def test_counts_only_questions_by_the_ai() -> None:
    history = [
        HELLO,
        t("elder", "กินยาแล้วไหมนะ จำไม่ได้"),  # the elder's words never count
        MED_Q,
        t("ai", "กินยาแล้ว เก่งมากครับ"),  # not a question
    ]
    assert asked(history)["medicine"] == 1


def test_no_note_before_any_health_question() -> None:
    assert guide_note([HELLO, t("elder", "สบายดีจ้า")]) is None


def test_after_one_medicine_question_it_waits_and_chats() -> None:
    note = guide_note([HELLO, t("elder", "ตำส้มตำ"), MED_Q, t("elder", "ไก่ออกไข่ห้าฟอง")])
    assert note and "ห้ามถามซ้ำตอนนี้" in note and "ใกล้ลา" in note


def test_late_in_the_call_one_gentle_retry_is_allowed() -> None:
    history = [HELLO, MED_Q] + [t("ai", "เล่าต่อเลยครับ")] * 5
    note = guide_note(history)
    assert note and "อีกครั้งเดียว" in note and "ห้ามถามเรื่องยาอีก" not in note


def test_after_two_medicine_questions_it_stops_and_marks_unconfirmed() -> None:
    note = guide_note([HELLO, MED_Q, t("elder", "เดี๋ยวค่อยว่ากัน"), MED_Q])
    assert note and "ห้ามถามเรื่องยาอีก" in note and "unsure" in note


def test_sleep_asked_twice_is_not_asked_again() -> None:
    sleep = t("ai", "เมื่อคืนนอนหลับดีไหมครับ")
    note = guide_note([HELLO, sleep, t("elder", "ก็งั้น ๆ"), sleep])
    assert note and "การนอน" in note


def test_danger_symptom_questions_are_never_limited() -> None:
    q = t("ai", "ตอนนี้เจ็บหน้าอกหรือหายใจไม่ออกไหมครับ")
    assert guide_note([HELLO, q, q, q]) is None


def ctx() -> AnalysisContext:
    return AnalysisContext(
        name="ยายสมศรี", age=74, medications=["ยาตามตาราง"], recent_topics=[], consent_2q=False
    )


def test_converse_prompt_is_a_companion_and_carries_the_note() -> None:
    history = [HELLO, MED_Q, t("elder", "เดี๋ยวค่อยว่ากัน"), MED_Q]
    p = _grandchild_prompt(ctx(), history, None, False)
    # 5 Dec: the call state's note (the elder's 1st turn: chat, no health or medicine question)
    assert "เพื่อนคุย ไม่ใช่พยาบาล" in p and "ช่วงคุยเล่น" in p and "หรือยาในรอบนี้" in p


def test_urgent_turn_drops_the_note() -> None:
    history = [HELLO, MED_Q, MED_Q]
    p = _grandchild_prompt(ctx(), history, "เจ็บหน้าอก", False)
    assert "ห้ามถามเรื่องยาอีก" not in p and "1669" in p


def test_grandma_is_not_medicine() -> None:
    assert asked([t("ai", "ยายไปวัดบ่อยไหมครับ"), t("ai", "ทางยาวไหมครับ")])["medicine"] == 0
    assert asked([t("ai", "เช้านี้ทานยาหรือยังครับ")])["medicine"] == 1


def test_an_answer_about_medicine_stops_the_second_question() -> None:
    # 30 Nov on a real phone: "ยายไม่มียาให้กินหรอก" and she still asked again near the end.
    lines = [HELLO, t("elder", "สบายดีจ้า"), MED_Q, t("elder", "ยายไม่มียาให้กินหรอก")]
    lines += [t("ai", "เข้าใจแล้วครับ ดูละครอะไรอยู่ครับ"), t("elder", "ละครหลังข่าว")] * 3
    note = guide_note(lines) or ""
    assert "ตอบเรื่องยาแล้ว" in note and "ถามซ้ำได้" not in note


def test_no_answer_still_allows_one_gentle_question() -> None:
    lines = [HELLO, t("elder", "สบายดีจ้า"), MED_Q, t("elder", "วันนี้ไปตลาดมา")]
    assert "ตอบเรื่องยาแล้ว" not in (guide_note(lines) or "")
    # "ยาย" is not about medicine
    assert "ตอบเรื่องยาแล้ว" not in (guide_note([MED_Q, t("elder", "ยายไปวัดมา")]) or "")
