import { describe, expect, it } from "vitest";

import { BargeDetector, HeldAudio } from "@/components/call/bargeIn";

const run = (d: BargeDetector, rms: number, ms: number) => {
  let fired = false;
  for (let t = 0; t < ms; t += 20) fired = d.feed(rms) || fired;
  return fired;
};

describe("BargeDetector", () => {
  it("ignores quiet echo and short sounds", () => {
    const d = new BargeDetector();
    expect(run(d, 0.01, 1000)).toBe(false); // echo / room noise
    expect(run(d, 0.2, 200)).toBe(false); // a cough
    expect(run(d, 0.01, 400)).toBe(false);
  });
  it("fires once when the elder talks over the speaker", () => {
    const d = new BargeDetector();
    run(d, 0.01, 400); // learn the room
    expect(run(d, 0.15, 600)).toBe(true);
    expect(run(d, 0.15, 600)).toBe(false); // only once per sentence
    d.reset();
    run(d, 0.01, 400);
    expect(run(d, 0.15, 600)).toBe(true);
  });
});

describe("HeldAudio (code review E7)", () => {
  const chunk = (n: number, v = 0.1) => new Float32Array(n).fill(v);

  it("gives nothing without a barge-in, and keeps only the last 1.5 s before it", () => {
    const h = new HeldAudio(1000); // 1000 samples a second, easy numbers
    for (let i = 0; i < 30; i++) h.push(chunk(100));
    expect(h.take()).toBeNull(); // น้องหลาน finished her sentence: nothing to hear
    for (let i = 0; i < 30; i++) h.push(chunk(100));
    h.hold();
    for (let i = 0; i < 10; i++) h.push(chunk(100, 0.5));
    const got = h.take()!;
    expect(got.rate).toBe(1000);
    expect(got.samples.length).toBe(1500 + 1000); // 1.5 s before + 1 s after the barge-in
    expect(got.samples[got.samples.length - 1]).toBeCloseTo(0.5);
    expect(h.take()).toBeNull(); // taken once
  });

  it("stops growing after 20 s held, keeping the start (the danger words)", () => {
    const h = new HeldAudio(100);
    h.hold();
    h.push(chunk(10, 0.9));
    for (let i = 0; i < 400; i++) h.push(chunk(10));
    const got = h.take()!;
    expect(got.samples.length).toBe(2000);
    expect(got.samples[0]).toBeCloseTo(0.9);
  });
});
