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


def test_red_stays_until_the_osm_follows_up() -> None:
    from app.domain.status import compute_status
    from tests.factories import analysis, call

    red = call(days_ago=1, id="red", a=analysis("red", urgent_reason="ปากเบี้ยว พูดไม่ชัด"))
    calm = call(days_ago=0, id="calm")
    st = compute_status([calm, red], [], keep_red=True)
    assert st.status == "red" and st.followup_call is red
    assert "ยังรอ อสม. ติดตาม" in st.reasons[0]
    assert st.latest_call is calm
    # cards per call do not hold it (each card says what that call found)
    assert compute_status([calm, red], []).status == "green"
    # once the อสม. presses "ติดตามแล้ว" the later call decides again
    red.resolved_at = NOW
    assert compute_status([calm, red], [], keep_red=True).status == "green"


def test_demo_does_not_call_the_no_call_yet_example() -> None:
    from app.repo.seed import OSM_ID, seed
    from app.services.dashboard import dashboard, demo_call_blocked

    repo = MemoryRepo()
    seed(repo)
    kham = repo.get_elder("eld_kham")
    assert kham is not None and demo_call_blocked(kham)
    somsri = repo.get_elder("eld_somsri")
    assert somsri is not None and not demo_call_blocked(somsri)
    rows = {r["elder_id"]: r for r in dashboard(repo, OSM_ID)["rows"]}
    assert rows["eld_kham"]["call_blocked"] and not rows["eld_somsri"]["call_blocked"]
