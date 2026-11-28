"use client";
import { Trash2 } from "lucide-react";
import { useActionState } from "react";

import { deleteMemoryAction, type MemoryActionState } from "./actions";

/** One delete button (a record, or "all" when recordId is empty) with its own result message. */
export function DeleteButton({
  elderId,
  recordId,
  label,
}: {
  elderId: string;
  recordId?: string;
  label: string;
}) {
  const [state, action, pending] = useActionState<MemoryActionState, FormData>(
    deleteMemoryAction,
    null,
  );
  return (
    <form
      action={action}
      onSubmit={(e) => {
        if (!recordId && !window.confirm("ลบทุกเรื่องที่น้องหลานจำเกี่ยวกับคนนี้? ย้อนกลับไม่ได้")) {
          e.preventDefault();
        }
      }}
      className="flex items-center gap-2"
    >
      <input type="hidden" name="elder_id" value={elderId} />
      <input type="hidden" name="record_id" value={recordId ?? ""} />
      <button
        type="submit"
        disabled={pending}
        className={`inline-flex min-h-11 items-center gap-1.5 rounded-full px-4 text-[15px] font-semibold disabled:opacity-50 ${
          recordId ? "border border-line bg-white text-ink" : "bg-danger text-white"
        }`}
      >
        <Trash2 aria-hidden className="size-4" /> {pending ? "กำลังลบ…" : label}
      </button>
      {state && (
        <span role="status" className={`text-[14px] ${state.ok ? "text-ok" : "text-danger"}`}>
          {state.message}
        </span>
      )}
    </form>
  );
}
