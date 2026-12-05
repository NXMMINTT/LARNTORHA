"""The topic bank (5 Dec, มายมิ้น: "อยากให้มีท็อปปิกชวนคุยเยอะ ๆ" after the first call).

Each call gets 3 topic ideas that were not talked about in the last 7 calls: a festival or season
of this month first, then topics from the categories she likes to talk about. น้องหลาน uses them
when it bridges to a new topic and when she asks "เล่าเรื่องอะไรดี". The family's question of the
day and her memory still come first (agent prompt); topics the family or she put off are never
picked. No money, no chronic illness, no sad topics (a death, a loss) unless she brings them up.

Pure functions; the questions end with {q} ("ครับ" or "คะ")."""

import hashlib
import random
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from app.domain.models import CallResult

BANGKOK = timezone(timedelta(hours=7), "Asia/Bangkok")  # no DST; no tzdata needed
RECENT_CALLS = 7  # a topic talked about in the last 7 calls is not picked again
IDEAS_PER_CALL = 3


@dataclass(frozen=True)
class Topic:
    key: str
    category: str
    ask: str  # an open question in plain spoken Thai, ends with {q}
    words: tuple[str, ...]  # words that show it was talked about (call topics and summaries)
    months: tuple[int, ...] = ()  # a festival or season: only in these months


def _t(key: str, cat: str, ask: str, *words: str, months: tuple[int, ...] = ()) -> Topic:
    return Topic(key, cat, ask, words, months)


PAST = "ความหลัง"
FOOD = "อาหารและกับข้าว"
FAMILY = "ครอบครัวและหลาน"
WISDOM = "ภูมิปัญญา"
COMMUNITY = "ชุมชนและวัด"
FUN = "เพลงและความบันเทิง"
NATURE = "ต้นไม้และสัตว์"
PRIDE = "ความภูมิใจ"
TODAY = "วันนี้"
FESTIVAL = "เทศกาลและฤดูกาล"

BANK: tuple[Topic, ...] = (
    # ---- ความหลัง
    _t("hometown", PAST, "บ้านเกิดอยู่ที่ไหน ตอนเด็ก ๆ บ้านเป็นยังไง{q}", "บ้านเกิด", "ตอนเด็ก"),
    _t("school", PAST, "สมัยก่อนได้ไปโรงเรียนไหม เดินไปเรียนไกลไหม{q}", "โรงเรียน", "เรียนหนังสือ", "ครู"),
    _t("childhood_play", PAST, "ตอนเด็ก ๆ ชอบเล่นอะไรกับเพื่อน{q}", "ของเล่น", "เล่นกับเพื่อน", "เด็ก ๆ เล่น"),
    _t("first_job", PAST, "งานแรกในชีวิตคืองานอะไร{q}", "งานแรก", "อาชีพ", "ทำงาน"),
    _t("wedding", PAST, "สมัยก่อนงานแต่งงานเขาจัดกันยังไง{q}", "แต่งงาน", "งานแต่ง", "สู่ขอ"),
    _t(
        "old_farming",
        PAST,
        "สมัยก่อนทำนาทำไร่กันยังไง ต่างจากตอนนี้ไหม{q}",
        "ทำนา",
        "ทำไร่",
        "ไถนา",
        "เกี่ยวข้าว",
    ),
    _t("old_market", PAST, "สมัยก่อนไปตลาดกันยังไง ของราคาเท่าไหร่{q}", "สมัยก่อน", "ตลาดเก่า", "ราคาของ"),
    _t(
        "old_travel",
        PAST,
        "สมัยก่อนเดินทางไปไหนกันยังไง นั่งรถหรือเดินเอา{q}",
        "เดินทาง",
        "นั่งรถ",
        "เกวียน",
        "เรือ",
    ),
    _t("young_dream", PAST, "ตอนยังหนุ่มยังสาวเคยอยากเป็นอะไร{q}", "ความฝัน", "อยากเป็น"),
    _t("first_house", PAST, "บ้านที่อยู่ตอนนี้สร้างตอนไหน ใครช่วยกันสร้าง{q}", "สร้างบ้าน", "บ้านหลังนี้"),
    # ---- อาหาร
    _t("best_dish", FOOD, "เมนูไหนที่ทำแล้วใครกินก็ชม{q}", "เมนู", "ทำกับข้าว", "ฝีมือ"),
    _t("childhood_snack", FOOD, "ตอนเด็ก ๆ ชอบกินขนมอะไร{q}", "ขนมสมัยเด็ก", "ขนม"),
    _t("breakfast", FOOD, "ปกติมื้อเช้าชอบกินอะไร{q}", "มื้อเช้า", "อาหารเช้า", "ข้าวเช้า"),
    _t("chili_paste", FOOD, "น้ำพริกที่ทำเก่งที่สุดคือน้ำพริกอะไร{q}", "น้ำพริก"),
    _t(
        "feast_cooking",
        FOOD,
        "เวลามีงานบุญ ใครเป็นคนทำกับข้าวเลี้ยงคน{q}",
        "ทำกับข้าวงาน",
        "เลี้ยงพระ",
        "โรงครัว",
    ),
    _t("market_food", FOOD, "ไปตลาดชอบซื้ออะไรติดมือกลับมา{q}", "ซื้อของ", "ตลาด"),
    _t("family_recipe", FOOD, "มีสูตรอาหารที่ได้จากแม่ไหม{q}", "สูตร", "แม่สอนทำ"),
    # ---- ครอบครัว
    _t("grandkids", FAMILY, "หลาน ๆ ตอนนี้โตกันแค่ไหนแล้ว{q}", "หลาน"),
    _t("kids_young", FAMILY, "ตอนลูก ๆ ยังเล็ก ใครซนที่สุด{q}", "ลูกยังเล็ก", "ลูกซน", "เลี้ยงลูก"),
    _t("family_visit", FAMILY, "ลูกหลานกลับมาเยี่ยมครั้งล่าสุดทำอะไรกันบ้าง{q}", "มาเยี่ยม", "กลับบ้าน"),
    _t("look_alike", FAMILY, "หลานคนไหนนิสัยเหมือนตัวเองที่สุด{q}", "นิสัยเหมือน", "เหมือนยาย", "เหมือนตา"),
    _t("siblings", FAMILY, "มีพี่น้องกี่คน ตอนเด็ก ๆ สนิทกับใครที่สุด{q}", "พี่น้อง"),
    _t("family_phone", FAMILY, "ลูกหลานโทรมาคุยเรื่องอะไรกันบ้าง{q}", "โทรมา", "วิดีโอคอล"),
    # ---- ภูมิปัญญา (telling only: น้องหลาน never advises medicine)
    _t("herbs", WISDOM, "ในบ้านปลูกพืชผักสมุนไพรอะไรไว้บ้าง{q}", "สมุนไพร", "ตะไคร้", "ใบเตย"),
    _t("weaving", WISDOM, "เคยสานตะกร้าหรือทอผ้าเองไหม{q}", "สาน", "ทอผ้า", "จักสาน"),
    _t("old_tools", WISDOM, "ของใช้สมัยก่อนที่ทำเองมีอะไรบ้าง{q}", "ของใช้", "ทำเอง"),
    _t("weather_signs", WISDOM, "สมัยก่อนดูยังไงว่าฝนจะตก{q}", "ดูฟ้า", "ฝนจะตก"),
    _t("teach_grandkids", WISDOM, "มีอะไรที่อยากสอนหลานให้ทำเป็นไหม{q}", "สอนหลาน"),
    # ---- ชุมชนและวัด
    _t("temple", COMMUNITY, "วัดใกล้บ้านชื่อวัดอะไร ไปบ่อยไหม{q}", "วัด", "ทำบุญ", "ใส่บาตร"),
    _t("neighbors", COMMUNITY, "เพื่อนบ้านที่สนิทที่สุดเป็นใคร{q}", "เพื่อนบ้าน"),
    _t("village_events", COMMUNITY, "ในหมู่บ้านช่วงนี้มีงานอะไรบ้าง{q}", "งานในหมู่บ้าน", "งานวัด", "ประชุม"),
    _t("old_friends", COMMUNITY, "เพื่อนสมัยเด็กยังได้เจอกันบ้างไหม{q}", "เพื่อนเก่า", "เพื่อนสมัยเด็ก"),
    _t(
        "seniors_club", COMMUNITY, "แถวบ้านมีชมรมผู้สูงอายุหรือที่ให้ไปนั่งคุยกันไหม{q}", "ชมรม", "ผู้สูงอายุ", "ศาลา"
    ),
    # ---- เพลงและความบันเทิง
    _t("luk_thung", FUN, "ชอบฟังเพลงลูกทุ่งของใคร{q}", "เพลง", "ลูกทุ่ง", "นักร้อง"),
    _t("tv_drama", FUN, "ช่วงนี้ดูละครเรื่องอะไรอยู่{q}", "ละคร", "ทีวี"),
    _t("likay", FUN, "สมัยก่อนเคยไปดูลิเกหรือหนังกลางแปลงไหม{q}", "ลิเก", "หนังกลางแปลง", "หมอลำ"),
    _t("boxing", FUN, "ชอบดูมวยหรือกีฬาอะไรไหม{q}", "มวย", "กีฬา", "ฟุตบอล"),
    _t("radio", FUN, "ชอบเปิดวิทยุฟังรายการอะไร{q}", "วิทยุ"),
    _t("sing", FUN, "เพลงที่ร้องได้ทั้งเพลงมีเพลงอะไรบ้าง{q}", "ร้องเพลง"),
    # ---- ต้นไม้และสัตว์
    _t("garden", NATURE, "หน้าบ้านปลูกต้นไม้อะไรไว้บ้าง{q}", "ต้นไม้", "ปลูก", "สวน"),
    _t("flowers", NATURE, "ชอบดอกไม้อะไรที่สุด{q}", "ดอกไม้"),
    _t("pets", NATURE, "ที่บ้านเลี้ยงสัตว์อะไรไว้บ้าง{q}", "หมา", "แมว", "ไก่", "เลี้ยงสัตว์"),
    _t("fruit_tree", NATURE, "มีต้นผลไม้ที่บ้านไหม ออกลูกหรือยัง{q}", "มะม่วง", "ผลไม้", "ออกลูก"),
    _t("birds", NATURE, "ตอนเช้า ๆ มีนกมาร้องแถวบ้านไหม{q}", "นก"),
    # ---- ความภูมิใจ
    _t("proudest", PRIDE, "เรื่องที่ภูมิใจที่สุดในชีวิตคือเรื่องอะไร{q}", "ภูมิใจ"),
    _t("hard_times", PRIDE, "ช่วงที่ลำบากที่สุด ผ่านมาได้ยังไง{q}", "ลำบาก", "สู้ชีวิต"),
    _t("advice", PRIDE, "ถ้าให้บอกหลานได้ 1 อย่าง อยากบอกเรื่องอะไร{q}", "คำสอน", "บอกหลาน"),
    _t("good_at", PRIDE, "คนในหมู่บ้านชอบมาขอให้ช่วยเรื่องอะไร{q}", "ขอให้ช่วย", "เก่งเรื่อง"),
    # ---- วันนี้
    _t("today_weather", TODAY, "อากาศวันนี้ที่บ้านเป็นยังไงบ้าง{q}", "อากาศ", "ฝนตก", "แดด"),
    _t("today_plan", TODAY, "บ่ายนี้ว่าจะทำอะไรต่อ{q}", "บ่ายนี้", "เดี๋ยวจะ"),
    _t("today_news", TODAY, "ช่วงนี้ในหมู่บ้านมีเรื่องอะไรน่าสนใจไหม{q}", "ข่าว", "เรื่องในหมู่บ้าน"),
    _t("morning", TODAY, "เช้านี้ตื่นมาทำอะไรเป็นอย่างแรก{q}", "ตื่นมา", "ตอนเช้า"),
    # ---- เทศกาลและฤดูกาล (by month, Bangkok time)
    _t("new_year", FESTIVAL, "ใกล้ปีใหม่แล้ว ปีใหม่ที่บ้านทำอะไรกันบ้าง{q}", "ปีใหม่", months=(12, 1)),
    _t(
        "cold_season",
        FESTIVAL,
        "ช่วงนี้อากาศเย็นลง ตอนเช้าหนาวไหม{q}",
        "หนาว",
        "อากาศเย็น",
        months=(11, 12, 1),
    ),
    _t("fathers_day", FESTIVAL, "ใกล้วันพ่อแล้ว ในหมู่บ้านจัดงานอะไรไหม{q}", "วันพ่อ", months=(12,)),
    _t("chinese_ny", FESTIVAL, "ตรุษจีนที่บ้านไหว้เจ้าหรือมีญาติมาหาไหม{q}", "ตรุษจีน", months=(1, 2)),
    _t("makha", FESTIVAL, "วันมาฆบูชาปกติไปเวียนเทียนที่วัดไหม{q}", "มาฆบูชา", "เวียนเทียน", months=(2, 3)),
    _t("hot_season", FESTIVAL, "หน้าร้อนแบบนี้ คลายร้อนกันยังไง{q}", "ร้อน", "หน้าร้อน", months=(3, 4, 5)),
    _t("songkran", FESTIVAL, "สงกรานต์สมัยก่อนเล่นน้ำกันยังไง{q}", "สงกรานต์", "รดน้ำดำหัว", months=(4,)),
    _t("visakha", FESTIVAL, "วันวิสาขบูชาที่วัดใกล้บ้านมีงานไหม{q}", "วิสาขบูชา", months=(5, 6)),
    _t(
        "rice_planting",
        FESTIVAL,
        "หน้าฝนเขาเริ่มทำนากันหรือยังแถวบ้าน{q}",
        "ดำนา",
        "หว่านข้าว",
        months=(5, 6, 7),
    ),
    _t(
        "rainy_season",
        FESTIVAL,
        "หน้าฝนแบบนี้ ที่บ้านฝนตกบ่อยไหม{q}",
        "หน้าฝน",
        "ฝนตก",
        months=(6, 7, 8, 9, 10),
    ),
    _t("lent", FESTIVAL, "เข้าพรรษาปีนี้ไปถวายเทียนที่วัดไหม{q}", "เข้าพรรษา", "แห่เทียน", months=(7, 8)),
    _t("mothers_day", FESTIVAL, "วันแม่ปีนี้ลูกหลานมาหาไหม{q}", "วันแม่", months=(8,)),
    _t(
        "end_of_lent",
        FESTIVAL,
        "ออกพรรษาที่วัดมีตักบาตรเทโวไหม{q}",
        "ออกพรรษา",
        "ตักบาตรเทโว",
        "กฐิน",
        months=(10,),
    ),
    _t("loy_krathong", FESTIVAL, "ลอยกระทงปีนี้ได้ทำกระทงเองไหม{q}", "ลอยกระทง", "กระทง", months=(11,)),
    _t("harvest", FESTIVAL, "ช่วงนี้เกี่ยวข้าวกันหรือยังแถวบ้าน{q}", "เกี่ยวข้าว", "ลงแขก", months=(11, 12)),
)


def _talked(calls: Sequence[CallResult]) -> str:
    """What the recent calls were about: the call topics and the อสม. summary, as one text."""
    out: list[str] = []
    for c in calls[:RECENT_CALLS]:
        a = c.analysis
        if a is None:
            continue
        out.extend(a.topics)
        out.append(a.summary_osm)
    return " ".join(out)


def used_recently(calls: Sequence[CallResult]) -> set[str]:
    """The topics talked about in the last 7 calls (newest first)."""
    text = _talked(calls)
    return {t.key for t in BANK if any(w in text for w in t.words)}


def liked_categories(calls: Sequence[CallResult]) -> Counter[str]:
    """How often each category came up lately: she likes to talk about these."""
    text = _talked(calls)
    return Counter(t.category for t in BANK if any(w in text for w in t.words))


def _avoided(t: Topic, avoid: Sequence[str]) -> bool:
    return any(a and (a in t.ask or any(a in w or w in a for w in t.words)) for a in avoid)


def pick(
    calls: Sequence[CallResult],
    now: datetime,
    avoid: Sequence[str] = (),
    seed: str = "",
    k: int = IDEAS_PER_CALL,
) -> list[Topic]:
    """k topic ideas for this call: a festival of the month first (if one is fresh), then one per
    category, the categories she likes first. Same elder + same day = same ideas (seeded)."""
    month = now.astimezone(BANGKOK).month
    day = now.astimezone(BANGKOK).date().isoformat()
    # not for security: the same ideas all day for one elder
    rng = random.Random(int(hashlib.sha256(f"{seed}{day}".encode()).hexdigest()[:12], 16))  # noqa: S311
    used = used_recently(calls)
    fresh = [
        t
        for t in BANK
        if t.key not in used and not _avoided(t, avoid) and (not t.months or month in t.months)
    ]
    rng.shuffle(fresh)
    liked = liked_categories(calls)
    out: list[Topic] = []
    festivals = [t for t in fresh if t.months]
    if festivals:
        out.append(festivals[0])
    rest = sorted(
        (t for t in fresh if not t.months), key=lambda t: -liked[t.category]
    )  # stable: shuffled within a category weight
    for t in rest:
        if len(out) >= k:
            break
        if all(t.category != o.category for o in out):
            out.append(t)
    return out


def as_profile(topics: Sequence[Topic], q: str) -> list[dict[str, str]]:
    """The ideas as the agent profile carries them."""
    return [
        {"category": t.category, "ask": t.ask.format(q=q), "words": " ".join(t.words)}
        for t in topics
    ]
