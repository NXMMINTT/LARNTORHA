"""Family (guardian) dashboard: the family-safe view of a linked elder.

Same rules as the family LINE card (CLAUDE.md §0, §8): no 2Q/9Q, no risk reasons, no evidence
from the transcript, no อสม. summary and no mood. Only summary_family, status and medication.
"""

from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from app.domain.models import CallResult, Elder
from app.domain.status import CARD_FOR_STATUS, compute_status
from app.repo.base import Repo
from app.services.dashboard import bangkok_date

DayLevel = Literal["green", "followup", "red", "unreachable"]
SELF_HARM_SUMMARY = "มีเรื่องที่ต้องการความช่วยเหลือเร่งด่วน กรุณาติดต่อคุณ{name}ทันที"
UNCLEAR_SUMMARY = "วันนี้ฟังไม่ชัดจนสรุปไม่ได้"
LEVEL_RANK: dict[DayLevel, int] = {"red": 3, "followup": 2, "unreachable": 1, "green": 0}


def linked_elders(repo: Repo, line_user_id: str) -> list[Elder]:
    """Elders this LINE account is a guardian of, with consent (2) to family summaries."""
    out: list[Elder] = []
    for g in repo.list_guardians_by_line_user(line_user_id):
        e = repo.get_elder(g.elder_id)
        if e is not None and e.consents.family_summary:
            out.append(e)
    return out


def _level(c: CallResult) -> DayLevel:
    if c.outcome == "no_answer":
        return "unreachable"
    a = c.analysis
    if a is not None and a.risk_level == "red":
        return "red"
    if a is None or a.risk_level == "yellow" or c.outcome == "unclear":
        return "followup"
    return "followup" if a.transcript_quality == "poor" else "green"


def _summary(c: CallResult, elder: Elder) -> str | None:
    a = c.analysis
    if c.outcome == "no_answer":
        return "โทรแล้ว 2 ครั้ง แต่ยังไม่มีผู้รับสาย"
    if a is None:
        return UNCLEAR_SUMMARY
    if a.self_harm:  # never show transcript wording for this case (§8)
        return SELF_HARM_SUMMARY.format(name=elder.name)
    if c.outcome == "unclear" or a.transcript_quality == "poor":
        return UNCLEAR_SUMMARY
    return a.summary_family


HISTORY_DAYS = 7


def _entry(c: CallResult, elder: Elder) -> dict[str, Any]:
    level = _level(c)
    a = c.analysis
    return {
        "date": bangkok_date(c.started_at),
        "started_at": c.started_at.isoformat(),
        "duration_sec": c.duration_sec,
        "level": level,
        "summary": _summary(c, elder),
        # "วันนี้เล่าว่า…": already through the family filter, green calls only (§00.7)
        "good_moment": a.good_moment if a is not None and level == "green" else None,
        "med_taken": c.med_taken if c.outcome == "answered" else None,
        "ai_summary": a is not None and a.ai_status == "ok",
        "acknowledged": c.acknowledged_at is not None,
    }


def elder_view(repo: Repo, elder: Elder, now: datetime | None = None) -> dict[str, Any]:
    """One linked elder for the family dashboard: status today, the last 7 days (one entry per
    day, the most serious call of the day; days without a call are "none") and the day list.
    Never medicine names (§00.2), 2Q/9Q, reasons, evidence, the อสม. summary or the transcript."""
    now = now or datetime.now(UTC)
    calls = repo.list_calls(elder.id, 200)
    st = compute_status(calls[:14], repo.list_open_tasks(elder.id))
    by_day: dict[str, CallResult] = {}
    for c in calls:  # newest first: keep the most serious call of each day
        k = bangkok_date(c.started_at)
        if k not in by_day or LEVEL_RANK[_level(c)] > LEVEL_RANK[_level(by_day[k])]:
            by_day[k] = c
    today = bangkok_date(now)
    week = [bangkok_date(now - timedelta(days=i)) for i in range(HISTORY_DAYS)]
    history = [
        _entry(by_day[d], elder) if d in by_day else {"date": d, "level": "none"} for d in week
    ]
    osm = repo.get_osm(elder.osm_id) if elder.osm_id else None
    times = sorted({t for m in elder.medications for t in m.times})
    return {
        "elder": {
            "id": elder.id,
            "name": elder.name,
            "age": elder.age,
            "call_time": elder.call_time,
            "plan": elder.plan,
            # Times only: the family page never shows medicine names (§00.2).
            "med_times": times,
            "voice_confirmed": elder.consents.voice_confirmed_at is not None,
            # The family's own elder: for the "โทรหายาย" button (tel: link).
            "phone": elder.phone,
        },
        "osm": {"name": osm.name, "tambon": osm.tambon} if osm else None,
        # Card kind of the current status (same mapping as the LINE card); never the reasons.
        "status": CARD_FOR_STATUS[st.status] or "pending",
        "last_call_at": calls[0].started_at.isoformat() if calls else None,
        "today": _entry(by_day[today], elder) if today in by_day else None,
        "days": history,
    }


def family_dashboard(repo: Repo, line_user_id: str) -> dict[str, Any]:
    return {"elders": [elder_view(repo, e) for e in linked_elders(repo, line_user_id)]}


def _shift(day: str, n: int) -> str:
    return (datetime.fromisoformat(day) + timedelta(days=n)).date().isoformat()


def family_daily(
    repo: Repo,
    line_user_id: str,
    date: str | None,
    elder_id: str | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """ "สรุปรายวัน" for the family: ONE linked elder (?elder=, else the first), a 7-day strip
    around the chosen day (the most serious call of each day) and every call of that day.
    Same filter as the family dashboard (_entry): never 2Q/9Q, reasons, evidence, the อสม.
    summary, mood, the transcript or medicine names."""
    now = now or datetime.now(UTC)
    today = bangkok_date(now)
    day = date if date is not None and date <= today else today
    end = min(_shift(day, 3), today)
    week = [_shift(end, i - 6) for i in range(7)]
    linked = linked_elders(repo, line_user_id)
    elder = next((e for e in linked if e.id == elder_id), linked[0] if linked else None)
    out: dict[str, Any] = {
        "date": day,
        "today": today,
        "elders": [{"id": e.id, "name": e.name} for e in linked],
        "elder": None,
        "week": [{"date": d, "level": "none"} for d in week],
        "calls": [],
    }
    if elder is None:
        return out
    worst: dict[str, DayLevel] = {}
    calls: list[dict[str, Any]] = []
    for c in repo.list_calls(elder.id, 200):  # newest first
        k = bangkok_date(c.started_at)
        lv = _level(c)
        if k not in worst or LEVEL_RANK[lv] > LEVEL_RANK[worst[k]]:
            worst[k] = lv
        if k == day:
            calls.append(_entry(c, elder))
    out["elder"] = {"id": elder.id, "name": elder.name, "call_time": elder.call_time}
    out["week"] = [{"date": d, "level": worst.get(d, "none")} for d in week]
    out["calls"] = calls
    return out
