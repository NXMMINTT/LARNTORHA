"""Fixes from the 5 Dec review: no ASR jargon for the อสม., no stray quotes in speech, and
น้องหลาน only says someone is told when a red card can reach them."""

from datetime import timedelta

from app.ai.analyzer import plain_words
from app.ai.call_state import _QUOTES
from app.domain.models import Guardian
from app.repo.memory import MemoryRepo
from app.services.alerts import notify_reach
from tests.factories import NOW, elder


def test_plain_words_drops_speech_recognition_jargon() -> None:
    assert plain_words("ยายบอกว่าสบายดี (asr/การฟังมีปัญหาบางคำ)") == "ยายบอกว่าสบายดี"
    assert plain_words("ASR ฟังไม่ชัดบางช่วง") == "ฟังไม่ชัดบางช่วง"
    assert plain_words("กินข้าวแล้ว") == "กินข้าวแล้ว"


def test_quotes_are_removed_from_what_nong_larn_says() -> None:
    assert _QUOTES.sub("", 'มากเลย" ดีใจด้วยครับ') == "มากเลย ดีใจด้วยครับ"


def _guardian(linked: bool) -> Guardian:
    return Guardian(
        id="g1",
        elder_id="eld_x",
        name="สุดา",
        phone="0812345678",
        relation="ลูกสาว",
        line_user_id="Uabc" if linked else None,
        line_link_code=None if linked else "LTH-123456",
        line_link_code_expires_at=None if linked else NOW + timedelta(days=3),
        created_at=NOW,
    )


def test_notify_reach_says_who_a_red_card_would_reach() -> None:
    repo = MemoryRepo()
    e = elder()
    repo.create_registration(e, _guardian(linked=False))
    assert notify_reach(repo, e) == "none"  # nobody on LINE: never say "ส่งข่าวแล้ว"

    repo2 = MemoryRepo()
    repo2.create_registration(e, _guardian(linked=True))
    assert notify_reach(repo2, e) == "family"
    assert notify_reach(repo2, elder(family_summary=False)) == "none"
