"use client";
// Barge-in without a button (CLAUDE.md §00.7 phase 1): while น้องหลาน speaks, the mic listens with
// the browser's echo cancellation; when the elder talks over it for a moment, น้องหลาน stops and
// listens. Stricter than the end-of-speech VAD so her own voice from the speaker does not count.
// No mic permission = no auto barge-in; the "พูดแทรก" button still works.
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

export function useBargeIn(active: boolean, onBarge: () => void) {
  const stream = useRef<MediaStream | null>(null);
  const ctx = useRef<AudioContext | null>(null);
  const analyser = useRef<AnalyserNode | null>(null);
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
      c.createMediaStreamSource(s).connect(a);
      stream.current = s;
      ctx.current = c;
      analyser.current = a;
    } catch {
      // no permission or no mic: the button is the way to cut in
    }
  }, []);

  const stop = useCallback(() => {
    stream.current?.getTracks().forEach((t) => t.stop());
    void ctx.current?.close().catch(() => {});
    stream.current = ctx.current = analyser.current = null;
  }, []);

  useEffect(() => {
    if (!active || !analyser.current) return;
    detector.current.reset();
    const a = analyser.current;
    const buf = new Float32Array(a.fftSize);
    const id = window.setInterval(() => {
      a.getFloatTimeDomainData(buf);
      let sum = 0;
      for (const v of buf) sum += v * v;
      if (detector.current.feed(Math.sqrt(sum / buf.length))) onBargeRef.current();
    }, 20);
    return () => window.clearInterval(id);
  }, [active]);

  useEffect(() => stop, [stop]);

  return { start, stop };
}
