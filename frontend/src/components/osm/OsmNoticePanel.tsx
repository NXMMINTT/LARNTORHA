"use client";
// The อสม.'s notice of the day (4 Dec): one ready-made line น้องหลาน says once in today's calls.
import { Megaphone } from "lucide-react";
import { useActionState } from "react";

import { osmNoticeAction } from "@/app/dashboard/actions";
import type { OsmNotice } from "@/lib/api";

export function OsmNoticePanel({ data }: { data: OsmNotice }) {
  const [state, action, pending] = useActionState(osmNoticeAction, null);
  return (
    <section
      aria-label="ประกาศของวันนี้"
      className="flex flex-col gap-3 rounded-3xl border border-slate-200 bg-white p-5"
    >
      <h2 className="m-0 flex items-center gap-2 text-[17px] font-bold text-ink">
        <Megaphone aria-hidden className="size-5 text-brand-600" /> ประกาศของวันนี้ให้น้องหลานบอก
      </h2>
      <p className="m-0 text-[15px] text-ink-muted">
        เลือกได้ 1 เรื่องต่อวัน น้องหลานจะแทรกในสายของผู้สูงอายุที่คุณดูแล 1 ครั้ง ตามข้อความสำเร็จรูป
      </p>
      <form action={action} className="flex flex-col gap-2 sm:flex-row">
        <select
          name="notice"
          defaultValue={data.key ?? ""}
          aria-label="ประกาศของวันนี้"
          className="min-h-11 flex-1 rounded-xl border border-line bg-white px-3 text-[16px]"
        >
          <option value="">ไม่มีประกาศวันนี้</option>
          {data.choices.map((c) => (
            <option key={c.key} value={c.key}>
              {c.label}
            </option>
          ))}
        </select>
        <button
          type="submit"
          disabled={pending}
          className="min-h-11 rounded-full bg-brand-600 px-5 text-[15px] font-semibold text-white disabled:opacity-50"
        >
          บันทึก
        </button>
      </form>
      {data.key && (
        <p className="m-0 text-[14px] text-ink-muted">
          น้องหลานจะบอกว่า: {data.choices.find((c) => c.key === data.key)?.text}
        </p>
      )}
      {state && (
        <p role="status" className={`m-0 text-[15px] ${state.ok ? "text-ok" : "text-danger"}`}>
          {state.message}
        </p>
      )}
    </section>
  );
}
