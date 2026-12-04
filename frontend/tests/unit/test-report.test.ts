import { describe, expect, it } from "vitest";

import { toCsv } from "@/lib/testReport";
import type { TestReportRow } from "@/lib/types";

const row: TestReportRow = {
  started_at: "2026-12-01T02:00:00+00:00",
  elder_id: "eld_tester01a",
  elder_name: "=ยายทดสอบ, 1",
  call_id: "demo_call_x",
  source: "test",
  duration_sec: 180,
  turns: 7,
  answer_ms: 600,
  fillers: 2,
  topic_acks: 1,
  nudges: 0,
  first_ms_avg: 1500,
  first_ms_p90: 2100,
  full_ms_avg: 2400,
  full_ms_max: 3900,
  errors: { mic: 1, no_speech: 2 },
  risk_level: "green",
  status: "green",
  color_reasons: ["ไม่พบสัญญาณผิดปกติในสายนี้", "2Q ผลบวก — รอ อสม. ประเมิน 9Q"],
  unclear_pct: 40,
  stt_transcribe: 6,
  stt_webspeech: null,
  ai_status: "ok",
  cost_thb: 7.44,
};

describe("toCsv", () => {
  it("says which speech-to-text heard the call", () => {
    const csv = toCsv([row]);
    expect(csv).toContain(",stt_transcribe,stt_webspeech,");
    expect(csv).toContain(",40,6,,");
  });
  it("has a BOM, a header and one line per row", () => {
    const csv = toCsv([row]);
    expect(csv.startsWith("﻿started_at,")).toBe(true);
    expect(csv.trim().split("\r\n")).toHaveLength(2);
    expect(csv).toContain("mic:1 no_speech:2");
  });
  it("has the misheard percent but never the colour reasons (they can name 2Q)", () => {
    const csv = toCsv([row]);
    expect(csv).toContain(",unclear_pct,");
    expect(csv).toContain(",green,40,");
    expect(csv).not.toContain("2Q");
  });
  it("quotes commas and neutralises formulas", () => {
    expect(toCsv([row])).toContain(`"'=ยายทดสอบ, 1"`);
  });
});
