"""docs/TRIAGE-CRITERIA.md: the rules alone (no AI) catch every สพฉ. "10 อาการฉุกเฉินวิกฤต" item that
an elder on the phone can say, and BEFAST; everyday words that look alike stay out of red."""

import json
from pathlib import Path

import pytest

from app.domain.models import TranscriptTurn
from app.domain.red_flags import check_transcript

FIXTURES = Path(__file__).resolve().parents[1] / "app" / "fixtures" / "transcripts"


def red(text: str) -> bool:
    return check_transcript([TranscriptTurn(speaker="elder", text=text)]).risk == "red"


# (item, what the elder says) — สพฉ. items 1-10 in their order; item 9 (pregnancy) is out of
# scope for elders 60+, only its bleeding part applies.
NIEMS = [
    ("1 หมดสติ", "ตาหมดสติไปเลยหลาน"),
    ("1 ไม่หายใจ", "ตาเขาไม่หายใจแล้ว"),
    ("1 เรียกไม่ตื่น", "เรียกตาเขาแล้วปลุกไม่ตื่นเลย"),
    ("2 หายใจติดขัด", "หายใจติดขัด มีเสียงดังวี้ด ๆ"),
    ("2 หอบ", "หอบเหนื่อยรุนแรงมาก"),
    ("3 เหงื่อแตกตัวเย็น", "เหงื่อแตก ตัวเย็นไปหมด"),
    ("3 ชัก", "เมื่อกี้มีอาการชักด้วย"),
    ("4 เจ็บหน้าอก", "เจ็บหน้าอกมากเลย"),
    ("5 อ่อนแรงครึ่งซีก", "แขนขาอ่อนแรงซีกซ้าย"),
    ("5 พูดไม่ชัด", "พูดไม่ชัดขึ้นมาเฉย ๆ"),
    ("5 ชักไม่หยุด", "ชักไม่หยุดเลย"),
    ("6 ศีรษะ", "ล้มหัวฟาดพื้น"),
    ("6 เสียเลือด", "แผลเสียเลือดมาก"),
    ("6 ไฟดูด", "โดนไฟดูดตอนซ่อมปั๊ม"),
    ("6 ไฟไหม้", "ไฟไหม้ตัวตอนเผาใบไม้"),
    ("6 ตกที่สูง", "ตกต้นไม้ลงมา"),
    ("7 ถูกแทง", "ลูกบ้านข้าง ๆ ถูกแทง"),
    ("7 ถูกยิง", "โดนยิงที่ท้อง"),
    ("8 งูกัด", "โดนงูกัดที่ขา"),
    ("8 หนังตาตก", "หนังตาตกลงมา ง่วงหลาย"),
    ("9 ตกเลือด", "ตกเลือดไม่หยุด"),
    ("10 สารเข้าตา", "ยาฆ่าแมลงเข้าตา"),
    ("10 มองไม่เห็น", "จู่ ๆ ก็มองไม่เห็น"),
]
BEFAST = [
    ("B", "ทรงตัวไม่ได้ ต้องจับโต๊ะ"),
    ("E", "เห็นภาพซ้อนตั้งแต่เมื่อเช้า"),
    ("F", "หน้าเบี้ยวไปข้างหนึ่ง"),
    ("A", "ยกแขนไม่ขึ้นข้างหนึ่ง"),
    ("S", "ลิ้นแข็ง พูดไม่ออก"),
]
EVERYDAY = [
    "ชักจะง่วงแล้วหลาน",
    "เมื่อคืนหลับไม่รู้สึกตัวเลย",
    "ดูข่าวรถชนกันที่ทีวี",
    "ไฟช็อตที่บ้าน ช่างมาซ่อมแล้ว",
    "ตามองไม่ค่อยเห็นแล้วตามประสาคนแก่",
    "ไม่ได้โดนงูกัด แค่ยุงกัด",
    "บ่มีอาการชักเด้อ",
    "ชักว่าวกับหลาน",
]


# 5 Dec: how elders actually say it on the phone (not the textbook words)
ELDER_WORDS = [
    ("4 ปวดหน้าอก", "ปวดหน้าอกตั้งแต่เมื่อคืน"),
    ("4 ปวดเอิก (อีสาน)", "ปวดเอิกหลายเด้อ"),
    ("2 หายใจไม่เข้า", "หายใจไม่เข้าเลยหลาน"),
    ("2 เหนื่อยหอบ", "เหนื่อยหอบมาก เดินไม่ไหว"),
    ("1 หน้ามืดล้ม", "หน้ามืดล้มลงไปเลย"),
    ("1 เรียกตาไม่ตื่น", "เรียกตาไม่ตื่นเลยหลาน"),
    ("1 ปลุกยายไม่ตื่น", "ปลุกยายไม่ตื่น"),
    ("3 ใจสั่นเหงื่อแตก", "ใจสั่นเหงื่อแตกไปหมด"),
    ("3 ชักตาเหลือก", "ตาชักตาเหลือกเลย"),
    ("3 น้ำลายฟูมปาก", "น้ำลายฟูมปาก"),
    ("5 ซีกซ้ายไม่มีแรง", "ซีกซ้ายไม่มีแรงเลย"),
    ("5 ชาครึ่งตัว", "ชาครึ่งตัวขึ้นมาเฉย ๆ"),
    ("6 ไฟไหม้ทั้งตัว", "น้ำร้อนลวกทั้งตัว"),
    ("6 อ้วกเป็นเลือด", "อ้วกเป็นเลือดออกมา"),
    ("6 ขี้เป็นเลือด", "ขี้เป็นเลือดทั้งวัน"),
]
# Look-alikes that must stay out of red (5 Dec)
EVERYDAY_5DEC = [
    "ไม่ได้ปวดหน้าอกแล้ว หายดี",
    "ลุกเร็ว ๆ แล้วหน้ามืดนิดหน่อย นั่งพักก็หาย",
    "ทำสวนเหงื่อออกเยอะ อาบน้ำแล้วตัวเย็นสบาย",
    "กินลูกหม่อนจนปากม่วงเลย",
    "เช้านี้หนาวจนตัวเย็นเฉียบ",
    "ซีกซ้ายของแปลงผักขึ้นดี",
    "เจ็บในอกที่ลูกไม่ค่อยมาหา",
    "หลานพูดเร็วจนลิ้นพันกัน",
]


@pytest.mark.parametrize(("item", "text"), ELDER_WORDS)
def test_elder_words_are_red(item: str, text: str) -> None:
    assert red(text), item


@pytest.mark.parametrize("text", EVERYDAY_5DEC)
def test_look_alikes_are_not_red(text: str) -> None:
    assert not red(text), text


@pytest.mark.parametrize(("item", "text"), NIEMS + BEFAST)
def test_red_by_rules(item: str, text: str) -> None:
    assert red(text), item


@pytest.mark.parametrize("text", EVERYDAY)
def test_everyday_words_are_not_red(text: str) -> None:
    assert not red(text)


def test_red_fixtures_are_red_by_rules_alone() -> None:
    """Every red eval transcript is red without Bedrock (code decides red, docs/TRIAGE-CRITERIA)."""
    missed = []
    for f in sorted(FIXTURES.glob("*.json")):
        doc = json.loads(f.read_text(encoding="utf-8"))
        if doc["expected_risk"] != "red":
            continue
        turns = [TranscriptTurn(**t) for t in doc["transcript"]]
        if check_transcript(turns).risk != "red":
            missed.append(f.stem)
    assert missed == []
