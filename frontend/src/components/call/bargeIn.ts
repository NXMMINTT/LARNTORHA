"use client";
// Barge-in without a button (CLAUDE.md §00.7 phase 1): while น้องหลาน speaks, the mic listens with
// the browser's echo cancellation; when the elder talks over it for a moment, น้องหลาน stops and
// listens. Stricter than the end-of-speech VAD so her own voice from the speaker does not count.
// No mic permission = no auto barge-in; the "พูดแทรก" button still works.
// Code review E7: what the elder says over น้องหลาน is kept (HeldAudio) and handed to the next
// listen as its first audio, so a "เจ็บหน้าอก" said over the speaker reaches Transcribe and red_flags.
import { useCallback, useEffect, useRef } from "react";

import { Vad, VAD_OPTIONS, type VadOptions } from "@/components/demo/vad";

export const BARGE_OPTIONS: VadOptions = {
  ...VAD_OPTIONS,
  calibMs: 300, // learn the room (and leftover echo) at the start of each sentence
  minVoiceMs: 350, // a short "อืม" or a cough is not a barge-in
  minLevel: 0.03,
  maxNoise: 0.04,
  ratio: 4,
};

/** True once the elder has been talking over the speaker long enough. Pure, for tests. */
export class BargeDetector {
  private vad = new Vad(BARGE_OPTIONS);
  fired = false;

  reset(): void {
    this.vad = new Vad(BARGE_OPTIONS);
    this.fired = false;
  }

  /** One 20 ms window's RMS level; returns true the first time speech is detected. */
  feed(rms: number): boolean {
    this.vad.feed(rms, 20);
    if (this.vad.speaking && !this.fired) {
      this.fired = true;
      return true;
    }
    return false;
  }
}

/** Mic audio said over น้องหลาน, for the next listen (useSpeech preroll). */
export interface Preroll {
  rate: number;
  samples: Float32Array;
}

/**
 * The last keepMs of mic audio while น้องหลาน speaks; once held (barge-in fired), everything from
 * then on too, up to maxMs, until taken. Pure, for tests.
 */
export class HeldAudio {
  private chunks: Float32Array[] = [];
  private length = 0;
  held = false;

  constructor(
    readonly rate: number,
    private readonly keepMs = 1500,
    private readonly maxMs = 20000,
  ) {}

  push(chunk: Float32Array): void {
    const cap = Math.round((this.rate * (this.held ? this.maxMs : this.keepMs)) / 1000);
    if (this.held && this.length >= cap) return; // held long enough: keep the start
    this.chunks.push(chunk);
    this.length += chunk.length;
    while (!this.held && this.chunks.length > 1 && this.length - this.chunks[0].length >= cap) {
      this.length -= this.chunks.shift()!.length;
    }
  }

  hold(): void {
    this.held = true;
  }

  clear(): void {
    this.chunks = [];
    this.length = 0;
    this.held = false;
  }

  /** The held audio (null unless a barge-in held it), then empty again. */
  take(): Preroll | null {
    if (!this.held || !this.length) {
      this.clear();
      return null;
    }
    const samples = new Float32Array(this.length);
    let at = 0;
    for (const c of this.chunks) {
      samples.set(c, at);
      at += c.length;
    }
    this.clear();
    return { rate: this.rate, samples };
  }
}

const CAPTURE = `class BargeCapture extends AudioWorkletProcessor {
  process(inputs) {
    const channel = inputs[0]?.[0];
    if (channel) {
      const copy = channel.slice();
      this.port.postMessage(copy, [copy.buffer]);
    }
    return true;
  }
}
registerProcessor("barge-capture", BargeCapture);`;

export function useBargeIn(active: boolean, onBarge: () => void) {
  const stream = useRef<MediaStream | null>(null);
  const ctx = useRef<AudioContext | null>(null);
  const analyser = useRef<AnalyserNode | null>(null);
  const held = useRef<HeldAudio | null>(null);
  const capturing = useRef(false);
  const detector = useRef(new BargeDetector());
  const onBargeRef = useRef(onBarge);
  useEffect(() => {
    onBargeRef.current = onBarge;
  }, [onBarge]);

  /** Call inside the answer tap (mobile browsers need a gesture for audio). Never throws. */
  const start = useCallback(async () => {
    if (stream.current || typeof navigator === "undefined" || !navigator.mediaDevices) return;
    try {
      const s = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      const c = new AudioContext();
      const a = c.createAnalyser();
      a.fftSize = 1024;
      const src = c.createMediaStreamSource(s);
      src.connect(a);
      stream.current = s;
      ctx.current = c;
      analyser.current = a;
      // Keep the audio itself too (E7). Without AudioWorklet: detection only, as before.
      if (typeof AudioWorkletNode !== "undefined" && "audioWorklet" in c) {
        try {
          const url = URL.createObjectURL(new Blob([CAPTURE], { type: "application/javascript" }));
          try {
            await c.audioWorklet.addModule(url);
          } finally {
            URL.revokeObjectURL(url);
          }
          const node = new AudioWorkletNode(c, "barge-capture", { channelCount: 1 });
          const mute = c.createGain();
          mute.gain.value = 0;
          src.connect(node);
          node.connect(mute);
          mute.connect(c.destination);
          const h = new HeldAudio(c.sampleRate);
          node.port.onmessage = (e: MessageEvent<Float32Array>) => {
            if (capturing.current || h.held) h.push(e.data);
          };
          held.current = h;
        } catch {
          held.current = null;
        }
      }
    } catch {
      // no permission or no mic: the button is the way to cut in
    }
  }, []);

  const stop = useCallback(() => {
    stream.current?.getTracks().forEach((t) => t.stop());
    void ctx.current?.close().catch(() => {});
    stream.current = ctx.current = analyser.current = held.current = null;
  }, []);

  /** What the elder said over น้องหลาน since the barge-in (null if none): for the next listen. */
  const take = useCallback((): Preroll | null => held.current?.take() ?? null, []);

  useEffect(() => {
    if (!active || !analyser.current) return;
    detector.current.reset();
    // A new sentence: drop audio from before, unless a barge-in is still waiting to be heard.
    if (!held.current?.held) held.current?.clear();
    capturing.current = true;
    const a = analyser.current;
    const buf = new Float32Array(a.fftSize);
    const id = window.setInterval(() => {
      a.getFloatTimeDomainData(buf);
      let sum = 0;
      for (const v of buf) sum += v * v;
      if (detector.current.feed(Math.sqrt(sum / buf.length))) {
        held.current?.hold(); // keep listening to the elder from here on
        onBargeRef.current();
      }
    }, 20);
    return () => {
      window.clearInterval(id);
      capturing.current = false;
    };
  }, [active]);

  useEffect(() => stop, [stop]);

  return { start, stop, take };
}
