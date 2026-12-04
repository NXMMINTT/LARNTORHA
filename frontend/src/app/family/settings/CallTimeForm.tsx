"use client";
// When น้องหลาน calls by itself (4 Dec): the family picks the time and turns it on or off.
import { Clock } from "lucide-react";
import { useActionState } from "react";

import { saveCallTimeAction, type CallTimeState } from "./actions";

const field = "min-h-12 w-full rounded-xl border border-line bg-white px-3 text-[17px]";

export function CallTimeForm({
  elderId,
  callTime,
  autoCall,
  times,
}: {
  elderId: string;
  callTime: string;
  autoCall: boolean;
  times: string[];
}) {
  const [state, action, pending] = useActionState<CallTimeState, FormData>(
    saveCallTimeAction,
    null,
  );
  const t = state?.callTime ?? callTime;
  const on = state?.autoCall ?? autoCall;
  return (
    <form
      action={action}
      key={`${t}-${on}`}
      className="flex flex-col gap-3 rounded-2xl border border-line bg-white p-4"
    >
      <input type="hidden" name="elder_id" value={elderId} />
      <h2 className="m-0 flex items-center gap-2 text-[18px] font-bold text-ink">
        <Clock aria-hidden className="size-5 text-brand-600" /> เวลาที่น้องหลานโทรหา
      </h2>
      <label className="flex flex-col gap-1 text-[16px] font-semibold text-ink">
        เวลาโทรทุกวัน
        <select name="call_time" defaultValue={t} className={field}>
          {times.map((x) => (
            <option key={x} value={x}>
              {x} น.
            </option>
          ))}
        </select>
      </label>
      <label className="flex min-h-11 items-center gap-3 text-[16px] text-ink">
        <input type="checkbox" name="auto_call" defaultChecked={on} className="size-5" />
        ให้น้องหลานโทรอัตโนมัติตามเวลานี้
      </label>
      <p className="m-0 text-[14px] text-ink-muted">
        ส่งข้อความ “น้องหลานโทรมา” ใน LINE ของผู้สูงอายุ ถ้าไม่รับใน 15 นาทีจะส่งอีก 1 ครั้ง ถ้ายังไม่รับ จะแจ้งคุณว่า
        “ติดต่อไม่ได้”
      </p>
      <button
        type="submit"
        disabled={pending}
        className="min-h-12 rounded-full bg-brand-600 px-5 text-[17px] font-semibold text-white disabled:opacity-50"
      >
        {pending ? "กำลังบันทึก…" : "บันทึกเวลาโทร"}
      </button>
      {state && (
        <p role="status" className={`m-0 text-[15px] ${state.ok ? "text-ok" : "text-danger"}`}>
          {state.message}
        </p>
      )}
    </form>
  );
}
