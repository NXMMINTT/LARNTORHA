// POST /family/call/warm — the LINE call page is open and ringing: wake the elder's AgentCore
// session, fetch memory, return the fixed intro. The elder session cookie is the only key.
import { NextResponse, type NextRequest } from "next/server";

import { ApiError, warmCall } from "@/lib/api";

const CALL_ID = /^[A-Za-z0-9_-]{8,48}$/;

export async function POST(request: NextRequest) {
  const body = (await request.json().catch(() => null)) as { call_id?: unknown } | null;
  const callId = typeof body?.call_id === "string" && CALL_ID.test(body.call_id) ? body.call_id : "";
  if (!callId) return NextResponse.json({ error: "bad_request" }, { status: 422 });
  try {
    const { intro, address, gender } = await warmCall({ call_id: callId }, "elder");
    // gender = the voice the family picked: the page says its fixed lines in that voice.
    return NextResponse.json({ intro, address, gender }, { headers: { "Cache-Control": "no-store" } });
  } catch (e) {
    const status = e instanceof ApiError && (e.status === 429 || e.status === 401) ? e.status : 502;
    return NextResponse.json({ error: "warm_failed" }, { status });
  }
}
