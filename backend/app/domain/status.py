"""Status policy (CLAUDE.md §5). Pure functions only."""

from collections.abc import Sequence
from dataclasses import dataclass, field

from app.domain.line_cards import thai_date
from app.domain.models import CallResult, CardKind, ElderStatus, NineQTask

GREEN_DEFAULT = "ไม่พบสัญญาณผิดปกติในสายนี้"
UNCLEAR_NOTE = "บางช่วงฟังไม่ชัด"
NINEQ_REASON = "2Q ผลบวก — รอ อสม. ประเมิน 9Q"  # dashboard only, never to family
STATUS_ORDER: dict[ElderStatus, int] = {
    "red": 0,
    "yellow": 1,
    "unreachable": 2,
    "green": 3,
    "pending": 4,
}
CARD_FOR_STATUS: dict[ElderStatus, CardKind | None] = {
    "red": "red",
    "unreachable": "unreachable",
    "yellow": "followup",
    "green": "green",
    "pending": None,
}


@dataclass
class StatusResult:
    status: ElderStatus
    reasons: list[str] = field(default_factory=list)
    latest_call: CallResult | None = None
    resolved: bool = False
    # an older red call still waiting for the อสม. ("ติดตามแล้ว" goes on this call)
    followup_call: CallResult | None = None


def _med_taken(call: CallResult) -> bool | None:
    return call.med_taken if call.outcome == "answered" else None


def missed_med_streak(calls_newest_first: Sequence[CallResult]) -> int:
    n = 0
    for c in calls_newest_first:
        taken = _med_taken(c)
        if taken is None:
            continue
        if taken:
            break
        n += 1
    return n


CHANGE_MIN_HISTORY = 3


def enough_history(calls_newest_first: Sequence[CallResult]) -> bool:
    earlier = [c for c in calls_newest_first[1:8] if c.outcome == "answered" and c.analysis]
    return len(earlier) >= CHANGE_MIN_HISTORY


def _is_red(call: CallResult) -> bool:
    a = call.analysis
    return a is not None and (a.risk_level == "red" or bool(a.urgent_reason))


def _red_why(call: CallResult) -> str:
    a = call.analysis
    if a is None:
        return "พบสัญญาณอันตราย"
    return a.urgent_reason or (a.risk_reasons[0] if a.risk_reasons else "พบสัญญาณอันตราย")


def open_red(calls_newest_first: Sequence[CallResult]) -> CallResult | None:
    """The most recent earlier red call, if the อสม. has not marked it "ติดตามแล้ว" yet."""
    for c in calls_newest_first[1:]:
        if _is_red(c):
            return c if c.resolved_at is None else None
    return None


def compute_status(
    calls_newest_first: Sequence[CallResult],
    open_tasks: Sequence[NineQTask],
    keep_red: bool = False,
) -> StatusResult:
    """keep_red (the อสม. views, 5 Dec review): a red stays red until the อสม. presses
    "ติดตามแล้ว", even if a later call sounds fine (a stroke-like call, then a misheard green
    call the next day). Cards per call do not use it: each card says what that call found."""
    if not calls_newest_first:
        return StatusResult("pending", ["ยังไม่มีสายแรก"])
    latest = calls_newest_first[0]
    resolved = latest.resolved_at is not None
    a = latest.analysis

    if _is_red(latest):
        return StatusResult("red", [f"{_red_why(latest)} — แนะนำ 1669 แล้ว"], latest, resolved)

    held = open_red(calls_newest_first) if keep_red else None
    if held is not None:
        why = f"{_red_why(held)} — เมื่อ {thai_date(held.started_at)} ยังรอ อสม. ติดตาม"
        return StatusResult("red", [why], latest, False, followup_call=held)

    if latest.outcome == "no_answer":
        return StatusResult("unreachable", ["ไม่รับสาย 2 ครั้ง — ยังติดต่อไม่ได้"], latest, resolved)

    reasons: list[str] = []
    if a is not None and a.risk_level == "yellow":
        reasons.extend(a.risk_reasons or ["ควรติดตาม"])
    # 4 Dec (มายมิ้น): a misheard call is "unknown", not a sign of trouble: it is green with a
    # note (below), never yellow by itself. Yellow needs something the elder said clearly.
    streak = missed_med_streak(calls_newest_first)
    if streak >= 3:
        reasons.append(f"ลืมยาติดกัน {streak} วัน")
    if open_tasks:
        reasons.append(NINEQ_REASON)
    if (
        a is not None
        and a.change_suggests_yellow
        and a.change_note
        and enough_history(calls_newest_first)
    ):
        # §00.7 (AloneAssist): the AI only suggests "สังเกตว่า…"; this rule decides (≥ 3 earlier
        # answered calls in the last 7, so a first or second call can never trigger it).
        note = a.change_note if a.change_note.startswith("สังเกต") else f"สังเกตว่า{a.change_note}"
        reasons.append(note)
    unique = list(dict.fromkeys(reasons))
    if unique:
        return StatusResult("yellow", unique, latest, resolved)
    green = [latest.summary or GREEN_DEFAULT]
    if a is not None and a.listen_note and a.listen_note not in green[0]:
        green.append(a.listen_note)
    elif latest.outcome == "unclear" and (a is None or not a.listen_note):
        green.append(UNCLEAR_NOTE)
    return StatusResult("green", green, latest, resolved)


_LEADING_VOWELS = "เแโใไ"


def thai_sort_key(name: str) -> str:
    """Approximate Thai dictionary order: leading vowels sort after their consonant."""
    chars = list(name)
    i = 0
    while i < len(chars) - 1:
        if chars[i] in _LEADING_VOWELS:
            chars[i], chars[i + 1] = chars[i + 1], chars[i]
            i += 2
        else:
            i += 1
    return "".join(chars)


def dashboard_sort_key(status: ElderStatus, resolved: bool, name: str) -> tuple[int, int, str]:
    return (STATUS_ORDER[status], int(resolved), thai_sort_key(name))
