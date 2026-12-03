"""Packaged synthetic examples for post-call analysis; never a replacement for card policy.

All 32 contracts are packaged. Only successful answered-call examples are eligible for the
model prompt; no-answer/pending/failure cases remain backend paths. At most four relevant
examples are sent, bounded by serialized characters. Current transcript evidence must still
come from the current elder, not from these examples.
"""

import json
from collections.abc import Mapping, Sequence
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.ai.example_selection import select_examples
from app.domain.models import TranscriptTurn, compose_thai

CATALOG_PATH = Path(__file__).parent / "examples" / "card_scenarios_v1.json"
CATALOG_VERSION = "card-contract-v1"
MAX_EXAMPLES = 4
MAX_EXAMPLE_CHARS = 6500

EXAMPLE_GUIDANCE = """\
ข้อตกลงการวิเคราะห์เพื่อสร้างการ์ด:
- ตัวอย่าง JSON ต่อไปนี้เป็นข้อมูลสมมติสำหรับอ้างอิง ไม่ใช่ข้อเท็จจริงของผู้สูงอายุในสายปัจจุบัน
- อ่าน transcript ปัจจุบันเอง ห้ามคัดลอก evidence เรื่องราว หรือข้อเท็จจริงจากตัวอย่างมาตอบ
- คืนเฉพาะข้อมูล record_call_analysis ตาม schema เดิม ห้ามคืน status, card_kind หรือสั่งส่งการ์ดเอง
- risk_level เป็นของสายนี้; backend รวมประวัติ งานค้าง และ consent แล้วเลือก status/card_kind
- risk green อาจมี status yellow เพราะงาน 9Q ค้างหรือความเปลี่ยนแปลงจากประวัติ ไม่ใช่เหตุให้โมเดลเปลี่ยน risk เอง
- change_suggests_yellow ใช้เมื่อมีอย่างน้อย 3 สายก่อนหน้าที่เข้าเกณฑ์และเห็นการเปลี่ยนแปลงชัดจริง
  ถ้าประวัติไม่พอ ให้ change_note null และ change_suggests_yellow false โดยไม่เดาความเปลี่ยนแปลง
- การไม่ตอบเรื่องยาให้ med_taken null ไม่ใช่ false; ข้อความครอบครัวห้ามผลคัดกรอง ชื่อยา ขนาดยา หรือเดาโรค
- แยกเหตุเก่าที่ระบุว่าหายแล้วออกจากเหตุปัจจุบัน คำปฏิเสธหรือเหตุเก่าห้ามล้างเหตุแดงอื่น
- no_answer/ยังไม่มีสาย/โมเดลล้มเหลวเป็นทางจัดการของ backend ไม่ใช่เหตุให้สร้างบทสนทนาหรือคำตอบขึ้นมา
ตัวอย่างที่เกี่ยวข้อง (backend_expected เป็นผลของกฎ backend ไม่ใช่ field ให้โมเดลส่ง):
"""


@lru_cache(maxsize=1)
def load_catalog() -> tuple[dict[str, Any], ...]:
    document = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    rows = document["scenarios"]
    if (
        document.get("version") != CATALOG_VERSION
        or document.get("synthetic") is not True
        or len(rows) != 32
        or {row["id"] for row in rows} != {f"SC-{n:03d}" for n in range(1, 33)}
    ):
        raise ValueError("Invalid or incomplete packaged card-scenario catalog")
    return tuple(rows)


def select_card_examples(
    turns: Sequence[TranscriptTurn],
    *,
    consent_2q: bool,
    prior_calls: int,
    exclude_ids: Sequence[str] = (),
) -> list[Mapping[str, Any]]:
    # Retrieval is only a prompt aid, never a risk classifier. Rank by the elder's own text,
    # not an AI question or another speaker's attempt to influence selection.
    query = compose_thai("\n".join(t.text for t in turns if t.speaker == "elder"))
    candidates = []
    for row in load_catalog():
        if not row["eligible"]:
            continue
        text = "\n".join(t["text"] for t in row["transcript"] if t["speaker"] == "elder")
        candidates.append(
            {
                "id": row["id"],
                "text": compose_thai(text),
                "context": row["context"],
                "transcript": row["transcript"],
                "response": row["analysis"],
                "backend_expected": row["backend_expected"],
                "teaching_note": row["teaching_note"],
            }
        )
    return select_examples(
        candidates,
        query,
        limit=MAX_EXAMPLES,
        max_chars=MAX_EXAMPLE_CHARS,
        context={"consent_2q": consent_2q, "prior_answered_calls": min(prior_calls, 7)},
        exclude_ids=exclude_ids,
    )


def render_card_examples(
    turns: Sequence[TranscriptTurn], *, consent_2q: bool, prior_calls: int
) -> str:
    examples = select_card_examples(turns, consent_2q=consent_2q, prior_calls=prior_calls)
    return EXAMPLE_GUIDANCE + json.dumps(examples, ensure_ascii=False, separators=(",", ":"))
