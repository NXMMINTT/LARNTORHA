"""Every dialect lexicon example is caught by the safety rules (§00.3 phase 6)."""

from pathlib import Path

from app.domain.red_flags import load_dialects
from scripts.eval_dialects import run


def test_every_example_is_caught_and_negations_are_not_red() -> None:
    rows, fails = run()
    assert fails == []
    assert {r["words"] for r in rows} == {10}  # 10 sample words per region until the full lexicon


def test_a_broken_or_unknown_entry_never_removes_a_rule(tmp_path: Path) -> None:
    (tmp_path / "bad.json").write_text("{not json", encoding="utf-8")
    (tmp_path / "x.json").write_text(
        '{"region": "x", "terms": [{"word": "คำใหม่", "label": "ไม่มีป้ายนี้", "level": "red"},'
        ' {"word": "", "label": "เจ็บหน้าอก", "level": "red"}]}',
        encoding="utf-8",
    )
    assert load_dialects(tmp_path) == {"x": 0}
