import { describe, expect, it } from "vitest";

import { Resampler, Vad } from "@/components/demo/vad";

function feed(vad: Vad, rms: number, ms: number) {
  let result;
  for (let t = 0; t < ms; t += 20) result = vad.feed(rms, Math.min(20, ms - t));
  return result;
}

function speaking() {
  const vad = new Vad();
  feed(vad, 0.002, 200);
  expect(feed(vad, 0.1, 600)).toBe("speech");
  return vad;
}

describe("silence detection", () => {
  // 5 Dec (มายมิ้น, speed): the turn ends after ~1.0 s of silence (was 2.2 s). A longer pause
  // is caught by barge-in: the elder can go on speaking over น้องหลาน.
  it("cuts 1.0 second after the last word while a partial is pending", () => {
    const vad = speaking();
    expect(feed(vad, 0.002, 980)).toBe("speech");
    expect(vad.feed(0.002)).toBe("end");
  });

  it("keeps a short pause, including when Transcribe is settled", () => {
    const vad = speaking();
    vad.settled = true;
    expect(feed(vad, 0.002, 600)).toBe("speech");
    expect(feed(vad, 0.1, 100)).toBe("speech");
    expect(vad.settled).toBe(false);
    expect(feed(vad, 0.002, 980)).toBe("speech");
    expect(vad.feed(0.002)).toBe("end");
  });

  it("uses 0.7 s of silence once the sentence is closed (settled + closing word)", () => {
    const vad = speaking();
    vad.settled = true;
    expect(feed(vad, 0.002, 680)).toBe("speech");
    expect(vad.feed(0.002)).toBe("end");
  });

  it("does not count a 50 ms click as speech", () => {
    const vad = new Vad();
    feed(vad, 0.002, 200);
    expect(feed(vad, 0.5, 50)).toBe("wait");
    expect(feed(vad, 0.002, 2000)).toBe("wait");
    expect(vad.speaking).toBe(false);
  });

  it("times out after seven seconds without speech (then a gentle nudge)", () => {
    const vad = new Vad();
    expect(feed(vad, 0.002, 6980)).toBe("wait");
    expect(vad.feed(0.002)).toBe("timeout");
  });

  it("does not learn the speaker as room noise during calibration", () => {
    const vad = new Vad();
    feed(vad, 0.1, 200);
    expect(vad.noise).toBeLessThanOrEqual(0.025);
    expect(feed(vad, 0.1, 160)).toBe("speech");
  });
});

describe("streaming resampler", () => {
  it.each([48000, 44100])(
    "outputs 16,000 samples per second at %i Hz across worklet chunks",
    (rate) => {
      const resampler = new Resampler(rate);
      let length = 0;
      for (let i = 0; i < rate * 10; i += 128) {
        const pcm = resampler.push(new Float32Array(Math.min(128, rate * 10 - i)).fill(0.5));
        length += pcm.length;
        for (const sample of pcm) expect(sample).toBe(16383);
      }
      expect(Math.abs(length - 160000)).toBeLessThanOrEqual(1);
    },
  );

  it("clamps signed PCM to the 16-bit range", () => {
    const resampler = new Resampler(16000);
    expect([...resampler.push(new Float32Array([-2, -1, 0, 1, 2]))]).toEqual([
      -32768, -32768, 0, 32767, 32767,
    ]);
  });
});
