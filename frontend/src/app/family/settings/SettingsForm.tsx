"use client";
import { Save } from "lucide-react";
import { useActionState } from "react";

import type { AssistantSettingsData } from "@/lib/types";

import { saveSettingsAction, type SettingsState } from "./actions";

const field = "min-h-12 w-full rounded-xl border border-line bg-white px-3 text-[17px]";
const label = "flex flex-col gap-1 text-[16px] font-semibold text-ink";
const hint = "text-[14px] font-normal text-ink-muted";

export function SettingsForm({ elderId, data }: { elderId: string; data: AssistantSettingsData }) {
  const [state, action, pending] = useActionState<SettingsState, FormData>(
    saveSettingsAction,
    null,
  );
  // After a failed save, keep what was typed (CLAUDE.md §1: React resets uncontrolled forms).
  const v = state?.values ?? data.settings;
  return (
    <form action={action} className="flex flex-col gap-5" key={JSON.stringify(v)}>
      <input type="hidden" name="elder_id" value={elderId} />
      <label className={label}>
        ชื่อของผู้ช่วย
        <span className={hint}>ค่าเริ่มต้น &ldquo;น้องหลาน&rdquo; · ผู้ช่วยยังบอกทุกสายว่าเป็น AI</span>
        <input
          name="assistant_name"
          defaultValue={v.assistant_name}
          maxLength={20}
          className={field}
        />
      </label>
      <label className={label}>
        คำที่ใช้เรียกผู้สูงอายุ
        <span className={hint}>เช่น คุณยาย แม่ใหญ่ พ่ออุ้ย · เว้นว่าง = ใช้ชื่อที่สมัครไว้</span>
        <input
          name="address_as"
          defaultValue={v.address_as ?? ""}
          maxLength={20}
          className={field}
        />
      </label>
      <label className={label}>
        เสียง
        <span className={hint}>เลือกจากเสียงสำเร็จรูปเท่านั้น (ไม่โคลนเสียงคนจริง)</span>
        <span className={hint}>เสียงผู้ชายแทนตัวว่า “ผม” ลงท้าย “ครับ” · เสียงผู้หญิงแทนตัวว่า “หนู” ลงท้าย “ค่ะ”</span>
        <select name="voice" defaultValue={v.voice} className={field}>
          {data.voices.map((o) => (
            <option key={o.key} value={o.key}>
              {o.label}
            </option>
          ))}
        </select>
      </label>
      <label className={label}>
        ภาษาถิ่น
        <span className={hint}>ผู้ช่วยจะแทรกคำถิ่นง่าย ๆ เช่น คำทักทาย แต่พูดภาษากลางเป็นหลัก</span>
        <select name="dialect" defaultValue={v.dialect} className={field}>
          {data.dialects.map((o) => (
            <option key={o.key} value={o.key}>
              {o.label}
            </option>
          ))}
        </select>
      </label>
      <label className={label}>
        เรื่องที่ไม่ให้พูดถึง
        <span className={hint}>ไม่เกิน 3 เรื่อง คั่นด้วยจุลภาค เช่น เรื่องสามีที่เสียไปแล้ว</span>
        <textarea
          name="avoid_topics"
          defaultValue={v.avoid_topics.join(", ")}
          rows={2}
          maxLength={140}
          className={`${field} py-2`}
        />
      </label>
      <p className="m-0 text-[14px] text-ink-muted">
        เวลาโทรเปลี่ยนได้โดยติดต่อ อสม. ในพื้นที่ · ผู้ช่วยไม่แนะนำยาและไม่ถามเรื่องเงินไม่ว่าตั้งค่าอย่างไร
      </p>
      <button
        type="submit"
        disabled={pending}
        className="inline-flex min-h-14 items-center justify-center gap-2 rounded-full bg-brand-600 text-[18px] font-bold text-white disabled:opacity-50"
      >
        <Save aria-hidden className="size-5" /> {pending ? "กำลังบันทึก…" : "บันทึก"}
      </button>
      {state && (
        <p role="status" className={`m-0 text-[16px] ${state.ok ? "text-ok" : "text-danger"}`}>
          {state.message}
        </p>
      )}
    </form>
  );
}
