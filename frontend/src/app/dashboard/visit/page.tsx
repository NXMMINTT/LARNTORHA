// /dashboard/visit — "ควรเยี่ยมก่อน": today's cases that still need the อสม., most urgent first.
// Design D (user picked from 5 mockups, 2026-12-03): the first case is a big focus card with what
// to do, the rest are one list of queue rows (who · what · last call · note + "ติดตามแล้ว").
import { ArrowRight, CircleCheck, Clock, HandHeart, Phone, Pill, Smile } from "lucide-react";
import Link from "next/link";

import { AutoRefresh } from "@/components/AutoRefresh";
import { STATUS_META } from "@/components/Badge";
import { Mascot } from "@/components/Brand";
import { softCard } from "@/components/console/OverviewPanels";
import { FollowUp } from "@/components/FollowUp";
import { getDailyDigest, getDashboard } from "@/lib/api";
import { formatThaiTime } from "@/lib/format";
import type { DashboardRow, ElderStatus, Mood } from "@/lib/types";

export const metadata = { title: "ควรเยี่ยมก่อน" };

const pad = "px-4 sm:px-6 lg:px-10 2xl:px-14";

const MOOD: Record<Mood, string> = {
  good: "อารมณ์ดี",
  neutral: "อารมณ์ปกติ",
  low: "ดูซึม",
  unclear: "อารมณ์ไม่แน่ชัด",
};

/** Background of the focus card, by status. */
const FOCUS: Partial<Record<ElderStatus, { bg: string }>> = {
  red: { bg: "from-[#7f1d1d] via-[#b91c1c] to-[#dc2626]" },
  yellow: { bg: "from-[#78350f] via-[#a16207] to-[#ca8a04]" },
  unreachable: { bg: "from-[#451a03] via-[#78350f] to-[#a16207]" },
};

type Fact = { icon: typeof Clock; text: string; tone?: "ok" | "bad" | "family" };

function facts(row: DashboardRow): Fact[] {
  const out: Fact[] = [];
  if (row.latest_call_at) {
    const min = row.latest_duration_sec ? Math.max(1, Math.round(row.latest_duration_sec / 60)) : 0;
    out.push({
      icon: Clock,
      text: `สายล่าสุด ${formatThaiTime(row.latest_call_at)} น.${min ? ` · ${min} นาที` : ""}`,
    });
  }
  if (row.med_taken !== null)
    out.push({
      icon: Pill,
      text: row.med_taken ? "กินยาแล้ว" : "ยังไม่ได้กินยา",
      tone: row.med_taken ? "ok" : "bad",
    });
  if (row.latest_mood) out.push({ icon: Smile, text: MOOD[row.latest_mood] });
  out.push({ icon: Phone, text: row.phone_masked });
  if (row.family_requested_osm)
    out.push({ icon: HandHeart, text: "ลูกหลานขอให้ช่วยดู", tone: "family" });
  return out;
}

/** Queue row accents, by status. */
const QUEUE_LOOK: Partial<Record<ElderStatus, { stripe: string; num: string; chip: string }>> = {
  red: { stripe: "bg-danger", num: "bg-danger-bg text-danger", chip: "bg-danger-bg text-danger" },
  yellow: {
    stripe: "bg-amber-400",
    num: "bg-amber-100 text-amber-800",
    chip: "bg-amber-100 text-amber-800",
  },
  unreachable: {
    stripe: "bg-orange-400",
    num: "bg-orange-100 text-orange-800",
    chip: "bg-orange-100 text-orange-800",
  },
};

const TONE: Record<NonNullable<Fact["tone"]>, string> = {
  ok: "text-ok",
  bad: "font-semibold text-danger",
  family: "font-semibold text-brand-600",
};

export default async function VisitPage() {
  const [data, digest] = await Promise.all([getDashboard(), getDailyDigest()]);
  const byId = new Map(data.rows.map((r) => [r.elder_id, r]));
  const list = digest.visit_first
    .map((v) => ({ v, row: byId.get(v.elder_id) }))
    .filter((x): x is typeof x & { row: DashboardRow } => !!x.row && !x.row.resolved);
  const resolvedCount = data.rows.filter((r) => r.resolved).length;
  // Every urgent (red) case gets a big card; with no red case, the first one in line gets it.
  const reds = list.filter((x) => x.v.status === "red");
  const focused = reds.length ? reds : list.slice(0, 1);
  const queue = list.slice(focused.length);
  const lead = focused[0]?.v;
  const focus = lead ? (FOCUS[lead.status] ?? FOCUS.yellow) : undefined;

  return (
    <div className="flex w-full flex-col gap-6 pt-6 pb-10 lg:pt-8">
      <AutoRefresh seconds={60} />

      {/* ------------------------------------------------------------------ header */}
      <header className={`flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between ${pad}`}>
        <div>
          <h1 className="m-0 text-[28px] font-extrabold leading-tight text-ink sm:text-[32px]">
            ควรเยี่ยมก่อน
          </h1>
          <p className="m-0 mt-1.5 text-[15px] text-ink-muted">
            เริ่มจากเคสแรกก่อน แล้วไล่ตามคิวด้านล่าง · กด “ติดตามแล้ว” รายชื่อจะย้ายออกจากหน้านี้
          </p>
        </div>
        <p className="m-0 flex shrink-0 items-center gap-3 text-[15px] text-ink-muted">
          <span>
            เหลือ <strong className="text-[20px] tabular-nums text-brand-600">{list.length}</strong>{" "}
            ราย
          </span>
          <span aria-hidden>·</span>
          <span>
            ติดตามแล้ว <strong className="text-[20px] tabular-nums text-ok">{resolvedCount}</strong>{" "}
            ราย
          </span>
        </p>
      </header>

      {!lead || !focus ? (
        <div className={pad}>
          <div className="flex items-center gap-5 rounded-2xl border border-slate-200 bg-white p-6">
            <Mascot pose="happy" className="h-20 w-auto shrink-0" />
            <div>
              <p className="m-0 flex items-center gap-2 text-[18px] font-bold text-ink">
                <CircleCheck aria-hidden className="size-5 text-ok" /> ไม่มีเคสค้าง
              </p>
              <p className="m-0 mt-1 text-[15px] text-ink-muted">ทุกคนได้รับการติดตามแล้ว</p>
            </div>
          </div>
        </div>
      ) : (
        <>
          {/* ------------------------------------------------------------ focus card */}
          {/* One card for every urgent case (2026-12-03): people listed on the left, the steps once on the right. */}
          <div className={pad}>
            <section
              aria-label="เคสที่ต้องดูก่อน"
              className={`grid gap-5 rounded-3xl bg-gradient-to-br p-5 text-white sm:p-7 ${focus.bg}`}
            >
              <div className="flex min-w-0 flex-col">
                <span className="w-fit rounded-full bg-white px-3 py-1 text-[13px] font-bold text-ink">
                  {STATUS_META[lead.status].label} ·{" "}
                  {focused.length > 1 ? `${focused.length} ราย ต้องดูก่อน` : "คนแรกที่ต้องดู"}
                </span>
                <ol className="m-0 flex list-none flex-col p-0">
                  {focused.map(({ v, row }) => (
                    <li
                      key={v.elder_id}
                      className="flex flex-col gap-3 border-t border-white/20 py-5 first:border-t-0 first:pt-4 last:pb-0"
                    >
                      <h2 className="m-0 flex flex-wrap items-baseline gap-x-3 text-[28px] font-extrabold leading-tight">
                        <Link
                          href={`/dashboard/elders/${encodeURIComponent(v.elder_id)}`}
                          className="hover:underline"
                        >
                          {v.name}
                        </Link>
                        <span className="text-[16px] font-normal text-white/80">{row.age} ปี</span>
                        <span className="text-[18px] font-semibold">· {v.reason}</span>
                      </h2>
                      <ul className="m-0 flex list-none flex-wrap gap-1.5 p-0">
                        {facts(row).map(({ icon: I, text }) => (
                          <li
                            key={text}
                            className="inline-flex items-center gap-1.5 rounded-full bg-white/15 px-3 py-1 text-[13px]"
                          >
                            <I aria-hidden className="size-3.5" /> {text}
                          </li>
                        ))}
                      </ul>
                      <div className="flex flex-col gap-2 xl:flex-row xl:items-center">
                        <div className="flex shrink-0 flex-wrap gap-2">
                          {v.status === "red" && (
                            <a
                              href="tel:1669"
                              className="inline-flex min-h-11 items-center gap-2 rounded-full bg-white px-5 text-[15px] font-bold text-danger hover:bg-red-50"
                            >
                              <Phone aria-hidden className="size-4" /> โทร 1669
                            </a>
                          )}
                          <Link
                            href={`/dashboard/elders/${encodeURIComponent(v.elder_id)}`}
                            className="inline-flex min-h-11 items-center gap-1.5 rounded-full px-4 text-[15px] font-semibold text-white ring-1 ring-white/40 hover:bg-white/10"
                          >
                            ดูสรุปสาย <ArrowRight aria-hidden className="size-4" />
                          </Link>
                        </div>
                        <div className="min-w-0 flex-1 rounded-2xl bg-white/10 p-2">
                          <FollowUp r={row} />
                        </div>
                      </div>
                    </li>
                  ))}
                </ol>
              </div>
            </section>
          </div>

          {/* ------------------------------------------------------------------ queue */}
          {/* Queue as one list (2026-12-03): rows with a status stripe, facts as plain text. */}
          {queue.length > 0 && (
            <section aria-label="คิวถัดไป" className={pad}>
              <h2 className="m-0 mb-3 text-[17px] font-bold text-ink">
                คิวถัดไป <span className="font-normal text-ink-muted">· {queue.length} ราย</span>
              </h2>
              <ol className={`m-0 list-none overflow-hidden p-0 ${softCard}`}>
                {queue.map(({ v, row }, i) => {
                  const m = STATUS_META[v.status];
                  const I = m.icon;
                  const look = QUEUE_LOOK[v.status] ?? QUEUE_LOOK.yellow!;
                  const href = `/dashboard/elders/${encodeURIComponent(v.elder_id)}`;
                  return (
                    <li
                      key={v.elder_id}
                      className={`relative grid items-center gap-4 border-t border-slate-100 py-4 pr-4 pl-5 first:border-t-0 sm:pr-5 sm:pl-6 lg:grid-cols-[auto_minmax(0,1fr)_minmax(340px,440px)] lg:gap-6`}
                    >
                      <span
                        aria-hidden
                        className={`absolute inset-y-0 left-0 w-1 ${look.stripe}`}
                      />
                      <div className="flex items-start gap-4 lg:contents">
                        <span
                          className={`flex size-11 shrink-0 items-center justify-center rounded-full text-[17px] font-extrabold tabular-nums ${look.num}`}
                          aria-label={`คิวที่ ${i + focused.length + 1}`}
                        >
                          {i + focused.length + 1}
                        </span>
                        <div className="min-w-0 flex-1">
                          <p className="m-0 flex flex-wrap items-center gap-x-2 gap-y-1">
                            <Link
                              href={href}
                              className="text-[18px] font-bold text-ink hover:underline"
                            >
                              {v.name}
                            </Link>
                            <span className="text-[14px] text-ink-muted">{row.age} ปี</span>
                            <span
                              className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[12px] font-bold ${look.chip}`}
                            >
                              <I aria-hidden className="size-3" /> {m.label}
                            </span>
                          </p>
                          <p className="m-0 mt-0.5 text-[15px] font-semibold text-ink">
                            {v.reason}
                          </p>
                          <ul className="m-0 mt-1.5 flex list-none flex-wrap gap-x-4 gap-y-1 p-0">
                            {facts(row).map(({ icon: F, text, tone }) => (
                              <li
                                key={text}
                                className={`inline-flex items-center gap-1.5 text-[14px] ${tone ? TONE[tone] : "text-ink-muted"}`}
                              >
                                <F aria-hidden className="size-3.5" /> {text}
                              </li>
                            ))}
                          </ul>
                        </div>
                      </div>
                      <div className="flex flex-col gap-1.5">
                        <FollowUp r={row} />
                        <Link
                          href={href}
                          className="inline-flex w-fit items-center gap-1 text-[14px] font-semibold text-ink-muted hover:text-ink"
                        >
                          ดูสรุปสาย <ArrowRight aria-hidden className="size-4" />
                        </Link>
                      </div>
                    </li>
                  );
                })}
              </ol>
            </section>
          )}
        </>
      )}
    </div>
  );
}
