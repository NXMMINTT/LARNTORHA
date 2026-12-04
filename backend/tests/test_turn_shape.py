"""Feedback 30 Nov (real phone in LINE): replies mixed several topics, long sentences left gaps,
misheard lines were answered as if understood. One question per reply, short TTS pieces, asking
back when unclear, and at most 2 old stories per call."""

import contextlib
import json
from typing import Any

from app.ai.agentcore import AgentRuntime, last_story, unclear_line
from app.ai.live_call import (
    MAX_PIECE,
    agent_turn_stream,
    is_question,
    one_question,
    sentences,
    split_ready,
)
from app.domain.models import TranscriptTurn
from tests.test_agentcore import FakeStreamRuntime


def t(speaker: str, text: str, conf: float | None = None) -> TranscriptTurn:
    return TranscriptTurn(speaker=speaker, text=text, asr_confidence=conf)  # type: ignore[arg-type]


HELLO = t("ai", "สวัสดีครับ ผมน้องหลาน ผู้ช่วย AI ที่ลูกหลานสมัครไว้ครับ")


def test_one_question_per_reply() -> None:
    mixed = "ดีใจที่ยายอารมณ์ดีแบบนี้ครับ แล้ววันนี้ยายกินยาตามเวลาแล้วหรือยังครับ ดูละครเรื่องไหนอยู่ครับ"
    out = one_question(mixed, None)
    assert out.endswith("หรือยังครับ") and "ละคร" not in out
    assert one_question(mixed, "เจ็บหน้าอก") == mixed  # safety lines are never cut
    assert is_question("ปลูกอะไรเพิ่มอีกไหมครับ") and not is_question("ดีจังเลยครับ")


def test_long_sentences_are_cut_for_tts() -> None:
    long = "ขอบคุณที่เล่าให้ผมฟังนะครับยาย วันนี้ดีใจที่ได้ยินยายอารมณ์ดีและได้ทำสวน " * 2 + "ครับ "
    ready, rest = split_ready(long)
    assert ready and all(len(p) <= MAX_PIECE + 10 for p in ready)
    assert "".join([*ready, rest]).replace(" ", "") == long.replace(" ", "")


def test_stream_stops_after_the_first_question() -> None:
    rt = FakeStreamRuntime(
        ["ดีจังเลยครับ ปลูกอะไรเพิ่มอีกไหมครับ ", "แล้ววันนี้กินยาแล้วหรือยังครับ ", "ดูละครไหมครับ"]
    )
    runtime = AgentRuntime(rt, "arn:aws:bedrock-agentcore:x:1:runtime/r")
    history = [HELLO, t("elder", "ปลูกกะเพรา แล้วจะปลูกอ้อย ขุดมัน")]
    events = list(agent_turn_stream(runtime, "eld_x", {"nickname": "ยาย"}, history, lambda: None))  # type: ignore[arg-type, return-value]
    said = [e["text"] for e in events if e["type"] == "sentence"]
    assert said == ["ดีจังเลยครับ ปลูกอะไรเพิ่มอีกไหมครับ"] or said[-1].endswith("ไหมครับ")
    assert not any("กินยา" in s or "ละคร" in s for s in said)
    assert events[-1]["turn"]["text"] == " ".join(said)


def test_only_meaningless_lines_are_flagged_for_the_agent() -> None:
    # 5 Dec (มายมิ้น): ask again only when the words have no meaning at all; a line with meaning
    # goes on as heard, even at low confidence (which only decides the card's colour).
    assert unclear_line([HELLO, t("elder", "ดกดกดกดก")])
    assert not unclear_line([HELLO, t("elder", "มียายดกดกดกดหลังเที่ยงคืนอะสนุกมาก")])
    assert not unclear_line([HELLO, t("elder", "ไปตลาดมา", conf=0.3)])
    assert not unclear_line([HELLO, t("elder", "ไปตลาดมาจ้ะ", conf=0.9)])
    assert not unclear_line([HELLO])

    class Capture:
        def __init__(self) -> None:
            self.payloads: list[dict[str, Any]] = []

        def invoke_agent_runtime(self, **kw: Any) -> Any:
            self.payloads.append(json.loads(kw["payload"]))
            raise TimeoutError("not needed")

    cap = Capture()
    rt = AgentRuntime(cap, "arn")
    with contextlib.suppress(TimeoutError):
        rt.turn("eld_x", {"nickname": "ยาย"}, [HELLO, t("elder", "คือซื้อเครื่องบอกอีสานละ", conf=0.4)])
    assert cap.payloads[0]["unclear"] is False
    assert "ช่วงคุยเล่น" in cap.payloads[0]["state_note"]  # the call state goes with every turn


def test_at_most_two_old_stories_reach_the_agent() -> None:
    text = last_story(["ละคร", "ตลาด", "วัด"], ["ปลูกผักบุ้งที่สวน"]) or ""
    assert "ผักบุ้ง" in text and "ละคร" in text and "ตลาด" not in text and "วัด" not in text
    two = last_story(["ละคร"], ["ผักบุ้ง", "แมวชื่อส้ม", "หลานชื่อมิว"]) or ""
    assert "หลานชื่อมิว" not in two and "ละคร" not in two


def test_multi_topic_eval_fixture_is_a_single_question() -> None:
    # The eval case "elder tells several things in one line" (agent eval in LarnTorHaCloud):
    # whatever the model writes, what is spoken has one question at most.
    reply = "กะเพราหอมดีครับ ยายปลูกไว้นานหรือยังครับ แล้วอ้อยจะปลูกตรงไหนครับ แล้ววันนี้ไปตลาดไหมครับ"
    spoken = one_question(reply, None)
    assert sum(is_question(s) for s in sentences(spoken)) == 1


def test_transcribe_thai_sara_am_is_composed_so_danger_words_match() -> None:
    from app.domain.red_flags import check_transcript

    heard = "อยากท\u0e4d\u0e32ร้ายตัวเอง"  # how Transcribe may write "ทำ"
    turn = t("elder", heard)
    assert turn.text == "อยากทำร้ายตัวเอง"
    r = check_transcript([turn])
    assert r.risk == "red" and r.self_harm


def test_presigned_url_carries_the_custom_vocabulary() -> None:
    from datetime import UTC, datetime

    from botocore.credentials import ReadOnlyCredentials

    from app.ai.transcribe import presign_transcribe_url

    creds = ReadOnlyCredentials("AKIDEXAMPLE", "secret", None)
    now = datetime(2026, 11, 30, tzinfo=UTC)
    assert "vocabulary-name=larntorha-th" in presign_transcribe_url(
        creds, "ap-southeast-1", now, "larntorha-th"
    )
    assert "vocabulary-name" not in presign_transcribe_url(creds, "ap-southeast-1", now)


def test_voice_counts_go_into_the_call_metrics() -> None:
    from app.routers.demo import ClientMetrics, summarize

    m = summarize(
        ClientMetrics(voice={"filler": 2, "ack_topic": 3, "nudge": 1, "check": 1, "bogus": 9})
    )
    assert (m["v_filler"], m["v_ack_topic"], m["v_nudge"], m["v_check"]) == (2, 3, 1, 1)
    assert "v_bogus" not in m


# ---------------------------------------------------------------- "ำ" written as ํ + า (1 Dec)
DECOMPOSED = "\u0e4d\u0e32"  # how Amazon Transcribe may write SARA AM


def _d(text: str) -> str:
    return text.replace("\u0e33", DECOMPOSED)


def test_red_flags_match_decomposed_sara_am_in_plain_text() -> None:
    from app.domain.red_flags import normalize

    assert normalize(_d("ทำร้ายตัวเอง")) == normalize("ทำร้ายตัวเอง")
    assert normalize(_d("หายใจลำบาก")) == normalize("หายใจลำบาก")


def test_dialect_words_match_decomposed_sara_am() -> None:
    from app.domain import red_flags

    words = [w for terms in red_flags.RED_TERMS.values() for w in terms if "\u0e33" in w]
    assert words  # the lists do have such words
    for w in words:
        turn = TranscriptTurn.model_construct(speaker="elder", text=_d(w), asr_confidence=None)
        assert red_flags.check_transcript([turn]).risk == "red", w


def test_family_filter_catches_decomposed_drug_and_guess_words() -> None:
    from app.ai.analyzer import AnalysisContext, family_text_is_safe

    ctx = AnalysisContext(
        name="ยาย", age=70, medications=["ยาความดัน"], recent_topics=[], consent_2q=False
    )
    assert not family_text_is_safe(_d("วันนี้กินยาความดันแล้ว อาจเป็นเพราะความดัน"), ctx, True)
    assert not family_text_is_safe("กินเม็ด" + _d("ยาลดน้ำตาล"), ctx, True)
