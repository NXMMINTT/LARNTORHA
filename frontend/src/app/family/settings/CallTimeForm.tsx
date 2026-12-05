"use client";
// When น้องหลาน calls by itself (4 Dec): the family picks the time and turns it on or off.
// 5 Dec redesign: its own card (no frame inside a frame), time and the on/off side by side.
import { Clock } from "lucide-react";
import { useActionState } from "react";

import { saveCallTimeAction, type CallTimeState } from "./actions";
import { CardHead, SaveRow, card, field, hint, label } from "./ui";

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
    <form action={action} key={`${t}-${on}`} className={`${card} flex flex-col gap-5`}>
      <input type="hidden" name="elder_id" value={elderId} />
      <CardHead icon={Clock} title="เวลาที่น้องหลานโทรหา" note="โทรวันละครั้งตามเวลาที่เลือก" />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-[200px_1fr] sm:items-end">
        <label className={label}>
          เวลาโทรทุกวัน
          <select name="call_time" defaultValue={t} className={field}>
            {times.map((x) => (
              <option key={x} value={x}>
                {x} น.
              </option>
            ))}
          </select>
        </label>
        <label className="flex min-h-12 cursor-pointer items-center gap-3 rounded-xl border border-line px-4 py-2.5 text-[16px] font-semibold text-ink has-[:checked]:border-brand-600 has-[:checked]:bg-brand-50">
          <input
            type="checkbox"
            name="auto_call"
            defaultChecked={on}
            className="size-5 shrink-0 accent-brand-600"
          />
          ให้น้องหลานโทรอัตโนมัติตามเวลานี้
        </label>
      </div>
      <p className={`m-0 ${hint}`}>
        ส่งข้อความ “น้องหลานโทรมา” ใน LINE ของผู้สูงอายุ ถ้าไม่รับใน 15 นาทีจะส่งอีก 1 ครั้ง ถ้ายังไม่รับ จะแจ้งคุณว่า
        “ติดต่อไม่ได้”
      </p>
      <SaveRow pending={pending} text="บันทึกเวลาโทร" state={state} />
    </form>
  );
}
