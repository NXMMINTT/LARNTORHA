import { describe, expect, it } from "vitest";

import {
  crc32,
  decodeEventStream,
  encodeAudioEvent,
  encodeEventStream,
  EventStreamDecoder,
} from "@/components/demo/eventstream";

describe("AWS event-stream", () => {
  it("matches the standard CRC32 check vector", () => {
    expect(crc32(new TextEncoder().encode("123456789"))).toBe(0xcbf43926);
  });

  it("round trips the AudioEvent headers and binary PCM, including an empty end event", () => {
    for (const payload of [new Uint8Array([0, 128, 255, 127, 0, 0]), new Uint8Array(0)]) {
      const encoded = new Uint8Array(encodeAudioEvent(payload));
      const decoded = decodeEventStream(encoded);
      expect(decoded).toEqual({
        headers: {
          ":message-type": "event",
          ":event-type": "AudioEvent",
          ":content-type": "application/octet-stream",
        },
        payload,
      });
      expect(new DataView(encoded.buffer).getUint32(0)).toBe(encoded.length);
    }
  });

  it("decodes transcript JSON, split messages and coalesced messages", () => {
    const payload = new TextEncoder().encode(
      JSON.stringify({
        Transcript: {
          Results: [{ Alternatives: [{ Transcript: "สวัสดี" }], IsPartial: true, ResultId: "1" }],
        },
      }),
    );
    const headers = {
      ":message-type": "event",
      ":event-type": "TranscriptEvent",
      ":content-type": "application/json",
    };
    const message = new Uint8Array(encodeEventStream(headers, payload));
    const combined = new Uint8Array(message.length * 2);
    combined.set(message);
    combined.set(message, message.length);
    const decoder = new EventStreamDecoder();
    expect(decoder.push(combined.slice(0, 7))).toEqual([]);
    expect(decoder.push(combined.slice(7, 22))).toEqual([]);
    expect(decoder.push(combined.slice(22))).toEqual([
      { headers, payload },
      { headers, payload },
    ]);
  });

  it("rejects damaged preludes, payloads, checksums and truncated messages", () => {
    const message = new Uint8Array(encodeAudioEvent(new Uint8Array([1, 2])));
    for (const index of [0, 8, message.length - 5, message.length - 1]) {
      const damaged = message.slice();
      damaged[index] ^= 1;
      expect(() => decodeEventStream(damaged)).toThrow();
    }
    expect(() => decodeEventStream(message.slice(0, -1))).toThrow();
    expect(() => new EventStreamDecoder().push(new Uint8Array(12))).toThrow();
  });
});
