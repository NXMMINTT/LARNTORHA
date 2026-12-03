// /dashboard/consent — PDPA consent of a person trying the system (§00.3 phase 5).
import { ShieldCheck } from "lucide-react";
import type { Metadata } from "next";

import { testerConsentAction, withdrawTesterConsentAction } from "@/app/dashboard/actions";
import { getTesterConsent } from "@/lib/api";
import { formatThaiDateTime } from "@/lib/format";

export const metadata: Metadata = { title: "ความยินยอมของผู้ทดสอบ", robots: { index: false } };

const POINTS = [
  "การทดสอบนี้ใช้ข้อมูลสมมติทั้งหมด ห้ามใส่ชื่อ เบอร์ ที่อยู่ หรือข้อมูลสุขภาพของคนจริง",
  "เสียงที่พูดในหน้า /call ถูกแปลงเป็นข้อความด้วย Amazon Transcribe เพื่อคุยกับ AI ระบบไม่บันทึกไฟล์เสียง",
  "ระบบเก็บสรุปของสาย ตัวเลขการใช้งาน (เวลา ความเร็ว ปัญหาที่พบ ค่าใช้จ่าย) เพื่อปรับปรุงระบบและรายงานผลการแข่งขัน",
  "ข้อมูลประมวลผลบน AWS ภูมิภาคสิงคโปร์ (ap-southeast-1) และ ElevenLabs (สร้างเสียง)",
  "ถอนความยินยอมได้ทุกเมื่อ ทีมจะลบข้อมูลการทดสอบของคุณทั้งหมด",
];

export default async function TesterConsentPage() {
  const c = await getTesterConsent();
  return (
    <div className="flex w-full flex-col gap-5 px-4 py-6 sm:px-6 lg:px-10 lg:py-8 2xl:px-14">
      <h1 className="m-0 flex items-center gap-2 text-[26px] font-extrabold text-ink">
        <ShieldCheck aria-hidden className="size-7 text-brand-600" /> ความยินยอมของผู้ทดสอบ (PDPA)
      </h1>
      <ul className="m-0 flex flex-col gap-2 pl-5 text-[17px] leading-relaxed text-ink">
        {POINTS.map((p) => (
          <li key={p}>{p}</li>
        ))}
      </ul>
      {c.consented ? (
        <div className="flex flex-col gap-3 rounded-2xl bg-ok-bg p-4">
          <p className="m-0 text-[17px] text-ink">
            ยินยอมแล้วเมื่อ {c.given_at ? formatThaiDateTime(c.given_at) : "-"} (ฉบับ {c.version})
            {c.contact_ok ? " · ยินดีให้ทีมติดต่อสอบถามผล" : ""}
          </p>
          <form action={withdrawTesterConsentAction}>
            <button
              type="submit"
              className="inline-flex min-h-11 items-center rounded-full border border-line bg-white px-4 text-[16px] font-semibold text-danger"
            >
              ถอนความยินยอม
            </button>
          </form>
        </div>
      ) : (
        <form
          action={testerConsentAction}
          className="flex flex-col gap-3 rounded-2xl border border-line bg-white p-4"
        >
          <label className="flex min-h-11 items-start gap-2 text-[17px]">
            <input type="checkbox" name="agree" required className="mt-1.5 size-5" />
            ฉันอ่านแล้วและยินยอมเข้าร่วมทดสอบตามข้อข้างบน
          </label>
          <label className="flex min-h-11 items-start gap-2 text-[17px]">
            <input type="checkbox" name="contact_ok" className="mt-1.5 size-5" />
            ยินดีให้ทีมติดต่อสอบถามผลการทดสอบ (ไม่บังคับ)
          </label>
          <button
            type="submit"
            className="inline-flex min-h-12 items-center justify-center self-start rounded-full bg-brand-600 px-6 text-[17px] font-bold text-white"
          >
            ยินยอมและเริ่มทดสอบ
          </button>
        </form>
      )}
    </div>
  );
}
