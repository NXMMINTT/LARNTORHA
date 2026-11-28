"use client";
// The elder's call in LINE (CLAUDE.md §00.1) from the อสม. side: link the elder's own LINE with a
// one-time code, then send "น้องหลานโทรมา" (the call opens full-screen in LIFF).
import { MessageCircle, PhoneCall } from "lucide-react";
import { useActionState } from "react";

import { elderLineCodeAction, ringElderAction } from "@/app/dashboard/actions";

const btn =
  "inline-flex min-h-11 items-center justify-center gap-1.5 rounded-full px-4 text-[15px] font-semibold disabled:opacity-50";

export function ElderLinePanel({ elderId, linked }: { elderId: string; linked: boolean }) {
  const [code, makeCode, making] = useActionState(elderLineCodeAction, null);
  const [rang, ring, ringing] = useActionState(ringElderAction, null);
  return (
    <section className="flex flex-col gap-3 rounded-3xl border border-line bg-white p-5 shadow-sm">
      <h2 className="m-0 flex items-center gap-2 text-[17px] font-bold text-ink">
        <PhoneCall aria-hidden className="size-5 text-brand-600" /> สายน้องหลานผ่าน LINE
      </h2>
      <p className="m-0 text-[15px] text-ink-muted">
        {linked
          ? "ผู้สูงอายุเชื่อม LINE แล้ว กดปุ่มเพื่อส่งข้อความ “น้องหลานโทรมา” ให้กดรับสายใน LINE"
          : "ยังไม่ได้เชื่อม LINE ของผู้สูงอายุ สร้างรหัสแล้วช่วยพิมพ์ในแชต LINE หลานโทรหาบนมือถือของผู้สูงอายุ"}
      </p>
      <form action={ring}>
        <input type="hidden" name="elder_id" value={elderId} />
        <button
          type="submit"
          disabled={!linked || ringing}
          className={`${btn} w-full bg-ok text-white`}
        >
          <PhoneCall aria-hidden className="size-4" /> ให้น้องหลานโทรผ่าน LINE
        </button>
      </form>
      {rang && (
        <p role="status" className={`m-0 text-[15px] ${rang.ok ? "text-ok" : "text-danger"}`}>
          {rang.message}
        </p>
      )}
      <form action={makeCode}>
        <input type="hidden" name="elder_id" value={elderId} />
        <button
          type="submit"
          disabled={making}
          className={`${btn} w-full border border-line bg-white text-ink`}
        >
          <MessageCircle aria-hidden className="size-4" />
          {linked ? "สร้างรหัสใหม่ (เปลี่ยนเครื่อง)" : "สร้างรหัสเชื่อม LINE ของผู้สูงอายุ"}
        </button>
      </form>
      {code && (
        <div role="status" className="flex flex-col gap-1 text-[15px]">
          {code.code && (
            <p className="m-0 text-center text-[26px] font-bold tracking-wider text-ink">
              {code.code}
            </p>
          )}
          <p className={`m-0 ${code.ok ? "text-ink-muted" : "text-danger"}`}>{code.message}</p>
        </div>
      )}
      <p className="m-0 text-[13px] text-ink-muted">
        น้องหลานบอกทุกสายว่าเป็น AI · ไม่ใช่สายด่วน เหตุฉุกเฉินโทร 1669
      </p>
    </section>
  );
}
