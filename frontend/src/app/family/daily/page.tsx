// /family/daily — "สรุปรายวัน" for the family (ลูกหลาน), opened from /family or LINE (LIFF).
// ONE elder only (user decision 2026-12-05): the family's own elder, ?elder=<id> when several
// are linked. Phone-first (5 Dec, after the first version looked odd in LINE): who it is, a
// week strip (month on top, a coloured dot under each day), then ONE card for the chosen day —
// date + status, time / length / medicine, the family summary — and other calls of that day. Family-safe only
// (CLAUDE.md §0, §8, §00.2): status, the family summary, "วันนี้เล่าว่า…", medicine taken or
// not — never 2Q/9Q, reasons, quotes, mood or medicine names.
import {
  ArrowRight,
  Bot,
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
const monthYear = new Intl.DateTimeFormat("th-TH", {
  month: "long",
  year: "numeric",
  timeZone: "Asia/Bangkok",
});
const monthYearShort = new Intl.DateTimeFormat("th-TH", {
  month: "short",
  year: "numeric",
  timeZone: "Asia/Bangkok",
});

/** "ธันวาคม 2569", or "พ.ย. – ธ.ค. 2569" when the week crosses a month. */
function weekLabel(first: string, last: string): string {
  if (first.slice(0, 7) === last.slice(0, 7)) return monthYear.format(asDate(last));
  return `${monthShort.format(asDate(first))} – ${monthYearShort.format(asDate(last))}`;
}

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
  // the day's status = its most serious call (same rule as the week strip)
  const level: Level = data.week.find((w) => w.date === day)?.level ?? "none";
  const main = calls.find((c) => c.level === level) ?? calls[0] ?? null;
  const others = calls.filter((c) => c !== main);
  const recent = day >= shift(today, -6); // /family shows the last 7 days
  const weekCount = (l: Level) => data.week.filter((w) => w.level === l).length;
  const look = STATUS_LOOK[LEVEL[level].status];
  const LevelIcon = STATUS_META[LEVEL[level].status].icon;
  const nextWeek = shift(day, 7) > today ? today : shift(day, 7);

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

      {/* ------------------------------------------------------------ who */}
      <div className="flex items-center gap-3">
        <ElderAvatar name={elder.name} status={LEVEL[level].status} className="size-12 shrink-0" />
        <div className="min-w-0 flex-1">
          <h1 className="m-0 text-[20px] font-bold leading-tight text-ink">
            สรุปรายวัน · {elder.name}
          </h1>
          <p className="m-0 text-[15px] text-ink-muted">น้องหลานโทรทุก {elder.call_time} น.</p>
        </div>
        {/* picking any date: laptop only, the week strip is enough on a phone */}
        <form action="/family/daily" className="hidden items-center gap-2 sm:flex">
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
              key={day}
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
      </div>

      {/* ------------------------------------------------------------ week */}
      <section aria-label="เลือกวัน" className="rounded-3xl border border-slate-200 px-2 pt-2 pb-3">
        <div className="flex items-center justify-between">
          <Link
            href={href(shift(day, -7))}
            aria-label="สัปดาห์ก่อน"
            className="flex size-11 items-center justify-center rounded-full text-ink-muted hover:bg-slate-100 hover:text-ink"
          >
            <ChevronLeft aria-hidden className="size-5" />
          </Link>
          <span className="text-[16px] font-bold text-ink">
            {weekLabel(data.week[0].date, data.week[6].date)}
          </span>
          {day < today ? (
            <Link
              href={href(nextWeek)}
              aria-label="สัปดาห์ถัดไป"
              className="flex size-11 items-center justify-center rounded-full text-ink-muted hover:bg-slate-100 hover:text-ink"
            >
              <ChevronRight aria-hidden className="size-5" />
            </Link>
          ) : (
            <span className="size-11" />
          )}
        </div>
        <ol className="m-0 grid list-none grid-cols-7 p-0">
          {data.week.map((w) => {
            const on = w.date === day;
            const isToday = w.date === today;
            return (
              <li key={w.date}>
                <Link
                  href={href(w.date)}
                  aria-current={on ? "date" : undefined}
                  aria-label={`${formatThaiWeekday(asDate(w.date))} ${formatThaiDate(asDate(w.date))} ${LEVEL[w.level].label}`}
                  className="flex flex-col items-center gap-1 py-1"
                >
                  <span
                    className={`text-[13px] ${isToday ? "font-bold text-brand-600" : "text-ink-muted"}`}
                  >
                    {isToday ? "วันนี้" : WEEKDAY[asDate(w.date).getUTCDay()]}
                  </span>
                  <span
                    className={`flex size-10 items-center justify-center rounded-full text-[17px] font-bold tabular-nums transition ${on ? "bg-ink text-white" : "text-ink hover:bg-slate-100"}`}
                  >
                    {dayNum.format(asDate(w.date))}
                  </span>
                  <span
                    aria-hidden
                    className={`size-2 rounded-full ${w.level === "none" ? "bg-slate-200" : STATUS_LOOK[LEVEL[w.level].status].dot}`}
                  />
                </Link>
              </li>
            );
          })}
        </ol>
        <p className="m-0 mt-2 text-center text-[13px] text-ink-muted">
          7 วันนี้:{" "}
          {WEEK_ORDER.filter((l) => weekCount(l) > 0)
            .map((l) => `${LEVEL[l].label} ${weekCount(l)} วัน`)
            .join(" · ")}
        </p>
      </section>

      {/* ------------------------------------------------------------ the day */}
      <article
        aria-labelledby="family-day"
        className="overflow-hidden rounded-3xl border border-slate-200"
      >
        <header className={`flex items-center justify-between gap-3 px-5 py-4 ${look.chip}`}>
          <h2 id="family-day" className="m-0 flex flex-col text-[18px] font-bold leading-snug">
            {day === today && <span className="text-[13px] font-semibold opacity-80">วันนี้</span>}
            <span>
              {formatThaiWeekday(asDate(day))} {formatThaiDate(asDate(day))}
            </span>
          </h2>
          <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-white/80 px-3 py-1 text-[15px] font-bold">
            <LevelIcon aria-hidden className="size-4" strokeWidth={2.5} /> {LEVEL[level].label}
          </span>
        </header>

        {main === null ? (
          <div className="flex items-center gap-4 px-5 py-6">
            <Mascot pose="happy" className="h-16 w-auto shrink-0" />
            <p className="m-0 text-[16px] text-ink">
              {day === today ? `วันนี้น้องหลานยังไม่ได้โทรหา${elder.name}` : `วันนั้นไม่มีสายของ${elder.name}`}
            </p>
          </div>
        ) : (
          <div className="flex flex-col gap-4 px-5 py-5">
            <dl className="m-0 grid grid-cols-3 gap-2">
              <Fact icon={Clock} label="เวลาโทร" value={`${formatThaiTime(main.started_at)} น.`} />
              <Fact icon={Timer} label="คุยนาน" value={minutes(main)} />
              <Fact icon={Pill} label="ยา" value={med(main)} />
            </dl>
            {main.summary && (
              <p
                className={`m-0 text-[18px] leading-relaxed ${main.level === "red" ? "font-semibold text-danger" : "text-ink"}`}
              >
                {main.summary}
              </p>
            )}
            <p className="m-0 flex items-start gap-1.5 text-[13px] text-ink-muted">
              <Bot aria-hidden className="mt-0.5 size-4 shrink-0" />
              <span>
                สรุปโดย AI · ไม่ใช่การวินิจฉัย
                {main.level === "green" && " · “ปกติ” คือไม่พบสัญญาณผิดปกติในสาย ไม่ได้แปลว่าปลอดภัย"}
              </span>
            </p>
            {main.good_moment && (
              <p className="m-0 flex items-start gap-2 rounded-2xl bg-slate-50 px-4 py-3 text-[16px] text-ink">
                <MessageCircleHeart aria-hidden className="mt-0.5 size-5 shrink-0 text-brand-600" />
                <span>วันนี้เล่าว่า… {main.good_moment}</span>
              </p>
            )}
            {main.acknowledged && <p className="m-0 text-[14px] text-ink-muted">รับทราบแล้ว</p>}
            {others.length > 0 && (
              <div className="flex flex-col gap-2 border-t border-slate-100 pt-4">
                <h3 className="m-0 text-[15px] font-bold text-ink">สายอื่นของวันนั้น</h3>
                <ul className="m-0 flex list-none flex-col gap-3 p-0">
                  {others.map((c) => {
                    const I = STATUS_META[LEVEL[c.level].status].icon;
                    return (
                      <li key={c.started_at} className="flex flex-col gap-1">
                        <span className="flex flex-wrap items-center gap-2 text-[14px] text-ink-muted">
                          <span
                            className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[12px] font-bold ${STATUS_LOOK[LEVEL[c.level].status].chip}`}
                          >
                            <I aria-hidden className="size-3" /> {LEVEL[c.level].label}
                          </span>
                          {formatThaiTime(c.started_at)} น.
                          {c.level !== "unreachable" && ` · คุย ${minutes(c)}`}
                        </span>
                        {c.summary && <p className="m-0 text-[16px] text-ink">{c.summary}</p>}
                      </li>
                    );
                  })}
                </ul>
              </div>
            )}
            {recent && (
              <Link
                href={`/family?${e}&day=${day}`}
                className="inline-flex min-h-11 items-center gap-1 self-end text-[15px] font-semibold text-brand-600 hover:underline"
              >
                ดูในหน้าภาพรวม <ArrowRight aria-hidden className="size-4" />
              </Link>
            )}
          </div>
        )}
      </article>
    </>
  );
}

function Fact({ icon: I, label, value }: { icon: LucideIcon; label: string; value: string }) {
  return (
    <div className="rounded-2xl bg-slate-50 px-3 py-2.5">
      <dt className="flex items-center gap-1.5 text-[13px] text-ink-muted">
        <I aria-hidden className="size-4 text-brand-600" /> {label}
      </dt>
      <dd className="m-0 mt-0.5 text-[16px] font-bold leading-snug text-ink sm:text-[17px]">
        {value}
      </dd>
    </div>
  );
}
