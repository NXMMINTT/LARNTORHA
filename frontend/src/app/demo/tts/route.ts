import { NextResponse, type NextRequest } from "next/server";

import { getMe, isDemoMode, synthesizeSpeech } from "@/lib/api";

const CALL_ID = /^[A-Za-z0-9_-]{8,64}$/;
const MAX_TEXT = 300;

export async function POST(request: NextRequest) {
  if (!isDemoMode()) return new NextResponse(null, { status: 404 });
  await getMe();
  const body = (await request.json().catch(() => null)) as {
    call_id?: unknown;
    text?: unknown;
    opening?: unknown;
    voice_grant?: unknown;
    elder_id?: unknown;
  } | null;
  const callId = typeof body?.call_id === "string" ? body.call_id : "";
  const text = typeof body?.text === "string" ? body.text.trim() : "";
  if (!CALL_ID.test(callId) || !text || text.length > MAX_TEXT) {
    return new NextResponse(null, { status: 422 });
  }
  const grant =
    typeof body?.voice_grant === "string" && body.voice_grant.length <= 120
      ? body.voice_grant
      : undefined;
  // The family's voice for this elder (male Fee or female Erin), the same as /call/tts.
  const elderId =
    typeof body?.elder_id === "string" && /^[A-Za-z0-9_-]{1,64}$/.test(body.elder_id)
      ? body.elder_id
      : undefined;
  try {
    const speech = await synthesizeSpeech(callId, text, elderId, "osm", {
      opening: body?.opening === true,
      voice_grant: grant,
    });
    if (!speech) return new NextResponse(null, { status: 204 });
    return new NextResponse(speech.audio, {
      headers: { "Content-Type": speech.mime, "Cache-Control": "no-store" },
    });
  } catch {
    return new NextResponse(null, { status: 204 });
  }
}
