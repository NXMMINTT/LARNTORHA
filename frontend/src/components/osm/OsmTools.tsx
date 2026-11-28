// อสม. tools on /dashboard/elders/[id] (CLAUDE.md §00.7 phase 3, from the CareCall staff dashboard):
// what the AI noticed, "AI สรุปไม่ตรง", reading the call back, and follow-ups by type.
// Server components: the forms post to server actions; the backend checks ownership + consent (3).
import { ClipboardCheck, Eye, Flag, MessageSquareText, Sparkles } from "lucide-react";
import Link from "next/link";

import { aiFeedbackAction, followUpAction } from "@/app/dashboard/actions";
import { formatThaiDateTime } from "@/lib/format";
import type { DailyEntry, FeedbackReason, FollowUp, FollowUpKind } from "@/lib/types";

export const FEEDBACK_LABEL: Record<FeedbackReason, string> = {
  wrong_status: "ระดับความเสี่ยงผิด",
  wrong_summary: "สรุปผิด",
  misheard: "ฟังผิด",
};

export const FOLLOWUP_LABEL: Record<FollowUpKind, string> = {
  callback: "โทรกลับ",
  home_visit: "เยี่ยมบ้าน",
  refer_rpst: "ส่งต่อ รพ.สต.",
  call_1669: "แจ้ง 1669",
};

const btn =
  "inline-flex min-h-11 items-center gap-1.5 rounded-full border border-line bg-white px-4 text-[15px] font-semibold text-ink";
const input = "min-h-11 rounded-xl border border-line bg-white px-3 text-[16px]";

/** Extra lines on a day card: what the AI noticed, today's good moment, the family's question. */
export function DayExtras({ d }: { d: DailyEntry }) {
  if (!d.change_note && !d.good_moment && !d.family_answer) return null;
  return (
    <div className="flex flex-col gap-1.5 rounded-2xl bg-slate-50 p-3 text-[15px]">
      {d.change_note && (
        <p className="m-0 flex gap-2 font-semibold text-ink">
          <Eye aria-hidden className="mt-0.5 size-4 shrink-0 text-warn" /> {d.change_note}
        </p>
      )}
      {d.good_moment && (
        <p className="m-0 flex gap-2 text-ink">
          <Sparkles aria-hidden className="mt-0.5 size-4 shrink-0 text-ok" /> วันนี้เล่าว่า{" "}
          {d.good_moment}
        </p>
      )}
      {d.family_question && d.family_answer && (
        <p className="m-0 flex gap-2 text-ink">
          <MessageSquareText aria-hidden className="mt-0.5 size-4 shrink-0 text-brand-600" />
          ลูกหลานฝากถาม &ldquo;{d.family_question}&rdquo;: {d.family_answer}
        </p>
      )}
    </div>
  );
}

/** "อ่านบทสนทนา" + "AI สรุปไม่ตรง" under each answered day. */
export function DayTools({ elderId, d }: { elderId: string; d: DailyEntry }) {
  if (d.outcome === "no_answer") return null;
  return (
    <div className="flex flex-wrap items-start gap-2">
      <Link
        href={`/dashboard/elders/${encodeURIComponent(elderId)}/calls/${encodeURIComponent(d.call_id)}`}
        className={btn}
      >
        <MessageSquareText aria-hidden className="size-4" /> อ่านบทสนทนา
      </Link>
      {d.ai_feedback ? (
        <span className="inline-flex min-h-11 items-center gap-1.5 rounded-full bg-warn-bg px-4 text-[15px] text-ink">
          <Flag aria-hidden className="size-4" /> แจ้งแล้ว: {FEEDBACK_LABEL[d.ai_feedback]}
        </span>
      ) : (
        <details className="rounded-2xl border border-line bg-white px-4 py-2">
          <summary className="flex min-h-9 cursor-pointer items-center gap-1.5 text-[15px] font-semibold">
            <Flag aria-hidden className="size-4" /> AI สรุปไม่ตรง
          </summary>
          <form
            action={aiFeedbackAction.bind(null, elderId, d.call_id)}
            className="mt-2 flex flex-col gap-2"
          >
            <fieldset className="m-0 flex flex-wrap gap-3 border-0 p-0">
              <legend className="sr-only">เหตุผล</legend>
              {(Object.keys(FEEDBACK_LABEL) as FeedbackReason[]).map((r) => (
                <label key={r} className="flex min-h-9 items-center gap-1.5 text-[15px]">
                  <input type="radio" name="reason" value={r} required /> {FEEDBACK_LABEL[r]}
                </label>
              ))}
            </fieldset>
            <input name="note" maxLength={200} placeholder="บันทึกสั้น ๆ (ไม่บังคับ)" className={input} />
            <button type="submit" className={`${btn} self-start`}>
              ส่ง
            </button>
          </form>
        </details>
      )}
    </div>
  );
}

/** Follow-ups by type for this elder: a form and the last 30 days. */
export function FollowUpPanel({ elderId, items }: { elderId: string; items: FollowUp[] }) {
  return (
    <section
      className="rounded-3xl border border-line bg-white p-5 shadow-sm"
      aria-label="บันทึกการติดตาม"
    >
      <h2 className="m-0 mb-3 flex items-center gap-2 text-lg font-bold text-ink">
        <ClipboardCheck aria-hidden className="size-5 text-brand-600" /> บันทึกการติดตาม
      </h2>
      <form action={followUpAction.bind(null, elderId)} className="flex flex-col gap-2">
        <fieldset className="m-0 flex flex-wrap gap-3 border-0 p-0">
          <legend className="sr-only">ประเภท</legend>
          {(Object.keys(FOLLOWUP_LABEL) as FollowUpKind[]).map((k) => (
            <label key={k} className="flex min-h-11 items-center gap-1.5 text-[16px]">
              <input type="radio" name="kind" value={k} required /> {FOLLOWUP_LABEL[k]}
            </label>
          ))}
        </fieldset>
        <input name="note" maxLength={300} placeholder="บันทึก (ไม่บังคับ)" className={input} />
        <button type="submit" className={`${btn} self-start bg-brand-600 text-white`}>
          บันทึก
        </button>
      </form>
      {items.length > 0 && (
        <ul className="m-0 mt-4 flex list-none flex-col gap-2 p-0 text-[15px]">
          {items.map((f) => (
            <li key={f.id} className="rounded-xl bg-slate-50 px-3 py-2">
              <strong>{FOLLOWUP_LABEL[f.kind]}</strong> · {formatThaiDateTime(f.at)}
              {f.note && <span className="text-ink-muted"> · {f.note}</span>}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
