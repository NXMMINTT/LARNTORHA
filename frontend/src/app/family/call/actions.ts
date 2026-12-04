"use server";
// The elder's call in LINE (LIFF /family/call, CLAUDE.md §00.1). Every action works with the
// elder session cookie (ltr_elder) only; the backend checks it and picks the elder itself.
import { cookies } from "next/headers";

import type { DemoState, LiveTurnResult } from "@/app/demo/actions";
import { sttCounts } from "@/lib/stt";
import {
  ApiError,
  elderLogin,
  getElderSttSession,
  runElderTurn,
  sendElderCall,
  type ClientMetrics,
} from "@/lib/api";
import { ELDER_COOKIE } from "@/lib/constants";

import type { FamilyLoginResult } from "../actions";

const CALL_ID = /^[A-Za-z0-9_-]{8,48}$/;
const MAX_TEXT = 1000;
const AGAIN = "ขออภัย ระบบขัดข้องชั่วคราว กรุณาลองอีกครั้ง";

type Turn = { speaker: "ai" | "elder"; text: string };

function cleanTurns(raw: unknown, max: number): Turn[] {
  return (Array.isArray(raw) ? raw : [])
    .filter(
      (t): t is Turn =>
        !!t &&
        typeof t === "object" &&
        ((t as Turn).speaker === "ai" || (t as Turn).speaker === "elder") &&
        typeof (t as Turn).text === "string" &&
        (t as Turn).text.trim() !== "",
    )
    .map((t) => {
      // Transcribe's confidence (0-1): lets the backend ask back, and mark a poorly heard call.
      const c = (t as { asr_confidence?: unknown }).asr_confidence;
      const ok = typeof c === "number" && c >= 0 && c <= 1;
      return {
        speaker: t.speaker,
        text: t.text.trim().slice(0, MAX_TEXT),
        ...(ok ? { asr_confidence: c } : {}),
      };
    })
    .slice(-max);
}

function why(e: unknown): string {
  if (e instanceof ApiError && e.status === 401) {
    return "หมดเวลาสาย กรุณากดรับสายจากข้อความใน LINE อีกครั้ง";
  }
  if (e instanceof ApiError && e.status === 429) {
    return "ใช้งานถี่เกินไป กรุณารอประมาณ 1 นาทีแล้วลองอีกครั้ง";
  }
  if (e instanceof ApiError && e.status === 409) return "ส่งสรุปของสายนี้ไปแล้ว";
  return AGAIN;
}

/** LIFF ID token -> backend checks it with LINE and that this LINE is an elder's -> cookie. */
export async function elderLoginAction(idToken: string): Promise<FamilyLoginResult> {
  if (!idToken) return { ok: false, error: "ยืนยันตัวตนกับ LINE ไม่สำเร็จ กรุณาลองใหม่" };
  let result;
  try {
    result = await elderLogin(idToken);
  } catch (e) {
    if (e instanceof ApiError && e.status === 403) {
      return {
        ok: false,
        error: "LINE นี้ยังไม่ได้เชื่อมกับน้องหลาน กรุณาขอรหัส LTE จาก อสม. แล้วพิมพ์ในแชตหลานโทรหา",
      };
    }
    return { ok: false, error: why(e) };
  }
  (await cookies()).set(ELDER_COOKIE, result.session, {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    path: "/family/call",
    expires: new Date(result.expires_at),
  });
  return { ok: true };
}

export async function elderSttAction(): Promise<{ ok: true; url: string } | { ok: false }> {
  try {
    const { url } = await getElderSttSession();
    return { ok: true, url };
  } catch {
    return { ok: false };
  }
}

export async function elderTurnAction(history: unknown, callId: string): Promise<LiveTurnResult> {
  if (!CALL_ID.test(callId)) return { ok: false, message: AGAIN };
  try {
    const turn = await runElderTurn({ call_id: callId, history: cleanTurns(history, 60) });
    return { ok: true, turn };
  } catch (e) {
    return { ok: false, message: why(e) };
  }
}

const clamp = (n: unknown, max: number) => Math.max(0, Math.min(max, Math.round(Number(n) || 0)));

function metrics(raw: FormDataEntryValue | null): ClientMetrics | undefined {
  let v: Partial<ClientMetrics>;
  try {
    v = JSON.parse(String(raw ?? "")) as Partial<ClientMetrics>;
  } catch {
    return undefined;
  }
  if (!v || typeof v !== "object") return undefined;
  const nums = (a: unknown) =>
    (Array.isArray(a) ? a : [])
      .filter((n): n is number => Number.isFinite(n))
      .slice(0, 50)
      .map((n) => clamp(n, 120000));
  const errors: Record<string, number> = {};
  for (const [k, n] of Object.entries(v.errors ?? {})) {
    if (/^[a-z_]{1,32}$/.test(k)) errors[k] = clamp(n, 1000);
  }
  const voice: Record<string, number> = {};
  for (const k of ["filler", "ack_topic", "nudge", "check"]) {
    const n = (v.voice as Record<string, unknown> | undefined)?.[k];
    if (typeof n === "number" && Number.isFinite(n)) voice[k] = Math.min(999, Math.max(0, Math.round(n)));
  }
  return {
    duration_sec: clamp(v.duration_sec, 3600),
    stt_seconds: clamp(v.stt_seconds, 3600),
    first_ms: nums(v.first_ms),
    full_ms: nums(v.full_ms),
    errors,
    voice,
    stt: sttCounts((v as { stt?: unknown }).stt),
    ...(typeof v.answer_ms === "number" ? { answer_ms: clamp(v.answer_ms, 120000) } : {}),
  };
}

/** Hang up: the chat goes into the same pipeline as every call (summary, LINE card, memory). */
export async function elderHangUpAction(_prev: DemoState, fd: FormData): Promise<DemoState> {
  const callId = String(fd.get("call_id") ?? "");
  let parsed: unknown = [];
  try {
    parsed = JSON.parse(String(fd.get("turns") ?? "[]"));
  } catch {
    parsed = [];
  }
  const transcript = cleanTurns(parsed, 200);
  if (!CALL_ID.test(callId) || !transcript.some((t) => t.speaker === "elder")) {
    return { kind: "error", message: "ยังไม่มีคำพูดในสายนี้ จึงไม่มีสรุปส่งไป" };
  }
  try {
    const client = metrics(fd.get("client"));
    const result = await sendElderCall({
      call_id: callId,
      transcript,
      ...(client ? { client } : {}),
    });
    return { kind: "done", result, elderName: "" };
  } catch (e) {
    return { kind: "error", message: why(e) };
  }
}
