"""Consent (1) withdrawn (Mymint approved 3 Dec, an exception to CLAUDE.md §16).

The guardian (/family/settings) or the อสม. (the elder's page) withdraws it after confirming twice:

1. Calls stop at once: consent (1) is off, so ringing, the LINE call page, the call routes and the
   keep-warm schedule (it reads the consent on every run) all refuse this elder.
2. What was kept from the conversations is deleted (erase_conversation, also used by
   scripts/delete_tester.py): AgentCore Memory (records + events), the 30-day rolling notes,
   kept transcripts, the family's questions, and the quotes / question / answer inside the
   call summaries.
   The call summaries and risk levels stay: they are the care record of the อสม.
3. Only a log stays: when and by whom (Consents.record_withdrawn_at / _by).
4. The guardians and the อสม. get a LINE message that it was withdrawn.

Running it again (e.g. after a failed AgentCore delete) deletes again and does not notify twice.
"""

import logging
from datetime import UTC, datetime
from typing import Any, Literal

from app import metrics
from app.deps import Deps
from app.domain.models import Elder
from app.repo.base import Repo

log = logging.getLogger("larntorha.consent")

Who = Literal["guardian", "osm"]


def erase_conversation(repo: Repo, memory: Any, rolling: Any, elder_id: str) -> dict[str, Any]:
    """Delete everything kept from this elder's conversations. Each store is tried even if another
    fails; the result says which failed (never hidden: the caller reports it)."""
    out: dict[str, Any] = {"failed": []}
    steps: list[tuple[str, Any]] = []
    if memory is not None:
        steps.append(("agentcore_memory", lambda: memory.forget_all(elder_id)))
    if rolling is not None:
        steps.append(("rolling_notes", lambda: rolling.forget(elder_id)))
    steps.append(("transcripts_questions", lambda: repo.delete_conversation_items(elder_id)))
    steps.append(("call_quotes", lambda: _scrub_calls(repo, elder_id)))
    for name, step in steps:
        try:
            out[name] = step()
        except Exception as e:
            log.error("erase_failed step=%s error=%s", name, type(e).__name__)
            out["failed"].append(name)
    return out


def _scrub_calls(repo: Repo, elder_id: str) -> int:
    """The elder's words inside the saved calls: evidence quotes, the family's question and the
    elder's answer, today's good moment. Summaries and risk levels stay (the อสม.'s record)."""
    n = 0
    for call in repo.list_calls(elder_id, 10_000):
        a = call.analysis
        if a is None or not (a.evidence or a.family_question or a.family_answer or a.good_moment):
            continue
        a.evidence, a.family_question, a.family_answer, a.good_moment = [], None, None, None
        repo.put_call(call)
        n += 1
    return n


WITHDRAWN_TEXT = (
    "แจ้งเพื่อทราบ: ถอนความยินยอมการบันทึกการสนทนาของ{name}แล้ว ({who})\n"
    "น้องหลานจะไม่โทรหาอีก และลบความจำกับบทสนทนาที่เก็บไว้แล้ว\n"
    "หากต้องการกลับมาใช้บริการ กรุณาติดต่อ อสม. ในพื้นที่ · เหตุฉุกเฉินโทร 1669"
)


def withdraw_record_consent(deps: Deps, elder: Elder, who: Who, by_id: str) -> dict[str, Any]:
    from app.services.calls import _send  # the same logged, never-raising send

    now = datetime.now(UTC)
    first = elder.consents.record_conversation or elder.consents.record_withdrawn_at is None
    if first:
        # 1. calls stop: everything that calls checks consent (1)
        elder.consents.record_conversation = False
        elder.consents.record_withdrawn_at = now
        elder.consents.record_withdrawn_by = f"{who}:{by_id}"
        deps.repo.update_elder_consents(elder)
        metrics.count("consent_withdrawn", by=who)
    # 2. delete (again, if this is a retry)
    erased = erase_conversation(deps.repo, deps.memory, deps.rolling, elder.id)
    notified = 0
    if first:
        # 4. tell the family and the อสม. (no health data in it)
        text = WITHDRAWN_TEXT.format(
            name=elder.name, who="โดยลูกหลาน" if who == "guardian" else "โดย อสม."
        )
        msg = {"type": "text", "text": text}
        key = f"consent-withdrawn-{elder.id}"
        sent: set[str] = set()
        for g in deps.repo.list_guardians(elder.id):
            if g.line_user_id and g.line_user_id not in sent:
                sent.add(g.line_user_id)
                notified += _send(
                    deps, elder, key, "guardian", "consent_withdrawn", g.line_user_id, msg
                )
        osm = deps.repo.get_osm(elder.osm_id) if elder.osm_id else None
        if osm is not None and osm.line_user_id and osm.line_user_id not in sent:
            notified += _send(deps, elder, key, "osm", "consent_withdrawn", osm.line_user_id, msg)
    return {
        "ok": not erased["failed"],
        "withdrawn_at": elder.consents.record_withdrawn_at,
        "withdrawn_by": who,
        "erased": erased,
        "notified": notified,
    }
