"""The topic bank (5 Dec): many topics, fresh every day, festivals of the month first."""

import re
from datetime import UTC, datetime, timedelta

from app.ai import call_state as cs
from app.ai import topics
from app.ai.agentcore import build_profile
from app.domain.models import CallAnalysis, CallResult, TranscriptTurn
from tests.factories import elder

DEC5 = datetime(2026, 12, 5, 2, 0, tzinfo=UTC)


def _call(day: datetime, talked: list[str]) -> CallResult:
    a = CallAnalysis(
        summary_family="คุยกันแล้ว", summary_osm="คุยกันแล้ว", topics=talked[:5], risk_level="green"
    )
    return CallResult(
        id=f"c{day.isoformat()}",
        elder_id="eld_1",
        started_at=day,
        duration_sec=300,
        outcome="answered",
        analysis=a,
        received_at=day,
    )


def test_the_bank_is_big_and_safe() -> None:
    assert len(topics.BANK) >= 60
    assert len({t.key for t in topics.BANK}) == len(topics.BANK)
    assert len({t.category for t in topics.BANK}) == 10
    banned = re.compile(r"เงิน|บัญชี|OTP|กินยา|ยาอะไร|ยาสมุนไพร|โรค|ตาย|เสียชีวิต|ป่วย|เจ็บ")
    for t in topics.BANK:
        assert t.ask.endswith("{q}") and t.words, t.key
        assert not banned.search(t.ask), t.key
    # a festival for every month
    assert all(any(m in t.months for t in topics.BANK) for m in range(1, 13))


def test_a_festival_of_the_month_comes_first() -> None:
    ideas = topics.pick([], DEC5, seed="eld_1")
    assert len(ideas) == 3 and ideas[0].months and 12 in ideas[0].months
    assert len({t.category for t in ideas}) == 3  # one per category
    assert not any(t.months and 12 not in t.months for t in ideas)
    assert topics.pick([], DEC5, seed="eld_1") == ideas  # same elder, same day: same ideas


def test_five_days_in_a_row_never_repeat_a_topic() -> None:
    calls: list[CallResult] = []
    seen: list[str] = []
    for d in range(5):
        day = DEC5 + timedelta(days=d)
        ideas = topics.pick(calls, day, seed="eld_1")
        assert len(ideas) == 3
        seen.extend(t.key for t in ideas)
        # she talked about all three: the call topics say so
        calls.insert(0, _call(day, [t.words[0] for t in ideas]))
    assert len(seen) == len(set(seen)) == 15


def test_topics_the_family_put_off_are_never_picked() -> None:
    for d in range(10):
        ideas = topics.pick([], DEC5 + timedelta(days=d), avoid=["หลาน", "วัด"], seed=f"e{d}")
        assert not any("หลาน" in t.ask or "วัด" in t.ask for t in ideas)


def test_categories_she_likes_come_up_more() -> None:
    liked = [_call(DEC5 - timedelta(days=1), ["ละคร"]), _call(DEC5 - timedelta(days=2), ["ลิเก"])]
    ideas = topics.pick(liked, DEC5, seed="eld_1")
    assert any(t.category == topics.FUN for t in ideas)
    assert not any(t.key in ("tv_drama", "likay") for t in ideas)  # but not the same topic again


def test_the_profile_carries_todays_ideas_in_the_voice() -> None:
    p = build_profile(elder(), [], [], [], DEC5, gender="female")
    ideas = p["topic_ideas"]
    assert len(ideas) == 3 and all(i["ask"].endswith("คะ") for i in ideas)
    assert build_profile(elder(), [], [], [], DEC5)["topic_ideas"][0]["ask"].endswith("ครับ")


def _h(*lines: tuple[str, str]) -> list[TranscriptTurn]:
    return [TranscriptTurn(speaker=s, text=t) for s, t in lines]  # type: ignore[arg-type]


IDEAS = [
    {"category": "เทศกาลและฤดูกาล", "ask": "ใกล้ปีใหม่แล้ว ปีใหม่ที่บ้านทำอะไรกันบ้างครับ", "words": "ปีใหม่"},
    {"category": "เพลงและความบันเทิง", "ask": "ชอบฟังเพลงลูกทุ่งของใครครับ", "words": "เพลง ลูกทุ่ง"},
]
KANOM = (
    ("ai", "สวัสดีครับยาย ผมน้องหลาน ผู้ช่วย AI ครับ ตอนนี้ทำอะไรอยู่ครับ"),
    ("elder", "ทำขนมอยู่"),
    ("ai", "ทำขนมอะไรครับ"),
    ("elder", "ขนมชั้น"),
    ("ai", "ทำไว้ให้ใครกินครับ"),
    ("elder", "ให้หลาน มันชอบ"),
)


def test_the_bridge_and_the_offer_use_todays_ideas() -> None:
    st = cs.state_for(_h(*KANOM), {"topic_ideas": IDEAS})
    assert st.switch_topic
    st.health_asks, st.phase = 1, "chat"  # no health question due
    assert "ปีใหม่ที่บ้านทำอะไรกันบ้าง" in cs.topic_note(st)
    assert not cs.digs_deeper("ทำขนมเก่งแบบนี้ ปีใหม่ทำขนมไปทำบุญไหมครับ", st)
    asked = cs.state_for(
        _h(("ai", "สวัสดีครับยาย ผมน้องหลาน ผู้ช่วย AI ครับ"), ("elder", "เล่าเรื่องอะไรดีล่ะ")),
        {"topic_ideas": IDEAS},
    )
    assert cs.offer_line(asked) == "อยากฟังเรื่องเทศกาลและฤดูกาลครับ ใกล้ปีใหม่แล้ว ปีใหม่ที่บ้านทำอะไรกันบ้างครับ"
    # she already told about ปีใหม่: the next idea
    told = cs.state_for(_h(("ai", "สวัสดีครับ"), ("elder", "ปีใหม่นี้ลูกจะกลับมา")), {"topic_ideas": IDEAS})
    assert "เพลงลูกทุ่ง" in cs.offer_line(told)
