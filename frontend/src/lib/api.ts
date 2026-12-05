// Server-side wrapper around the FastAPI backend (CLAUDE.md §3).
// The browser never calls the backend directly; everything goes through Server Components/Actions.
import "server-only";

import { createHash } from "node:crypto";

import { cookies, headers as requestHeaders } from "next/headers";
import { redirect } from "next/navigation";
import { connection } from "next/server";
import { cache } from "react";

import { pickClientIp } from "./clientIp";
import type { SttCounts } from "./stt";
import { ELDER_COOKIE, FAMILY_COOKIE, SESSION_COOKIE } from "./constants";
import type {
  DailyDigest,
  DashboardData,
  DemoCallResult,
  DemoScenario,
  LiveTurn,
  FamilyDaily,
  FamilyDashboard,
  ElderDaily,
  LoginResult,
  OsmMe,
  RegisterPayload,
  RegisterResult,
  TestReport,
  FamilyMemories,
  AssistantSettings,
  AssistantSettingsData,
  WithdrawResult,
  CallTranscript,
  FeedbackReason,
  PendingFollowUp,
  ReviewAction,
  FollowUp,
  FollowUpKind,
  WeeklyFollowUps,
  TesterConsentState,
} from "./types";

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    public detail?: unknown,
  ) {
    super(`${status} ${code}`);
  }
}

type Who = "osm" | "family" | "elder";
const COOKIE: Record<Who, string> = {
  osm: SESSION_COOKIE,
  family: FAMILY_COOKIE,
  elder: ELDER_COOKIE,
};

async function session(kind: Who = "osm"): Promise<string | null> {
  return (await cookies()).get(COOKIE[kind])?.value ?? null;
}

/** Browser IP for the backend's rate limits (login per IP + phone, register per IP). */
/**
 * Who the backend rate-limits (30 requests/min on /v1/demo/*): a hash of the login session, so
 * the limit is per user without sending the session itself. null = not logged in (IP is used).
 */
async function clientKey(): Promise<string | null> {
  const s = (await session("osm")) ?? (await session("family")) ?? (await session("elder"));
  return s ? createHash("sha256").update(s).digest("hex").slice(0, 32) : null;
}

/** Headers every backend call carries: internal token, rate-limit key and browser IP. */
async function baseHeaders(token: string): Promise<Record<string, string>> {
  const h: Record<string, string> = { "X-Internal-Token": token };
  const key = await clientKey();
  if (key) h["X-Client-Key"] = key;
  const ip = await clientIp();
  if (ip) h["X-Client-IP"] = ip;
  return h;
}

async function clientIp(): Promise<string | null> {
  const h = await requestHeaders();
  return pickClientIp(h.get("x-forwarded-for"), h.get("x-real-ip"));
}

async function call<T>(
  method: "GET" | "POST" | "PUT" | "DELETE",
  path: string,
  opts: { body?: unknown; auth?: boolean | "family" | "elder" } = {},
): Promise<T> {
  // Every backend call is per-request data: mark the page dynamic so `next build` never prerenders
  // it (prerendering would call the backend at build time, when there is none).
  await connection();
  const base = process.env.BACKEND_URL;
  const token = process.env.INTERNAL_API_TOKEN;
  if (!base || !token) throw new Error("BACKEND_URL and INTERNAL_API_TOKEN must be set");
  const headers: Record<string, string> = {
    ...(await baseHeaders(token)),
    Accept: "application/json",
  };
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";
  if (opts.auth) {
    const s = await session(opts.auth === true ? "osm" : opts.auth);
    if (s) headers.Authorization = `Bearer ${s}`;
  }
  const res = await fetch(`${base}${path}`, {
    method,
    headers,
    body: opts.body === undefined ? undefined : JSON.stringify(opts.body),
    cache: "no-store",
  });
  if (!res.ok) {
    const err = (await res.json().catch(() => ({}))) as { error?: string; detail?: unknown };
    throw new ApiError(res.status, err.error ?? "http_error", err.detail);
  }
  return (await res.json()) as T;
}

/** OSM calls: an expired/invalid session sends the user back to /login. */
async function osm<T>(fn: () => Promise<T>): Promise<T> {
  try {
    return await fn();
  } catch (e) {
    if (e instanceof ApiError && e.status === 401) redirect("/login?expired=1");
    throw e;
  }
}

const seg = encodeURIComponent;

export const login = (phone: string, password: string) =>
  call<LoginResult>("POST", "/v1/osm/login", { body: { phone, password } });

// cache(): the dashboard layout and page both need these; one backend call per request.
export const getMe = cache(() => osm(() => call<OsmMe>("GET", "/v1/osm/me", { auth: true })));

export const getDashboard = cache(() =>
  osm(() => call<DashboardData>("GET", "/v1/osm/dashboard", { auth: true })),
);

export const getDailyDigest = cache((date?: string) =>
  osm(() =>
    call<DailyDigest>("GET", `/v1/osm/daily-digest${date ? `?date=${seg(date)}` : ""}`, {
      auth: true,
    }),
  ),
);

export const getTestReport = (days = 7) =>
  osm(() => call<TestReport>("GET", `/v1/osm/test-report?days=${days}`, { auth: true }));

export const getElderDaily = (elderId: string, days = 14) =>
  osm(() =>
    call<ElderDaily>("GET", `/v1/osm/elders/${seg(elderId)}/daily?days=${days}`, { auth: true }),
  );

// อสม. tools (§00.7 phase 3): "AI สรุปไม่ตรง", follow-ups by type, reading a call back.
export const sendAiFeedback = (
  elderId: string,
  callId: string,
  reason: FeedbackReason,
  note: string | null,
) =>
  osm(() =>
    call("POST", `/v1/osm/calls/${seg(elderId)}/${seg(callId)}/feedback`, {
      auth: true,
      body: { reason, note },
    }),
  );

export const addFollowUp = (elderId: string, kind: FollowUpKind, note: string | null) =>
  osm(() =>
    call("POST", `/v1/osm/elders/${seg(elderId)}/followups`, { auth: true, body: { kind, note } }),
  );

export const getFollowUps = (elderId: string) =>
  osm(() =>
    call<{ followups: FollowUp[]; pending?: PendingFollowUp[] }>(
      "GET",
      `/v1/osm/elders/${seg(elderId)}/followups?days=30`,
      { auth: true },
    ),
  );

export const updateFollowUpReview = (elderId: string, callId: string, action: ReviewAction) =>
  osm(() =>
    call("POST", `/v1/osm/elders/${seg(elderId)}/followup-review/${seg(callId)}`, {
      auth: true,
      body: { action },
    }),
  );

export const getWeeklyFollowUps = () =>
  osm(() => call<WeeklyFollowUps>("GET", "/v1/osm/followups/weekly", { auth: true }));

export const getCallTranscript = (elderId: string, callId: string) =>
  osm(() =>
    call<CallTranscript>("GET", `/v1/osm/elders/${seg(elderId)}/calls/${seg(callId)}/transcript`, {
      auth: true,
    }),
  );

// Tester PDPA consent (§00.3 phase 5)
export const getTesterConsent = () =>
  osm(() => call<TesterConsentState>("GET", "/v1/osm/tester-consent", { auth: true }));
export const giveTesterConsent = (contactOk: boolean) =>
  osm(() =>
    call("POST", "/v1/osm/tester-consent", {
      auth: true,
      body: { agree: true, contact_ok: contactOk },
    }),
  );
export const withdrawTesterConsent = () =>
  osm(() => call("DELETE", "/v1/osm/tester-consent", { auth: true }));

export const resolveCall = (elderId: string, callId: string, note: string | null) =>
  osm(() =>
    call("POST", `/v1/osm/calls/${seg(elderId)}/${seg(callId)}/resolve`, {
      auth: true,
      body: { note },
    }),
  );

export const completeTask = (elderId: string, taskId: string, note: string | null) =>
  osm(() =>
    call("POST", `/v1/osm/tasks/${seg(elderId)}/${seg(taskId)}/complete`, {
      auth: true,
      body: { note },
    }),
  );

export const createLineLinkCode = () =>
  osm(() => call<{ code: string }>("POST", "/v1/osm/line-link-code", { auth: true }));

// /v1/demo/* (CLAUDE.md §6.5, §7.6). The backend mounts these only when DEMO_MODE=true; callers
// must check isDemoMode() and that the elder belongs to the logged-in อสม. first.
export const isDemoMode = () => process.env.DEMO_MODE === "true";

export const getDemoScenarios = () => call<DemoScenario[]>("GET", "/v1/demo/scenarios");

export const getSttSession = () =>
  call<{ url: string; expires_in: number; sample_rate: number; language: string }>(
    "POST",
    "/v1/demo/stt/session",
  );

/** What the /call page measured, sent with the summary (cost per user, test report). */
export interface ClientMetrics {
  duration_sec: number;
  stt_seconds: number;
  first_ms: number[];
  full_ms: number[];
  errors: Record<string, number>;
  answer_ms?: number; // tap on "รับสาย" → first sound of น้องหลาน
  voice?: Record<string, number>; // filler, ack_topic, nudge, check
  stt?: SttCounts; // lines heard per speech-to-text engine
}

export const runDemoCall = (
  body: { elder_id: string; call_id?: string; client?: ClientMetrics } & (
    | { scenario_id: string }
    | { transcript: { speaker: "ai" | "elder"; text: string; asr_confidence?: number }[] }
  ),
) => call<DemoCallResult>("POST", "/v1/demo/calls", { body });

export const runLiveTurn = (body: {
  call_id?: string;
  voice_call_id?: string;
  elder_id: string;
  role: "ai" | "elder";
  scenario_id: string | null;
  history: { speaker: "ai" | "elder"; text: string; asr_confidence?: number }[];
}) => call<LiveTurn>("POST", "/v1/demo/live/turn", { body });

/**
 * น้องหลาน's next line for /call as NDJSON (one sentence per line, then {"type":"done"}).
 * Returns the backend's body stream so the page can speak the first sentence early.
 */
export async function streamLiveTurn(
  body: {
    call_id?: string;
    elder_id?: string;
    history: { speaker: "ai" | "elder"; text: string; asr_confidence?: number }[];
  },
  who: "osm" | "elder" = "osm",
): Promise<ReadableStream<Uint8Array>> {
  const base = process.env.BACKEND_URL;
  const token = process.env.INTERNAL_API_TOKEN;
  if (!base || !token) throw new Error("BACKEND_URL and INTERNAL_API_TOKEN must be set");
  const res = await fetch(`${base}${who === "elder" ? "/v1/elder" : "/v1/demo"}/live/turn/stream`, {
    method: "POST",
    headers: {
      ...(await baseHeaders(token)),
      ...(await elderAuth(who)),
      "Content-Type": "application/json",
      Accept: "application/x-ndjson",
    },
    body: JSON.stringify(body),
    cache: "no-store",
  });
  if (!res.ok || !res.body) {
    const err = (await res.json().catch(() => ({}))) as { error?: string };
    throw new ApiError(res.status, err.error ?? "http_error");
  }
  return res.body;
}

/** While the phone rings: wake the elder's AgentCore session, fetch memory, get the fixed intro. */
type WarmResult = { intro: string; address?: string; gender?: "male" | "female" };
export const warmCall = (
  body: { call_id: string; elder_id?: string },
  who: "osm" | "elder" = "osm",
) =>
  who === "elder"
    ? call<WarmResult>("POST", "/v1/elder/live/warm", {
        body: { call_id: body.call_id },
        auth: "elder",
      })
    : call<WarmResult>("POST", "/v1/demo/live/warm", { body });

export const resetDemo = () => call<{ ok: boolean }>("POST", "/v1/demo/reset", { body: {} });

export type DemoVoiceOption = { key: string; label: string; gender: "male" | "female" };
/** Ready-made voices and the one each demo elder uses (demo อสม.'s elders only). */
export const getDemoVoices = () =>
  call<{ voices: DemoVoiceOption[]; current: Record<string, string> }>("GET", "/v1/demo/voices");
export const setDemoVoice = (elderId: string, voice: string) =>
  call<{ ok: boolean; voice: string }>("POST", "/v1/demo/voice", {
    body: { elder_id: elderId, voice },
  });

/**
 * น้องหลาน's voice: one sentence → audio (ElevenLabs behind the backend, cached there).
 * null = say it as text (the backend answered 204: TTS down, too long or over the call's cap).
 */
export async function synthesizeSpeech(
  callId: string,
  text: string,
  elderId?: string,
  who: "osm" | "elder" = "osm",
  demoVoice?: { opening?: boolean; voice_grant?: string },
): Promise<{ audio: ArrayBuffer; mime: string; cached: boolean } | null> {
  const base = process.env.BACKEND_URL;
  const token = process.env.INTERNAL_API_TOKEN;
  if (!base || !token) throw new Error("BACKEND_URL and INTERNAL_API_TOKEN must be set");
  const path =
    who === "elder" ? "/v1/elder/tts" : demoVoice ? "/v1/demo/voice/tts" : "/v1/demo/tts";
  const res = await fetch(`${base}${path}`, {
    method: "POST",
    headers: {
      ...(await baseHeaders(token)),
      ...(await elderAuth(who)),
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ call_id: callId, text, elder_id: elderId, ...demoVoice }),
    cache: "no-store",
  });
  if (res.status === 204) return null;
  if (!res.ok) throw new ApiError(res.status, "tts_failed");
  return {
    audio: await res.arrayBuffer(),
    mime: res.headers.get("content-type") ?? "audio/mpeg",
    cached: res.headers.get("x-tts-cached") === "1",
  };
}

export const register = (payload: RegisterPayload) =>
  call<RegisterResult>("POST", "/v1/public/register", { body: payload });

// /v1/family/* — guardian dashboard via LINE Login (LIFF). The session cookie is ltr_family.
export const familyLogin = (idToken: string) =>
  call<LoginResult>("POST", "/v1/family/login", { body: { id_token: idToken } });

export const getFamilyDashboard = () =>
  call<FamilyDashboard>("GET", "/v1/family/dashboard", { auth: "family" });

export const getFamilyDaily = (elderId?: string, date?: string) => {
  const q = new URLSearchParams();
  if (elderId) q.set("elder", elderId);
  if (date) q.set("date", date);
  const qs = q.toString();
  return call<FamilyDaily>("GET", `/v1/family/daily${qs ? `?${qs}` : ""}`, { auth: "family" });
};

// The family's question of the day (§00.7 ElderMate): asked naturally in the next call.
export const getFamilyQuestion = (elderId: string) =>
  call<{ day: string; text: string | null }>("GET", `/v1/family/question/${seg(elderId)}`, {
    auth: "family",
  });

export const askFamilyQuestion = (elderId: string, text: string) =>
  call<{ ok: boolean; day: string; text: string }>("POST", "/v1/family/question", {
    auth: "family",
    body: { elder_id: elderId, text },
  });

// What the family sets for the assistant (§00.7): name, preset voice, address term, dialect, topics.
export const getAssistantSettings = (elderId: string) =>
  call<AssistantSettingsData>("GET", `/v1/family/settings/${seg(elderId)}`, { auth: "family" });

export const putAssistantSettings = (elderId: string, settings: AssistantSettings) =>
  call<{ ok: boolean }>("PUT", `/v1/family/settings/${seg(elderId)}`, {
    auth: "family",
    body: settings,
  });

/** The family sets when น้องหลาน calls by itself, and turns it on or off (4 Dec). */
export const putCallTime = (elderId: string, callTime: string, autoCall: boolean) =>
  call<{ ok: boolean }>("PUT", `/v1/family/call-time/${seg(elderId)}`, {
    auth: "family",
    body: { call_time: callTime, auto_call: autoCall },
  });

// LINE menu "ตั้งค่าการแจ้งเตือน" (5 Dec): this LINE account's green card on/off
export const putFamilyNotify = (elderId: string, notifyGreen: boolean) =>
  call<{ ok: boolean }>("PUT", `/v1/family/notify/${seg(elderId)}`, {
    auth: "family",
    body: { notify_green: notifyGreen },
  });

// What น้องหลาน remembers (AgentCore Memory), §00.2: families see, and delete, it.
export const getFamilyMemories = () =>
  call<FamilyMemories>("GET", "/v1/family/memories", { auth: "family" });

export const deleteFamilyMemory = (elderId: string, recordId: string) =>
  call<{ ok: boolean }>("DELETE", `/v1/family/memories/${seg(elderId)}/${seg(recordId)}`, {
    auth: "family",
  });

// Consent (1) withdrawn (3 Dec): the page asked twice, so the request says confirm: true.
export const withdrawConsentFamily = (elderId: string) =>
  call<WithdrawResult>("POST", `/v1/family/elders/${seg(elderId)}/withdraw-consent`, {
    auth: "family",
    body: { confirm: true },
  });

export const withdrawConsentOsm = (elderId: string) =>
  osm(() =>
    call<WithdrawResult>("POST", `/v1/osm/elders/${seg(elderId)}/withdraw-consent`, {
      auth: true,
      body: { confirm: true },
    }),
  );

export const deleteAllFamilyMemories = (elderId: string) =>
  call<{ ok: boolean; deleted: number }>("DELETE", `/v1/family/memories/${seg(elderId)}`, {
    auth: "family",
  });

/** The elder's session for /v1/elder/* (the streaming and audio calls build their own fetch). */
async function elderAuth(who: "osm" | "elder"): Promise<Record<string, string>> {
  if (who !== "elder") return {};
  const s = await session("elder");
  return s ? { Authorization: `Bearer ${s}` } : {};
}

// /v1/elder/* — the elder's call in LINE (LIFF /family/call, §00.1). Session cookie ltr_elder.
export const elderLogin = (idToken: string) =>
  call<LoginResult & { name: string }>("POST", "/v1/elder/login", { body: { id_token: idToken } });

export const getElderMe = () =>
  call<{ id: string; name: string }>("GET", "/v1/elder/me", { auth: "elder" });

export const getElderSttSession = () =>
  call<{ url: string; expires_in: number; sample_rate: number; language: string }>(
    "POST",
    "/v1/elder/stt/session",
    { auth: "elder" },
  );

export const runElderTurn = (body: {
  call_id: string;
  history: { speaker: "ai" | "elder"; text: string }[];
}) => call<LiveTurn>("POST", "/v1/elder/live/turn", { body, auth: "elder" });

export const sendElderCall = (body: {
  call_id: string;
  transcript: { speaker: "ai" | "elder"; text: string }[];
  client?: ClientMetrics;
}) => call<DemoCallResult>("POST", "/v1/elder/calls", { body, auth: "elder" });

// อสม.: link the elder's own LINE (code LTE-xxxxxx) and send "น้องหลานโทรมา".
export const createElderLineCode = (elderId: string) =>
  osm(() =>
    call<{ code: string; expires_at: string }>(
      "POST",
      `/v1/osm/elders/${seg(elderId)}/line-link-code`,
      { auth: true },
    ),
  );

export const getElderLine = (elderId: string) =>
  osm(() =>
    call<{ linked: boolean; liff: boolean; auto_call?: boolean; call_time?: string }>(
      "GET",
      `/v1/osm/elders/${seg(elderId)}/line`,
      {
        auth: true,
      },
    ),
  );

/** The อสม.'s notice of the day (hot weather, PM2.5, rain, vaccine day), 4 Dec. */
export type OsmNotice = {
  day: string;
  key: string | null;
  choices: { key: string; label: string; text: string }[];
};
export const getOsmNotice = () =>
  osm(() => call<OsmNotice>("GET", "/v1/osm/notice", { auth: true }));
export const putOsmNotice = (key: string | null) =>
  osm(() => call<{ ok: boolean }>("PUT", "/v1/osm/notice", { auth: true, body: { key } }));

/** Calls by themselves at call_time on/off for one elder (4 Dec). */
export const setAutoCall = (elderId: string, enabled: boolean) =>
  osm(() =>
    call<{ ok: boolean; auto_call: boolean }>("POST", `/v1/osm/elders/${seg(elderId)}/auto-call`, {
      auth: true,
      body: { enabled },
    }),
  );

export const ringElder = (elderId: string) =>
  osm(() => call<{ ok: boolean }>("POST", `/v1/osm/elders/${seg(elderId)}/ring`, { auth: true }));
