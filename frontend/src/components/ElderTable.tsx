// Elders of the อสม., grouped by status (CLAUDE.md §7.3; design B picked 2026-12-03): one section
// per status in risk order (red → yellow → unreachable → green → pending), each a card of rows.
// ≥1024px a row is a grid (who · why · last call · medicine · follow-up); below that it stacks as a
// card with label/value pairs — no horizontal scrolling. Resolved rows fade and sit last in their group.
import { HandHelping, Mic, Pill, Smile } from "lucide-react";
import Link from "next/link";

import { formatThaiTime } from "@/lib/format";
import type { DashboardRow, ElderStatus, Mood } from "@/lib/types";

import { STATUS_META, Tag } from "./Badge";
import { ElderAvatar } from "./console/ElderAvatar";
import { STATUS_LOOK } from "./console/elderLook";
import { FocusCard } from "./console/FocusCard";
import { FollowUp } from "./FollowUp";

const GROUPS: { status: ElderStatus; hint: string }[] = [
  { status: "red", hint: "ติดต่อทันที · แนะนำโทร 1669" },
  { status: "yellow", hint: "ควรติดตามภายในวันนี้" },
  { status: "unreachable", hint: "โทรซ้ำหรือไปดูที่บ้าน" },
  { status: "green", hint: "ไม่พบสัญญาณผิดปกติในสายล่าสุด" },
  { status: "pending", hint: "ยังไม่มีสายแรก" },
];

const MOOD: Record<Mood, string> = {
  good: "อารมณ์ดี",
  neutral: "อารมณ์ปกติ",
  low: "ซึม/เหงา",
  unclear: "อารมณ์ไม่ชัดเจน",
};

const NEEDS_FOLLOWUP = new Set<ElderStatus>(["red", "yellow", "unreachable"]);

function CallCell({ r }: { r: DashboardRow }) {
  if (!r.latest_outcome) return <span className="text-[15px] text-ink-muted">ยังไม่มีสายแรก</span>;
  const [text, cls] =
    r.latest_outcome === "no_answer"
      ? ["ไม่รับสาย 2 ครั้ง", "font-semibold text-danger"]
      : r.latest_outcome === "unclear"
        ? ["ฟังไม่ชัด", "font-semibold text-yellow-800"]
        : [`คุยแล้ว ${Math.max(1, Math.round((r.latest_duration_sec ?? 0) / 60))} นาที`, "text-ink"];
  return (
    <span className="flex flex-col max-lg:items-end">
      <span className={`whitespace-nowrap text-[15px] ${cls}`}>{text}</span>
      {r.latest_call_at && (
        <span className="text-[14px] tabular-nums text-ink-muted">
          {formatThaiTime(r.latest_call_at)} น.
        </span>
      )}
    </span>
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

/** Label shown before a value only when the row is stacked (below 1024px). */
const pair =
  "max-lg:flex max-lg:items-start max-lg:justify-between max-lg:gap-4 max-lg:before:shrink-0 max-lg:before:text-sm max-lg:before:font-medium max-lg:before:text-ink-muted max-lg:before:content-[attr(data-label)]";

function Row({ r }: { r: DashboardRow }) {
  const [first, ...rest] = r.reasons;
  return (
    <li
      data-testid="elder-row"
      data-status={r.status}
      className={`grid gap-3 border-t border-slate-100 px-1 py-4 transition-colors first:border-t-0 sm:px-3 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1.6fr)_9rem_7rem_minmax(15rem,1.2fr)] lg:items-center lg:gap-5 hover:bg-slate-50/70 ${r.resolved ? "opacity-60" : ""}`}
    >
      {/* who */}
      <div className="flex min-w-0 items-start gap-3">
        <ElderAvatar name={r.name} status={r.status} className="size-11" />
        <div className="flex min-w-0 flex-col items-start gap-0.5">
          <Link
            href={`/dashboard/elders/${r.elder_id}`}
            className="text-[16px] font-bold text-ink underline-offset-4 hover:underline"
          >
            {r.name}
          </Link>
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
      {/* why */}
      <div className="flex min-w-0 flex-col gap-0.5 max-lg:pl-[52px]">
        {first && (
          <span
            className={`text-[15px] ${r.status === "red" ? "font-bold text-danger" : "font-semibold text-ink"}`}
          >
            {first}
          </span>
        )}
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
      <div className={pair} data-label="สายล่าสุด">
        <CallCell r={r} />
      </div>
      <div className={pair} data-label="ยา">
        <MedCell taken={r.med_taken} />
      </div>
      <div className="min-w-0">
        {NEEDS_FOLLOWUP.has(r.status) || r.resolved ? (
          <FollowUp r={r} urgent={r.status === "red"} />
        ) : (
          <span className="text-[15px] text-ink-muted max-lg:hidden">—</span>
        )}
      </div>
    </li>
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
    <div className="flex flex-col gap-6">
      {GROUPS.map(({ status, hint }) => {
        const list = rows.filter((r) => r.status === status);
        if (!list.length) return null;
        const m = STATUS_META[status];
        // Urgent cases use the same big gradient card as /dashboard/visit (user, 2026-12-03).
        if (status === "red")
          return (
            <FocusCard
              key={status}
              id={`g-${status}`}
              label={m.label}
              badge={`${m.label} · ${list.length} ราย · ${hint}`}
              items={list.map((r) => ({ row: r, reason: r.reasons[0] ?? "" }))}
            />
          );
        return (
          <section key={status} aria-label={m.label} id={`g-${status}`} className="scroll-mt-24">
            <h2 className="m-0 mb-2.5 flex flex-wrap items-baseline gap-x-2.5 gap-y-1 text-[17px] font-bold text-ink">
              <span
                aria-hidden
                className={`size-2.5 shrink-0 self-center rounded-full ${STATUS_LOOK[status].dot}`}
              />
              <span>{m.label}</span>
              <span className="text-[15px] font-normal text-ink-muted">
                {list.length} ราย · {hint}
              </span>
            </h2>
            <ul className="m-0 list-none border-y border-slate-200 p-0">
              {list.map((r) => (
                <Row key={r.elder_id} r={r} />
              ))}
            </ul>
          </section>
        );
      })}
    </div>
  );
}
