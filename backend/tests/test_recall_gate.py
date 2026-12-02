"""Old stories only in the greeting or when the elder's words touch them (Mymint, 3 Dec)."""

from app.ai.recall_gate import gate
from app.domain.models import TranscriptTurn as T

AI = T(speaker="ai", text="สวัสดีครับ")
STORIES = ["ปลูกผักบุ้งที่สวน", "เล่าเรื่องดูแลหรือเล่นกับแมว"]


def e(text: str) -> T:
    return T(speaker="elder", text=text)


def test_greeting_keeps_the_stories_unless_a_new_story_is_told() -> None:
    assert gate(STORIES, [AI]) == STORIES
    assert gate(STORIES, [AI, e("สบายดีจ้ะ")]) == STORIES
    new = e("กะเพราหลังบ้านจ๊ะลูก แล้วก็ว่าจะไปปลูกอ้อย ขุดมัน แล้วพรุ่งนี้ก็จะไปตลาดด้วย")
    assert gate(STORIES, [AI, new]) == []  # "ปลูก" alone is not the same story


def test_after_the_greeting_only_a_related_line_brings_one_back() -> None:
    later = [AI, e("สบายดี"), AI, e("กินแล้ว"), AI]
    assert gate(STORIES, [*later, e("จ้ะ")]) == []
    assert gate(STORIES, [*later, e("หลานพาไปเที่ยวทะเลมา สนุกมาก")]) == []
    assert gate(STORIES, [*later, e("วันนี้แมวก็ไม่สบาย")]) == ["เล่าเรื่องดูแลหรือเล่นกับแมว"]
    assert gate(STORIES, [*later, e("ไปเก็บผักบุ้งมา")]) == ["ปลูกผักบุ้งที่สวน"]
