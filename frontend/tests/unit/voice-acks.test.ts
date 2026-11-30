import { describe, expect, it } from "vitest";

import {
  ackFor,
  CHECKS,
  FILLER_MOODS,
  FILLERS,
  moodOf,
  nextUnused,
  NUDGES,
  topicAck,
  withName,
} from "@/components/call/voice";

describe("acknowledgements while thinking (feedback 30 Nov)", () => {
  it("has 10-15 fillers grouped by mood", () => {
    expect(FILLERS.length).toBeGreaterThanOrEqual(10);
    expect(FILLERS.length).toBeLessThanOrEqual(15);
    expect(new Set(FILLERS).size).toBe(FILLERS.length);
  });
  it("answers the topic the elder just told", () => {
    expect(topicAck("วันนี้ไปตลาดมาจ้ะ ซื้อปลา")).toBe("อ๋อ ไปตลาดเหรอครับ");
    expect(topicAck("รดน้ำผักบุ้งอยู่")).toBe("อ๋อ เรื่องสวนเหรอครับ");
    expect(topicAck("วันนี้ไม่ได้ไปตลาด")).toBeNull(); // negated
    expect(topicAck("ปวดหัวมากเลย ไปตลาดไม่ไหว")).toBeNull(); // worry wins over topic
  });
  it("uses the mood when there is no topic", () => {
    expect(moodOf("ปวดหลังมาก")).toBe("bad");
    expect(moodOf("สนุกมากเลย")).toBe("good");
    const sad = ackFor("เหนื่อยมาก นอนไม่หลับ", null, () => 0);
    expect(sad.kind).toBe("filler");
    expect(FILLER_MOODS.bad).toContain(sad.text);
  });
  it("never says the same line twice in a row", () => {
    const first = ackFor("ไปตลาดมา", null);
    const second = ackFor("ไปตลาดอีกแล้ว", first.text);
    expect(second.text).not.toBe(first.text);
  });
});

describe("when the elder goes quiet", () => {
  it("uses the family's form of address and no line twice in a call", () => {
    const used = new Set<string>();
    const lines = NUDGES.map(() => withName(nextUnused(NUDGES, used), "แม่ใหญ่"));
    expect(new Set(lines).size).toBe(NUDGES.length);
    expect(lines.every((l) => l.includes("แม่ใหญ่") && !l.includes("{n}"))).toBe(true);
    expect(withName(CHECKS[0], "ยายสมศรี")).toBe("ยายสมศรียังได้ยินผมอยู่ไหมครับ");
  });
});
