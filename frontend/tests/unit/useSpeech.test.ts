import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

// Exercise the hook's async lifecycle with deterministic browser APIs, without a microphone,
// React DOM, or any AWS calls. State slots represent listening, interim, and error respectively.
const harness = vi.hoisted(() => ({ states: [] as unknown[], cleanup: (() => {}) as () => void }));
vi.mock("react", () => ({
  useCallback: <T>(fn: T) => fn,
  useRef: <T>(current: T) => ({ current }),
  useState: <T>(value: T) => {
    const index = harness.states.push(value) - 1;
    return [
      value,
      (next: T) => {
        harness.states[index] = next;
      },
    ];
  },
  useEffect: (effect: () => () => void) => {
    harness.cleanup = effect();
  },
  useSyncExternalStore: (_subscribe: unknown, snapshot: () => boolean) => snapshot(),
}));
vi.mock("@/app/demo/actions", () => ({ sttSessionAction: vi.fn() }));

import { sttSessionAction } from "@/app/demo/actions";
import { decodeEventStream, encodeEventStream } from "@/components/demo/eventstream";
import { useSpeech } from "@/components/demo/useSpeech";

class FakeSocket {
  static CONNECTING = 0;
  static OPEN = 1;
  static CLOSING = 2;
  static instances: FakeSocket[] = [];
  readyState = 0;
  binaryType = "";
  onopen: (() => void) | null = null;
  onmessage: ((event: { data: ArrayBuffer }) => void) | null = null;
  onclose: (() => void) | null = null;
  onerror: (() => void) | null = null;
  send = vi.fn();
  close = vi.fn(() => {
    this.readyState = 3;
  });
  constructor(public url: string) {
    FakeSocket.instances.push(this);
  }
  open() {
    this.readyState = 1;
    this.onopen?.();
  }
  transcript(id: string, text: string, partial: boolean) {
    this.onmessage?.({
      data: encodeEventStream(
        { ":message-type": "event", ":event-type": "TranscriptEvent" },
        new TextEncoder().encode(
          JSON.stringify({
            Transcript: {
              Results: [
                {
                  ResultId: id,
                  IsPartial: partial,
                  Alternatives: [{ Transcript: text }],
                },
              ],
            },
          }),
        ),
      ),
    });
  }
}

const track = { stop: vi.fn(), onended: null };
const captured = { getTracks: () => [track] };
const getUserMedia = vi.fn();
const connect = vi.fn();
const disconnect = vi.fn();

class FakeContext {
  static instances: FakeContext[] = [];
  sampleRate = 48000;
  destination = {};
  get audioWorklet() {
    return { addModule: vi.fn().mockResolvedValue(undefined) };
  }
  resume = vi.fn().mockResolvedValue(undefined);
  close = vi.fn().mockResolvedValue(undefined);
  createMediaStreamSource = () => ({ connect, disconnect });
  createGain = () => ({ gain: { value: 1 }, connect, disconnect });
  constructor() {
    FakeContext.instances.push(this);
  }
}

class FakeWorklet {
  static instances: FakeWorklet[] = [];
  port = { onmessage: null as ((event: { data: Float32Array }) => void) | null, close: vi.fn() };
  connect = connect;
  disconnect = disconnect;
  onprocessorerror = null;
  constructor() {
    FakeWorklet.instances.push(this);
  }
  audio(level: number, ms: number) {
    for (let t = 0; t < ms; t += 20) {
      this.port.onmessage?.({ data: new Float32Array(960).fill(level) });
    }
  }
}

class FakeRecognition {
  static instances: FakeRecognition[] = [];
  onresult: ((event: unknown) => void) | null = null;
  onerror: ((event: { error: string }) => void) | null = null;
  onend: (() => void) | null = null;
  start = vi.fn();
  stop = vi.fn();
  abort = vi.fn();
  constructor() {
    FakeRecognition.instances.push(this);
  }
}

async function settle() {
  for (let i = 0; i < 12; i++) await Promise.resolve();
}

beforeEach(() => {
  vi.clearAllMocks();
  vi.useFakeTimers();
  harness.states = [];
  FakeSocket.instances = [];
  FakeContext.instances = [];
  FakeWorklet.instances = [];
  FakeRecognition.instances = [];
  vi.stubGlobal("window", { SpeechRecognition: FakeRecognition });
  vi.stubGlobal("navigator", { mediaDevices: { getUserMedia } });
  vi.stubGlobal("AudioContext", FakeContext);
  vi.stubGlobal("AudioWorkletNode", FakeWorklet);
  vi.stubGlobal("WebSocket", FakeSocket);
  getUserMedia.mockResolvedValue(captured);
  vi.mocked(sttSessionAction).mockResolvedValue({ ok: true, url: "wss://example.test/one" });
});

afterEach(() => {
  harness.cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

async function listen() {
  const onFinal = vi.fn();
  // eslint-disable-next-line react-hooks/rules-of-hooks -- React is replaced by the deterministic harness above.
  const hook = useSpeech(onFinal);
  hook.listen();
  await settle();
  const socket = FakeSocket.instances[0];
  socket.open();
  return { hook, onFinal, socket, worklet: FakeWorklet.instances[0] };
}

describe("Transcribe speech lifecycle", () => {
  it("waits for voice, sends pre-roll/100 ms PCM, replaces partials and drains final results", async () => {
    const { onFinal, socket, worklet } = await listen();
    expect(getUserMedia).toHaveBeenCalledWith({
      audio: {
        channelCount: 1,
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
      },
    });
    worklet.audio(0, 1000);
    expect(socket.send).not.toHaveBeenCalled();
    worklet.audio(0.1, 160);
    expect(socket.send).toHaveBeenCalledTimes(3); // the retained 300 ms, including the first word
    const packets = socket.send.mock.calls.map(([buffer]) =>
      decodeEventStream(new Uint8Array(buffer)),
    );
    expect(packets.every((packet) => packet.payload.length === 3200)).toBe(true);
    expect(packets[0].payload.every((byte) => byte === 0)).toBe(true);
    expect(new DataView(packets[2].payload.buffer).getInt16(0, true)).toBe(3276);
    socket.transcript("a", "สวัส", true);
    socket.transcript("a", "สวัสดี", false);
    socket.transcript("b", "ค่ะ", true);
    expect(harness.states[1]).toBe("สวัสดี ค่ะ");
    worklet.audio(0, 980);
    expect(track.stop).not.toHaveBeenCalled();
    worklet.audio(0, 20);
    expect(track.stop).toHaveBeenCalledOnce();
    expect(decodeEventStream(new Uint8Array(socket.send.mock.lastCall![0])).payload).toHaveLength(
      0,
    );
    expect(onFinal).not.toHaveBeenCalled();
    socket.transcript("b", "ค่ะ สบายดี", false);
    socket.onclose?.();
    expect(onFinal).toHaveBeenCalledExactlyOnceWith("สวัสดี ค่ะ สบายดี", undefined, "transcribe");
    expect(socket.close).toHaveBeenCalledOnce();
    expect(harness.states.slice(0, 2)).toEqual([false, ""]);
  });

  it("stops after 0.7 s of silence when the result is final and ends with a closing word", async () => {
    const { worklet, socket } = await listen();
    worklet.audio(0, 200);
    worklet.audio(0.1, 200);
    socket.transcript("a", "วันนี้สบายดีจ้ะ", false);
    worklet.audio(0, 680);
    expect(track.stop).not.toHaveBeenCalled();
    worklet.audio(0, 20);
    expect(track.stop).toHaveBeenCalledOnce();
  });

  it("waits through a short mid-sentence pause when the result is final but not closed", async () => {
    // 5 Dec: ~1.0 s of silence ends the turn (was 2.2 s); a shorter pause keeps listening.
    const { worklet, socket } = await listen();
    worklet.audio(0, 200);
    worklet.audio(0.1, 200);
    socket.transcript("a", "เมื่อเช้ายายไป", false);
    worklet.audio(0, 900);
    expect(track.stop).not.toHaveBeenCalled();
    worklet.audio(0, 100);
    expect(track.stop).toHaveBeenCalledOnce();
  });

  it("finishes 0.3 s after the last final result once the mic stopped (no wait for the socket)", async () => {
    const { onFinal, worklet, socket } = await listen();
    worklet.audio(0, 200);
    worklet.audio(0.1, 200);
    socket.transcript("a", "ไปตลาด", true);
    worklet.audio(0, 1000);
    expect(track.stop).toHaveBeenCalledOnce();
    socket.transcript("a", "ไปตลาดมา", false);
    await vi.advanceTimersByTimeAsync(290);
    expect(onFinal).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(20);
    expect(onFinal).toHaveBeenCalledExactlyOnceWith("ไปตลาดมา", undefined, "transcribe");
  });

  it("stop releases the mic immediately and uses the latest partial if the server stalls", async () => {
    const { hook, onFinal, socket } = await listen();
    socket.transcript("a", "ได้ยินแล้ว", true);
    hook.stop();
    expect(track.stop).toHaveBeenCalledOnce();
    await vi.advanceTimersByTimeAsync(3000);
    expect(onFinal).toHaveBeenCalledExactlyOnceWith("ได้ยินแล้ว", undefined, "transcribe");
    expect(socket.close).toHaveBeenCalledOnce();
  });

  it("cancel drops text, ignores stale events and gets a fresh URL on the next listen", async () => {
    const { hook, onFinal, socket } = await listen();
    socket.transcript("a", "ข้อความเก่า", false);
    const stale = socket.onmessage;
    hook.cancel();
    expect(track.stop).toHaveBeenCalledOnce();
    expect(socket.close).toHaveBeenCalledOnce();
    vi.mocked(sttSessionAction).mockResolvedValue({ ok: true, url: "wss://example.test/two" });
    hook.listen();
    await settle();
    stale?.({ data: new ArrayBuffer(0) });
    expect(onFinal).not.toHaveBeenCalled();
    expect(harness.states[0]).toBe(true);
    expect(FakeSocket.instances[1].url).toBe("wss://example.test/two");
    expect(sttSessionAction).toHaveBeenCalledTimes(2);
  });

  it("releases a microphone whose permission request resolves after cancellation", async () => {
    let resolve!: (value: typeof captured) => void;
    getUserMedia.mockReturnValue(
      new Promise((r) => {
        resolve = r;
      }),
    );
    const hook = useSpeech(vi.fn());
    hook.listen();
    await settle();
    hook.cancel();
    resolve(captured);
    await settle();
    expect(track.stop).toHaveBeenCalledOnce();
    expect(FakeSocket.instances).toHaveLength(0);
  });

  it("ignores a URL arriving after stop during setup", async () => {
    let resolve!: (value: { ok: true; url: string }) => void;
    vi.mocked(sttSessionAction).mockReturnValue(
      new Promise((r) => {
        resolve = r;
      }),
    );
    const hook = useSpeech(vi.fn());
    hook.listen();
    hook.stop();
    resolve({ ok: true, url: "wss://example.test/late" });
    await settle();
    expect(getUserMedia).not.toHaveBeenCalled();
    expect(FakeSocket.instances).toHaveLength(0);
    expect(FakeContext.instances[0].close).toHaveBeenCalledOnce();
  });

  it("unmount closes the microphone, worklet and socket without submitting", async () => {
    const { socket, worklet, onFinal } = await listen();
    socket.transcript("a", "ไม่ส่ง", false);
    harness.cleanup();
    expect(track.stop).toHaveBeenCalledOnce();
    expect(worklet.port.close).toHaveBeenCalledOnce();
    expect(socket.close).toHaveBeenCalledOnce();
    expect(onFinal).not.toHaveBeenCalled();
  });

  it("times out after eight seconds of silence without sending audio", async () => {
    const { worklet, socket, onFinal } = await listen();
    worklet.audio(0, 8000);
    expect(harness.states[2]).toBe("ไม่ได้ยินเสียง ลองกดพูดใหม่");
    expect(socket.send).not.toHaveBeenCalled();
    expect(socket.close).toHaveBeenCalledOnce();
    expect(onFinal).not.toHaveBeenCalled();
  });

  it("handles an AWS exception and releases capture", async () => {
    const { socket } = await listen();
    socket.onmessage?.({
      data: encodeEventStream({ ":message-type": "exception" }, new Uint8Array(0)),
    });
    expect(harness.states[2]).toContain("Amazon Transcribe");
    expect(track.stop).toHaveBeenCalledOnce();
    expect(socket.close).toHaveBeenCalledOnce();
  });
});

describe("barge-in preroll (code review E7)", () => {
  it("sends the words said over น้องหลาน first, and ends on them even if the elder already stopped", async () => {
    const onFinal = vi.fn();
    const getPreroll = vi.fn(() => ({ rate: 16000, samples: new Float32Array(16000).fill(0.1) }));
    const hook = useSpeech(onFinal);
    hook.listen(getPreroll);
    await settle();
    const socket = FakeSocket.instances[0];
    socket.open();
    expect(getPreroll).toHaveBeenCalledOnce();
    // One second of held audio = ten 100 ms packets, sent before any live audio.
    expect(socket.send).toHaveBeenCalledTimes(10);
    const first = decodeEventStream(new Uint8Array(socket.send.mock.calls[0][0]));
    expect(new DataView(first.payload.buffer).getInt16(0, true)).toBe(3276);
    socket.transcript("a", "เจ็บหน้าอก", false);
    // Quiet from here: not "silence" (no timeout), the utterance ends with the held words.
    const worklet = FakeWorklet.instances[0];
    worklet.audio(0, 2200);
    socket.onclose?.();
    expect(onFinal).toHaveBeenCalledExactlyOnceWith("เจ็บหน้าอก", undefined, "transcribe");
  });

  it("a listen without a barge-in is unchanged", async () => {
    const { socket, worklet } = await listen();
    worklet.audio(0, 1000);
    expect(socket.send).not.toHaveBeenCalled();
  });

  it("Web Speech cannot take the audio: it is dropped, never sent later", async () => {
    vi.mocked(sttSessionAction).mockRejectedValue(new Error("unavailable"));
    const getPreroll = vi.fn(() => ({ rate: 16000, samples: new Float32Array(160) }));
    const hook = useSpeech(vi.fn());
    hook.listen(getPreroll);
    await settle();
    expect(getPreroll).toHaveBeenCalledOnce();
    expect(FakeRecognition.instances[0].start).toHaveBeenCalledOnce();
  });
});

describe("Web Speech fallback", () => {
  it("falls back when the session action fails and stop retains interim text", async () => {
    vi.mocked(sttSessionAction).mockRejectedValue(new Error("unavailable"));
    const onFinal = vi.fn();
    const hook = useSpeech(onFinal);
    hook.listen();
    await settle();
    const rec = FakeRecognition.instances[0];
    expect(rec.start).toHaveBeenCalledOnce();
    expect(FakeContext.instances[0].close).toHaveBeenCalledOnce();
    rec.onresult?.({ results: [{ 0: { transcript: "สวัสดี" }, isFinal: false }], resultIndex: 0 });
    hook.stop();
    rec.onend?.();
    expect(onFinal).toHaveBeenCalledExactlyOnceWith("สวัสดี", undefined, "webspeech");
  });

  it("supports browsers with only Web Speech, and cancellation never submits a final", () => {
    vi.stubGlobal("AudioWorkletNode", undefined);
    const onFinal = vi.fn();
    const hook = useSpeech(onFinal);
    expect(hook.supported).toBe(true);
    hook.listen();
    const rec = FakeRecognition.instances[0];
    rec.onresult?.({ results: [{ 0: { transcript: "ทิ้ง" }, isFinal: true }], resultIndex: 0 });
    const staleEnd = rec.onend;
    hook.cancel();
    staleEnd?.();
    expect(rec.abort).toHaveBeenCalledOnce();
    expect(onFinal).not.toHaveBeenCalled();
  });

  it("reports unsupported when neither browser path is available", () => {
    vi.stubGlobal("AudioWorkletNode", undefined);
    vi.stubGlobal("window", {});
    expect(useSpeech(vi.fn()).supported).toBe(false);
  });
});
