// Types mirroring the backend JSON (snake_case) — CLAUDE.md §4 and §6.
// Keep in sync with backend/app/domain/models.py once M2/M5 land.

export type Plan = "light" | "standard" | "premium";
export type RiskLevel = "red" | "yellow" | "green";
export type ElderStatus = "red" | "yellow" | "unreachable" | "green" | "pending";
export type CallOutcome = "answered" | "no_answer" | "unclear";
export type Mood = "good" | "neutral" | "low" | "unclear";
export type AiStatus = "ok" | "fallback";

export interface Medication {
  name: string;
  times: string[];
}

export interface Consents {
  record_conversation: boolean;
  family_summary: boolean;
  osm_share: boolean;
  screening_2q: boolean;
  given_at: string;
  voice_confirmed_at: string | null;
  /** Consent (1) withdrawn (3 Dec): when, and "guardian:<id>" / "osm:<id>". */
  record_withdrawn_at?: string | null;
  record_withdrawn_by?: string | null;
}

/** GET /v1/osm/me — never contains password_hash. */
export interface OsmMe {
  id: string;
  name: string;
  tambon: string;
  referral_code: string;
  line_linked: boolean;
  line_link_code: string | null;
}

export interface DashboardRow {
  elder_id: string;
  name: string;
  age: number;
  phone_masked: string;
  voice_confirmed: boolean;
  /** the demo's "no call yet" example (ยายคำ): /demo and /call do not call her */
  call_blocked?: boolean;
  status: ElderStatus;
  reasons: string[];
  med_taken: boolean | null;
  latest_call_id: string | null;
  latest_call_at: string | null;
  latest_outcome: CallOutcome | null;
  latest_duration_sec: number | null;
  latest_mood: Mood | null;
  resolved: boolean;
  resolve_note: string | null;
  family_requested_osm: boolean;
}

export interface DashboardCounts {
  red: number;
  /** red now or a red card during a call in the last 24 h (people, not cards) */
  urgent?: number;
  yellow: number;
  unreachable: number;
  green: number;
  pending: number;
  tasks_open: number;
}

export interface NineQTaskView {
  id: string;
  elder_id: string;
  elder_name: string;
  screened_at: string;
  due_at: string;
}

export interface ScheduleItem {
  elder_id: string;
  name: string;
  call_time: string; // "HH:MM"
  state: "done" | "no_answer" | "unclear" | "pending" | "missed"; // missed = time passed, no call
  call_at: string | null;
  duration_sec: number | null;
  first_call: boolean;
}

export interface StreakItem {
  elder_id: string;
  name: string;
  kind: "unreachable" | "meds" | "mood" | "concern"; // concern = red/yellow days in a row
  count: number;
}

export interface FamilyUnlinked {
  elder_id: string;
  elder_name: string;
  guardian_name: string;
  relation: string;
  code_expires_at: string | null;
}

export interface AreaTrend {
  days: {
    date: string;
    red: number;
    yellow: number;
    unreachable: number;
    green: number;
    none: number;
  }[];
  answered_pct: number | null;
  med_pct: number | null;
  avg_red_followup_min: number | null;
}

/** GET /v1/osm/dashboard */
export interface DashboardData {
  rows: DashboardRow[];
  counts: DashboardCounts;
  tasks: NineQTaskView[];
  generated_at: string;
  schedule: ScheduleItem[];
  streaks: StreakItem[];
  family_unlinked: FamilyUnlinked[];
  trend: AreaTrend;
  alerts?: LiveAlert[]; // red alerts raised during calls, last 24 h (§00.2)
}

export interface LiveAlert {
  elder_id: string;
  name: string;
  reason: string;
  at: string;
  state: "waiting" | "acknowledged" | "escalated";
  acknowledged_at: string | null;
}

export interface DailyEntry {
  date: string; // YYYY-MM-DD (Asia/Bangkok)
  call_id: string;
  started_at: string;
  outcome: CallOutcome;
  risk_level: RiskLevel | null; // null when no_answer
  summary_osm: string | null;
  risk_reasons: string[];
  evidence: string[];
  med_taken: boolean | null;
  mood: Mood | null;
  ai_status: AiStatus | null;
  rule_flags: string[];
  change_note?: string | null; // "สังเกตว่า…" vs the last 7 calls (อสม. only)
  good_moment?: string | null;
  family_question?: string | null;
  family_answer?: string | null;
  ai_feedback?: FeedbackReason | null;
}

/** GET /v1/osm/elders/{id}/daily */
export interface ElderDaily {
  elder: {
    id: string;
    name: string;
    age: number;
    call_time: string;
    plan: Plan;
    medications: Medication[];
    consents: Consents;
  };
  status: ElderStatus;
  reasons: string[];
  days: DailyEntry[];
}

/** GET /v1/osm/daily-digest */
export interface DailyDigest {
  date: string;
  total_calls: number;
  counts: { red: number; yellow: number; unreachable: number; green: number };
  visit_first: { elder_id: string; name: string; status: ElderStatus; reason: string }[];
}

export interface LoginResult {
  session: string;
  expires_at: string;
}

/** POST /v1/public/register body */
export interface RegisterPayload {
  guardian: { name: string; phone: string; relation: string };
  elder: { name: string; age: number; phone: string; call_time: string };
  referral_code: string | null; // null: no อสม. (family only)
  medications: Medication[];
  plan: Plan;
  consents: {
    record_conversation: boolean;
    family_summary: boolean;
    osm_share: boolean;
    screening_2q: boolean;
  };
  osm_explained: boolean; // true is required when referral_code is set
}

export interface RegisterResult {
  elder_name: string;
  link_code: string;
  expires_at: string;
}

/** GET /v1/demo/scenarios */
export interface DemoScenario {
  id: string;
  title: string;
  expected_risk: RiskLevel;
  transcript: { speaker: TranscriptTurn["speaker"]; text: string }[];
}

export interface TranscriptTurn {
  speaker: "ai" | "elder" | "other";
  text: string;
  asr_confidence?: number | null;
}

/** CallAnalysis from the backend (CLAUDE.md §5A). */
export interface CallAnalysis {
  summary_family: string;
  summary_osm: string;
  topics: string[];
  med_taken: boolean | null;
  risk_level: RiskLevel;
  risk_reasons: string[];
  evidence: string[];
  urgent_reason: string | null;
  two_q: "not_asked" | "negative" | "positive";
  mood: Mood;
  transcript_quality: "good" | "poor";
  ai_status: AiStatus;
  rule_flags: string[];
  self_harm: boolean;
  model_id: string | null;
  prompt_version: string;
  latency_ms: number;
}

/** A LINE Flex message as built by backend/app/domain/line_cards.py. */
export interface FlexMessage {
  type: "flex";
  altText: string;
  contents: Record<string, unknown>;
}

/** POST /v1/demo/calls */
export interface DemoCallResult {
  ok: boolean;
  call_id: string;
  status: ElderStatus;
  reasons: string[];
  card: string | null;
  risk_level: RiskLevel | null;
  ai_status: AiStatus | null;
  notified: number;
  warnings: string[];
  transcript: TranscriptTurn[];
  analysis: CallAnalysis | null;
  cards: { to: "guardian" | "osm"; kind: string | null; message: FlexMessage }[];
}

// ---------------------------------------------------------------- family dashboard (/v1/family)
// Family-safe view only: no 2Q/9Q, risk reasons, evidence, อสม. summary or mood (CLAUDE.md §0, §8).

export type FamilyLevel = "green" | "followup" | "red" | "unreachable";

export interface FamilyDay {
  date: string; // YYYY-MM-DD (Asia/Bangkok)
  started_at: string;
  duration_sec: number;
  level: FamilyLevel;
  summary: string | null;
  good_moment: string | null; // "วันนี้เล่าว่า…" (green calls only)
  med_taken: boolean | null;
  ai_summary: boolean;
  acknowledged: boolean;
}
/** A day of the 7-day history without a call. */
export interface FamilyNoCall {
  date: string;
  level: "none";
}

export interface FamilyElder {
  elder: {
    id: string;
    name: string;
    age: number;
    call_time: string;
    plan: Plan;
    med_times: string[]; // times only: the family page never shows medicine names
    voice_confirmed: boolean;
    phone: string; // the family's own elder, for "โทรหายาย"
  };
  osm: { name: string; tambon: string } | null;
  status: FamilyLevel | "pending";
  last_call_at: string | null;
  today: FamilyDay | null;
  days: (FamilyDay | FamilyNoCall)[]; // 7 calendar days, newest first
}

export interface FamilyDashboard {
  elders: FamilyElder[];
}

/** GET /v1/family/daily — "สรุปรายวัน" of ONE elder for the family (same filter as FamilyDay). */
export interface FamilyDaily {
  date: string; // the chosen day, YYYY-MM-DD (Asia/Bangkok)
  today: string;
  elders: { id: string; name: string }[]; // the family's linked elders, only to switch
  elder: { id: string; name: string; call_time: string } | null;
  week: { date: string; level: FamilyLevel | "none" }[]; // 7 days, oldest first
  calls: FamilyDay[]; // calls of that day, newest first
}

/** POST /v1/demo/live/turn — next line of the /demo live call. */
export interface LiveTurn {
  speaker: "ai" | "elder";
  text: string;
  end: boolean;
  /** "script" = Bedrock unavailable, a fixed fallback line was used. */
  source: "bedrock" | "script";
  urgent: string | null;
  voice_grant?: string; // opaque, /demo voice only; never part of a transcript
}

// ---------------------------------------------------------------- test report (/v1/osm/test-report)
// No transcript or summaries. color_reasons is shown on the page only (it can name 2Q), never in
// the CSV export for the user-test days.

export interface TestReportRow {
  started_at: string;
  elder_id: string;
  elder_name: string;
  call_id: string;
  source: "test" | "call";
  duration_sec: number;
  turns: number | null;
  answer_ms: number | null; // tap on "รับสาย" → first sound of น้องหลาน
  fillers: number; // "อืม…" while thinking
  topic_acks: number; // a line about what the elder just said ("อ๋อ ไปตลาดเหรอครับ")
  nudges: number; // the elder went quiet: "ไม่รีบนะครับ…" / "ยังได้ยินผมอยู่ไหมครับ"
  first_ms_avg: number | null;
  first_ms_p90: number | null;
  full_ms_avg: number | null;
  full_ms_max: number | null;
  errors: Record<string, number>;
  risk_level: RiskLevel | null;
  status: "red" | "yellow" | "green"; // the colour this call got (compute_status)
  color_reasons: string[]; // why (4 Dec)
  unclear_pct: number | null; // percent of the elder's lines that were misheard
  stt_transcribe: number | null; // lines heard by Amazon Transcribe (null = not measured)
  stt_webspeech: number | null; // lines heard by the browser's Web Speech fallback
  ai_status: AiStatus | null;
  cost_thb: number | null;
}

export interface TestReport {
  summary: {
    days: number;
    calls: number;
    test_calls: number;
    elders: number;
    avg_duration_sec: number | null;
    fillers: number;
    topic_acks: number;
    nudges: number;
    answer_ms_avg: number | null;
    answer_ms_p90: number | null;
    first_ms_avg: number | null;
    first_ms_p90: number | null;
    full_ms_avg: number | null;
    calls_with_errors: number;
    errors: Record<string, number>;
    ai_fallback: number;
    colors: { red: number; yellow: number; green: number };
    misheard_calls: number;
    stt_calls: { transcribe: number; webspeech: number; unknown: number };
    cost_thb_total: number | null;
    cost_thb_avg: number | null;
  };
  rows: TestReportRow[];
}

// ---------------------------------------------------------------- family memories (/v1/family/memories)

export interface FamilyMemoryRecord {
  id: string;
  text: string;
  kind: "facts" | "preferences";
  created_at: string | null;
  used_in_calls: boolean;
}

export interface FamilyMemories {
  elders: {
    elder_id: string;
    elder_name: string;
    enabled: boolean;
    hidden: number;
    records: FamilyMemoryRecord[];
  }[];
}

// ---------------------------------------------------------------- assistant settings (/v1/family/settings)

export interface AssistantSettings {
  assistant_name: string;
  voice: string;
  address_as: string | null;
  dialect: "central" | "isan" | "northern" | "southern";
  avoid_topics: string[];
}

export interface AssistantSettingsData {
  /** Consent (1): given, or withdrawn when and by which role (never whose account). */
  consent?: {
    record: boolean;
    withdrawn_at: string | null;
    withdrawn_by: "guardian" | "osm" | null;
  };
  settings: AssistantSettings;
  voices: { key: string; label: string }[];
  dialects: { key: AssistantSettings["dialect"]; label: string }[];
  /** When น้องหลาน calls by itself (4 Dec). */
  call_time?: string | null;
  auto_call?: boolean;
  call_times?: string[];
  notify_green?: boolean; // this LINE account gets the green "ปกติ" card (5 Dec)
}

// ---------------------------------------------------------------- อสม. tools (§00.7 phase 3)

export type FeedbackReason = "wrong_status" | "wrong_summary" | "misheard";
export type FollowUpKind = "callback" | "home_visit" | "refer_rpst" | "call_1669";

export type ReviewAction = "confirm" | "complete" | "cancel";
export type PendingFollowUp = {
  call_id: string;
  observed_at: string;
  status: "needs_review" | "open";
};

export interface FollowUp {
  id: string;
  elder_id: string;
  osm_id: string;
  kind: FollowUpKind;
  note: string | null;
  call_id: string | null;
  at: string;
}

export interface WeeklyFollowUps {
  week_start: string;
  this_week: Record<FollowUpKind, number>;
  last_week: Record<FollowUpKind, number>;
  ai_feedback_this_week: number;
}

export interface CallTranscript {
  retained: boolean;
  retain_days: number;
  started_at: string;
  duration_sec: number;
  risk_level: RiskLevel | null;
  turns: { speaker: "ai" | "elder" | "other"; text: string }[];
}

export interface TesterConsentState {
  is_tester: boolean;
  version: string;
  consented: boolean;
  given_at: string | null;
  contact_ok: boolean;
}

/** POST …/withdraw-consent: calls stop, conversation data deleted; failed = stores to retry. */
export interface WithdrawResult {
  ok: boolean;
  withdrawn_at: string;
  erased: { failed: string[] };
  notified: number;
}
