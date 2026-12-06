"""Demo seed (CLAUDE.md §14). Every person here is fictional. Dev / demo only."""

from datetime import UTC, datetime, timedelta
from typing import Any

from app.auth import hash_password, verify_password
from app.config import DEV_DEMO_PASSWORD
from app.domain.line_cards import BKK
from app.domain.models import (
    CallAnalysis,
    CallOutcome,
    CallResult,
    Consents,
    Elder,
    Guardian,
    Medication,
    NineQTask,
    Osm,
)
from app.repo.base import Repo

OSM_ID = "osm_0000000000000000demo"


def _green(family: str, osm: str, evidence: str, topics: list[str]) -> dict[str, Any]:
    return {
        "summary_family": family,
        "summary_osm": osm,
        "topics": topics,
        "med_taken": True,
        "risk_level": "green",
        "evidence": [evidence],
        "mood": "good",
    }


# One life story per person, so the 14-day history reads like real calls instead of one shared
# list (fictional, §14). Each entry: (family card line, อสม. line, quote from the call, topics).
_STORIES: dict[str, list[tuple[str, str, str, list[str]]]] = {
    "eld_somchai": [
        (
            "วันนี้เล่าว่าตื่นแต่เช้ามาให้ปุ๋ยกล้วยไม้ที่แขวนไว้หน้าบ้าน อารมณ์ดี",
            "พูดคุยปกติ เล่าเรื่องดูแลกล้วยไม้ กินยาความดันตามเวลา",
            "กล้วยไม้ช่อสีม่วงออกดอกแล้วนะ",
            ["กล้วยไม้", "สวน"],
        ),
        (
            "วันนี้ฟังธรรมะจากวิทยุตอนเช้า บอกว่าสบายใจดี",
            "สื่อสารชัดเจน ฟังวิทยุธรรมะ กินยาแล้ว ไม่พบอาการผิดปกติ",
            "ฟังท่านพูดธรรมะทางวิทยุทุกเช้า",
            ["ธรรมะ", "วิทยุ"],
        ),
        (
            "วันนี้คุยเรื่องหลานชายที่สอบเข้ามหาวิทยาลัยได้ ดีใจมาก",
            "อารมณ์ดี เล่าเรื่องหลาน กินยาครบ ไม่มีอาการผิดปกติ",
            "ไอ้หนูมันสอบติดแล้ว ตาดีใจหลาย",
            ["หลาน", "สอบติด"],
        ),
        (
            "วันนี้ไปตลาดเช้าซื้อผักกับปลา เดินกลับเองได้สบาย",
            "ไปตลาดเองได้ ไม่เวียนหัว กินยาแล้ว",
            "ไปตลาดเช้ามาซื้อปลาทูมาสองตัว",
            ["ตลาด", "อาหาร"],
        ),
        (
            "วันนี้บอกว่านอนหลับสนิทตลอดคืน ตื่นมาสดชื่น",
            "นอนหลับดี รับประทานอาหารได้ กินยาตามเวลา",
            "เมื่อคืนหลับยาวถึงเช้าเลย",
            ["การนอน"],
        ),
        (
            "วันนี้ซ่อมรั้วหน้าบ้านเบา ๆ แล้วนั่งพักใต้ต้นมะม่วง",
            "ทำงานบ้านเบา ๆ ได้ ไม่เหนื่อยผิดปกติ กินยาแล้ว",
            "ซ่อมรั้วนิดหน่อยแล้วมานั่งพัก",
            ["งานบ้าน"],
        ),
        (
            "วันนี้เพื่อนเก่ามาเยี่ยมที่บ้าน นั่งคุยกันนานเลย",
            "พูดคุยปกติ มีเพื่อนมาเยี่ยม กินยาครบ",
            "ไอ้เหลื่อมมันแวะมาหาตอนบ่าย",
            ["เพื่อน"],
        ),
        (
            "วันนี้ดูข่าวตอนเช้าแล้วเล่าให้ฟังว่าฝนจะตกช่วงสุดสัปดาห์",
            "สื่อสารชัดเจน ติดตามข่าวสาร กินยาแล้ว",
            "ข่าวบอกว่าเสาร์นี้ฝนตกนะ",
            ["ข่าว", "อากาศ"],
        ),
    ],
    "eld_malee": [
        (
            "วันนี้เปิดร้านขายของชำหน้าบ้านตั้งแต่เช้า มีลูกค้าประจำแวะมาคุย",
            "เปิดร้านได้ตามปกติ พูดคุยชัดเจน กินยาเบาหวานแล้ว",
            "เปิดร้านแต่เช้า ป้าข้างบ้านมาซื้อน้ำปลา",
            ["ร้านขายของ"],
        ),
        (
            "วันนี้หลานสาวโทรมาหา ดีใจที่ได้คุยกัน",
            "อารมณ์ดี เล่าเรื่องหลานสาว กินยาครบ",
            "หลานโทรมาถามว่ากินข้าวหรือยัง",
            ["หลาน", "ครอบครัว"],
        ),
        (
            "วันนี้เลือกกินข้าวกล้องกับต้มจืด บอกว่าระวังเรื่องของหวาน",
            "ควบคุมอาหารได้ กินยาเบาหวานตามเวลา ไม่มีอาการหน้ามืด",
            "วันนี้ไม่กินของหวานเลยนะ",
            ["อาหาร", "เบาหวาน"],
        ),
        (
            "วันนี้ไปทำบุญที่วัดใกล้บ้านกับเพื่อนบ้าน",
            "ไปวัดได้ ไม่เหนื่อยผิดปกติ กินยาแล้ว",
            "ไปใส่บาตรกับน้าหน่อยมา",
            ["วัด", "เพื่อนบ้าน"],
        ),
        (
            "วันนี้เล่าว่านั่งเย็บผ้าห่มผืนเล็กให้หลาน",
            "ทำกิจกรรมงานฝีมือได้ สายตาปกติ กินยาแล้ว",
            "เย็บผ้าห่มให้หลานผืนนึงใกล้เสร็จแล้ว",
            ["งานฝีมือ", "หลาน"],
        ),
        (
            "วันนี้เดินรอบบ้านตอนเย็นเพื่อออกกำลัง สบายดี",
            "ออกกำลังกายเบา ๆ ได้ ไม่เวียนหัว กินยาครบ",
            "เดินรอบบ้านสิบรอบก็เหนื่อยพอดี",
            ["ออกกำลังกาย"],
        ),
        (
            "วันนี้ทำขนมกล้วยบวชชีไว้แจกเพื่อนบ้าน",
            "ทำอาหารเองได้ อารมณ์ดี กินยาตามเวลา",
            "ทำกล้วยบวชชีแบ่งให้แถวบ้าน",
            ["ทำอาหาร"],
        ),
    ],
    "eld_bualoy": [
        (
            "วันนี้ทอผ้าต่อจากเมื่อวาน บอกว่าลายสวยขึ้นเรื่อย ๆ",
            "ทำงานทอผ้าได้ สื่อสารชัดเจน กินยาความดันแล้ว",
            "ทอผ้าลายใหม่ใกล้จะได้ครึ่งผืนแล้ว",
            ["ทอผ้า"],
        ),
        (
            "วันนี้ลูกสาวที่กรุงเทพโทรมา ฝากบอกให้ดูแลสุขภาพ",
            "อารมณ์ดี มีลูกสาวโทรเยี่ยม กินยาครบ",
            "ลูกโทรมาบอกให้กินยาเป็นเวลา",
            ["ลูกสาว", "ครอบครัว"],
        ),
        (
            "วันนี้ต้มโจ๊กกินตอนเช้า รู้สึกอิ่มและสบายท้อง",
            "รับประทานอาหารได้ ไม่มีอาการผิดปกติ กินยาแล้ว",
            "ต้มโจ๊กใส่ขิงกินตอนเช้า",
            ["อาหาร"],
        ),
        (
            "วันนี้ไปประชุมกลุ่มทอผ้าของหมู่บ้านมา เจอเพื่อนหลายคน",
            "เข้าร่วมกิจกรรมชุมชนได้ พูดคุยปกติ กินยาแล้ว",
            "ไปประชุมกลุ่มแม่บ้านที่ศาลาหมู่บ้าน",
            ["ชุมชน", "ทอผ้า"],
        ),
        (
            "วันนี้เล่าว่าแมวที่เลี้ยงไว้จับหนูได้ ขำมาก",
            "อารมณ์ดี เล่าเรื่องสัตว์เลี้ยง กินยาครบ",
            "แมวดำมันจับหนูตัวใหญ่ได้",
            ["สัตว์เลี้ยง"],
        ),
        (
            "วันนี้ฟังเพลงลูกทุ่งเก่า ๆ ตอนทำงานบ้าน",
            "ทำงานบ้านเองได้ อารมณ์ดี กินยาตามเวลา",
            "เปิดเพลงของพี่ผึ้งฟังทั้งเช้า",
            ["ดนตรี"],
        ),
        (
            "วันนี้บอกว่าอากาศเริ่มเย็น ใส่เสื้อกันหนาวนั่งทอผ้า",
            "สื่อสารชัดเจน ไม่มีอาการไม่สบาย กินยาแล้ว",
            "เช้านี้หนาวต้องใส่เสื้อตัวหนา",
            ["อากาศ"],
        ),
    ],
    "eld_somsri": [
        (
            "วันนี้ยายเล่าว่าผักบุ้งที่ปลูกไว้ขึ้นแล้ว ดีใจมาก กินยาเช้าแล้ว",
            "พูดคุยปกติ เล่าเรื่องผักสวนครัว กินวิตามินเช้าแล้ว",
            "ผักบุ้งที่ปลูกขึ้นแล้วเด้อ",
            ["ผักบุ้ง", "สวน"],
        ),
        (
            "วันนี้เก็บพริกกับตะไคร้หลังบ้านมาทำน้ำพริก",
            "ทำอาหารเองได้ สื่อสารชัดเจน กินวิตามินแล้ว",
            "เก็บพริกขี้หนูมาตำแจ่ว",
            ["ทำอาหาร", "สวน"],
        ),
        (
            "วันนี้ลูกสาวส่งปลาร้ามาให้ทางพัสดุ ดีใจที่ลูกคิดถึง",
            "อารมณ์ดี กินวิตามินแล้ว ไม่พบอาการผิดปกติ",
            "ลูกส่งของมาให้กล่องใหญ่เลยเด้อ",
            ["ครอบครัว"],
        ),
        (
            "วันนี้ไปทำบุญที่วัดป่าใกล้หมู่บ้านกับน้องสาว",
            "ไปวัดได้ ไม่เหนื่อยผิดปกติ กินวิตามินแล้ว",
            "ไปวัดกับน้องมาตั้งแต่เช้า",
            ["วัด"],
        ),
        (
            "วันนี้นั่งปั่นฝ้ายใต้ถุนบ้านตอนบ่าย สายตายังดี",
            "ทำงานฝีมือได้ สายตาปกติ กินวิตามินครบ",
            "นั่งปั่นฝ้ายอยู่ใต้ถุนบ้านนี่ละ",
            ["งานฝีมือ"],
        ),
        (
            "วันนี้เล่าว่าฝนตกเมื่อคืน ผักในสวนสดชื่นขึ้น",
            "พูดคุยปกติ นอนหลับดี กินวิตามินแล้ว",
            "ฝนตกคืนนี้ผักงามหลายเด้อ",
            ["ฝน", "สวน"],
        ),
        (
            "วันนี้เดินไปร้านค้าปากทางซื้อของใช้เอง",
            "เดินได้เอง ไม่เวียนหัว กินวิตามินแล้ว",
            "เดินไปซื้อเกลือที่ร้านป้าอ้อย",
            ["ซื้อของ"],
        ),
    ],
    "eld_thongdee": [
        (
            "วันนี้ตื่นตีสี่ไปกรีดยางตามปกติ กลับมากินข้าวต้มแล้ว",
            "ทำงานสวนยางได้ ไม่เหนื่อยผิดปกติ กินยาไขมันแล้ว",
            "ไปกรีดยางตั้งแต่ตีสี่",
            ["สวนยาง"],
        ),
        (
            "วันนี้ราคายางขึ้นนิดหน่อย เล่าให้ฟังอย่างอารมณ์ดี",
            "สื่อสารชัดเจน อารมณ์ดี กินยาครบ",
            "ยางแผ่นราคาขึ้นมาสองบาท",
            ["ราคายาง"],
        ),
        (
            "วันนี้ลูกชายแวะมาซื้อปลาทะเลสดมาฝาก ทำแกงส้มกินด้วยกัน",
            "มีลูกมาเยี่ยม รับประทานอาหารได้ กินยาแล้ว",
            "ไอ้เสริฐมันเอาปลามาให้ทำแกงส้ม",
            ["ลูกชาย", "อาหาร"],
        ),
        (
            "วันนี้ไปนั่งร้านน้ำชาปากซอยกับเพื่อนเก่า",
            "พูดคุยปกติ ไปพบเพื่อนได้ กินยาแล้ว",
            "ไปนั่งกินกาแฟโบราณกับเพื่อนมา",
            ["เพื่อน"],
        ),
        (
            "วันนี้ฝนตกหนักเลยอยู่บ้านซ่อมเครื่องมือกรีดยาง",
            "อยู่บ้านซ่อมของ สื่อสารชัดเจน กินยาตามเวลา",
            "ฝนตกหนักไม่ได้ออกไปกรีดเลยซ่อมมีดอยู่บ้าน",
            ["ฝน", "งานบ้าน"],
        ),
        (
            "วันนี้เล่าว่าหลานวิดีโอคอลมาให้ดู ดีใจที่เห็นหน้า",
            "อารมณ์ดี มีหลานติดต่อมา กินยาครบ",
            "หลานโทรเห็นหน้ากันด้วยนะ",
            ["หลาน"],
        ),
        (
            "วันนี้ต้มน้ำชาสมุนไพรกินหลังอาหาร บอกว่าสบายตัว",
            "รับประทานอาหารได้ ไม่มีอาการผิดปกติ กินยาแล้ว",
            "ต้มชาใบเตยไว้กินหลังข้าว",
            ["อาหาร"],
        ),
    ],
    "eld_samlee": [
        (
            "วันนี้ไปรดน้ำต้นมะนาวหลังบ้าน บอกว่าลูกเริ่มออกแล้ว",
            "พูดคุยปกติ ทำสวนเบา ๆ ได้ กินยาความดันแล้ว",
            "ต้นมะนาวออกลูกเล็ก ๆ แล้วเด้อ",
            ["สวน", "ต้นมะนาว"],
        ),
        (
            "วันนี้ลูกสาวคนเล็กมาช่วยทำความสะอาดบ้าน",
            "มีลูกมาเยี่ยม อารมณ์ดี กินยาครบ",
            "ลูกสาวมาช่วยถูบ้านให้",
            ["ครอบครัว"],
        ),
        (
            "วันนี้ทำแกงหน่อไม้กินเอง บอกว่าอร่อย นอนหลับดี",
            "ทำอาหารเองได้ นอนหลับดี กินยาครบ ไม่มีอาการผิดปกติ",
            "ทำแกงหน่อไม้กินเองเด้อ",
            ["ทำอาหาร"],
        ),
        (
            "วันนี้ไปงานบุญกฐินที่วัดกับเพื่อนบ้าน สนุกมาก",
            "เข้าร่วมงานบุญได้ ไม่เหนื่อยผิดปกติ กินยาแล้ว",
            "ไปงานกฐินที่วัดมา คนแน่นหลาย",
            ["วัด", "งานบุญ"],
        ),
        (
            "วันนี้นั่งดูละครหลังข่าว เล่าเรื่องละครให้ฟังอย่างสนุก",
            "พูดคุยปกติ สื่อสารชัดเจน กินยาแล้ว",
            "ละครเมื่อคืนสนุกหลาย",
            ["ละคร"],
        ),
        (
            "วันนี้เดินออกกำลังรอบหมู่บ้านตอนเย็น สบายดี",
            "เดินออกกำลังกายได้ตามปกติ ไม่มีเวียนหัว กินยาแล้ว",
            "เย็นนี้จะเดินรอบหมู่บ้าน",
            ["ออกกำลังกาย"],
        ),
        (
            "วันนี้เล่าว่าหลานชายส่งรูปมาให้ดูทางไลน์",
            "อารมณ์ดี ใช้โทรศัพท์ได้ กินยาครบ",
            "หลานส่งรูปมาให้ดูตัวโตขึ้นเยอะ",
            ["หลาน"],
        ),
    ],
    "eld_kham": [
        (
            "วันนี้พักผ่อนอยู่บ้านและทำอาหารง่าย ๆ กินเอง",
            "พูดคุยปกติ รับประทานอาหารได้",
            "ทำข้าวต้มกินเองวันนี้",
            ["อาหาร"],
        ),
    ],
}


def _pick(eid: str, i: int, **override: Any) -> dict[str, Any]:
    family, osm, evidence, topics = _STORIES[eid][i % len(_STORIES[eid])]
    return {
        **_green(family, osm, evidence, topics),
        **override,
    }


def _call_time(now: datetime, days_ago: int, hhmm: str, jitter: int) -> datetime:
    local = now.astimezone(BKK)
    # Before 10:00 Bangkok the "latest call" is yesterday's (§14).
    shift = 1 if local.hour < 10 else 0
    h, m = (int(x) for x in hhmm.split(":"))
    day = local.replace(hour=h, minute=m, second=0, microsecond=0)
    return (day - timedelta(days=days_ago + shift) + timedelta(minutes=jitter)).astimezone(UTC)


def seed(repo: Repo, now: datetime | None = None, password: str = DEV_DEMO_PASSWORD) -> None:
    now = now or datetime.now(UTC)
    created = now - timedelta(days=30)
    repo.put_osm(
        Osm(
            id=OSM_ID,
            name="พี่แดง (ตัวอย่าง)",
            phone="0812345678",
            tambon="ต.บ้านตัวอย่าง",
            password_hash=hash_password(password),
            referral_code="OSM-DEMO",
            created_at=created,
        )
    )

    people = [
        (
            "eld_somchai",
            "ตาสมชาย",
            82,
            "0891111234",
            "09:00",
            "premium",
            [("ยาความดัน", ["08:00"]), ("ยาละลายลิ่มเลือด", ["08:00"])],
        ),
        (
            "eld_malee",
            "ยายมาลี",
            78,
            "0892222345",
            "09:00",
            "premium",
            [("ยาเบาหวาน", ["07:30", "18:00"])],
        ),
        (
            "eld_bualoy",
            "ยายบัวลอย",
            75,
            "0893333456",
            "09:30",
            "premium",
            [("ยาความดัน", ["08:00"])],
        ),
        ("eld_somsri", "ยายสมศรี", 74, "0894444567", "08:30", "premium", [("วิตามินบี", ["08:00"])]),
        ("eld_thongdee", "ตาทองดี", 80, "0895555678", "10:00", "premium", [("ยาไขมัน", ["08:00"])]),
        (
            "eld_samlee",
            "ยายสำลี",
            77,
            "0896666789",
            "09:00",
            "premium",
            [("ยาความดัน", ["08:00", "20:00"])],
        ),
        ("eld_kham", "ยายคำ", 71, "0897777890", "09:00", "light", []),
    ]
    # Seeded calls are daily, so every elder with calls is on the daily plan (5 Dec review).
    # Fictional family names that read like real people (the seed is still all made up, §14).
    family = {
        "eld_somchai": ("สุดา ใจดี", "ลูกสาว"),
        "eld_malee": ("วิชัย แสงทอง", "ลูกชาย"),
        "eld_bualoy": ("กนกพร ศรีสุข", "หลาน"),
        "eld_somsri": ("มาลัย บุญมา", "ลูกสาว"),
        "eld_thongdee": ("ประเสริฐ ทองคำ", "ลูกชาย"),
        "eld_samlee": ("นิภา รักไทย", "ลูกสาว"),
        "eld_kham": ("อนุชา คำแก้ว", "หลาน"),
    }
    elders: dict[str, Elder] = {}
    for n, (eid, name, age, phone, call_time, plan, meds) in enumerate(people, start=1):
        e = Elder(
            id=eid,
            name=name,
            age=age,
            phone=phone,
            osm_id=OSM_ID,
            call_time=call_time,
            plan=plan,
            medications=[Medication(name=m, times=t) for m, t in meds],
            consents=Consents(
                record_conversation=True,
                family_summary=True,
                osm_share=True,
                screening_2q=True,
                given_at=created,
                voice_confirmed_at=None if eid == "eld_kham" else created + timedelta(days=1),
            ),
            created_at=created,
        )
        g = Guardian(
            id=f"gdn_{eid[4:]}",
            elder_id=eid,
            name=family[eid][0],
            phone=(
                "0818264417",
                "0869017532",
                "0823348801",
                "0897160234",
                "0854472196",
                "0835590718",
                "0912236605",
            )[n - 1],
            relation=family[eid][1],
            # Fixed demo link codes LTH-10000N so a real LINE account can link during the demo.
            line_link_code=f"LTH-{100000 + n}",
            line_link_code_expires_at=now + timedelta(days=7),
            created_at=created,
        )
        repo.create_registration(e, g)
        elders[eid] = e

    def add(eid: str, days_ago: int, outcome: CallOutcome, a: dict[str, Any] | None) -> CallResult:
        e = elders[eid]
        analysis = (
            CallAnalysis(**{"prompt_version": "seed", "model_id": "seed", **a}) if a else None
        )
        answered = outcome == "answered"
        c = CallResult(
            id=f"call_{eid[4:]}_{days_ago}",
            elder_id=eid,
            started_at=_call_time(now, days_ago, e.call_time, (days_ago * 7 + len(eid)) % 4),
            duration_sec=(190 + (days_ago * 47 + len(eid) * 29) % 330)
            if outcome != "no_answer"
            else 0,
            outcome=outcome,
            analysis=analysis,
            summary=analysis.summary_osm if analysis else None,
            med_taken=analysis.med_taken if analysis and answered else None,
            urgent_reason=analysis.urgent_reason if analysis else None,
            two_q_positive=(
                None
                if not analysis or analysis.two_q == "not_asked"
                else analysis.two_q == "positive"
            ),
            received_at=now,
        )
        repo.put_call(c)
        return c

    def task(eid: str, c: CallResult) -> None:
        repo.put_task(
            NineQTask(
                id=f"task_{eid[4:]}",
                elder_id=eid,
                osm_id=OSM_ID,
                screened_at=c.started_at,
                due_at=c.started_at + timedelta(days=7),
            )
        )

    # ตาสมชาย — red: chest pain today, family asked the อสม. to check
    red = add(
        "eld_somchai",
        0,
        "answered",
        {
            "summary_family": "วันนี้คุณตาบอกว่าเจ็บหน้าอก ผู้ช่วย AI แนะนำให้โทร 1669 แล้ว",
            "summary_osm": "แจ้งเจ็บแน่นหน้าอกตั้งแต่เช้า ร้าวไปแขนซ้าย AI แนะนำให้โทร 1669 กินยาความดันเช้าแล้ว",
            "topics": ["เจ็บหน้าอก"],
            "med_taken": True,
            "risk_level": "red",
            "risk_reasons": ["เจ็บแน่นหน้าอก"],
            "evidence": ["เจ็บหน้าอก แน่น ๆ ตั้งแต่เช้า", "มันร้าวไปแขนซ้าย"],
            "urgent_reason": "เจ็บหน้าอก",
            "mood": "low",
            "rule_flags": ["เจ็บหน้าอก"],
        },
    )
    red.family_requested_osm_at = now
    repo.put_call(red)
    for d in range(1, 14):
        add("eld_somchai", d, "answered", _pick("eld_somchai", d))

    # ยายมาลี — unreachable today
    add("eld_malee", 0, "no_answer", None)
    for d in range(1, 14):
        add(
            "eld_malee",
            d,
            "no_answer" if d == 6 else "answered",
            None if d == 6 else _pick("eld_malee", d + 1),
        )

    # ยายบัวลอย — 2Q positive 2 days ago
    for d in range(14):
        if d == 2:
            c = add(
                "eld_bualoy",
                d,
                "answered",
                _pick(
                    "eld_bualoy",
                    d,
                    summary_family="วันนี้คุยกันเรื่องอากาศเย็นและงานบ้าน",
                    summary_osm="เล่าว่านอนไม่ค่อยหลับ รู้สึกไม่อยากทำอะไร 2Q ผลบวก ควรประเมิน 9Q กินยาแล้ว",
                    topics=["นอนไม่หลับ"],
                    risk_level="yellow",
                    risk_reasons=["2Q ผลบวก"],
                    evidence=["ช่วงนี้ไม่อยากทำอะไรเลย"],
                    two_q="positive",
                    mood="low",
                ),
            )
            task("eld_bualoy", c)
        else:
            add("eld_bualoy", d, "answered", _pick("eld_bualoy", d + 2))

    # ยายสมศรี — green: ผักบุ้ง
    add(
        "eld_somsri",
        0,
        "answered",
        _pick(
            "eld_somsri",
            0,
            summary_family="วันนี้ยายเล่าว่าผักบุ้งที่ปลูกไว้ขึ้นแล้ว ดีใจมาก กินยาเช้าแล้ว",
            summary_osm="ผักบุ้งที่ปลูกขึ้นแล้ว พูดคุยปกติ กินยาเช้าแล้ว",
            topics=["ผักบุ้ง", "สวน"],
            evidence=["ผักบุ้งที่ปลูกขึ้นแล้วเด้อ"],
        ),
    )
    for d in range(1, 14):
        add("eld_somsri", d, "answered", _pick("eld_somsri", d + 3))

    # ตาทองดี — 2Q positive 4 days ago
    for d in range(14):
        if d == 4:
            c = add(
                "eld_thongdee",
                d,
                "answered",
                _pick(
                    "eld_thongdee",
                    d,
                    summary_family="วันนี้คุยเรื่องสวนยางและฝนที่ตกหนัก",
                    summary_osm="เล่าว่าเบื่อ ๆ เหงา ตั้งแต่ภรรยาเสีย 2Q ผลบวก ควรประเมิน 9Q",
                    topics=["เหงา"],
                    risk_level="yellow",
                    risk_reasons=["2Q ผลบวก", "เหงามาก"],
                    evidence=["อยู่คนเดียวมันเหงา"],
                    two_q="positive",
                    mood="low",
                ),
            )
            task("eld_thongdee", c)
        else:
            add("eld_thongdee", d, "answered", _pick("eld_thongdee", d + 4))

    # ยายสำลี — forgot meds 4 days + 2Q positive
    for d in range(14):
        if d < 4:
            c = add(
                "eld_samlee",
                d,
                "answered",
                _pick(
                    "eld_samlee",
                    d + 5,
                    summary_family="วันนี้คุยกันแล้ว คุณยายยังไม่ได้กินยาตอนเช้า",
                    summary_osm="ยังไม่ได้กินยาความดันเช้า บอกว่าลืม" + (" 2Q ผลบวก" if d == 3 else ""),
                    topics=["ลืมยา"],
                    med_taken=False,
                    risk_level="yellow",
                    risk_reasons=["ลืมกินยา", "2Q ผลบวก"] if d == 3 else ["ลืมกินยา"],
                    evidence=["ยังบ่ได้กินยาเลย ลืม"],
                    two_q="positive" if d == 3 else "not_asked",
                    mood="low" if d == 3 else "neutral",
                ),
            )
            if d == 3:
                task("eld_samlee", c)
        else:
            add("eld_samlee", d, "answered", _pick("eld_samlee", d))

    # ยายคำ — no calls yet, voice consent not confirmed


DEMO_LINE_ELDER = "eld_samlee"


def link_demo_line(repo: Repo, line_user_ids: str) -> None:
    """Dev only: link the first LINE_TO_USER_IDS account as ยายสำลี's guardian, so the rich menu
    and demo calls reach a real phone without typing a link code after every restart."""
    user_id = next((u.strip() for u in line_user_ids.split(",") if u.strip()), None)
    guardians = repo.list_guardians(DEMO_LINE_ELDER)
    if user_id and guardians:
        g = guardians[0]
        g.line_user_id = user_id
        g.line_link_code = None
        g.line_link_code_expires_at = None
        repo.put_guardian(g)


def ensure_demo_password(repo: Repo, password: str) -> bool:
    """Code review S2: the demo อสม. already in the table keeps the password it was seeded with;
    at start-up it is changed to the configured one. True when it was changed."""
    osm = repo.get_osm(OSM_ID)
    if osm is None or verify_password(password, osm.password_hash):
        return False
    osm.password_hash = hash_password(password)
    repo.put_osm(osm)
    return True
