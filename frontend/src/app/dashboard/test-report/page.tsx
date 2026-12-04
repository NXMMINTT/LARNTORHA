// /dashboard/test-report — user-test days (CLAUDE.md §00.3 phase 5, §00.8): how many calls, how
// long, how fast น้องหลาน answered, which errors happened, and what each call cost. Real data only.
// Redesign 2026-12-03: four plain questions on top (how many / how fast / any problems / cost),
// speed coloured against the ~2 s target (§00.3 phase 1), and one compact row per call whose
// detail opens on tap (no 11-column table).
import {
  ChevronDown,
  CircleCheck,
  Download,
  Gauge,
  PhoneCall,
  TriangleAlert,
  Wallet,
} from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import type { CSSProperties, ReactNode } from "react";

import { RiskBadge } from "@/components/Badge";
import { pageWrap } from "@/components/console/PageHeader";
import { getTestReport } from "@/lib/api";
import { bangkokDateKey, formatThaiDate, formatThaiTime } from "@/lib/format";
import { errorLabel, seconds } from "@/lib/testReport";
import type { TestReportRow } from "@/lib/types";

export const metadata: Metadata = { title: "ผลการทดสอบ", robots: { index: false } };

const DAYS = [1, 7, 30] as const;

/** Speed targets in ms: [good, acceptable]. First sentence ~2 s is the phase-1 goal. */
const TARGET = {
  answer: [1000, 2000],
  first: [2000, 3000],
} as const;

type Tone = "ok" | "warn" | "bad" | "none";

function toneOf(ms: number | null | undefined, [good, fair]: readonly [number, number]): Tone {
  if (ms === null || ms === undefined) return "none";
  return ms <= good ? "ok" : ms <= fair ? "warn" : "bad";
}

const TONE_TEXT: Record<Tone, string> = {
  ok: "text-ok",
  warn: "text-warn",
  bad: "text-danger",
  none: "text-ink-muted",
};
const TONE_DOT: Record<Tone, string> = {
  ok: "bg-ok",
  warn: "bg-warn",
  bad: "bg-danger",
  none: "bg-slate-300",
};
const TONE_LABEL: Record<Tone, string> = {
  ok: "ผ่านเป้า",
  warn: "ช้ากว่าเป้าเล็กน้อย",
  bad: "ช้ากว่าเป้า",
  none: "ไม่ได้วัด",
};

const minutes = (sec: number | null) => (sec === null ? "—" : `${Math.round(sec / 6) / 10}`);
const baht = (v: number | null) => (v === null ? "—" : v.toFixed(2));
const measured = (r: TestReportRow) =>
  r.answer_ms !== null || r.first_ms_avg !== null || r.turns !== null;

export default async function TestReportPage({
  searchParams,
}: {
  searchParams: Promise<{ days?: string }>;
}) {
  const sp = await searchParams;
  const days = DAYS.find((d) => String(d) === sp.days) ?? 7;
  const { summary: s, rows } = await getTestReport(days);
  const voiceRows = rows.filter(measured).length;
  const firstTone = toneOf(s.first_ms_avg, TARGET.first);
  const errorList = Object.entries(s.errors).sort((a, b) => b[1] - a[1]);
  const maxErr = Math.max(1, ...errorList.map(([, n]) => n));
  const cols = columnsFor(rows);
  const byDay = new Map<string, TestReportRow[]>();
  for (const r of rows) {
    const k = bangkokDateKey(r.started_at);
    byDay.set(k, [...(byDay.get(k) ?? []), r]);
  }
  const groups = [...byDay.entries()];

  return (
    <div className={pageWrap}>
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="m-0 text-[26px] font-extrabold text-ink">ผลการทดสอบ</h1>
          <p className="m-0 mt-1 text-[15px] text-ink-muted">
            สายของผู้สูงอายุที่คุณดูแลย้อนหลัง {s.days} วัน · วัดจากสายจริง ไม่มีบทสนทนาหรือผลคัดกรอง
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <nav aria-label="ช่วงเวลา" className="flex rounded-full bg-console-low p-1">
            {DAYS.map((d) => (
              <Link
                key={d}
                href={`/dashboard/test-report?days=${d}`}
                aria-current={d === days ? "page" : undefined}
                className={`inline-flex min-h-11 items-center rounded-full px-4 text-[15px] font-semibold ${
                  d === days ? "bg-white text-ink shadow-sm" : "text-ink-muted hover:text-ink"
                }`}
              >
                {d} วัน
              </Link>
            ))}
          </nav>
          <a
            href={`/dashboard/test-report/csv?days=${days}`}
            className="inline-flex min-h-11 items-center gap-2 rounded-full border border-line bg-white px-4 text-[15px] font-semibold text-ink hover:bg-console-low"
          >
            <Download aria-hidden className="size-4" /> ดาวน์โหลด CSV
          </a>
        </div>
      </header>

      {/* Four questions, one big answer each */}
      <section aria-label="สรุป" className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        <Headline
          icon={<PhoneCall aria-hidden className="size-5" />}
          q="โทรไปกี่สาย"
          value={s.calls}
          unit="สาย"
          note={
            <>
              คุยเฉลี่ย <b className="text-ink">{minutes(s.avg_duration_sec)}</b> นาที/สาย · สายทดสอบ{" "}
              {s.test_calls} สาย
              <br />
              เขียว <b className="text-ink">{s.colors.green}</b> · เหลือง{" "}
              <b className="text-ink">{s.colors.yellow}</b> · แดง{" "}
              <b className="text-ink">{s.colors.red}</b> · มีช่วงฟังไม่ชัด {s.misheard_calls} สาย
              <br />
              แปลงเสียงด้วย Amazon Transcribe {s.stt_calls.transcribe} สาย · Web Speech (สำรอง){" "}
              <b className={s.stt_calls.webspeech ? "text-warn" : "text-ink"}>{s.stt_calls.webspeech}</b>{" "}
              สาย · ไม่ได้วัด {s.stt_calls.unknown} สาย
            </>
          }
        />
        <Headline
          icon={<Gauge aria-hidden className="size-5" />}
          q="น้องหลานตอบเร็วไหม"
          value={s.first_ms_avg === null ? "—" : (s.first_ms_avg / 1000).toFixed(1)}
          unit={s.first_ms_avg === null ? "" : "วินาที"}
          valueClass={TONE_TEXT[firstTone]}
          note={
            s.first_ms_avg === null ? (
              "ยังไม่มีสายที่วัดความเร็วในช่วงนี้"
            ) : (
              <>
                <ToneDot tone={firstTone} /> {TONE_LABEL[firstTone]} · เป้าไม่เกิน 2 วินาทีหลังพูดจบ
              </>
            )
          }
        />
        <Headline
          icon={
            s.calls_with_errors === 0 ? (
              <CircleCheck aria-hidden className="size-5" />
            ) : (
              <TriangleAlert aria-hidden className="size-5" />
            )
          }
          q="มีสายที่สะดุดไหม"
          value={s.calls_with_errors}
          unit="สาย"
          valueClass={s.calls_with_errors === 0 ? "text-ok" : "text-warn"}
          note={
            <>
              AI สรุปไม่สำเร็จ (fallback) <b className="text-ink">{s.ai_fallback}</b> สาย
            </>
          }
        />
        <Headline
          icon={<Wallet aria-hidden className="size-5" />}
          q="ต้นทุนต่อสาย"
          value={baht(s.cost_thb_avg)}
          unit={s.cost_thb_avg === null ? "" : "บาท"}
          note={
            s.cost_thb_total === null ? (
              "ยังไม่มีข้อมูลต้นทุน"
            ) : (
              <>
                รวมทั้งช่วง <b className="text-ink">{baht(s.cost_thb_total)}</b> บาท
              </>
            )
          }
        />
      </section>

      {voiceRows === 0 && errorList.length === 0 ? (
        <p className="m-0 flex items-start gap-2 rounded-xl border border-line px-4 py-3 text-[15px] text-ink-muted">
          <Gauge aria-hidden className="mt-0.5 size-5 shrink-0" />
          <span>
            ยังไม่มีสายที่วัดความเร็วในช่วงนี้ · ความเร็ว ปัญหา และต้นทุน จะขึ้นเมื่อผู้สูงอายุคุยกับน้องหลานผ่านหน้าสายเรียกเข้า
          </span>
        </p>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <section className="border-t border-slate-200 pt-5" aria-label="ความเร็วของน้องหลาน">
            <h2 className="m-0 text-[18px] font-bold text-ink">ความเร็วของน้องหลาน</h2>
            <p className="m-0 mt-1 text-[14px] text-ink-muted">
              วัดได้ {voiceRows} จาก {rows.length} สาย
            </p>
            <dl className="m-0 mt-4 flex flex-col gap-3">
              <SpeedRow
                label="กดรับสาย → ได้ยินเสียงน้องหลาน"
                avg={s.answer_ms_avg}
                p90={s.answer_ms_p90}
                tone={toneOf(s.answer_ms_avg, TARGET.answer)}
                target="เป้า ≤ 1 วิ"
              />
              <SpeedRow
                label="ผู้สูงอายุพูดจบ → น้องหลานเริ่มตอบ"
                avg={s.first_ms_avg}
                p90={s.first_ms_p90}
                tone={firstTone}
                target="เป้า ≤ 2 วิ"
              />
              <SpeedRow
                label="พูดจบ → น้องหลานตอบครบทั้งรอบ"
                avg={s.full_ms_avg}
                p90={null}
                tone="none"
                target="ไม่มีเป้า"
              />
            </dl>
            <p className="m-0 mt-3 text-[13px] text-ink-muted">p90 = 9 ใน 10 ครั้งเร็วกว่าตัวเลขนี้</p>
          </section>

          <section className="border-t border-slate-200 pt-5" aria-label="ปัญหาที่พบ">
            <h2 className="m-0 text-[18px] font-bold text-ink">ปัญหาที่พบ</h2>
            {errorList.length === 0 ? (
              <p className="m-0 mt-3 flex items-center gap-2 text-[16px] text-ok">
                <CircleCheck aria-hidden className="size-5" /> ไม่พบปัญหาในช่วงนี้
              </p>
            ) : (
              <ul className="m-0 mt-4 flex list-none flex-col gap-2.5 p-0">
                {errorList.map(([k, n]) => (
                  <li
                    key={k}
                    className="grid grid-cols-[minmax(0,11rem)_1fr_auto] items-center gap-3"
                  >
                    <span className="truncate text-[15px] text-ink">{errorLabel(k)}</span>
                    <span className="h-2.5 rounded-full bg-console-low">
                      <span
                        className="block h-full rounded-full bg-warn"
                        style={{ width: `${(n / maxErr) * 100}%` }}
                      />
                    </span>
                    <span className="text-[15px] font-semibold tabular-nums text-ink">{n} ครั้ง</span>
                  </li>
                ))}
              </ul>
            )}
            {s.fillers + s.topic_acks + s.nudges > 0 && (
              <>
                <h3 className="m-0 mt-6 text-[16px] font-bold text-ink">น้องหลานช่วยให้คุยต่อได้</h3>
                <div className="mt-3 grid grid-cols-3 gap-3">
                  <Mini n={s.fillers} label="คำคั่นระหว่างคิด" hint="เช่น “อืม…”" />
                  <Mini n={s.topic_acks} label="คำรับตามเรื่อง" hint="เช่น “อ๋อ ไปตลาดเหรอครับ”" />
                  <Mini n={s.nudges} label="ชวนต่อเมื่อเงียบ" hint="เช่น “ไม่รีบนะครับ”" />
                </div>
              </>
            )}
          </section>
        </div>
      )}

      {/* Calls, grouped by day */}
      <section className="border-t border-slate-200 pt-5" aria-label="รายสาย">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="m-0 text-[18px] font-bold text-ink">รายสาย</h2>
          {voiceRows > 0 && <p className="m-0 text-[14px] text-ink-muted">แตะที่สายเพื่อดูตัวเลขทั้งหมด</p>}
        </div>
        {rows.length === 0 ? (
          <p className="m-0 mt-3 text-[16px] text-ink-muted">ยังไม่มีสายในช่วงนี้</p>
        ) : (
          <div
            className="mt-2 flex flex-col gap-5"
            style={{ "--cols": cols.template } as CSSProperties}
          >
            {groups.map(([day, list]) => (
              <div key={day}>
                <h3 className="m-0 flex items-baseline gap-2 border-b border-line py-2 text-[15px] font-bold text-ink">
                  {formatThaiDate(list[0].started_at)}
                  <span className="text-[14px] font-normal text-ink-muted">{list.length} สาย</span>
                </h3>
                <ul className="m-0 list-none p-0">
                  {list.map((r) => (
                    <CallRow key={r.call_id} r={r} cols={cols} />
                  ))}
                </ul>
              </div>
            ))}
          </div>
        )}
        {cols.cost && (
          <p className="m-0 mt-3 text-[13px] text-ink-muted">
            ต้นทุนคำนวณจากการใช้งานจริงของสาย × ราคาในเอกสาร docs/COST.md (ElevenLabs เป็นราคาประมาณ) ·
            ไม่ใช่บิลจริง
          </p>
        )}
      </section>
    </div>
  );
}
function Headline({
  icon,
  q,
  value,
  unit,
  note,
  valueClass = "text-ink",
}: {
  icon: ReactNode;
  q: string;
  value: ReactNode;
  unit: string;
  note: ReactNode;
  valueClass?: string;
}) {
  return (
    <div className="rounded-2xl bg-console-low p-4 sm:p-5">
      <div className="flex items-center gap-2 text-[15px] font-semibold text-ink-muted">
        {icon}
        <span>{q}</span>
      </div>
      <div className="mt-2 flex items-baseline gap-1.5">
        <span
          className={`text-[28px] font-extrabold leading-none sm:text-[36px] tabular-nums ${valueClass}`}
        >
          {value}
        </span>
        {unit && <span className="text-[16px] font-semibold text-ink-muted">{unit}</span>}
      </div>
      <p className="m-0 mt-2 text-[14px] text-ink-muted">{note}</p>
    </div>
  );
}

function ToneDot({ tone }: { tone: Tone }) {
  return <span aria-hidden className={`inline-block size-2.5 rounded-full ${TONE_DOT[tone]}`} />;
}

function SpeedRow({
  label,
  avg,
  p90,
  tone,
  target,
}: {
  label: string;
  avg: number | null;
  p90: number | null;
  tone: Tone;
  target: string;
}) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 rounded-xl border border-line px-4 py-3">
      <dt className="text-[15px] text-ink">
        {label}
        <span className="ml-2 text-[13px] text-ink-muted">{target}</span>
      </dt>
      <dd className="m-0 flex items-baseline gap-3">
        <span
          className={`flex items-center gap-1.5 text-[20px] font-bold tabular-nums ${TONE_TEXT[tone]}`}
        >
          {avg !== null && tone !== "none" && <ToneDot tone={tone} />}
          {seconds(avg)}
        </span>
        {p90 !== null && (
          <span className="text-[13px] text-ink-muted">
            p90 <span className="tabular-nums">{seconds(p90)}</span>
          </span>
        )}
      </dd>
    </div>
  );
}

function Mini({ n, label, hint }: { n: number; label: string; hint: string }) {
  return (
    <div className="rounded-xl border border-line p-3">
      <div className="text-[22px] font-bold tabular-nums text-ink">{n}</div>
      <div className="text-[14px] font-semibold text-ink">{label}</div>
      <div className="text-[12px] text-ink-muted">{hint}</div>
    </div>
  );
}

type Cols = { speed: boolean; cost: boolean; template: string };

function columnsFor(rows: TestReportRow[]): Cols {
  const speed = rows.some(measured);
  const cost = rows.some((r) => r.cost_thb !== null);
  const parts = ["4rem", "minmax(7rem,1fr)", "5.5rem"];
  if (speed) parts.push("6.5rem");
  parts.push("minmax(6rem,1.4fr)", "16rem");
  if (cost) parts.push("5.5rem");
  if (speed) parts.push("1.25rem");
  return { speed, cost, template: parts.join(" ") };
}

function CallRow({ r, cols }: { r: TestReportRow; cols: Cols }) {
  const errs = Object.entries(r.errors);
  const tone = toneOf(r.first_ms_avg, TARGET.first);
  const hasVoice = measured(r);
  const line = (
    <>
      <span className="text-[15px] tabular-nums text-ink-muted">
        {formatThaiTime(r.started_at)}
      </span>
      <span className="min-w-0 flex-1 text-[16px] font-semibold text-ink">
        {r.elder_name}
        {r.source === "test" && (
          <span className="ml-1.5 rounded bg-brand-50 px-1.5 py-px align-middle text-[12px] font-semibold text-brand-900">
            ทดสอบ
          </span>
        )}
      </span>
      <span aria-hidden className="basis-full max-lg:order-2 lg:hidden" />
      <span className="text-[15px] text-ink max-lg:order-3">{minutes(r.duration_sec)} นาที</span>
      {cols.speed && (
        <span
          className={`flex items-center gap-1.5 text-[15px] font-semibold max-lg:order-3 ${TONE_TEXT[tone]}`}
        >
          {hasVoice && r.first_ms_avg !== null ? (
            <>
              <ToneDot tone={tone} />
              {seconds(r.first_ms_avg)}
            </>
          ) : (
            <span className="font-normal text-ink-muted lg:block">—</span>
          )}
        </span>
      )}
      <span className="flex flex-wrap gap-1.5 max-lg:order-3">
        {errs.map(([k, n]) => (
          <span key={k} className="rounded-full bg-warn-bg px-2.5 py-0.5 text-[13px] text-ink">
            {errorLabel(k)}
            {n > 1 && <span className="tabular-nums"> ×{n}</span>}
          </span>
        ))}
      </span>
      <span className="flex flex-wrap items-center gap-1 max-lg:order-1">
        {r.risk_level ? <RiskBadge level={r.risk_level} outcome="answered" /> : "—"}
        {r.ai_status === "fallback" && <span className="text-[13px] text-warn">AI สรุปไม่สำเร็จ</span>}
        {r.unclear_pct !== null && r.unclear_pct > 0 && (
          <span
            className={`text-[13px] ${r.unclear_pct > 50 ? "font-semibold text-warn" : "text-ink-muted"}`}
            title="สัดส่วนข้อความของผู้สูงอายุที่ระบบถอดเสียงไม่ชัด"
          >
            ฟังไม่ชัด {r.unclear_pct}%
          </span>
        )}
        {!!r.stt_webspeech && (
          <span className="text-[13px] font-semibold text-warn" title="ใช้ Web Speech ของเบราว์เซอร์แทน Amazon Transcribe">
            STT สำรอง
          </span>
        )}
      </span>
      {cols.cost && (
        <span className="text-[15px] tabular-nums text-ink max-lg:order-3 lg:text-right">
          {r.cost_thb === null ? "—" : `${baht(r.cost_thb)} บาท`}
        </span>
      )}
    </>
  );
  // 4 Dec: why this call got its colour (compute_status), on its own line under the row.
  const why = r.color_reasons.length > 0 && (
    <p className="m-0 -mt-1 pb-2.5 text-[14px] text-ink-muted">
      <span className="font-semibold text-ink">เหตุผลของสี:</span> {r.color_reasons.join(" · ")}
    </p>
  );
  const rowClass =
    "flex flex-wrap items-center gap-x-3 gap-y-1 py-2.5 lg:grid lg:gap-x-4 lg:[grid-template-columns:var(--cols)]";
  if (!hasVoice) {
    return (
      <li className="border-b border-line/70">
        <div className={rowClass}>
          {line}
          {cols.speed && <span className="hidden lg:block" />}
        </div>
        {why}
      </li>
    );
  }
  return (
    <li className="border-b border-line/70">
      <details className="group">
        <summary
          className={`${rowClass} cursor-pointer list-none hover:bg-console-low/60 [&::-webkit-details-marker]:hidden`}
        >
          {line}
          <ChevronDown
            aria-hidden
            className="hidden size-5 text-ink-muted transition-transform group-open:rotate-180 lg:block"
          />
        </summary>
        <dl className="m-0 mb-3 grid grid-cols-2 gap-x-6 gap-y-2 rounded-xl bg-console-low p-4 text-[14px] sm:grid-cols-3 lg:grid-cols-6">
          <Detail label="กดรับจนได้ยินเสียง" value={seconds(r.answer_ms)} />
          <Detail label="เริ่มตอบ (p90)" value={seconds(r.first_ms_p90)} />
          <Detail label="ตอบครบรอบ (เฉลี่ย)" value={seconds(r.full_ms_avg)} />
          <Detail label="คำคั่นระหว่างคิด" value={`${r.fillers}`} />
          <Detail label="คำรับตามเรื่อง" value={`${r.topic_acks}`} />
          <Detail label="ชวนต่อเมื่อเงียบ" value={`${r.nudges}`} />
          {r.turns !== null && <Detail label="รอบคุย" value={`${r.turns}`} />}
          <Detail
            label="ข้อความที่ฟังไม่ชัด"
            value={r.unclear_pct === null ? "—" : `${r.unclear_pct}%`}
          />
          <Detail label="แปลงเสียง (STT)" value={sttLabel(r)} />
        </dl>
      </details>
      {why}
    </li>
  );
}
function Detail({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-ink-muted">{label}</dt>
      <dd className="m-0 font-semibold tabular-nums text-ink">{value}</dd>
    </div>
  );
}

/** Which speech-to-text heard the elder's lines in this call (5 Dec). */
function sttLabel(r: TestReportRow): string {
  if (r.stt_transcribe === null && r.stt_webspeech === null) return "ไม่ได้วัด";
  const parts = [];
  if (r.stt_transcribe) parts.push(`Amazon Transcribe ${r.stt_transcribe} ประโยค`);
  if (r.stt_webspeech) parts.push(`Web Speech (สำรอง) ${r.stt_webspeech} ประโยค`);
  return parts.join(" · ") || "—";
}
