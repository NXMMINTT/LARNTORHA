"use client";
// น้องหลาน's voice in the browser, shared by /demo (voice mode) and /call.
// Audio comes from /call/tts (ElevenLabs behind the backend, cached there); null = text only,
// so a TTS outage never stalls the call.
import { useCallback, useEffect, useRef } from "react";

// How often the opening checks whether its second piece is ready (no filler any more).
export const SLOW_MS = 1200;
// 5 Dec (มายมิ้น): no fillers while น้องหลาน thinks ("ยังฟังแปลกอยู่"): the page waits in silence
// and shows "น้องหลานกำลังคิด…". Only after this long without a first sentence she says the
// existing "sorry" line once, so the elder knows the call is still on.
export const LONG_WAIT_MS = 5000;

/** A 1669/1323 safety sentence: barge-in never cuts or skips it (code review E6). */
export const isSafetyLine = (text: string): boolean => /1669|1323/.test(text);

// น้องหลาน's voice (2 Dec): the family picks a male (default) or a female ready-made voice in
// /family/settings, and every fixed line follows it: male "ผม"/"ครับ", female "หนู"/"ค่ะ"
// (questions "คะ"). /…/warm tells the page which one ("gender").
export type Gender = "male" | "female";
export const asGender = (v: unknown): Gender => (v === "female" ? "female" : "male");

// When the elder goes quiet (no speech at all after น้องหลาน asked): a soft nudge, then a check,
// then the goodbye. {n} = how the family wants the elder addressed. No line twice in one call.
export const NUDGES = [
  "ไม่รีบนะครับ{n} ค่อย ๆ เล่าได้เลยครับ",
  "แล้วยังไงต่อครับ{n}",
  "ผมรอฟังอยู่นะครับ{n}",
  "ค่อย ๆ นึกได้เลยครับ{n} ไม่ต้องรีบนะครับ",
] as const;
export const CHECKS = ["{n}ยังได้ยินผมอยู่ไหมครับ", "{n}ยังอยู่ในสายไหมครับ"] as const;

export function withName(line: string, name: string): string {
  return line.replace("{n}", name ? name : "").replace(/\s+/g, " ").trim();
}

/** The next unused line of the pool (cycles only when all were used). */
export function nextUnused(pool: readonly string[], used: Set<string>, random = Math.random): string {
  const left = pool.filter((l) => !used.has(l));
  const from = left.length ? left : pool;
  const line = from[Math.floor(random() * from.length)] ?? pool[0];
  used.add(line);
  return line;
}
// The first piece of every call (backend intro_line() with the default name): greeting + "I am
// an AI". Its audio is in the TTS cache, so it plays the moment the call is answered.
export const DEFAULT_INTRO = "สวัสดีครับ ผมน้องหลาน ผู้ช่วย AI ที่ลูกหลานสมัครไว้ครับ";
// Said when the second piece of the opening fails: the intro already said it is an AI.
export const OPENING_FALLBACK = "วันนี้เป็นยังไงบ้างครับ";

/** Every other fixed line น้องหลาน speaks on a call, per voice. {n} = how the elder is addressed. */
export const LINES: Record<
  Gender,
  {
    intro: string;
    openingFallback: string;
    nudges: readonly string[];
    checks: readonly string[];
    notHeard: string;
    retry: string; // no reply at all (stream, one-piece and Converse failed): sorry, listen on
    giveUp: string;
    sorry: string; // the mascot's line when something went wrong
    calling: string; // "น้องหลานโทรมาหา{n}ครับ" on the ringing screen
    thanks: string; // shown after the call
    tomorrow: string; // shown when the summary could not be sent
  }
> = {
  male: {
    intro: DEFAULT_INTRO,
    openingFallback: OPENING_FALLBACK,
    nudges: NUDGES,
    checks: CHECKS,
    notHeard: "ผมยังไม่ได้ยินเลยครับ ลองพูดอีกครั้งนะครับ",
    retry: "ขอโทษครับ เมื่อกี้ผมหลุดไปนิดนึง {n}เล่าต่อได้เลยครับ", // 5 Dec: then listen on
    giveUp: "ไม่เป็นไรนะครับ{n} วันนี้ผมขอวางสายก่อนนะครับ พรุ่งนี้เวลาเดิมผมโทรมาใหม่นะครับ",
    sorry: "ขอโทษครับ มีปัญหานิดหน่อย",
    calling: "น้องหลานโทรมาหา{n}ครับ",
    thanks: "ขอบคุณที่คุยกับน้องหลานนะครับ พรุ่งนี้จะโทรมาใหม่ครับ",
    tomorrow: "ไม่เป็นไรครับ พรุ่งนี้น้องหลานจะโทรมาใหม่",
  },
  female: {
    intro: "สวัสดีค่ะ หนูน้องหลาน ผู้ช่วย AI ที่ลูกหลานสมัครไว้ค่ะ",
    openingFallback: "วันนี้เป็นยังไงบ้างคะ",
    nudges: [
      "ไม่รีบนะคะ{n} ค่อย ๆ เล่าได้เลยค่ะ",
      "แล้วยังไงต่อคะ{n}",
      "หนูรอฟังอยู่นะคะ{n}",
      "ค่อย ๆ นึกได้เลยค่ะ{n} ไม่ต้องรีบนะคะ",
    ],
    checks: ["{n}ยังได้ยินหนูอยู่ไหมคะ", "{n}ยังอยู่ในสายไหมคะ"],
    notHeard: "หนูยังไม่ได้ยินเลยค่ะ ลองพูดอีกครั้งนะคะ",
    retry: "ขอโทษค่ะ เมื่อกี้หนูหลุดไปนิดนึง {n}เล่าต่อได้เลยค่ะ",
    giveUp: "ไม่เป็นไรนะคะ{n} วันนี้หนูขอวางสายก่อนนะคะ พรุ่งนี้เวลาเดิมหนูโทรมาใหม่นะคะ",
    sorry: "ขอโทษค่ะ มีปัญหานิดหน่อย",
    calling: "น้องหลานโทรมาหา{n}ค่ะ",
    thanks: "ขอบคุณที่คุยกับน้องหลานนะคะ พรุ่งนี้จะโทรมาใหม่ค่ะ",
    tomorrow: "ไม่เป็นไรค่ะ พรุ่งนี้น้องหลานจะโทรมาใหม่",
  },
};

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
    if (this.done) return;
    this.sentences.push(sentence);
    this.notify();
  }
  finish(text: string | null) {
    if (this.done) return;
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
  const elderIdRef = useRef<string | undefined>(undefined); // picks the family's voice
  const cache = useRef(new Map<string, Promise<string | null>>());
  const done = useRef<(() => void) | null>(null);

  const begin = useCallback((callId: string, elderId?: string) => {
    elderIdRef.current = elderId;
    for (const p of cache.current.values()) {
      void p.then((url) => url && URL.revokeObjectURL(url));
    }
    cache.current = new Map();
    callIdRef.current = callId;
  }, []);

  /** Fetch (or reuse) the audio for one sentence; call early to hide the wait. */
  const prefetch = useCallback((text: string, demoVoice?: DemoVoice): Promise<string | null> => {
    const key = JSON.stringify([text, demoVoice?.opening === true, demoVoice?.voice_grant ?? ""]);
    const hit = cache.current.get(key);
    if (hit) return hit;
    const p = fetch(demoVoice ? "/demo/tts" : "/call/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ call_id: callIdRef.current, text, elder_id: elderIdRef.current, ...demoVoice }),
    })
      .then(async (r) => (r.status === 200 ? URL.createObjectURL(await r.blob()) : null))
      .catch(() => null);
    cache.current.set(key, p);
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
    async (text: string, demoVoice?: DemoVoice): Promise<boolean> => {
      const url = await prefetch(text, demoVoice);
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

export type DemoVoice = { opening?: boolean; voice_grant?: string };
