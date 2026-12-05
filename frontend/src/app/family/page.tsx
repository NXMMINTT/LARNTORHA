// /family — the family's (ลูกหลาน) dashboard, opened from the LINE rich menu via LIFF.
// Only the elders this LINE is linked to. Family-safe view (CLAUDE.md §0, §8, §00.2): status,
// the family summary, "วันนี้เล่าว่า…", medicine taken or not — never 2Q/9Q, risk reasons,
// transcript evidence or text, the อสม. summary, mood or medicine names.
// ?elder=<id> picks the elder when several are linked · ?day=YYYY-MM-DD opens that day.
// Look (user decision 2026-12-05): the same layout as the อสม. per-person page
// (/dashboard/elders/[id]): profile hero → AI note → stat tiles → latest summary, trend and
// history (left) · what the family can do and the care details (right). Only the family's own
// elder, and only what the family may see (no reasons, quotes, mood, follow-up log).
import {
  Bot,
  Brain,
  CalendarClock,
  CalendarDays,
  ChevronRight,
  MessageCircleHeart,
  Phone,
  PhoneCall,
  Pill,
  Settings,
  ShieldCheck,
  Users,
  type LucideIcon,
} from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import type { ReactNode } from "react";

import { STATUS_META, StatusDot, Tag } from "@/components/Badge";
import { ElderAvatar } from "@/components/console/ElderAvatar";
import { FamilyShell } from "@/components/family/FamilyShell";
import { ApiError, getFamilyDashboard, getFamilyQuestion } from "@/lib/api";
import { FAMILY_COOKIE, PLANS } from "@/lib/constants";
import { jakarta, sarabun } from "@/lib/fonts";
import { formatThaiDate, formatThaiTime, formatThaiWeekday } from "@/lib/format";
import type {
  ElderStatus,
  FamilyDashboard,
  FamilyDay,
  FamilyElder,
  FamilyLevel,
} from "@/lib/types";

import { AskQuestion } from "./AskQuestion";
import { FamilyLiffLogin } from "./FamilyLiffLogin";

export const metadata: Metadata = { title: "ข้อมูลผู้สูงอายุของครอบครัว", robots: { index: false } };

type Level = FamilyLevel | "pending" | "none";
const LEVEL: Record<Level, { label: string; status: ElderStatus }> = {
  green: { label: "ปกติ", status: "green" },
  followup: { label: "ควรติดตาม", status: "yellow" },
  unreachable: { label: "ยังติดต่อไม่ได้", status: "unreachable" },
  red: { label: "เร่งด่วน", status: "red" },
  pending: { label: "รอสายแรก", status: "pending" },
  none: { label: "ไม่มีสาย", status: "pending" },
};
const DAY_LEVELS = ["red", "followup", "unreachable", "green"] as const;
// Family pages a LINE link may open through the LIFF endpoint (liff.state), never anything else
const LIFF_PAGES = ["/settings", "/memories", "/daily"];
const DAY_LABEL: Record<(typeof DAY_LEVELS)[number], string> = {
  red: "เร่งด่วน",
  followup: "ควรติดตาม",
  unreachable: "ไม่รับสาย",
  green: "ไม่พบสิ่งผิดปกติ",
};

const section = "border-t border-slate-200";
const shortWeekday = new Intl.DateTimeFormat("th-TH", { weekday: "short", timeZone: "UTC" });
const dayOfMonth = new Intl.DateTimeFormat("th-TH", { day: "numeric", timeZone: "UTC" });

const isCall = (d: FamilyElder["days"][number]): d is FamilyDay => d.level !== "none";

function med(d: FamilyDay): string {
  if (d.med_taken === true) return "กินยาแล้ว";
  if (d.med_taken === false) return "ยังไม่ได้กินยา";
  return "วันนี้ไม่ได้คุยเรื่องยา";
}

function LevelBadge({ level }: { level: Level }) {
  const { label, status } = LEVEL[level];
  const m = STATUS_META[status];
  const I = m.icon;
  return (
    <span
      className={`inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border px-3 py-0.5 text-sm font-semibold ${m.pill}`}
    >
      <I aria-hidden className="size-3.5" strokeWidth={2.5} /> {label}
    </span>
  );
}

export default async function FamilyPage({
  searchParams,
}: {
  searchParams: Promise<{ elder?: string; day?: string; "liff.state"?: string }>;
}) {
  const sp = await searchParams;
  const liffId = process.env.LIFF_ID ?? "";
  let data: FamilyDashboard | null = null;
  let question: string | null = null;
  let picked: FamilyElder | undefined;
  const signedIn = (await cookies()).has(FAMILY_COOKIE);
  // liff.line.me/<id>/settings opens /family?liff.state=/settings. Signed out, the LIFF SDK moves
  // on by itself (FamilyLiffLogin); signed in, the SDK never loads here, so go on from the server.
  const state = sp["liff.state"];
  if (signedIn && state && LIFF_PAGES.includes(state.split(/[?#]/)[0])) {
    redirect(`/family${state.split("#")[0]}`);
  }
  if (signedIn) {
    try {
      data = await getFamilyDashboard();
      picked = data.elders.find((e) => e.elder.id === sp.elder) ?? data.elders[0];
      if (picked) {
        question = (await getFamilyQuestion(picked.elder.id).catch(() => ({ text: null }))).text;
      }
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 401)) throw e;
    }
  }

  return (
    <div
      className={`theme-console ${jakarta.variable} ${sarabun.variable} flex min-h-screen flex-col bg-white text-ink antialiased`}
    >
      <FamilyShell nav={Boolean(data && picked)} elderId={picked?.elder.id}>
        <main className="mx-auto flex w-full max-w-7xl flex-1 flex-col gap-6 px-4 py-6 sm:px-6 lg:px-10 lg:py-8">
          {data && data.elders.length > 1 && (
            <nav aria-label="เลือกผู้สูงอายุ" className="flex flex-wrap gap-2">
              {data.elders.map((e) => {
                const on = e.elder.id === picked?.elder.id;
                return (
                  <Link
                    key={e.elder.id}
                    href={`/family?elder=${encodeURIComponent(e.elder.id)}`}
                    aria-current={on ? "page" : undefined}
                    className={`inline-flex min-h-11 items-center gap-2 rounded-full border px-4 text-[16px] font-semibold ${
                      on
                        ? "border-brand-600 bg-brand-600 text-white"
                        : "border-line bg-white text-ink"
                    }`}
                  >
                    {e.elder.name}
                  </Link>
                );
              })}
            </nav>
          )}
          {data && picked ? (
            <ElderView data={picked} day={sp.day} question={question} />
          ) : (
            <>
              <h1 className="m-0 text-2xl font-bold text-ink sm:text-3xl">ข้อมูลผู้สูงอายุของครอบครัว</h1>
              {data ? (
                <p className="m-0 rounded-2xl bg-slate-50 p-5">ยังไม่มีผู้สูงอายุที่เชื่อมกับ LINE นี้</p>
              ) : liffId ? (
                <FamilyLiffLogin liffId={liffId} />
              ) : (
                <p className="m-0 rounded-2xl bg-slate-100 p-4 text-ink-muted">
                  หน้านี้เปิดได้จากเมนู &quot;ข้อมูลผู้สูงอายุ&quot; ใน LINE หลานโทรหาเท่านั้น
                </p>
              )}
            </>
          )}
        </main>
      </FamilyShell>
    </div>
  );
}

function ElderView({
  data,
  day,
  question,
}: {
  data: FamilyElder;
  day?: string;
  question: string | null;
}) {
  const { elder, osm } = data;
  const q = `elder=${encodeURIComponent(elder.id)}`;
  const calls = data.days.filter(isCall);
  const shown = calls.find((d) => d.date === day) ?? data.today ?? calls[0] ?? null;
  const latest = data.today ?? calls[0] ?? null;
  const isLatest = shown !== null && shown.date === latest?.date;
  const history = calls.filter((d) => d.date !== shown?.date);
  const status = LEVEL[data.status].status;
  const plan = PLANS.find((p) => p.id === elder.plan);

  // 7-day figures, from the family view of the calls (no mood, no reasons)
  const answered = calls.filter((d) => d.level !== "unreachable");
  const medKnown = calls.filter((d) => d.med_taken !== null);
  const medYes = medKnown.filter((d) => d.med_taken === true).length;
  const levelCount = (l: FamilyLevel) => calls.filter((d) => d.level === l).length;

  return (
    <>
      {/* ---------------------------------------------------------- profile hero */}
      <header className="flex flex-col justify-between gap-6 border-b border-slate-200 pb-6 lg:flex-row lg:items-center">
        <div className="flex min-w-0 items-start gap-4 sm:items-center">
          <span className="relative shrink-0">
            <ElderAvatar name={elder.name} status={status} className="size-20 sm:size-24" />
            <span className="absolute -bottom-1 -right-1 rounded-full ring-4 ring-white">
              <StatusDot status={status} size="size-8" iconSize="size-4" />
            </span>
          </span>
          <div className="flex min-w-0 flex-col gap-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="m-0 text-2xl font-bold text-ink sm:text-3xl">{elder.name}</h1>
              <span className="rounded-full bg-slate-100 px-3 py-0.5 text-sm font-medium text-ink-muted">
                อายุ {elder.age} ปี
              </span>
              <LevelBadge level={data.status} />
            </div>
            <p className="m-0 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-ink-muted">
              <span className="flex items-center gap-1.5">
                <PhoneCall aria-hidden className="size-4 text-brand-600" />
                {data.last_call_at
                  ? `สายล่าสุด ${formatThaiWeekday(data.last_call_at)} ${formatThaiDate(data.last_call_at)} ${formatThaiTime(data.last_call_at)} น.`
                  : "ยังไม่มีสายแรก"}
              </span>
              {osm && (
                <span className="flex items-center gap-1.5">
                  <Users aria-hidden className="size-4 text-brand-600" />
                  อสม. ที่ดูแล: {osm.name}
                </span>
              )}
            </p>
          </div>
        </div>
        <div className="flex shrink-0 flex-col gap-2 rounded-2xl bg-slate-50 p-4 text-sm lg:w-64">
          <span className="flex items-center gap-2 font-semibold text-ink">
            <CalendarClock aria-hidden className="size-4 text-brand-600" /> น้องหลานโทรทุก{" "}
            {elder.call_time} น.
          </span>
          {plan && (
            <span className="text-ink-muted">
              แพ็กเกจ{plan.name} · {plan.detail}
            </span>
          )}
        </div>
      </header>

      <p className="m-0 flex items-start gap-2 rounded-2xl bg-brand-50 px-4 py-3 text-sm text-brand-900">
        <Bot aria-hidden className="mt-0.5 size-4 shrink-0" />
        สรุปสร้างโดย AI (Amazon Bedrock) ใช้ประกอบการดูแล ไม่ใช่การวินิจฉัย · สถานะ &quot;ปกติ&quot;
        หมายถึงไม่พบสัญญาณผิดปกติในสาย ไม่ได้ยืนยันว่าปลอดภัย
      </p>

      {data.status === "red" && (
        <div
          role="alert"
          className="flex flex-col gap-3 rounded-2xl bg-danger-bg p-5 text-red-900 sm:flex-row sm:items-center"
        >
          <p className="m-0 flex-1 font-semibold">
            ผู้ช่วย AI แนะนำให้โทร 1669 แล้ว ระบบไม่สามารถเรียกรถพยาบาลหรือยืนยันอาการได้ กรุณาติดต่อทันที
          </p>
          <div className="flex flex-wrap gap-2">
            <a
              href="tel:1669"
              className="inline-flex min-h-11 items-center gap-2 rounded-full bg-danger px-5 font-bold text-white"
            >
              <Phone aria-hidden className="size-4" /> โทร 1669
            </a>
            <a
              href={`tel:${elder.phone}`}
              className="inline-flex min-h-11 items-center gap-2 rounded-full border border-danger/40 bg-white px-5 font-bold text-red-900"
            >
              <Phone aria-hidden className="size-4" /> โทรหา{elder.name}
            </a>
          </div>
        </div>
      )}

      {/* ---------------------------------------------------------- stat tiles */}
      <section
        aria-label="ภาพรวม 7 วัน"
        className="grid gap-px border-y border-slate-200 bg-slate-200 sm:grid-cols-3"
      >
        <StatTile icon={Pill} label="การกินยา (7 วัน)">
          {medKnown.length === 0 ? (
            <>
              <Big>—</Big>
              <p className="m-0 text-sm text-ink-muted">ยังไม่ได้คุยเรื่องยา</p>
            </>
          ) : (
            <>
              <Big>
                {medYes}
                <span className="text-lg font-semibold text-ink-muted">/{medKnown.length} วัน</span>
              </Big>
              <p className="m-0 text-sm text-ink-muted">ตอบว่ากินยาแล้ว จากวันที่ได้ถาม</p>
              <div
                className="h-2 overflow-hidden rounded-full bg-slate-100"
                role="img"
                aria-label={`กินยา ${medYes} จาก ${medKnown.length} วัน`}
              >
                <div
                  className="h-full rounded-full bg-brand-600"
                  style={{ width: `${(medYes / medKnown.length) * 100}%` }}
                />
              </div>
            </>
          )}
        </StatTile>

        <StatTile icon={Phone} label="รับสาย (7 วัน)">
          <Big>
            {answered.length}
            <span className="text-lg font-semibold text-ink-muted">/{calls.length} วัน</span>
          </Big>
          <p className="m-0 text-sm text-ink-muted">
            {calls.length === 0
              ? "ยังไม่มีสาย"
              : calls.length - answered.length > 0
                ? `ไม่รับสาย ${calls.length - answered.length} วัน`
                : "รับสายครบทุกวันที่โทร"}
          </p>
        </StatTile>

        <StatTile icon={ShieldCheck} label="ระดับรายวัน (7 วัน)">
          <ul className="m-0 flex list-none flex-col gap-1 p-0 text-sm">
            {DAY_LEVELS.map((l) => {
              const s = LEVEL[l].status;
              const I = STATUS_META[s].icon;
              return (
                <li key={l} className="flex items-center justify-between gap-2">
                  <span className="flex items-center gap-1.5 text-ink">
                    <I aria-hidden className={`size-4 ${STATUS_META[s].text}`} />
                    {DAY_LABEL[l]}
                  </span>
                  <b className="text-ink">{levelCount(l)} วัน</b>
                </li>
              );
            })}
          </ul>
        </StatTile>
      </section>

      {/* ---------------------------------------------------------- main grid */}
      <div className="grid items-start gap-x-10 gap-y-8 lg:grid-cols-12">
        <div className="flex min-w-0 flex-col gap-8 lg:col-span-8">
          <section
            id="today"
            aria-labelledby="latest-title"
            className={`${section} flex scroll-mt-4 flex-col gap-4 pt-5`}
          >
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line pb-3">
              <h2 id="latest-title" className="m-0 text-lg font-bold text-ink">
                {isLatest || !shown ? "สรุปสายล่าสุด" : "สรุปสายวันที่เลือก"}
              </h2>
              {shown && (
                <span className="flex flex-wrap items-center gap-2">
                  <span className="rounded-full bg-slate-100 px-3 py-1 text-sm text-ink-muted">
                    {formatThaiDate(shown.started_at)} · {formatThaiTime(shown.started_at)} น.
                  </span>
                  <LevelBadge level={shown.level} />
                </span>
              )}
            </div>
            {shown ? (
              <DayBody d={shown} />
            ) : (
              <p className="m-0 text-ink-muted">ยังไม่มีสาย น้องหลานโทรตามเวลา {elder.call_time} น.</p>
            )}
          </section>

          <TrendStrip data={data} q={q} shown={shown?.date ?? null} />

          {history.length > 0 && (
            <section aria-labelledby="history-title" className="flex flex-col gap-3">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <h2 id="history-title" className="m-0 text-lg font-bold text-ink">
                  สรุปการโทรย้อนหลัง
                </h2>
                <p className="m-0 text-[14px] text-ink-muted">แตะวันเพื่อดูสรุปของวันนั้น</p>
              </div>
              <ol className="m-0 list-none divide-y divide-line overflow-hidden rounded-2xl border border-line bg-white p-0">
                {history.map((d) => (
                  <li key={d.date}>
                    <Link
                      href={`/family?${q}&day=${d.date}#today`}
                      className="group flex items-center gap-3 px-4 py-3 transition hover:bg-slate-50"
                    >
                      <StatusDot status={LEVEL[d.level].status} size="size-8" iconSize="size-4" />
                      <span className="min-w-0 flex-1">
                        <span className="flex flex-wrap items-center gap-x-2 text-[15px] font-semibold text-ink">
                          {formatThaiWeekday(d.started_at)} {formatThaiDate(d.started_at)}
                          <span className="font-normal text-ink-muted">
                            {formatThaiTime(d.started_at)} น. · {LEVEL[d.level].label}
                          </span>
                        </span>
                        {d.summary && (
                          <span className="mt-0.5 line-clamp-1 block text-[14px] text-ink-muted">
                            {d.summary}
                          </span>
                        )}
                      </span>
                      <ChevronRight
                        aria-hidden
                        className="size-4 shrink-0 text-ink/30 transition group-hover:translate-x-0.5"
                      />
                    </Link>
                  </li>
                ))}
              </ol>
            </section>
          )}
        </div>

        {/* right column */}
        <aside className="flex min-w-0 flex-col gap-8 lg:col-span-4">
          <div id="ask" className="scroll-mt-4">
            <AskQuestion elderId={elder.id} elderName={elder.name} today={question} />
          </div>

          <SideCard icon={Users} title="สำหรับครอบครัว">
            <ul className="m-0 list-none divide-y divide-line overflow-hidden rounded-2xl border border-line p-0">
              <Action href={`/family/daily?${q}`} icon={CalendarDays} label="สรุปรายวัน" />
              <Action href={`/family/memories?${q}`} icon={Brain} label="น้องหลานจำอะไรได้บ้าง" />
              <Action
                href={`/family/settings?${q}`}
                icon={Settings}
                label="ตั้งค่าการแจ้งเตือนและน้องหลาน"
              />
              <Action href={`tel:${elder.phone}`} icon={Phone} label={`โทรหา${elder.name}`} />
            </ul>
          </SideCard>

          <SideCard icon={CalendarClock} title="ข้อมูลการดูแล">
            <ul className="m-0 flex list-none flex-col gap-2 p-0">
              <Row label="เวลาโทร" value={`${elder.call_time} น.`} />
              <Row
                label="เวลาเตือนยา"
                value={elder.med_times.length ? `${elder.med_times.join(", ")} น.` : "ไม่มีตารางยา"}
              />
              <Row label="อสม. ที่ดูแล" value={osm ? `${osm.name} ${osm.tambon}` : "ไม่มี อสม. ประจำ"} />
            </ul>
            <p className="m-0 text-xs text-ink-muted">
              น้องหลานถามว่ากินยาแล้วหรือยัง ไม่แนะนำยาหรือขนาดยา
            </p>
          </SideCard>

          <div className="flex flex-col gap-2 rounded-3xl bg-danger-bg p-5 text-red-900">
            <b>เหตุฉุกเฉิน</b>
            <p className="m-0 text-sm">ระบบไม่ได้เรียกรถพยาบาลเอง หากพบอาการอันตรายให้โทร</p>
            <a
              href="tel:1669"
              className="inline-flex min-h-11 items-center justify-center rounded-full bg-danger px-5 font-bold text-white"
            >
              โทร 1669
            </a>
          </div>
        </aside>
      </div>
    </>
  );
}

// ------------------------------------------------------------------ pieces

function Big({ children }: { children: ReactNode }) {
  return <p className="m-0 text-4xl font-extrabold leading-none text-ink">{children}</p>;
}

function StatTile({
  icon: I,
  label,
  children,
}: {
  icon: LucideIcon;
  label: string;
  children: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-3 bg-white p-5">
      <span className="flex items-center justify-between gap-2">
        <span className="text-sm font-semibold text-ink-muted">{label}</span>
        <span className="flex size-9 items-center justify-center rounded-full bg-brand-50 text-brand-600">
          <I aria-hidden className="size-4" />
        </span>
      </span>
      {children}
    </div>
  );
}

function SideCard({
  icon: I,
  title,
  children,
}: {
  icon: LucideIcon;
  title: string;
  children: ReactNode;
}) {
  return (
    <section className={`${section} flex flex-col gap-3 pt-5`}>
      <h2 className="m-0 flex items-center gap-2 text-lg font-bold text-ink">
        <I aria-hidden className="size-5 text-brand-600" /> {title}
      </h2>
      {children}
    </section>
  );
}

function DayBody({ d }: { d: FamilyDay }) {
  return (
    <div className="flex flex-col gap-3" aria-live="polite">
      {d.summary ? (
        <p className="m-0 text-[18px] leading-relaxed text-ink">{d.summary}</p>
      ) : (
        <p className="m-0 text-ink-muted">ไม่มีสรุปของสายนี้</p>
      )}
      {d.good_moment && (
        <p className="m-0 flex items-start gap-2 rounded-2xl bg-slate-50 px-4 py-3 text-[17px] text-ink">
          <MessageCircleHeart aria-hidden className="mt-0.5 size-5 shrink-0 text-brand-600" />
          <span>วันนี้เล่าว่า… {d.good_moment}</span>
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        {d.level !== "unreachable" && (
          <Tag icon={Pill} tone={d.med_taken === false ? "danger" : d.med_taken ? "ok" : "neutral"}>
            {med(d)}
          </Tag>
        )}
        {d.ai_summary && (
          <Tag icon={Bot} tone="brand">
            สรุปโดย AI
          </Tag>
        )}
      </div>
    </div>
  );
}

/** 7 columns, oldest → newest; a day with a call opens its summary. */
function TrendStrip({ data, q, shown }: { data: FamilyElder; q: string; shown: string | null }) {
  return (
    <section aria-labelledby="trend-title" className={`${section} flex flex-col gap-4 pt-5`}>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="trend-title" className="m-0 text-lg font-bold text-ink">
          แนวโน้ม 7 วัน
        </h2>
        <span className="text-sm text-ink-muted">ระดับรายวัน จากเก่าไปใหม่ · แตะวันเพื่อดูสรุป</span>
      </div>
      <ol className="m-0 grid list-none grid-cols-7 gap-y-4 p-0">
        {[...data.days].reverse().map((d) => {
          const { label, status } = LEVEL[d.level];
          const when = new Date(`${d.date}T00:00:00Z`);
          const selected = d.date === shown;
          const inner = (
            <>
              {isCall(d) ? (
                <span
                  className={`rounded-full ${selected ? "ring-4 ring-brand-600/30 ring-offset-2" : ""}`}
                >
                  <StatusDot status={status} size="size-9" iconSize="size-4" />
                </span>
              ) : (
                <span
                  aria-hidden
                  className="block size-9 rounded-full border-2 border-dashed border-line"
                />
              )}
              <span aria-hidden className="text-center text-xs leading-tight text-ink-muted">
                {shortWeekday.format(when)}
                <br />
                <b className="text-ink">{dayOfMonth.format(when)}</b>
              </span>
              <span className="sr-only">{`${formatThaiDate(d.date)}: ${label}`}</span>
            </>
          );
          return (
            <li
              key={d.date}
              title={`${formatThaiDate(d.date)}: ${label}`}
              className="flex justify-center"
            >
              {isCall(d) ? (
                <Link
                  href={`/family?${q}&day=${d.date}#today`}
                  aria-current={selected ? "date" : undefined}
                  className="flex flex-col items-center gap-1.5 rounded-xl p-1 hover:bg-slate-50"
                >
                  {inner}
                </Link>
              ) : (
                <span className="flex flex-col items-center gap-1.5 p-1">{inner}</span>
              )}
            </li>
          );
        })}
      </ol>
      <ul
        aria-hidden
        className="m-0 flex list-none flex-wrap gap-x-4 gap-y-1 border-t border-line p-0 pt-3 text-sm text-ink-muted"
      >
        {DAY_LEVELS.map((l) => (
          <li key={l} className="flex items-center gap-1.5">
            <StatusDot status={LEVEL[l].status} size="size-4" iconSize="size-2.5" /> {DAY_LABEL[l]}
          </li>
        ))}
        <li className="flex items-center gap-1.5">
          <span className="block size-4 rounded-full border-2 border-dashed border-line" /> ไม่มีสาย
        </li>
      </ul>
    </section>
  );
}

function Action({ href, icon: I, label }: { href: string; icon: LucideIcon; label: string }) {
  return (
    <li>
      <a
        href={href}
        className="group flex min-h-12 items-center gap-3 px-4 py-2.5 font-semibold text-ink transition hover:bg-slate-50"
      >
        <I aria-hidden className="size-5 shrink-0 text-brand-600" />
        <span className="flex-1">{label}</span>
        <ChevronRight
          aria-hidden
          className="size-4 shrink-0 text-ink/30 transition group-hover:translate-x-0.5"
        />
      </a>
    </li>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <li className="flex items-center justify-between gap-3 rounded-2xl bg-slate-50 px-3 py-2">
      <span className="text-ink-muted">{label}</span>
      <span className="text-right font-medium">{value}</span>
    </li>
  );
}
