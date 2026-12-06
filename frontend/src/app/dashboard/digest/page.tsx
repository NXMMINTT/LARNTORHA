// /dashboard/digest — "สรุปรายวัน" (CLAUDE.md §7.3.2) for any past day, from /v1/osm/daily-digest?date=.
// Redesign 2026-12-03 (same look as /dashboard/elders): a 7-day strip where every day shows a small
// status bar (so the bad days stand out), the number row of that day with one stacked bar, then the
// people to visit first with their picture, status and reason.
import {
  ArrowRight,
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  CircleCheck,
  Phone,
} from "lucide-react";
import Link from "next/link";

import { STATUS_META } from "@/components/Badge";
import { Mascot } from "@/components/Brand";
import { ElderAvatar } from "@/components/console/ElderAvatar";
import { STATUS_LOOK } from "@/components/console/elderLook";
import { PageHeader, pageWrap } from "@/components/console/PageHeader";
import { getDailyDigest } from "@/lib/api";
import { bangkokDateKey, formatThaiDate, formatThaiWeekday } from "@/lib/format";
import type { DailyDigest, ElderStatus } from "@/lib/types";

export const metadata = { title: "สรุปรายวัน" };

const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;
type Called = Exclude<ElderStatus, "pending">;
const ORDER: Called[] = ["red", "yellow", "unreachable", "green"];

/** Number colour per status (same as the elders page). */
const NUM: Record<Called, string> = {
  red: "text-danger",
  yellow: "text-amber-600",
  unreachable: "text-orange-600",
  green: "text-ok",
};

/** YYYY-MM-DD ± n days (calendar arithmetic, no time zone involved). */
function shift(day: string, n: number): string {
  const d = new Date(`${day}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

/** A YYYY-MM-DD key shown as a Thai date (noon UTC keeps the same day in Asia/Bangkok). */
const asDate = (day: string) => new Date(`${day}T12:00:00Z`);
/** Short Thai weekday ("พฤ."), fixed so the 7-day strip fits a phone. */
const WEEKDAY = ["อา.", "จ.", "อ.", "พ.", "พฤ.", "ศ.", "ส."];
const weekdayShort = { format: (d: Date) => WEEKDAY[d.getUTCDay()] };
const dayNum = new Intl.DateTimeFormat("th-TH", { day: "numeric", timeZone: "Asia/Bangkok" });
const monthShort = new Intl.DateTimeFormat("th-TH", { month: "short", timeZone: "Asia/Bangkok" });

/** Thin stacked bar of the day's statuses; grey when nobody was called. */
function DayBar({ d }: { d: DailyDigest | null }) {
  const total = d ? ORDER.reduce((a, s) => a + d.counts[s], 0) : 0;
  if (!d || total === 0)
    return <span aria-hidden className="block h-1.5 w-full rounded-full bg-slate-100" />;
  return (
    <span aria-hidden className="flex h-1.5 w-full gap-px overflow-hidden rounded-full">
      {ORDER.map((s) =>
        d.counts[s] ? (
          <span key={s} className={STATUS_LOOK[s].dot} style={{ flexGrow: d.counts[s] }} />
        ) : null,
      )}
    </span>
  );
}

export default async function DigestPage({
  searchParams,
}: {
  searchParams: Promise<{ date?: string }>;
}) {
  const sp = await searchParams;
  const today = bangkokDateKey(new Date());
  const wanted = sp.date && DATE_RE.test(sp.date) && sp.date <= today ? sp.date : today;
  // The strip shows 7 days around the chosen one and never goes past today.
  const end = shift(wanted, 3) > today ? today : shift(wanted, 3);
  const week = Array.from({ length: 7 }, (_, i) => shift(end, i - 6));
  const [digest, ...weekDigests] = await Promise.all([
    getDailyDigest(wanted),
    ...week.map((d) => getDailyDigest(d).catch(() => null)),
  ]);
  const byDay = new Map(week.map((d, i) => [d, weekDigests[i]]));
  const day = digest.date || wanted;
  const called = ORDER.reduce((a, s) => a + digest.counts[s], 0);
  const pct = (n: number) => (called ? Math.round((n / called) * 100) : 0);

  return (
    <div className={pageWrap}>
      <PageHeader
        title="สรุปรายวัน"
        sub="ย้อนดูผลการโทรของแต่ละวัน · แถบสีใต้วันที่บอกว่าวันนั้นมีเคสอะไรบ้าง"
        aside={
          <form action="/dashboard/digest" className="flex items-center gap-2">
            <label htmlFor="digest-date" className="sr-only">
              เลือกวันที่
            </label>
            <span className="relative">
              <CalendarDays
                aria-hidden
                className="pointer-events-none absolute left-3 top-1/2 size-[18px] -translate-y-1/2 text-ink-muted"
              />
              <input
                id="digest-date"
                type="date"
                name="date"
                defaultValue={day}
                max={today}
                className="min-h-11 rounded-xl border border-slate-200 bg-white pl-10 pr-3 text-[15px] text-ink focus:border-brand-600 focus:outline-none focus:ring-3 focus:ring-brand-600/15"
              />
            </span>
            <button
              type="submit"
              className="inline-flex min-h-11 items-center rounded-xl border border-slate-300 bg-white px-4 text-[15px] font-semibold text-ink hover:border-ink hover:bg-ink hover:text-white"
            >
              ดู
            </button>
          </form>
        }
      />

      {/* ------------------------------------------------------------ 7-day strip */}
      <nav aria-label="เลือกวัน" className="flex items-stretch gap-2">
        <Link
          href={`/dashboard/digest?date=${shift(day, -1)}`}
          aria-label="วันก่อนหน้า"
          className="flex w-11 shrink-0 items-center justify-center rounded-xl text-ink-muted hover:bg-slate-100 hover:text-ink"
        >
          <ChevronLeft aria-hidden className="size-5" />
        </Link>
        <ol className="m-0 grid flex-1 list-none grid-cols-7 gap-1 p-0 sm:gap-2">
          {week.map((d) => {
            const on = d === day;
            return (
              <li key={d}>
                <Link
                  href={`/dashboard/digest?date=${d}`}
                  aria-current={on ? "date" : undefined}
                  aria-label={`${formatThaiWeekday(asDate(d))} ${formatThaiDate(asDate(d))}`}
                  className={`flex flex-col items-center gap-1.5 rounded-xl px-1 pt-2 pb-2.5 transition ${on ? "bg-ink text-white" : "text-ink hover:bg-slate-100"}`}
                >
                  <span className={`text-[13px] ${on ? "text-white/75" : "text-ink-muted"}`}>
                    {d === today ? "วันนี้" : weekdayShort.format(asDate(d))}
                  </span>
                  <span className="text-[20px] font-bold leading-none tabular-nums">
                    {dayNum.format(asDate(d))}
                  </span>
                  <span className={`text-[12px] ${on ? "text-white/75" : "text-ink-muted"}`}>
                    {monthShort.format(asDate(d))}
                  </span>
                  <span className="w-full max-w-12 px-1">
                    <DayBar d={byDay.get(d) ?? null} />
                  </span>
                </Link>
              </li>
            );
          })}
        </ol>
        {day < today ? (
          <Link
            href={`/dashboard/digest?date=${shift(day, 1)}`}
            aria-label="วันถัดไป"
            className="flex w-11 shrink-0 items-center justify-center rounded-xl text-ink-muted hover:bg-slate-100 hover:text-ink"
          >
            <ChevronRight aria-hidden className="size-5" />
          </Link>
        ) : (
          <span className="w-11 shrink-0" />
        )}
      </nav>

      {/* ------------------------------------------------------------ the day */}
      <section aria-labelledby="digest-day" className="flex flex-col gap-4">
        <h2 id="digest-day" className="m-0 text-[20px] font-bold text-ink">
          {formatThaiWeekday(asDate(day))} {formatThaiDate(asDate(day))}
          {day === today && <span className="font-normal text-ink-muted"> · วันนี้</span>}
        </h2>

        <div className="grid grid-cols-2 gap-px border-y border-slate-200 bg-slate-200 sm:grid-cols-5">
          <div className="flex flex-col gap-2 bg-white px-4 py-4 max-sm:col-span-2">
            <span className="flex items-center gap-2 text-[14px] text-ink-muted">
              <span className="flex size-6 items-center justify-center rounded-full bg-ink text-white">
                <Phone aria-hidden className="size-3.5" strokeWidth={2.5} />
              </span>
              คุยแล้ว (คน)
            </span>
            <span className="text-[30px] font-extrabold leading-none tabular-nums text-ink">
              {digest.total_calls}
            </span>
          </div>
          {ORDER.map((s) => {
            const I = STATUS_META[s].icon;
            return (
              <div key={s} className="flex flex-col gap-2 bg-white px-4 py-4">
                <span className="flex items-center gap-2 text-[14px] text-ink-muted">
                  <span
                    className={`flex size-6 items-center justify-center rounded-full text-white ${STATUS_LOOK[s].dot}`}
                  >
                    <I aria-hidden className="size-3.5" strokeWidth={2.5} />
                  </span>
                  {STATUS_META[s].label}
                </span>
                <span className="flex items-baseline gap-2">
                  <span
                    className={`text-[30px] font-extrabold leading-none tabular-nums ${digest.counts[s] ? NUM[s] : "text-slate-300"}`}
                  >
                    {digest.counts[s]}
                  </span>
                  {called > 0 && (
                    <span className="text-[13px] tabular-nums text-ink-muted">
                      {pct(digest.counts[s])}%
                    </span>
                  )}
                </span>
              </div>
            );
          })}
        </div>

        {called > 0 && (
          <div
            role="img"
            aria-label={ORDER.map((s) => `${STATUS_META[s].label} ${digest.counts[s]}`).join(", ")}
            className="flex h-2.5 w-full gap-0.5 overflow-hidden rounded-full bg-slate-100"
          >
            {ORDER.map((s) =>
              digest.counts[s] ? (
                <span
                  key={s}
                  className={STATUS_LOOK[s].dot}
                  style={{ flexGrow: digest.counts[s] }}
                />
              ) : null,
            )}
          </div>
        )}
      </section>

      {/* ------------------------------------------------------------ visit first */}
      <section aria-labelledby="digest-visit" className="flex flex-col gap-3">
        <h2 id="digest-visit" className="m-0 text-[17px] font-bold text-ink">
          {day === today ? "ควรเยี่ยมก่อน" : "เคสของวันนั้น"}{" "}
          <span className="font-normal text-ink-muted">
            · {digest.visit_first.length} ราย เรียงตามความเสี่ยง
          </span>
        </h2>
        {digest.visit_first.length === 0 ? (
          <div className="flex items-center gap-5 border-y border-slate-200 py-6">
            <Mascot pose="happy" className="h-16 w-auto shrink-0" />
            <p className="m-0 flex items-center gap-2 text-[16px] text-ink">
              <CircleCheck aria-hidden className="size-5 shrink-0 text-ok" />
              {digest.total_calls === 0
                ? "ไม่มีการโทรในวันนี้"
                : day === today
                  ? "ไม่มีเคสที่ต้องเยี่ยมก่อน"
                  : "วันนั้นไม่มีเคสที่ต้องติดตาม"}
            </p>
          </div>
        ) : (
          <ol className="m-0 list-none border-y border-slate-200 p-0">
            {digest.visit_first.map((v) => {
              const m = STATUS_META[v.status];
              const I = m.icon;
              return (
                <li key={v.elder_id} className="border-t border-slate-100 first:border-t-0">
                  <Link
                    href={`/dashboard/elders/${encodeURIComponent(v.elder_id)}`}
                    className="group flex items-center gap-4 px-1 py-3.5 transition hover:bg-slate-50 sm:px-3"
                  >
                    <ElderAvatar name={v.name} status={v.status} className="size-12" />
                    <span className="min-w-0 flex-1">
                      <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
                        <span className="text-[17px] font-bold text-ink group-hover:underline">
                          {v.name}
                        </span>
                        <span
                          className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[12px] font-bold ${STATUS_LOOK[v.status].chip}`}
                        >
                          <I aria-hidden className="size-3" /> {m.label}
                        </span>
                      </span>
                      <span
                        className={`mt-0.5 block text-[15px] ${v.status === "red" ? "font-semibold text-danger" : "text-ink"}`}
                      >
                        {v.reason}
                      </span>
                    </span>
                    <span className="hidden shrink-0 items-center gap-1 text-[14px] font-semibold text-ink-muted group-hover:text-ink sm:inline-flex">
                      ดูสรุปสาย <ArrowRight aria-hidden className="size-4" />
                    </span>
                    <ArrowRight aria-hidden className="size-4 shrink-0 text-ink-muted sm:hidden" />
                  </Link>
                </li>
              );
            })}
          </ol>
        )}
      </section>

      <p className="m-0 text-[14px] text-ink-muted">
        สถานะ “ปกติ” หมายถึงไม่พบสัญญาณผิดปกติในสาย ไม่ได้ยืนยันว่าปลอดภัย · ข้อมูลจากระบบหลานโทรหาเท่านั้น
        ไม่ใช่การวินิจฉัย
      </p>
    </div>
  );
}
