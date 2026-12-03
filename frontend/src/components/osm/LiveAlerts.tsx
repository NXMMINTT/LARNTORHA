// Red alerts raised DURING a call (§00.2 escalation ladder): the family and the อสม. got the red
// card at once; if nobody pressed "รับทราบ" within 5 minutes it is passed to the รพ.สต. here.
// Redesign 2026-12-03 (clean): white card with a red edge, compact rows, a call-1669 button.
import { ChevronRight, Phone, Siren } from "lucide-react";
import Link from "next/link";

import { formatThaiTime } from "@/lib/format";
import type { LiveAlert } from "@/lib/types";

const STATE: Record<LiveAlert["state"], { label: string; tone: string }> = {
  waiting: { label: "รอลูกหลานกดรับทราบ (ภายใน 5 นาที)", tone: "bg-warn-bg text-yellow-800" },
  acknowledged: { label: "ลูกหลานรับทราบแล้ว", tone: "bg-ok-bg text-green-800" },
  escalated: { label: "ไม่มีผู้รับทราบใน 5 นาที — ส่งต่อ รพ.สต.", tone: "bg-danger-bg text-red-800" },
};

export function LiveAlerts({ items }: { items: LiveAlert[] }) {
  if (!items.length) return null;
  return (
    <section
      aria-label="การ์ดแดงระหว่างสาย"
      className="overflow-hidden rounded-2xl border border-red-200 bg-red-50/60"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 px-5 pt-4 pb-3">
        <div className="flex items-center gap-3">
          <span className="relative flex size-10 shrink-0 items-center justify-center rounded-full bg-danger text-white">
            <span
              aria-hidden
              className="absolute inset-0 animate-ping rounded-full bg-danger/40 motion-reduce:animate-none"
            />
            <Siren aria-hidden className="relative size-5" />
          </span>
          <div>
            <h2 className="m-0 text-[17px] font-bold text-red-800">
              การ์ดแดงระหว่างสาย ({items.length})
            </h2>
            <p className="m-0 text-[13px] text-ink-muted">24 ชั่วโมงล่าสุด · ส่งถึงลูกหลานและ อสม. ทันที</p>
          </div>
        </div>
        <a
          href="tel:1669"
          className="inline-flex min-h-11 items-center gap-1.5 rounded-full bg-danger px-5 text-[15px] font-bold text-white shadow-sm hover:bg-red-700"
        >
          <Phone aria-hidden className="size-4" /> โทร 1669
        </a>
      </div>
      <ul className="m-0 grid list-none gap-3 p-0 px-5 sm:grid-cols-2 xl:grid-cols-3">
        {items.map((a) => (
          <li key={`${a.elder_id}-${a.at}`}>
            <Link
              href={`/dashboard/elders/${encodeURIComponent(a.elder_id)}`}
              className="group flex h-full flex-col gap-2 rounded-xl border border-red-100 bg-white p-4 transition hover:border-red-200 hover:shadow-sm"
            >
              <span className="flex items-start justify-between gap-3">
                <span className="text-[16px] font-bold text-ink group-hover:underline">
                  {a.name}
                </span>
                <span className="shrink-0 whitespace-nowrap text-[13px] tabular-nums text-ink-muted">
                  {formatThaiTime(a.at)} น.
                </span>
              </span>
              <span className="text-[15px] text-ink">
                <span className="font-semibold text-danger">{a.reason}</span>
                <span className="text-ink-muted"> · แนะนำ 1669 แล้ว</span>
              </span>
              <span className="mt-auto flex items-center justify-between gap-2 pt-1">
                <span
                  className={`rounded-full px-3 py-1 text-[13px] font-semibold ${STATE[a.state].tone}`}
                >
                  {STATE[a.state].label}
                </span>
                <ChevronRight aria-hidden className="size-4 shrink-0 text-slate-300" />
              </span>
            </Link>
          </li>
        ))}
      </ul>
      <p className="m-0 px-5 py-3 text-[13px] text-ink-muted">
        ระบบไม่ได้เรียกรถพยาบาลเอง · โปรดติดต่อผู้สูงอายุหรือครอบครัว และประสาน รพ.สต. ตามขั้นตอนของพื้นที่
      </p>
    </section>
  );
}
