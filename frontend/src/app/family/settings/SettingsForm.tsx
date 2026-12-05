"use client";
// How น้องหลาน talks (§00.7 phase 3). 5 Dec redesign: its own card, short fields two per row.
import { Bot, Save } from "lucide-react";
import { useActionState } from "react";

import type { AssistantSettingsData } from "@/lib/types";

import { saveSettingsAction, type SettingsState } from "./actions";
import { CardHead, SaveRow, card, field, hint, label } from "./ui";

export function SettingsForm({ elderId, data }: { elderId: string; data: AssistantSettingsData }) {
  const [state, action, pending] = useActionState<SettingsState, FormData>(
    saveSettingsAction,
    null,
  );
  // After a failed save, keep what was typed (CLAUDE.md §1: React resets uncontrolled forms).
  const v = state?.values ?? data.settings;
  return (
    <form action={action} className={`${card} flex flex-col gap-5`} key={JSON.stringify(v)}>
      <input type="hidden" name="elder_id" value={elderId} />
      <CardHead
        icon={Bot}
        title="น้องหลานคุยอย่างไร"
        note="ชื่อ คำเรียก เสียง และภาษาถิ่น · ผู้ช่วยยังบอกทุกสายว่าเป็น AI"
      />
      <div className="grid grid-cols-1 gap-5 sm:grid-cols-2">
        <label className={label}>
          ชื่อของผู้ช่วย
          <input
            name="assistant_name"
            defaultValue={v.assistant_name}
            maxLength={20}
            className={field}
          />
          <span className={hint}>ค่าเริ่มต้น &ldquo;น้องหลาน&rdquo;</span>
        </label>
        <label className={label}>
          คำที่ใช้เรียกผู้สูงอายุ
          <input
            name="address_as"
            defaultValue={v.address_as ?? ""}
            maxLength={20}
            placeholder="เช่น คุณยาย แม่ใหญ่ พ่ออุ้ย"
            className={field}
          />
          <span className={hint}>เว้นว่าง = ใช้ชื่อที่สมัครไว้</span>
        </label>
        <label className={label}>
          เสียง
          <select name="voice" defaultValue={v.voice} className={field}>
            {data.voices.map((o) => (
              <option key={o.key} value={o.key}>
                {o.label}
              </option>
            ))}
          </select>
          <span className={hint}>
            เสียงสำเร็จรูปเท่านั้น (ไม่โคลนเสียงคนจริง) · ผู้ชาย “ผม/ครับ” · ผู้หญิง “หนู/ค่ะ”
          </span>
        </label>
        <label className={label}>
          ภาษาถิ่น
          <select name="dialect" defaultValue={v.dialect} className={field}>
            {data.dialects.map((o) => (
              <option key={o.key} value={o.key}>
                {o.label}
              </option>
            ))}
          </select>
          <span className={hint}>แทรกคำถิ่นง่าย ๆ เช่น คำทักทาย แต่พูดภาษากลางเป็นหลัก</span>
        </label>
        <label className={`${label} sm:col-span-2`}>
          เรื่องที่ไม่ให้พูดถึง
          <textarea
            name="avoid_topics"
            defaultValue={v.avoid_topics.join(", ")}
            rows={2}
            maxLength={140}
            placeholder="เช่น เรื่องสามีที่เสียไปแล้ว"
            className={`${field} py-2.5`}
          />
          <span className={hint}>ไม่เกิน 3 เรื่อง คั่นด้วยจุลภาค</span>
        </label>
      </div>
      <SaveRow
        pending={pending}
        text="บันทึก"
        state={state}
        note={
          <span className="inline-flex items-center gap-1.5">
            <Save aria-hidden className="size-4" /> ผู้ช่วยไม่แนะนำยาและไม่ถามเรื่องเงินไม่ว่าตั้งค่าอย่างไร
          </span>
        }
      />
    </form>
  );
}
