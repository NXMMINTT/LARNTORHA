"""Calls by themselves at the elder's call_time (มายมิ้น 4 Dec, CLAUDE.md 00.3 phase 1).

EventBridge Scheduler runs a tick every 5 minutes (infra/deploy/autocall.yaml). For each elder
whose LINE is linked, the tick decides one step with `next_step` (a pure function):

    call_time reached          -> ring ("น้องหลานโทรมา" card), attempt 1
    15 min, not answered       -> ring again, attempt 2 (once)
    15 min more, not answered  -> give up: a no_answer call -> "ติดต่อไม่ได้" card (§5, §8)

Answered = the elder opened the call page (/v1/elder/live/warm) or a call was saved today.
Skipped: auto calls off for the elder, no consent (1), the demo account (off by default).
"""

from datetime import date, datetime, time, timedelta, timezone
from typing import Literal

from pydantic import BaseModel, Field

BKK = timezone(timedelta(hours=7), "Asia/Bangkok")  # no DST; no tzdata needed
RETRY_AFTER = timedelta(minutes=15)  # no answer in 15 minutes: one more ring
GIVE_UP_AFTER = timedelta(minutes=15)  # still none 15 minutes after the second ring
LATE_START = timedelta(minutes=30)  # a tick that missed call_time by more than this does not ring

Step = Literal["ring", "ring_again", "give_up", "wait"]


class AutoCall(BaseModel):
    """Per elder: the on/off switch and today's rings (one item, ELDER#id / AUTOCALL)."""

    enabled: bool | None = None  # None = default (on, except the demo account)
    day: str | None = None  # YYYY-MM-DD (Bangkok) of the rings below
    rings: list[datetime] = Field(default_factory=list, max_length=2)
    answered_at: datetime | None = None
    gave_up_at: datetime | None = None
    updated_by: str | None = None  # "osm" | "family"


def is_on(auto: AutoCall | None, demo: bool) -> bool:
    if auto is None or auto.enabled is None:
        return not demo
    return auto.enabled


def today_state(auto: AutoCall | None, day: date) -> AutoCall:
    """Today's rings (a new day starts empty, the switch is kept)."""
    base = auto.model_copy(deep=True) if auto else AutoCall()
    if base.day != day.isoformat():
        base.day = day.isoformat()
        base.rings = []
        base.answered_at = None
        base.gave_up_at = None
    return base


def next_step(state: AutoCall, call_time: str, now: datetime, answered_today: bool) -> Step:
    """What the tick does for one elder now (state = today_state)."""
    if answered_today or state.answered_at or state.gave_up_at:
        return "wait"
    local = now.astimezone(BKK)
    hh, mm = (int(x) for x in call_time.split(":"))
    due = datetime.combine(local.date(), time(hh, mm), BKK)
    if not state.rings:
        return "ring" if due <= local < due + LATE_START else "wait"
    last = state.rings[-1]
    if len(state.rings) == 1 and now - last >= RETRY_AFTER:
        return "ring_again"
    if len(state.rings) >= 2 and now - last >= GIVE_UP_AFTER:
        return "give_up"
    return "wait"
