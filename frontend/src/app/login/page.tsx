// /login (CLAUDE.md §7.2). One door for both groups:
// - อสม. sign in here (accounts are created by staff with scripts/create_osm.py, no self sign-up)
// - families who are new are sent to /register to sign an elder up for the service
// One card with /register (user decision 2026-12-03, sliding sign-in / sign-up card): here the form
// is on the left and the pink panel on the right invites families to sign up; on /register the pink
// panel is on the left. Going between the two pages, the pink panel slides across the card
// (React <ViewTransition>, same name on both pages).
import { ArrowRight, UserPlus } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { ViewTransition } from "react";

import { Mascot } from "@/components/Brand";
import { SiteHeader } from "@/components/SiteChrome";
import { SoftBackdrop } from "@/components/public/SoftBackdrop";

import { LoginForm } from "./LoginForm";

export const metadata: Metadata = { title: "เข้าสู่ระบบ", robots: { index: false } };

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { expired } = await searchParams;

  return (
    <div className="theme-public relative isolate flex min-h-svh flex-col overflow-hidden bg-white text-ink antialiased">
      <SoftBackdrop />
      <SiteHeader>
        <Link
          href="/register"
          className="inline-flex min-h-11 items-center gap-1.5 whitespace-nowrap rounded-full border border-brand-100 bg-white px-4 text-[14px] font-semibold text-brand-600 hover:bg-brand-50"
        >
          <UserPlus aria-hidden className="size-4" /> สมัครบริการ
        </Link>
      </SiteHeader>

      <main className="flex flex-1 flex-col md:p-6">
        <ViewTransition name="auth-card" share="auth-morph" default="none">
          <div className="mx-auto grid w-full max-w-[1180px] flex-1 overflow-hidden bg-white md:my-auto md:min-h-[560px] md:flex-none md:grid-cols-[1fr_400px] md:rounded-[32px] md:shadow-[0_40px_90px_-30px_rgba(120,30,30,.45)] md:ring-1 md:ring-[#f3e4e0]">
            {/* left: sign in, curved edge over the pink side */}
            <div className="relative z-10 flex flex-col justify-center rounded-b-[32px] bg-white px-6 pb-12 pt-10 sm:px-10 md:-mr-12 md:rounded-b-none md:rounded-r-[56px] md:px-16 md:py-10">
              <div className="mx-auto w-full max-w-[420px]">
                <p className="m-0 text-[14px] font-semibold text-brand-600">สำหรับ อสม.</p>
                <h1 className="m-0 mt-2 text-[28px] font-extrabold text-[#3b2420]">เข้าสู่ระบบ</h1>
                <p className="m-0 mb-7 mt-1 text-[15px] text-ink-muted">
                  ดูว่าวันนี้<strong className="font-bold text-[#3b2420]">ควรไปเยี่ยมใครก่อน</strong>{" "}
                  ด้วยเบอร์โทรที่ลงทะเบียนไว้กับระบบ
                </p>
                <LoginForm expired={expired === "1"} />
                <p className="m-0 mt-5 text-center text-[14px] text-ink-muted">
                  ลืมรหัสผ่าน หรือยังไม่มีบัญชี อสม. ติดต่อ รพ.สต. ในพื้นที่
                </p>
              </div>
            </div>

            {/* right: pink panel, the way over to sign up (slides to the left on /register) */}
            <ViewTransition name="auth-panel" share="auth-morph" default="none">
              <section className="relative -mt-8 flex flex-col bg-gradient-to-br from-[#fff1ea] via-[#ffe6df] to-[#ffd9d3] px-6 pb-8 pt-16 text-center md:mt-0 md:py-10 md:pl-16 md:pr-12">
                <div className="flex flex-1 flex-col items-center justify-center">
                  <Mascot
                    pose="wink"
                    priority
                    className="h-28 w-auto animate-bob drop-shadow-[0_12px_16px_rgba(120,30,30,.18)] md:h-32"
                  />
                  <p className="m-0 mt-5 text-[14px] font-semibold text-brand-600">เป็นลูกหลาน?</p>
                  <h2 className="m-0 mt-1 text-[24px] font-extrabold leading-snug text-[#3b2420] md:text-[26px]">
                    ให้ผู้ใหญ่ที่บ้าน
                    <br />
                    <span className="text-brand-600">มีคนถามไถ่ทุกวัน</span>
                  </h2>
                  <p className="m-0 mt-2 text-[15px] text-[#7a5a52]">
                    สมัครให้ผู้สูงอายุ 5 ขั้น ใช้เวลาประมาณ 5 นาที
                  </p>
                  <Link
                    href="/register"
                    className="mt-6 inline-flex min-h-12 items-center gap-1.5 rounded-full border-2 border-brand-600 bg-white/60 px-7 text-[16px] font-bold text-brand-600 transition hover:bg-brand-600 hover:text-white"
                  >
                    สมัครบริการ <ArrowRight aria-hidden className="size-4" />
                  </Link>
                </div>
                <p className="m-0 mt-8 text-[13px] leading-relaxed text-[#7a5a52]">
                  ไม่ใช่สายด่วน ไม่ใช่ระบบเฝ้าระวัง 24 ชั่วโมง และไม่ใช่การวินิจฉัยโรค · เหตุฉุกเฉินโทร{" "}
                  <a href="tel:1669" className="font-bold text-brand-600">
                    1669
                  </a>{" "}
                  ·{" "}
                  <Link
                    href="/privacy"
                    className="underline underline-offset-2 hover:text-brand-600"
                  >
                    นโยบายความเป็นส่วนตัว (ร่าง)
                  </Link>
                </p>
              </section>
            </ViewTransition>
          </div>
        </ViewTransition>
      </main>
    </div>
  );
}
