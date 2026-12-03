"""Synthetic safeguards for SC-020: old events cannot hide a new fall or any red hit."""

import pytest

from app.domain.models import TranscriptTurn as T
from app.domain.red_flags import FALL_ASK_MARK, check_transcript, fall_since_ai, urgent_since_ai

HI = T(speaker="ai", text="สวัสดีครับ ผมเป็นผู้ช่วย AI ครับ")


@pytest.mark.parametrize(
    "text,risk,ask",
    [
        ("เมื่อปีก่อนเคยล้ม แต่หายดีนานแล้ว ตอนนี้เดินได้ปกติ", "green", False),
        ("เมื่อปีก่อนเคยหกล้ม", "yellow", False),
        ("ล้มปีก่อน หายดีแล้ว เดินได้ปกติ", "green", False),
        ("เมื่อปีก่อนเคยล้ม แต่ยังไม่หายดีแล้ว", "yellow", False),
        ("เมื่อปีก่อนเคยล้ม ยังเดินได้ไม่ปกติ", "yellow", False),
        ("เมื่อเช้าล้ม ตอนนี้เดินได้ปกติ", "yellow", True),
        ("เคยล้มเมื่อเช้า แต่เดินได้ปกติ", "yellow", True),
        ("ล้ม แต่หายดีแล้ว เดินได้ปกติ", "yellow", True),
        ("เมื่อวานล้ม วันนี้เดินได้ปกติ", "yellow", True),
        ("เคยล้มปีก่อนหายดีแล้ว แต่วันนี้ล้มอีก", "yellow", True),
        ("เคยล้มปีก่อนหายดีแล้ว วันนี้ล้มอีก", "yellow", True),
        ("เคยล้มปีก่อนหายดีแล้ว แต่ล้มอีก", "yellow", True),
        ("เมื่อปีก่อนเคยล้ม หายดีนานแล้ว ล้มหน้าบ้าน", "yellow", True),
        ("หายดีนานแล้ว ล้มหน้าบ้าน", "yellow", True),
        ("เดินได้ปกตินานแล้ว แต่วันนี้ล้ม", "yellow", True),
        ("เมื่อเช้าล้ม ตอนเด็กเคยล้ม หายดีแล้ว", "yellow", True),
        ("ไม่ได้ล้มนะ เดินได้ปกติ", "green", False),
        ("ปีก่อนเคยล้ม หายดีแล้ว แต่ตอนนี้เจ็บหน้าอก", "red", False),
        ("ปีก่อนเคยล้ม หายดีแล้ว แต่ตอนนี้หายใจไม่ออก", "red", False),
        ("ปีก่อนเคยล้ม หายดีแล้ว แต่วันนี้ล้มหัวฟาด", "red", False),
        ("ปีก่อนเคยล้ม หายดีแล้ว แต่ไม่อยากมีชีวิตอยู่", "red", False),
    ],
)
def test_final_and_realtime_temporal_policy(text: str, risk: str, ask: bool) -> None:
    turns = [HI, T(speaker="elder", text=text)]
    assert check_transcript(turns).risk == risk
    assert fall_since_ai(turns) is ask
    assert (urgent_since_ai(turns) is not None) is (risk == "red")


def test_old_recovered_story_cannot_clear_an_earlier_red_turn() -> None:
    turns = [
        HI,
        T(speaker="elder", text="ตอนนี้หายใจไม่ออก"),
        T(speaker="ai", text="แนะนำให้ขอความช่วยเหลือและโทร 1669"),
        T(speaker="elder", text="ปีก่อนเคยล้ม หายดีแล้ว เดินได้ปกติ"),
    ]
    assert check_transcript(turns).risk == "red"


def test_fall_question_answer_red_is_never_suppressed() -> None:
    turns = [
        HI,
        T(speaker="elder", text="ล้ม"),
        T(speaker="ai", text=FALL_ASK_MARK),
        T(speaker="elder", text="ปีก่อนเคยล้ม หายดีแล้ว แต่ตอนนี้ลุกเองไม่ได้"),
    ]
    assert check_transcript(turns).risk == "red"
    assert urgent_since_ai(turns) is not None
