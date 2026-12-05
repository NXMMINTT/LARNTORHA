// Red alerts raised DURING a call (§00.2 escalation ladder): the family and the อสม. got the red
// card at once; if nobody pressed "รับทราบ" within 5 minutes it is passed to the รพ.สต. here.
// Redesign 2026-12-03 (clean): white card with a red edge, compact rows, a call-1669 button.
import { ChevronRight, Phone, Siren } from "lucide-react";
import Link from "next/link";

import { formatThaiTime } from "@/lib/format";
import type { LiveAlert } from "@/lib/types";

const STATE: Record<LiveAlert["state"], { label: string; tone: string }> = {
  waiting: { label: "รอลูกหลานกดรับทราบ (ภายใน 5 นาที)", tone: "bg-yellow-400 text-yellow-900" },
  acknowledged: { label: "ลูกหลานรับทราบแล้ว", tone: "bg-green-400 text-green-900" },
  escalated: { label: "ไม่มีผู้รับทราบใน 5 นาที — ส่งต่อ รพ.สต.", tone: "bg-white/90 text-red-800" },
};

export function LiveAlerts({ items }: { items: LiveAlert[] }) {
  if (!items.length) return null;
  return (
    <section
      aria-label="การ์ดแดงระหว่างสาย"
      className="overflow-hidden rounded-2xl bg-gradient-to-br from-[#7f1d1d] via-[#b91c1c] to-[#dc2626]"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 px-5 pt-4 pb-3">
        <div className="flex items-center gap-3">
          <span className="relative flex size-10 shrink-0 items-center justify-center rounded-full bg-white/20 text-white">
            <span
              aria-hidden
              className="absolute inset-0 animate-ping rounded-full bg-white/30 motion-reduce:animate-none"
            />
            <Siren aria-hidden className="relative size-5" />
          </span>
          <div>
            <h2 className="m-0 text-[17px] font-bold text-white">
              การ์ดแดงระหว่างสาย ({items.length})
            </h2>
            <p className="m-0 text-[14px] text-red-50">24 ชั่วโมงล่าสุด · ส่งถึงลูกหลานและ อสม. ทันที</p>
          </div>
        </div>
        <a
          href="tel:1669"
          className="inline-flex min-h-11 items-center gap-1.5 rounded-full bg-white px-5 text-[15px] font-bold text-danger shadow-sm hover:bg-red-50"
        >
          <Phone aria-hidden className="size-4" /> โทร 1669
        </a>
      </div>
      <ul className="m-0 grid list-none gap-3 p-0 px-5 sm:grid-cols-2 xl:grid-cols-3">
        {items.map((a) => (
          <li key={`${a.elder_id}-${a.at}`}>
            <Link
              href={`/dashboard/elders/${encodeURIComponent(a.elder_id)}`}
              className="group flex h-full flex-col gap-2 rounded-xl border border-white/10 bg-white/10 p-4 transition hover:bg-white/20"
            >
              <span className="flex items-start justify-between gap-3">
                <span className="text-[16px] font-bold text-white group-hover:underline">
                  {a.name}
                </span>
                <span className="shrink-0 whitespace-nowrap text-[14px] tabular-nums text-red-50">
                  {formatThaiTime(a.at)} น.
                </span>
              </span>
              <span className="text-[15px] text-white">
                <span className="font-semibold">{a.reason}</span>
                <span className="text-red-50"> · แนะนำ 1669 แล้ว</span>
              </span>
              <span className="mt-auto flex items-center justify-between gap-2 pt-1">
                <span
                  className={`rounded-full px-3 py-1 text-[13px] font-semibold ${STATE[a.state].tone}`}
                >
                  {STATE[a.state].label}
                </span>
                <ChevronRight aria-hidden className="size-4 shrink-0 text-white/40" />
              </span>
            </Link>
          </li>
        ))}
      </ul>
      <p className="m-0 px-5 py-3 text-[14px] text-red-50">
        ระบบไม่ได้เรียกรถพยาบาลเอง · โปรดติดต่อผู้สูงอายุหรือครอบครัว และประสาน รพ.สต. ตามขั้นตอนของพื้นที่
      </p>
    </section>
  );
}
