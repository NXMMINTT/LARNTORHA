import Link from "next/link";
import type { Metadata } from "next";

import { Mascot } from "@/components/Brand";
import { SiteFooter, SiteHeader } from "@/components/SiteChrome";

export const metadata: Metadata = { title: "ไม่พบหน้านี้ · หลานโทรหา" };

export default function NotFound() {
  return (
    <div className="theme-public flex min-h-dvh flex-col">
      <SiteHeader />
      <main className="flex flex-1 flex-col items-center justify-center gap-6 px-5 py-16 text-center">
        <Mascot pose="care" className="h-40 w-auto" />
        <div className="space-y-2">
          <h1 className="font-display text-[32px] font-bold text-brand-900">ไม่พบหน้านี้</h1>
          <p className="text-ink-muted">ลิงก์นี้อาจหมดอายุหรือย้ายไปที่อื่นแล้ว</p>
        </div>
        <div className="flex flex-wrap justify-center gap-3">
          <Link
            href="/"
            className="inline-flex min-h-11 items-center rounded-full bg-brand-900 px-6 font-semibold text-white hover:bg-brand-600"
          >
            กลับหน้าแรก
          </Link>
          <Link
            href="/login"
            className="inline-flex min-h-11 items-center rounded-full border border-line px-6 font-semibold text-brand-900 hover:bg-brand-50"
          >
            เข้าสู่ระบบ
          </Link>
        </div>
      </main>
      <SiteFooter />
    </div>
  );
}
