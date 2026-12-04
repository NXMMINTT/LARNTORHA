"""In-memory repository for dev/test (production refuses REPO_DRIVER=memory)."""

import threading
from collections.abc import Mapping
from datetime import datetime

from app.domain.assistant_settings import AssistantSettings
from app.domain.auto_call import AutoCall
from app.domain.models import (
    CallResult,
    Elder,
    FollowUp,
    Guardian,
    NineQTask,
    NotificationLog,
    Osm,
    PendingFollowUp,
    PendingStatus,
    TesterConsent,
    TranscriptTurn,
    UrgentAlert,
)


class MemoryRepo:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.osms: dict[str, Osm] = {}
        self.elders: dict[str, Elder] = {}
        self.guardians: dict[str, Guardian] = {}
        self.calls: dict[str, CallResult] = {}  # by call_id (globally unique, idempotency key)
        self.tasks: dict[str, NineQTask] = {}
        self.notifications: list[NotificationLog] = []
        self.usage: dict[str, dict[str, float]] = {}  # by call_id
        self.family_questions: dict[tuple[str, str], str] = {}  # (elder_id, day) -> text
        self.assistant_settings: dict[str, AssistantSettings] = {}
        self.followups: list[FollowUp] = []
        self.pending_followups: dict[tuple[str, str], PendingFollowUp] = {}
        self.alerts: dict[tuple[str, str], UrgentAlert] = {}
        self.tester_consents: dict[str, TesterConsent] = {}
        self.elder_codes: dict[str, tuple[str, datetime]] = {}  # code -> (elder, expires)
        self.elder_lines: dict[str, str] = {}  # LINE user -> elder
        self.transcripts: dict[tuple[str, str], list[TranscriptTurn]] = {}
        self.auto_calls: dict[str, AutoCall] = {}
        self.osm_notices: dict[tuple[str, str], str] = {}

    def clear_demo(self, osm_id: str) -> int:
        """Same contract as DynamoRepo.clear_demo: only the demo อสม. and their elders go."""
        with self._lock:
            elders = {e for e, x in self.elders.items() if x.osm_id == osm_id}
            before = len(self.elders) + len(self.guardians) + len(self.calls) + len(self.tasks)
            self.osms.pop(osm_id, None)
            self.tester_consents.pop(osm_id, None)
            self.elder_lines = {u: e for u, e in self.elder_lines.items() if e not in elders}
            self.elder_codes = {c: v for c, v in self.elder_codes.items() if v[0] not in elders}
            for e in elders:
                self.elders.pop(e, None)
            self.guardians = {k: g for k, g in self.guardians.items() if g.elder_id not in elders}
            self.calls = {k: c for k, c in self.calls.items() if c.elder_id not in elders}
            self.tasks = {k: t for k, t in self.tasks.items() if t.elder_id not in elders}
            self.notifications = [n for n in self.notifications if n.elder_id not in elders]
            self.family_questions = {
                k: v for k, v in self.family_questions.items() if k[0] not in elders
            }
            for e in elders:
                self.assistant_settings.pop(e, None)
                self.auto_calls.pop(e, None)
            self.followups = [f for f in self.followups if f.elder_id not in elders]
            self.pending_followups = {
                k: item for k, item in self.pending_followups.items() if k[0] not in elders
            }
            self.alerts = {k: v for k, v in self.alerts.items() if k[0] not in elders}
            self.transcripts = {k: v for k, v in self.transcripts.items() if k[0] not in elders}
            after = len(self.elders) + len(self.guardians) + len(self.calls) + len(self.tasks)
            return before - after + 1

    def clear(self) -> None:
        with self._lock:
            self.__init__()  # type: ignore[misc]

    # OSM
    def get_osm(self, osm_id: str) -> Osm | None:
        o = self.osms.get(osm_id)
        return o.model_copy(deep=True) if o else None

    def _find_osm(self, **kw: str) -> Osm | None:
        ((field, value),) = kw.items()
        for o in self.osms.values():
            if getattr(o, field) == value:
                return o.model_copy(deep=True)
        return None

    def get_osm_by_phone(self, phone: str) -> Osm | None:
        return self._find_osm(phone=phone)

    def get_osm_by_referral(self, code: str) -> Osm | None:
        return self._find_osm(referral_code=code)

    def get_osm_by_link_code(self, code: str) -> Osm | None:
        return self._find_osm(line_link_code=code)

    def put_osm(self, osm: Osm) -> None:
        with self._lock:
            self.osms[osm.id] = osm.model_copy(deep=True)

    # Elders + guardians
    def get_elder(self, elder_id: str) -> Elder | None:
        e = self.elders.get(elder_id)
        return e.model_copy(deep=True) if e else None

    def update_elder_consents(self, elder: Elder) -> None:
        with self._lock:
            current = self.elders.get(elder.id)
            if current is not None:
                current.consents = elder.consents.model_copy()

    def list_elders_by_osm(self, osm_id: str) -> list[Elder]:
        return [e.model_copy(deep=True) for e in self.elders.values() if e.osm_id == osm_id]

    def create_registration(self, elder: Elder, guardian: Guardian) -> None:
        with self._lock:
            if elder.id in self.elders or guardian.id in self.guardians:
                raise ValueError("duplicate id")
            if guardian.line_link_code and self.get_guardian_by_link_code(guardian.line_link_code):
                raise ValueError("duplicate link code")
            self.elders[elder.id] = elder.model_copy(deep=True)
            self.guardians[guardian.id] = guardian.model_copy(deep=True)

    def list_guardians(self, elder_id: str) -> list[Guardian]:
        return [g.model_copy(deep=True) for g in self.guardians.values() if g.elder_id == elder_id]

    def get_guardian_by_link_code(self, code: str) -> Guardian | None:
        for g in self.guardians.values():
            if g.line_link_code == code:
                return g.model_copy(deep=True)
        return None

    def list_guardians_by_line_user(self, line_user_id: str) -> list[Guardian]:
        return [
            g.model_copy(deep=True)
            for g in self.guardians.values()
            if g.line_user_id == line_user_id
        ]

    def put_guardian(self, guardian: Guardian) -> None:
        with self._lock:
            self.guardians[guardian.id] = guardian.model_copy(deep=True)

    # Calls
    def call_exists(self, call_id: str) -> bool:
        return call_id in self.calls

    def put_call_if_absent(self, call: CallResult) -> bool:
        with self._lock:
            if call.id in self.calls:
                return False
            self.calls[call.id] = call.model_copy(deep=True)
            return True

    def get_call(self, elder_id: str, call_id: str) -> CallResult | None:
        c = self.calls.get(call_id)
        return c.model_copy(deep=True) if c and c.elder_id == elder_id else None

    def list_calls(self, elder_id: str, limit: int) -> list[CallResult]:
        mine = [c for c in self.calls.values() if c.elder_id == elder_id]
        mine.sort(key=lambda c: (c.started_at, c.id), reverse=True)
        return [c.model_copy(deep=True) for c in mine[:limit]]

    def put_call(self, call: CallResult) -> None:
        with self._lock:
            self.calls[call.id] = call.model_copy(deep=True)

    # 9Q tasks
    def list_open_tasks(self, elder_id: str) -> list[NineQTask]:
        return [
            t.model_copy(deep=True)
            for t in self.tasks.values()
            if t.elder_id == elder_id and t.status == "open"
        ]

    def list_open_tasks_by_osm(self, osm_id: str) -> list[NineQTask]:
        found = [t for t in self.tasks.values() if t.osm_id == osm_id and t.status == "open"]
        return [t.model_copy(deep=True) for t in sorted(found, key=lambda t: t.due_at)]

    def get_task(self, elder_id: str, task_id: str) -> NineQTask | None:
        t = self.tasks.get(task_id)
        return t.model_copy(deep=True) if t and t.elder_id == elder_id else None

    def put_task(self, task: NineQTask) -> None:
        with self._lock:
            self.tasks[task.id] = task.model_copy(deep=True)

    # Notifications
    def add_notification(self, log: NotificationLog) -> None:
        with self._lock:
            self.notifications.append(log)

    # Usage per call (cost per user, services/usage.py)
    def add_usage(self, call_id: str, counters: Mapping[str, float]) -> None:
        with self._lock:
            row = self.usage.setdefault(call_id, {})
            for name, amount in counters.items():
                row[name] = row.get(name, 0) + round(amount)

    def get_usage(self, call_id: str) -> dict[str, float]:
        return dict(self.usage.get(call_id, {}))

    # The family's question of the day: put returns False when that day already has one
    def put_family_question(self, elder_id: str, day: str, text: str, guardian_id: str) -> bool:
        with self._lock:
            key = (elder_id, day)
            if key in self.family_questions:
                return False
            self.family_questions[key] = text
            return True

    def get_family_question(self, elder_id: str, day: str) -> str | None:
        return self.family_questions.get((elder_id, day))

    def get_assistant_settings(self, elder_id: str) -> AssistantSettings | None:
        s = self.assistant_settings.get(elder_id)
        return s.model_copy(deep=True) if s else None

    def put_assistant_settings(self, elder_id: str, settings: AssistantSettings) -> None:
        with self._lock:
            self.assistant_settings[elder_id] = settings.model_copy(deep=True)

    def add_followup(self, followup: FollowUp) -> None:
        with self._lock:
            self.followups.append(followup.model_copy(deep=True))

    def list_followups(self, elder_id: str, since: datetime) -> list[FollowUp]:
        rows = [f for f in self.followups if f.elder_id == elder_id and f.at >= since]
        return sorted((f.model_copy(deep=True) for f in rows), key=lambda f: f.at, reverse=True)

    def write_pending_followup(self, item: PendingFollowUp, expected: PendingStatus | None) -> bool:
        with self._lock:
            key = (item.elder_id, item.call_id)
            current = self.pending_followups.get(key)
            if (current.status if current else None) != expected:
                return False
            self.pending_followups[key] = item.model_copy()
            return True

    def get_pending_followup(self, elder_id: str, call_id: str) -> PendingFollowUp | None:
        with self._lock:
            item = self.pending_followups.get((elder_id, call_id))
            return item.model_copy() if item else None

    def list_pending_followups(self, elder_id: str) -> list[PendingFollowUp]:
        with self._lock:
            return [
                item.model_copy()
                for (owner, _), item in self.pending_followups.items()
                if owner == elder_id and item.status in ("needs_review", "open")
            ]

    def delete_conversation_items(self, elder_id: str) -> int:
        with self._lock:
            before = len(self.transcripts) + len(self.family_questions)
            self.transcripts = {k: v for k, v in self.transcripts.items() if k[0] != elder_id}
            self.family_questions = {
                k: v for k, v in self.family_questions.items() if k[0] != elder_id
            }
            return before - len(self.transcripts) - len(self.family_questions)

    def put_transcript(
        self, elder_id: str, call_id: str, turns: list[TranscriptTurn], ttl: int
    ) -> None:
        with self._lock:
            self.transcripts[(elder_id, call_id)] = [t.model_copy() for t in turns]

    def get_transcript(self, elder_id: str, call_id: str) -> list[TranscriptTurn] | None:
        t = self.transcripts.get((elder_id, call_id))
        return [x.model_copy() for x in t] if t is not None else None

    def put_alert_if_absent(self, alert: UrgentAlert) -> bool:
        with self._lock:
            key = (alert.elder_id, alert.call_id)
            if key in self.alerts:
                return False
            self.alerts[key] = alert.model_copy(deep=True)
            return True

    def get_alert(self, elder_id: str, call_id: str) -> UrgentAlert | None:
        a = self.alerts.get((elder_id, call_id))
        return a.model_copy(deep=True) if a else None

    def put_alert(self, alert: UrgentAlert) -> None:
        with self._lock:
            self.alerts[(alert.elder_id, alert.call_id)] = alert.model_copy(deep=True)

    def list_alerts(self, elder_id: str) -> list[UrgentAlert]:
        rows = [a for (e, _), a in self.alerts.items() if e == elder_id]
        return sorted((a.model_copy(deep=True) for a in rows), key=lambda a: a.at, reverse=True)

    def get_tester_consent(self, osm_id: str) -> TesterConsent | None:
        c = self.tester_consents.get(osm_id)
        return c.model_copy() if c else None

    def put_tester_consent(self, consent: TesterConsent) -> None:
        with self._lock:
            self.tester_consents[consent.osm_id] = consent.model_copy()

    def put_elder_link_code(self, elder_id: str, code: str, expires_at: datetime) -> None:
        with self._lock:
            self.elder_codes = {c: v for c, v in self.elder_codes.items() if v[0] != elder_id}
            self.elder_codes[code] = (elder_id, expires_at)

    def link_elder_line(self, code: str, line_user_id: str, now: datetime) -> str | None:
        with self._lock:
            got = self.elder_codes.pop(code, None)
            if got is None or got[1] < now:
                return None
            elder_id = got[0]
            self.elder_lines = {u: e for u, e in self.elder_lines.items() if e != elder_id}
            self.elder_lines[line_user_id] = elder_id
            return elder_id

    def get_elder_by_line(self, line_user_id: str) -> str | None:
        return self.elder_lines.get(line_user_id)

    def get_elder_line(self, elder_id: str) -> str | None:
        return next((u for u, e in self.elder_lines.items() if e == elder_id), None)

    def list_line_linked_elders(self) -> list[str]:
        return sorted(set(self.elder_lines.values()))

    def get_auto_call(self, elder_id: str) -> AutoCall | None:
        a = self.auto_calls.get(elder_id)
        return a.model_copy(deep=True) if a else None

    def put_auto_call(self, elder_id: str, auto: AutoCall) -> None:
        with self._lock:
            self.auto_calls[elder_id] = auto.model_copy(deep=True)

    def update_elder_call_time(self, elder_id: str, call_time: str) -> None:
        with self._lock:
            current = self.elders.get(elder_id)
            if current is not None:
                current.call_time = call_time

    def put_osm_notice(self, osm_id: str, day: str, key: str | None) -> None:
        with self._lock:
            if key:
                self.osm_notices[(osm_id, day)] = key
            else:
                self.osm_notices.pop((osm_id, day), None)

    def get_osm_notice(self, osm_id: str, day: str) -> str | None:
        return self.osm_notices.get((osm_id, day))
