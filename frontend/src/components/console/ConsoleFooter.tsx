// Footer of the อสม. console (2026-12-03): replaces the public HomeFooter there (no sign-up /
// sign-in links for someone already signed in), aligned with the full-width pages, and holds both
// required notices in one place: §7.3 (statuses are not a diagnosis) and §7.5 (not a hotline).
import { HeartPulse, Phone } from "lucide-react";
import Link from "next/link";

import { Face } from "@/components/Brand";

export function ConsoleFooter() {
  return (
    <footer className="mt-auto border-t border-slate-200 bg-white px-4 sm:px-6 lg:px-10 2xl:px-14">
      {/* §7.3: what the statuses on these pages mean */}
      <p className="m-0 max-w-5xl py-5 text-[13px] leading-relaxed text-ink-muted">
        ข้อมูลจากระบบหลานโทรหาเท่านั้น ไม่ใช่การวินิจฉัย · “ปกติ” หมายถึงไม่พบสัญญาณผิดปกติในสาย ไม่ได้ยืนยันว่าปลอดภัย ·
        สรุปและระดับความเสี่ยงสร้างโดย AI (Amazon Bedrock) · “ติดต่อไม่ได้” แปลว่าไม่รับสาย 2 ครั้ง
        ไม่ได้แปลว่าเกิดเหตุ
      </p>

      <div className="flex flex-col gap-4 border-t border-slate-100 py-4 lg:flex-row lg:items-center lg:justify-between">
        <div className="flex items-center gap-3">
          <Face className="size-8" />
          <p className="m-0 text-[13px] text-ink-muted">
            <span className="font-semibold text-ink">หลานโทรหา</span> · ไม่ใช่สายด่วน ไม่ใช่ระบบเฝ้าระวัง
            24 ชั่วโมง และไม่ใช่การวินิจฉัยโรค · ระบบไม่ได้เรียกรถพยาบาลเอง ·{" "}
            <Link href="/privacy" className="whitespace-nowrap underline hover:text-ink">
              นโยบายความเป็นส่วนตัว (ร่าง)
            </Link>
          </p>
        </div>

        {/* §7.5: emergency number always one tap away */}
        <div className="flex shrink-0 flex-wrap items-center gap-2 max-lg:[&>a]:flex-1">
          <a
            href="tel:1669"
            className="inline-flex min-h-11 items-center justify-center gap-2 whitespace-nowrap rounded-full bg-danger px-4 text-[14px] font-semibold text-white hover:bg-red-700"
          >
            <Phone aria-hidden className="size-4" /> เหตุฉุกเฉิน <strong>1669</strong>
          </a>
          <a
            href="tel:1323"
            className="inline-flex min-h-11 items-center justify-center gap-2 whitespace-nowrap rounded-full border border-slate-200 px-4 text-[14px] text-ink hover:bg-slate-50"
          >
            <HeartPulse aria-hidden className="size-4 text-brand-600" /> สุขภาพจิต{" "}
            <strong className="text-brand-600">1323</strong>
          </a>
        </div>
      </div>
    </footer>
  );
}
