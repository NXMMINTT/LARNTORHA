"""Dialect lexicon eval (§00.3 phase 6): every example sentence must be caught at its level by the
safety rules, and every negated example must not be red. Deterministic, no AWS.

    uv run python scripts/eval_dialects.py            # table per region
    uv run python scripts/eval_dialects.py --write    # also docs/dialect-eval.md
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.domain.models import TranscriptTurn
from app.domain.red_flags import DIALECTS_DIR, check_transcript


def check(text: str) -> tuple[str, list[str]]:
    r = check_transcript([TranscriptTurn(speaker="elder", text=text)])
    return r.risk, r.flags


def run() -> tuple[list[dict[str, object]], list[str]]:
    rows, fails = [], []
    for f in sorted(DIALECTS_DIR.glob("*.json")):
        doc = json.loads(f.read_text(encoding="utf-8"))
        ok = total = 0
        for t in doc["terms"]:
            total += 1
            risk, flags = check(t["example"])
            good = risk == t["level"] or (t["level"] == "yellow" and risk == "red")
            good = good and t["label"] in flags
            neg = t.get("negated_example")
            if neg:
                total += 1
                nrisk, _ = check(neg)
                if nrisk != "red":
                    ok += 1
                else:
                    fails.append(f"{doc['region']}: ปฏิเสธแล้วยังแดง: {neg}")
            if good:
                ok += 1
            else:
                fails.append(f"{doc['region']}: {t['word']} → {risk} {flags} ({t['example']})")
        rows.append(
            {
                "region": doc["name"],
                "words": len(doc["terms"]),
                "checks": total,
                "ok": ok,
                "reviewed": doc.get("reviewed", False),
            }
        )
    return rows, fails


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    rows, fails = run()
    lines = ["| ภาค | คำ | ตรวจ | ผ่าน | คนในพื้นที่ตรวจแล้ว |", "|---|---:|---:|---:|---|"]
    for r in rows:
        seen = "✓" if r["reviewed"] else "— รอตรวจ"
        lines.append(f"| {r['region']} | {r['words']} | {r['checks']} | {r['ok']} | {seen} |")
    out = "\n".join(lines) + (
        "\n\nไม่ผ่าน:\n" + "\n".join(f"- {x}" for x in fails) if fails else "\n\nผ่านทุกข้อ"
    )
    print(out)
    if a.write:
        Path(__file__).resolve().parent.parent.parent.joinpath("docs/dialect-eval.md").write_text(
            "# ผลตรวจคลังคำภาษาถิ่น (กฎความปลอดภัย)\n\n"
            "สร้างด้วย `backend/scripts/eval_dialects.py` · ทุกประโยคตัวอย่างต้องถูกจับที่ระดับของคำนั้น "
            "และรูปปฏิเสธต้องไม่เป็นแดง\n\n" + out + "\n",
            encoding="utf-8",
        )
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
