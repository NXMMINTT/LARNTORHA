"""The 5-minute tick of calls by themselves (domain/auto_call.py, infra/deploy/autocall.yaml)."""

import logging
from datetime import UTC, datetime
from typing import Any

from app import metrics
from app.deps import Deps
from app.domain.auto_call import BKK, AutoCall, is_on, next_step, today_state
from app.domain.models import Elder
from app.repo.seed import OSM_ID as DEMO_OSM_ID
from app.services.calls import CallError, CallIn, process_call

log = logging.getLogger(__name__)


def is_demo(elder: Elder) -> bool:
    return elder.osm_id == DEMO_OSM_ID


def can_call(deps: Deps, elder: Elder) -> bool:
    """Consent (1) given and not withdrawn, and the อสม.'s tester account still consents."""
    if not elder.consents.record_conversation:
        return False
    if elder.osm_id:
        tester = deps.repo.get_tester_consent(elder.osm_id)
        if tester is not None and tester.withdrawn_at is not None:
            return False
    return True


def auto_on(deps: Deps, elder: Elder) -> bool:
    return is_on(deps.repo.get_auto_call(elder.id), is_demo(elder))


def set_auto(deps: Deps, elder: Elder, enabled: bool, by: str) -> AutoCall:
    auto = deps.repo.get_auto_call(elder.id) or AutoCall()
    auto.enabled = enabled
    auto.updated_by = by
    deps.repo.put_auto_call(elder.id, auto)
    metrics.count("auto_call_switch", on=str(enabled))
    return auto


def mark_answered(deps: Deps, elder_id: str, now: datetime | None = None) -> None:
    """The elder opened the call page: no more rings today."""
    now = now or datetime.now(UTC)
    auto = deps.repo.get_auto_call(elder_id)
    if auto is None or not auto.rings:
        return
    state = today_state(auto, now.astimezone(BKK).date())
    if state.rings and state.answered_at is None:
        state.answered_at = now
        deps.repo.put_auto_call(elder_id, state)


def _answered_today(deps: Deps, elder: Elder, now: datetime) -> bool:
    day = now.astimezone(BKK).date()
    return any(
        c.outcome != "no_answer" and c.started_at.astimezone(BKK).date() == day
        for c in deps.repo.list_calls(elder.id, 3)
    )


def tick(deps: Deps, now: datetime | None = None) -> dict[str, Any]:
    """One pass over every elder whose LINE is linked. Never raises for one elder."""
    now = now or datetime.now(UTC)
    out = {"rang": 0, "rang_again": 0, "gave_up": 0, "skipped": 0}
    if not deps.settings.liff_id:
        return {**out, "why": "liff_not_configured"}
    for elder_id in deps.repo.list_line_linked_elders():
        try:
            out[_one(deps, elder_id, now)] += 1
        except Exception as e:  # one elder never stops the others
            log.warning("auto_call_failed elder=%s error=%s", elder_id, type(e).__name__)
            out["skipped"] += 1
    metrics.count("auto_call_tick", **{k: str(v) for k, v in out.items()})
    return out


def _one(deps: Deps, elder_id: str, now: datetime) -> str:
    elder = deps.repo.get_elder(elder_id)
    to = deps.repo.get_elder_line(elder_id)
    if elder is None or to is None or not can_call(deps, elder) or not auto_on(deps, elder):
        return "skipped"
    state = today_state(deps.repo.get_auto_call(elder_id), now.astimezone(BKK).date())
    step = next_step(state, elder.call_time, now, _answered_today(deps, elder, now))
    if step in ("ring", "ring_again"):
        from app.routers.osm import ring_message  # the same card as the อสม.'s button

        attempt = len(state.rings) + 1
        seed = f"autoring_{elder_id}_{state.day}_{attempt}"  # one push per attempt (retry key)
        sent = deps.line.push(to, [ring_message(elder.name, deps.settings.liff_id)], seed)
        metrics.count("ring_sent", ok=str(sent.ok), auto="true")
        if not sent.ok:
            return "skipped"  # the next tick tries again
        state.rings.append(now)
        deps.repo.put_auto_call(elder_id, state)
        return "rang" if step == "ring" else "rang_again"
    if step == "give_up":
        state.gave_up_at = now
        deps.repo.put_auto_call(elder_id, state)
        req = CallIn(
            call_id=f"auto_{elder_id}_{state.day}".replace("-", ""),
            elder_id=elder_id,
            started_at=state.rings[0],
            duration_sec=0,
            outcome="no_answer",
        )
        try:
            process_call(deps, req, now)  # -> "ติดต่อไม่ได้" card to the family (§5, §8)
        except CallError as e:
            log.warning("auto_call_no_answer_failed elder=%s code=%s", elder_id, e.code)
        return "gave_up"
    return "skipped"
