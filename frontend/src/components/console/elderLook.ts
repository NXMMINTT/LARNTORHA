// One status palette for every อสม. console list (2026-12-03): the dot / thin stripe, the round
// initial and the small status chip look the same on the overview, /visit, /elders and /tasks.
import type { ElderStatus } from "@/lib/types";

export const STATUS_LOOK: Record<ElderStatus, { dot: string; avatar: string; chip: string }> = {
  red: { dot: "bg-danger", avatar: "bg-danger-bg text-danger", chip: "bg-danger-bg text-danger" },
  yellow: {
    dot: "bg-amber-400",
    avatar: "bg-amber-100 text-amber-800",
    chip: "bg-amber-100 text-amber-800",
  },
  unreachable: {
    dot: "bg-orange-400",
    avatar: "bg-orange-100 text-orange-800",
    chip: "bg-orange-100 text-orange-800",
  },
  green: { dot: "bg-ok", avatar: "bg-ok-bg text-ok", chip: "bg-ok-bg text-ok" },
  pending: {
    dot: "bg-slate-300",
    avatar: "bg-slate-100 text-ink-muted",
    chip: "bg-slate-100 text-ink-muted",
  },
};

/** Statuses that get the thin coloured stripe on the left of a row. */
export const STRIPED = new Set<ElderStatus>(["red", "yellow", "unreachable"]);

/** "ยายสมศรี" → "ส": the first letter after the kinship word. */
export function initial(name: string): string {
  const rest = name.replace(/^(คุณ|ยาย|ตา|ป้า|ลุง|แม่|พ่อ)/, "");
  return (rest || name).replace(/^[ะ-๎]+/, "").charAt(0) || name.charAt(0);
}
