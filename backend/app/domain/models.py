"""Domain models (CLAUDE.md §4). JSON uses snake_case; times are UTC-aware datetimes."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

Plan = Literal["light", "standard", "premium"]
CallOutcome = Literal["answered", "no_answer", "unclear"]
RiskLevel = Literal["red", "yellow", "green"]
ElderStatus = Literal["red", "yellow", "unreachable", "green", "pending"]
TwoQ = Literal["positive", "negative", "not_asked"]
Mood = Literal["good", "neutral", "low", "unclear"]
CardKind = Literal["green", "unreachable", "followup", "red", "osm_request", "consent_withdrawn"]

RISK_RANK: dict[RiskLevel, int] = {"green": 0, "yellow": 1, "red": 2}


def max_risk(*levels: RiskLevel) -> RiskLevel:
    return max(levels, key=lambda lv: RISK_RANK[lv])


class Osm(BaseModel):
    id: str
    name: str
    phone: str
    tambon: str
    password_hash: str
    referral_code: str
    line_user_id: str | None = None
    line_link_code: str | None = None
    created_at: datetime


class Consents(BaseModel):
    record_conversation: bool
    family_summary: bool
    osm_share: bool
    screening_2q: bool
    given_at: datetime
    voice_confirmed_at: datetime | None = None
    # Consent (1) withdrawn (Mymint, 3 Dec): when, and by whom ("guardian:<id>" / "osm:<id>").
    # The only thing kept about it; the conversation data is deleted (services/consent.py).
    record_withdrawn_at: datetime | None = None
    record_withdrawn_by: str | None = None


class Medication(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    times: list[str] = Field(min_length=1, max_length=4)


class Elder(BaseModel):
    id: str
    name: str
    age: int
    phone: str
    osm_id: str | None = None  # None: no อสม. looks after this elder (2026-12-02)
    call_time: str
    plan: Plan
    medications: list[Medication] = Field(default_factory=list)
    consents: Consents
    created_at: datetime


class Guardian(BaseModel):
    id: str
    elder_id: str
    name: str
    phone: str
    relation: str
    line_user_id: str | None = None
    line_link_code: str | None = None
    line_link_code_expires_at: datetime | None = None
    created_at: datetime
    # Family notification setting (LINE menu "ตั้งค่าการแจ้งเตือน", 5 Dec): False = no green
    # "ปกติ" card after every call. Red, follow-up and unreachable cards are always sent.
    notify_green: bool = True


def compose_thai(text: str) -> str:
    """SARA AM as one character. Amazon Transcribe's Thai alphabet has no U+0E33, so it may
    write "ทำ" as NIKHAHIT + SARA AA (U+0E4D U+0E32), and danger phrases would not match."""
    return text.replace("\u0e4d\u0e32", "\u0e33")


class TranscriptTurn(BaseModel):
    speaker: Literal["ai", "elder", "other"]
    text: str = Field(max_length=1000)
    asr_confidence: float | None = Field(default=None, ge=0, le=1)

    @field_validator("text")
    @classmethod
    def _compose(cls, v: str) -> str:
        return compose_thai(v)


class CallAnalysis(BaseModel):
    summary_family: str = Field(max_length=300)
    summary_osm: str = Field(max_length=500)
    topics: list[str] = Field(default_factory=list, max_length=5)
    med_taken: bool | None = None
    risk_level: RiskLevel
    risk_reasons: list[str] = Field(default_factory=list, max_length=3)
    evidence: list[str] = Field(default_factory=list, max_length=3)
    urgent_reason: str | None = None
    two_q: TwoQ = "not_asked"
    mood: Mood = "unclear"
    transcript_quality: Literal["good", "poor"] = "good"
    # 4 Dec: percent of the elder's lines that were misheard (domain/asr_quality.py), and the line
    # the card and Dashboard show when that changed nothing ("บางช่วงฟังไม่ชัด", or
    # "วันนี้สัญญาณไม่ชัด แนะนำโทรหา…สักครั้ง" past half). Never a reason for yellow.
    unclear_pct: int | None = Field(default=None, ge=0, le=100)  # int: DynamoDB takes no floats
    listen_note: str | None = Field(default=None, max_length=120)
    ai_status: Literal["ok", "fallback"] = "ok"
    rule_flags: list[str] = Field(default_factory=list)
    self_harm: bool = False  # card uses the 1323 variant without transcript wording (§8)
    # §00.7 phase 3 (AloneAssist): one good thing from today for the green card ("วันนี้เล่าว่า…")
    good_moment: str | None = Field(default=None, max_length=150)
    # §00.7 phase 3 (AloneAssist): what changed compared with the last 7 calls, for the อสม. only.
    # The AI only suggests; status.py decides whether it makes the elder yellow.
    change_note: str | None = Field(default=None, max_length=150)
    change_suggests_yellow: bool = False
    # §00.7 phase 3 (ElderMate): the family's question of the day and the elder's answer.
    family_question: str | None = Field(default=None, max_length=120)
    family_answer: str | None = Field(default=None, max_length=200)
    model_id: str | None = None
    prompt_version: str = ""
    latency_ms: int = 0


FeedbackReason = Literal["wrong_status", "wrong_summary", "misheard"]
FollowUpKind = Literal["callback", "home_visit", "refer_rpst", "call_1669"]
PendingStatus = Literal["needs_review", "open", "done", "cancelled"]
PendingAction = Literal["confirm", "complete", "cancel"]


class AiFeedback(BaseModel):
    """An อสม. says the AI got this call wrong (§00.7, from the CareCall staff dashboard)."""

    reason: FeedbackReason
    note: str | None = Field(default=None, max_length=200)
    at: datetime
    by: str  # osm id


class FollowUp(BaseModel):
    """What an อสม. did about an elder, by type, so it can be counted per week (§00.7)."""

    id: str
    elder_id: str
    osm_id: str
    kind: FollowUpKind
    note: str | None = Field(default=None, max_length=300)
    call_id: str | None = None
    at: datetime


class PendingFollowUp(BaseModel):
    """A non-urgent review item, not a completed action or conversational memory."""

    elder_id: str
    call_id: str
    observed_at: datetime
    status: PendingStatus = "needs_review"
    updated_at: datetime | None = None
    updated_by: str | None = None


class UrgentAlert(BaseModel):
    """A red alert raised DURING a call (§00.2 escalation ladder): the red card goes to the family
    and the อสม. at once; nobody acknowledging it within 5 minutes passes it to the รพ.สต."""

    call_id: str  # the id the call will be saved under (one alert per call)
    elder_id: str
    osm_id: str | None = None
    reason: str  # the rule label, never the elder's words
    self_harm: bool = False
    at: datetime
    acknowledged_at: datetime | None = None
    acknowledged_by: str | None = None
    escalated_at: datetime | None = None  # set by the 5-minute check (EventBridge Scheduler)
    # False when no push went through: the next red line of the call sends again (review R2)
    notified: bool = True
    # Code review R7: one card per kind of danger in a call. The kinds whose card went out
    # (empty on alerts saved before R7: then `reason` is the only one).
    sent: list[str] = Field(default_factory=list)


TESTER_PHONE_PREFIX = "09900000"  # scripts/create_testers.py (made-up numbers)
TESTER_CONSENT_VERSION = "2026-11-29"


class TesterConsent(BaseModel):
    """PDPA consent of a person trying the system on the user-test days (§00.3 phase 5)."""

    osm_id: str
    version: str = TESTER_CONSENT_VERSION
    contact_ok: bool = False  # may the team contact them about the test
    given_at: datetime
    withdrawn_at: datetime | None = None


class CallResult(BaseModel):
    id: str
    elder_id: str
    started_at: datetime
    duration_sec: int = Field(ge=0, le=3600)
    outcome: CallOutcome
    analysis: CallAnalysis | None = None
    summary: str | None = None
    med_taken: bool | None = None
    urgent_reason: str | None = None
    two_q_positive: bool | None = None
    received_at: datetime
    acknowledged_at: datetime | None = None
    resolved_at: datetime | None = None
    resolved_by: str | None = None
    resolve_note: str | None = None
    family_requested_osm_at: datetime | None = None
    osm_request_notified_at: datetime | None = None  # notify_osm push sent once
    # Demo/test calls: usage counters (u_*) and what the /call page measured. Numbers only.
    metrics: dict[str, int] | None = None
    ai_feedback: AiFeedback | None = None
    # No LINE card went through yet although there were people to tell: the same call_id sent
    # again retries the cards (code review R1).
    cards_pending: bool = False


class NineQTask(BaseModel):
    id: str
    elder_id: str
    osm_id: str
    screened_at: datetime
    due_at: datetime
    status: Literal["open", "done"] = "open"
    done_at: datetime | None = None
    note: str | None = None


class NotificationLog(BaseModel):
    id: str
    elder_id: str
    call_id: str | None
    to: Literal["guardian", "osm"]
    kind: CardKind
    ok: bool
    error: str | None = None
    at: datetime
