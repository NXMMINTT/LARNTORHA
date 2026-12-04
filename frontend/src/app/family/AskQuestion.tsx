"use client";
// "ฝากเรื่องให้น้องหลานถาม" (§00.7 phase 3, from ElderMate): one short question per day.
// The answer shows on the next LINE card. Same rules as every call: no medicine advice, money,
// accounts or OTP (checked here for a quick message, and again by the backend).
import { MessageCircleQuestion, Send } from "lucide-react";
import { useActionState } from "react";

import { askQuestionAction, type AskState } from "./actions";

export function AskQuestion({
  elderId,
  elderName,
  today,
}: {
  elderId: string;
  elderName: string;
  today: string | null;
}) {
  const [state, action, pending] = useActionState<AskState, FormData>(askQuestionAction, null);
  const asked = state?.ok ? "sent" : today;
  return (
    <div className="flex flex-col gap-3 rounded-2xl border border-slate-200/80 bg-white p-5 shadow-[0_1px_3px_rgba(15,23,42,0.05)]">
      <h3 className="m-0 flex items-center gap-2.5 text-[17px] font-bold text-ink">
        <span className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
          <MessageCircleQuestion aria-hidden className="size-5" />
        </span>
        ฝากเรื่องให้น้องหลานถาม
      </h3>
      {asked ? (
        <p className="m-0 text-[16px] text-ink">
          วันนี้ฝากแล้ว: <strong>&ldquo;{state?.ok ? "เรื่องที่เพิ่งฝาก" : today}&rdquo;</strong> ·
          น้องหลานจะถาม
          {elderName}ในสายถัดไป แล้วสรุปคำตอบในการ์ด LINE
        </p>
      ) : (
        <form action={action} className="flex flex-col gap-2">
          <input type="hidden" name="elder_id" value={elderId} />
          <label htmlFor={`q-${elderId}`} className="text-[15px] text-ink-muted">
            ฝากได้วันละ 1 เรื่อง เช่น &ldquo;ช่วงนี้ไปวัดบ้างไหม&rdquo; · ไม่รับเรื่องยา เงิน บัญชี หรือรหัส OTP
          </label>
          <div className="flex flex-wrap gap-2">
            <input
              id={`q-${elderId}`}
              name="text"
              required
              minLength={4}
              maxLength={120}
              defaultValue={state?.text ?? ""}
              aria-invalid={state ? !state.ok : undefined}
              aria-describedby={state ? `q-msg-${elderId}` : undefined}
              placeholder={`อยากให้ถาม${elderName}ว่า…`}
              className="min-h-12 min-w-0 flex-1 basis-48 rounded-xl border border-slate-200 bg-white px-3 text-[17px]"
            />
            <button
              type="submit"
              disabled={pending}
              className="inline-flex min-h-12 items-center gap-1.5 rounded-xl bg-brand-600 px-4 text-[16px] font-semibold text-white disabled:opacity-50"
            >
              <Send aria-hidden className="size-4" /> {pending ? "กำลังฝาก…" : "ฝาก"}
            </button>
          </div>
        </form>
      )}
      {state && (
        <p
          id={`q-msg-${elderId}`}
          role="status"
          className={`m-0 text-[15px] ${state.ok ? "text-ok" : "text-danger"}`}
        >
          {state.message}
        </p>
      )}
    </div>
  );
}
