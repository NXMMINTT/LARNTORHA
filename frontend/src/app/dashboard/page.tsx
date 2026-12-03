// /dashboard — "ภาพรวมวันนี้": summary only (user decision 2026-11-21: one page per nav item).
// The lists live on their own pages: /dashboard/visit, /dashboard/tasks, /dashboard/elders.
// Design C (user picked from 4 mockups, 2026-12-03): a brand-red band with the greeting, four
// white number cards overlapping its lower edge, then white cards on a light grey page — the
// to-do side (red alerts, visit first) on the left, context (status, calls, streaks) on the
// right. Full width. Real data only (§12), every status has icon + text.
import {
  ArrowRight,
  ChevronRight,
  CircleCheck,
  ClipboardList,
  MapPin,
  MapPinHouse,
  Users,
  type LucideIcon,
} from "lucide-react";
import { cookies } from "next/headers";
import Image from "next/image";
import Link from "next/link";

import mascotOnRed from "@/assets/mascot/report-onred.png";
import { AutoRefresh } from "@/components/AutoRefresh";
import { STATUS_META } from "@/components/Badge";
import { Mascot } from "@/components/Brand";
import {
  AreaTrendPanel,
  FamilyPanel,
  SchedulePanel,
  StreaksPanel,
  softCard,
} from "@/components/console/OverviewPanels";
import { LiveAlerts } from "@/components/osm/LiveAlerts";
import { WeeklyFollowUpsPanel } from "@/components/osm/WeeklyFollowUps";
import {
  getDailyDigest,
  getDashboard,
  getMe,
  getTesterConsent,
  getWeeklyFollowUps,
} from "@/lib/api";
import { formatThaiTime } from "@/lib/format";
import type { ElderStatus } from "@/lib/types";

const ORDER: ElderStatus[] = ["red", "yellow", "unreachable", "green", "pending"];
const BAR: Record<ElderStatus, string> = {
  red: "bg-danger",
  yellow: "bg-warn",
  unreachable: "bg-yellow-700",
  green: "bg-ok",
  pending: "bg-slate-300",
};

// "ควรไปเยี่ยมก่อน" grouped by status (2026-12-03): each group a tinted block with a coloured edge.
const GROUPS: { key: string; label: string; statuses: ElderStatus[]; box: string }[] = [
  { key: "red", label: "เร่งด่วน", statuses: ["red"], box: "border-l-danger bg-red-50" },
  { key: "yellow", label: "ต้องติดตาม", statuses: ["yellow"], box: "border-l-warn bg-amber-50/70" },
  {
    key: "unreachable",
    label: "ติดต่อไม่ได้",
    statuses: ["unreachable"],
    box: "border-l-yellow-700 bg-orange-50/70",
  },
  {
    key: "other",
    label: "อื่น ๆ",
    statuses: ["green", "pending"],
    box: "border-l-slate-300 bg-slate-50",
  },
];

function Kpi({
  href,
  icon: I,
  label,
  value,
  note,
  tone,
  accent,
}: {
  href: string;
  icon: LucideIcon;
  label: string;
  value: number;
  note: string;
  tone: string;
  accent?: string;
}) {
  return (
    <Link
      href={href}
      className="group relative flex items-center gap-4 overflow-hidden rounded-2xl bg-white p-4 border border-slate-200/70 shadow-[0_4px_12px_-6px_rgba(15,23,42,0.15)] transition hover:-translate-y-0.5 hover:shadow-[0_6px_16px_-8px_rgba(15,23,42,0.2)] max-sm:flex-col max-sm:items-start max-sm:gap-2 sm:p-5"
    >
      <span
        className={`flex size-12 shrink-0 items-center justify-center rounded-2xl ${value ? tone : "bg-slate-100 text-slate-400"}`}
      >
        <I aria-hidden className="size-6" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="flex items-baseline gap-2 max-sm:flex-col max-sm:gap-1">
          <span
            className={`text-[32px] font-extrabold leading-none tabular-nums ${value ? (accent ?? "text-ink") : "text-slate-300"}`}
          >
            {value}
          </span>
          <span className="truncate text-[15px] font-semibold text-ink">{label}</span>
        </span>
        <span className="mt-1.5 block truncate text-[13px] text-ink-muted">{note}</span>
      </span>
    </Link>
  );
}

export default async function DashboardPage() {
  const [me, data, digest, weekly, consent] = await Promise.all([
    getMe(),
    getDashboard(),
    getDailyDigest(),
    getWeeklyFollowUps().catch(() => null),
    getTesterConsent().catch(() => null),
  ]);
  const c = data.counts;
  const unresolved = new Set(data.rows.filter((r) => !r.resolved).map((r) => r.elder_id));
  const visitFirst = digest.visit_first.filter((v) => unresolved.has(v.elder_id));
  const total = ORDER.reduce((n, s) => n + c[s], 0);
  const done = data.schedule.filter((s) => s.state !== "pending").length;
  const nextCall = data.schedule
    .filter((s) => s.state === "pending")
    .sort((x, y) => x.call_time.localeCompare(y.call_time))[0];
  const pad = "px-4 sm:px-6 lg:px-10 2xl:px-14";
  const lang = (await cookies()).get("lang")?.value === "en" ? "en" : "th";
  const today = new Intl.DateTimeFormat(lang === "en" ? "en-GB" : "th-TH", {
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "Asia/Bangkok",
  }).format(new Date(data.generated_at));

  return (
    <div className="flex min-h-full w-full flex-col bg-white pb-10">
      <AutoRefresh seconds={60} />

      {/* ------------------------------------------------------------------ band */}
      <section
        aria-label="สรุปวันนี้"
        className={`relative overflow-hidden bg-gradient-to-br from-[#7f1d1d] via-[#b91c1c] to-[#dc2626] pt-8 pb-24 text-white sm:pt-10 ${pad}`}
      >
        {/* soft rings for depth */}
        <span
          aria-hidden
          className="pointer-events-none absolute -right-20 -top-28 size-[420px] rounded-full border-[48px] border-white/[0.06]"
        />
        <span
          aria-hidden
          className="pointer-events-none absolute right-[28%] -bottom-40 size-72 rounded-full bg-white/[0.05]"
        />
        {/* report pose with its light cut-out halo removed (report-onred.png), so it sits on the red band */}
        <Image
          src={mascotOnRed}
          alt=""
          aria-hidden
          priority
          className="pointer-events-none absolute right-8 bottom-16 hidden h-36 w-auto select-none drop-shadow-[0_10px_14px_rgba(60,0,0,0.35)] md:block lg:right-14"
        />
        <div className="relative flex flex-col gap-4 md:pr-56">
          <div>
            <p className="m-0 flex flex-wrap items-center gap-x-3 gap-y-1 text-[14px] text-white/85">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-white/15 px-3 py-1 font-medium text-white ring-1 ring-white/20">
                <MapPin aria-hidden className="size-3.5" /> {me.tambon}
              </span>
              <span>{today}</span>
              <span className="text-white/70">
                · อัปเดตล่าสุด {formatThaiTime(data.generated_at)} น.
              </span>
            </p>
            <h1 className="m-0 mt-3 text-[28px] font-extrabold leading-tight sm:text-[34px]">
              ภาพรวมการดูแลประจำวัน
            </h1>
            <p className="m-0 mt-2 flex flex-wrap gap-x-2 gap-y-1 text-[15px] text-white/85 sm:text-[16px]">
              <span>
                ผู้สูงอายุในความดูแล <strong className="tabular-nums text-white">{total}</strong> ราย
              </span>
              {data.schedule.length > 0 && (
                <>
                  <span aria-hidden>·</span>
                  <span>
                    วันนี้โทรแล้ว{" "}
                    <strong className="tabular-nums text-white">
                      {done}/{data.schedule.length}
                    </strong>{" "}
                    สาย
                  </span>
                  <span aria-hidden>·</span>
                  <span>
                    {nextCall ? (
                      <>
                        สายถัดไป{" "}
                        <strong className="text-white">
                          {nextCall.call_time} น. {nextCall.name}
                        </strong>
                      </>
                    ) : (
                      "โทรครบทุกสายแล้ววันนี้"
                    )}
                  </span>
                </>
              )}
            </p>
          </div>
        </div>
      </section>

      {/* ------------------------------------------- number cards over the band edge */}
      <div className={`relative z-10 -mt-16 grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4 ${pad}`}>
        <Kpi
          href="/dashboard/visit"
          icon={MapPinHouse}
          label="ควรไปเยี่ยมก่อน"
          value={visitFirst.length}
          note="ยังไม่ได้ติดตาม"
          tone="bg-brand-50 text-brand-600"
          accent="text-brand-600"
        />
        <Kpi
          href="/dashboard/elders?f=red"
          icon={STATUS_META.red.icon}
          label="เร่งด่วน"
          value={c.red}
          note="แนะนำโทร 1669"
          tone="bg-danger-bg text-danger"
          accent="text-danger"
        />
        <Kpi
          href="/dashboard/elders?f=yellow"
          icon={STATUS_META.yellow.icon}
          label="ต้องติดตาม"
          value={c.yellow + c.unreachable}
          note={`รวมติดต่อไม่ได้ ${c.unreachable} ราย`}
          tone="bg-warn-bg text-yellow-700"
        />
        <Kpi
          href="/dashboard/tasks"
          icon={ClipboardList}
          label="งาน 9Q ค้าง"
          value={c.tasks_open}
          note="รอ อสม. ประเมิน"
          tone="bg-violet-50 text-violet-600"
        />
      </div>

      {consent?.is_tester && !consent.consented && (
        <div className={`mt-6 ${pad}`}>
          <Link
            href="/dashboard/consent"
            className="block rounded-2xl border border-brand-600 bg-brand-50 p-4 text-[16px] font-semibold text-brand-900 underline"
          >
            บัญชีผู้ทดสอบ: กรุณาอ่านและให้ความยินยอม (PDPA) ก่อนเริ่มทดสอบ →
          </Link>
        </div>
      )}

      {/* red alerts during a call: urgent, so full width above everything else */}
      {(data.alerts ?? []).length > 0 && (
        <div className={`mt-6 ${pad}`}>
          <LiveAlerts items={data.alerts ?? []} />
        </div>
      )}

      {/* ------------------------------------------------------------------ body */}
      <div
        className={`mt-6 grid items-start gap-5 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)] ${pad}`}
      >
        {/* left: what to do */}
        <div className="flex min-w-0 flex-col gap-5">
          <section aria-label="ควรไปเยี่ยมก่อน" className={`${softCard} p-5`}>
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 className="m-0 flex items-center gap-2.5 text-[17px] font-bold text-ink">
                  <span className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
                    <MapPinHouse aria-hidden className="size-5" />
                  </span>
                  ควรไปเยี่ยมก่อน
                  <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[14px] font-semibold tabular-nums text-ink">
                    {visitFirst.length}
                  </span>
                </h2>
                <p className="m-0 mt-2 text-[14px] text-ink-muted">
                  เรียงตามความเสี่ยง · เฉพาะคนที่ยังไม่ได้กด “ติดตามแล้ว”
                </p>
              </div>
              {visitFirst.length > 0 && (
                <Link
                  href="/dashboard/visit"
                  className="inline-flex min-h-10 shrink-0 items-center gap-1.5 rounded-full border border-slate-200 px-4 text-[14px] font-semibold text-ink hover:bg-slate-50"
                >
                  {visitFirst.length > 6 ? `ดูทั้งหมด ${visitFirst.length} ราย` : "เปิดรายการเยี่ยมบ้าน"}
                  <ArrowRight aria-hidden className="size-4" />
                </Link>
              )}
            </div>

            {visitFirst.length === 0 ? (
              <div className="mt-4 flex items-center gap-4 rounded-2xl bg-ok-bg/50 px-5 py-4">
                <Mascot pose="happy" className="h-16 w-auto shrink-0" />
                <p className="m-0 flex items-center gap-2 text-[16px] text-ink">
                  <CircleCheck aria-hidden className="size-5 shrink-0 text-ok" />
                  วันนี้ไม่มีเคสที่ต้องเยี่ยมก่อน
                </p>
              </div>
            ) : (
              <div className="mt-5 flex flex-col gap-4">
                {GROUPS.map((g) => {
                  const list = visitFirst.slice(0, 6).filter((v) => g.statuses.includes(v.status));
                  if (!list.length) return null;
                  const m = STATUS_META[g.statuses[0]];
                  const I = m.icon;
                  return (
                    <div key={g.key}>
                      <p
                        className={`m-0 mb-2 flex items-center gap-1.5 text-[14px] font-bold ${m.text}`}
                      >
                        <I aria-hidden className="size-4" /> {g.label}
                        <span className="font-normal text-ink-muted">· {list.length} ราย</span>
                      </p>
                      <ul
                        className={`m-0 list-none divide-y divide-white overflow-hidden rounded-xl border-l-4 p-0 ${g.box}`}
                      >
                        {list.map((v) => (
                          <li key={v.elder_id}>
                            <Link
                              href={`/dashboard/elders/${encodeURIComponent(v.elder_id)}`}
                              className="group flex items-center gap-4 px-4 py-3 transition hover:bg-white/70"
                            >
                              <span className="min-w-0 flex-1 sm:flex sm:items-baseline sm:gap-4">
                                <span className="block shrink-0 text-[16px] font-bold text-ink group-hover:underline sm:w-28">
                                  {v.name}
                                </span>
                                <span className="line-clamp-2 text-[15px] text-ink/75">
                                  {v.reason}
                                </span>
                              </span>
                              <ChevronRight
                                aria-hidden
                                className="size-4 shrink-0 text-ink/30 transition group-hover:translate-x-0.5 group-hover:text-ink/60"
                              />
                            </Link>
                          </li>
                        ))}
                      </ul>
                    </div>
                  );
                })}
              </div>
            )}
          </section>
          <StreaksPanel items={data.streaks} />
        </div>

        {/* right: context */}
        <div className="flex min-w-0 flex-col gap-5">
          {total > 0 && (
            <section aria-label="สถานะทุกคน" className={`${softCard} p-5`}>
              <div className="flex items-center justify-between gap-3">
                <h2 className="m-0 flex items-center gap-2.5 text-[17px] font-bold text-ink">
                  <span className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
                    <Users aria-hidden className="size-5" />
                  </span>
                  สถานะทุกคน
                  <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[14px] font-semibold tabular-nums text-ink">
                    {total}
                  </span>
                </h2>
                <Link
                  href="/dashboard/elders"
                  className="inline-flex items-center gap-1 text-[14px] font-semibold text-brand-600 hover:underline"
                >
                  ดูรายชื่อ <ArrowRight aria-hidden className="size-4" />
                </Link>
              </div>
              <div
                aria-hidden
                className="mt-4 flex h-2.5 w-full gap-0.5 overflow-hidden rounded-full bg-slate-100"
              >
                {ORDER.filter((s) => c[s] > 0).map((s) => (
                  <span key={s} className={BAR[s]} style={{ width: `${(c[s] / total) * 100}%` }} />
                ))}
              </div>
              <ul className="m-0 mt-4 grid list-none grid-cols-5 gap-2 p-0">
                {ORDER.map((s) => {
                  const m = STATUS_META[s];
                  const I = m.icon;
                  return (
                    <li key={s}>
                      <Link
                        href={`/dashboard/elders?f=${s}`}
                        className="flex h-full flex-col items-center gap-1 rounded-xl bg-slate-50 px-1 py-2.5 text-center hover:bg-slate-100"
                      >
                        <I aria-hidden className={`size-4 ${c[s] ? m.text : "text-slate-300"}`} />
                        <span
                          className={`text-[20px] font-bold leading-none tabular-nums ${c[s] ? "text-ink" : "text-slate-300"}`}
                        >
                          {c[s]}
                        </span>
                        <span className="text-[12px] leading-tight text-ink-muted">{m.label}</span>
                      </Link>
                    </li>
                  );
                })}
              </ul>
            </section>
          )}
          <SchedulePanel items={data.schedule} />
        </div>
      </div>

      <div className={`mt-5 flex flex-col gap-5 ${pad}`}>
        <FamilyPanel items={data.family_unlinked} />
        {weekly && <WeeklyFollowUpsPanel data={weekly} />}
        <AreaTrendPanel trend={data.trend} />
      </div>
    </div>
  );
}
