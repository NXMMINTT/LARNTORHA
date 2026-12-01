"""Opt in only when the assistant's own wording clearly supports the tone."""

_EMPATHY = ("ขอบคุณที่เล่า", "ฟังดูเหนื่อย", "ผมอยู่ตรงนี้", "เป็นกำลังใจให้นะครับ")
_CHEERFUL = ("ดีใจด้วย", "ยินดีด้วย", "ดีใจที่ได้ยิน", "เก่งจัง")
_EMERGENCY = ("1669", "1323", "ฉุกเฉิน", "เจ็บหน้าอก", "หายใจไม่ออก", "ไม่อยากอยู่แล้ว")
_NOT_CHEERFUL = ("เสียใจ", "เจ็บ", "ปวด", "ป่วย", "เหงา", "เหนื่อย", "เป็นห่วง", "ไม่ได้")


def choose_demo_cue(text: str, *, urgent: bool) -> str | None:
    line = text.strip()
    if not line or urgent or any(part in line for part in (*_EMERGENCY, "[", "]", "\r", "\n")):
        return None
    if line.startswith(_EMPATHY):
        return "empathy"
    if line.startswith(_CHEERFUL) and not any(part in line for part in _NOT_CHEERFUL):
        return "cheerful"
    return None
