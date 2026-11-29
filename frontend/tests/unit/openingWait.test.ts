import { afterEach, describe, expect, it, vi } from "vitest";

import { OPENING_MAX_WAIT_MS, waitForOpening } from "@/components/call/openingWait";
import { DEFAULT_INTRO, Opening } from "@/components/call/voice";

afterEach(() => vi.useRealTimers());

describe("silent opening wait", () => {
  it("plays the existing AI intro and allows a natural continuation without a wake delay", async () => {
    vi.useFakeTimers();
    const opening = new Opening();
    expect(DEFAULT_INTRO).toContain("ผู้ช่วย AI");
    const wait = waitForOpening(opening.next(0));
    await vi.advanceTimersByTimeAsync(1700);
    opening.push("วันนี้ทำอะไรบ้างครับ");
    await expect(wait).resolves.toEqual({ ready: true, value: undefined });
    expect(opening.sentences[0]).toBe("วันนี้ทำอะไรบ้างครับ");
    expect(vi.getTimerCount()).toBe(0);
  });

  it("ends a stalled wait without waiting for audio or a late opening", async () => {
    vi.useFakeTimers();
    const opening = new Opening();
    const wait = waitForOpening(opening.next(0));
    await vi.advanceTimersByTimeAsync(OPENING_MAX_WAIT_MS);
    await expect(wait).resolves.toEqual({ ready: false });
    opening.finish(null);
    opening.push("สายเกินไป");
    opening.finish("สายเกินไป");
    expect(opening.text).toBeNull();
    expect(opening.sentences).toHaveLength(0);
    await expect(wait).resolves.toEqual({ ready: false });
    expect(vi.getTimerCount()).toBe(0);
  });

  it("handles a failed greeting without a promise rejection", async () => {
    vi.useFakeTimers();
    await expect(waitForOpening(Promise.reject(new Error("offline")))).resolves.toEqual({ ready: false });
    expect(vi.getTimerCount()).toBe(0);
  });
});
