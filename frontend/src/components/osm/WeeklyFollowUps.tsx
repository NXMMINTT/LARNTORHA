// The อสม.'s follow-ups this week by type (§00.7 phase 3), from real records only.
import { ClipboardCheck } from "lucide-react";

import type { FollowUpKind, WeeklyFollowUps } from "@/lib/types";

import { FOLLOWUP_LABEL } from "./OsmTools";

export function WeeklyFollowUpsPanel({ data }: { data: WeeklyFollowUps }) {
  const kinds = Object.keys(FOLLOWUP_LABEL) as FollowUpKind[];
  const total = kinds.reduce((n, k) => n + data.this_week[k], 0);
  return (
    <section
      aria-label="การติดตามสัปดาห์นี้"
      className="rounded-2xl border border-console-line/80 bg-white p-5 shadow-sm"
    >
      <h2 className="m-0 mb-3 flex items-center gap-2 text-[18px] font-bold text-ink">
        <ClipboardCheck aria-hidden className="size-5 text-brand-600" /> การติดตามสัปดาห์นี้ ({total})
      </h2>
      <dl className="m-0 grid grid-cols-2 gap-3 sm:grid-cols-5">
        {kinds.map((k) => (
          <div key={k} className="rounded-xl bg-slate-50 p-3">
            <dt className="text-[14px] text-ink-muted">{FOLLOWUP_LABEL[k]}</dt>
            <dd className="m-0 text-[22px] font-bold text-ink">
              {data.this_week[k]}
              <span className="ml-1 text-[13px] font-normal text-ink-muted">
                (สัปดาห์ก่อน {data.last_week[k]})
              </span>
            </dd>
          </div>
        ))}
        <div className="rounded-xl bg-warn-bg p-3">
          <dt className="text-[14px] text-ink-muted">แจ้ง AI สรุปไม่ตรง</dt>
          <dd className="m-0 text-[22px] font-bold text-ink">{data.ai_feedback_this_week}</dd>
        </div>
      </dl>
    </section>
  );
}
