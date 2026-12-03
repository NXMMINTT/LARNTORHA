// /dashboard/tasks — "งาน 9Q": open 9Q assessments that came from a positive 2Q screen.
// Redesign 2026-12-03: one clean list (no stacked boxes), sorted by due date, with a short
// "who does what" strip so it is clear the 9Q is the อสม.'s job, not the AI's.
import { ArrowRight, CircleCheck, ShieldCheck } from "lucide-react";
import Link from "next/link";

import { completeTaskAction } from "@/app/dashboard/actions";
import { AutoRefresh } from "@/components/AutoRefresh";
import { Mascot } from "@/components/Brand";
import { softCard } from "@/components/console/OverviewPanels";
import { PageHeader, pageWrap } from "@/components/console/PageHeader";
import { getDashboard } from "@/lib/api";
import { daysUntil, formatThaiDate } from "@/lib/format";
import type { NineQTaskView } from "@/lib/types";

export const metadata = { title: "งาน 9Q" };

const WINDOW_DAYS = 7;

type Urgency = "late" | "soon" | "ok";

const LOOK: Record<Urgency, { chip: string; bar: string; row: string }> = {
  late: { chip: "bg-danger text-white", bar: "bg-danger", row: "bg-red-50/50" },
  soon: { chip: "bg-amber-100 text-amber-800", bar: "bg-amber-500", row: "" },
  ok: { chip: "bg-slate-100 text-ink", bar: "bg-slate-400", row: "" },
};

function urgency(n: number): Urgency {
  return n < 0 ? "late" : n <= 2 ? "soon" : "ok";
}

/** Big countdown on the left of each row. */
function Due({ n }: { n: number }) {
  const u = urgency(n);
  const [num, unit] =
    n < 0 ? [String(-n), "วันที่เลย"] : n === 0 ? ["วันนี้", "ครบกำหนด"] : [String(n), "วันที่เหลือ"];
  return (
    <div
      className={`flex w-[84px] shrink-0 flex-col items-center justify-center rounded-2xl py-2.5 ${LOOK[u].chip}`}
    >
      <span className="text-[26px] font-extrabold leading-none tabular-nums">{num}</span>
      <span className="mt-1 text-[12px] font-semibold">{unit}</span>
    </div>
  );
}

const STEPS: { who: string; text: string }[] = [
  { who: "น้องหลาน (AI)", text: "ถาม 2Q ในสาย" },
  { who: "ระบบ", text: "ผลบวก → สร้างงานให้ อสม." },
  { who: "อสม.", text: "ประเมิน 9Q ภายใน 7 วัน" },
  { who: "อสม.", text: "กด “ประเมินแล้ว”" },
];

export default async function TasksPage() {
  const data = await getDashboard();
  const now = new Date();
  const age = new Map(data.rows.map((r) => [r.elder_id, r.age]));
  const tasks = [...data.tasks]
    .map((t) => ({ t, n: daysUntil(t.due_at, now) }))
    .sort((a, b) => a.n - b.n);
  const late = tasks.filter((x) => x.n < 0).length;
  const soon = tasks.filter((x) => x.n >= 0 && x.n <= 2).length;

  return (
    <div className={pageWrap}>
      <AutoRefresh seconds={60} />
      <PageHeader
        title="งาน 9Q"
        sub="ผู้สูงอายุที่คัดกรอง 2Q แล้วผลเป็นบวก รอ อสม. ประเมิน 9Q ด้วยตัวเอง (เยี่ยมบ้านหรือโทร)"
        aside={
          <p className="m-0 flex shrink-0 flex-wrap items-center gap-x-4 gap-y-1 text-[15px] text-ink-muted">
            <span>
              ค้าง <strong className="text-[20px] tabular-nums text-ink">{tasks.length}</strong> งาน
            </span>
            {late > 0 && (
              <span>
                เลยกำหนด <strong className="text-[20px] tabular-nums text-danger">{late}</strong>
              </span>
            )}
            {soon > 0 && (
              <span>
                ใกล้ครบ <strong className="text-[20px] tabular-nums text-amber-700">{soon}</strong>
              </span>
            )}
          </p>
        }
      />

      {/* who does what */}
      <ol
        aria-label="ขั้นตอนงาน 9Q"
        className="m-0 grid list-none grid-cols-2 gap-x-4 gap-y-3 p-0 lg:grid-cols-4"
      >
        {STEPS.map((s, i) => {
          const mine = s.who === "อสม.";
          return (
            <li key={s.text} className="flex items-center gap-3">
              <span
                className={`flex size-8 shrink-0 items-center justify-center rounded-full text-[14px] font-bold ${
                  mine ? "bg-brand-600 text-white" : "bg-slate-100 text-ink-muted"
                }`}
              >
                {i + 1}
              </span>
              <span className="min-w-0 leading-tight">
                <span
                  className={`block text-[13px] font-semibold ${mine ? "text-brand-600" : "text-ink-muted"}`}
                >
                  {s.who}
                </span>
                <span className="block text-[15px] text-ink">{s.text}</span>
              </span>
              {i < STEPS.length - 1 && (
                <ArrowRight
                  aria-hidden
                  className="ml-auto hidden size-4 shrink-0 text-slate-300 lg:block"
                />
              )}
            </li>
          );
        })}
      </ol>

      {tasks.length === 0 ? (
        <div className={`flex items-center gap-5 p-6 ${softCard}`}>
          <Mascot pose="happy" className="h-20 w-auto shrink-0" />
          <div>
            <p className="m-0 flex items-center gap-2 text-[18px] font-bold text-ink">
              <CircleCheck aria-hidden className="size-5 text-ok" /> ไม่มีงาน 9Q ค้าง
            </p>
            <p className="m-0 mt-1 text-[15px] text-ink-muted">
              เมื่อมีผู้สูงอายุคัดกรอง 2Q ผลบวก งานจะขึ้นที่นี่
            </p>
          </div>
        </div>
      ) : (
        <ul aria-label="งานประเมิน 9Q" className={`m-0 list-none overflow-hidden p-0 ${softCard}`}>
          {tasks.map(({ t, n }) => (
            <TaskRow key={t.id} t={t} n={n} age={age.get(t.elder_id)} />
          ))}
        </ul>
      )}

      <p className="m-0 flex items-start gap-2 text-[14px] leading-relaxed text-ink-muted">
        <ShieldCheck aria-hidden className="mt-0.5 size-4 shrink-0" />
        <span>
          2Q และ 9Q เป็นการคัดกรองเพื่อส่งต่อ ไม่ใช่การวินิจฉัย · ระบบไม่เก็บคะแนน 9Q · ลูกหลานไม่เห็นข้อมูลส่วนนี้ ·
          ถ้าผู้สูงอายุพูดถึงการทำร้ายตัวเอง แนะนำสายด่วนสุขภาพจิต 1323 หรือเหตุฉุกเฉิน 1669
        </span>
      </p>
    </div>
  );
}

function TaskRow({ t, n, age }: { t: NineQTaskView; n: number; age: number | undefined }) {
  const u = urgency(n);
  const elapsed = Math.min(WINDOW_DAYS, Math.max(0, WINDOW_DAYS - n));
  const href = `/dashboard/elders/${encodeURIComponent(t.elder_id)}`;
  return (
    <li
      className={`grid items-center gap-4 border-t border-slate-100 px-4 py-4 first:border-t-0 sm:px-5 lg:grid-cols-[auto_minmax(0,1fr)_minmax(340px,440px)] lg:gap-6 ${LOOK[u].row}`}
    >
      <div className="flex items-center gap-4 lg:contents">
        <Due n={n} />
        <div className="min-w-0 flex-1">
          <p className="m-0 flex flex-wrap items-baseline gap-x-2">
            <Link href={href} className="text-[18px] font-bold text-ink hover:underline">
              {t.elder_name}
            </Link>
            {age && <span className="text-[14px] text-ink-muted">{age} ปี</span>}
          </p>
          <p className="m-0 mt-0.5 text-[14px] text-ink-muted">
            คัดกรอง {formatThaiDate(t.screened_at)} · ครบกำหนด {formatThaiDate(t.due_at)}
          </p>
          {/* 7-day window */}
          <div className="mt-2 flex max-w-xs gap-1" aria-hidden>
            {Array.from({ length: WINDOW_DAYS }, (_, i) => (
              <span
                key={i}
                className={`h-1.5 flex-1 rounded-full ${i < elapsed ? LOOK[u].bar : "bg-slate-200"}`}
              />
            ))}
          </div>
        </div>
      </div>
      <form action={completeTaskAction.bind(null, t.elder_id, t.id)} className="flex gap-2">
        <label htmlFor={`task-${t.id}`} className="sr-only">
          บันทึกการประเมินของ {t.elder_name}
        </label>
        <input
          id={`task-${t.id}`}
          name="note"
          maxLength={300}
          placeholder="บันทึก (ไม่ต้องใส่คะแนน)"
          className="min-h-11 min-w-0 flex-1 rounded-xl border border-slate-200 bg-white px-3 text-[15px] placeholder:text-slate-400 focus:border-brand-600 focus:outline-none focus:ring-3 focus:ring-brand-600/15"
        />
        <button
          type="submit"
          className="inline-flex min-h-11 shrink-0 items-center justify-center rounded-xl bg-ink px-4 text-[15px] font-semibold text-white hover:bg-ink/85"
        >
          ประเมินแล้ว
        </button>
      </form>
    </li>
  );
}
