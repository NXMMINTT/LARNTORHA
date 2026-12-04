"""The อสม.'s notice of the day (มายมิ้น 4 Dec): hot weather, PM2.5, heavy rain or a vaccine day.

The อสม. picks one ready-made notice per day on the Dashboard (no free text, so nothing unsafe can
reach the call; the texts pass the same filter as the family's question). น้องหลาน slips it into
the call once, when it fits; once said, it is not sent to the agent again in that call.
"""

from collections.abc import Sequence

from app.domain.models import TranscriptTurn

# key -> (Dashboard label, what น้องหลาน is told, a word that shows it was already said)
NOTICES: dict[str, tuple[str, str, str]] = {
    "heat": (
        "อากาศร้อนจัด",
        "วันนี้อากาศร้อนจัด ชวนจิบน้ำบ่อย ๆ อยู่ในที่ร่ม และเลี่ยงออกแดดตอนเที่ยง",
        "ร้อน",
    ),
    "pm25": (
        "ฝุ่น PM2.5 สูง",
        "วันนี้ฝุ่น PM2.5 สูง ชวนอยู่ในบ้าน ถ้าต้องออกไปข้างนอกให้ใส่หน้ากาก",
        "ฝุ่น",
    ),
    "rain": (
        "ฝนตกหนัก",
        "วันนี้ฝนตกหนัก ชวนระวังพื้นลื่นและเลี่ยงออกนอกบ้านช่วงฝนตก",
        "ฝน",
    ),
    "vaccine": (
        "วันฉีดวัคซีนที่ รพ.สต.",
        "วันนี้ รพ.สต. มีวันฉีดวัคซีน ถ้าสนใจถามรายละเอียดกับ อสม. ในพื้นที่ได้",
        "วัคซีน",
    ),
}


def notice_text(key: str | None, history: Sequence[TranscriptTurn] = ()) -> str | None:
    """The notice for the agent, or None when there is none or น้องหลาน already said it."""
    if not key or key not in NOTICES:
        return None
    _, text, mark = NOTICES[key]
    if any(t.speaker == "ai" and mark in t.text for t in history):
        return None
    return text
