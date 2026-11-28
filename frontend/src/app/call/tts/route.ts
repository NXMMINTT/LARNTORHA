// POST /call/tts — one sentence of น้องหลาน as audio for the /call page.
// The browser never calls the backend directly (CLAUDE.md §3): this route checks DEMO_MODE and
// the อสม. session, then asks the backend (which holds the ElevenLabs key and the cache).
// 204 = no audio: the page shows the sentence as text and the call goes on.
import { NextResponse, type NextRequest } from "next/server";

import { getMe, isDemoMode, synthesizeSpeech } from "@/lib/api";

const CALL_ID = /^[A-Za-z0-9_-]{8,64}$/;
const MAX_TEXT = 300; // backend: one sentence per request

export async function POST(request: NextRequest) {
  if (!isDemoMode()) return NextResponse.json({ error: "not_found" }, { status: 404 });
  await getMe(); // redirects to /login when the session is missing or expired
  const body = (await request.json().catch(() => null)) as {
    call_id?: unknown;
    text?: unknown;
    elder_id?: unknown;
  } | null;
  const callId = typeof body?.call_id === "string" ? body.call_id : "";
  const text = typeof body?.text === "string" ? body.text.trim() : "";
  if (!CALL_ID.test(callId) || !text || text.length > MAX_TEXT) {
    return NextResponse.json({ error: "bad_request" }, { status: 422 });
  }
  try {
    const elderId =
      typeof body?.elder_id === "string" && /^[A-Za-z0-9_-]{1,64}$/.test(body.elder_id)
        ? body.elder_id
        : undefined;
    const speech = await synthesizeSpeech(callId, text, elderId);
    if (!speech) return new NextResponse(null, { status: 204 });
    return new NextResponse(speech.audio, {
      status: 200,
      headers: {
        "Content-Type": speech.mime,
        "Cache-Control": "no-store",
        "X-TTS-Cached": speech.cached ? "1" : "0",
      },
    });
  } catch {
    return new NextResponse(null, { status: 204 }); // never stall the call on TTS
  }
}
