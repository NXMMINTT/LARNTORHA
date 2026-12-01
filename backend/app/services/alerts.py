"""Red alerts DURING a call (CLAUDE.md §00.2 escalation ladder, §00.7 phase 2).

1. The elder says something dangerous: the rules catch it on that line (no waiting for the AI or
   for the hang-up) and น้องหลาน is forced to advise 1669 (live_call.py).
2. Here: one alert per call (put-if-absent), a red card to the family and to the อสม. at once,
   with a "รับทราบ" button, tel 1669 and tel to the elder.
3. Nobody acknowledges within 5 minutes: an EventBridge Scheduler one-time schedule runs a Lambda
   that marks the alert escalated, and the Dashboard shows "ส่งต่อ รพ.สต.". Without the schedule
   (dev, or creating it failed) the Dashboard works it out from the time alone.
The AI never calls an ambulance. The card never contains the elder's words.
"""

import json
import logging
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

import boto3

from app import metrics
from app.deps import Deps
from app.domain.line_cards import family_card, osm_alert
from app.domain.models import CallAnalysis, CallResult, Elder, TranscriptTurn, UrgentAlert
from app.domain.red_flags import urgent_since_ai

log = logging.getLogger("larntorha.alerts")

ESCALATE_AFTER = timedelta(minutes=5)


def demo_call_id(raw: str) -> str:
    """The id /v1/demo/calls saves the call under, so the alert and the call match."""
    return f"demo_{raw}"


def urgent_in_last_line(history: Sequence[TranscriptTurn]) -> tuple[str, bool] | None:
    """(rule label, self harm) if what the elder just said (since the AI last spoke) is red."""
    return urgent_since_ai(history)


def is_escalated(alert: UrgentAlert, now: datetime) -> bool:
    if alert.acknowledged_at is not None:
        return False
    return alert.escalated_at is not None or now - alert.at >= ESCALATE_AFTER


def _card_call(
    elder: Elder, call_id: str, reason: str, self_harm: bool, now: datetime
) -> CallResult:
    """A stand-in call record for the red card (the real call is saved at hang-up)."""
    family = (
        f"มีเรื่องที่ต้องการความช่วยเหลือเร่งด่วน กรุณาติดต่อคุณ{elder.name}ทันที"
        if self_harm
        else f"ระหว่างสายเมื่อสักครู่ {elder.name}พูดถึงอาการที่อาจเป็นอันตราย ({reason})"
    )
    a = CallAnalysis(
        summary_family=family,
        summary_osm=f'ระหว่างสาย: กฎความปลอดภัยพบ "{reason}" — แนะนำ 1669 แล้ว',
        risk_level="red",
        risk_reasons=[reason],
        urgent_reason=reason,
        self_harm=self_harm,
        rule_flags=[reason],
        prompt_version="live-alert",
    )
    return CallResult(
        id=call_id,
        elder_id=elder.id,
        started_at=now,
        duration_sec=0,
        outcome="answered",
        analysis=a,
        summary=a.summary_osm,
        urgent_reason=reason,
        received_at=now,
    )


def _schedule_check(deps: Deps, alert: UrgentAlert) -> bool:
    s = deps.settings
    if not (s.escalation_lambda_arn and s.escalation_role_arn):
        return False
    when = (alert.at + ESCALATE_AFTER).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S")
    try:
        boto3.client("scheduler", region_name=s.aws_region).create_schedule(
            Name=f"esc-{alert.call_id}"[:64],
            GroupName="larntorha",
            ScheduleExpression=f"at({when})",
            ScheduleExpressionTimezone="UTC",
            FlexibleTimeWindow={"Mode": "OFF"},
            ActionAfterCompletion="DELETE",
            Target={
                "Arn": s.escalation_lambda_arn,
                "RoleArn": s.escalation_role_arn,
                "Input": json.dumps({"elder_id": alert.elder_id, "call_id": alert.call_id}),
            },
        )
        return True
    except Exception as e:
        log.warning("escalation schedule not created: %s", type(e).__name__)
        return False


def raise_alert(
    deps: Deps, elder: Elder, call_id: str, reason: str, self_harm: bool
) -> dict[str, Any]:
    """Send the red card now (once per call). Never raises."""
    from app.services.calls import _send, guardian_lines  # the same logged, never-raising send

    now = datetime.now(UTC)
    alert = UrgentAlert(
        call_id=call_id,
        elder_id=elder.id,
        osm_id=elder.osm_id,
        reason=reason,
        self_harm=self_harm,
        at=now,
    )
    suffix = "#alert"
    if not deps.repo.put_alert_if_absent(alert):
        # One alert per call, except (code review E15/R2): the earlier cards did not go
        # through (send again), or self-harm talk comes after another urgent word (its own card,
        # so family and อสม. know about 1323 during the call).
        old = deps.repo.get_alert(elder.id, call_id)
        if old is None:
            return {"raised": False, "notified": 0}
        if self_harm and not old.self_harm:
            old.self_harm, suffix = True, "#alert-sh"
            alert = old
        elif not old.notified:
            alert, reason, self_harm = old, old.reason, old.self_harm
        else:
            return {"raised": False, "notified": 0}
    metrics.count("urgent_alert", self_harm=str(self_harm).lower())
    s = deps.settings
    stand_in = _card_call(elder, call_id, reason, self_harm, now)
    notified = 0
    targets = 0
    if elder.consents.family_summary:
        msg = family_card("red", elder, stand_in, s.card_image_base_url or None)
        for user_id in guardian_lines(deps.repo, elder):
            targets += 1
            notified += _send(deps, elder, f"{call_id}{suffix}", "guardian", "red", user_id, msg)
    osm = deps.repo.get_osm(elder.osm_id)
    if elder.consents.osm_share and osm is not None and osm.line_user_id:
        msg = osm_alert(
            elder,
            "red",
            [f"{reason} (ระหว่างสาย) — แนะนำ 1669 แล้ว"],
            s.app_base_url,
            s.card_image_base_url or None,
        )
        targets += 1
        notified += _send(deps, elder, f"{call_id}{suffix}", "osm", "red", osm.line_user_id, msg)
    alert.notified = notified > 0 or targets == 0
    deps.repo.put_alert(alert)
    scheduled = _schedule_check(deps, alert) if suffix == "#alert" else False
    return {"raised": True, "notified": notified, "scheduled": scheduled}


def acknowledge(deps: Deps, elder_id: str, call_id: str, by: str) -> bool:
    """The family pressed "รับทราบ" (on the alert card or on the call's card)."""
    alert = deps.repo.get_alert(elder_id, call_id)
    if alert is None or alert.acknowledged_at is not None:
        return False
    alert.acknowledged_at = datetime.now(UTC)
    alert.acknowledged_by = by
    deps.repo.put_alert(alert)
    return True
