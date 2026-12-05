"""Build the English dictionary for the site (§00.3 phase 4: "สลับภาษาอังกฤษทั้งเว็บ").

Collects every Thai UI string in frontend/src (string literals, template-literal pieces, JSX text
between tags and {expressions}), translates new ones once with Amazon Translate (th -> en), and
writes src/i18n/en.json {thai: english}. Existing entries are kept, so hand edits survive.
Project terms are fixed first (TERMS) so they translate the same everywhere.

    cd backend && uv run python ../frontend/scripts/i18n_build.py          # translate new strings
    cd backend && uv run python ../frontend/scripts/i18n_build.py --dry    # count only
"""

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
OUT = SRC / "i18n" / "en.json"
THAI = re.compile(r"[฀-๿]")

# Thai term -> the English the whole site uses (applied before Amazon Translate)
TERMS = {
    "หลานโทรหา": "LarnTorHa",
    "น้องหลาน": "Nong Larn",
    "อสม.": "VHV",
    "รพ.สต.": "the sub-district health hospital",
    "ลูกหลาน": "family",
    "ผู้สูงอายุ": "older person",
    "สายด่วนสุขภาพจิต": "mental health hotline",
    "สายด่วน": "hotline",
    "การ์ด LINE": "LINE card",
    "วางสาย": "hang up",
    "รับสาย": "answer the call",
    "สายแรก": "first call",
    "สายล่าสุด": "latest call",
    "สาย": "call",
    "พิมพ์": "type",
    "ตาสมชาย": "Grandpa Somchai",
    "ตาทองดี": "Grandpa Thongdee",
    "ยายมาลี": "Grandma Malee",
    "ยายบัวลอย": "Grandma Bualoy",
    "ยายสมศรี": "Grandma Somsri",
    "ยายสำลี": "Grandma Samlee",
    "ยายคำ": "Grandma Kham",
}

# Exact UI words where machine translation picks the wrong sense (buttons, menus, labels)
OVERRIDES = {
    "รับสาย": "Answer", "วางสาย": "Hang up", "วางสายแล้ว": "Call ended", "ลองอีกครั้ง": "Try again",
    "เข้าสู่ระบบ": "Log in", "ออกจากระบบ": "Log out", "ฝาก": "Send", "ส่ง": "Send", "บันทึก": "Save",
    "พูดจบแล้ว": "Done speaking", "พูดแทรก": "Interrupt", "โทรใหม่": "Call again", "สรุป": "Summary",
    "ปิด": "Close", "เปิด": "Open", "ดู": "View", "สาย": "call", "ยา": "Medicine", "วัน": "days",
    "คน": "people", "ระดับ": "Level", "เสียง": "Voice", "เลือก": "Choose", "ปกติ": "Normal",
    "ยินยอม": "Consented", "จำเป็น": "Required", "ทดสอบ": "Test", "ปัญหา": "Issues", "ต้นทุน": "Cost",
    "ครอบครัว": "Family", "เครื่องมือ": "Tools", "ตั้งค่า": "Settings", "ทั้งหมด": "All",
    "รายการ": "Items", "อารมณ์": "Mood", "บทสนทนา": "Conversation", "เหตุผล": "Reasons",
    "ภาษาถิ่น": "Dialect", "ครบรอบ": "Full reply", "ประโยคแรก": "First sentence",
    "เยี่ยมบ้าน": "Home visit", "โทรกลับ": "Call back", "AI สรุปไม่ตรง": "AI summary is wrong",
    # family menu and settings (5 Dec redesign)
    "ภาพรวม": "Overview", "รายวัน": "Daily", "ความจำ": "Memory",
    "ตั้งค่าและแจ้งเตือน": "Settings & alerts", "บันทึกเวลาโทร": "Save call time",
    "ถอนความยินยอม": "Withdraw consent",
    "เช่น คุณยาย แม่ใหญ่ พ่ออุ้ย": "e.g. Grandma, Mae Yai, Pho Ui",
    "เช่น เรื่องสามีที่เสียไปแล้ว": "e.g. her late husband",
    "ชื่อ คำเรียก เสียง และภาษาถิ่น · ผู้ช่วยยังบอกทุกสายว่าเป็น AI":
        "Name, how to address her, voice and dialect · the assistant still says it is an AI on every call",
    "เวลาโทร การแจ้งเตือนใน LINE และน้องหลาน · น้องหลานบอกว่าเป็น AI ทุกสายเสมอ":
        "Call time, LINE alerts and Nong Larn · Nong Larn always says it is an AI on every call",
    "เสียงสำเร็จรูปเท่านั้น (ไม่โคลนเสียงคนจริง) · ผู้ชาย “ผม/ครับ” · ผู้หญิง “หนู/ค่ะ”":
        "Preset voices only (no cloning of real people) · male speaks as “phom/khrap” · female as “nu/kha”",
    "แทรกคำถิ่นง่าย ๆ เช่น คำทักทาย แต่พูดภาษากลางเป็นหลัก":
        "Adds simple local words such as greetings, but speaks mostly Central Thai",
    "ไม่ถามโรคประจำตัวซ้ำทุกวัน": "Does not ask about chronic illnesses every day",
    "ไม่จำเลขบัญชี ที่อยู่ละเอียด หรือผลการคัดกรอง":
        "Does not remember account numbers, full addresses or screening results",
    "หยิบเรื่องเก่ามาชวนคุยไม่เกิน 2 เรื่องต่อสาย เมื่อเข้ากับบทสนทนา":
        "Brings up at most 2 earlier topics per call, only when they fit the conversation",
    "น้องหลานใช้ความจำอย่างไร": "How Nong Larn uses memory",
    "น้องหลานคุยอย่างไร": "How Nong Larn talks",
    "สรุปผิด": "Wrong summary", "ฟังผิด": "Misheard", "ระดับความเสี่ยงผิด": "Wrong risk level",
    "ไม่ชัด": "Unclear", "ไม่ทราบ": "Unknown", "สวัสดี": "Hello", "เร็ว ๆ นี้": "Coming soon",
    # QA-fixed translations (incorrect machine output, 5 Dec)
    "ผักบุ้ง": "morning glory", "แนะนำ 1669": "recommends calling 1669",
    "แนะนำให้โทร 1669": "recommends calling 1669",
    "หนึ่งสาย ถึงสามคน": "One call, up to three people",
    "แม้ลูกหลานจะอยู่ไกล": "Even when the family is far away",
    "เจ็บหน้าอก — แนะนำ 1669 แล้ว": "Chest pain — 1669 recommended",
    "ไม่พบสัญญาณผิดปกติในสายนี้": "No warning signs in this call",
    "ลืมยาติดกัน 4 วัน": "Missed medicine 4 days in a row",
    "ไม่รับสาย 2 ครั้ง — ยังติดต่อไม่ได้": "2 missed calls — still unreachable",
    "ข้อมูลผู้สูงอายุ": "Elder info", "มีคนถามไถ่ทุกวัน": "Someone checks in every day",
    "หลาน": "grandchild", "ผลบวก": "Positive", "ผลลบ": "Negative", "ซึม/เหงา": "Low / lonely",
    "คู่มือ อสม.": "VHV guide", "ขึ้นหน้าขัดข้อง": "Problem screen shown",
    "รหัสเชื่อม LINE": "LINE link code", "พิมพ์แทนเสียง": "Type instead of speaking",
    "เหตุฉุกเฉิน": "Emergency", "เหตุฉุกเฉินโทร": "Emergency: call", "ขออภัย": "Sorry",
    "เวลา": "Time", "อายุ": "Age", "ชื่อ": "Name", "ครั้ง": "times", "นาที": "min", "วินาที": "sec",
    "วิ": "s", "น.": "", "ปี": "years", "ใน": "in", "จาก": "from", "บาท": "THB", "ดี": "good",
    "เบา": "light", "ราย": "", "ทำ:": "Do:", "ไมค์": "Mic", "เน็ตหลุด": "Offline",
    "อินเทอร์เน็ตหลุด กำลังรอสัญญาณ…": "Offline — waiting for the connection…",
    "ให้น้องหลานโทรมา (ทดสอบ)": "Let Nong Larn call (test)", "จำนวนสาย": "Calls",
    "รอบคุย": "Turns", "รายสาย": "By call", "ติดตามแล้ว": "Followed up", "ต้องติดตาม": "Follow up",
    "ควรติดตาม": "Follow up", "เร่งด่วน": "Urgent", "ติดต่อไม่ได้": "Unreachable",
    "ยังติดต่อไม่ได้": "Unreachable", "ไม่รับสาย": "No answer", "หน้าแรก": "Home",
    "สมัครบริการ": "Sign up", "ครอบครัวสมัคร": "Family sign-up", "ไม่บังคับ": "Optional",
    "กำลังฝาก…": "Sending…", "วันนี้ฝากแล้ว:": "Sent today:", "ฝากเรื่องให้น้องหลานถาม": "Ask Nong Larn to ask",
    "ชื่อของผู้ช่วย": "Assistant's name", "ตั้งค่าน้องหลาน": "Set up Nong Larn",
    "บันทึกการติดตาม": "Follow-up log", "การติดตาม": "Follow-ups", "ส่งต่อ รพ.สต.": "Refer to the sub-district hospital",
    "แจ้ง 1669": "Called 1669", "ผลการทดสอบ": "Test results", "ดาวน์โหลด CSV": "Download CSV",
    "สังเกตว่า…": "Noticed…", "วันนี้เล่าว่า": "Today they told",
}

PIECES = [
    re.compile(r'"((?:[^"\\\n]|\\.)*)"'),
    re.compile(r"'((?:[^'\\\n]|\\.)*)'"),
    re.compile(r"[>}]([^<>{}]+)[<{]", re.S),  # JSX text around tags and {expressions}
]
TEMPLATE = re.compile(r"`([^`]*)`", re.S)


def clean(t: str) -> str:
    return re.sub(r"\s+", " ", t).strip()


def collect() -> set[str]:
    out: set[str] = set()
    for p in SRC.rglob("*.ts*"):
        if "i18n" in p.parts:
            continue
        text = p.read_text(encoding="utf-8")
        if not THAI.search(text):
            continue
        body = "\n".join(
            line for line in text.splitlines() if not line.strip().startswith(("//", "*", "/*"))
        )
        for rx in PIECES:
            for m in rx.finditer(body):
                t = clean(m.group(1))
                if THAI.search(t) and len(t) <= 400:
                    out.add(t)
        for m in TEMPLATE.finditer(body):
            for piece in re.split(r"\$\{[^}]*\}", m.group(1)):
                t = clean(piece)
                if THAI.search(t) and len(t) <= 400:
                    out.add(t)
    return out


def protect(t: str) -> str:
    for th, en in sorted(TERMS.items(), key=lambda kv: -len(kv[0])):
        t = t.replace(th, f" {en} ")
    return re.sub(r"\s+", " ", t).strip()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--fresh", action="store_true", help="translate everything again")
    a = ap.parse_args()
    have: dict[str, str] = (
        json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() and not a.fresh else {}
    )
    strings = collect()
    todo = sorted(s for s in strings if s not in have)
    print(f"{len(strings)} Thai strings, {len(todo)} new, {sum(map(len, todo))} chars to translate")
    if a.dry:
        return 0
    import boto3

    tr = boto3.client("translate", region_name="ap-southeast-1")
    for i, s in enumerate(todo, 1):
        src = protect(s)
        if THAI.search(src):
            en = tr.translate_text(Text=src, SourceLanguageCode="th", TargetLanguageCode="en")[
                "TranslatedText"
            ]
        else:
            en = src  # only project terms
        have[s] = en.strip()
        if i % 50 == 0:
            print(f"  {i}/{len(todo)}")
    have.update({k: v for k, v in OVERRIDES.items() if k in strings or k in have})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(dict(sorted(have.items())), ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(f"wrote {OUT} ({len(have)} entries)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
