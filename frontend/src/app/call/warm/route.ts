// POST /call/warm — while the phone rings on /call or /demo (before anyone answers): wake the
// elder's AgentCore session and fetch their memory, and return the fixed intro (greeting + "I am
// an AI") whose audio the page fetches at once. No call record, no model call.
// Same guards as /call/turn: DEMO_MODE, a logged-in อสม., and an elder they can see.
import { NextResponse, type NextRequest } from "next/server";

import { getDashboard, isDemoMode, warmCall } from "@/lib/api";

const CALL_ID = /^[A-Za-z0-9_-]{8,64}$/;

export async function POST(request: NextRequest) {
  if (!isDemoMode()) return NextResponse.json({ error: "not_found" }, { status: 404 });
  const body = (await request.json().catch(() => null)) as {
    elder_id?: unknown;
    call_id?: unknown;
  } | null;
  const callId = typeof body?.call_id === "string" && CALL_ID.test(body.call_id) ? body.call_id : "";
  const elderId = typeof body?.elder_id === "string" ? body.elder_id : "";
  if (!callId) return NextResponse.json({ error: "bad_request" }, { status: 422 });
  // getDashboard redirects to /login when the session is missing or expired.
  if (!elderId || !(await getDashboard()).rows.some((r) => r.elder_id === elderId)) {
    return NextResponse.json({ error: "elder_not_found" }, { status: 404 });
  }
  try {
    const { intro, address, gender } = await warmCall({ call_id: callId, elder_id: elderId });
    // gender = the voice the family picked: the page says its fixed lines in that voice.
    return NextResponse.json({ intro, address, gender }, { headers: { "Cache-Control": "no-store" } });
  } catch {
    return NextResponse.json({ error: "warm_failed" }, { status: 502 });
  }
}
