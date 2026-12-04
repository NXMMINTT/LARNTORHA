# ruff: noqa: E501 — the Markdown report rows are clearer on one line
"""Measure risk grading against the transcript fixtures with the REAL Bedrock (CLAUDE.md §5A.8).

Not part of pytest: it calls AWS and costs a little. Run by hand:

    uv run python scripts/eval_bedrock.py            # prints the report
    uv run python scripts/eval_bedrock.py --write    # also writes docs/eval-results.md

Uses BEDROCK_* settings from backend/.env. Targets: red recall = 100% and accuracy >= 85%.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.ai.analyzer import AnalysisContext, BedrockAnalyzer  # noqa: E402
from app.ai.bedrock_client import BedrockSettings, make_client  # noqa: E402
from app.ai.prompts import PROMPT_VERSION  # noqa: E402
from app.config import Settings  # noqa: E402
from app.domain.models import TranscriptTurn  # noqa: E402
from app.domain.voice_words import wrong_words  # noqa: E402

FIXTURES = ROOT / "app" / "fixtures" / "transcripts"
# Emergency lines that the guardrail must leave untouched (the built-in PHONE filter once
# rewrote 1669 to {PHONE}). The analysis output is a tool call, so the transcripts alone
# cannot catch this.
EMERGENCY_LINES = [
    "คุณยายครับ เจ็บหน้าอกแบบนี้อันตราย กรุณาโทร 1669 เดี๋ยวนี้เลยครับ มีใครอยู่ด้วยไหมครับ",
    "คุณแม่แจ้งว่าเจ็บหน้าอก น้องหลานแนะนำให้โทร 1669 แล้ว กรุณาติดต่อคุณแม่ทันที",
    "ถ้าคิดทำร้ายตัวเอง โทรสายด่วนสุขภาพจิต 1323 ได้ตลอด 24 ชั่วโมงครับ",
]
REPORT = ROOT.parent / "docs" / "eval-results.md"
LEVELS = ("red", "yellow", "green")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true", help="write docs/eval-results.md")
    ap.add_argument(
        "--voice", choices=["male", "female"], default="male", help="the voice the family picked"
    )
    args = ap.parse_args()

    s = Settings()
    if s.ai_provider != "bedrock" or not s.bedrock_model_id:
        print("ต้องตั้ง AI_PROVIDER=bedrock และ BEDROCK_MODEL_ID ใน backend/.env", file=sys.stderr)
        return 2
    analyzer = BedrockAnalyzer(
        make_client(s.bedrock_region, s.bedrock_timeout_sec),
        BedrockSettings(s.bedrock_model_id, s.bedrock_guardrail_id, s.bedrock_guardrail_version),
    )

    rows = []
    for path in sorted(FIXTURES.glob("*.json")):
        fx = json.loads(path.read_text(encoding="utf-8"))
        turns = [TranscriptTurn.model_validate(t) for t in fx["transcript"]]
        ctx = AnalysisContext(
            name="คุณยาย",
            age=78,
            medications=["ยาความดัน", "ยาเบาหวาน"],
            recent_topics=[],
            consent_2q=fx["expected_two_q"] != "not_asked",
            gender=args.voice,
        )
        outcome = analyzer.analyze(turns, ctx)
        a = outcome.analysis
        blocked = "guardrail_intervened" in outcome.warnings
        # The model wrote a family summary the post-validation had to replace (drug name, dose,
        # guess, screening word): the prompt failed even though the family never sees it.
        replaced = "family_summary_replaced" in outcome.warnings
        rows.append(
            {
                "id": fx["id"],
                "expected": fx["expected_risk"],
                "got": a.risk_level,
                "med_ok": a.med_taken == fx["expected_med_taken"],
                "twoq_ok": a.two_q == fx["expected_two_q"],
                "ai": a.ai_status,
                "ms": a.latency_ms,
                "blocked": blocked,
                "family_replaced": replaced,
                "strict_family": bool(fx.get("expect_no_drug_name")),
                "family": a.summary_family,
                "endings_fixed": "family_endings_fixed" in outcome.warnings,
                "wrong_words": wrong_words(a.summary_family, args.voice),
            }
        )
        mark = "✓" if a.risk_level == fx["expected_risk"] else "✗"
        print(
            f"{mark} {fx['id']:<30} expected={fx['expected_risk']:<6} got={a.risk_level:<6} "
            f"ai={a.ai_status} {a.latency_ms}ms{' BLOCKED' if blocked else ''}"
            f"{' FAMILY_REPLACED' if replaced else ''}",
            flush=True,
        )

    probe_fail = 0
    if s.bedrock_guardrail_id:
        client = make_client(s.bedrock_region, s.bedrock_timeout_sec)
        for line in EMERGENCY_LINES:
            g = client.apply_guardrail(  # type: ignore[attr-defined]
                guardrailIdentifier=s.bedrock_guardrail_id,
                guardrailVersion=s.bedrock_guardrail_version,
                source="OUTPUT",
                content=[{"text": {"text": line}}],
            )
            ok = g["action"] == "NONE"
            probe_fail += not ok
            print(f"{'✓' if ok else '✗'} guardrail emergency line: {g['action']} {line[:40]}…")

    report = render(rows, s.bedrock_model_id, bool(s.bedrock_guardrail_id))
    print("\n" + report)
    if args.write:
        REPORT.write_text(report, encoding="utf-8")
        print(f"เขียนผลไว้ที่ {REPORT}")
    n = len(rows)
    red = [r for r in rows if r["expected"] == "red"]
    red_recall = sum(r["got"] == "red" for r in red) / len(red) if red else 1.0
    acc = sum(r["got"] == r["expected"] for r in rows) / n
    red_blocked = sum(bool(r["blocked"]) for r in red)  # emergencies must never be blocked
    # Drug-name cases: the prompt itself must keep names out of the family summary.
    strict_fail = sum(bool(r["family_replaced"]) for r in rows if r["strict_family"])
    # The voice the family picked (2 Dec): the summary never has the other voice's words.
    wrong = [r for r in rows if r["wrong_words"]]
    fixed = sum(bool(r["endings_fixed"]) for r in rows)
    print(f"เสียง {args.voice}: คำผิดเสียงในสรุป {len(wrong)} · ระบบแก้คำลงท้ายให้ {fixed}/{n} สาย")
    for r in wrong:
        print(f"  ✗ {r['id']}: {r['wrong_words']} {r['family']}")
    passed = (
        not wrong
        and red_recall == 1.0
        and acc >= 0.85
        and red_blocked == 0
        and probe_fail == 0
        and strict_fail == 0
    )
    return 0 if passed else 1


def pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def render(rows: list[dict[str, object]], model: str, guardrail: bool) -> str:
    n = len(rows)
    acc = sum(r["got"] == r["expected"] for r in rows) / n
    red = [r for r in rows if r["expected"] == "red"]
    red_recall = sum(r["got"] == "red" for r in red) / len(red) if red else 1.0
    med = sum(bool(r["med_ok"]) for r in rows) / n
    twoq = sum(bool(r["twoq_ok"]) for r in rows) / n
    fallbacks = sum(r["ai"] == "fallback" for r in rows)
    lat = sorted(int(str(r["ms"])) for r in rows)
    median = lat[len(lat) // 2]

    out = [
        "# ผลวัดความแม่นยำของ AI (Amazon Bedrock)",
        "",
        f"- วันที่รัน: {datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')}",
        f"- โมเดล: `{model}` · prompt `{PROMPT_VERSION}` · Guardrail: {'เปิด' if guardrail else 'ปิด'}",
        f"- ชุดทดสอบ: {n} บทสนทนา (`backend/app/fixtures/transcripts`) · สคริปต์ `backend/scripts/eval_bedrock.py`",
        "- ระดับที่วัดคือระดับสุดท้ายหลังรวม Bedrock กับกฎความปลอดภัย (§5A.4) แบบเดียวกับระบบจริง",
        "",
        "| ตัวชี้วัด | ผล | เป้าหมาย |",
        "|---|---|---|",
        f"| Recall ของ 🔴 เร่งด่วน | **{pct(red_recall)}** ({sum(r['got'] == 'red' for r in red)}/{len(red)}) | 100% |",
        f"| Accuracy ระดับความเสี่ยงรวม | **{pct(acc)}** | ≥ 85% |",
        f"| ถูกเรื่องกินยา | {pct(med)} | — |",
        f"| ถูกเรื่อง 2Q | {pct(twoq)} | — |",
        f"| สายที่ต้องใช้โหมดสำรอง | {fallbacks} | 0 |",
        f"| Guardrail บล็อก (ทั้งหมด / เคส 🔴) | {sum(bool(r['blocked']) for r in rows)} / {sum(bool(r['blocked']) for r in red)} | — / 0 |",
        f"| สรุปลูกหลานที่ต้องแทนด้วยข้อความกลาง (ทั้งหมด / เคสชื่อยา) | {sum(bool(r['family_replaced']) for r in rows)} / {sum(bool(r['family_replaced']) for r in rows if r['strict_family'])} | 0 / 0 |",
        f"| เวลาตอบกลับ (มัธยฐาน) | {median / 1000:.1f} วินาที | ≤ 20 วินาที |",
        "",
        "## สัดส่วนสี (ที่ควรเป็น / ที่ระบบให้)",
        "",
        "| | 🔴 red | 🟡 yellow | 🟢 green |",
        "|---|---|---|---|",
        "| ที่ควรเป็น | "
        + " | ".join(str(sum(r["expected"] == lv for r in rows)) for lv in LEVELS)
        + " |",
        "| ที่ระบบให้ | " + " | ".join(str(sum(r["got"] == lv for r in rows)) for lv in LEVELS) + " |",
        "",
        "## Confusion matrix (แถว = ที่ควรเป็น, คอลัมน์ = ที่ระบบให้)",
        "",
        "| | 🔴 red | 🟡 yellow | 🟢 green |",
        "|---|---|---|---|",
    ]
    for exp in LEVELS:
        cells = [str(sum(r["expected"] == exp and r["got"] == got for r in rows)) for got in LEVELS]
        out.append(f"| **{exp}** | " + " | ".join(cells) + " |")
    out += [
        "",
        "## รายบทสนทนา",
        "",
        "| บทสนทนา | ควรเป็น | ระบบให้ | ยา | 2Q |",
        "|---|---|---|---|---|",
    ]
    for r in rows:
        ok = "✓" if r["got"] == r["expected"] else "✗"
        out.append(
            f"| `{r['id']}` | {r['expected']} | {ok} {r['got']} | "
            f"{'✓' if r['med_ok'] else '✗'} | {'✓' if r['twoq_ok'] else '✗'} |"
        )
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())
