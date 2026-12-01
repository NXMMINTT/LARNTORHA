import { describe, expect, it } from "vitest";

import { ackFor, FILLER_MOODS_BY, LINES, pickFiller, topicAck } from "@/components/call/voice";

// 2 Dec: the family picks a male (default, "ผม"/"ครับ") or a female voice ("หนู"/"ค่ะ"/"คะ").
const WRONG = { male: ["หนู", "ค่ะ"], female: ["ผม", "ครับ"] } as const;

function allLines(gender: "male" | "female"): string[] {
  const l = LINES[gender];
  return [
    l.intro,
    l.openingFallback,
    l.notHeard,
    l.retry,
    l.giveUp,
    l.sorry,
    l.calling,
    l.thanks,
    l.tomorrow,
    ...l.nudges,
    ...l.checks,
    ...Object.values(FILLER_MOODS_BY[gender]).flat(),
  ];
}

describe("fixed lines per voice", () => {
  for (const gender of ["male", "female"] as const) {
    it(`${gender} lines never use the other voice's words`, () => {
      for (const line of allLines(gender)) {
        for (const w of WRONG[gender]) expect(line, line).not.toContain(w);
      }
    });
  }

  it("the female intro still says it is an AI", () => {
    expect(LINES.female.intro).toContain("AI");
    expect(LINES.female.intro.startsWith("สวัสดีค่ะ หนูน้องหลาน")).toBe(true);
  });

  it("acknowledgements and fillers follow the voice", () => {
    expect(topicAck("ไปตลาดมา", "female")).toBe("อ๋อ ไปตลาดเหรอคะ");
    expect(topicAck("ไปตลาดมา")).toBe("อ๋อ ไปตลาดเหรอครับ");
    expect(ackFor("ปวดหัว", null, () => 0, "female").text).not.toContain("ครับ");
    for (let i = 0; i < 10; i++) {
      expect(pickFiller(null, "good", () => i / 10, "female")).not.toContain("ครับ");
    }
  });
});
