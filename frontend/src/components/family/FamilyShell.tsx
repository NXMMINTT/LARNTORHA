// Frame of the family pages (/family, daily, memories, settings): the site header on phones, the family
// menu (FamilyNav) once signed in, the page and the footer. Without a menu it is the plain site
// frame (sign-in via LIFF).
import { cookies } from "next/headers";
import type { ReactNode } from "react";

import Link from "next/link";

import { SiteFooter, SiteHeader } from "@/components/SiteChrome";
import { LangToggle } from "@/components/i18n/LangToggle";

import { FamilyNav } from "./FamilyNav";

export async function FamilyShell({
  nav,
  elderId,
  children,
}: {
  nav: boolean;
  elderId?: string;
  children: ReactNode;
}) {
  const lang = (await cookies()).get("lang")?.value === "en" ? "en" : "th";
  return (
    <>
      <div className={nav ? "lg:hidden" : undefined}>
        <SiteHeader />
      </div>
      {nav && <FamilyNav elderId={elderId} langToggle={<LangToggle lang={lang} inline />} />}
      {/* on a phone the menu is a bar at the bottom: keep the footer above it */}
      <div
        className={`flex flex-1 flex-col ${nav ? "pb-[calc(4.25rem+env(safe-area-inset-bottom))] lg:ml-64 lg:pb-0" : ""}`}
      >
        {children}
        {nav ? <FamilyFooter /> : <SiteFooter />}
      </div>
    </>
  );
}

/** One small line (5 Dec: the full site footer looked heavy in LINE), same required text (§7.5). */
function FamilyFooter() {
  return (
    <footer className="mt-auto border-t border-line px-4 py-3 text-center text-[13px] leading-relaxed text-ink-muted">
      ไม่ใช่สายด่วน ไม่ใช่ระบบเฝ้าระวัง 24 ชั่วโมง และไม่ใช่การวินิจฉัยโรค · เหตุฉุกเฉินโทร{" "}
      <a href="tel:1669" className="font-bold text-danger underline">
        1669
      </a>{" "}
      ·{" "}
      <Link href="/privacy" className="underline underline-offset-2">
        นโยบายความเป็นส่วนตัว
      </Link>
    </footer>
  );
}
