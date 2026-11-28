// POST /family/call/turn — น้องหลาน's next line for the elder's call in LINE, streamed one
// sentence at a time (same NDJSON as /call/turn). The elder session cookie is the only key:
// the backend takes the elder from it, so the page cannot ask for anyone else.
import { NextResponse, type NextRequest } from "next/server";

import { ApiError, streamLiveTurn } from "@/lib/api";

const MAX_TEXT = 1000;
const MAX_HISTORY = 60;
const CALL_ID = /^[A-Za-z0-9_-]{8,48}$/;

export async function POST(request: NextRequest) {
  const body = (await request.json().catch(() => null)) as {
    call_id?: unknown;
    history?: unknown;
  } | null;
  const callId =
    typeof body?.call_id === "string" && CALL_ID.test(body.call_id) ? body.call_id : "";
  if (!callId) return NextResponse.json({ error: "bad_request" }, { status: 422 });
  const raw: unknown[] = Array.isArray(body?.history) ? body.history : [];
  const history = raw
    .filter(
      (t): t is { speaker: "ai" | "elder"; text: string } =>
        !!t &&
        typeof t === "object" &&
        ((t as { speaker?: unknown }).speaker === "ai" ||
          (t as { speaker?: unknown }).speaker === "elder") &&
        typeof (t as { text?: unknown }).text === "string",
    )
    .map((t) => ({ speaker: t.speaker, text: t.text.slice(0, MAX_TEXT) }))
    .slice(-MAX_HISTORY);
  try {
    const stream = await streamLiveTurn({ history, call_id: callId }, "elder");
    return new Response(stream, {
      headers: {
        "Content-Type": "application/x-ndjson; charset=utf-8",
        "Cache-Control": "no-store",
        "X-Accel-Buffering": "no",
      },
    });
  } catch (e) {
    const status = e instanceof ApiError && (e.status === 429 || e.status === 401) ? e.status : 502;
    return NextResponse.json({ error: "turn_failed" }, { status });
  }
}
