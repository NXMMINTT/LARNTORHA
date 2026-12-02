import { LogIn } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { SiteHeader } from "@/components/SiteChrome";
import { SoftBackdrop } from "@/components/public/SoftBackdrop";

import { RegisterForm } from "./RegisterForm";

export const metadata: Metadata = { title: "สมัครบริการ" };

// Same look as /login (user decision 2026-12-03): site nav on top, white page with SoftBackdrop,
// one big split card centred below. The steps slide sideways as you go forward and back.
export default function RegisterPage() {
  return (
    <div className="theme-public relative isolate flex min-h-svh flex-col overflow-hidden bg-white text-ink antialiased">
      <SoftBackdrop />
      <SiteHeader>
        <Link
          href="/login"
          className="inline-flex min-h-11 items-center gap-1.5 rounded-full border border-brand-100 bg-white whitespace-nowrap px-4 text-[14px] font-semibold text-brand-600 hover:bg-brand-50"
        >
          <LogIn aria-hidden className="size-4" /> เข้าสู่ระบบ<span className="-ml-0.5 max-sm:hidden">อสม.</span>
        </Link>
      </SiteHeader>
      <main className="flex flex-1 flex-col md:p-6">
        <RegisterForm lineOaUrl={process.env.NEXT_PUBLIC_LINE_OA_URL ?? null} />
      </main>
    </div>
  );
}
