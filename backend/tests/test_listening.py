"""น้องหลาน listens first (4 Dec): the rules in app/ai/listening.py and in the streamed call."""

from collections.abc import Iterator
from typing import Any

from app.ai import listening
from app.ai.live_call import agent_turn_stream
from app.domain.models import TranscriptTurn


def ai(text: str) -> TranscriptTurn:
    return TranscriptTurn(speaker="ai", text=text)


def elder(text: str) -> TranscriptTurn:
    return TranscriptTurn(speaker="elder", text=text)


STORY = "วันนี้ไปตลาดมา ซื้อผักบุ้งกับปลาทูมาทำกับข้าว เจอเพื่อนบ้านก็คุยกันนาน"
OPEN = ai("สวัสดีครับยาย ผมน้องหลาน ผู้ช่วย AI ครับ วันนี้เป็นยังไงบ้างครับ")


def test_telling_closing_and_asking_back() -> None:
    assert listening.is_telling(STORY)
    for short in ("ก็ดี", "อือ", "ก็ดีจ้ะ", "สบายดี", "ไม่มีอะไร"):
        assert listening.closes_topic(short) and not listening.is_telling(short)
    assert listening.asks_back("แล้วหลานกินข้าวหรือยังล่ะ")
    assert not listening.is_telling("แล้วหลานกินข้าวหรือยังล่ะ")


def test_at_most_one_question_in_three_replies_while_telling() -> None:
    # asked in the last reply and the elder keeps telling: this reply must not ask
    h = [OPEN, elder(STORY)]
    assert listening.listen_only(h)
    # no question in the last two replies: one may be asked again
    h2 = [OPEN, elder(STORY), ai("ไปตลาดมาเหรอครับ"), elder(STORY), ai("อ๋อ ได้ปลาทูด้วย"), elder(STORY)]
    assert not listening.listen_only(h2)
    # a short closing answer: time for a new question
    assert not listening.listen_only([OPEN, elder("ก็ดี")])
    # the opening always asks
    assert not listening.listen_only([elder(STORY)])


def test_apply_drops_the_question_keeps_the_reflection() -> None:
    h = [OPEN, elder(STORY)]
    out = listening.apply("ไปตลาดมาเหรอครับ น่าสนุกจังเลยครับ ซื้ออะไรมาบ้างครับ", h, "male")
    assert "บ้างครับ" not in out and "ตลาด" in out


def test_only_a_question_becomes_a_reflection() -> None:
    h = [OPEN, elder(STORY)]
    out = listening.apply("ซื้ออะไรมาบ้างครับ", h, "male")
    assert out and not listening.asks(out) and out.endswith("ครับ")
    assert listening.apply("ซื้ออะไรมาบ้างคะ", h, "female").endswith("ค่ะ")


def test_no_happy_word_after_a_sad_line() -> None:
    sad = [OPEN, elder("ช่วงนี้เหงามาก ลูกไม่ค่อยโทรมาเลย อยู่คนเดียวทั้งวัน")]
    out = listening.apply("ดีใจจังเลยครับ อยู่คนเดียวทั้งวันคงเหงานะครับ", sad, "male")
    assert "ดีใจ" not in out and "เหงา" in out
    # "ไม่ปวดแล้ว" is not sad
    assert not listening.negative("วันนี้ไม่ปวดแล้ว เดินไปวัดได้")


def test_an_acknowledgement_is_not_said_twice_in_a_call() -> None:
    h = [OPEN, elder("ก็ดี"), ai("อ๋อ อย่างนี้นี่เองครับ วันนี้ทำอะไรบ้างครับ"), elder("ก็ดี")]
    out = listening.apply("อ๋อ อย่างนี้นี่เองครับ แล้ววันนี้กินข้าวอะไรครับ", h, "male")
    assert out.count("อย่างนี้นี่เอง") == 0


def test_urgent_word_is_never_filtered() -> None:
    h = [OPEN, elder("เล่าเรื่องสวนอยู่ แล้วก็เจ็บหน้าอกมาก")]
    text = "มีใครอยู่ด้วยไหมครับ"
    assert listening.apply(text, h, "male", urgent="เจ็บหน้าอก") == text


class FakeRuntime:
    def __init__(self, deltas: list[str]) -> None:
        self.deltas = deltas

    def turn_stream(self, *_: Any) -> Iterator[dict[str, Any]]:
        for d in self.deltas:
            yield {"type": "delta", "text": d}
        yield {"type": "done", "text": "".join(self.deltas), "end": False}


def _spoken(deltas: list[str], history: list[TranscriptTurn]) -> list[str]:
    events = agent_turn_stream(
        FakeRuntime(deltas),  # type: ignore[arg-type]
        "eld_x",
        {"voice": "male"},
        history,
        fallback=lambda: (_ for _ in ()).throw(AssertionError("no fallback")),  # type: ignore[arg-type]
    )
    return [e["text"] for e in events if e["type"] == "sentence"]


def test_stream_keeps_the_follow_up_question_while_the_elder_tells() -> None:
    # b39 test (ตาทองดี): cutting the question while she told left only echoes; now the
    # follow-up stays (the prompt keeps the listening)
    drawing = elder("ช่วงนี้หัดวาดรูปดอกไม้ ส่งให้หลานดูทางไลน์ทุกวันเลย")
    said = _spoken(["วาดรูปเหรอครับ น่าสนุกจังเลยครับ ", "วาดรูปอะไรบ้างครับ"], [OPEN, drawing])
    assert said[-1] == "วาดรูปอะไรบ้างครับ" and len(said) == 2


def test_stream_a_lone_follow_up_question_is_said() -> None:
    drawing = elder("ช่วงนี้หัดวาดรูปดอกไม้ ส่งให้หลานดูทางไลน์ทุกวันเลย")
    said = _spoken(["วาดรูปอะไรบ้างครับ"], [OPEN, drawing])
    assert said == ["วาดรูปอะไรบ้างครับ"]


def test_stream_urgent_keeps_1669_and_the_question() -> None:
    said = _spoken(["มีใครอยู่ด้วยไหมครับ"], [OPEN, elder("กำลังเล่าเรื่องสวนอยู่ แล้วก็เจ็บหน้าอกมากเลย")])
    assert any("1669" in s for s in said) and any("ไหมครับ" in s for s in said)


def test_stream_only_a_tool_call_says_a_reflection_not_the_slow_fallback() -> None:
    # 4 Dec eval: the agent recorded the medicine answer and said nothing
    said = _spoken([], [OPEN, elder("หลานจะมาเยี่ยมวันอาทิตย์นี้ ยายรอเลย")])
    # b39: never a reply without a hand-back; the runtime cannot regenerate here, so the fixed line
    # an acknowledgement first (never a bare question), then the fixed hand-back
    assert said[-1] == "เล่าให้ผมฟังอีกหน่อยได้ไหมครับ" and len(said) == 2
    assert not listening.asks(said[0])
