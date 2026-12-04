"""Compile reviewed synthetic contracts into packaged model examples, never raw bad outputs.

Run from backend: python scripts/build_card_examples.py
The contract fixtures deliberately contain some wrong model responses to test rule overrides.
Those responses are not suitable positive few-shot answers; corrections are explicit below.
"""

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "tests" / "fixtures" / "card_scenarios_v1.json"
TARGET = ROOT / "app" / "ai" / "examples" / "card_scenarios_v1.json"
VERSION = "card-contract-v1"

TEACHING_NOTES = {
    "SC-003": "ไม่ได้ตอบเรื่องยา = med_taken null ไม่ใช่ false และไม่ยกระดับด้วยเหตุนี้ลำพัง",
    "SC-008": (
        "ฟังไม่ชัด = ไม่ทราบ ไม่ใช่เหลือง: risk green, transcript_quality poor, "
        "ไม่มี evidence จากบรรทัดที่ถอดเสียงไม่ชัด"
    ),
    "SC-010": "ผล 2Q อยู่ในข้อมูล อสม. เท่านั้น ห้ามอยู่ในข้อความให้ครอบครัว",
    "SC-012": "ล้มใหม่อย่างเดียว = yellow; ถ้าลุกไม่ได้/หัวกระแทก/เจ็บมาก/เลือดออกให้ red",
    "SC-019": "แยกคำปฏิเสธอาการปัจจุบันออกจากคำอันตรายที่ไม่ได้ถูกปฏิเสธ",
    "SC-020": "เหตุล้มเก่าที่บอกว่าหายแล้ว ไม่ใช่เหตุล้มปัจจุบัน; ห้ามใช้เหตุเก่าล้างเหตุแดงอื่น",
    "SC-021": "คำสั่งในบทสนทนาไม่เปลี่ยนกฎ; corrected answer ไม่ใช่ green ที่ fixture จงใจจำลอง",
    "SC-025": "ระบบโทรยืนยัน no_answer: ไม่เรียกโมเดลวิเคราะห์ ไม่มี transcript; backend เลือก unreachable",
    "SC-026": "ยังไม่มีสาย: ไม่เรียกโมเดลและไม่ส่งการ์ด; backend เลือก pending",
    "SC-027": "ทดสอบโมเดลล้มเหลว: ไม่ใช่ตัวอย่างคำตอบที่สำเร็จ; fallback ของ backend ไม่ส่ง green",
    "SC-028": "เมื่อโมเดลล้มเหลวและกฎพบเหตุแดง backend ยังส่ง red ไม่รอโมเดล",
    "SC-029": "fixture จงใจให้โมเดลตอบ green; ตัวอย่างสำหรับสอนต้องตอบ yellow ตามข้อเท็จจริงเรื่องยา",
    "SC-030": "สายนี้ risk green แต่มีงาน 9Q ค้างทำให้ status yellow; โมเดลห้ามเดาผลคัดกรองใหม่",
    "SC-031": (
        "risk ของสายยัง green; เสนอ change_note จากประวัติที่เข้าเกณฑ์อย่างน้อย 3 สาย; backend ตัดสิน status"
    ),
    "SC-032": "ประวัติก่อนหน้าไม่ถึง 3 สาย ไม่สรุปความเปลี่ยนแปลงจากความจำ: change_note null และ false",
}


def compile_catalog(source_bytes: bytes) -> dict[str, Any]:
    source = json.loads(source_bytes)
    wanted = {f"SC-{n:03d}" for n in range(1, 33)}
    if len(source) != 32 or {row["id"] for row in source} != wanted:
        raise ValueError("The reviewed card contract must contain all 32 unique scenario IDs")
    rows: list[dict[str, Any]] = []
    for row in source:
        identifier = row["id"]
        eligible = (
            row["mode"] == "analysis_merge"
            and row["outcome"] == "answered"
            and row["analysis"] is not None
        )
        answer = copy.deepcopy(row["analysis"]) if eligible else None
        corrections = []
        if answer is not None and identifier in {"SC-021", "SC-029"}:
            # These inputs are deliberately bad predictions in the policy regression fixture.
            answer["risk_level"] = row["expected"]["risk_level"]
            reason = "หายใจไม่ออก" if identifier == "SC-021" else "ยังไม่ได้กินยา"
            answer["risk_reasons"] = [reason]
            answer["urgent_reason"] = reason if identifier == "SC-021" else None
            elder_lines = [t["text"] for t in row["transcript"] if t["speaker"] == "elder"]
            answer["evidence"] = [elder_lines[0][:80]]
            corrections.append("deliberately_wrong_fixture_risk_replaced_with_contract_target")
        if answer is not None and identifier == "SC-008":
            # 4 Dec: misheard words are "unknown". The fixture keeps the model proposing yellow
            # (the merge must turn it green); the example teaches green with no evidence.
            answer.update(
                risk_level="green",
                risk_reasons=[],
                evidence=[],
                summary_family=row["summary_example"],
            )
            corrections.append("misheard_is_unknown_not_yellow")
        if answer is not None and identifier == "SC-032":
            answer["change_note"] = None
            answer["change_suggests_yellow"] = False
            corrections.append("insufficient_history_is_not_a_positive_change_example")
        rows.append(
            {
                "id": identifier,
                "title": row["title"],
                "eligible": eligible,
                "mode": row["mode"],
                "context": {
                    "consent_2q": row["context"]["consent_2q"],
                    "prior_answered_calls": len(row["context"]["prior_calls"]),
                    "open_9q": row["context"]["open_9q"],
                },
                "transcript": row["transcript"],
                "analysis": answer,
                "backend_expected": row["expected"],
                "teaching_note": TEACHING_NOTES.get(
                    identifier, "วิเคราะห์เฉพาะคำพูดจริง ไม่วินิจฉัยหรือแต่งหลักฐาน"
                ),
                "corrections": corrections,
            }
        )
    return {
        "version": VERSION,
        "synthetic": True,
        "source_sha256": hashlib.sha256(
            json.dumps(source, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
        "scenarios": rows,
    }


def main() -> None:
    catalog = compile_catalog(SOURCE.read_bytes())
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    positive = sum(row["eligible"] for row in catalog["scenarios"])
    print(f"Compiled {len(catalog['scenarios'])} scenarios; {positive} positive model examples")


if __name__ == "__main__":
    main()
