import { describe, expect, it } from "vitest";

import { sttCounts } from "@/lib/stt";

describe("sttCounts", () => {
  it("keeps the two engines, clamped, and drops anything else", () => {
    expect(sttCounts({ transcribe: 3.4, webspeech: -2, other: 5 })).toEqual({ transcribe: 3, webspeech: 0 });
    expect(sttCounts({ transcribe: 5000 })).toEqual({ transcribe: 999 });
    expect(sttCounts("x")).toEqual({});
    expect(sttCounts(null)).toEqual({});
  });
});
