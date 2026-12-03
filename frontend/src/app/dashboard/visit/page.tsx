// /dashboard/visit — "ควรเยี่ยมก่อน": today's cases that still need the อสม., most urgent first.
// Design D (user picked from 5 mockups, 2026-12-03): the first case is a big focus card with what
// to do, the rest are one list of queue rows (who · what · last call · note + "ติดตามแล้ว").
import { ArrowRight, CircleCheck } from "lucide-react";
import Link from "next/link";

import { AutoRefresh } from "@/components/AutoRefresh";
import { STATUS_META } from "@/components/Badge";
import { Mascot } from "@/components/Brand";
import { STATUS_LOOK } from "@/components/console/elderLook";
import { FACT_TONE, FocusCard, facts } from "@/components/console/FocusCard";
import { softCard } from "@/components/console/OverviewPanels";
import { FollowUp } from "@/components/FollowUp";
import { getDailyDigest, getDashboard } from "@/lib/api";
import type { DashboardRow } from "@/lib/types";

export const metadata = { title: "ควรเยี่ยมก่อน" };

const pad = "px-4 sm:px-6 lg:px-10 2xl:px-14";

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

      {!lead ? (
        <div className={pad}>
          <div className="flex items-center gap-5 border-y border-slate-200 py-6">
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
            <FocusCard
              label="เคสที่ต้องดูก่อน"
              badge={`${STATUS_META[lead.status].label} · ${focused.length > 1 ? `${focused.length} ราย ต้องดูก่อน` : "คนแรกที่ต้องดู"}`}
              items={focused.map(({ v, row }) => ({ row, reason: v.reason }))}
            />
          </div>

          {/* ------------------------------------------------------------------ queue */}
          {/* Queue as one list (2026-12-03): rows with a status stripe, facts as plain text. */}
          {queue.length > 0 && (
            <section aria-label="คิวถัดไป" className={pad}>
              <h2 className="m-0 mb-3 text-[17px] font-bold text-ink">
                คิวถัดไป <span className="font-normal text-ink-muted">· {queue.length} ราย</span>
              </h2>
              <ol className={`m-0 list-none p-0 ${softCard}`}>
                {queue.map(({ v, row }, i) => {
                  const m = STATUS_META[v.status];
                  const I = m.icon;
                  const look = STATUS_LOOK[v.status];
                  const href = `/dashboard/elders/${encodeURIComponent(v.elder_id)}`;
                  return (
                    <li
                      key={v.elder_id}
                      className={`grid items-center gap-4 border-t border-slate-100 px-1 py-4 first:border-t-0 sm:px-3 lg:grid-cols-[auto_minmax(0,1fr)_minmax(340px,440px)] lg:gap-6`}
                    >
                      <div className="flex items-start gap-4 lg:contents">
                        <span
                          className={`flex size-11 shrink-0 items-center justify-center rounded-full text-[17px] font-extrabold tabular-nums ${look.avatar}`}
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
                                className={`inline-flex items-center gap-1.5 text-[14px] ${tone ? FACT_TONE[tone] : "text-ink-muted"}`}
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
