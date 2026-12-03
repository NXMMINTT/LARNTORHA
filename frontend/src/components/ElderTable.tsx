// Elder table of the อสม. overview (CLAUDE.md §7.3). ≥1280px: table; below that (phones, and
// laptops where the sidebar leaves too little room) each row becomes a card of label/value pairs —
// no horizontal scrolling.
// Redesign 2026-12-03: light rows (no full-row colour blocks) — a thin status stripe on the left,
// a status column, quiet cells; only urgent rows keep a faint red tint. Resolved rows fade.
import { HandHelping, Mic, Pill, Smile } from "lucide-react";
import Link from "next/link";

import { formatThaiTime } from "@/lib/format";
import type { DashboardRow, ElderStatus, Mood } from "@/lib/types";

import { Badge, Tag } from "./Badge";
import { FollowUp } from "./FollowUp";

const LOOK: Record<ElderStatus, { stripe: string; avatar: string; row: string }> = {
  red: {
    stripe:
      "xl:[&>td:first-child]:shadow-[inset_4px_0_0_var(--color-danger)] max-xl:shadow-[inset_4px_0_0_var(--color-danger)]",
    avatar: "bg-danger-bg text-danger",
    row: "bg-red-50/40",
  },
  yellow: {
    stripe:
      "xl:[&>td:first-child]:shadow-[inset_4px_0_0_#fbbf24] max-xl:shadow-[inset_4px_0_0_#fbbf24]",
    avatar: "bg-amber-100 text-amber-800",
    row: "",
  },
  unreachable: {
    stripe:
      "xl:[&>td:first-child]:shadow-[inset_4px_0_0_#fb923c] max-xl:shadow-[inset_4px_0_0_#fb923c]",
    avatar: "bg-orange-100 text-orange-800",
    row: "",
  },
  green: { stripe: "", avatar: "bg-ok-bg text-ok", row: "" },
  pending: { stripe: "", avatar: "bg-slate-100 text-ink-muted", row: "" },
};

const MOOD: Record<Mood, string> = {
  good: "อารมณ์ดี",
  neutral: "อารมณ์ปกติ",
  low: "ซึม/เหงา",
  unclear: "อารมณ์ไม่ชัดเจน",
};

/** "ยายสมศรี" → "ส": the first letter after the kinship word. */
function initial(name: string): string {
  const rest = name.replace(/^(คุณ|ยาย|ตา|ป้า|ลุง|แม่|พ่อ)/, "");
  return (rest || name).replace(/^[ะ-๎]+/, "").charAt(0) || name.charAt(0);
}

const td =
  "px-4 py-4 align-middle max-xl:flex max-xl:items-start max-xl:justify-between max-xl:gap-4 max-xl:px-0 max-xl:py-1.5 max-xl:text-right max-xl:before:shrink-0 max-xl:before:text-left max-xl:before:text-sm max-xl:before:font-medium max-xl:before:text-ink-muted max-xl:before:content-[attr(data-label)]";

function CallCell({ r }: { r: DashboardRow }) {
  if (!r.latest_outcome) return <span className="text-[15px] text-ink-muted">ยังไม่มีสายแรก</span>;
  const [text, cls] =
    r.latest_outcome === "no_answer"
      ? ["ไม่รับสาย 2 ครั้ง", "font-semibold text-danger"]
      : r.latest_outcome === "unclear"
        ? ["ฟังไม่ชัด", "font-semibold text-yellow-800"]
        : [`คุยแล้ว ${Math.max(1, Math.round((r.latest_duration_sec ?? 0) / 60))} นาที`, "text-ink"];
  return (
    <div className="flex flex-col max-xl:items-end">
      <span className={`whitespace-nowrap text-[15px] ${cls}`}>{text}</span>
      {r.latest_call_at && (
        <span className="text-[14px] tabular-nums text-ink-muted">
          {formatThaiTime(r.latest_call_at)} น.
        </span>
      )}
    </div>
  );
}

function MedCell({ taken }: { taken: boolean | null }) {
  const [text, cls] =
    taken === true
      ? ["กินแล้ว", "text-ok"]
      : taken === false
        ? ["ยังไม่กิน", "font-semibold text-danger"]
        : ["ไม่ทราบ", "text-ink-muted"];
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap text-[15px] ${cls}`}>
      <Pill aria-hidden className="size-4" /> {text}
    </span>
  );
}

function AiCell({ r }: { r: DashboardRow }) {
  const [first, ...rest] = r.reasons;
  return (
    <div className="flex flex-col gap-0.5 max-xl:items-end max-xl:text-right">
      {first && <span className="text-[15px] font-medium text-ink">{first}</span>}
      {rest.map((x) => (
        <span key={x} className="text-[14px] text-ink-muted">
          {x}
        </span>
      ))}
      {r.latest_mood && (
        <span className="inline-flex items-center gap-1 text-[14px] text-ink-muted">
          <Smile aria-hidden className="size-3.5" /> {MOOD[r.latest_mood]}
        </span>
      )}
    </div>
  );
}

export function ElderTable({ rows }: { rows: DashboardRow[] }) {
  if (rows.length === 0) {
    return (
      <p className="m-0 rounded-2xl border border-slate-200 bg-white p-6 text-center text-ink-muted">
        ไม่พบรายชื่อที่ตรงกับตัวกรอง
      </p>
    );
  }
  return (
    <table className="w-full border-separate border-spacing-0 overflow-hidden rounded-2xl border border-slate-200/80 bg-white text-left shadow-[0_1px_3px_rgba(15,23,42,0.05)] max-xl:block max-xl:overflow-visible max-xl:rounded-none max-xl:border-0 max-xl:bg-transparent max-xl:shadow-none">
      <caption className="sr-only">ผู้สูงอายุในความดูแล เรียงตามความเสี่ยง</caption>
      <thead className="text-[13px] text-ink-muted max-xl:hidden">
        <tr>
          {["ผู้สูงอายุ", "สถานะ", "สายล่าสุด", "ยา", "เหตุผล / สรุปจาก AI", "การติดตาม"].map((h) => (
            <th
              key={h}
              scope="col"
              className="border-b border-slate-200 bg-slate-50/70 px-4 py-3 font-semibold first:pl-6"
            >
              {h}
            </th>
          ))}
        </tr>
      </thead>
      <tbody className="max-xl:block max-xl:space-y-3">
        {rows.map((r) => {
          const look = LOOK[r.status];
          return (
            <tr
              key={r.elder_id}
              data-testid="elder-row"
              data-status={r.status}
              className={`[&>td]:border-b [&>td]:border-slate-100 last:[&>td]:border-b-0 max-xl:block max-xl:overflow-hidden max-xl:rounded-2xl max-xl:border max-xl:border-slate-200/80 max-xl:bg-white max-xl:p-4 max-xl:pl-5 max-xl:[&>td]:border-0 ${look.stripe} ${look.row} ${r.resolved ? "opacity-60" : ""}`}
            >
              <td
                className={`${td} pl-6 max-xl:block max-xl:pb-2 max-xl:text-left max-xl:before:content-none`}
                data-label="ผู้สูงอายุ"
              >
                <div className="flex items-start gap-3 text-left">
                  <span
                    aria-hidden
                    className={`flex size-10 shrink-0 items-center justify-center rounded-full text-[16px] font-bold ${look.avatar}`}
                  >
                    {initial(r.name)}
                  </span>
                  <div className="flex min-w-0 flex-col items-start gap-0.5">
                    <span className="flex flex-wrap items-center gap-2">
                      <Link
                        href={`/dashboard/elders/${r.elder_id}`}
                        className="text-[16px] font-bold text-ink underline-offset-4 hover:underline"
                      >
                        {r.name}
                      </Link>
                      <span className="xl:hidden">
                        <Badge status={r.status} />
                      </span>
                    </span>
                    <span className="text-[14px] tabular-nums text-ink-muted">
                      {r.age} ปี · {r.phone_masked}
                    </span>
                    {(r.family_requested_osm || !r.voice_confirmed) && (
                      <span className="flex flex-wrap gap-1.5 pt-1">
                        {r.family_requested_osm && (
                          <Tag tone="brand" icon={HandHelping}>
                            ลูกหลานขอให้ช่วยดู
                          </Tag>
                        )}
                        {!r.voice_confirmed && (
                          <Tag tone="warn" icon={Mic}>
                            รอยืนยันความยินยอมด้วยเสียง
                          </Tag>
                        )}
                      </span>
                    )}
                  </div>
                </div>
              </td>
              <td className={`${td} max-xl:hidden`} data-label="สถานะ">
                <Badge status={r.status} />
              </td>
              <td className={td} data-label="สายล่าสุด">
                <CallCell r={r} />
              </td>
              <td className={td} data-label="ยา">
                <MedCell taken={r.med_taken} />
              </td>
              <td className={`${td} xl:max-w-80`} data-label="เหตุผล">
                <AiCell r={r} />
              </td>
              <td className={`${td} max-xl:pt-3`} data-label="การติดตาม">
                <FollowUp r={r} />
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
