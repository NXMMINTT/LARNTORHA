// TypeScript port of Vad and Resampler in codex-ref/larntorha_page_script.js.
export interface VadOptions {
  silenceMs: number;
  fastSilenceMs: number;
  calibMs: number;
  minVoiceMs: number;
  keepVoiceMs: number;
  minLevel: number;
  maxNoise: number;
  ratio: number;
  noSpeechMs: number;
  maxMs: number;
  noise?: number;
}

export const VAD_OPTIONS: VadOptions = {
  // 5 Dec (มายมิ้น): ~1.0 s (was 2.2 s: elders pause 1-2 s mid-sentence, 30 Nov). A pause that
  // ends the turn early is caught by barge-in: the elder can go on speaking over น้องหลาน.
  silenceMs: 1000,
  fastSilenceMs: 700, // only after a closing word (useSpeech CLOSING)
  calibMs: 200,
  minVoiceMs: 150,
  keepVoiceMs: 60,
  minLevel: 0.012,
  maxNoise: 0.025,
  ratio: 3,
  noSpeechMs: 7000, // then น้องหลาน nudges gently (CallScreen)
  maxMs: 60000,
};

export type VadEvent = "wait" | "speech" | "end" | "timeout";

/** Feed one 20 ms RMS window at a time; learn noise only before the first word. */
export class Vad {
  t = 0;
  noise: number | null;
  speaking = false;
  startT: number | null = null;
  lastVoiceT: number | null = null;
  settled = false;
  private run = 0;
  private calibMs: number;

  constructor(private readonly o: VadOptions = VAD_OPTIONS) {
    this.noise = typeof o.noise === "number" ? Math.min(o.maxNoise, o.noise) : null;
    this.calibMs = this.noise === null ? o.calibMs : 0;
  }

  threshold(): number {
    return Math.max(this.o.minLevel, (this.noise ?? 0) * this.o.ratio);
  }

  feed(rms: number, ms = 20): VadEvent {
    const o = this.o;
    this.t += ms;
    const voiced = this.t > this.calibMs && rms > this.threshold();
    if (!voiced) {
      if (!this.speaking) {
        this.noise = Math.min(o.maxNoise, this.noise === null ? rms : this.noise * 0.9 + rms * 0.1);
      }
      this.run = 0;
    } else {
      this.run += ms;
      if (this.run >= (this.speaking ? o.keepVoiceMs : o.minVoiceMs)) {
        if (!this.speaking) {
          this.speaking = true;
          this.startT = this.t - this.run;
        }
        this.lastVoiceT = this.t;
        this.settled = false;
      }
    }
    const quiet = this.speaking ? this.t - (this.lastVoiceT ?? this.t) : 0;
    if (this.speaking && this.settled && o.fastSilenceMs && quiet >= o.fastSilenceMs) return "end";
    if (this.speaking && quiet >= o.silenceMs) return "end";
    if (!this.speaking && this.t >= o.noSpeechMs) return "timeout";
    if (this.t >= o.maxMs) return "end";
    return this.speaking ? "speech" : "wait";
  }
}

/** Average input samples in each 16 kHz slot, retaining fractional position across chunks. */
export class Resampler {
  private readonly ratio: number;
  private rest = new Float32Array(0);
  private phase = 0;

  constructor(rate: number) {
    this.ratio = rate / 16000;
  }

  push(chunk: Float32Array): Int16Array {
    const all = new Float32Array(this.rest.length + chunk.length);
    all.set(this.rest);
    all.set(chunk, this.rest.length);
    const r = this.ratio;
    const len = Math.max(0, Math.floor((all.length - this.phase) / r));
    const out = new Int16Array(len);
    let pos = this.phase;
    for (let i = 0; i < len; i++, pos += r) {
      const start = Math.floor(pos);
      const end = Math.min(all.length, Math.max(start + 1, Math.floor(pos + r)));
      let sum = 0;
      for (let k = start; k < end; k++) sum += all[k];
      const v = Math.max(-1, Math.min(1, sum / (end - start)));
      out[i] = v < 0 ? v * 0x8000 : v * 0x7fff;
    }
    const used = Math.floor(pos);
    this.rest = all.slice(used);
    this.phase = pos - used;
    return out;
  }
}
