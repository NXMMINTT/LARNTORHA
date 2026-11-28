// POST /family/call/tts — one sentence of น้องหลาน as audio for the elder's call in LINE.
// 204 = no audio: the page shows the sentence as text and the call goes on.
import { NextResponse, type NextRequest } from "next/server";

import { synthesizeSpeech } from "@/lib/api";

const CALL_ID = /^[A-Za-z0-9_-]{8,48}$/;
const MAX_TEXT = 300;

export async function POST(request: NextRequest) {
  const body = (await request.json().catch(() => null)) as {
    call_id?: unknown;
    text?: unknown;
  } | null;
  const callId = typeof body?.call_id === "string" ? body.call_id : "";
  const text = typeof body?.text === "string" ? body.text.trim() : "";
  if (!CALL_ID.test(callId) || !text || text.length > MAX_TEXT) {
    return NextResponse.json({ error: "bad_request" }, { status: 422 });
  }
  try {
    const speech = await synthesizeSpeech(callId, text, undefined, "elder");
    if (!speech) return new NextResponse(null, { status: 204 });
    return new NextResponse(speech.audio, {
      status: 200,
      headers: { "Content-Type": speech.mime, "Cache-Control": "no-store" },
    });
  } catch {
    return new NextResponse(null, { status: 204 });
  }
}
