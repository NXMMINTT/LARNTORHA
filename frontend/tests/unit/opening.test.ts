import { describe, expect, it } from "vitest";

import { DEFAULT_INTRO, FILLERS, Opening, pickFiller, SLOW_MS } from "@/components/call/voice";

describe("fillers", () => {
  it("never says the same filler twice in a row", () => {
    let last: string | null = null;
    for (let i = 0; i < 50; i++) {
      const f = pickFiller(last);
      expect(f).not.toBe(last);
      expect(FILLERS).toContain(f);
      last = f;
    }
  });
  it("starts within 1.5 s of silence", () => {
    expect(SLOW_MS).toBeLessThanOrEqual(1500);
  });
});

describe("the opening", () => {
  it("intro says it is an AI (never cut)", () => {
    expect(DEFAULT_INTRO).toContain("ผู้ช่วย AI");
  });
  it("wakes a waiting reader for each sentence and at the end", async () => {
    const o = new Opening();
    const first = o.next(0);
    o.push("คุณยายครับ ผักบุ้งขึ้นแล้วหรือยังครับ");
    await first;
    expect(o.sentences).toHaveLength(1);
    const end = o.next(1);
    o.finish("คุณยายครับ ผักบุ้งขึ้นแล้วหรือยังครับ");
    await end;
    expect(o.done).toBe(true);
    await o.next(5); // done: resolves at once
  });
  it("two readers waiting both wake", async () => {
    const o = new Opening();
    const a = o.next(0);
    const b = o.next(0);
    o.finish(null);
    await Promise.all([a, b]);
    expect(o.text).toBeNull();
  });
});
