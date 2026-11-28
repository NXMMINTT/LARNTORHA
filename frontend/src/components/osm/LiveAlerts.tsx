// Red alerts raised DURING a call (§00.2 escalation ladder): the family and the อสม. got the red
// card at once; if nobody pressed "รับทราบ" within 5 minutes it is passed to the รพ.สต. here.
import { Siren } from "lucide-react";
import Link from "next/link";

import { formatThaiTime } from "@/lib/format";
import type { LiveAlert } from "@/lib/types";

const STATE: Record<LiveAlert["state"], { label: string; tone: string }> = {
  waiting: { label: "รอลูกหลานกดรับทราบ (ภายใน 5 นาที)", tone: "bg-warn-bg text-ink" },
  acknowledged: { label: "ลูกหลานรับทราบแล้ว", tone: "bg-ok-bg text-ink" },
  escalated: { label: "ไม่มีผู้รับทราบใน 5 นาที — ส่งต่อ รพ.สต.", tone: "bg-danger text-white" },
};

export function LiveAlerts({ items }: { items: LiveAlert[] }) {
  if (!items.length) return null;
  return (
    <section
      aria-label="การ์ดแดงระหว่างสาย"
      className="rounded-2xl border-2 border-danger bg-danger-bg p-4 shadow-sm"
    >
      <h2 className="m-0 mb-2 flex items-center gap-2 text-[18px] font-bold text-red-800">
        <Siren aria-hidden className="size-5" /> การ์ดแดงระหว่างสาย (24 ชั่วโมงล่าสุด)
      </h2>
      <ul className="m-0 flex list-none flex-col gap-2 p-0">
        {items.map((a) => (
          <li
            key={`${a.elder_id}-${a.at}`}
            className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-white px-3 py-2"
          >
            <span className="text-[16px] text-ink">
              <Link
                href={`/dashboard/elders/${encodeURIComponent(a.elder_id)}`}
                className="font-bold underline"
              >
                {a.name}
              </Link>{" "}
              · {a.reason} · {formatThaiTime(a.at)} น. · แนะนำ 1669 แล้ว
            </span>
            <span
              className={`rounded-full px-3 py-1 text-[14px] font-semibold ${STATE[a.state].tone}`}
            >
              {STATE[a.state].label}
            </span>
          </li>
        ))}
      </ul>
      <p className="m-0 mt-2 text-[13px] text-ink-muted">
        ระบบไม่ได้เรียกรถพยาบาลเอง · โปรดติดต่อผู้สูงอายุหรือครอบครัว และประสาน รพ.สต. ตามขั้นตอนของพื้นที่
      </p>
    </section>
  );
}
