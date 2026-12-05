// /family/daily — "สรุปรายวัน" for the family (ลูกหลาน), opened from /family or LINE (LIFF).
// ONE elder only (user decision 2026-12-05): the family's own elder, ?elder=<id> when several
// are linked. Same look as the อสม. page /dashboard/digest: a 7-day strip with the day's colour
// under every date, the chosen day's tiles, then each call of that day. Family-safe only
// (CLAUDE.md §0, §8, §00.2): status, the family summary, "วันนี้เล่าว่า…", medicine taken or
// not — never 2Q/9Q, reasons, quotes, mood or medicine names.
import {
  ArrowRight,
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  Clock,
  MessageCircleHeart,
  Pill,
  Timer,
  type LucideIcon,
} from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { cookies } from "next/headers";

import { STATUS_META } from "@/components/Badge";
import { Mascot } from "@/components/Brand";
import { ElderAvatar } from "@/components/console/ElderAvatar";
import { FamilyShell } from "@/components/family/FamilyShell";
import { STATUS_LOOK } from "@/components/console/elderLook";
import { ApiError, getFamilyDaily } from "@/lib/api";
import { FAMILY_COOKIE } from "@/lib/constants";
import { jakarta, sarabun } from "@/lib/fonts";
import { formatThaiDate, formatThaiTime, formatThaiWeekday } from "@/lib/format";
import type { ElderStatus, FamilyDaily, FamilyDay, FamilyLevel } from "@/lib/types";

export const metadata: Metadata = { title: "สรุปรายวัน", robots: { index: false } };

const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;
type Level = FamilyLevel | "none";
const LEVEL: Record<Level, { label: string; status: ElderStatus }> = {
  red: { label: "เร่งด่วน", status: "red" },
  followup: { label: "ควรติดตาม", status: "yellow" },
  unreachable: { label: "ติดต่อไม่ได้", status: "unreachable" },
  green: { label: "ปกติ", status: "green" },
  none: { label: "ไม่มีสาย", status: "pending" },
};
const WEEK_ORDER: Level[] = ["red", "followup", "unreachable", "green", "none"];

function shift(day: string, n: number): string {
  const d = new Date(`${day}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}
/** A YYYY-MM-DD key as a Date (noon UTC keeps the same day in Asia/Bangkok). */
const asDate = (day: string) => new Date(`${day}T12:00:00Z`);
const WEEKDAY = ["อา.", "จ.", "อ.", "พ.", "พฤ.", "ศ.", "ส."];
const dayNum = new Intl.DateTimeFormat("th-TH", { day: "numeric", timeZone: "Asia/Bangkok" });
const monthShort = new Intl.DateTimeFormat("th-TH", { month: "short", timeZone: "Asia/Bangkok" });

function med(d: FamilyDay): string {
  if (d.level === "unreachable") return "—";
  if (d.med_taken === true) return "กินยาแล้ว";
  if (d.med_taken === false) return "ยังไม่ได้กินยา";
  return "ไม่ได้คุยเรื่องยา";
}
const minutes = (d: FamilyDay) =>
  d.level === "unreachable" ? "—" : `${Math.max(1, Math.round(d.duration_sec / 60))} นาที`;

export default async function FamilyDailyPage({
  searchParams,
}: {
  searchParams: Promise<{ elder?: string; date?: string }>;
}) {
  const sp = await searchParams;
  let data: FamilyDaily | null = null;
  if ((await cookies()).has(FAMILY_COOKIE)) {
    try {
      data = await getFamilyDaily(sp.elder, sp.date && DATE_RE.test(sp.date) ? sp.date : undefined);
    } catch (e) {
      if (!(e instanceof ApiError && (e.status === 401 || e.status === 422))) throw e;
    }
  }

  return (
    <div
      className={`theme-console ${jakarta.variable} ${sarabun.variable} flex min-h-screen flex-col bg-white text-ink antialiased`}
    >
      <FamilyShell nav={Boolean(data?.elder)} elderId={data?.elder?.id}>
        <main className="mx-auto flex w-full max-w-4xl flex-1 flex-col gap-6 px-4 py-6 sm:px-6 lg:py-8">
          {data?.elder ? (
            <Daily data={data} elder={data.elder} />
          ) : (
            <>
              <h1 className="m-0 text-2xl font-bold text-ink">สรุปรายวัน</h1>
              <p className="m-0 rounded-2xl bg-slate-100 p-4 text-ink-muted">
                {data
                  ? "ยังไม่มีผู้สูงอายุที่เชื่อมกับ LINE นี้"
                  : 'เปิดหน้านี้จากเมนู "ข้อมูลผู้สูงอายุ" ใน LINE หลานโทรหา'}
              </p>
            </>
          )}
        </main>
      </FamilyShell>
    </div>
  );
}

function Daily({ data, elder }: { data: FamilyDaily; elder: NonNullable<FamilyDaily["elder"]> }) {
  const { date: day, today, calls } = data;
  const e = `elder=${encodeURIComponent(elder.id)}`;
  const href = (d: string) => `/family/daily?${e}&date=${d}`;
  // the day's status = its most serious call (same rule as the 7-day strip)
  const level: Level = data.week.find((w) => w.date === day)?.level ?? "none";
  const main = calls.find((c) => c.level === level) ?? calls[0] ?? null;
  const recent = day >= shift(today, -6); // /family shows the last 7 days
  const weekCount = (l: Level) => data.week.filter((w) => w.level === l).length;

  return (
    <>
      {data.elders.length > 1 && (
        <nav aria-label="เลือกผู้สูงอายุ" className="flex flex-wrap gap-2">
          {data.elders.map((x) => {
            const on = x.id === elder.id;
            return (
              <Link
                key={x.id}
                href={`/family/daily?elder=${encodeURIComponent(x.id)}&date=${day}`}
                aria-current={on ? "page" : undefined}
                className={`inline-flex min-h-11 items-center rounded-full border px-4 text-[16px] font-semibold ${
                  on ? "border-brand-600 bg-brand-600 text-white" : "border-line bg-white text-ink"
                }`}
              >
                {x.name}
              </Link>
            );
          })}
        </nav>
      )}

      <header className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-4">
          <ElderAvatar name={elder.name} status={LEVEL[level].status} className="size-16" />
          <div className="flex flex-col gap-1">
            <h1 className="m-0 text-2xl font-bold text-ink sm:text-3xl">สรุปรายวัน</h1>
            <p className="m-0 text-[16px] text-ink-muted">
              {elder.name} · น้องหลานโทรทุก {elder.call_time} น.
            </p>
          </div>
        </div>
        <form action="/family/daily" className="flex items-center gap-2">
          <input type="hidden" name="elder" value={elder.id} />
          <label htmlFor="family-date" className="sr-only">
            เลือกวันที่
          </label>
          <span className="relative">
            <CalendarDays
              aria-hidden
              className="pointer-events-none absolute left-3 top-1/2 size-[18px] -translate-y-1/2 text-ink-muted"
            />
            <input
              id="family-date"
              type="date"
              name="date"
              defaultValue={day}
              max={today}
              className="min-h-11 rounded-xl border border-slate-200 bg-white pl-10 pr-3 text-[16px] text-ink focus:border-brand-600 focus:outline-none focus:ring-3 focus:ring-brand-600/15"
            />
          </span>
          <button
            type="submit"
            className="inline-flex min-h-11 items-center rounded-xl border border-slate-300 bg-white px-4 text-[16px] font-semibold text-ink hover:border-ink hover:bg-ink hover:text-white"
          >
            ดู
          </button>
        </form>
      </header>

      {/* ------------------------------------------------------------ 7-day strip */}
      <div className="flex flex-col gap-2">
        <nav aria-label="เลือกวัน" className="flex items-stretch gap-2">
          <Link
            href={href(shift(day, -1))}
            aria-label="วันก่อนหน้า"
            className="flex w-11 shrink-0 items-center justify-center rounded-xl text-ink-muted hover:bg-slate-100 hover:text-ink"
          >
            <ChevronLeft aria-hidden className="size-5" />
          </Link>
          <ol className="m-0 grid flex-1 list-none grid-cols-7 gap-1 p-0 sm:gap-2">
            {data.week.map((w) => {
              const on = w.date === day;
              return (
                <li key={w.date}>
                  <Link
                    href={href(w.date)}
                    aria-current={on ? "date" : undefined}
                    aria-label={`${formatThaiWeekday(asDate(w.date))} ${formatThaiDate(asDate(w.date))} ${LEVEL[w.level].label}`}
                    className={`flex flex-col items-center gap-1.5 rounded-xl px-1 pt-2 pb-2.5 transition ${on ? "bg-ink text-white" : "text-ink hover:bg-slate-100"}`}
                  >
                    <span className={`text-[13px] ${on ? "text-white/75" : "text-ink-muted"}`}>
                      {w.date === today ? "วันนี้" : WEEKDAY[asDate(w.date).getUTCDay()]}
                    </span>
                    <span className="text-[20px] font-bold leading-none tabular-nums">
                      {dayNum.format(asDate(w.date))}
                    </span>
                    <span className={`text-[12px] ${on ? "text-white/75" : "text-ink-muted"}`}>
                      {monthShort.format(asDate(w.date))}
                    </span>
                    <span
                      aria-hidden
                      className={`block h-1.5 w-full max-w-10 rounded-full ${w.level === "none" ? "bg-slate-100" : STATUS_LOOK[LEVEL[w.level].status].dot}`}
                    />
                  </Link>
                </li>
              );
            })}
          </ol>
          {day < today ? (
            <Link
              href={href(shift(day, 1))}
              aria-label="วันถัดไป"
              className="flex w-11 shrink-0 items-center justify-center rounded-xl text-ink-muted hover:bg-slate-100 hover:text-ink"
            >
              <ChevronRight aria-hidden className="size-5" />
            </Link>
          ) : (
            <span className="w-11 shrink-0" />
          )}
        </nav>
        <p className="m-0 text-center text-[14px] text-ink-muted">
          7 วันนี้:{" "}
          {WEEK_ORDER.filter((l) => weekCount(l) > 0)
            .map((l) => `${LEVEL[l].label} ${weekCount(l)} วัน`)
            .join(" · ")}
        </p>
      </div>

      {/* ------------------------------------------------------------ the day */}
      <section aria-labelledby="family-day" className="flex flex-col gap-4">
        <h2 id="family-day" className="m-0 text-[20px] font-bold text-ink">
          {formatThaiWeekday(asDate(day))} {formatThaiDate(asDate(day))}
          {day === today && <span className="font-normal text-ink-muted"> · วันนี้</span>}
        </h2>

        <div className="grid grid-cols-2 gap-px border-y border-slate-200 bg-slate-200 sm:grid-cols-4">
          <StatusTile level={level} />
          <Tile
            icon={Clock}
            label="เวลาโทร"
            value={main ? `${formatThaiTime(main.started_at)} น.` : "—"}
          />
          <Tile icon={Timer} label="คุยนาน" value={main ? minutes(main) : "—"} />
          <Tile icon={Pill} label="ยา" value={main ? med(main) : "—"} />
        </div>
      </section>

      {/* ------------------------------------------------------------ the calls */}
      <section aria-labelledby="family-calls" className="flex flex-col gap-3">
        <h2 id="family-calls" className="m-0 text-[17px] font-bold text-ink">
          {day === today ? "สายของวันนี้" : "สายของวันนั้น"}
          {calls.length > 1 && (
            <span className="font-normal text-ink-muted"> · {calls.length} สาย</span>
          )}
        </h2>
        {calls.length === 0 ? (
          <div className="flex items-center gap-5 border-y border-slate-200 py-6">
            <Mascot pose="happy" className="h-16 w-auto shrink-0" />
            <p className="m-0 text-[16px] text-ink">
              {day === today ? `วันนี้น้องหลานยังไม่ได้โทรหา${elder.name}` : `วันนั้นไม่มีสายของ${elder.name}`}
            </p>
          </div>
        ) : (
          <ol className="m-0 list-none border-y border-slate-200 p-0">
            {calls.map((c) => {
              const lv = LEVEL[c.level];
              const I = STATUS_META[lv.status].icon;
              return (
                <li
                  key={c.started_at}
                  className="flex flex-col gap-3 border-t border-slate-100 px-1 py-4 first:border-t-0 sm:px-3"
                >
                  <span className="flex flex-wrap items-center gap-2">
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[13px] font-bold ${STATUS_LOOK[lv.status].chip}`}
                    >
                      <I aria-hidden className="size-3.5" /> {lv.label}
                    </span>
                    <span className="text-[14px] text-ink-muted">
                      {formatThaiTime(c.started_at)} น.
                      {c.level !== "unreachable" && ` · คุย ${minutes(c)}`}
                      {c.acknowledged && " · รับทราบแล้ว"}
                    </span>
                  </span>
                  {c.summary && (
                    <p
                      className={`m-0 text-[18px] leading-relaxed ${c.level === "red" ? "font-semibold text-danger" : "text-ink"}`}
                    >
                      {c.summary}
                    </p>
                  )}
                  {c.good_moment && (
                    <p className="m-0 flex items-start gap-2 rounded-2xl bg-slate-50 px-4 py-3 text-[16px] text-ink">
                      <MessageCircleHeart
                        aria-hidden
                        className="mt-0.5 size-5 shrink-0 text-brand-600"
                      />
                      <span>วันนี้เล่าว่า… {c.good_moment}</span>
                    </p>
                  )}
                  {recent && (
                    <Link
                      href={`/family?${e}&day=${day}`}
                      className="inline-flex min-h-11 items-center gap-1 self-end text-[15px] font-semibold text-brand-600 hover:underline"
                    >
                      ดูสรุปสาย <ArrowRight aria-hidden className="size-4" />
                    </Link>
                  )}
                </li>
              );
            })}
          </ol>
        )}
      </section>

      <p className="m-0 text-[14px] text-ink-muted">
        สรุปสร้างโดย AI (Amazon Bedrock) ใช้ประกอบการดูแล ไม่ใช่การวินิจฉัย · สถานะ “ปกติ”
        หมายถึงไม่พบสัญญาณผิดปกติในสาย ไม่ได้ยืนยันว่าปลอดภัย · เหตุฉุกเฉินโทร 1669
      </p>
    </>
  );
}

function StatusTile({ level }: { level: Level }) {
  const { label, status } = LEVEL[level];
  const I = STATUS_META[status].icon;
  return (
    <div className="flex flex-col gap-2 bg-white px-4 py-4">
      <span className="text-[14px] text-ink-muted">สถานะวันนั้น</span>
      <span className="flex items-center gap-2">
        <span
          className={`flex size-8 items-center justify-center rounded-full text-white ${STATUS_LOOK[status].dot}`}
        >
          <I aria-hidden className="size-4" strokeWidth={2.5} />
        </span>
        <span className="text-[22px] font-extrabold leading-none text-ink">{label}</span>
      </span>
    </div>
  );
}

function Tile({ icon: I, label, value }: { icon: LucideIcon; label: string; value: string }) {
  return (
    <div className="flex flex-col gap-2 bg-white px-4 py-4">
      <span className="flex items-center gap-2 text-[14px] text-ink-muted">
        <I aria-hidden className="size-4 text-brand-600" /> {label}
      </span>
      <span className="text-[22px] font-extrabold leading-none text-ink">{value}</span>
    </div>
  );
}
