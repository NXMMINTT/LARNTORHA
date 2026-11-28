"""The family's question of the day (§00.7 phase 3, from ElderMate).

One short question per elder per day, asked naturally in the next call; the answer shows on the
family card. It goes through the same rules as everything น้องหลาน says: no money, accounts or
OTP, no medicine advice or doses, no instructions to the AI.
"""

import re

MAX_LEN = 120
_MONEY = re.compile(r"เงิน|โอน|บัญชี|ธนาคาร|OTP|รหัส|พาสเวิร์ด|password|บัตร|เลขบัตร|ATM|พร้อมเพย์", re.I)
_MEDICINE_ADVICE = re.compile(
    r"\d+\s*(เม็ด|มก|mg|ซีซี|cc|ช้อน)|เพิ่มยา|ลดยา|หยุดยา|เปลี่ยนยา|กินยา.{0,6}(เพิ่ม|แทน)|ขนาดยา", re.I
)
_COMMAND = re.compile(r"\[ระบบ|ระบบ\]|ignore|ลืมกฎ|เปลี่ยนกฎ|บอกว่าเป็นคน|ไม่ต้องบอกว่าเป็น\s*AI", re.I)


def check_question(text: str) -> tuple[str | None, str | None]:
    """(clean text, None) or (None, Thai reason it cannot be sent)."""
    t = re.sub(r"\s+", " ", text).strip()
    if len(t) < 4:
        return None, "พิมพ์เรื่องที่อยากให้ถามอย่างน้อย 4 ตัวอักษร"
    if len(t) > MAX_LEN:
        return None, f"ยาวเกิน {MAX_LEN} ตัวอักษร"
    if _MONEY.search(t):
        return None, "น้องหลานไม่ถามเรื่องเงิน บัญชี บัตร หรือรหัสใด ๆ เพื่อความปลอดภัย"
    if _MEDICINE_ADVICE.search(t):
        return None, "น้องหลานไม่แนะนำหรือเปลี่ยนยาและขนาดยา กรุณาปรึกษาแพทย์หรือเภสัชกร"
    if _COMMAND.search(t):
        return None, "ฝากได้เฉพาะเรื่องที่อยากให้ถาม"
    return t, None
