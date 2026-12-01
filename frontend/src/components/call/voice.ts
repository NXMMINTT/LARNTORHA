"use client";
// น้องหลาน's voice in the browser, shared by /demo (voice mode) and /call.
// Audio comes from /call/tts (ElevenLabs behind the backend, cached there); null = text only,
// so a TTS outage never stalls the call.
import { useCallback, useEffect, useRef } from "react";

export const SLOW_MS = 1500; // past this without a reply, น้องหลาน says one short line (no silence)

/** A 1669/1323 safety sentence: barge-in never cuts or skips it (code review E6). */
export const isSafetyLine = (text: string): boolean => /1669|1323/.test(text);

// Fixed lines, so their audio is always in the TTS cache (fetched while the phone rings).
// Short, soft and unhurried (feedback 30 Nov: sound like a grandchild, not a machine).
export const FILLER_MOODS = {
  general: ["อืม…", "ครับๆ", "อ๋อ ครับ", "อืม ครับ", "ครับ เดี๋ยวผมนึกแป๊บนึงนะครับ"],
  good: ["ดีจังเลยครับ", "ดีใจด้วยนะครับ", "เยี่ยมเลยครับ"],
  bad: ["โอ้ ครับ…", "แย่เลยนะครับ", "เป็นห่วงเลยครับ"],
} as const;
export type Mood = keyof typeof FILLER_MOODS;
export const FILLERS: readonly string[] = Object.values(FILLER_MOODS).flat();

// A short line about what the elder just said, picked by a keyword (no model call: instant,
// always cached). Health and worry words never get a topic line, only the "bad" mood.
const TOPIC_ACKS: [RegExp, string][] = [
  [/ตลาด/, "อ๋อ ไปตลาดเหรอครับ"],
  [/วัด/, "อ๋อ ไปวัดเหรอครับ"],
  [/ทำบุญ|ใส่บาตร|ไหว้พระ/, "อ๋อ ทำบุญเหรอครับ"],
  [/ผัก|สวน|ปลูก|รดน้ำ|ต้นไม้/, "อ๋อ เรื่องสวนเหรอครับ"],
  [/ละคร|ทีวี|โทรทัศน์/, "อ๋อ ดูทีวีเหรอครับ"],
  [/ทำกับข้าว|แกง|ทำต้ม|ผัด|ตำส้มตำ/, "อ๋อ ทำกับข้าวเหรอครับ"],
  [/ฝน/, "อ๋อ ฝนตกเหรอครับ"],
  [/แมว/, "อ๋อ น้องแมวเหรอครับ"],
  [/หมา|สุนัข/, "อ๋อ น้องหมาเหรอครับ"],
  [/ไก่/, "อ๋อ เรื่องไก่เหรอครับ"],
  [/เพื่อนบ้าน/, "อ๋อ เพื่อนบ้านเหรอครับ"],
  [/หาหมอ|โรงพยาบาล|อนามัย|รพ\.?สต/, "อ๋อ ไปหาหมอเหรอครับ"],
];
export const TOPIC_LINES: readonly string[] = TOPIC_ACKS.map(([, line]) => line);
const BAD = /ปวด|เจ็บ|ไม่สบาย|ป่วย|เหนื่อย|นอนไม่หลับ|เวียน|ไข้|ล้ม|เหงา|เศร้า|ตาย|ร้องไห้|ทุกข์|กลุ้ม|เครียด/;
const GOOD = /ดีใจ|สนุก|อร่อย|มีความสุข|ชอบ|สุดยอด|เยี่ยม|สบายดี|หัวเราะ/;

export function moodOf(said: string): Mood {
  if (BAD.test(said)) return "bad";
  if (GOOD.test(said)) return "good";
  return "general";
}

/** The topic line for what the elder said, or null (negated, worry words, or no topic). */
export function topicAck(said: string): string | null {
  if (BAD.test(said)) return null;
  for (const [re, line] of TOPIC_ACKS) {
    const m = re.exec(said);
    // "ไม่ได้ไปตลาด": a topic said with "ไม่" just before it is not acknowledged as done.
    if (m && !/ไม่.{0,6}$/.test(said.slice(0, m.index))) return line;
  }
  return null;
}

/** A filler line for this mood, never the same one twice in a row. */
export function pickFiller(last: string | null, mood: Mood = "general", random = Math.random): string {
  const pool = FILLER_MOODS[mood].filter((f) => f !== last);
  return pool[Math.floor(random() * pool.length)] ?? FILLER_MOODS[mood][0];
}

/**
 * What น้องหลาน says while thinking, once per turn: a line about what the elder just said when a
 * topic is clear, else a filler of the right mood. Never the same line twice in a row.
 */
export function ackFor(
  said: string,
  last: string | null,
  random = Math.random,
): { text: string; kind: "ack_topic" | "filler" } {
  const topic = topicAck(said);
  if (topic && topic !== last) return { text: topic, kind: "ack_topic" };
  return { text: pickFiller(last, moodOf(said), random), kind: "filler" };
}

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
  const prefetch = useCallback((text: string, demoVoice?: DemoVoice): Promise<string | null> => {
    const key = JSON.stringify([text, demoVoice?.opening === true, demoVoice?.voice_grant ?? ""]);
    const hit = cache.current.get(key);
    if (hit) return hit;
    const p = fetch(demoVoice ? "/demo/tts" : "/call/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ call_id: callIdRef.current, text, ...demoVoice }),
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
