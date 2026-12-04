"""4 Dec (มายมิ้น): test calls were almost never green, because misheard lines counted as
something wrong. Green is the default; misheard or not talked about = unknown, never yellow by
itself; yellow needs a clear sentence from the elder; red never changes (a danger word in a
misheard line is still red, and น้องหลาน asks to confirm); gibberish never reaches the agent."""

from typing import Any

import pytest

from app.ai.analyzer import NOTE_SOME_UNCLEAR
from app.ai.live_call import LINES, confirm_turn, repeat_please
from app.domain.asr_quality import is_gibberish, is_unclear, unclear_ratio
from app.domain.line_cards import family_card_data
from app.domain.models import TranscriptTurn as T
from app.domain.red_flags import check_transcript
from app.domain.status import compute_status
from tests.factories import analysis, call, elder
from tests.test_agentcore import (  # noqa: F401
    FakeStreamRuntime,
    a_seed_elder,
    make,
    stream,
)
from tests.test_analyzer import StubClient, ai_output, run, tool_response

HI = T(speaker="ai", text="สวัสดีครับ ผมน้องหลาน ผู้ช่วย AI ครับ")


def said(text: str, conf: float | None = None) -> T:
    return T(speaker="elder", text=text, asr_confidence=conf)


@pytest.mark.parametrize(
    "text,gibberish",
    [
        ("ดกดกดก", True),
        ("ดกดกดก ม่าย ที่", True),
        ("อะ อะ อะ", True),
        ("", True),
        ("กดคนผมลมนก", True),  # Thai letters without one vowel
        ("ฮ่าฮ่าฮ่า", False),  # laughing is an answer
        ("555", False),
        ("ไปวัดมา ดีจ้าจ้าจ้า หลานมาด้วย", False),
        ("อือ", False),
        ("ใช่", False),
        ("เจ็บหน้าอก หาย ใจ ไม่ ค่อย ออก", False),
    ],
)
def test_gibberish(text: str, gibberish: bool) -> None:
    assert is_gibberish(text) is gibberish


def test_unclear_lines_and_ratio() -> None:
    assert is_unclear(said("ไปตลาดมา", 0.3))
    assert is_unclear(said("มียายดกดกดกดหลังเที่ยงคืน"))  # a garbled run inside
    assert not is_unclear(said("ไปตลาดมาจ้ะ", 0.9))
    assert not is_unclear(said("ไปวัดมา ดีจ้าจ้าจ้า"))
    assert not is_unclear(T(speaker="ai", text="ดกดกดก"))  # only the elder is judged
    assert unclear_ratio([HI, said("ดี", 0.9), said("ดกดกดก"), said("x", 0.2)]) == 0.67
    assert unclear_ratio([HI]) is None


# ------------------------------------------------------------------ rules


def test_yellow_rule_words_in_a_misheard_line_do_not_count() -> None:
    r = check_transcript([said("ลืม กิน ยา", 0.3)])
    assert r.risk == "green" and "unclear:ยังไม่ได้กินยา" in r.flags
    assert check_transcript([said("ลืมกินยามา 3 วันแล้ว", 0.92)]).risk == "yellow"


def test_red_in_a_misheard_line_is_still_red() -> None:
    r = check_transcript([said("เจ็บหน้าอก หาย ใจ ไม่ ค่อย ออก", 0.34)])
    assert r.risk == "red" and r.urgent_term == "เจ็บหน้าอก"


# ------------------------------------------------------------------ merge (after the call)


def test_ai_yellow_on_a_misheard_line_is_green_with_a_note() -> None:
    turns = [
        HI,
        said("สบายดีจ้ะ เมื่อเช้าทำแกงส้มกิน", 0.9),
        said("ปวด... อือ... หลัง... ม่าย...", 0.29),
        said("ไม่มีอะไรจ้ะ", 0.9),
    ]
    out = ai_output(
        risk_level="yellow",
        risk_reasons=["ปวดหลัง"],
        evidence=["ปวด... อือ... หลัง"],
        summary_family="วันนี้ยายบ่นปวดหลังครับ",
    )
    o = run(StubClient(tool_response(out)), turns)
    a = o.analysis
    assert a.risk_level == "green" and a.risk_reasons == [] and a.evidence == []
    assert a.listen_note == NOTE_SOME_UNCLEAR and "yellow_without_clear_evidence" in o.warnings
    assert "ปวดหลัง" not in a.summary_family  # written for a yellow that rested on misheard words
    assert NOTE_SOME_UNCLEAR in a.summary_osm


def test_ai_yellow_with_a_clear_quote_stays_yellow() -> None:
    turns = [HI, said("ช่วงนี้ไข้ขึ้นทุกคืนเลยหลาน", 0.9)]
    out = ai_output(risk_level="yellow", risk_reasons=["มีไข้"], evidence=["ไข้ขึ้นทุกคืน"])
    a = run(StubClient(tool_response(out)), turns).analysis
    assert a.risk_level == "yellow" and a.evidence == ["ไข้ขึ้นทุกคืน"] and a.listen_note is None


def test_ai_yellow_quoting_the_ai_is_not_evidence() -> None:
    turns = [T(speaker="ai", text="วันนี้กินยาแล้วหรือยังครับ"), said("ไปวัดมาจ้ะ", 0.9)]
    out = ai_output(risk_level="yellow", evidence=["กินยาแล้วหรือยัง"], med_taken=None)
    assert run(StubClient(tool_response(out)), turns).analysis.risk_level == "green"


def test_red_from_the_model_is_never_lowered_even_on_a_misheard_line() -> None:
    turns = [HI, said("หัว... ฟาด... พื้น", 0.3)]
    out = ai_output(risk_level="red", risk_reasons=["ล้มศีรษะกระแทก"], evidence=["หัว... ฟาด"])
    a = run(StubClient(tool_response(out)), turns).analysis
    assert a.risk_level == "red" and a.listen_note is None


def test_mostly_misheard_is_green_and_asks_the_family_to_call() -> None:
    turns = [HI, said("ดกดกดก"), said("อือ ที่", 0.3), said("ไปวัดมา", 0.9)]
    a = run(StubClient(tool_response(ai_output(evidence=[]))), turns).analysis
    assert a.risk_level == "green" and a.unclear_pct == 67 and a.transcript_quality == "poor"
    assert a.listen_note == "วันนี้สัญญาณไม่ชัด แนะนำโทรหายายสมศรีสักครั้ง"


def test_green_card_and_dashboard_show_the_note() -> None:
    note = "วันนี้สัญญาณไม่ชัด แนะนำโทรหาคุณยายสักครั้ง"
    c = call(a=analysis(transcript_quality="poor", listen_note=note))
    assert compute_status([c], []).status == "green"
    data = family_card_data("green", elder(), c)
    assert (note, "normal") in data.notes


# ------------------------------------------------------------------ live call


def test_gibberish_is_not_sent_to_the_agent_and_is_asked_again(make: Any) -> None:  # noqa: F811
    rt = FakeStreamRuntime(["ดีจังเลยครับ"])
    client, repo = make(rt)
    eid = a_seed_elder(repo)
    hist = [{"speaker": "ai", "text": HI.text}, {"speaker": "elder", "text": "ดกดกดก"}]
    events = stream(client, eid, hist)
    said = " ".join(e["text"] for e in events if e["type"] == "sentence")
    assert "ได้ยินไม่ชัด" in said and "พูดอีกทีได้ไหม" in said
    assert rt.calls == []  # the agent never saw it


def test_repeat_line_both_voices_and_not_for_real_words() -> None:
    hist = [HI, said("ดกดกดก")]
    male = repeat_please(hist, "male", "คุณยาย")
    female = repeat_please(hist, "female", "คุณยาย")
    assert male and male.text == "ขอโทษครับ ผมได้ยินไม่ชัด คุณยายพูดอีกทีได้ไหมครับ"
    assert female and female.text == "ขอโทษค่ะ หนูได้ยินไม่ชัด คุณยายพูดอีกทีได้ไหมคะ"
    assert repeat_please([HI, said("ไปตลาดมา", 0.3)]) is None  # unclear but words: the agent asks
    assert repeat_please([said("ดกดกดก")]) is None  # the opening always says AI first


def test_a_danger_word_misheard_says_1669_first_then_asks_to_confirm() -> None:
    hist = [HI, said("เจ็บหน้าอก หาย ใจ ไม่ ค่อย ออก", 0.34)]
    t = confirm_turn(hist, "เจ็บหน้าอก", False, "male", "คุณยาย")
    assert t is not None and t.urgent == "เจ็บหน้าอก"
    assert t.text.startswith(LINES["male"]["1669"])
    assert t.text.endswith("คุณยายบอกว่าเจ็บหน้าอกใช่ไหมครับ")
    # clear line: the usual 1669 reply, no confirming; self-harm: no "did you say", 1323 path
    assert confirm_turn([HI, said("เจ็บหน้าอก", 0.95)], "เจ็บหน้าอก", False) is None
    assert confirm_turn(hist, "พูดถึงการทำร้ายตัวเอง", True) is None


def test_misheard_danger_word_in_the_stream_still_says_1669(make: Any) -> None:  # noqa: F811
    rt = FakeStreamRuntime(["ดีจังเลยครับ"])
    client, repo = make(rt)
    eid = a_seed_elder(repo)
    hist = [
        {"speaker": "ai", "text": HI.text},
        {"speaker": "elder", "text": "เจ็บหน้าอก หาย ใจ", "asr_confidence": 0.3},
    ]
    events = stream(client, eid, hist)
    said = " ".join(e["text"] for e in events if e["type"] == "sentence")
    assert "1669" in said and "ใช่ไหม" in said
    done = next(e for e in events if e["type"] == "done")
    assert done["turn"]["urgent"] == "เจ็บหน้าอก"
