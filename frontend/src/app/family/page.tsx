// /family — the family's (ลูกหลาน) dashboard, opened from the LINE rich menu via LIFF.
// Only the elders this LINE is linked to. Family-safe view (CLAUDE.md §0, §8, §00.2): status,
// the family summary, "วันนี้เล่าว่า…", medicine taken or not — never 2Q/9Q, risk reasons,
// transcript evidence or text, the อสม. summary, mood or medicine names.
// ?elder=<id> picks the elder when several are linked · ?day=YYYY-MM-DD opens that day.
import {
  Bot,
  Brain,
  CalendarClock,
  MessageCircleHeart,
  MessageCircleQuestion,
  Phone,
  Pill,
  Settings,
  UserRound,
  Users,
} from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { cookies } from "next/headers";

import { STATUS_META } from "@/components/Badge";
import { SiteFooter, SiteHeader } from "@/components/SiteChrome";
import { ApiError, getFamilyDashboard, getFamilyQuestion } from "@/lib/api";
import { FAMILY_COOKIE } from "@/lib/constants";
import { formatThaiDate, formatThaiTime, formatThaiWeekday } from "@/lib/format";
import type { ElderStatus, FamilyDashboard, FamilyDay, FamilyElder, FamilyLevel } from "@/lib/types";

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

const card = "rounded-3xl border border-line bg-white p-5 shadow-sm";
const action =
  "flex min-h-14 items-center gap-3 rounded-2xl border border-line bg-white px-4 py-3 text-left text-[17px] font-semibold text-brand-900 shadow-sm";

function LevelBadge({ level }: { level: Level }) {
  const { label, status } = LEVEL[level];
  const m = STATUS_META[status];
  const Icon = m.icon;
  return (
    <span
      className={`inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border px-3 py-1 text-base font-semibold ${m.pill}`}
    >
      <Icon aria-hidden className="size-4" /> {label}
    </span>
  );
}

function med(d: FamilyDay): string {
  if (d.med_taken === true) return "กินยาแล้ว";
  if (d.med_taken === false) return "ยังไม่ได้กินยา";
  return "วันนี้ไม่ได้คุยเรื่องยา";
}

const isCall = (d: FamilyElder["days"][number]): d is FamilyDay => d.level !== "none";

export default async function FamilyPage({
  searchParams,
}: {
  searchParams: Promise<{ elder?: string; day?: string }>;
}) {
  const sp = await searchParams;
  const liffId = process.env.LIFF_ID ?? "";
  let data: FamilyDashboard | null = null;
  let question: string | null = null;
  let picked: FamilyElder | undefined;
  if ((await cookies()).has(FAMILY_COOKIE)) {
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
    <div className="theme-public flex flex-1 flex-col">
      <SiteHeader />
      <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col gap-5 px-4 py-5">
        <h1 className="m-0 text-[26px] font-bold leading-tight text-brand-900">
          ข้อมูลผู้สูงอายุของครอบครัว
        </h1>
        {data && data.elders.length > 1 && (
          <nav aria-label="เลือกผู้สูงอายุ" className="flex flex-wrap gap-2">
            {data.elders.map((e) => (
              <Link
                key={e.elder.id}
                href={`/family?elder=${encodeURIComponent(e.elder.id)}`}
                aria-current={e.elder.id === picked?.elder.id ? "page" : undefined}
                className={`inline-flex min-h-12 items-center gap-2 rounded-full border px-4 text-[17px] font-semibold ${
                  e.elder.id === picked?.elder.id
                    ? "border-brand-600 bg-brand-600 text-white"
                    : "border-line bg-white text-ink"
                }`}
              >
                {e.elder.name}
              </Link>
            ))}
          </nav>
        )}
        {data ? (
          picked ? (
            <ElderDashboard data={picked} day={sp.day} question={question} />
          ) : (
            <p className={card}>ยังไม่มีผู้สูงอายุที่เชื่อมกับ LINE นี้</p>
          )
        ) : liffId ? (
          <FamilyLiffLogin liffId={liffId} />
        ) : (
          <p className="rounded-2xl bg-slate-100 p-4 text-ink-muted">
            หน้านี้เปิดได้จากเมนู &quot;ข้อมูลผู้สูงอายุ&quot; ใน LINE หลานโทรหาเท่านั้น
          </p>
        )}
        <p className="m-0 text-sm text-ink-muted">
          สรุปสร้างโดย AI ใช้ประกอบการดูแล ไม่ใช่การวินิจฉัย · สถานะ &quot;ปกติ&quot;
          หมายถึงไม่พบสัญญาณผิดปกติในสาย ไม่ได้ยืนยันว่าปลอดภัย
        </p>
      </main>
      <SiteFooter />
    </div>
  );
}

function ElderDashboard({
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
  const isToday = shown !== null && shown === data.today;

  return (
    <section aria-labelledby="elder-name" className="flex flex-col gap-5">
      {/* Today first: status, last call, the family summary, "วันนี้เล่าว่า…" */}
      <div className={`${card} flex flex-col gap-3`}>
        <div className="flex flex-wrap items-center gap-3">
          <span className="flex size-14 shrink-0 items-center justify-center rounded-full bg-brand-50 text-brand-900">
            <UserRound aria-hidden className="size-7" />
          </span>
          <div className="min-w-0 flex-1">
            <h2 id="elder-name" className="m-0 break-words text-[22px] font-bold text-ink">
              {elder.name}
            </h2>
            <p className="m-0 text-[16px] text-ink-muted">อายุ {elder.age} ปี</p>
          </div>
          <LevelBadge level={data.status} />
        </div>
        <p className="m-0 text-[17px] text-ink-muted">
          {data.last_call_at
            ? `โทรล่าสุด ${formatThaiWeekday(data.last_call_at)} ${formatThaiDate(data.last_call_at)} ${formatThaiTime(data.last_call_at)} น.`
            : "ยังไม่มีสายแรก"}
        </p>
        {data.status === "red" && (
          <p className="m-0 rounded-2xl bg-danger-bg p-3 text-[17px] font-semibold text-red-800">
            ผู้ช่วย AI แนะนำให้โทร 1669 แล้ว ระบบไม่สามารถเรียกรถพยาบาลหรือยืนยันอาการได้
            กรุณาติดต่อทันที ·{" "}
            <a href="tel:1669" className="underline">
              โทร 1669
            </a>
          </p>
        )}
        {shown ? (
          <DaySummary d={shown} title={isToday ? "วันนี้" : undefined} />
        ) : (
          <p className="m-0 text-[17px] text-ink">วันนี้ยังไม่มีสาย น้องหลานโทรตามเวลา {elder.call_time} น.</p>
        )}
      </div>

      {/* 7 days, one dot per day; a dot opens that day's summary */}
      <div className={`${card} flex flex-col gap-3`}>
        <h3 className="m-0 text-[19px] font-bold text-ink">7 วันล่าสุด</h3>
        <ol className="m-0 grid list-none grid-cols-7 gap-1 p-0">
          {[...data.days].reverse().map((d) => {
            const { label, status } = LEVEL[d.level];
            const meta = STATUS_META[status];
            const Icon = meta.icon;
            const selected = shown !== null && d.date === shown.date;
            const dot = (
              <span
                className={`flex size-10 items-center justify-center rounded-full ${
                  d.level === "none" ? "border border-dashed border-line bg-white text-ink-muted" : meta.solid
                } ${selected ? "ring-4 ring-brand-600/40" : ""}`}
              >
                <Icon aria-hidden className="size-4" />
              </span>
            );
            const caption = (
              <span className="text-[13px] leading-tight text-ink-muted">
                {formatThaiWeekday(`${d.date}T12:00:00+07:00`).replace("วัน", "")}
              </span>
            );
            return (
              <li key={d.date} className="flex flex-col items-center gap-1">
                {isCall(d) ? (
                  <Link
                    href={`/family?${q}&day=${d.date}`}
                    aria-label={`${formatThaiDate(d.started_at)} ${label}`}
                    aria-current={selected ? "date" : undefined}
                    className="flex flex-col items-center gap-1"
                  >
                    {dot}
                    {caption}
                  </Link>
                ) : (
                  <span className="flex flex-col items-center gap-1" title={label}>
                    {dot}
                    {caption}
                    <span className="sr-only">{label}</span>
                  </span>
                )}
              </li>
            );
          })}
        </ol>
        <p className="m-0 text-sm text-ink-muted">แตะจุดสีเพื่อดูสรุปของวันนั้น</p>
      </div>

      {/* What the family can do */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <a href="#ask" className={action}>
          <MessageCircleQuestion aria-hidden className="size-6 shrink-0 text-brand-600" />
          ฝากเรื่องให้ถาม
        </a>
        <Link href={`/family/memories?${q}`} className={action}>
          <Brain aria-hidden className="size-6 shrink-0 text-brand-600" />
          น้องหลานจำอะไรได้บ้าง
        </Link>
        <Link href={`/family/settings?${q}`} className={action}>
          <Settings aria-hidden className="size-6 shrink-0 text-brand-600" />
          ตั้งค่าน้องหลาน
        </Link>
        <a href={`tel:${elder.phone}`} className={action}>
          <Phone aria-hidden className="size-6 shrink-0 text-brand-600" />
          โทรหา{elder.name}
        </a>
      </div>

      <div id="ask">
        <AskQuestion elderId={elder.id} elderName={elder.name} today={question} />
      </div>

      <div className={`${card} flex flex-col gap-3`}>
        <h3 className="m-0 text-[19px] font-bold text-ink">ข้อมูลการดูแล</h3>
        <dl className="m-0 grid gap-2 text-[17px]">
          <Info icon={CalendarClock} label="เวลาโทร" value={`${elder.call_time} น.`} />
          <Info
            icon={Pill}
            label="เวลาเตือนยา"
            value={elder.med_times.length ? `${elder.med_times.join(", ")} น.` : "ไม่มีตารางยา"}
          />
          {osm && <Info icon={Users} label="อสม. ที่ดูแล" value={`${osm.name} ${osm.tambon}`} />}
        </dl>
        <p className="m-0 text-sm text-ink-muted">น้องหลานไม่แนะนำยาหรือขนาดยา</p>
      </div>
    </section>
  );
}

function DaySummary({ d, title }: { d: FamilyDay; title?: string }) {
  return (
    <article className="flex flex-col gap-2 rounded-2xl bg-brand-50 p-4" aria-live="polite">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="m-0 text-[17px] font-semibold text-ink">
          {title ?? `${formatThaiWeekday(d.started_at)} ${formatThaiDate(d.started_at)}`} ·{" "}
          {formatThaiTime(d.started_at)} น.
        </p>
        <LevelBadge level={d.level} />
      </div>
      {d.summary && <p className="m-0 text-[18px] leading-relaxed text-ink">{d.summary}</p>}
      {d.good_moment && (
        <p className="m-0 flex items-start gap-2 rounded-xl bg-white p-3 text-[17px] text-ink">
          <MessageCircleHeart aria-hidden className="mt-0.5 size-5 shrink-0 text-brand-600" />
          <span>วันนี้เล่าว่า… {d.good_moment}</span>
        </p>
      )}
      <p className="m-0 flex flex-wrap items-center gap-x-4 gap-y-1 text-[15px] text-ink-muted">
        {d.level !== "unreachable" && (
          <span className="flex items-center gap-1.5">
            <Pill aria-hidden className="size-4" /> {med(d)}
          </span>
        )}
        {d.ai_summary && (
          <span className="flex items-center gap-1.5">
            <Bot aria-hidden className="size-4" /> สรุปโดย AI
          </span>
        )}
      </p>
    </article>
  );
}

function Info({ icon: Icon, label, value }: { icon: typeof Phone; label: string; value: string }) {
  return (
    <div className="flex flex-wrap items-center gap-x-3">
      <dt className="flex items-center gap-2 text-ink-muted">
        <Icon aria-hidden className="size-4" /> {label}
      </dt>
      <dd className="m-0 font-semibold text-ink">{value}</dd>
    </div>
  );
}
