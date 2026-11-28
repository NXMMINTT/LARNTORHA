"use client";
// น้องหลาน's voice in the browser, shared by /demo (voice mode) and /call.
// Audio comes from /call/tts (ElevenLabs behind the backend, cached there); null = text only,
// so a TTS outage never stalls the call.
import { useCallback, useEffect, useRef } from "react";

export const SLOW_MS = 3000; // §00.7: past this, น้องหลาน says a short filler while waiting
export const FILLER = "อืม ขอผมคิดแป๊บหนึ่งนะครับ";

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
