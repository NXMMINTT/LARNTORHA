// POST /call/turn — น้องหลาน's next line for the /call page, streamed one sentence at a time
// (NDJSON from the backend, which streams from AgentCore Runtime). The page speaks the first
// sentence while the rest is still being written (CLAUDE.md §00.7: answer within ~2 s).
// Same guards as liveTurnAction: DEMO_MODE, a logged-in อสม., and an elder they can see.
import { NextResponse, type NextRequest } from "next/server";

import { ApiError, getDashboard, isDemoMode, streamLiveTurn } from "@/lib/api";

const MAX_TEXT = 1000; // backend TranscriptTurn.text limit
const MAX_HISTORY = 60; // backend LiveStreamIn limit

export async function POST(request: NextRequest) {
  if (!isDemoMode()) return NextResponse.json({ error: "not_found" }, { status: 404 });
  const body = (await request.json().catch(() => null)) as {
    elder_id?: unknown;
    call_id?: unknown;
    history?: unknown;
  } | null;
  const callId =
    typeof body?.call_id === "string" && /^[A-Za-z0-9_-]{8,64}$/.test(body.call_id)
      ? body.call_id
      : undefined;
  const elderId = typeof body?.elder_id === "string" ? body.elder_id : "";
  // getDashboard redirects to /login when the session is missing or expired.
  if (!elderId || !(await getDashboard()).rows.some((r) => r.elder_id === elderId)) {
    return NextResponse.json({ error: "elder_not_found" }, { status: 404 });
  }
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
    .map((t) => {
      // Transcribe's confidence (0-1) lets the backend ask back instead of guessing.
      const c = (t as { asr_confidence?: unknown }).asr_confidence;
      const ok = typeof c === "number" && c >= 0 && c <= 1;
      return { speaker: t.speaker, text: t.text.slice(0, MAX_TEXT), ...(ok ? { asr_confidence: c } : {}) };
    })
    .slice(-MAX_HISTORY);
  try {
    const stream = await streamLiveTurn({ elder_id: elderId, history, call_id: callId });
    return new Response(stream, {
      headers: {
        "Content-Type": "application/x-ndjson; charset=utf-8",
        "Cache-Control": "no-store",
        "X-Accel-Buffering": "no",
      },
    });
  } catch (e) {
    const status = e instanceof ApiError && e.status === 429 ? 429 : 502;
    return NextResponse.json(
      { error: status === 429 ? "rate_limited" : "turn_failed" },
      { status },
    );
  }
}
