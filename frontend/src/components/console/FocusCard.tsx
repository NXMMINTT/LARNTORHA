// The big gradient card for the cases the อสม. must look at first (user liked it, 2026-12-03):
// one card, one block per person (name · age · reason, fact chips, โทร 1669 / ดูสรุปสาย, note +
// "ติดตามแล้ว"). Used by /dashboard/visit (top of the queue) and the urgent group of /dashboard/elders.
import { ArrowRight, Clock, HandHeart, Phone, Pill, Smile } from "lucide-react";
import Link from "next/link";

import { FollowUp } from "@/components/FollowUp";

import { ElderAvatar } from "./ElderAvatar";
import { formatThaiTime } from "@/lib/format";
import type { DashboardRow, ElderStatus, Mood } from "@/lib/types";

const MOOD: Record<Mood, string> = {
  good: "อารมณ์ดี",
  neutral: "อารมณ์ปกติ",
  low: "ดูซึม",
  unclear: "อารมณ์ไม่แน่ชัด",
};

/** Background of the card, by the status of the first person. */
const BG: Partial<Record<ElderStatus, string>> = {
  red: "from-[#7f1d1d] via-[#b91c1c] to-[#dc2626]",
  yellow: "from-[#78350f] via-[#a16207] to-[#ca8a04]",
  unreachable: "from-[#451a03] via-[#78350f] to-[#a16207]",
};

export type Fact = { icon: typeof Clock; text: string; tone?: "ok" | "bad" | "family" };

/** Short facts about the latest call; `tone` colours them in light lists (see FACT_TONE). */
export function facts(row: DashboardRow): Fact[] {
  const out: Fact[] = [];
  if (row.latest_call_at) {
    const min = row.latest_duration_sec ? Math.max(1, Math.round(row.latest_duration_sec / 60)) : 0;
    out.push({
      icon: Clock,
      text: `สายล่าสุด ${formatThaiTime(row.latest_call_at)} น.${min ? ` · ${min} นาที` : ""}`,
    });
  }
  if (row.med_taken !== null)
    out.push({
      icon: Pill,
      text: row.med_taken ? "กินยาแล้ว" : "ยังไม่ได้กินยา",
      tone: row.med_taken ? "ok" : "bad",
    });
  if (row.latest_mood) out.push({ icon: Smile, text: MOOD[row.latest_mood] });
  out.push({ icon: Phone, text: row.phone_masked });
  if (row.family_requested_osm)
    out.push({ icon: HandHeart, text: "ลูกหลานขอให้ช่วยดู", tone: "family" });
  return out;
}

export const FACT_TONE: Record<NonNullable<Fact["tone"]>, string> = {
  ok: "text-ok",
  bad: "font-semibold text-danger",
  family: "font-semibold text-brand-600",
};

export type FocusItem = { row: DashboardRow; reason: string };

export function FocusCard({
  items,
  badge,
  label,
  id,
}: {
  items: FocusItem[];
  /** White pill on top, e.g. "เร่งด่วน · 2 ราย ต้องดูก่อน". */
  badge: string;
  /** Accessible name of the section. */
  label: string;
  id?: string;
}) {
  const lead = items[0]?.row;
  if (!lead) return null;
  const bg = BG[lead.status] ?? BG.yellow;
  return (
    <section
      aria-label={label}
      id={id}
      className={`scroll-mt-24 rounded-3xl bg-gradient-to-br p-5 text-white sm:p-7 ${bg}`}
    >
      <span className="inline-block w-fit rounded-full bg-white px-3 py-1 text-[13px] font-bold text-ink">
        {badge}
      </span>
      <ol className="m-0 flex list-none flex-col p-0">
        {items.map(({ row, reason }) => {
          const href = `/dashboard/elders/${encodeURIComponent(row.elder_id)}`;
          return (
            <li
              key={row.elder_id}
              data-testid="elder-row"
              data-status={row.status}
              className={`flex flex-col gap-3 border-t border-white/20 py-5 first:border-t-0 first:pt-4 last:pb-0 ${row.resolved ? "opacity-60" : ""}`}
            >
              <div className="flex items-center gap-4">
                <ElderAvatar
                  name={row.name}
                  status={row.status}
                  className="size-14 sm:size-16"
                  ring="ring-2 ring-white/70"
                />
                <h2 className="m-0 flex min-w-0 flex-wrap items-baseline gap-x-3 text-[28px] font-extrabold leading-tight">
                  <Link href={href} className="hover:underline">
                    {row.name}
                  </Link>
                  <span className="text-[16px] font-normal text-white/80">{row.age} ปี</span>
                  {reason && <span className="text-[18px] font-semibold">· {reason}</span>}
                </h2>
              </div>
              <ul className="m-0 flex list-none flex-wrap gap-1.5 p-0">
                {facts(row).map(({ icon: I, text }) => (
                  <li
                    key={text}
                    className="inline-flex items-center gap-1.5 rounded-full bg-white/15 px-3 py-1 text-[13px]"
                  >
                    <I aria-hidden className="size-3.5" /> {text}
                  </li>
                ))}
              </ul>
              <div className="flex flex-col gap-2 xl:flex-row xl:items-center">
                <div className="flex shrink-0 flex-wrap gap-2">
                  {row.status === "red" && (
                    <a
                      href="tel:1669"
                      className="inline-flex min-h-11 items-center gap-2 rounded-full bg-white px-5 text-[15px] font-bold text-danger hover:bg-red-50"
                    >
                      <Phone aria-hidden className="size-4" /> โทร 1669
                    </a>
                  )}
                  <Link
                    href={href}
                    className="inline-flex min-h-11 items-center gap-1.5 rounded-full px-4 text-[15px] font-semibold text-white ring-1 ring-white/40 hover:bg-white/10"
                  >
                    ดูสรุปสาย <ArrowRight aria-hidden className="size-4" />
                  </Link>
                </div>
                <div className="min-w-0 flex-1">
                  <FollowUp r={row} />
                </div>
              </div>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
