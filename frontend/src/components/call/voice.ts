"use client";
// น้องหลาน's voice in the browser, shared by /demo (voice mode) and /call.
// Audio comes from /call/tts (ElevenLabs behind the backend, cached there); null = text only,
// so a TTS outage never stalls the call.
import { useCallback, useEffect, useRef } from "react";

// Past this without a reply, น้องหลาน says one short acknowledgement from the TTS cache (no
// silence). 4 Dec "ตอบช้า คิดนาน": 1500 -> 700 so the elder hears a voice within ~1.5 s.
export const SLOW_MS = 700;

/** A 1669/1323 safety sentence: barge-in never cuts or skips it (code review E6). */
export const isSafetyLine = (text: string): boolean => /1669|1323/.test(text);

// น้องหลาน's voice (2 Dec): the family picks a male (default) or a female ready-made voice in
// /family/settings, and every fixed line follows it: male "ผม"/"ครับ", female "หนู"/"ค่ะ"
// (questions "คะ"). /…/warm tells the page which one ("gender").
export type Gender = "male" | "female";
export const asGender = (v: unknown): Gender => (v === "female" ? "female" : "male");

// Fixed lines, so their audio is always in the TTS cache (fetched while the phone rings).
// Short, soft and unhurried (feedback 30 Nov: sound like a grandchild, not a machine).
export const FILLER_MOODS_BY: Record<Gender, Record<"general" | "good" | "bad", readonly string[]>> = {
  male: {
    general: ["อืม…", "ครับๆ", "อ๋อ ครับ", "อืม ครับ", "ครับ เดี๋ยวผมนึกแป๊บนึงนะครับ"],
    good: ["ดีจังเลยครับ", "ดีใจด้วยนะครับ", "เยี่ยมเลยครับ"],
    bad: ["โอ้ ครับ…", "แย่เลยนะครับ", "เป็นห่วงเลยครับ"],
  },
  female: {
    general: ["อืม…", "ค่ะๆ", "อ๋อ ค่ะ", "อืม ค่ะ", "ค่ะ เดี๋ยวหนูนึกแป๊บนึงนะคะ"],
    good: ["ดีจังเลยค่ะ", "ดีใจด้วยนะคะ", "เยี่ยมเลยค่ะ"],
    bad: ["โอ้ ค่ะ…", "แย่เลยนะคะ", "เป็นห่วงเลยค่ะ"],
  },
};
export const FILLER_MOODS = FILLER_MOODS_BY.male;
export type Mood = keyof typeof FILLER_MOODS;
// Every filler of both voices (tests leave these out when they compare what was spoken).
export const FILLERS: readonly string[] = [
  ...new Set([
    ...Object.values(FILLER_MOODS_BY.male).flat(),
    ...Object.values(FILLER_MOODS_BY.female).flat(),
  ]),
];

// A short line about what the elder just said, picked by a keyword (no model call: instant,
// always cached). Health and worry words never get a topic line, only the "bad" mood.
// The male line; the female one ends with "เหรอคะ".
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
const topicLine = (line: string, gender: Gender) =>
  gender === "female" ? line.replace(/เหรอครับ$/, "เหรอคะ") : line;
export const TOPIC_LINES: readonly string[] = [
  ...TOPIC_ACKS.map(([, line]) => line),
  ...TOPIC_ACKS.map(([, line]) => topicLine(line, "female")),
];
const BAD = /ปวด|เจ็บ|ไม่สบาย|ป่วย|เหนื่อย|นอนไม่หลับ|เวียน|ไข้|ล้ม|เหงา|เศร้า|ตาย|ร้องไห้|ทุกข์|กลุ้ม|เครียด/;
const GOOD = /ดีใจ|สนุก|อร่อย|มีความสุข|ชอบ|สุดยอด|เยี่ยม|สบายดี|หัวเราะ/;

export function moodOf(said: string): Mood {
  if (BAD.test(said)) return "bad";
  if (GOOD.test(said)) return "good";
  return "general";
}

/** The topic line for what the elder said, or null (negated, worry words, or no topic). */
export function topicAck(said: string, gender: Gender = "male"): string | null {
  if (BAD.test(said)) return null;
  for (const [re, line] of TOPIC_ACKS) {
    const m = re.exec(said);
    // "ไม่ได้ไปตลาด": a topic said with "ไม่" just before it is not acknowledged as done.
    if (m && !/ไม่.{0,6}$/.test(said.slice(0, m.index))) return topicLine(line, gender);
  }
  return null;
}

/** A filler line for this mood, never the same one twice in a row. */
/** Lines already said in this call: a set (4 Dec, no acknowledgement twice in a call) or just the last. */
export type Said = string | null | ReadonlySet<string>;
const lastOf = (said: Said): string | null =>
  said === null || typeof said === "string" ? said : ([...said].at(-1) ?? null);
const wasSaid = (said: Said, line: string): boolean =>
  said === null ? false : typeof said === "string" ? said === line : said.has(line);

/** Remember a line as said (moved to the end, so it counts as the last one). */
export function noteAck(said: Set<string>, line: string): void {
  said.delete(line);
  said.add(line);
}

export function pickFiller(
  last: Said,
  mood: Mood = "general",
  random = Math.random,
  gender: Gender = "male",
): string {
  const moods = FILLER_MOODS_BY[gender];
  // Unused lines first; once all were said, anything but the last one.
  const fresh = moods[mood].filter((f) => !wasSaid(last, f));
  const pool = fresh.length ? fresh : moods[mood].filter((f) => f !== lastOf(last));
  return pool[Math.floor(random() * pool.length)] ?? moods[mood][0];
}

/**
 * What น้องหลาน says while thinking, once per turn: a line about what the elder just said when a
 * topic is clear, else a filler of the right mood. Not a line said before in this call (4 Dec).
 */
export function ackFor(
  said: string,
  last: Said,
  random = Math.random,
  gender: Gender = "male",
): { text: string; kind: "ack_topic" | "filler" } {
  const topic = topicAck(said, gender);
  if (topic && !wasSaid(last, topic)) return { text: topic, kind: "ack_topic" };
  return { text: pickFiller(last, moodOf(said), random, gender), kind: "filler" };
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

/** Every other fixed line น้องหลาน speaks on a call, per voice. {n} = how the elder is addressed. */
export const LINES: Record<
  Gender,
  {
    intro: string;
    openingFallback: string;
    nudges: readonly string[];
    checks: readonly string[];
    notHeard: string;
    retry: string; // the network dropped mid-reply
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
    retry: "ขอโทษครับ สัญญาณไม่ค่อยดี พูดอีกครั้งได้ไหมครับ",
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
    retry: "ขอโทษค่ะ สัญญาณไม่ค่อยดี พูดอีกครั้งได้ไหมคะ",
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
