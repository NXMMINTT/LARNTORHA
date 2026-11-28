import { afterEach, describe, expect, it, vi } from "vitest";

import { streamTurn } from "@/components/call/turnStream";

/** A /call/turn response whose body arrives in the given chunks. */
function ndjson(chunks: string[], status = 200, cut = false): Response {
  const enc = new TextEncoder();
  const queue = [...chunks];
  const body = new ReadableStream<Uint8Array>({
    pull(c) {
      const next = queue.shift();
      if (next !== undefined) c.enqueue(enc.encode(next));
      else if (cut) c.error(new Error("network"));
      else c.close();
    },
  });
  return new Response(body, { status });
}

afterEach(() => vi.unstubAllGlobals());

const TURN = { speaker: "ai", text: "ก ครับ ข ครับ", end: false, source: "bedrock", urgent: null };

describe("streamTurn", () => {
  it("hands over each sentence as it arrives, even split across chunks", async () => {
    const lines = [
      '{"type":"sentence","text":"ก ครับ"}\n{"type":"sen',
      'tence","text":"ข ครับ"}\n',
      JSON.stringify({ type: "done", turn: TURN }) + "\n",
    ];
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(ndjson(lines)));
    const heard: string[] = [];
    const res = await streamTurn("e1", [], (t) => heard.push(t));
    expect(heard).toEqual(["ก ครับ", "ข ครับ"]);
    expect(res).toEqual({ ok: true, turn: TURN });
  });

  it("keeps what was said when the stream is cut", async () => {
    const lines = ['{"type":"sentence","text":"ก ครับ"}\n'];
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(ndjson(lines, 200, true)));
    const res = await streamTurn("e1", [], () => {});
    expect(res).toEqual({ ok: false, said: ["ก ครับ"], rateLimited: false });
  });

  it("reports the rate limit", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(ndjson(["{}"], 429)));
    const res = await streamTurn("e1", [], () => {});
    expect(res).toEqual({ ok: false, said: [], rateLimited: true });
  });

  it("returns not ok when the network is down", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
    expect(await streamTurn("e1", [], () => {})).toEqual({
      ok: false,
      said: [],
      rateLimited: false,
    });
  });
});
