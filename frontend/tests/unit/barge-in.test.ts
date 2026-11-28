import { describe, expect, it } from "vitest";

import { BargeDetector } from "@/components/call/bargeIn";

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
