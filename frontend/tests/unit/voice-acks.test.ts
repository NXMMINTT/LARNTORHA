import { describe, expect, it } from "vitest";

import {
  CHECKS,
  isSafetyLine,
  LINES,
  LONG_WAIT_MS,
  nextUnused,
  NUDGES,
  withName,
} from "@/components/call/voice";
import * as voice from "@/components/call/voice";

describe("no filler while น้องหลาน thinks (5 Dec, มายมิ้น)", () => {
  it("has no filler lines at all", () => {
    for (const name of ["FILLERS", "FILLERS_BY", "fillerFor", "ackFor", "pickFiller", "TOPIC_LINES"]) {
      expect(name in voice, name).toBe(false);
    }
  });
  it("only after 5 s without a first sentence, the existing sorry line (both voices)", () => {
    expect(LONG_WAIT_MS).toBe(5000);
    expect(LINES.male.sorry).toBe("ขอโทษครับ มีปัญหานิดหน่อย");
    expect(LINES.female.sorry).toBe("ขอโทษค่ะ มีปัญหานิดหน่อย");
    expect(isSafetyLine(LINES.male.sorry)).toBe(false);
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
  });
});
