"use client";
// Navigation of the family (ลูกหลาน) pages, user decision 2026-12-05: same look as the อสม.
// sidebar (ConsoleNav) but only two pages — today's overview and the daily summary. Desktop (lg+):
// sidebar; phone (LINE/LIFF): two big tabs under the header, one tap each. Keeps ?elder=.
import { CalendarDays, LayoutDashboard, type LucideIcon } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { Logo } from "@/components/Brand";

const ITEMS: { label: string; path: string; icon: LucideIcon }[] = [
  { label: "ภาพรวมวันนี้", path: "/family", icon: LayoutDashboard },
  { label: "สรุปรายวัน", path: "/family/daily", icon: CalendarDays },
];

export function FamilyNav({ elderId, langToggle }: { elderId?: string; langToggle: ReactNode }) {
  const pathname = usePathname();
  const q = elderId ? `?elder=${encodeURIComponent(elderId)}` : "";
  const items = ITEMS.map((i) => ({ ...i, href: `${i.path}${q}`, on: pathname === i.path }));
  const title = items.find((i) => i.on)?.label ?? "ภาพรวมวันนี้";

  return (
    <>
      {/* ---------------------------------------------------------- phone: two tabs */}
      <nav
        aria-label="เมนูครอบครัว"
        className="sticky top-0 z-30 grid grid-cols-2 gap-2 border-b border-slate-200 bg-white/95 px-4 py-2 backdrop-blur lg:hidden"
      >
        {items.map(({ label, href, icon: I, on }) => (
          <Link
            key={href}
            href={href}
            aria-current={on ? "page" : undefined}
            className={`flex min-h-12 items-center justify-center gap-2 rounded-xl text-[16px] transition-colors ${on ? "bg-brand-50 font-bold text-brand-900" : "font-medium text-ink-muted hover:bg-slate-100 hover:text-ink"}`}
          >
            <I aria-hidden className="size-5 shrink-0" /> {label}
          </Link>
        ))}
      </nav>

      {/* ---------------------------------------------------------- desktop top bar */}
      <div className="sticky top-0 z-30 hidden min-h-16 items-center justify-between gap-4 border-b border-slate-200 bg-white/95 px-10 backdrop-blur lg:ml-64 lg:flex">
        <span className="text-[15px] font-semibold text-ink">{title}</span>
        {langToggle}
      </div>

      {/* ---------------------------------------------------------- desktop sidebar */}
      <aside
        aria-label="เมนูครอบครัว"
        className="fixed inset-y-0 left-0 z-40 hidden w-64 flex-col border-r border-slate-200 bg-white lg:flex"
      >
        <div className="flex min-h-16 items-center px-4">
          <Link href={`/family${q}`} aria-label="หลานโทรหา ภาพรวมวันนี้">
            <Logo className="h-11 w-auto" />
          </Link>
        </div>
        <nav aria-label="เมนูหลัก" className="flex flex-col gap-0.5 px-3 pt-1">
          <div className="px-3 pb-1 text-[11px] font-semibold text-ink-muted/80">สำหรับครอบครัว</div>
          {items.map(({ label, href, icon: I, on }) => (
            <Link
              key={href}
              href={href}
              aria-current={on ? "page" : undefined}
              className={`flex min-h-11 items-center gap-3 rounded-xl px-3 text-[15px] transition-colors ${on ? "bg-brand-50 font-bold text-brand-900" : "font-medium text-ink-muted hover:bg-slate-100 hover:text-ink"}`}
            >
              <I aria-hidden className="size-5 shrink-0" />
              <span className="flex-1">{label}</span>
            </Link>
          ))}
        </nav>
      </aside>
    </>
  );
}
