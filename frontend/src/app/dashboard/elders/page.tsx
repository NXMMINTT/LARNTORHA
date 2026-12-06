// /dashboard/elders — "ผู้สูงอายุทั้งหมด" (CLAUDE.md §7.3). Design B (user picked 2026-12-03):
// five number cards on top (each one filters the list), then the elders grouped by status in risk
// order. Name search keeps the filter. Each name opens /dashboard/elders/[id].
import { Phone, Search, X, type LucideIcon } from "lucide-react";
import Link from "next/link";

import { AutoRefresh } from "@/components/AutoRefresh";
import { STATUS_META } from "@/components/Badge";
import { STATUS_LOOK } from "@/components/console/elderLook";
import { PageHeader, pageWrap } from "@/components/console/PageHeader";
import { ElderTable } from "@/components/ElderTable";
import { getDashboard } from "@/lib/api";
import type { DashboardRow, ElderStatus } from "@/lib/types";

export const metadata = { title: "ผู้สูงอายุทั้งหมด" };

type FilterId = "all" | ElderStatus | "meds";
const FILTERS: { id: FilterId; label: string; test: (r: DashboardRow) => boolean }[] = [
  { id: "all", label: "ทั้งหมด", test: () => true },
  { id: "red", label: "เร่งด่วน", test: (r) => r.status === "red" },
  { id: "yellow", label: "ต้องติดตาม", test: (r) => r.status === "yellow" },
  { id: "unreachable", label: "ติดต่อไม่ได้", test: (r) => r.status === "unreachable" },
  { id: "green", label: "ปกติ", test: (r) => r.status === "green" },
  { id: "pending", label: "รอสายแรก", test: (r) => r.status === "pending" },
  { id: "meds", label: "ยังไม่ทานยา", test: (r) => r.med_taken === false },
];

/** Number colour per status cell (the icon circle and the active underline use the dot colour). */
const NUM: Partial<Record<ElderStatus, string>> = {
  red: "text-danger",
  yellow: "text-amber-600",
  unreachable: "text-orange-600",
  green: "text-ok",
};

function StatCard({
  href,
  label,
  value,
  icon: I,
  circle,
  num,
  on,
}: {
  href: string;
  label: string;
  value: number;
  icon: LucideIcon;
  circle: string;
  num: string;
  on: boolean;
}) {
  return (
    <Link
      href={href}
      aria-current={on ? "true" : undefined}
      className={`relative flex flex-col gap-2 bg-white px-4 py-4 transition first:max-sm:col-span-2 hover:bg-slate-50 ${on ? "bg-slate-50" : ""}`}
    >
      {on && <span aria-hidden className={`absolute inset-x-0 bottom-0 h-0.5 ${circle}`} />}
      <span className="flex items-center gap-2 text-[14px] text-ink-muted">
        <span
          className={`flex size-6 items-center justify-center rounded-full text-white ${circle}`}
        >
          <I aria-hidden className="size-3.5" strokeWidth={2.5} />
        </span>
        {label}
      </span>
      <span className={`text-[30px] font-extrabold leading-none tabular-nums ${num}`}>{value}</span>
    </Link>
  );
}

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
  const count = (s: ElderStatus) => rows.filter((r) => r.status === s).length;
  const called = rows.filter((r) => r.latest_outcome).length;

  const href = (f: FilterId, query = q) => {
    const p = new URLSearchParams();
    if (f !== "all") p.set("f", f);
    if (query) p.set("q", query);
    const s = p.toString();
    return `/dashboard/elders${s ? `?${s}` : ""}`;
  };
  // A card toggles: tapping the active one shows everyone again.
  const toggle = (f: FilterId) => href(active.id === f ? "all" : f);

  return (
    <div className={pageWrap}>
      <AutoRefresh seconds={60} />
      <PageHeader
        title="ผู้สูงอายุทั้งหมด"
        sub={`แบ่งตามสถานะ ส่วนที่ต้องทำอยู่บนสุด · แสดง ${shown.length} จาก ${rows.length} ราย`}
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

      <nav
        aria-label="กรองตามสถานะ"
        className="grid grid-cols-2 gap-px border-y border-slate-200 bg-slate-200 sm:grid-cols-5"
      >
        <StatCard
          href={href("all")}
          label="ทั้งหมด (คน)"
          value={called}
          icon={Phone}
          circle="bg-ink"
          num="text-ink"
          on={active.id === "all"}
        />
        {(["red", "yellow", "unreachable", "green"] as const).map((s) => (
          <StatCard
            key={s}
            href={toggle(s)}
            label={STATUS_META[s].label}
            value={count(s)}
            icon={STATUS_META[s].icon}
            circle={STATUS_LOOK[s].dot}
            num={NUM[s] ?? "text-ink"}
            on={active.id === s}
          />
        ))}
      </nav>

      {(active.id !== "all" || q) && (
        <p className="m-0 flex flex-wrap items-center gap-2 text-[15px] text-ink-muted">
          แสดงเฉพาะ
          {active.id !== "all" && (
            <Link
              href={href("all")}
              className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-3 py-1 font-semibold text-ink hover:bg-slate-200"
            >
              {active.label} <X aria-hidden className="size-3.5" />
              <span className="sr-only">ล้างตัวกรอง</span>
            </Link>
          )}
          {q && (
            <Link
              href={href(active.id, "")}
              className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-3 py-1 font-semibold text-ink hover:bg-slate-200"
            >
              ชื่อ “{q}” <X aria-hidden className="size-3.5" />
              <span className="sr-only">ล้างคำค้น</span>
            </Link>
          )}
        </p>
      )}

      <ElderTable rows={shown} />
    </div>
  );
}
