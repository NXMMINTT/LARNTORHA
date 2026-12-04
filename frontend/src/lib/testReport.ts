// Shared by the test-report page and its CSV download. The CSV has numbers and levels only
// (CLAUDE.md §00.8 metrics): the colour reasons stay on the page (they can name 2Q).
import type { TestReportRow } from "./types";

export const ERROR_LABELS: Record<string, string> = {
  mic: "ไมค์ใช้ไม่ได้",
  no_speech: "ไม่ได้ยินเสียง",
  offline: "เน็ตหลุด",
  ai: "AI ตอบไม่ได้",
  ai_panel: "ขึ้นหน้าขัดข้อง",
  rate_limited: "ใช้งานถี่เกิน",
  stream_failed: "สตรีมล้ม (ใช้ทางสำรอง)",
  stt_network: "แปลงเสียง: เน็ต",
  stt_transcribe: "แปลงเสียงไม่สำเร็จ",
  tts_text_only: "ไม่มีเสียง (แสดงข้อความ)",
  barge_in: "พูดแทรก (อัตโนมัติ)",
  opening_filler: "เปิดสายช้า (พูดคำคั่น)",
  opening_fallback: "เปิดสายด้วยประโยคสำรอง",
  silence: "ผู้สูงอายุเงียบ",
};

export const errorLabel = (k: string) => ERROR_LABELS[k] ?? k;

export const seconds = (ms: number | null | undefined) =>
  ms === null || ms === undefined ? "—" : `${(ms / 1000).toFixed(1)} วิ`;

/** RFC 4180 CSV with a BOM so Excel opens Thai text correctly. */
export function toCsv(rows: TestReportRow[]): string {
  const head = [
    "started_at",
    "elder_id",
    "elder_name",
    "call_id",
    "source",
    "duration_sec",
    "turns",
    "answer_ms",
    "fillers",
    "topic_acks",
    "nudges",
    "first_ms_avg",
    "first_ms_p90",
    "full_ms_avg",
    "full_ms_max",
    "errors",
    "risk_level",
    "status",
    "unclear_pct",
    "stt_transcribe",
    "stt_webspeech",
    "ai_status",
    "cost_thb",
  ];
  const cell = (v: unknown) => {
    const s = v === null || v === undefined ? "" : String(v);
    // Neutralise spreadsheet formulas (CSV injection) and quote when needed.
    const safe = /^[=+\-@]/.test(s) ? `'${s}` : s;
    return /[",\n]/.test(safe) ? `"${safe.replace(/"/g, '""')}"` : safe;
  };
  const lines = rows.map((r) =>
    [
      r.started_at,
      r.elder_id,
      r.elder_name,
      r.call_id,
      r.source,
      r.duration_sec,
      r.turns,
      r.answer_ms,
      r.fillers,
      r.topic_acks,
      r.nudges,
      r.first_ms_avg,
      r.first_ms_p90,
      r.full_ms_avg,
      r.full_ms_max,
      Object.entries(r.errors)
        .map(([k, n]) => `${k}:${n}`)
        .join(" "),
      r.risk_level,
      r.status,
      r.unclear_pct,
      r.stt_transcribe,
      r.stt_webspeech,
      r.ai_status,
      r.cost_thb,
    ]
      .map(cell)
      .join(","),
  );
  return "﻿" + [head.join(","), ...lines].join("\r\n") + "\r\n";
}
