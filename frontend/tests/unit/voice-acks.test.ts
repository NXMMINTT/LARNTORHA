import { describe, expect, it } from "vitest";

import {
  ackFor,
  CHECKS,
  FILLER_MOODS,
  FILLER_MOODS_BY,
  FILLERS,
  isSafetyLine,
  moodOf,
  nextUnused,
  noteAck,
  pickFiller,
  NUDGES,
  topicAck,
  withName,
} from "@/components/call/voice";

describe("acknowledgements while thinking (feedback 30 Nov)", () => {
  it("has 10-15 fillers grouped by mood, per voice", () => {
    for (const moods of Object.values(FILLER_MOODS_BY)) {
      const all = Object.values(moods).flat();
      expect(all.length).toBeGreaterThanOrEqual(10);
      expect(all.length).toBeLessThanOrEqual(15);
      expect(new Set(all).size).toBe(all.length);
    }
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

// Code review E6: barge-in never skips or cuts the 1669/1323 advice.
describe("isSafetyLine", () => {
  it("marks the 1669 and 1323 sentences only", () => {
    expect(isSafetyLine("อาการแบบนี้ แนะนำให้โทร 1669 ทันทีนะครับ")).toBe(true);
    expect(isSafetyLine("โทรคุยกับสายด่วนสุขภาพจิต 1323 ได้ตลอด 24 ชั่วโมงนะครับ")).toBe(true);
    expect(isSafetyLine("วันนี้กินข้าวแล้วหรือยังครับ")).toBe(false);
    expect(FILLERS.some(isSafetyLine)).toBe(false);
  });
});
describe("no acknowledgement twice in one call (4 Dec)", () => {
  it("picks only unused fillers until the pool runs out", () => {
    const said = new Set<string>();
    const pool = FILLER_MOODS_BY.male.general;
    for (let i = 0; i < pool.length; i++) noteAck(said, pickFiller(said, "general", Math.random, "male"));
    expect(said.size).toBe(pool.length);
    // all used: anything but the last one
    const last = [...said].at(-1);
    expect(pickFiller(said, "general", () => 0.99, "male")).not.toBe(last);
  });
  it("a topic acknowledgement already said becomes a filler", () => {
    const first = ackFor("วันนี้ไปตลาดมา", new Set(), Math.random, "male");
    const said = new Set([first.text]);
    expect(ackFor("วันนี้ไปตลาดมา", said, Math.random, "male").text).not.toBe(first.text);
  });
});
