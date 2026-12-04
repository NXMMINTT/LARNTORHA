import { describe, expect, it } from "vitest";

import {
  CHECKS,
  fillerFor,
  FILLERS,
  FILLERS_BY,
  type FillerState,
  isSafetyLine,
  MAX_FILLERS,
  newFillerState,
  nextUnused,
  noteFiller,
  NUDGES,
  SLOW_MS,
  withName,
} from "@/components/call/voice";

/** One call as CallScreen runs it: every turn asks fillerFor, and when the reply is slower than
 * SLOW_MS the line is played; noteFiller records it. Returns what was played per turn. */
function simulate(elderLines: string[], slowMs: number[], state: FillerState = newFillerState()) {
  return elderLines.map((said, i) => {
    const line = fillerFor(state, said, "male", () => 0);
    const played = line && slowMs[i] > SLOW_MS ? line : null;
    noteFiller(state, played);
    return played;
  });
}

const CHAT = [
  "สบายดีจ้ะ",
  "ไปตลาดมา",
  "ซื้อปลามาทำต้ม",
  "หลานโทรมาเมื่อวาน",
  "ดูละครอยู่",
  "รดน้ำผักแล้ว",
  "ไปวัดพรุ่งนี้",
  "แมวนอนอยู่",
  "ฝนตกนิดหน่อย",
  "แค่นี้ก่อนนะ",
];

describe("fillers while น้องหลาน thinks (5 Dec, มายมิ้น)", () => {
  it("only 3 short neutral lines per voice, no 'นึกแป๊บนึง', no mood or topic lines", () => {
    expect(FILLERS_BY.male).toEqual(["อืม…", "อ๋อ ครับ", "อืม ครับ"]);
    expect(FILLERS_BY.female).toEqual(["อืม…", "อ๋อ ค่ะ", "อืม ค่ะ"]);
    expect(FILLERS.some((f) => /นึกแป๊บ|ดีจัง|เป็นห่วง|เหรอ/.test(f))).toBe(false);
  });
  it("plays only when the first sentence is later than 1.2 s", () => {
    expect(SLOW_MS).toBe(1200);
    expect(simulate(["ไปตลาดมา"], [900])).toEqual([null]);
    expect(simulate(["ไปตลาดมา"], [1500])[0]).not.toBeNull();
  });
  it("a 10-turn call where every reply is slow: at most 3 fillers, never in two turns in a row", () => {
    const played = simulate(CHAT, CHAT.map(() => 3000));
    const turns = played.map((p, i) => (p ? i : -1)).filter((i) => i >= 0);
    expect(turns.length).toBeLessThanOrEqual(MAX_FILLERS);
    expect(turns.length).toBe(3); // and it does use them when the replies are that slow
    for (let k = 1; k < turns.length; k++) expect(turns[k] - turns[k - 1]).toBeGreaterThan(1);
    // the same line not twice in a row
    const lines = played.filter(Boolean);
    for (let k = 1; k < lines.length; k++) expect(lines[k]).not.toBe(lines[k - 1]);
  });
  it("a turn without a filler (fast reply) frees the next one", () => {
    expect(simulate(["ไปตลาดมา", "ซื้อปลา", "ทำต้ม"], [3000, 500, 3000]).map(Boolean)).toEqual([
      true,
      false,
      true,
    ]);
  });
  it("none after a danger or sad line, whatever the wait", () => {
    for (const said of [
      "เจ็บหน้าอกมาก",
      "หายใจไม่ค่อยออก",
      "ล้มในห้องน้ำ",
      "อยู่คนเดียว เหงาเหมือนกัน",
      "คิดถึงลูก",
      "ไม่อยากอยู่แล้ว",
      "บ่สบายเลย",
    ]) {
      expect(fillerFor(newFillerState(), said), said).toBeNull();
    }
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
describe("fillers are never safety lines", () => {
  it("barge-in may cut a filler", () => {
    expect(FILLERS.some(isSafetyLine)).toBe(false);
  });
});
