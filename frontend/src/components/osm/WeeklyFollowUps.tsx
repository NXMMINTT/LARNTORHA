// The อสม.'s follow-ups this week by type (§00.7 phase 3), from real records only.
// 2026-12-03: same card style as the overview panels; each type shows the change from last week.
import {
  Bot,
  ClipboardCheck,
  House,
  Phone,
  Siren,
  Stethoscope,
  type LucideIcon,
} from "lucide-react";

import { overviewCard } from "@/components/console/OverviewPanels";
import type { FollowUpKind, WeeklyFollowUps } from "@/lib/types";

import { FOLLOWUP_LABEL } from "./OsmTools";

const ICON: Record<FollowUpKind, LucideIcon> = {
  callback: Phone,
  home_visit: House,
  refer_rpst: Stethoscope,
  call_1669: Siren,
};

function Delta({ now, before }: { now: number; before: number }) {
  const d = now - before;
  if (d === 0) return <span className="text-[13px] text-ink-muted">เท่ากับสัปดาห์ก่อน</span>;
  return (
    <span className={`text-[13px] font-semibold ${d > 0 ? "text-ok" : "text-ink-muted"}`}>
      {d > 0 ? `+${d}` : d} จากสัปดาห์ก่อน
    </span>
  );
}

export function WeeklyFollowUpsPanel({ data }: { data: WeeklyFollowUps }) {
  const kinds = Object.keys(FOLLOWUP_LABEL) as FollowUpKind[];
  const total = kinds.reduce((n, k) => n + data.this_week[k], 0);
  return (
    <section aria-label="การติดตามสัปดาห์นี้" className={`${overviewCard} p-5`}>
      <h2 className="m-0 mb-4 flex items-center gap-2.5 text-[17px] font-bold text-ink">
        <span className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
          <ClipboardCheck aria-hidden className="size-5" />
        </span>
        <span className="flex-1">การติดตามสัปดาห์นี้</span>
        <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[14px] font-semibold tabular-nums text-ink">
          {total}
        </span>
      </h2>
      <dl className="m-0 grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-5">
        {kinds.map((k) => {
          const I = ICON[k];
          return (
            <div key={k} className="flex flex-col gap-1 rounded-xl border border-slate-100 p-4">
              <dt className="flex items-center gap-2 text-[14px] text-ink-muted">
                <I aria-hidden className="size-4" /> {FOLLOWUP_LABEL[k]}
              </dt>
              <dd className="m-0 text-[28px] font-bold leading-tight tabular-nums text-ink">
                {data.this_week[k]}
              </dd>
              <dd className="m-0">
                <Delta now={data.this_week[k]} before={data.last_week[k]} />
              </dd>
            </div>
          );
        })}
        <div className="flex flex-col gap-1 rounded-xl border border-slate-100 p-4">
          <dt className="flex items-center gap-2 text-[14px] text-ink-muted">
            <Bot aria-hidden className="size-4" /> แจ้ง AI สรุปไม่ตรง
          </dt>
          <dd className="m-0 text-[28px] font-bold leading-tight tabular-nums text-ink">
            {data.ai_feedback_this_week}
          </dd>
          <dd className="m-0 text-[13px] text-ink-muted">ใช้ปรับปรุงการสรุป</dd>
        </div>
      </dl>
    </section>
  );
}
