"""CareCall-style call flow (มายมิ้น, 5 Dec): the code decides the phase and the health checklist;
the model only words the line. Pure functions over the transcript (app/ai/call_state.py), and
the guards live_call puts on what the model wrote."""

from typing import Any

from app.ai import call_state as cs
from app.ai.live_call import guarded, repeat_please
from app.domain.models import TranscriptTurn

INTRO = ("ai", "สวัสดีครับยาย ผมน้องหลาน ผู้ช่วย AI ครับ ผักบุ้งงามหรือยังครับ")


def h(*lines: tuple[str, str] | tuple[str, str, float]) -> list[TranscriptTurn]:
    out = []
    for ln in lines:
        conf = ln[2] if len(ln) == 3 else None  # type: ignore[misc]
        out.append(TranscriptTurn(speaker=ln[0], text=ln[1], asr_confidence=conf))  # type: ignore[arg-type]
    return out


# The story ends: two short answers in a row (5 Dec, round 5); health questions may come after.
END = (("ai", "อ๋อครับ"), ("elder", "อืม"), ("ai", "ไม่รีบนะครับ"), ("elder", "ก็งั้นแหละ"))


def test_phases_greeting_chat_health_closing() -> None:
    assert cs.state(h(INTRO)).phase == "greeting"
    one = h(INTRO, ("elder", "งามแล้วจ้ะ"))
    assert cs.state(one).phase == "chat"
    two = [*one, *h(("ai", "งามแล้วเหรอครับ"), ("elder", "เมื่อเช้าไปวัดมา"))]
    assert cs.state(two).phase == "chat"  # the reply to the elder's 2nd turn is still chat
    three = [*two, *h(("ai", "ไปวัดมาเหรอครับ"), ("elder", "ไปทำบุญ"))]
    assert cs.state(three).phase == "chat"  # she is still telling (5 Dec, round 5)
    assert cs.state([*three, *h(*END)]).phase == "health_weave"
    bye = [*three, *h(("ai", "ทำบุญตอนเช้าชื่นใจเลยครับ"), ("elder", "แค่นี้ก่อนนะหลาน"))]
    assert cs.state(bye).phase == "closing"
    long = list(three)
    for _ in range(cs.CLOSE_AI_TURNS):
        long += h(("ai", "อือครับ"), ("elder", "ไปตลาดมา"))
    assert cs.state(long).phase == "closing"


def test_no_health_question_in_the_first_two_replies() -> None:
    hist = h(INTRO, ("elder", "สบายดีจ้ะ"))
    reply = "สบายดีก็ชื่นใจครับ วันนี้ยายกินยาแล้วหรือยังครับ"
    assert guarded(reply, hist, None) == "สบายดีก็ชื่นใจครับ"
    st = cs.state(hist)
    assert "ห้ามถามเรื่องสุขภาพ" in cs.note(st)


def test_told_items_are_known_and_not_asked_again() -> None:
    hist = h(
        INTRO,
        ("elder", "งามแล้ว"),
        ("ai", "งามแล้วเหรอครับ"),
        ("elder", "เช้านี้ทำข้าวต้มปลากิน"),
        ("ai", "ข้าวต้มปลาร้อน ๆ ชื่นใจเลยครับ"),
        ("elder", "แล้วก็ไปรดน้ำผัก"),
        *END,
    )
    st = cs.state(hist)
    assert st.phase == "health_weave" and st.known["food"]
    assert not st.known["sleep"]
    assert "รู้แล้ว ห้ามถามซ้ำ: กินข้าว" in cs.note(st)
    kept, dropped = cs.filter_reply("รดน้ำผักเหนื่อยไหมครับ วันนี้กินข้าวแล้วหรือยังครับ", st)
    # "เหนื่อย" is not a checklist word; the food question is dropped
    assert dropped and "กินข้าว" not in kept
    assert cs.filter_reply("รดน้ำแต่เช้าเลยนะครับ เมื่อคืนหลับสบายไหมครับ", st)[0].endswith("ไหมครับ")


def test_an_answer_to_a_direct_question_makes_it_known() -> None:
    hist = h(INTRO, ("ai", "เมื่อคืนหลับสบายไหมครับ"), ("elder", "ก็ดี"))
    assert cs.state(hist).known["sleep"]


def test_at_most_one_health_question_per_reply_and_two_per_call() -> None:
    base = h(
        INTRO,
        ("elder", "งามแล้ว"),
        ("ai", "อ๋อครับ"),
        ("elder", "ไปตลาด"),
        ("ai", "ไปตลาดเหรอครับ"),
        ("elder", "ซื้อปลามา"),
        *END,
    )
    st = cs.state(base)
    # (2 short answers in END: time to bridge, so the first question names a new topic)
    kept, _ = cs.filter_reply("ปกติชอบทำกับข้าวอะไรครับ เมื่อคืนหลับสบายไหมครับ กินยาแล้วหรือยังครับ", st)
    assert kept == "ปกติชอบทำกับข้าวอะไรครับ เมื่อคืนหลับสบายไหมครับ"
    asked_twice = [
        *base,
        *h(("ai", "เมื่อคืนหลับสบายไหมครับ"), ("elder", "หลับดี"), ("ai", "ปวดขาไหมครับ")),
        *h(("elder", "ไม่ปวด")),
    ]
    st2 = cs.state(asked_twice)
    assert st2.health_asks == 2 and not st2.may_ask_health()
    assert cs.filter_reply("ดีแล้วครับ วันนี้กินยาแล้วหรือยังครับ", st2)[0] == "ดีแล้วครับ"


def test_refused_topic_is_never_asked_again() -> None:
    hist = h(
        INTRO,
        ("elder", "ก็ดี"),
        ("ai", "อ๋อครับ"),
        ("elder", "สานตะกร้า"),
        ("ai", "สานตะกร้าเก่งจังครับ"),
        ("elder", "ขายได้ใบละร้อย"),
        ("ai", "ได้ค่าขนมเลยครับ วันนี้กินยาแล้วหรือยังครับ"),
        ("elder", "ถามเรื่องยาอีกแล้ว ไม่อยากตอบ"),
    )
    st = cs.state(hist)
    assert "medicine" in st.refused and st.just_refused and not st.may_ask_health()
    assert "ไม่อยากคุยเรื่อง ยา" in cs.note(st)
    # the apology stays; no health question right after the brush-off
    assert cs.filter_reply("ขอโทษครับ แล้วกลางคืนหลับง่ายไหมครับ", st)[0] == "ขอโทษครับ"
    later = [*hist, *h(("ai", "ขอโทษครับ ดูทีวีอยู่เหรอครับ"), ("elder", "ก็ดูทีวีไปเรื่อย"))]
    st2 = cs.state(later)
    assert not st2.just_refused and "medicine" in st2.refused
    assert cs.filter_reply("ดูทีวีเพลินเลยครับ ยาหลังอาหารเรียบร้อยไหมครับ", st2)[0] == ("ดูทีวีเพลินเลยครับ")


def test_sad_line_no_happy_words_and_no_health_question() -> None:
    hist = h(
        INTRO,
        ("elder", "ก็ดี"),
        ("ai", "อ๋อครับ"),
        ("elder", "อยู่บ้าน"),
        ("ai", "อยู่บ้านเหรอครับ"),
        ("elder", "ลูกไม่ค่อยโทรมาเลย คิดถึงเขา"),
    )
    st = cs.state(hist)
    assert st.sad
    assert cs.filter_reply("ดีจังเลยครับ", st)[0] == ""
    assert cs.filter_reply("คิดถึงลูกนะครับ เมื่อคืนหลับสบายไหมครับ", st)[0] == "คิดถึงลูกนะครับ"
    assert "ห้ามตอบร่าเริง" in cs.note(st)


def test_long_story_gets_a_short_backchannel() -> None:
    hist = h(
        INTRO,
        ("elder", "ก็ดี"),
        ("ai", "อ๋อครับ"),
        ("elder", "ไปตลาด"),
        ("ai", "ไปตลาดเหรอครับ"),
        ("elder", "ไปตลาดเช้านี้เจอป้าศรีเพื่อนเก่า คุยกันเรื่องลูกหลานตั้งนานจนลืมซื้อของเลย"),
    )
    st = cs.state(hist)
    assert st.long_telling and not st.may_ask_health()
    assert "แล้วยังไงต่อ" in cs.note(st)


def test_bare_acknowledgement_not_reused_within_three_replies() -> None:
    hist = h(
        INTRO,
        ("elder", "ไปวัด"),
        ("ai", "ดีเลยครับ"),
        ("elder", "ไปตลาดด้วย"),
    )
    st = cs.state(hist)
    assert "ดีเลย" in st.recent_acks
    # b39: a style rule now (the note asks for a different word), not a cut
    assert "คำรับที่เพิ่งใช้ ห้ามใช้ซ้ำ: ดีเลย" in cs.note(st)
    assert cs.filter_reply("ไปตลาดแต่เช้านี่ขยันดีเลยครับ", st)[0]


def test_closing_note_asks_for_a_good_thing_and_tomorrow() -> None:
    hist = h(INTRO, ("elder", "ไปวัดมา"), ("ai", "ไปวัดเหรอครับ"), ("elder", "แค่นี้ก่อนนะ"))
    st = cs.state(hist)
    assert st.phase == "closing"
    n = cs.note(st, "หนู", "ค่ะ")
    assert "พรุ่งนี้หนูโทรมาใหม่นะคะ" in n
    assert cs.filter_reply("ไว้คุยกันใหม่นะครับ เมื่อคืนหลับสบายไหมครับ", st)[0] == "ไว้คุยกันใหม่นะครับ"


def test_danger_questions_are_never_dropped() -> None:
    hist = h(INTRO, ("elder", "ปวดหัวนิดหน่อย"))
    st = cs.state(hist)
    assert st.phase == "chat"
    assert cs.filter_reply("ปวดหัวเหรอครับ ปวดหัวมากไหมครับ", st)[0].endswith("ปวดหัวมากไหมครับ")


def test_meaningful_low_confidence_line_goes_on() -> None:
    """5 Dec bug: "สบายดีจ้ะ" at confidence 0.41 was answered "ผมได้ยินไม่ชัด"."""
    from app.ai.agentcore import unclear_line

    hist = h(INTRO, ("elder", "สบายดีจ้ะ", 0.41))
    assert repeat_please(hist) is None
    assert not unclear_line(hist)
    gib = h(INTRO, ("elder", "ดกดกดกดก", 0.3))
    assert repeat_please(gib) is not None
    assert unclear_line(gib)


def test_history_shapes() -> None:
    pairs: list[Any] = [("ai", "สวัสดีครับ"), ("elder", "กินข้าวแล้ว")]
    dicts = [{"speaker": "ai", "text": "สวัสดีครับ"}, {"speaker": "elder", "text": "กินข้าวแล้ว"}]
    assert cs.state(pairs).known == cs.state(dicts).known
    assert cs.state(pairs).known["food"]


def test_a_bridge_question_counts_by_its_question_clause() -> None:
    """The bridge "กินข้าวแล้ว ยาหลังอาหารเรียบร้อยไหมครับ" (มายมิ้น's own example) asks about
    medicine, even when food is already known."""
    assert cs.asked_items("กินข้าวแล้ว ยาหลังอาหารเรียบร้อยไหมครับ") == ["medicine"]
    assert cs.asked_items("กินข้าวต้มตอนเช้าแล้ว ยาตอนเช้ากินเรียบร้อยไหมครับ") == ["medicine"]
    assert cs.asked_items("เดินไกลแบบนั้น ขาไม่ปวดใช่ไหมครับ") == ["symptom"]
    assert cs.asked_items("ดูละครดึกเลย เมื่อคืนหลับสบายไหมครับ") == ["sleep"]
    hist = h(
        INTRO,
        ("elder", "งามแล้ว"),
        ("ai", "งามแล้วเหรอครับ"),
        ("elder", "เช้านี้ทำข้าวต้มปลากิน"),
        ("ai", "ข้าวต้มปลาร้อน ๆ ชื่นใจเลยครับ"),
        ("elder", "แล้วก็ไปรดน้ำผัก"),
        *END,
    )
    st = cs.state(hist)
    assert st.known["food"]
    reply = "รดน้ำผักแต่เช้าขยันจังครับ กินข้าวแล้ว ยาเรียบร้อยไหมครับ"
    assert cs.filter_reply(reply, st)[0] == reply


# ---------------------------------------------------------------- 5 Dec, round 2


def test_a_bare_hmm_holds_the_next_question_once() -> None:
    hist = h(INTRO, ("elder", "ไปวัดมา"), ("ai", "ไปวัดมาเหรอครับ"), ("elder", "อืม"))
    st = cs.state(hist)
    assert st.hold_question and not st.may_ask_health()
    assert "ห้ามถามคำถามใหม่" in cs.note(st)
    # any question word, also mid-sentence ("ไปทำอะไรที่วัดครับ")
    assert cs.filter_reply("ไม่รีบนะครับ แล้วไปทำอะไรที่วัดครับ", st)[0] == "ไม่รีบนะครับ"
    twice = [*hist, *h(("ai", "ไม่รีบนะครับ"), ("elder", "อืม"))]
    assert not cs.state(twice).hold_question  # a second "อืม" may get a gentle question


def test_asked_back_is_answered_as_an_ai() -> None:
    st = cs.state(h(INTRO, ("elder", "แล้วหลานกินข้าวหรือยังล่ะ")))
    assert st.asked_back
    assert "ตอบอบอุ่นแบบ AI ตามจริง" in cs.note(st)


def test_two_short_sentences_is_the_default_shape() -> None:
    n = cs.note(cs.state(h(INTRO, ("elder", "ไปวัดมา"))))
    assert "ตอบ 1–2 ประโยคสั้น" in n and "ไม่ต้องจบด้วยคำถามทุกรอบ" in n


def test_full_name_only_in_greeting_and_goodbye() -> None:
    assert cs.short_address("ยายสำลี") == "คุณยาย"
    assert cs.short_address("ตาทองดี") == "คุณตา"
    assert cs.short_address("แม่ใหญ่") is None  # already short: used as it is
    mid = cs.state(h(INTRO, ("elder", "ไปวัดมา")))
    assert cs.fix_name("คุณยายสำลีไปวัดมาเหรอครับ", mid, "ยายสำลี") == "คุณยายไปวัดมาเหรอครับ"
    assert "เรียกผู้สูงอายุว่า 'คุณยาย'" in cs.note(mid, full="ยายสำลี")
    bye = cs.state(h(INTRO, ("elder", "ไปวัดมา"), ("ai", "อ๋อครับ"), ("elder", "แค่นี้ก่อนนะ")))
    assert cs.fix_name("ขอบคุณครับยายสำลี", bye, "ยายสำลี") == "ขอบคุณครับยายสำลี"


def test_a_chat_round_between_two_health_questions() -> None:
    hist = h(
        INTRO,
        ("elder", "งามแล้ว"),
        ("ai", "อ๋อครับ"),
        ("elder", "ไปตลาด"),
        ("ai", "ไปตลาดเหรอครับ"),
        ("elder", "ซื้อปลามา"),
        ("ai", "ซื้อปลามาเลยเหรอครับ เมื่อคืนหลับสบายไหมครับ"),
        ("elder", "หลับดี"),
    )
    st = cs.state(hist)
    assert st.last_ai_health and not st.may_ask_health()
    assert cs.filter_reply("หลับดีก็ชื่นใจครับ แล้วกินยาแล้วหรือยังครับ", st)[0] == "หลับดีก็ชื่นใจครับ"
    after = [*hist, *h(("ai", "หลับดีก็ชื่นใจครับ ปลาเอาไปทำอะไรครับ"), ("elder", "ทำต้มยำ"))]
    assert cs.state(after).may_ask_health()


def test_no_made_up_details_in_the_note() -> None:
    n = cs.note(cs.state(h(INTRO, ("elder", "ไปวัดมา"))))
    assert "ห้ามเติมรายละเอียดที่ผู้สูงอายุไม่ได้เล่า" in n


def test_a_normal_reply_is_at_most_two_sentences() -> None:
    st = cs.state(h(INTRO, ("elder", "งามแล้วจ้ะ")))
    text = "ผักบุ้งงามแล้ว น่าชื่นใจจังค่ะ ไปวัดแต่เช้าเลยคะ วันนี้ไปทำบุญอะไรคะ"
    kept, dropped = cs.filter_reply(text, st)
    assert dropped and len(cs.sentences(kept)) == 2
    bye = cs.state(h(INTRO, ("elder", "ไปวัดมา"), ("ai", "อ๋อครับ"), ("elder", "แค่นี้ก่อนนะ")))
    goodbye = "ไปวัดมาชื่นใจเลยครับ ระวังหลังด้วยนะครับ พรุ่งนี้ผมโทรมาใหม่นะครับ"
    assert cs.filter_reply(goodbye, bye)[0] == goodbye  # the goodbye may have 3 sentences
    # it ends at "โทรมาใหม่", said once (round 3: a doubled goodbye sounded odd)
    long = goodbye + " สวัสดีครับยาย พรุ่งนี้ผมโทรมาใหม่นะครับ"
    assert cs.filter_reply(long, bye)[0] == goodbye


def test_a_statement_with_a_made_up_detail_is_dropped() -> None:
    st = cs.state(h(INTRO, ("elder", "ไปวัดมา"), ("ai", "ไปวัดมาเหรอครับ"), ("elder", "อืม")))
    assert cs.filter_reply("ไปวัดทำบุญมา จิตใจคงสงบดีนะครับ", st)[0] == ""
    assert cs.filter_reply("ไปวัดมา จิตใจคงสงบดีนะครับ", st)[0] == "ไปวัดมา จิตใจคงสงบดีนะครับ"
    asked = cs.state(h(INTRO, ("elder", "ไปวัดมา")))
    assert cs.keep("ไปทำบุญหรือไปไหว้พระครับ", asked, False)  # asking is fine
    told = cs.state(h(INTRO, ("elder", "ไปทำบุญตักบาตรมา")))
    assert cs.keep("ทำบุญตักบาตรแต่เช้า ชื่นใจเลยครับ", told, True)


# ------------------------------------------------------- 5 Dec, round 3 (the art of talking)


def test_praise_is_specific_and_at_most_once_in_three_replies() -> None:
    told = cs.state(h(INTRO, ("elder", "ทำนามาสี่สิบปี")))
    assert not cs.keep("เก่งมากเลยครับ", told, True)  # bare praise
    assert cs.keep("ทำนามาสี่สิบปี คงเหนื่อยมาก เก่งมากเลยครับ", told, True)
    after = cs.state(
        h(
            INTRO,
            ("elder", "ทำนามาสี่สิบปี"),
            ("ai", "ทำนามาสี่สิบปี คงเหนื่อยมาก เก่งมากเลยครับ"),
            ("elder", "ส่งลูกเรียนจบด้วย"),
        )
    )
    assert after.praised_recently and "ห้ามชม" in cs.note(after)
    assert cs.filter_reply("ส่งลูกเรียนจบด้วย เก่งจริง ๆ ครับ", after)[0] == ""


def test_first_health_question_is_open() -> None:
    st = cs.state(
        h(
            INTRO,
            ("elder", "ก็ดี"),  # a status answer, not a life turn (b41)
            ("ai", "อ๋อครับ"),
            ("elder", "ทำนามา"),
            ("ai", "ทำนามานานไหมครับ"),
            ("elder", "สี่สิบปี"),
            ("ai", "สี่สิบปีเลยเหรอครับ ปลูกข้าวพันธุ์อะไรครับ"),
            ("elder", "ข้าวหอมมะลิ"),
            *END,
        )
    )
    assert st.phase == "health_weave" and st.health_asks == 0
    assert "ร่างกายไหวไหม" in cs.note(st)


def test_an_ailment_gets_sympathy_and_a_gentle_question() -> None:
    st = cs.state(h(INTRO, ("elder", "ก็ดี"), ("ai", "อ๋อครับ"), ("elder", "ปวดเข่าอยู่ ก้ม ๆ เงย ๆ มาก")))
    assert st.ailment and "เห็นใจ 1 ประโยคก่อน" in cs.note(st)
    reply = "ปวดเข่าแบบนี้คงลำบากเลยนะครับ ได้ไปให้หมอที่อนามัยดูหรือยังครับ"
    assert cs.filter_reply(reply, st)[0] == reply  # follows her lead, even in the chat phase
    assert not cs.state(h(INTRO, ("elder", "ไม่ปวดแล้ว หายแล้ว"))).ailment


def test_goodbye_note_is_caring() -> None:
    bye = cs.state(h(INTRO, ("elder", "ปลูกผัก"), ("ai", "อ๋อครับ"), ("elder", "แค่นี้ก่อนนะ")))
    assert "ห่วงใย 1 อย่าง" in cs.note(bye)


def test_round3_hand_back_skips_a_tag_question_and_no_danger_checklist() -> None:
    st = cs.state(h(INTRO, ("elder", "ก็ดี"), ("ai", "อ๋อครับ"), ("elder", "ทำนามาสี่สิบปีแล้ว")))
    reply = "ทำนามาสี่สิบปีเลยนะครับ คงภูมิใจใช่ไหมครับ ตอนนั้นปลูกไว้กินเอง หรือปลูกขายด้วยครับ"
    assert cs.filter_reply(reply, st)[0] == ("ทำนามาสี่สิบปีเลยนะครับ ตอนนั้นปลูกไว้กินเอง หรือปลูกขายด้วยครับ")
    pain = cs.state(h(INTRO, ("elder", "ปวดหลังอยู่"), ("ai", "ได้ไปหาหมอหรือยังครับ"), ("elder", "ยัง")))
    assert not cs.keep("มีเวียนหัวมาก ปวดหัวรุนแรง หรือแขนขาอ่อนแรงไหมครับ", pain, False)
    dizzy = cs.state(h(INTRO, ("elder", "เวียนหัว ปวดหัวด้วย")))
    assert cs.keep("มีเวียนหัวมาก ปวดหัวรุนแรง หรือแขนขาอ่อนแรงไหมครับ", dizzy, False)


def test_round3_after_the_open_question_only_medicine_may_follow() -> None:
    hist = h(
        INTRO,
        ("elder", "ก็ดี"),
        ("ai", "อ๋อครับ"),
        ("elder", "ทำนา"),
        ("ai", "ทำนามานานไหมครับ"),
        ("elder", "สี่สิบปี"),
        ("ai", "สี่สิบปีเลยนะครับ ช่วงนี้ร่างกายเป็นยังไงบ้างครับ"),
        ("elder", "ก็ดี"),
        ("ai", "ดีแล้วครับ ตอนนี้ปลูกอะไรอยู่ครับ"),
        ("elder", "ปลูกผัก"),
    )
    assert not cs.state(hist).may_ask_health()  # she is telling about the vegetables now
    hist = [*hist, *h(*END)]
    st = cs.state(hist)
    assert st.health_asks == 1 and st.may_ask_health()
    assert not cs.keep("เมื่อคืนหลับสบายไหมครับ", st, False)
    assert cs.keep("ปลูกผักทั้งวันแบบนี้ ยาเรียบร้อยไหมครับ", st, False)


def test_round3_no_doctor_gets_one_gentle_nudge_and_goodbye_is_cut() -> None:
    st = cs.state(
        h(
            INTRO,
            ("elder", "ปวดเข่าอยู่"),
            ("ai", "ได้ไปให้หมอดูหรือยังคะ"),
            ("elder", "ยังเลย รอให้มันหายเอง"),
        )
    )
    assert st.no_doctor and "ห้ามเห็นด้วยว่ารอให้หายเอง" in cs.note(st)
    assert not cs.state(h(INTRO, ("elder", "ยังไม่ได้ไปตลาดเลย"))).no_doctor  # not about an ailment
    line = "พรุ่งนี้หนูโทรมาใหม่นะคะสวัสดีค่ะคุณยาย พักผ่อนเยอะ ๆ นะคะ"
    assert cs.goodbye_cut(line) == ("พรุ่งนี้หนูโทรมาใหม่นะคะ", True)
    assert cs.goodbye_cut("ระวังเข่าด้วยนะครับ") == ("ระวังเข่าด้วยนะครับ", False)


def test_round3_no_medicine_names_no_false_comfort_one_reminder() -> None:
    assert cs.strip_med_names("อย่าลืมกินยาเบาหวานมื้อเย็นนะครับ") == "อย่าลืมกินยามื้อเย็นนะครับ"
    st = cs.state(h(INTRO, ("elder", "มีหลานคอยเตือน")))
    assert not cs.keep("มีหลานคอยเตือนก็อุ่นใจ ไม่ต้องกังวลไปคนเดียวนะครับ", st, True)
    reminded = cs.state(
        h(INTRO, ("elder", "ลืมกินยา"), ("ai", "ยุ่งทั้งเช้าเลยนะครับ อย่าลืมกินยานะครับ"), ("elder", "จ้ะ"))
    )
    assert reminded.med_reminded
    assert not cs.keep("อย่าลืมกินยาด้วยนะครับ", reminded, False)


# ------------------------------------------------------------ b39 test (ตาทองดี), round 4


def test_b39_no_voice_or_silence_talk_and_no_misheard_line() -> None:
    st = cs.state(h(INTRO, ("elder", "อือ ฮัลโหล ได้ยินไหม")))
    for line in ("คุณตาวันนี้เงียบๆ หน่อยนะครับ", "ได้ยินครับคุณตา เสียงชัดดีครับ", "ฟังไม่ค่อยชัดเลยค่ะ"):
        assert not cs.keep(line, st, True), line
    assert cs.keep("ได้ยินครับคุณตา", st, True)


def test_b39_greetings_are_not_life_turns_and_health_waits() -> None:
    st = cs.state(h(INTRO, ("elder", "อือ ฮัลโหล ได้ยินไหม")))
    assert st.life_turns == 0 and st.phase == "chat" and not st.may_ask_health()
    issues = cs.style_issues("ได้ยินครับคุณตา คุณตาร่างกายช่วงนี้เป็นยังไงบ้างครับ", st)
    assert issues  # regenerate (not cut) a health question this early


def test_b39_closing_only_when_she_wants_or_after_four_minutes() -> None:
    hist = [INTRO]
    for _ in range(4):
        hist += [("elder", "กินข้าวแล้ว นอนหลับดี กินยาแล้ว สบายดี"), ("ai", "ดีใจด้วยครับ แล้วยังไงต่อครับ")]
    hist += [("elder", "กินแล้ว")]
    st = cs.state(h(*hist))
    assert sum(st.known.values()) >= 4 and st.phase != "closing"  # checklist done is not a goodbye


def test_b39_parrot_and_hand_back_and_criticism() -> None:
    st = cs.state(h(INTRO, ("elder", "ช่วงนี้ก็นอน นอนอยู่บ้านเลี้ยงควายจูงหลาน")))
    issues = cs.style_issues("นอนอยู่บ้านเลี้ยงควายจูงหลานไปด้วยเลยนะครับ", st)
    assert any("ทวนคำ" in i for i in issues)
    # 5 Dec: a reply need not end with a question (no forced hand-back)
    assert not any("คำถามหรือคำชวน" in i for i in issues)
    assert not cs.style_issues("เลี้ยงควายด้วยเหรอครับ น่าสนุกจัง มีกี่ตัวครับ", st)
    crit = cs.state(
        h(INTRO, ("elder", "เลี้ยงควาย"), ("ai", "กินยาแล้วหรือยังครับ"), ("elder", "เอไอตอบห้วนไหม"))
    )
    assert crit.criticized and not crit.may_ask_health() and "ขอโทษสั้น ๆ" in cs.note(crit)


def test_b39_good_short_answer_gets_glad_and_a_hand_back() -> None:
    st = cs.state(h(INTRO, ("elder", "สุขภาพดี")))
    assert st.good_news and "ดีใจด้วยแบบเจาะจง" in cs.note(st)
    assert not hasattr(cs, "needs_hand_back")  # 5 Dec: no forced hand-back any more
    assert not cs.keep("อ๋อ อย่างนี้นี่เองค่ะ", st, True)


def test_nowhere_is_not_a_question() -> None:
    assert cs.is_question("ยายไปวัดไหนคะ")
    assert not cs.is_question("ผมเป็น AI ไม่ได้ไปไหนครับ")
    assert not cs.hands_back("ผมเป็น AI ไม่ได้ไปไหนครับ")


def test_no_made_up_medicine_time_or_amount() -> None:
    """5 Dec (ตาทองดี replay): "กินยาตอนบ่ายโมงด้วยไหมครับ" when he never said a time."""
    st = cs.state(
        [
            INTRO,
            ("elder", "สบายดี"),
            ("ai", "ดีใจด้วยครับ เลี้ยงควายอยู่ไหมครับ"),
            ("elder", "เลี้ยงควายแล้วก็ดูหลาน"),
            ("ai", "หลานซนไหมครับ"),
            ("elder", "กินแล้ว"),
        ]
    )
    for bad in (
        "กินมื้อเที่ยงแล้วได้กินยาตอนบ่ายโมงด้วยไหมครับ",
        "ยาหลังอาหารเรียบร้อยไหมครับ",
        "อย่าลืมกินยาสองเม็ดนะครับ",
        "กินยาตอน 8 โมงแล้วใช่ไหมครับ",
    ):
        assert cs.made_up_med_detail(bad, st.elder_text), bad
        assert not cs.keep(bad, st, first=False, strict=False), bad
    assert not cs.made_up_med_detail("ได้กินยาด้วยไหมครับ", st.elder_text)
    assert not cs.made_up_med_detail("สวนยางช่วงเช้าเป็นไงบ้างครับ", st.elder_text)  # not medicine
    assert not cs.made_up_med_detail("คุณยายตื่นเช้าไหมครับ", st.elder_text)
    told = cs.state([INTRO, ("elder", "เช้านี้กินยาแล้วจ้ะ")])
    assert not cs.made_up_med_detail("กินยาตอนเช้าแล้ว เก่งมากเลยครับ", told.elder_text)


def test_no_made_up_medicine_taken() -> None:
    """5 Dec replay: "กินแล้ว" (no word about medicine) -> "กินยาเรียบร้อยแล้วนะครับ" is made up."""
    st = cs.state([INTRO, ("elder", "สบายดี"), ("ai", "มีควายกี่ตัวครับ"), ("elder", "กินแล้ว")])
    assert not cs.keep("กินยาเรียบร้อยแล้วนะครับ", st, first=True, strict=False)
    assert cs.keep("แล้ววันนี้ได้กินยาด้วยหรือยังครับ", st, first=True, strict=False)
    told = cs.state([INTRO, ("elder", "กินยาแล้วจ้ะ")])
    assert not cs.made_up_med_detail("กินยาเรียบร้อยแล้ว เก่งมากเลยครับ", told.elder_text)


def test_female_reflection_says_naka() -> None:
    from app.ai import listening

    hist = [TranscriptTurn(speaker="elder", text="อืม")]
    for _ in range(4):
        r = listening.reflection(hist, "female")
        assert "นะค่ะ" not in r
        hist.append(TranscriptTurn(speaker="ai", text=r))


TONG_B41 = [
    ("ai", "สวัสดีครับคุณตาทองดี ผมน้องหลาน ผู้ช่วย AI ครับ วันนี้เป็นยังไงบ้างครับ"),
    ("elder", "อือ ฮัลโหล ได้ยินไหม"),
    ("ai", "ช่วงนี้คุณตาทำอะไรอยู่บ้างครับ"),
    ("elder", "สบายดี"),
    ("ai", "สบายดีแบบนี้ผมดีใจด้วยครับ ปกติคุณตาใช้เวลาว่างทำอะไรบ้างครับ"),
    ("elder", "ช่วงนี้ก็นอน นอนอยู่บ้านเลี้ยงควายจูงหลาน"),
    ("ai", "เลี้ยงควายพาหลานเที่ยวด้วยเหรอครับ มีควายกี่ตัวครับ"),
    ("elder", "ใช่เลี้ยงควายแล้วก็ดูหลาน"),
]


def test_status_answer_is_not_a_life_turn_and_knees_are_health() -> None:
    """b41 replay: "สบายดี" counted as a life story, so "ขาเข่า…ไหวดีไหม" came at round 4."""
    st = cs.state(TONG_B41)
    assert st.life_turns == 2 and st.phase == "chat"
    assert cs.asked_items("เดินตามดูควายทั้งวัน ขาเข่าคุณตายังไหวดีอยู่ไหมครับ") == ["symptom"]
    assert not cs.soft_ok("เดินตามดูควายทั้งวัน ขาเข่าคุณตายังไหวดีอยู่ไหมครับ", st, first=False)
    assert cs.style_issues("ดูหลานไปด้วยคงเพลินนะครับ ขาเข่าคุณตายังไหวดีอยู่ไหมครับ", st)
    for status in ("สบายดี", "ก็ดี", "ปกติดี", "เรื่อยๆ จ้ะ", "อือ สบายดี"):
        assert not cs._tells_life(status), status
    assert cs._tells_life("เลี้ยงควายแล้วก็ดูหลาน")


def test_no_repeated_question() -> None:
    """b41 replay: "มีควายกี่ตัวครับ" asked three times in one call."""
    st = cs.state(
        [*TONG_B41, ("ai", "ดูหลานไปด้วยคงเพลินนะครับ หลานกี่ขวบแล้วครับ"), ("elder", "แล้วนี่หลานทำอะไรอยู่จ๊ะ")]
    )
    assert "มีควายกี่ตัว" in st.asked_questions
    for again in ("มีควายกี่ตัวครับ", "มีควายกี่ตัวครับคุณตา", "คุณตามีควายกี่ตัวครับ", "หลานกี่ขวบแล้วครับคุณตา"):
        assert cs.repeats_question(again, st.asked_questions), again
        assert not cs.soft_ok(again, st, first=False), again
    assert any("ถามซ้ำ" in i for i in cs.style_issues("ผมเป็น AI ครับ มีควายกี่ตัวครับ", st))
    for fresh in ("ควายชื่ออะไรบ้างครับ", "หลานชอบขี่หลังควายไหมครับ", "แล้วตอนเย็นพาควายไปไหนครับ"):
        assert not cs.repeats_question(fresh, st.asked_questions), fresh
    assert "ถามไปแล้ว ห้ามถามซ้ำ" in cs.note(st)


def test_no_goodbye_right_after_she_asks_something() -> None:
    """5 Dec (/demo): at ~4 minutes ยาย asked "เล่าเรื่องอะไรดีล่ะ อยากรู้อะไรล่ะ" and got a bare
    goodbye. Her question is answered first (CLOSE_GRACE more replies at most)."""
    long = h(INTRO, ("elder", "ไปตลาดมา"))
    for _ in range(cs.CLOSE_AI_TURNS):
        long += h(("ai", "อือครับ"), ("elder", "ไปตลาดมา"))
    assert cs.state(long).phase == "closing"
    asked = [*long[:-1], *h(("elder", "เล่าเรื่องอะไรดีล่ะ อยากรู้อะไรล่ะ"))]
    assert cs.state(asked).phase != "closing"
    late = list(long)
    for _ in range(cs.CLOSE_GRACE):
        late += h(("ai", "อือครับ"), ("elder", "ไปตลาดมา"))
    late += h(("elder", "อยากรู้อะไรล่ะ"))
    assert cs.state(late).phase == "closing"


# ---------------------------------------------------------------- 5 Dec, round 5: the story ladder

KANOM = (
    ("ai", "ตอนนี้คุณยายทำอะไรอยู่ครับ"),
    ("elder", "ทำขนมอยู่"),
    ("ai", "ทำขนมด้วยเหรอครับ ทำขนมอะไรครับ"),
    ("elder", "ขนมชั้น"),
    ("ai", "ขนมชั้นต้องค่อยๆ หยอดทีละชั้นเลยนี่ครับ ทำไว้ให้ใครกินครับ"),
    ("elder", "ให้หลานมันชอบ"),
)


def test_two_follow_ups_then_a_bridge() -> None:
    one = cs.state(h(INTRO, *KANOM[:2]))
    assert (one.topic, one.follow_ups, one.next_step, one.telling) == ("ทำขนม", 0, "what", True)
    assert one.phase == "chat"
    two = cs.state(h(INTRO, *KANOM[:4]))
    assert two.follow_ups == 1 and two.telling and two.next_step == "how"
    note = cs.note(two, full="ยายสำลี")
    assert "เรื่อง: ทำขนม, ถามต่อแล้ว 1/2" in note and "ขนมชั้น" in note
    assert len(note) < 1500  # the agent keeps the first 1500 characters
    three = cs.state(h(INTRO, *KANOM))  # "ทำขนมอะไร", "ให้ใครกิน": 2 follow-ups
    assert three.follow_ups == 2 and three.switch_topic and not three.telling
    bridge = cs.note(three)
    # a health question is due: the bridge goes to health, with a word from the old topic
    assert three.may_ask_health() and "เปลี่ยนไปเรื่องสุขภาพแบบสะพาน" in bridge
    assert "ห้ามถามลึกในเรื่องเดิมเพิ่ม" in bridge
    # no health question now (asked already): a nearby topic not talked about yet
    three.health_asks, three.phase = 1, "chat"
    other = cs.topic_note(three)
    assert "แบบสะพาน" in other and "ตื่นมาทำอะไร" in other
    assert "อาหารและกับข้าว" not in other  # ขนม is food: already talked about
    assert "กิจวัตรประจำวัน" in other
    # her answer to the bridge starts a new topic
    new = cs.state(
        h(
            INTRO,
            *KANOM,
            ("ai", "ทำขนมเก่งแบบนี้ ปกติทำกับข้าวเองทุกวันไหมครับ"),
            ("elder", "ทำเองทุกวัน แกงส้มบ้าง"),
        )
    )
    assert (new.topics, new.follow_ups, new.telling) == (2, 0, True)


def test_no_health_question_while_she_tells() -> None:
    st = cs.state(h(INTRO, *KANOM[:4]))
    assert not st.may_ask_health()
    assert cs.filter_reply("ขนมชั้นสวยเลยครับ วันนี้กินยาแล้วหรือยังครับ", st)[0] == "ขนมชั้นสวยเลยครับ"
    # a feeling question about her story is listening, not a mood check
    assert cs.health_items("ทำขนมให้หลานแล้วรู้สึกยังไงบ้างครับ", st) == []
    assert cs.health_items("ช่วงนี้เหงาไหมครับ", st) == ["mood"]


def test_two_short_answers_also_switch_the_topic() -> None:
    one_short = cs.state(h(INTRO, *KANOM[:2], ("ai", "ทำขนมเหรอครับ"), ("elder", "ก็งั้นแหละ")))
    assert one_short.telling and not one_short.switch_topic
    two = cs.state(
        h(
            INTRO,
            *KANOM[:2],
            ("ai", "ทำขนมเหรอครับ"),
            ("elder", "อืม"),
            ("ai", "ไม่รีบนะครับ"),
            ("elder", "ไม่รู้สิ"),
        )
    )
    assert two.switch_topic and not two.telling


def test_she_opens_a_new_topic_herself() -> None:
    st = cs.state(
        h(INTRO, *KANOM[:4], ("ai", "ขนมชั้นสวยเลยครับ"), ("elder", "อ้อ จริงๆ เมื่อวานไปตลาดมา"))
    )
    assert st.topics == 2 and st.follow_ups == 0 and st.telling


def test_example_words_are_never_said_unless_she_said_them() -> None:
    st = cs.state(h(("ai", "สวัสดีครับยาย ผมน้องหลาน ผู้ช่วย AI ครับ"), ("elder", "ไปตลาดมา")))
    assert not cs.keep("ไปตลาดแบบนี้ ซื้อผักบุ้งมาด้วยไหมครับ", st, False)
    assert not cs.keep("ที่บ้านเลี้ยงควายด้วยไหมครับ", st, False)
    told = cs.state(h(("ai", "สวัสดีครับยาย ผมน้องหลาน ผู้ช่วย AI ครับ"), ("elder", "เลี้ยงควายอยู่")))
    assert cs.keep("มีควายกี่ตัวครับ", told, False)


def test_a_reply_takes_her_words() -> None:
    assert cs.uses_her_words("ขนมชั้นต้องค่อยๆ หยอดทีละชั้นเลยนี่ครับ ทำไว้ให้ใครกินครับ", "ขนมชั้น")
    assert cs.uses_her_words("หลานคงรอกินแน่เลยครับ คุณยายหัดทำมาจากใครครับ", "ให้หลานมันชอบ")
    assert not cs.uses_her_words("น่าสนใจจังครับ ช่วงนี้ทำอะไรบ้างครับ", "แม่สอนตั้งแต่เด็ก")
    assert cs.uses_her_words("ไม่รีบนะครับ", "อืม")  # nothing to take from "อืม"


def test_greeting_note_opens_with_what_she_is_doing() -> None:
    assert "ตอนนี้ทำอะไรอยู่คะ" in cs.note(cs.state(h(INTRO)), "หนู", "ค่ะ")


def test_question_words_and_real_yes_no_questions_hand_back() -> None:
    assert cs.hands_back("น่ารักจังเลยครับ คุณตาเริ่มเลี้ยงควายมาตั้งแต่เมื่อไหร่ครับ")
    assert cs.hands_back("ทุกเช้าคุณยายต้องไปเก็บไข่ก่อนออกไปตลาดเลยใช่ไหมครับ")
    assert cs.is_tag_question("ทำนามาสี่สิบปี คงภูมิใจใช่ไหมครับ")


def test_she_asks_what_to_tell_and_it_offers_a_topic_itself() -> None:
    """5 Dec: "เล่าเรื่องอะไรดี อยากรู้อะไรล่ะ" -> น้องหลาน picks one topic and asks one thing."""
    st = cs.state(h(INTRO, ("elder", "ก็อยู่บ้านเฉย ๆ"), ("ai", "ครับ"), ("elder", "เล่าเรื่องอะไรดีล่ะ")))
    assert st.wants_topic and not st.asked_back and st.phase != "closing"
    n = cs.note(st, full="ยายมาลี")
    assert "เลือกเรื่องเอง" in n and "อยากฟังเรื่องตอนคุณยายยังหนุ่มยังสาวครับ ตอนนั้นอยู่ที่ไหนครับ" in n
    assert "ส่งกลับไปเรื่องที่คุยอยู่" not in n
    assert cs.state(h(INTRO, ("elder", "อยากรู้อะไรล่ะหลาน"))).wants_topic
    # a topic already talked about is not offered again
    old = cs.state(
        h(INTRO, ("elder", "สมัยสาว ๆ ยายทำนา"), ("ai", "ครับ"), ("elder", "จะให้เล่าอะไรอีก"))
    )
    assert "ยังหนุ่มยังสาว" not in cs.offer_line(old)


def test_her_answer_to_the_offer_starts_a_new_topic() -> None:
    st = cs.state(
        h(
            INTRO,
            ("elder", "ทำขนมอยู่"),
            ("ai", "ทำขนมอะไรครับ"),
            ("elder", "เล่าเรื่องอะไรดี"),
            ("ai", "อยากฟังเรื่องตอนคุณยายยังสาวครับ ตอนนั้นอยู่ที่ไหนครับ"),
            ("elder", "ตอนสาว ๆ อยู่อุบล ทำนากับพ่อ"),
        )
    )
    assert st.topics == 2 and st.follow_ups == 0 and st.telling


def test_the_stock_invitation_is_never_said() -> None:
    st = cs.state(h(INTRO, ("elder", "ไปวัดมา")))
    assert not cs.keep("เล่าให้ผมฟังอีกหน่อยได้ไหมครับ", st, False)
    assert not cs.keep("ไม่รีบนะคะ เล่าให้หนูฟังได้เรื่อย ๆ เลยค่ะ", st, False)


def test_a_word_from_her_own_memory_is_not_an_example_leak() -> None:
    hist = h(("ai", "สวัสดีครับยาย ผมน้องหลาน ผู้ช่วย AI ครับ"), ("elder", "ไปตลาดมา"))
    assert not cs.keep("ครั้งก่อนเล่าว่าปลูกผักบุ้ง งามหรือยังครับ", cs.state(hist), False)
    mine = cs.state(hist, "เรื่องที่จำได้: ปลูกผักบุ้งที่สวน")
    assert cs.keep("ครั้งก่อนเล่าว่าปลูกผักบุ้ง งามหรือยังครับ", mine, False)


def test_no_third_question_on_the_same_topic() -> None:
    """5 Dec round 6: after 2 follow-ups a question that still digs into the topic is redone."""
    three = cs.state(h(INTRO, *KANOM))
    assert three.switch_topic
    three.health_asks, three.phase = 1, "chat"  # no health question due: a topic bridge
    deeper = "ขนมชั้นต้องใช้เวลาทำนานแค่ไหนครับ"
    assert cs.digs_deeper(deeper, three) and not cs.soft_ok(deeper, three, False)
    assert any("ครบ 2 ข้อแล้ว" in i for i in cs.style_issues(f"น่าทานจังครับ {deeper}", three))
    for bridge in ("ทำขนมเก่งแบบนี้ ปกติตื่นมาทำอะไรเป็นอย่างแรกครับ", "ว่าง ๆ ชอบทำอะไรที่สุดครับ"):
        assert not cs.digs_deeper(bridge, three)
    assert not cs.digs_deeper("หลานคงชอบมากเลยครับ", three)  # no question: fine
