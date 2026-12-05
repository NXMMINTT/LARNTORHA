// Shared look of the family settings sections (5 Dec redesign): flat sections divided by a thin
// line, like the overview (no boxes); icon in a soft square, title, one line of explanation.
import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

export const card = "border-t border-slate-200 pt-6";
export const field =
  "min-h-12 w-full rounded-xl border border-line bg-white px-3 text-[17px] text-ink focus:border-brand-600 focus:outline-none focus:ring-3 focus:ring-brand-600/15";
export const label = "flex flex-col gap-1.5 text-[16px] font-semibold text-ink";
export const hint = "text-[14px] font-normal text-ink-muted";
export const saveButton =
  "inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-full bg-brand-600 px-7 text-[17px] font-bold text-white transition hover:bg-brand-900 disabled:opacity-50 sm:w-auto";

export function CardHead({
  icon: I,
  title,
  note,
}: {
  icon: LucideIcon;
  title: string;
  note?: ReactNode;
}) {
  return (
    <div className="flex items-start gap-3">
      <span className="flex size-11 shrink-0 items-center justify-center rounded-2xl bg-brand-50">
        <I aria-hidden className="size-5 text-brand-600" />
      </span>
      <div className="min-w-0">
        <h2 className="m-0 text-[19px] font-bold leading-snug text-ink">{title}</h2>
        {note && <p className="m-0 mt-0.5 text-[15px] text-ink-muted">{note}</p>}
      </div>
    </div>
  );
}

/** Save button and its result on one row (button right on a laptop, full width on a phone). */
export function SaveRow({
  pending,
  text,
  state,
  note,
}: {
  pending: boolean;
  text: string;
  state: { ok: boolean; message: string } | null;
  note?: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
      <div className="text-[14px] text-ink-muted">
        {state ? (
          <p
            role="status"
            className={`m-0 text-[15px] font-semibold ${state.ok ? "text-ok" : "text-danger"}`}
          >
            {state.message}
          </p>
        ) : (
          note
        )}
      </div>
      <button type="submit" disabled={pending} className={saveButton}>
        {pending ? "กำลังบันทึก…" : text}
      </button>
    </div>
  );
}
