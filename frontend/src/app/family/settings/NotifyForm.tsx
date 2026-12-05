"use client";
// LINE menu "ตั้งค่าการแจ้งเตือน" (5 Dec): this LINE account picks whether the green "ปกติ" card
// comes after every call. Red, follow-up and unreachable cards are always sent (not a choice).
import { Bell } from "lucide-react";
import { useActionState } from "react";

import { saveNotifyAction, type NotifyState } from "./actions";
import { CardHead, saveButton, card } from "./ui";

const OPTIONS = [
  {
    value: "all",
    title: "ส่งสรุปทุกสาย",
    detail: "รับการ์ดหลังทุกสาย รวมถึงวันที่ปกติ (ค่าเริ่มต้น)",
  },
  {
    value: "important",
    title: "ส่งเฉพาะเมื่อมีเรื่อง",
    detail: "วันที่ปกติจะไม่ส่งการ์ด ดูย้อนหลังได้ที่หน้าข้อมูลผู้สูงอายุ",
  },
] as const;

export function NotifyForm({ elderId, notifyGreen }: { elderId: string; notifyGreen: boolean }) {
  const [state, action, pending] = useActionState<NotifyState, FormData>(saveNotifyAction, null);
  const green = state?.notifyGreen ?? notifyGreen;
  return (
    <form
      id="notify"
      action={action}
      key={String(green)}
      className={`${card} flex scroll-mt-4 flex-col gap-4`}
    >
      <input type="hidden" name="elder_id" value={elderId} />
      <CardHead icon={Bell} title="การแจ้งเตือนใน LINE" note="เลือกการ์ดที่อยากได้รับ" />
      <fieldset className="m-0 flex flex-col gap-2 border-0 p-0">
        <legend className="sr-only">เลือกการ์ดที่ต้องการรับ</legend>
        {OPTIONS.map((o) => (
          <label
            key={o.value}
            className="flex min-h-14 cursor-pointer items-start gap-3 rounded-2xl border border-line p-3.5 has-[:checked]:border-brand-600 has-[:checked]:bg-brand-50"
          >
            <input
              type="radio"
              name="green"
              value={o.value}
              defaultChecked={(o.value === "all") === green}
              className="mt-1 size-5 shrink-0 accent-brand-600"
            />
            <span className="flex flex-col">
              <b className="text-[16px] text-ink">{o.title}</b>
              <span className="text-[14px] text-ink-muted">{o.detail}</span>
            </span>
          </label>
        ))}
      </fieldset>
      <p className="m-0 rounded-xl bg-danger-bg px-3 py-2 text-[14px] text-red-900">
        การ์ดเร่งด่วน ควรติดตาม และติดต่อไม่ได้ จะส่งถึงคุณเสมอ ปิดไม่ได้
      </p>
      <button type="submit" disabled={pending} className={`${saveButton} sm:w-full`}>
        {pending ? "กำลังบันทึก…" : "บันทึกการแจ้งเตือน"}
      </button>
      {state && (
        <p
          role="status"
          className={`m-0 text-[15px] font-semibold ${state.ok ? "text-ok" : "text-danger"}`}
        >
          {state.message}
        </p>
      )}
    </form>
  );
}
