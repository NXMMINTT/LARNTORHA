"use client";
// Reads /call/turn (NDJSON): {"type":"sentence","text"} lines as น้องหลาน writes them, then
// {"type":"done","turn"}. onSentence fires for each sentence so the page can speak it at once.
import type { LiveTurn } from "@/lib/types";

export type StreamResult =
  { ok: true; turn: LiveTurn } | { ok: false; said: string[]; rateLimited: boolean };

export async function streamTurn(
  elderId: string,
  history: { speaker: "ai" | "elder"; text: string; asr_confidence?: number }[],
  onSentence: (text: string) => void,
  signal?: AbortSignal,
  callId?: string,
  url = "/call/turn", // /family/call/turn for the elder's call in LINE
): Promise<StreamResult> {
  const said: string[] = [];
  try {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ elder_id: elderId, history, call_id: callId }),
      signal,
    });
    if (!res.ok || !res.body) return { ok: false, said, rateLimited: res.status === 429 };
    const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (value) buffer += value;
      const lines = buffer.split("\n");
      buffer = done ? "" : (lines.pop() ?? "");
      for (const line of lines) {
        if (!line.trim()) continue;
        const event = JSON.parse(line) as
          { type: "sentence"; text: string } | { type: "done"; turn: LiveTurn };
        if (event.type === "sentence" && event.text) {
          said.push(event.text);
          onSentence(event.text);
        } else if (event.type === "done") {
          return { ok: true, turn: event.turn };
        }
      }
      if (done) break;
    }
  } catch {
    // network drop, aborted, or a broken line: the caller keeps what was said
  }
  return { ok: false, said, rateLimited: false };
}
