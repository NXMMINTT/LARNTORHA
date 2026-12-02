import { cookies } from "next/headers";
import Link from "next/link";
import type { ReactNode } from "react";

import { Face, Logo } from "./Brand";
import { LangToggle } from "./i18n/LangToggle";

/** Round mascot-face avatar (น้องหลาน). `inverted` = white disc for red backgrounds. */
export function BrandMark({
  className = "size-9",
  inverted = false,
}: {
  className?: string;
  inverted?: boolean;
}) {
  return (
    <span
      aria-hidden
      className={`flex shrink-0 items-center justify-center overflow-hidden rounded-full ${inverted ? "bg-white" : "bg-[#FFF1EA]"} ${className}`}
    >
      <Face className="size-[92%] translate-y-[3%]" />
    </span>
  );
}

export async function SiteHeader({ children }: { children?: ReactNode }) {
  const lang = (await cookies()).get("lang")?.value === "en" ? "en" : "th";
  return (
    <header className="border-b border-line bg-white">
      <div className="mx-auto flex min-h-16 w-full max-w-6xl items-center justify-between gap-2 px-4 py-2">
        <Link href="/" aria-label="หลานโทรหา หน้าแรก" className="flex items-center">
          <Logo className="h-10 w-auto sm:h-11" />
        </Link>
        <nav className="flex items-center gap-1 sm:gap-2">
          {/* language first, the page's main action last (rightmost), like the home navbar */}
          <LangToggle lang={lang} inline />
          {children}
        </nav>
      </div>
    </header>
  );
}

export function SiteFooter() {
  return (
    <footer className="mt-auto border-t border-line bg-slate-50">
      <div className="mx-auto w-full max-w-6xl space-y-2 px-4 py-6 text-sm text-ink-muted">
        <p>
          ไม่ใช่สายด่วน ไม่ใช่ระบบเฝ้าระวัง 24 ชั่วโมง และไม่ใช่การวินิจฉัยโรค · เหตุฉุกเฉินโทร{" "}
          <a href="tel:1669" className="inline-flex min-h-11 items-center font-bold text-danger underline">
            1669
          </a>
        </p>
        <p>
          <Link href="/privacy" className="inline-flex min-h-11 items-center underline underline-offset-4 hover:text-brand-900">
            นโยบายความเป็นส่วนตัว (ร่าง)
          </Link>
        </p>
      </div>
    </footer>
  );
}
