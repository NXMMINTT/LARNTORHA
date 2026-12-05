// /dashboard/elders/[id]/calls/[callId] — read a call back (CLAUDE.md §00.7 phase 3).
// Kept only when RETAIN_TRANSCRIPT_DAYS > 0 and the elder gave consent (1) (§5A.6); otherwise
// the page says so. Only the อสม. of this elder with consent (3) gets here (backend check).
import { ArrowLeft } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { RiskBadge } from "@/components/Badge";
import { ApiError, getCallTranscript } from "@/lib/api";
import { formatThaiDate, formatThaiTime } from "@/lib/format";

export const metadata: Metadata = { title: "บทสนทนา", robots: { index: false } };

const WHO = { ai: "น้องหลาน (AI)", elder: "ผู้สูงอายุ", other: "คนอื่น" } as const;

export default async function CallTranscriptPage({
  params,
}: {
  params: Promise<{ id: string; callId: string }>;
}) {
  const { id, callId } = await params;
  let data;
  try {
    data = await getCallTranscript(id, callId);
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) notFound();
    throw e;
  }
  return (
    <div className="flex w-full flex-col gap-5 px-4 py-6 sm:px-6 lg:px-10 lg:py-8 2xl:px-14">
      <Link
        href={`/dashboard/elders/${encodeURIComponent(id)}`}
        className="inline-flex min-h-11 items-center gap-1.5 self-start text-brand-900 underline underline-offset-4"
      >
        <ArrowLeft aria-hidden className="size-4" /> กลับไปสรุปรายวัน
      </Link>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <h1 className="m-0 text-[24px] font-extrabold text-ink">บทสนทนา</h1>
        {data.risk_level && <RiskBadge level={data.risk_level} outcome="answered" />}
      </div>
      <p className="m-0 -mt-3 text-[16px] text-ink-muted">
        สายวันที่ {formatThaiDate(data.started_at)} · เริ่ม {formatThaiTime(data.started_at)} น. · คุยนาน{" "}
        {Math.max(1, Math.round(data.duration_sec / 60))} นาที
      </p>
      {data.retained ? (
        <ol className="m-0 flex list-none flex-col gap-3 p-0">
          {data.turns.map((t, i) => (
            <li
              key={i}
              className={`max-w-[85%] rounded-2xl px-4 py-3 text-[17px] leading-relaxed ${
                t.speaker === "ai" ? "self-start bg-brand-50" : "self-end bg-white shadow-sm"
              }`}
            >
              <span className="block text-[13px] font-semibold text-ink-muted">
                {WHO[t.speaker]}
              </span>
              {t.text}
            </li>
          ))}
        </ol>
      ) : (
        <p className="rounded-2xl bg-slate-100 p-4 text-[16px] text-ink-muted">
          ระบบไม่ได้เก็บบทสนทนาของสายนี้ · เก็บเฉพาะสายสีเหลืองและแดง 30 วัน และเฉพาะผู้ที่ยินยอมข้อ (1)
          สายสีเขียวเก็บแค่สรุป · การเปิดอ่านบทสนทนาถูกบันทึกทุกครั้ง
        </p>
      )}
      <p className="m-0 text-[13px] text-ink-muted">ข้อมูลส่วนบุคคล ใช้เพื่อการดูแลเท่านั้น ห้ามส่งต่อ</p>
    </div>
  );
}
