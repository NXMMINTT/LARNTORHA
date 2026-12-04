"use server";
// Demo mode actions (CLAUDE.md §7.6). Runs the same pipeline as POST /v1/calls, including real
// Bedrock calls. Guarded twice: DEMO_MODE must be on here and on the backend, and the elder must
// be one the logged-in อสม. can see.
import { revalidatePath } from "next/cache";

import {
  ApiError,
  getDashboard,
  getDemoScenarios,
  getMe,
  getSttSession,
  isDemoMode,
  resetDemo,
  runDemoCall,
  runLiveTurn,
  setDemoVoice,
} from "@/lib/api";
import type { ClientMetrics } from "@/lib/api";
import { sttCounts } from "@/lib/stt";
import type { DemoCallResult, LiveTurn } from "@/lib/types";

const RATE_LIMITED = "ใช้งานถี่เกินไป กรุณารอประมาณ 1 นาทีแล้วลองใหม่";
const ALREADY_SENT = "ส่งสรุปของสายนี้ไปแล้ว";

/** Polite Thai message for a failed backend call, with a short code to report (M3). */
function failMessage(e: unknown, what: string): string {
  if (e instanceof ApiError && e.status === 429) return RATE_LIMITED;
  if (e instanceof ApiError && e.status === 409) return ALREADY_SENT;
  const code = e instanceof ApiError ? ` (รหัส ${e.status})` : "";
  return `ขออภัย ${what} ระบบอาจขัดข้องชั่วคราว กรุณาลองใหม่อีกครั้ง${code}`;
}

const CALL_ID = /^[A-Za-z0-9_-]{8,48}$/;

/** The page's measurements, clamped to what the backend accepts (numbers only). */
function parseClientMetrics(raw: FormDataEntryValue | null): ClientMetrics | null {
  let v: unknown;
  try {
    v = JSON.parse(String(raw ?? ""));
  } catch {
    return null;
  }
  if (!v || typeof v !== "object") return null;
  const o = v as Record<string, unknown>;
  const int = (x: unknown, max: number) =>
    typeof x === "number" && Number.isFinite(x) ? Math.min(max, Math.max(0, Math.round(x))) : 0;
  const list = (x: unknown) => (Array.isArray(x) ? x : []).slice(-60).map((n) => int(n, 120_000));
  const errors: Record<string, number> = {};
  if (o.errors && typeof o.errors === "object") {
    for (const [k, n] of Object.entries(o.errors as Record<string, unknown>).slice(0, 12)) {
      if (/^[a-z_]{1,24}$/.test(k)) errors[k] = int(n, 999);
    }
  }
  const voice: Record<string, number> = {};
  for (const k of ["filler", "ack_topic", "nudge", "check"]) {
    const n = (o.voice as Record<string, unknown> | undefined)?.[k];
    if (typeof n === "number" && Number.isFinite(n)) voice[k] = Math.min(999, Math.max(0, Math.round(n)));
  }
  return {
    duration_sec: int(o.duration_sec, 3600),
    stt_seconds: int(o.stt_seconds, 3600),
    first_ms: list(o.first_ms),
    full_ms: list(o.full_ms),
    errors,
    voice,
    stt: sttCounts(o.stt),
    ...(typeof o.answer_ms === "number" ? { answer_ms: int(o.answer_ms, 120_000) } : {}),
  };
}

export type DemoState =
  | { kind: "idle" }
  | { kind: "error"; message: string }
  | { kind: "done"; result: DemoCallResult; elderName: string };

const MAX_TURNS = 200; // backend DemoCallIn limit
const MAX_TEXT = 1000; // backend TranscriptTurn.text limit

const AI_PREFIX = /^(ai|หลาน)\s*[:：]\s*/i;
const ELDER_PREFIX = /^(ผู้สูงอายุ|elder|ยาย|ตา)\s*[:：]\s*/i;

/** One turn per line. "AI:"/"หลาน:" and "ผู้สูงอายุ:" set the speaker; otherwise turns alternate. */
function parseTranscript(raw: string): { speaker: "ai" | "elder"; text: string }[] {
  const turns: { speaker: "ai" | "elder"; text: string }[] = [];
  for (const line of raw.split(/\r?\n/)) {
    let text = line.trim();
    if (!text) continue;
    let speaker: "ai" | "elder";
    if (AI_PREFIX.test(text)) {
      speaker = "ai";
      text = text.replace(AI_PREFIX, "");
    } else if (ELDER_PREFIX.test(text)) {
      speaker = "elder";
      text = text.replace(ELDER_PREFIX, "");
    } else {
      speaker = turns.length % 2 === 0 ? "ai" : "elder";
    }
    if (text) turns.push({ speaker, text: text.slice(0, MAX_TEXT) });
  }
  return turns.slice(0, MAX_TURNS);
}

export async function runDemoAction(_prev: DemoState, fd: FormData): Promise<DemoState> {
  if (!isDemoMode()) return { kind: "error", message: "โหมดเดโมปิดอยู่" };

  const elderId = String(fd.get("elder_id") ?? "");
  const elder = (await getDashboard()).rows.find((r) => r.elder_id === elderId);
  if (!elder) return { kind: "error", message: "กรุณาเลือกผู้สูงอายุ" };

  let body: Parameters<typeof runDemoCall>[0];
  if (fd.get("mode") === "turns") {
    // Live-call screen: the chat as JSON [{speaker, text}]. Validate shape and limits.
    let parsed: unknown;
    try {
      parsed = JSON.parse(String(fd.get("turns") ?? "[]"));
    } catch {
      parsed = [];
    }
    const transcript = (Array.isArray(parsed) ? parsed : [])
      .filter(
        (t): t is { speaker: "ai" | "elder"; text: string } =>
          !!t &&
          (t.speaker === "ai" || t.speaker === "elder") &&
          typeof t.text === "string" &&
          t.text.trim() !== "",
      )
      .map((t) => {
        // Transcribe's confidence (0-1): a poorly heard call is marked "ฟังไม่ชัด" for a person to check.
        const c = (t as { asr_confidence?: unknown }).asr_confidence;
        const ok = typeof c === "number" && c >= 0 && c <= 1;
        return {
          speaker: t.speaker,
          text: t.text.trim().slice(0, MAX_TEXT),
          ...(ok ? { asr_confidence: c } : {}),
        };
      })
      .slice(0, MAX_TURNS);
    if (!transcript.some((t) => t.speaker === "elder")) {
      return { kind: "error", message: "ยังไม่มีคำพูดของผู้สูงอายุในสายนี้" };
    }
    const callId = String(fd.get("call_id") ?? "");
    const client = parseClientMetrics(fd.get("client"));
    body = {
      elder_id: elderId,
      transcript,
      ...(CALL_ID.test(callId) ? { call_id: callId } : {}),
      ...(client ? { client } : {}),
    };
  } else if (fd.get("mode") === "typed") {
    const transcript = parseTranscript(String(fd.get("transcript") ?? ""));
    if (!transcript.some((t) => t.speaker === "elder")) {
      return { kind: "error", message: "พิมพ์บทสนทนาอย่างน้อย 2 บรรทัด (AI และผู้สูงอายุ)" };
    }
    body = { elder_id: elderId, transcript };
  } else {
    const scenarioId = String(fd.get("scenario_id") ?? "");
    if (!(await getDemoScenarios()).some((s) => s.id === scenarioId)) {
      return { kind: "error", message: "กรุณาเลือกสถานการณ์" };
    }
    body = { elder_id: elderId, scenario_id: scenarioId };
  }

  try {
    const result = await runDemoCall(body);
    revalidatePath("/dashboard", "layout");
    return { kind: "done", result, elderName: elder.name };
  } catch (e) {
    return { kind: "error", message: failMessage(e, "จำลองสายไม่สำเร็จ") };
  }
}

export type LiveTurnResult = { ok: true; turn: LiveTurn } | { ok: false; message: string };

/** Mint a short-lived STT URL only for an authenticated อสม. in demo mode. */
export async function sttSessionAction(): Promise<{ ok: true; url: string } | { ok: false }> {
  if (!isDemoMode()) return { ok: false };
  try {
    await getDashboard();
    const { url } = await getSttSession();
    return { ok: true, url };
  } catch {
    return { ok: false };
  }
}

/** Next line of the live call (น้องหลาน or the simulated elder), generated by the backend. */
export async function liveTurnAction(
  elderId: string,
  role: "ai" | "elder",
  scenarioId: string | null,
  history: { speaker: string; text: string }[],
  callId?: string,
  voiceCallId?: string,
): Promise<LiveTurnResult> {
  if (!isDemoMode()) return { ok: false, message: "โหมดเดโมปิดอยู่" };
  if (role !== "ai" && role !== "elder") return { ok: false, message: "role ไม่ถูกต้อง" };
  if (!(await getDashboard()).rows.some((r) => r.elder_id === elderId)) {
    return { ok: false, message: "ไม่พบผู้สูงอายุ" };
  }
  const clean = (Array.isArray(history) ? history : [])
    .filter(
      (t): t is { speaker: "ai" | "elder"; text: string } =>
        !!t && (t.speaker === "ai" || t.speaker === "elder") && typeof t.text === "string",
    )
    .map((t) => {
      // Keep Transcribe's confidence: the backend asks again / confirms a misheard danger word.
      const c = (t as { asr_confidence?: unknown }).asr_confidence;
      const ok = typeof c === "number" && c >= 0 && c <= 1;
      return { speaker: t.speaker, text: t.text.slice(0, MAX_TEXT), ...(ok ? { asr_confidence: c } : {}) };
    })
    .slice(-60); // backend LiveTurnIn limit
  try {
    const turn = await runLiveTurn({
      ...(typeof callId === "string" && CALL_ID.test(callId) ? { call_id: callId } : {}),
      ...(typeof voiceCallId === "string" && CALL_ID.test(voiceCallId)
        ? { voice_call_id: voiceCallId }
        : {}),
      elder_id: elderId,
      role,
      scenario_id: typeof scenarioId === "string" ? scenarioId : null,
      history: clean,
    });
    return { ok: true, turn };
  } catch (e) {
    return { ok: false, message: failMessage(e, "AI ตอบไม่สำเร็จ") };
  }
}

// The demo อสม. account (backend/app/repo/seed.py OSM_ID). Only it may reset the demo data.
const DEMO_OSM_ID = "osm_0000000000000000demo";

export async function resetDemoAction(): Promise<void> {
  if (!isDemoMode()) return;
  // Code review S1: a cookie alone is not enough; the session must be the demo อสม.
  const me = await getMe().catch(() => null);
  if (!me || me.id !== DEMO_OSM_ID) return;
  await resetDemo();
  revalidatePath("/", "layout");
}

/** /demo voice picker: switch น้องหลาน's ready-made voice for a demo elder (never a real family's). */
export async function setDemoVoiceAction(
  elderId: string,
  voice: string,
): Promise<{ ok: true } | { ok: false; message: string }> {
  if (!isDemoMode()) return { ok: false, message: "โหมดเดโมปิดอยู่" };
  if (!(await getDashboard()).rows.some((r) => r.elder_id === elderId)) {
    return { ok: false, message: "ไม่พบผู้สูงอายุ" };
  }
  try {
    await setDemoVoice(elderId, voice);
    revalidatePath("/demo"); // the picker shows the saved voice when this elder is picked again
    return { ok: true };
  } catch (e) {
    return { ok: false, message: failMessage(e, "เปลี่ยนเสียงไม่สำเร็จ") };
  }
}
