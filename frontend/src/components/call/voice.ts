"use client";
// น้องหลาน's voice in the browser, shared by /demo (voice mode) and /call.
// Audio comes from /call/tts (ElevenLabs behind the backend, cached there); null = text only,
// so a TTS outage never stalls the call.
import { useCallback, useEffect, useRef } from "react";

export const SLOW_MS = 1500; // past this without a reply, น้องหลาน says a short filler (no silence)
// Short and the same every day, so their audio is always in the TTS cache (fetched while ringing).
export const FILLERS = ["อืม…", "ครับ เดี๋ยวผมนึกแป๊บนึงนะครับ", "อืม ขอผมคิดแป๊บหนึ่งนะครับ"] as const;
/** A filler line, never the same one twice in a row. */
export function pickFiller(last: string | null, random = Math.random): string {
  const pool = FILLERS.filter((f) => f !== last);
  return pool[Math.floor(random() * pool.length)] ?? FILLERS[0];
}
// The first piece of every call (backend intro_line() with the default name): greeting + "I am
// an AI". Its audio is in the TTS cache, so it plays the moment the call is answered.
export const DEFAULT_INTRO = "สวัสดีครับ ผมน้องหลาน ผู้ช่วย AI ที่ลูกหลานสมัครไว้ครับ";
// Said when the second piece of the opening fails: the intro already said it is an AI.
export const OPENING_FALLBACK = "วันนี้เป็นยังไงบ้างครับ";

/**
 * The opening while the phone rings: the fixed intro (from /…/warm) and the rest of the opening,
 * streamed sentence by sentence into a buffer that the answer tap then plays from.
 */
export class Opening {
  intro: string | null = null;
  sentences: string[] = [];
  text: string | null = null; // the whole second piece once done (null = not yet / failed)
  done = false;
  private wake: (() => void) | null = null;

  push(sentence: string) {
    this.sentences.push(sentence);
    this.notify();
  }
  finish(text: string | null) {
    this.text = text;
    this.done = true;
    this.notify();
  }
  private notify() {
    const w = this.wake;
    this.wake = null;
    w?.();
  }
  /** Resolves when there is a sentence after index i, or the opening is done. */
  next(i: number): Promise<void> {
    if (i < this.sentences.length || this.done) return Promise.resolve();
    return new Promise((resolve) => {
      const before = this.wake;
      this.wake = () => {
        before?.();
        resolve();
      };
    });
  }
}

export function newCallId(): string {
  return "call_" + crypto.randomUUID().replace(/-/g, "");
}

/** Two-tone ring like a phone, from WebAudio (no file to load). Returns stop(). */
export function startRingtone(): () => void {
  const ctx = new AudioContext();
  let stopped = false;
  const ring = () => {
    if (stopped) return;
    const t = ctx.currentTime;
    for (const f of [440, 480]) {
      const o = ctx.createOscillator();
      const g = ctx.createGain();
      o.frequency.value = f;
      g.gain.setValueAtTime(0, t);
      g.gain.linearRampToValueAtTime(0.08, t + 0.05);
      g.gain.setValueAtTime(0.08, t + 1.2);
      g.gain.linearRampToValueAtTime(0, t + 1.3);
      o.connect(g).connect(ctx.destination);
      o.start(t);
      o.stop(t + 1.35);
    }
  };
  ring();
  const id = window.setInterval(ring, 3000);
  return () => {
    stopped = true;
    window.clearInterval(id);
    void ctx.close().catch(() => {});
  };
}

/**
 * say(text) plays one sentence and resolves when it has finished (or, with no audio, after
 * about as long as it would take to read). stop() cuts it short (barge-in, hang up).
 */
export function useVoiceOut() {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const callIdRef = useRef("");
  const cache = useRef(new Map<string, Promise<string | null>>());
  const done = useRef<(() => void) | null>(null);

  const begin = useCallback((callId: string) => {
    for (const p of cache.current.values()) {
      void p.then((url) => url && URL.revokeObjectURL(url));
    }
    cache.current = new Map();
    callIdRef.current = callId;
  }, []);

  /** Fetch (or reuse) the audio for one sentence; call early to hide the wait. */
  const prefetch = useCallback((text: string): Promise<string | null> => {
    const hit = cache.current.get(text);
    if (hit) return hit;
    const p = fetch("/call/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ call_id: callIdRef.current, text }),
    })
      .then(async (r) => (r.status === 200 ? URL.createObjectURL(await r.blob()) : null))
      .catch(() => null);
    cache.current.set(text, p);
    return p;
  }, []);

  /** Call inside a tap (answer): mobile browsers only allow sound after a user gesture. */
  const unlock = useCallback(() => {
    if (!audioRef.current) audioRef.current = new Audio();
    audioRef.current.muted = true;
    void audioRef.current
      .play()
      .catch(() => {})
      .finally(() => {
        if (audioRef.current) audioRef.current.muted = false;
      });
  }, []);

  const stop = useCallback(() => {
    audioRef.current?.pause();
    done.current?.();
  }, []);

  /** Resolves with true when audio played, false when the line was text only. */
  const say = useCallback(
    async (text: string): Promise<boolean> => {
      const url = await prefetch(text);
      const audio = audioRef.current;
      return new Promise<boolean>((resolve) => {
        const finish = () => {
          done.current = null;
          resolve(url !== null);
        };
        done.current = finish;
        if (url && audio) {
          audio.src = url;
          audio.onended = finish;
          audio.onerror = finish;
          audio.play().catch(() => window.setTimeout(finish, 1500 + text.length * 60));
        } else {
          window.setTimeout(finish, 1500 + text.length * 60);
        }
      });
    },
    [prefetch],
  );

  useEffect(() => () => audioRef.current?.pause(), []);

  return { begin, prefetch, unlock, say, stop };
}
