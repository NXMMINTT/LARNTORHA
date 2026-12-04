"use client";
// The incoming call of น้องหลาน (CLAUDE.md §00.7 phase 1): ring → answer → speak / listen / think.
// Speech in: Amazon Transcribe through the presigned URL (useSpeech, Web Speech as fallback).
// Speech out: one sentence at a time from /call/tts (ElevenLabs behind the backend, cached);
// no audio (TTS down, cap reached) means the sentence stays on screen and the call goes on.
// Hang up: the chat goes into the same pipeline as every call (Bedrock summary → LINE card).
// Errors (M3): no mic, silence, network drop, AI slow or down, summary not sent → a polite Thai
// line or panel with "ลองอีกครั้ง", never a call stuck on one screen.
import { Bot, Mic, Phone, PhoneOff, RotateCcw, Send, WifiOff } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";

import {
  liveTurnAction,
  runDemoAction,
  sttSessionAction,
  type DemoState,
  type LiveTurnResult,
} from "@/app/demo/actions";
import { elderHangUpAction, elderSttAction, elderTurnAction } from "@/app/family/call/actions";
import { Mascot, type Pose } from "@/components/Brand";
import { micBlocked, useSpeech, type SpeechFail, type SttEngine } from "@/components/demo/useSpeech";

import { type Preroll, useBargeIn } from "./bargeIn";
import { waitForOpening } from "./openingWait";
import { streamTurn } from "./turnStream";
import {
  asGender,
  fillerFor,
  FILLERS_BY,
  type Gender,
  isSafetyLine,
  LINES,
  newCallId,
  newFillerState,
  nextUnused,
  noteFiller,
  Opening,
  SLOW_MS,
  startRingtone,
  withName,
} from "./voice";

type Phase =
  "ready" | "ringing" | "speaking" | "listening" | "thinking" | "problem" | "ending" | "ended";
type Turn = { speaker: "ai" | "elder"; text: string; asr_confidence?: number };
type Problem = { kind: "mic" | "ai"; message: string };
/** osm = /call (demo, logged-in อสม.) · elder = /family/call (the elder in LINE, LIFF). */
export type CallMode = "osm" | "elder";
const API: Record<CallMode, { base: string; stt: typeof sttSessionAction }> = {
  osm: { base: "/call", stt: sttSessionAction },
  elder: { base: "/family/call", stt: elderSttAction },
};

const MAX_AI_TURNS = 24; // same limit as /demo
const MAX_CALL_MS = 10 * 60 * 1000;
// The spoken fixed lines (retry, not heard, the goodbye after 3 quiet rounds, nudges) are in
// voice.ts LINES, per voice (male ผม/ครับ, female หนู/ค่ะ).
const AI_DOWN = "ขออภัย น้องหลานตอบไม่ได้ชั่วคราว ระบบอาจขัดข้องหรือตอบช้า กรุณาลองอีกครั้ง";
const OFFLINE = "อินเทอร์เน็ตหลุด กรุณาตรวจสัญญาณ แล้วกดลองอีกครั้ง";
const SEND_FAILED = "ขออภัย ส่งสรุปไม่สำเร็จ อาจเป็นเพราะอินเทอร์เน็ต กรุณากดส่งอีกครั้ง";
const MIC_HELP: Record<string, string> = {
  "not-allowed": 'เบราว์เซอร์ยังไม่อนุญาตให้ใช้ไมค์ กดรูปแม่กุญแจหรือไมค์ที่แถบที่อยู่ เลือก "อนุญาต" แล้วกดลองอีกครั้ง',
  "service-not-allowed": "เบราว์เซอร์นี้ไม่อนุญาตให้แปลงเสียง ลองเปิดด้วย Chrome หรือ Safari",
  "audio-capture": "ไม่พบไมโครโฟน หรือแอปอื่นกำลังใช้อยู่ ตรวจไมค์แล้วกดลองอีกครั้ง",
};
const MAX_AI_FAILS = 2; // then stop and show the problem panel instead of looping

function newStats() {
  return {
    answeredAt: 0,
    sttMs: 0,
    stt: {} as Partial<Record<SttEngine, number>>, // lines heard per speech-to-text engine
    first: [] as number[],
    full: [] as number[],
    errors: {} as Record<string, number>,
    // How น้องหลาน filled silences (test report): filler, ack_topic (about what was said),
    // nudge (the elder went quiet), check ("still there?").
    voice: {} as Record<string, number>,
    tapAt: 0, // performance.now() of the tap on "รับสาย"
    answerMs: null as number | null, // tap → first sound (or first line on screen without audio)
  };
}

const sleep = (ms: number) => new Promise<void>((r) => window.setTimeout(r, ms));
const INTRO_WAIT_MS = 800; // at the tap, wait this long at most for /warm's intro, then the default

function subscribeOnline(onChange: () => void): () => void {
  window.addEventListener("online", onChange);
  window.addEventListener("offline", onChange);
  return () => {
    window.removeEventListener("online", onChange);
    window.removeEventListener("offline", onChange);
  };
}

/** Resolves true when the browser is (back) online, false after ms without a connection. */
function waitOnline(ms: number): Promise<boolean> {
  if (navigator.onLine) return Promise.resolve(true);
  return new Promise((resolve) => {
    const back = () => {
      window.clearTimeout(timer);
      window.removeEventListener("online", back);
      resolve(true);
    };
    const timer = window.setTimeout(() => {
      window.removeEventListener("online", back);
      resolve(false);
    }, ms);
    window.addEventListener("online", back);
  });
}

/** liveTurnAction, but a dropped connection (the action itself throws) is an ordinary failure. */
async function safeLiveTurn(
  mode: CallMode,
  elderId: string,
  history: Turn[],
  callId: string,
): Promise<LiveTurnResult> {
  try {
    if (mode === "elder") return await elderTurnAction(history, callId);
    return await liveTurnAction(elderId, "ai", null, history, callId);
  } catch {
    return { ok: false, message: navigator.onLine ? AI_DOWN : OFFLINE };
  }
}

const MASCOT: Record<Phase, { pose: Pose; label: string }> = {
  ready: { pose: "phone", label: "พร้อมโทร" },
  ringing: { pose: "phone", label: "น้องหลานกำลังโทรมา…" },
  speaking: { pose: "call", label: "น้องหลานกำลังพูด" },
  listening: { pose: "headset", label: "น้องหลานกำลังฟัง" },
  thinking: { pose: "laptop", label: "น้องหลานกำลังคิด" },
  problem: { pose: "care", label: "ขอโทษครับ มีปัญหานิดหน่อย" },
  ending: { pose: "report", label: "กำลังส่งสรุปให้ลูกหลาน…" },
  ended: { pose: "wink", label: "วางสายแล้ว" },
};

export function CallScreen({
  elders,
  initialElderId,
  mode = "osm",
}: {
  elders: { id: string; name: string }[];
  initialElderId: string;
  mode?: CallMode;
}) {
  const api = API[mode];
  const [elderId, setElderId] = useState(initialElderId);
  const [phase, setPhase] = useState<Phase>("ready");
  const [caption, setCaption] = useState("");
  const [textOnly, setTextOnly] = useState(false); // the last sentence had no audio
  const [latency, setLatency] = useState<number | null>(null);
  const [result, setResult] = useState<DemoState | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [typed, setTyped] = useState("");
  const [unsent, setUnsent] = useState<FormData | null>(null); // the summary to send again
  const online = useSyncExternalStore(
    subscribeOnline,
    () => navigator.onLine,
    () => true,
  );

  const retryRef = useRef<(() => void) | null>(null); // what "ลองอีกครั้ง" does
  const stopBargeRef = useRef<() => void>(() => {}); // closes the barge-in mic at hang-up
  // Measured per call and sent with the summary (cost per user, test report): numbers only.
  const statsRef = useRef(newStats());
  const listenAt = useRef<number | null>(null);
  const countError = useCallback((kind: string) => {
    const e = statsRef.current.errors;
    e[kind] = (e[kind] ?? 0) + 1;
  }, []);
  const countVoice = useCallback((kind: string) => {
    const v = statsRef.current.voice;
    v[kind] = (v[kind] ?? 0) + 1;
  }, []);
  const stopListenClock = useCallback(() => {
    if (listenAt.current !== null) statsRef.current.sttMs += performance.now() - listenAt.current;
    listenAt.current = null;
  }, []);
  const aiFails = useRef(0);
  const turnsRef = useRef<Turn[]>([]);
  const callIdRef = useRef<string>("");
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const stopRingRef = useRef<(() => void) | null>(null);
  // Prepared while the phone rings: the intro (fixed, cached audio) and the rest of the opening.
  const openingRef = useRef<Opening | null>(null);
  const introRef = useRef<Promise<string> | null>(null);
  // The fillers of this call (5 Dec): at most 3, never two turns in a row (voice.ts fillerFor).
  const fillerRef = useRef(newFillerState());
  // The voice the family picked (from /warm; male until it answers): which fixed lines to say.
  const genderRef = useRef<Gender>("male");
  const [gender, setGender] = useState<Gender>("male");
  const audioCache = useRef(new Map<string, Promise<string | null>>());
  const liveRef = useRef(false); // false once hung up: late replies are dropped
  const speakDone = useRef<(() => void) | null>(null);
  const notHeard = useRef(0); // quiet or unheard rounds in a row (3 = goodbye)
  const usedLines = useRef(new Set<string>()); // nudges/checks already said in this call
  const addressRef = useRef(""); // how the family wants the elder addressed (from /warm)
  const bargeRef = useRef(false); // the elder cut in: queued sentences are not spoken
  const safetyRef = useRef(false); // a 1669/1323 sentence is playing: barge-in waits for its end
  const callTimerRef = useRef<number | undefined>(undefined);

  const elderName = elders.find((e) => e.id === elderId)?.name ?? "";
  const elderIdRef = useRef(elderId); // the family's voice for this elder (read in callbacks)
  useEffect(() => {
    elderIdRef.current = elderId;
  }, [elderId]);

  /** Audio for one sentence (object URL), or null to show it as text. Cached per call. */
  const audioFor = useCallback(
    (text: string): Promise<string | null> => {
      const hit = audioCache.current.get(text);
      if (hit) return hit;
      const p = fetch(`${api.base}/tts`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ call_id: callIdRef.current, text, elder_id: elderIdRef.current }),
      })
        .then(async (r) => (r.status === 200 ? URL.createObjectURL(await r.blob()) : null))
        .catch(() => null);
      audioCache.current.set(text, p);
      return p;
    },
    [api.base],
  );

  /** Say one line: play its audio, or keep it on screen for about as long as it would take.
   *  onStart fires when the sound starts (or, without audio, when the line is shown). */
  const say = useCallback(
    async (text: string, onStart?: () => void, opts?: { caption?: boolean }) => {
      if (opts?.caption !== false) setCaption(text);
      setPhase("speaking");
      const url = await audioFor(text);
      if (!liveRef.current) return;
      setTextOnly(url === null);
      if (url === null) countError("tts_text_only");
      await new Promise<void>((resolve) => {
        speakDone.current = resolve;
        const audio = audioRef.current;
        const quiet = () => {
          onStart?.();
          window.setTimeout(resolve, 1500 + text.length * 60);
        };
        if (url && audio) {
          audio.src = url;
          audio.onplaying = () => onStart?.();
          audio.onended = () => resolve();
          audio.onerror = () => resolve();
          audio.play().catch(quiet);
        } else {
          quiet();
        }
      });
      speakDone.current = null;
    },
    [audioFor, countError],
  );


  /** Send the summary; on a dropped connection keep it so "ส่งอีกครั้ง" can retry (same call_id). */
  const send = useCallback(
    async (fd: FormData) => {
      setPhase("ending");
      if (!navigator.onLine) await waitOnline(15000);
      let res: DemoState;
      try {
        res =
          mode === "elder"
            ? await elderHangUpAction({ kind: "idle" }, fd)
            : await runDemoAction({ kind: "idle" }, fd);
      } catch {
        res = { kind: "error", message: SEND_FAILED };
      }
      setUnsent(res.kind === "error" ? fd : null);
      setResult(res);
      setPhase("ended");
    },
    [mode],
  );

  const hangUp = useCallback(async () => {
    if (!liveRef.current) return;
    liveRef.current = false;
    stopBargeRef.current();
    stopRingRef.current?.();
    window.clearTimeout(callTimerRef.current);
    audioRef.current?.pause();
    speakDone.current?.();
    setProblem(null);
    setUnsent(null);
    const turns = turnsRef.current;
    if (!turns.some((t) => t.speaker === "elder")) {
      setPhase("ended");
      setResult({ kind: "error", message: "วางสายก่อนผู้สูงอายุพูด จึงไม่มีสรุปส่งไป" });
      return;
    }
    const fd = new FormData();
    fd.set("elder_id", elderId);
    fd.set("mode", "turns");
    fd.set("turns", JSON.stringify(turns));
    fd.set("call_id", callIdRef.current); // sending again cannot send a second card
    stopListenClock();
    const st = statsRef.current;
    fd.set(
      "client",
      JSON.stringify({
        duration_sec: st.answeredAt ? Math.round((Date.now() - st.answeredAt) / 1000) : 0,
        stt_seconds: Math.round(st.sttMs / 1000),
        stt: st.stt,
        first_ms: st.first,
        full_ms: st.full,
        errors: st.errors,
        voice: st.voice,
        ...(st.answerMs !== null ? { answer_ms: st.answerMs } : {}),
      }),
    );
    await send(fd);
  }, [elderId, send, stopListenClock]);

  /** Stop the call flow on a panel with a reason and a retry; the hang-up button stays. */
  const showProblem = useCallback(
    (p: Problem, retry: () => void) => {
      if (!liveRef.current) return;
      countError(p.kind === "mic" ? "mic" : p.message === OFFLINE ? "offline" : "ai_panel");
      retryRef.current = retry;
      setTyped("");
      setProblem(p);
      setPhase("problem");
    },
    [countError],
  );

  // useSpeech keeps its callbacks; the latest handlers are read through refs (set in an effect).
  const onHeardRef = useRef<
    (heard: string, confidence?: number, silent?: boolean, engine?: SttEngine) => Promise<void>
  >(async () => {});
  const onFailRef = useRef<(code: SpeechFail) => Promise<void>>(async () => {});
  const replyRef = useRef<() => Promise<void>>(async () => {});
  const speech = useSpeech(
    useCallback((heard: string, confidence: number | undefined, engine: SttEngine) => {
      void onHeardRef.current(heard, confidence, false, engine);
    }, []),
    useCallback((code: SpeechFail) => {
      void onFailRef.current(code);
    }, []),
    api.stt,
  );

  // What the elder said over น้องหลาน (barge-in) opens the next listen (code review E7).
  const takeHeldRef = useRef<() => Preroll | null>(() => null);
  const listen = useCallback(() => {
    if (!liveRef.current) return;
    setProblem(null);
    setPhase("listening");
    setCaption("");
    listenAt.current = performance.now();
    speech.listen(() => takeHeldRef.current());
  }, [speech]);

  /**
   * น้องหลาน's next line for the chat so far, spoken sentence by sentence as it streams in
   * (/call/turn), with one short acknowledgement if it is slow (F1). If the stream fails before any
   * sentence, the one-piece server action answers instead.
   */
  const reply = useCallback(async () => {
    setPhase("thinking");
    bargeRef.current = false;
    const aiTurns = turnsRef.current.filter((t) => t.speaker === "ai").length;
    const started = performance.now();
    let filler: Promise<void> | null = null;
    // A filler only if the first sentence is slower than SLOW_MS, and only when fillerFor allows
    // it (≤ 3 per call, not two turns in a row, none after a danger or sad line). Heard, not shown,
    // never in the transcript (so not in the summary or the memory either).
    const lastElder = [...turnsRef.current].reverse().find((t) => t.speaker === "elder");
    const line = fillerFor(fillerRef.current, lastElder?.text ?? "", genderRef.current);
    let played: string | null = null;
    if (line) void audioFor(line); // cached in S3: ready long before SLOW_MS
    const timer = window.setTimeout(() => {
      if (!line || !liveRef.current) return;
      played = line;
      countVoice("filler");
      filler = say(line, undefined, { caption: false }).then(() => setPhase("thinking"));
    }, SLOW_MS);
    let queue: Promise<void> = Promise.resolve();
    let first = true;
    const speak = (text: string) => {
      void audioFor(text); // fetch audio now, while the sentence before is still playing
      queue = queue.then(async () => {
        if (filler) await filler;
        if (!liveRef.current) return;
        // After a barge-in the rest is skipped, except the 1669/1323 lines (code review E6).
        if (bargeRef.current && !isSafetyLine(text)) return;
        safetyRef.current = isSafetyLine(text);
        try {
          await say(text);
        } finally {
          safetyRef.current = false;
        }
      });
    };
    const streamed = await streamTurn(
      elderId,
      turnsRef.current,
      (text) => {
        if (first) {
          first = false;
          window.clearTimeout(timer);
          const ms = Math.round(performance.now() - started);
          setLatency(ms);
          statsRef.current.first.push(ms);
        }
        speak(text);
      },
      undefined,
      callIdRef.current,
      `${api.base}/turn`,
    );
    const fullMs = Math.round(performance.now() - started);
    window.clearTimeout(timer);
    noteFiller(fillerRef.current, played);

    let text: string | null = null;
    let end = false;
    let why = AI_DOWN;
    const rateLimited = !streamed.ok && streamed.rateLimited;
    if (streamed.ok) {
      text = streamed.turn.text;
      end = streamed.turn.end;
    } else if (streamed.said.length) {
      text = streamed.said.join(" "); // cut half way: keep what was said
    } else if (rateLimited) {
      why = "ใช้งานถี่เกินไป กรุณารอประมาณ 1 นาทีแล้วกดลองอีกครั้ง";
    } else {
      countError("stream_failed");
      const res = await safeLiveTurn(mode, elderId, turnsRef.current, callIdRef.current);
      if (res.ok) {
        text = res.turn.text;
        end = res.turn.end;
        const ms = Math.round(performance.now() - started);
        setLatency(ms);
        statsRef.current.first.push(ms);
        statsRef.current.full.push(ms);
        speak(text);
      } else if (res.message) {
        why = res.message;
      }
    }
    await queue;
    if (filler) await filler;
    if (!liveRef.current) return;
    if (text === null) {
      aiFails.current += 1;
      countError(rateLimited ? "rate_limited" : "ai");
      if (!navigator.onLine && !(await waitOnline(15000))) why = OFFLINE;
      if (!liveRef.current) return;
      if (aiFails.current >= MAX_AI_FAILS || rateLimited || why === OFFLINE) {
        showProblem({ kind: "ai", message: why }, () => {
          aiFails.current = 0;
          void replyRef.current();
        });
        return;
      }
      await say(LINES[genderRef.current].retry);
      listen();
      return;
    }
    aiFails.current = 0;
    if (streamed.ok || streamed.said.length) statsRef.current.full.push(fullMs);
    turnsRef.current = [...turnsRef.current, { speaker: "ai", text }];
    if (end || aiTurns + 1 >= MAX_AI_TURNS) void hangUp();
    else listen();
  }, [api.base, audioFor, countError, countVoice, elderId, hangUp, listen, mode, say, showProblem]);

  const onHeard = useCallback(
    async (heard: string, confidence?: number, silent = false, engine?: SttEngine) => {
      if (!liveRef.current) return;
      stopListenClock();
      if (engine) {
        const stt = statsRef.current.stt;
        stt[engine] = (stt[engine] ?? 0) + 1;
      }
      const text = heard.trim();
      if (!text) {
        countError(silent ? "silence" : "no_speech");
        notHeard.current += 1;
        const name = addressRef.current || elderName;
        if (notHeard.current > 2) {
          await say(withName(LINES[genderRef.current].giveUp, name));
          return void hangUp();
        }
        // Quiet: a soft nudge first, then "can you still hear me?". Unheard speech: ask again.
        const lines = LINES[genderRef.current];
        let line = lines.notHeard;
        if (silent) {
          const pool = notHeard.current === 1 ? lines.nudges : lines.checks;
          line = withName(nextUnused(pool, usedLines.current), name);
          countVoice(notHeard.current === 1 ? "nudge" : "check");
        }
        await say(line);
        listen();
        return;
      }
      notHeard.current = 0;
      setCaption(text);
      const turn: Turn = { speaker: "elder", text };
      if (typeof confidence === "number") turn.asr_confidence = Math.round(confidence * 100) / 100;
      turnsRef.current = [...turnsRef.current, turn];
      await reply();
    },
    [countError, countVoice, elderName, hangUp, listen, reply, say, stopListenClock],
  );

  /** The utterance ended without text: fix the mic, wait for the network, or ask again. */
  const onSpeechFail = useCallback(
    async (code: SpeechFail) => {
      if (!liveRef.current) return;
      stopListenClock();
      if (code === "network" || code === "transcribe") countError("stt_" + code);
      if (micBlocked(code)) {
        showProblem({ kind: "mic", message: MIC_HELP[code] ?? MIC_HELP["audio-capture"] }, listen);
        return;
      }
      if (code === "network" && !navigator.onLine) {
        if (await waitOnline(30000)) listen();
        else showProblem({ kind: "ai", message: OFFLINE }, listen);
        return;
      }
      // Nobody spoke: nudge gently. Spoke but no text: "I didn't hear you". 3 in a row: goodbye.
      await onHeard("", undefined, code === "silence");
    },
    [countError, listen, onHeard, showProblem, stopListenClock],
  );
  useEffect(() => {
    onHeardRef.current = onHeard;
    onFailRef.current = onSpeechFail;
    replyRef.current = reply;
  }, [onHeard, onSpeechFail, reply]);

  /**
   * Everything the first seconds need, before anyone answers: /warm wakes the elder's AgentCore
   * session and fetches memory and returns the fixed intro (greeting + "I am an AI"); its audio,
   * and the default intro's come from the TTS cache; the rest of the opening streams
   * into an Opening buffer. Nothing here waits for liveRef: it all runs while the phone rings.
   */
  const prepare = useCallback(() => {
    const callId = newCallId();
    const elder = elderIdRef.current;
    callIdRef.current = callId;
    turnsRef.current = [];
    audioCache.current = new Map();
    notHeard.current = 0;
    aiFails.current = 0;
    statsRef.current = newStats();
    listenAt.current = null;
    void audioFor(LINES[genderRef.current].intro);
    usedLines.current = new Set();
    fillerRef.current = newFillerState();
    const opening = new Opening();
    openingRef.current = opening;
    const intro = fetch(`${api.base}/warm`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ call_id: callId, elder_id: elder }),
    })
      .then((r) =>
        r.ok ? (r.json() as Promise<{ intro?: unknown; address?: unknown; gender?: unknown }>) : null,
      )
      .then((j) => {
        if (typeof j?.address === "string") addressRef.current = j.address;
        const g = asGender(j?.gender);
        genderRef.current = g;
        setGender(g);
        // The fillers of this voice: cached in S3, ready long before anyone needs one.
        for (const f of FILLERS_BY[g]) void audioFor(f);
        return typeof j?.intro === "string" && j.intro ? j.intro : LINES[g].intro;
      })
      .catch(() => {
        for (const f of FILLERS_BY[genderRef.current]) void audioFor(f);
        return LINES[genderRef.current].intro;
      });
    introRef.current = intro;
    void intro.then(async (text) => {
      if (opening.done) return;
      opening.intro = text;
      void audioFor(text);
      const history: Turn[] = [{ speaker: "ai", text }];
      const res = await streamTurn(
        elder,
        history,
        (s) => {
          if (opening.done) return;
          void audioFor(s); // fetch the audio now, the elder has not even answered yet
          opening.push(s);
        },
        undefined,
        callId,
        `${api.base}/turn`,
      );
      if (opening.done) return;
      if (res.ok || res.said.length) {
        opening.finish(res.ok ? res.turn.text : res.said.join(" "));
        return;
      }
      const one = await safeLiveTurn(mode, elder, history, callId);
      if (opening.done) return;
      if (one.ok) {
        void audioFor(one.turn.text);
        opening.push(one.turn.text);
      }
      opening.finish(one.ok ? one.turn.text : null);
    });
  }, [api.base, audioFor, mode]);

  /**
   * The opening, from the tap: the intro plays at once (it says น้องหลาน is an AI and is never cut
   * short by the rules), then the rest as it arrives. If the rest is slower than SLOW_MS, one short
   * filler (F1); still nothing after OPENING_MAX_WAIT_MS, a plain question, but only if nothing
   * else was spoken. The transcript contains what was said.
   */
  const greet = useCallback(async () => {
    setProblem(null);
    bargeRef.current = false;
    if (!openingRef.current) prepare();
    const opening = openingRef.current as Opening;
    const st = statsRef.current;
    const heard = () => {
      if (st.answerMs === null) st.answerMs = Math.round(performance.now() - st.tapAt);
    };
    const intro =
      opening.intro ??
      (await Promise.race([
        introRef.current ?? LINES[genderRef.current].intro,
        sleep(INTRO_WAIT_MS).then(() => LINES[genderRef.current].intro),
      ]));
    const said = [intro];
    await say(intro, heard);
    let i = 0;
    let openingFiller: string | null = null; // the opening is a turn too (fillerFor's rules)
    while (liveRef.current && !bargeRef.current) {
      if (i < opening.sentences.length) {
        const s = opening.sentences[i++];
        said.push(s);
        await say(s, heard);
        continue;
      }
      if (opening.done) break;
      setPhase("thinking");
      const ready = await Promise.race([
        opening.next(i).then(() => true),
        sleep(SLOW_MS).then(() => false),
      ]);
      const f: string | null =
        !ready && !openingFiller ? fillerFor(fillerRef.current, "", genderRef.current) : null;
      if (f && liveRef.current) {
        openingFiller = f; // one filler per turn at most (F1)
        countError("opening_filler");
        countVoice("filler");
        await say(f, heard, { caption: false });
        continue;
      }
      if (!ready) {
        // still nothing: wait a little more, then the plain question (feature/tester-voice-preview)
        const late = await waitForOpening(opening.next(i));
        if (!late.ready) {
          opening.finish(null); // ignore late opening audio after the fallback
          break;
        }
      }
    }
    noteFiller(fillerRef.current, openingFiller);
    if (!liveRef.current) return;
    if (!bargeRef.current && said.length === 1) {
      countError("opening_fallback");
      const fallback = LINES[genderRef.current].openingFallback;
      said.push(fallback);
      await say(fallback, heard);
    }
    if (!liveRef.current) return;
    turnsRef.current = [{ speaker: "ai", text: said.join(" ") }];
    listen();
  }, [countError, countVoice, listen, prepare, say]);

  const resetScreen = () => {
    setUnsent(null);
    setResult(null);
    setProblem(null);
    setLatency(null);
    setCaption("");
  };

  /** Start ringing; meanwhile prepare the opening and its audio so answering has no wait. */
  const ring = () => {
    prepare();
    resetScreen();
    liveRef.current = true;
    setPhase("ringing");
    stopRingRef.current = startRingtone();
  };

  // In LINE the page itself is the ringing phone: prepare as soon as it opens.
  const preparedOnOpen = useRef(false);
  useEffect(() => {
    if (mode !== "elder" || preparedOnOpen.current) return;
    preparedOnOpen.current = true;
    prepare();
  }, [mode, prepare]);

  /** Barge-in: stop น้องหลาน and listen now. */
  const interrupt = () => {
    bargeRef.current = true; // skip the sentences still queued
    if (safetyRef.current) return; // never cut the 1669/1323 advice half way (E6)
    audioRef.current?.pause();
    speakDone.current?.();
  };

  // Barge-in without the button: the mic listens while น้องหลาน speaks (echo-cancelled).
  const barge = useBargeIn(phase === "speaking", () => {
    countError("barge_in"); // counted with the call's numbers (not an error, just how often)
    interrupt();
  });
  useEffect(() => {
    takeHeldRef.current = barge.take;
  }, [barge.take]);

  const answer = useCallback(async () => {
    stopRingRef.current?.();
    stopRingRef.current = null;
    // One call at most 10 minutes (request limits, CLAUDE.md §00.4).
    callTimerRef.current = window.setTimeout(() => void hangUp(), MAX_CALL_MS);
    // Unlock audio playback inside the tap (mobile browsers need a user gesture).
    audioRef.current?.play().catch(() => {});
    statsRef.current.answeredAt = Date.now();
    statsRef.current.tapAt = performance.now();
    stopBargeRef.current = barge.stop;
    void barge.start(); // inside the tap: mobile browsers need a gesture
    await greet();
  }, [barge, greet, hangUp]);

  /** The mic panel's fallback: type what the elder said (laptops without a mic, tests). */
  const sendTyped = () => {
    const text = typed.trim().slice(0, 1000);
    if (!text) return;
    setTyped("");
    setProblem(null);
    void onHeard(text);
  };

  useEffect(
    () => () => {
      liveRef.current = false;
      stopRingRef.current?.();
      window.clearTimeout(callTimerRef.current);
    },
    [],
  );

  const m = phase === "problem" ? { ...MASCOT.problem, label: LINES[gender].sorry } : MASCOT[phase];
  const inCall = phase === "speaking" || phase === "listening" || phase === "thinking";

  return (
    <main className="mx-auto flex w-full max-w-md flex-1 flex-col items-center gap-5 px-5 py-6 text-center">
      {/* Hidden player; one element so the unlock in answer() carries over. */}
      <audio ref={audioRef} preload="auto" className="hidden" />

      <span className="inline-flex items-center gap-1.5 rounded-full bg-brand-900 px-4 py-1.5 text-[15px] font-bold text-white">
        <Bot aria-hidden className="size-4" /> น้องหลานเป็น AI
      </span>

      {!online && phase !== "ready" && (
        <p
          role="status"
          className="m-0 inline-flex w-full items-center justify-center gap-2 rounded-2xl bg-warn-bg px-4 py-3 text-[17px] font-semibold text-ink"
        >
          <WifiOff aria-hidden className="size-5 shrink-0" /> อินเทอร์เน็ตหลุด กำลังรอสัญญาณ…
        </p>
      )}

      <div className="relative mt-2 flex size-64 items-center justify-center">
        {phase === "listening" && (
          <>
            <span className="absolute inset-6 rounded-full bg-brand-600/20 motion-safe:animate-ping" />
            <span className="absolute inset-12 rounded-full bg-brand-600/15" />
          </>
        )}
        {phase === "ringing" && (
          <span className="absolute inset-4 rounded-full border-4 border-brand-600/40 motion-safe:animate-ping" />
        )}
        <div
          className={
            phase === "speaking"
              ? "motion-safe:animate-talk"
              : phase === "ringing"
                ? "motion-safe:animate-ring"
                : phase === "thinking"
                  ? "motion-safe:animate-bob"
                  : ""
          }
        >
          <Mascot pose={m.pose} className="relative h-56 w-auto" priority />
        </div>
        {phase === "thinking" && (
          <span
            aria-hidden
            className="absolute -top-1 right-6 flex gap-1.5 rounded-full bg-white px-3 py-2 shadow"
          >
            {[0, 150, 300].map((d) => (
              <span
                key={d}
                className="size-2.5 rounded-full bg-brand-600 motion-safe:animate-bounce"
                style={{ animationDelay: `${d}ms` }}
              />
            ))}
          </span>
        )}
      </div>

      <p className="m-0 text-[22px] font-bold text-ink" aria-live="polite">
        {m.label}
      </p>
      {elderName && phase !== "ready" && (
        <p className="m-0 -mt-3 text-[17px] text-ink-muted">โทรหา {elderName}</p>
      )}

      {/* What is being said, large for older eyes. */}
      <div aria-live="polite" className="min-h-24 w-full">
        {phase === "listening" && speech.interim && (
          <p className="m-0 text-[22px] leading-relaxed text-ink-muted">{speech.interim}</p>
        )}
        {phase !== "listening" && phase !== "problem" && caption && (
          <p className="m-0 rounded-2xl bg-white px-4 py-3 text-[22px] leading-relaxed text-ink shadow-sm">
            {caption}
          </p>
        )}
        {textOnly && phase === "speaking" && (
          <p className="m-0 mt-2 text-[15px] text-ink-muted">ตอนนี้เสียงไม่พร้อม น้องหลานตอบเป็นข้อความ</p>
        )}
        {speech.error && phase === "listening" && (
          <p className="m-0 mt-2 text-[15px] text-danger">{speech.error}</p>
        )}
      </div>

      {phase === "ready" && mode === "elder" && (
        <div className="mt-2 flex w-full flex-col items-center gap-4">
          <p className="m-0 text-[20px] text-ink">{withName(LINES[gender].calling, elderName)}</p>
          <div className="flex w-full items-start justify-around">
            <CallButton
              label="ไม่รับ"
              tone="red"
              onClick={() => {
                setResult({ kind: "error", message: LINES[gender].tomorrow });
                setPhase("ended");
              }}
              icon={<PhoneOff className="size-9" />}
            />
            <CallButton
              label="รับสาย"
              tone="green"
              onClick={() => {
                if (!openingRef.current) prepare();
                resetScreen();
                liveRef.current = true;
                void answer();
              }}
              icon={<Phone className="size-9" />}
            />
          </div>
          {!speech.supported && (
            <p className="m-0 text-[16px] text-danger">เครื่องนี้ใช้ไมค์ไม่ได้ ลองเปิดใน LINE บนมือถืออีกครั้ง</p>
          )}
        </div>
      )}

      {phase === "ready" && mode === "osm" && (
        <div className="flex w-full flex-col gap-3">
          <label className="flex flex-col gap-1 text-left text-[16px] font-semibold text-ink">
            ผู้สูงอายุ (ข้อมูลสมมติ)
            <select
              value={elderId}
              onChange={(e) => setElderId(e.target.value)}
              className="min-h-12 rounded-xl border border-line bg-white px-3 text-[17px]"
            >
              {elders.map((e) => (
                <option key={e.id} value={e.id}>
                  {e.name}
                </option>
              ))}
            </select>
          </label>
          <button
            type="button"
            onClick={ring}
            disabled={!elderId}
            className="min-h-14 rounded-full bg-brand-600 text-[19px] font-bold text-white disabled:opacity-50"
          >
            ให้น้องหลานโทรมา (ทดสอบ)
          </button>
          <Link href="/call/voice-preview" className="py-2 text-center text-sm font-semibold text-brand-700 underline">
            ลองฟังเสียงเทียบ Inline Audio Tags
          </Link>
          {!speech.supported && (
            <p className="m-0 text-[15px] text-danger">เบราว์เซอร์นี้ใช้ไมค์ไม่ได้ ลอง Chrome หรือ Safari</p>
          )}
        </div>
      )}

      {phase === "ringing" && (
        <div className="mt-2 flex w-full items-start justify-around">
          <CallButton
            label="วางสาย"
            tone="red"
            onClick={() => void hangUp()}
            icon={<PhoneOff className="size-9" />}
          />
          <CallButton
            label="รับสาย"
            tone="green"
            onClick={() => void answer()}
            icon={<Phone className="size-9" />}
          />
        </div>
      )}

      {phase === "problem" && problem && (
        <div className="flex w-full flex-col gap-3" role="alert">
          <p className="m-0 rounded-2xl bg-white px-4 py-3 text-[18px] leading-relaxed text-ink shadow-sm">
            {problem.message}
          </p>
          <button
            type="button"
            onClick={() => retryRef.current?.()}
            className="inline-flex min-h-14 items-center justify-center gap-2 rounded-full bg-brand-600 text-[19px] font-bold text-white"
          >
            <RotateCcw aria-hidden className="size-5" /> ลองอีกครั้ง
          </button>
          {problem.kind === "mic" && (
            <form
              className="flex gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                sendTyped();
              }}
            >
              <label className="sr-only" htmlFor="typed-line">
                พิมพ์สิ่งที่ผู้สูงอายุพูดแทนเสียง
              </label>
              <input
                id="typed-line"
                value={typed}
                onChange={(e) => setTyped(e.target.value)}
                maxLength={1000}
                placeholder="หรือพิมพ์แทนเสียง…"
                className="min-h-12 flex-1 rounded-xl border border-line bg-white px-3 text-[17px]"
              />
              <button
                type="submit"
                disabled={!typed.trim()}
                aria-label="ส่งข้อความ"
                className="inline-flex min-h-12 min-w-12 items-center justify-center rounded-xl bg-brand-900 text-white disabled:opacity-50"
              >
                <Send aria-hidden className="size-5" />
              </button>
            </form>
          )}
          <div className="flex justify-center">
            <CallButton
              label="วางสาย"
              tone="red"
              onClick={() => void hangUp()}
              icon={<PhoneOff className="size-9" />}
            />
          </div>
        </div>
      )}

      {inCall && (
        <div className="mt-2 flex w-full items-start justify-around">
          <CallButton
            label="วางสาย"
            tone="red"
            onClick={() => void hangUp()}
            icon={<PhoneOff className="size-9" />}
          />
          {phase === "speaking" && (
            <CallButton
              label="พูดแทรก"
              tone="blue"
              onClick={interrupt}
              icon={<Mic className="size-9" />}
            />
          )}
          {phase === "listening" && (
            <CallButton
              label="พูดจบแล้ว"
              tone="blue"
              onClick={speech.stop}
              icon={<Mic className="size-9" />}
            />
          )}
        </div>
      )}

      {phase === "ended" && (
        <div className="flex w-full flex-col gap-3">
          {result?.kind === "done" && mode === "elder" && (
            <p className="m-0 rounded-2xl bg-white px-4 py-3 text-[19px] text-ink shadow-sm">
              {LINES[gender].thanks}
            </p>
          )}
          {result?.kind === "done" && mode === "osm" && (
            <p className="m-0 rounded-2xl bg-white px-4 py-3 text-[17px] text-ink shadow-sm">
              ส่งสรุปแล้ว · สถานะ {result.result.status} · การ์ด {result.result.card ?? "—"} · ส่ง LINE{" "}
              {result.result.notified} ข้อความ
            </p>
          )}
          {result?.kind === "error" && (
            <p className="m-0 rounded-2xl bg-white px-4 py-3 text-[17px] text-danger shadow-sm">
              {result.message}
            </p>
          )}
          {result?.kind === "error" && unsent && (
            <button
              type="button"
              onClick={() => void send(unsent)}
              className="inline-flex min-h-14 items-center justify-center gap-2 rounded-full bg-brand-600 text-[19px] font-bold text-white"
            >
              <Send aria-hidden className="size-5" /> ส่งสรุปอีกครั้ง
            </button>
          )}
          {mode === "osm" && (
            <button
              type="button"
              onClick={() => setPhase("ready")}
              className="inline-flex min-h-12 items-center justify-center gap-2 rounded-full border border-line bg-white text-[17px] font-semibold"
            >
              <RotateCcw aria-hidden className="size-5" /> โทรใหม่
            </button>
          )}
          {mode === "osm" && (
            <Link href="/dashboard" className="text-[16px] font-semibold text-brand-600 underline">
              ไปหน้า Dashboard
            </Link>
          )}
        </div>
      )}

      {latency !== null && (
        <p className="m-0 mt-auto text-[13px] text-ink-muted">
          เวลาตอบล่าสุด {(latency / 1000).toFixed(1)} วินาที
        </p>
      )}
      <p className="m-0 text-[13px] text-ink-muted">
        ไม่ใช่สายด่วน · เหตุฉุกเฉินโทร <strong>1669</strong>
        {mode === "osm" && " · ข้อมูลสมมติเท่านั้น"}
      </p>
    </main>
  );
}

function CallButton({
  label,
  tone,
  onClick,
  icon,
}: {
  label: string;
  tone: "red" | "green" | "blue";
  onClick: () => void;
  icon: React.ReactNode;
}) {
  const bg = tone === "red" ? "bg-danger" : tone === "green" ? "bg-ok" : "bg-brand-600";
  return (
    <button type="button" onClick={onClick} className="flex flex-col items-center gap-2">
      <span
        className={`flex size-20 items-center justify-center rounded-full text-white shadow-lg ${bg}`}
      >
        {icon}
      </span>
      <span className="text-[17px] font-bold text-ink">{label}</span>
    </button>
  );
}
