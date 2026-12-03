// /dashboard/elders — "ผู้สูงอายุทั้งหมด": risk-ordered table (CLAUDE.md §7.3) with status
// filters and name search. Each name opens /dashboard/elders/[id].
import { Search } from "lucide-react";
import Link from "next/link";

import { AutoRefresh } from "@/components/AutoRefresh";
import { PageHeader, pageWrap } from "@/components/console/PageHeader";
import { ElderTable } from "@/components/ElderTable";
import { getDashboard } from "@/lib/api";
import type { DashboardRow, ElderStatus } from "@/lib/types";

export const metadata = { title: "ผู้สูงอายุทั้งหมด" };

type FilterId = "all" | ElderStatus | "meds";
const FILTERS: {
  id: FilterId;
  label: string;
  dot?: string;
  test: (r: DashboardRow) => boolean;
}[] = [
  { id: "all", label: "ทั้งหมด", test: () => true },
  { id: "red", label: "เร่งด่วน", dot: "bg-danger", test: (r) => r.status === "red" },
  { id: "yellow", label: "ต้องติดตาม", dot: "bg-amber-400", test: (r) => r.status === "yellow" },
  {
    id: "unreachable",
    label: "ติดต่อไม่ได้",
    dot: "bg-orange-400",
    test: (r) => r.status === "unreachable",
  },
  { id: "green", label: "ปกติ", dot: "bg-ok", test: (r) => r.status === "green" },
  { id: "pending", label: "รอสายแรก", dot: "bg-slate-300", test: (r) => r.status === "pending" },
  { id: "meds", label: "ยังไม่ทานยา", dot: "bg-brand-600", test: (r) => r.med_taken === false },
];

export default async function EldersPage({
  searchParams,
}: {
  searchParams: Promise<{ f?: string; q?: string }>;
}) {
  const sp = await searchParams;
  const data = await getDashboard();
  const rows = data.rows;
  const active = FILTERS.find((f) => f.id === sp.f) ?? FILTERS[0];
  const q = (sp.q ?? "").trim();
  const shown = rows.filter((r) => active.test(r) && r.name.includes(q));

  const href = (f: FilterId, query = q) => {
    const p = new URLSearchParams();
    if (f !== "all") p.set("f", f);
    if (query) p.set("q", query);
    const s = p.toString();
    return `/dashboard/elders${s ? `?${s}` : ""}`;
  };

  return (
    <div className={pageWrap}>
      <AutoRefresh seconds={60} />
      <PageHeader
        title="ผู้สูงอายุทั้งหมด"
        sub={`เรียงตามความเสี่ยง ที่ยังไม่ได้ติดตามขึ้นก่อน · แสดง ${shown.length} จาก ${rows.length} ราย`}
        aside={
          <form action="/dashboard/elders" className="relative w-full sm:w-72">
            {active.id !== "all" && <input type="hidden" name="f" value={active.id} />}
            <label htmlFor="seniorSearch" className="sr-only">
              ค้นหาชื่อผู้สูงอายุ
            </label>
            <Search
              aria-hidden
              className="pointer-events-none absolute left-3 top-1/2 size-[18px] -translate-y-1/2 text-ink-muted"
            />
            <input
              id="seniorSearch"
              name="q"
              type="search"
              defaultValue={q}
              placeholder="ค้นหาชื่อ แล้วกด Enter"
              className="min-h-11 w-full rounded-xl border border-slate-200 bg-white pl-10 pr-3 text-[15px] text-ink placeholder:text-slate-400 focus:border-brand-600 focus:outline-none focus:ring-3 focus:ring-brand-600/15"
            />
          </form>
        }
      />

      <div className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center gap-2">
          <nav
            aria-label="กรองตามสถานะ"
            className="flex max-w-full gap-1 overflow-x-auto rounded-2xl border border-slate-200/80 bg-slate-50 p-1 sm:flex-wrap"
          >
            {FILTERS.map((f) => {
              const on = f.id === active.id;
              const n = rows.filter(f.test).length;
              return (
                <Link
                  key={f.id}
                  href={href(f.id)}
                  aria-current={on ? "true" : undefined}
                  className={`inline-flex min-h-11 shrink-0 items-center gap-2 whitespace-nowrap rounded-xl px-3.5 text-[15px] transition ${on ? "bg-white font-semibold text-ink shadow-[0_1px_3px_rgba(15,23,42,0.12)]" : "text-ink-muted hover:text-ink"} ${n === 0 && !on ? "opacity-50" : ""}`}
                >
                  {f.dot && <span aria-hidden className={`size-2 rounded-full ${f.dot}`} />}
                  {f.label}
                  <span
                    className={`min-w-6 rounded-full px-1.5 text-center text-[13px] tabular-nums ${on ? "bg-ink text-white" : "bg-slate-200/70 text-ink-muted"}`}
                  >
                    {n}
                  </span>
                </Link>
              );
            })}
          </nav>
          {q && (
            <Link
              href={href(active.id, "")}
              className="inline-flex min-h-11 items-center rounded-xl px-3 text-[15px] font-semibold text-brand-600 hover:bg-brand-50"
            >
              ล้างคำค้น “{q}”
            </Link>
          )}
        </div>
        <ElderTable rows={shown} />
      </div>
    </div>
  );
}
