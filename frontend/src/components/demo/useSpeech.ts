"use client";
// One utterance via Amazon Transcribe, with Web Speech as the browser fallback.
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";

import { sttSessionAction } from "@/app/demo/actions";

import { encodeAudioEvent, EventStreamDecoder } from "./eventstream";
import { Resampler, Vad } from "./vad";

// Minimal types: SpeechRecognition is not in TypeScript's lib.dom.
interface RecognitionResult {
  isFinal: boolean;
  0: { transcript: string };
}
interface RecognitionEvent {
  resultIndex: number;
  results: ArrayLike<RecognitionResult>;
}
interface Recognition {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  maxAlternatives: number;
  start(): void;
  stop(): void;
  abort(): void;
  onresult: ((e: RecognitionEvent) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
}
type RecognitionCtor = new () => Recognition;

function getCtor(): RecognitionCtor | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as {
    SpeechRecognition?: RecognitionCtor;
    webkitSpeechRecognition?: RecognitionCtor;
  };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

const noop = () => () => {};

function canStream(): boolean {
  return (
    typeof window !== "undefined" &&
    typeof AudioContext !== "undefined" &&
    typeof AudioWorkletNode !== "undefined" &&
    "audioWorklet" in AudioContext.prototype &&
    typeof navigator.mediaDevices?.getUserMedia === "function" &&
    typeof WebSocket !== "undefined"
  );
}

const WORKLET = `class Capture extends AudioWorkletProcessor {
  process(inputs) {
    const channel = inputs[0]?.[0];
    if (channel) {
      const copy = channel.slice();
      this.port.postMessage(copy, [copy.buffer]);
    }
    return true;
  }
}
registerProcessor("demo-capture", Capture);`;

interface Session {
  stop(): void;
  cancel(update?: boolean): void;
}

interface TranscriptResult {
  ResultId: string;
  IsPartial: boolean;
  Alternatives: { Transcript: string; Items?: { Confidence?: number }[] }[];
}

const ERRORS: Record<string, string> = {
  "not-allowed": "เบราว์เซอร์ไม่ได้รับอนุญาตให้ใช้ไมค์ กดอนุญาตที่แถบที่อยู่ แล้วลองใหม่",
  "service-not-allowed": "เบราว์เซอร์ไม่อนุญาตให้ใช้ระบบแปลงเสียง",
  "no-speech": "ไม่ได้ยินเสียง ลองกดพูดใหม่",
  silence: "ไม่ได้ยินเสียง ลองกดพูดใหม่", // nobody spoke at all (VAD), not a failed transcription
  "audio-capture": "ไม่พบไมโครโฟน",
  network: "แปลงเสียงไม่ได้ เพราะเชื่อมต่ออินเทอร์เน็ตไม่ได้",
  transcribe: "แปลงเสียงไม่สำเร็จ (Amazon Transcribe) ลองกดพูดใหม่",
};

export type SpeechFail =
  | "not-allowed"
  | "service-not-allowed"
  | "audio-capture"
  | "no-speech"
  | "silence"
  | "network"
  | "transcribe";

// The utterance may end sooner only after a word that closes a Thai sentence (elders pause 1-2 s
// mid-sentence; feedback 30 Nov: sentences were cut in half).
const CLOSING = /(จ้ะ|จ้า|จ๊ะ|จ๋า|ค่ะ|คะ|ครับ|นะ|เด้อ|เน้อ|เนาะ|ล่ะ|แหละ|หรอก|บ่|เนอะ)\s*$/;
// After the mic stops and every Transcribe segment is final, finish this long after the last piece
// (5 Dec, speed) instead of waiting for the socket to close (up to 3 s).
const FINAL_GRACE_MS = 300;

/** Mic problems the speaker has to fix (permission, no microphone); the rest are worth a retry. */
export function micBlocked(code: string): boolean {
  return code === "not-allowed" || code === "service-not-allowed" || code === "audio-capture";
}

function failCode(code: string): SpeechFail {
  return code in ERRORS ? (code as SpeechFail) : "transcribe";
}

/**
 * Press to talk: listen() records one utterance; onFinal gets the text when the speaker stops.
 * onFail gets a code when the utterance ends without text (silence, no mic, network), so a
 * caller like /call can move on instead of waiting forever. Not called on cancel().
 */
export type SttSession = () => Promise<{ ok: true; url: string } | { ok: false }>;

/** Audio the speaker already said before listen() (a barge-in, code review E7). */
export type GetPreroll = () => { rate: number; samples: Float32Array } | null;

/** The preroll as 16 kHz PCM for Transcribe. */
export function prerollPcm(p: { rate: number; samples: Float32Array }): Int16Array {
  return new Resampler(p.rate).push(p.samples);
}

/** Which speech-to-text produced a line (5 Dec: the test report shows it per call). */
export type SttEngine = "transcribe" | "webspeech";

export function useSpeech(
  onFinal: (text: string, confidence: number | undefined, engine: SttEngine) => void,
  onFail?: (code: SpeechFail) => void,
  getSession: SttSession = sttSessionAction,
) {
  const supported = useSyncExternalStore(
    noop,
    () => canStream() || getCtor() !== null,
    () => false,
  );
  const [listening, setListening] = useState(false);
  const [interim, setInterim] = useState("");
  const [error, setError] = useState<string | null>(null);
  const sessionRef = useRef<Session | null>(null);

  useEffect(() => () => sessionRef.current?.cancel(false), []);

  const listen = useCallback(
    (getPreroll?: GetPreroll) => {
      if (sessionRef.current || (!canStream() && !getCtor())) return;
      setError(null);
      setInterim("");
      setListening(true);

      let active = true;
      let ending = false;
      let text = "";
      let confidence: number | undefined; // mean word confidence from Transcribe, when it sends one
      let rec: Recognition | null = null;
      let ws: WebSocket | null = null;
      let stream: MediaStream | null = null;
      let ctx: AudioContext | null = null;
      let source: MediaStreamAudioSourceNode | null = null;
      let worklet: AudioWorkletNode | null = null;
      let mute: GainNode | null = null;
      let timer: ReturnType<typeof setTimeout> | undefined;
      let endAudio: (() => void) | null = null;

      function closeMic() {
        if (worklet) {
          worklet.port.onmessage = null;
          worklet.onprocessorerror = null;
          worklet.port.close();
          worklet.disconnect();
          worklet = null;
        }
        source?.disconnect();
        mute?.disconnect();
        source = mute = null;
        stream?.getTracks().forEach((track) => {
          track.onended = null;
          track.stop();
        });
        stream = null;
        if (ctx) {
          void ctx.close().catch(() => {});
          ctx = null;
        }
      }

      function finish(useText: boolean, update = true) {
        if (!active) return;
        active = false;
        clearTimeout(timer);
        closeMic();
        if (rec) {
          rec.onresult = rec.onerror = rec.onend = null;
          try {
            rec.abort();
          } catch {
            /* Recognition may never have started. */
          }
        }
        if (ws) {
          ws.onopen = ws.onmessage = ws.onerror = ws.onclose = null;
          if (ws.readyState < WebSocket.CLOSING) ws.close();
        }
        sessionRef.current = null;
        if (update) {
          setListening(false);
          setInterim("");
        }
        // SARA AM as one character: Transcribe's Thai alphabet has no U+0E33 and may write
        // NIKHAHIT + SARA AA, which the danger-word and topic checks would not match.
        const said = text.trim().replace(/\u0E4D\u0E32/g, "\u0E33");
        if (useText && said) {
          onFinal(said, confidence, rec ? "webspeech" : "transcribe");
        } else if (useText) onFail?.("no-speech");
      }

      function fail(code: string) {
        if (!active) return;
        setError(ERRORS[code] ?? `แปลงเสียงไม่สำเร็จ (${code})`);
        finish(false);
        onFail?.(failCode(code));
      }

      sessionRef.current = {
        stop() {
          if (ending) return;
          if (rec) {
            ending = true;
            timer = setTimeout(() => finish(true), 3000);
            try {
              rec.stop();
            } catch {
              finish(true);
            }
          } else if (endAudio) endAudio();
          else finish(true); // Also cancels a pending URL or microphone permission request.
        },
        cancel: (update = true) => finish(false, update),
      };

      function fallback() {
        if (!active) return;
        getPreroll?.(); // Web Speech cannot take recorded audio: drop it, never send it later

        clearTimeout(timer);
        closeMic();
        const Ctor = getCtor();
        if (!Ctor) {
          fail("transcribe");
          return;
        }
        rec = new Ctor();
        rec.lang = "th-TH";
        rec.interimResults = true;
        rec.continuous = false;
        rec.maxAlternatives = 1;
        rec.onresult = (e) => {
          if (!active) return;
          // The result list includes previous finals; rebuilding also replaces revised partials.
          text = Array.from(e.results, (r) => r[0].transcript)
            .join("")
            .trim();
          setInterim(text);
        };
        rec.onerror = (e) => {
          if (e.error !== "aborted") fail(e.error);
        };
        rec.onend = () => finish(true);
        try {
          rec.start();
        } catch {
          fail("audio-capture");
        }
      }

      async function startStreaming(context: AudioContext, resumed: Promise<void>) {
        let session: Awaited<ReturnType<SttSession>>;
        try {
          session = await getSession();
        } catch {
          session = { ok: false };
        }
        if (!active) return;
        if (!session.ok) {
          fallback();
          return;
        }
        try {
          await resumed;
          if (!active) return;
          const captured = await navigator.mediaDevices.getUserMedia({
            audio: {
              channelCount: 1,
              echoCancellation: true,
              noiseSuppression: true,
              autoGainControl: true,
            },
          });
          if (!active) {
            captured.getTracks().forEach((track) => track.stop());
            return;
          }
          stream = captured;
          captured.getTracks().forEach((track) => {
            track.onended = () => fail("audio-capture");
          });
          const moduleUrl = URL.createObjectURL(
            new Blob([WORKLET], { type: "application/javascript" }),
          );
          try {
            await context.audioWorklet.addModule(moduleUrl);
          } finally {
            URL.revokeObjectURL(moduleUrl);
          }
          if (!active) return;

          const socket = (ws = new WebSocket(session.url));
          socket.binaryType = "arraybuffer";
          const decoder = new EventStreamDecoder();
          const jsonDecoder = new TextDecoder();
          const results = new Map<string, { text: string; partial: boolean }>();
          // Every word's confidence in every final segment (4 Dec: it used to keep only the last
          // segment's mean, so one clear tail hid a misheard start, and the other way round).
          const wordScores = new Map<string, number[]>();
          const vad = new Vad();
          const resampler = new Resampler(context.sampleRate);
          let queue: ArrayBuffer[] = [];
          let packet = new Uint8Array(3200); // 100 ms of 16 kHz, mono, signed little-endian PCM.
          let packetView = new DataView(packet.buffer);
          let packetLength = 0;
          let pre: Int16Array[] = [];
          let preLength = 0;
          let streaming = false;

          function send(payload: Uint8Array) {
            const message = encodeAudioEvent(payload);
            if (socket.readyState === WebSocket.OPEN) socket.send(message);
            else if (socket.readyState === WebSocket.CONNECTING) queue.push(message);
          }

          function flush() {
            if (!packetLength) return;
            send(packet.subarray(0, packetLength));
            packet = new Uint8Array(3200);
            packetView = new DataView(packet.buffer);
            packetLength = 0;
          }

          function queuePcm(pcm: Int16Array) {
            for (const sample of pcm) {
              packetView.setInt16(packetLength, sample, true);
              packetLength += 2;
              if (packetLength === packet.length) flush();
            }
          }

          endAudio = () => {
            if (!active || ending) return;
            ending = true;
            closeMic();
            flush();
            send(new Uint8Array(0));
            // The mic stops now; let Transcribe finish its last result before closing the socket.
            clearTimeout(timer);
            timer = setTimeout(() => {
              if (!text.trim()) setError(ERRORS["no-speech"]);
              finish(true);
            }, 3000);
          };

          socket.onopen = () => {
            if (!active) return;
            if (!ending) clearTimeout(timer);
            for (const message of queue) socket.send(message);
            queue = [];
          };
          socket.onerror = () => {
            if (!active) return;
            if (ending) {
              setError(ERRORS.network);
              finish(true);
            } else fail("network");
          };
          socket.onclose = () => {
            if (!active) return;
            if (ending) {
              if (!text.trim()) setError(ERRORS["no-speech"]);
              finish(true);
            } else fail("network");
          };
          socket.onmessage = (event: MessageEvent<ArrayBuffer>) => {
            if (!active) return;
            try {
              for (const message of decoder.push(new Uint8Array(event.data))) {
                if (message.headers[":message-type"] === "exception") {
                  fail("transcribe");
                  return;
                }
                if (
                  message.headers[":message-type"] !== "event" ||
                  message.headers[":event-type"] !== "TranscriptEvent"
                )
                  continue;
                const transcript = JSON.parse(jsonDecoder.decode(message.payload)) as {
                  Transcript?: { Results?: TranscriptResult[] };
                };
                for (const result of transcript.Transcript?.Results ?? []) {
                  results.set(result.ResultId, {
                    text: result.Alternatives[0]?.Transcript ?? "",
                    partial: result.IsPartial,
                  });
                  const scores = (result.Alternatives[0]?.Items ?? [])
                    .map((i) => i.Confidence)
                    .filter((c): c is number => typeof c === "number");
                  if (!result.IsPartial && scores.length) {
                    wordScores.set(result.ResultId, scores);
                    const all = [...wordScores.values()].flat();
                    confidence = all.reduce((a, b) => a + b, 0) / all.length;
                  }
                }
                const segments = [...results.values()];
                text = segments
                  .map((r) => r.text)
                  .filter(Boolean)
                  .join(" ")
                  .trim();
                vad.settled = !!text && !segments.some((r) => r.partial) && CLOSING.test(text);
                setInterim(text);
                // 5 Dec (speed): the mic has stopped and every segment is final: finish shortly
                // instead of waiting for Transcribe to close the socket. A new piece resets it.
                if (ending && text && !segments.some((r) => r.partial)) {
                  clearTimeout(timer);
                  timer = setTimeout(() => finish(true), FINAL_GRACE_MS);
                }
              }
            } catch {
              fail("transcribe");
            }
          };

          // A barge-in: the elder is already talking. Their words go first, and the utterance is not
          // "silence" even if they stopped before the mic opened (E7).
          const held = getPreroll?.() ?? null;
          if (held && held.samples.length) {
            streaming = true;
            queuePcm(prerollPcm(held));
            vad.speaking = true;
            vad.startT = 0;
            vad.lastVoiceT = 0;
          }

          // Judge exact 20 ms windows, independent of the AudioWorklet's render quantum size.
          const frame = new Float32Array(Math.round(context.sampleRate * 0.02));
          let frameLength = 0;
          worklet = new AudioWorkletNode(context, "demo-capture", { channelCount: 1 });
          worklet.onprocessorerror = () => fail("audio-capture");
          worklet.port.onmessage = (event: MessageEvent<Float32Array>) => {
            if (!active || ending) return;
            try {
              for (const sample of event.data) {
                frame[frameLength++] = sample;
                if (frameLength !== frame.length) continue;
                frameLength = 0;
                const pcm = resampler.push(frame);
                if (streaming) queuePcm(pcm);
                else {
                  pre.push(pcm);
                  preLength += pcm.length;
                  while (pre.length > 1 && preLength - pre[0].length >= 4800) {
                    preLength -= pre.shift()!.length;
                  }
                }
                const rms = Math.sqrt(
                  frame.reduce((sum, value) => sum + value * value, 0) / frame.length,
                );
                const state = vad.feed(rms, 20);
                if (!streaming && vad.speaking) {
                  streaming = true;
                  pre.forEach(queuePcm);
                  pre = [];
                  preLength = 0;
                }
                if (state === "end") {
                  endAudio?.();
                  return;
                }
                if (state === "timeout") {
                  fail("silence");
                  return;
                }
              }
            } catch {
              fail("transcribe");
            }
          };
          source = context.createMediaStreamSource(captured);
          mute = context.createGain();
          mute.gain.value = 0;
          source.connect(worklet);
          worklet.connect(mute);
          mute.connect(context.destination);
          clearTimeout(timer);
          timer = setTimeout(() => fail("network"), 10000);
        } catch (e) {
          if (!active) return;
          const name = e instanceof Error ? e.name : "";
          fail(
            name === "NotAllowedError" || name === "SecurityError"
              ? "not-allowed"
              : name === "NotFoundError" || name === "NotReadableError"
                ? "audio-capture"
                : "transcribe",
          );
        }
      }

      if (!canStream()) {
        fallback();
        return;
      }
      try {
        // Resume during the mic button's user gesture, before awaiting a server action.
        ctx = new AudioContext();
        const resumed = ctx.resume();
        void resumed.catch(() => {}); // The setup awaits it; don't leave an early rejection unhandled.
        void startStreaming(ctx, resumed);
      } catch {
        fallback();
      }
    },
    [onFinal, onFail, getSession],
  );

  /** Stop listening and use what was heard so far. */
  const stop = useCallback(() => sessionRef.current?.stop(), []);
  /** Stop listening and drop what was heard. */
  const cancel = useCallback(() => sessionRef.current?.cancel(), []);

  return { supported, listening, interim, error, listen, stop, cancel };
}
