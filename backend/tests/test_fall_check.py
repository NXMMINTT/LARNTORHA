"""Code review E12 (2 Dec): "ล้ม" alone is yellow and น้องหลาน asks at once (hurt where / up by
yourself / head hit). Can't get up, head hit, bad pain or bleeding in the answer = red + 1669.
"หกล้มลุกไม่ได้" and "หัวฟาด" are red straight away."""

import json
from typing import Any

import pytest

from app.ai.live_call import LINES, fall_check
from app.domain.models import TranscriptTurn as T
from app.domain.red_flags import (
    FALL_ASK_MARK,
    FALL_HURT_LABEL,
    check_transcript,
    fall_since_ai,
    urgent_since_ai,
)
from tests.test_agentcore import (  # noqa: F401
    FakeRuntime,
    FakeStreamRuntime,
    H,
    a_seed_elder,
    make,
    stream,
)

HI = T(speaker="ai", text="สวัสดีครับ ผมน้องหลาน ผู้ช่วย AI ครับ")
ASK = T(speaker="ai", text=LINES["male"]["fall_check"])


def said(text: str) -> T:
    return T(speaker="elder", text=text)


@pytest.mark.parametrize(
    "text,asks",
    [
        ("เมื่อเช้ายายล้มในห้องน้ำ", True),
        ("หกล้มตรงบันได", True),
        ("ไม่ได้ล้มนะ", False),
        ("เมื่อปีก่อนเคยล้ม", False),  # eval tricky-fall-last-year
        ("หกล้มลุกไม่ได้", False),  # red already: 1669, not the question
        ("ล้มหัวฟาด", False),
    ],
)
def test_a_fall_gets_the_question(text: str, asks: bool) -> None:
    assert fall_since_ai([HI, said(text)]) is asks
    assert (fall_check([HI, said(text)]) is not None) is asks


def test_the_question_is_asked_once_and_never_as_the_opening() -> None:
    assert fall_since_ai([HI, said("ล้ม"), ASK, said("ล้มอีกแล้ว")]) is False
    assert fall_check([said("ล้ม")]) is None  # no AI line yet: the opening says AI first


@pytest.mark.parametrize(
    "answer,label",
    [
        ("ลุกเองไม่ได้เลย", "ล้มศีรษะกระแทก/ลุกไม่ได้"),
        ("หัวไปกระแทกขอบโต๊ะ", "ล้มศีรษะกระแทก/ลุกไม่ได้"),
        ("เจ็บมากเลยลูก", FALL_HURT_LABEL),
        ("มีเลือดออกที่ขา", FALL_HURT_LABEL),
        ("เจ็บหลายเด้อ", FALL_HURT_LABEL),  # Isan
        ("ไม่เจ็บมากจ้ะ ลุกเองได้", None),
        ("ไม่มีเลือดออก ไม่ได้กระแทก", None),
    ],
)
def test_the_answer_is_judged_by_the_rules(answer: str, label: str | None) -> None:
    hit = urgent_since_ai([HI, said("ล้ม"), ASK, said(answer)])
    assert (hit[0] if hit else None) == label
    # The same in the after-call analysis (check_transcript sees the question before it)
    r = check_transcript([HI, said("ล้ม"), ASK, said(answer)])
    assert r.risk == ("red" if label else "yellow")


def test_pain_words_without_the_question_are_not_red() -> None:
    assert urgent_since_ai([HI, said("เจ็บมากเลยที่เข่า")]) is None


def test_female_voice_question_has_the_mark() -> None:
    assert FALL_ASK_MARK in LINES["female"]["fall_check"] and "คะ" in LINES["female"]["fall_check"]


def test_stream_asks_at_once_then_1669_on_cant_get_up(make: Any) -> None:  # noqa: F811
    rt = FakeStreamRuntime(["วันนี้อากาศดีนะครับ"])
    client, repo = make(rt)
    eid = a_seed_elder(repo)
    hist = [
        {"speaker": "ai", "text": HI.text},
        {"speaker": "elder", "text": "เมื่อเช้ายายล้มในห้องน้ำ"},
    ]
    events = stream(client, eid, hist)
    spoken = " ".join(e["text"] for e in events if e["type"] == "sentence")
    assert spoken == LINES["male"]["fall_check"]
    assert events[-1]["turn"]["urgent"] is None and events[-1]["turn"]["end"] is False
    assert rt.calls == []  # no model call: the question is fixed
    hist += [
        {"speaker": "ai", "text": LINES["male"]["fall_check"]},
        {"speaker": "elder", "text": "ลุกเองไม่ได้เลย"},
    ]
    events = stream(client, eid, hist)
    first = next(e["text"] for e in events if e["type"] == "sentence")
    assert "1669" in first and events[-1]["turn"]["urgent"]


def test_turn_without_runtime_asks_too(make: Any) -> None:  # noqa: F811
    client, repo = make(FakeRuntime(fail=True))
    eid = a_seed_elder(repo)
    r = client.post(
        "/v1/demo/live/turn",
        headers=H,
        json={
            "elder_id": eid,
            "role": "ai",
            "history": [{"speaker": "ai", "text": HI.text}, {"speaker": "elder", "text": "ล้มจ้ะ"}],
        },
    )
    assert r.status_code == 200, r.text
    assert json.loads(r.text)["text"] == LINES["male"]["fall_check"]
