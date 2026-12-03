// /dashboard/test-report — user-test days (CLAUDE.md §00.3 phase 5, §00.8): how many calls, how
// long, how fast น้องหลาน answered, which errors happened, and what each call cost. Real data only.
import { Download } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { RiskBadge } from "@/components/Badge";
import { getTestReport } from "@/lib/api";
import { formatThaiDateTime } from "@/lib/format";
import { errorLabel, seconds } from "@/lib/testReport";

export const metadata: Metadata = { title: "ผลการทดสอบ", robots: { index: false } };

const panel = "rounded-2xl border border-console-line/80 bg-white p-5 shadow-sm";
const DAYS = [1, 7, 30] as const;

export default async function TestReportPage({
  searchParams,
}: {
  searchParams: Promise<{ days?: string }>;
}) {
  const sp = await searchParams;
  const days = DAYS.find((d) => String(d) === sp.days) ?? 7;
  const { summary: s, rows } = await getTestReport(days);
  const tiles: [string, string][] = [
    ["จำนวนสาย", `${s.calls} (ทดสอบ ${s.test_calls})`],
    [
      "ระยะเวลาเฉลี่ย",
      s.avg_duration_sec === null ? "—" : `${Math.round(s.avg_duration_sec / 6) / 10} นาที`,
    ],
    ["กดรับจนได้ยินเสียง (เฉลี่ย / p90)", `${seconds(s.answer_ms_avg)} / ${seconds(s.answer_ms_p90)}`],
    ["คำคั่น / คำรับตามเรื่อง / ชวนต่อเมื่อเงียบ", `${s.fillers} / ${s.topic_acks} / ${s.nudges} ครั้ง`],
    ["ตอบประโยคแรก (เฉลี่ย / p90)", `${seconds(s.first_ms_avg)} / ${seconds(s.first_ms_p90)}`],
    ["ตอบครบทั้งรอบ (เฉลี่ย)", seconds(s.full_ms_avg)],
    ["สายที่มีปัญหา", `${s.calls_with_errors} สาย`],
    ["AI สรุปไม่สำเร็จ (fallback)", `${s.ai_fallback} สาย`],
    ["ต้นทุนเฉลี่ย/สาย", s.cost_thb_avg === null ? "—" : `${s.cost_thb_avg.toFixed(2)} บาท`],
  ];

  return (
    <div className="flex w-full flex-col gap-6 px-4 py-6 sm:px-6 lg:px-10 lg:py-8 2xl:px-14">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="m-0 text-[26px] font-extrabold text-ink">ผลการทดสอบ</h1>
          <p className="m-0 mt-1 text-[15px] text-ink-muted">
            สายของผู้สูงอายุที่คุณดูแล {s.days} วันล่าสุด · ตัวเลขวัดจากสายจริง ไม่มีบทสนทนาหรือผลคัดกรอง
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {DAYS.map((d) => (
            <Link
              key={d}
              href={`/dashboard/test-report?days=${d}`}
              aria-current={d === days ? "page" : undefined}
              className={`inline-flex min-h-11 items-center rounded-full px-4 text-[15px] font-semibold ${
                d === days ? "bg-brand-600 text-white" : "bg-console-low text-ink hover:bg-console"
              }`}
            >
              {d} วัน
            </Link>
          ))}
          <a
            href={`/dashboard/test-report/csv?days=${days}`}
            className="inline-flex min-h-11 items-center gap-2 rounded-full border border-line bg-white px-4 text-[15px] font-semibold text-ink"
          >
            <Download aria-hidden className="size-4" /> ดาวน์โหลด CSV
          </a>
        </div>
      </header>

      <section className="grid grid-cols-2 gap-3 md:grid-cols-4" aria-label="สรุป">
        {tiles.map(([label, value]) => (
          <div key={label} className={panel}>
            <div className="text-[14px] text-ink-muted">{label}</div>
            <div className="mt-1 text-[20px] font-bold text-ink">{value}</div>
          </div>
        ))}
      </section>

      {Object.keys(s.errors).length > 0 && (
        <section className={panel} aria-label="ปัญหาที่พบ">
          <h2 className="m-0 mb-3 text-[18px] font-bold text-ink">ปัญหาที่พบ</h2>
          <ul className="m-0 flex list-none flex-wrap gap-2 p-0">
            {Object.entries(s.errors).map(([k, n]) => (
              <li key={k} className="rounded-full bg-warn-bg px-3 py-1.5 text-[15px] text-ink">
                {errorLabel(k)} · {n} ครั้ง
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className={panel} aria-label="รายสาย">
        <h2 className="m-0 mb-3 text-[18px] font-bold text-ink">รายสาย</h2>
        {rows.length === 0 ? (
          <p className="m-0 text-[16px] text-ink-muted">ยังไม่มีสายในช่วงนี้</p>
        ) : (
          // wide screens: the table scrolls inside its own box (English headers are longer);
          // phones (<640px) still show cards, no sideways scroll (§7.3)
          <div data-scroll-x className="sm:overflow-x-auto">
            <table className="w-full border-collapse text-left text-[15px] max-sm:block">
              <thead className="max-sm:hidden">
                <tr className="border-b border-line text-ink-muted">
                  {[
                    "เวลา",
                    "ผู้สูงอายุ",
                    "ระยะเวลา",
                    "รอบคุย",
                    "กดรับจนได้ยิน",
                    "คำคั่น/คำรับ/ชวนต่อ",
                    "ประโยคแรก",
                    "ครบรอบ",
                    "ปัญหา",
                    "ระดับ",
                    "ต้นทุน",
                  ].map((h) => (
                    <th key={h} scope="col" className="py-2 pr-3 font-semibold">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="max-sm:block">
                {rows.map((r) => (
                  <tr
                    key={r.call_id}
                    className="border-b border-line/70 max-sm:mb-3 max-sm:block max-sm:rounded-xl max-sm:border max-sm:p-3"
                  >
                    <Cell label="เวลา">
                      {formatThaiDateTime(r.started_at)}
                      {r.source === "test" && (
                        <span className="ml-1 rounded bg-brand-50 px-1.5 text-[12px] text-brand-900">
                          ทดสอบ
                        </span>
                      )}
                    </Cell>
                    <Cell label="ผู้สูงอายุ">{r.elder_name}</Cell>
                    <Cell label="ระยะเวลา">{Math.round(r.duration_sec / 6) / 10} นาที</Cell>
                    <Cell label="รอบคุย">{r.turns ?? "—"}</Cell>
                    <Cell label="กดรับจนได้ยิน">{seconds(r.answer_ms)}</Cell>
                    <Cell label="คำคั่น/คำรับ/ชวนต่อ">
                      {r.fillers} / {r.topic_acks} / {r.nudges}
                    </Cell>
                    <Cell label="ประโยคแรก">{seconds(r.first_ms_avg)}</Cell>
                    <Cell label="ครบรอบ">{seconds(r.full_ms_avg)}</Cell>
                    <Cell label="ปัญหา">
                      {Object.entries(r.errors)
                        .map(([k, n]) => `${errorLabel(k)} ${n}`)
                        .join(", ") || "—"}
                    </Cell>
                    <Cell label="ระดับ">
                      {r.risk_level ? <RiskBadge level={r.risk_level} outcome="answered" /> : "—"}
                      {r.ai_status === "fallback" && (
                        <span className="ml-1 text-[13px]">⚠️ fallback</span>
                      )}
                    </Cell>
                    <Cell label="ต้นทุน">
                      {r.cost_thb === null ? "—" : `${r.cost_thb.toFixed(2)} บาท`}
                    </Cell>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="m-0 mt-3 text-[13px] text-ink-muted">
          ต้นทุนคำนวณจากการใช้งานจริงของสาย × ราคาในเอกสาร docs/COST.md (ElevenLabs เป็นราคาประมาณ) ·
          ไม่ใช่บิลจริง
        </p>
      </section>
    </div>
  );
}

function Cell({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <td
      data-label={label}
      className="py-2 pr-3 align-top max-sm:flex max-sm:justify-between max-sm:gap-3 max-sm:py-1 max-sm:before:font-semibold max-sm:before:text-ink-muted max-sm:before:content-[attr(data-label)]"
    >
      {children}
    </td>
  );
}
