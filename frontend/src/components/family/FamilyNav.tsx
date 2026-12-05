"use client";
// Navigation of the family (ลูกหลาน) pages. Same look as the อสม. sidebar (ConsoleNav) on a
// laptop; on a phone (LINE/LIFF) an app-style bar at the bottom with four icons and short names,
// in reach of the thumb (user decision 2026-12-05: four pages — overview, daily summary, what
// น้องหลาน remembers, settings; "call grandma" stays a button on the overview). Keeps ?elder=.
import { Brain, CalendarDays, LayoutDashboard, Settings, type LucideIcon } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { Logo } from "@/components/Brand";

const ITEMS: { label: string; short: string; path: string; icon: LucideIcon }[] = [
  { label: "ภาพรวมวันนี้", short: "ภาพรวม", path: "/family", icon: LayoutDashboard },
  { label: "สรุปรายวัน", short: "รายวัน", path: "/family/daily", icon: CalendarDays },
  { label: "น้องหลานจำอะไรได้บ้าง", short: "ความจำ", path: "/family/memories", icon: Brain },
  { label: "ตั้งค่าและแจ้งเตือน", short: "ตั้งค่า", path: "/family/settings", icon: Settings },
];

export function FamilyNav({ elderId, langToggle }: { elderId?: string; langToggle: ReactNode }) {
  const pathname = usePathname();
  const q = elderId ? `?elder=${encodeURIComponent(elderId)}` : "";
  const items = ITEMS.map((i) => ({ ...i, href: `${i.path}${q}`, on: pathname === i.path }));
  const title = items.find((i) => i.on)?.label ?? "ภาพรวมวันนี้";

  return (
    <>
      {/* ---------------------------------------------------------- phone: bottom bar */}
      <nav
        aria-label="เมนูครอบครัว"
        className="fixed inset-x-0 bottom-0 z-40 border-t border-slate-200 bg-white/95 pb-[env(safe-area-inset-bottom)] backdrop-blur lg:hidden"
      >
        <ul className="m-0 grid list-none grid-cols-4 p-0">
          {items.map(({ label, short, href, icon: I, on }) => (
            <li key={href}>
              <Link
                href={href}
                aria-current={on ? "page" : undefined}
                aria-label={label}
                className={`flex min-h-16 flex-col items-center justify-center gap-1 text-[13px] leading-none transition-colors ${on ? "font-bold text-brand-600" : "font-medium text-ink-muted hover:text-ink"}`}
              >
                <span
                  className={`flex h-8 w-14 items-center justify-center rounded-full transition-colors ${on ? "bg-brand-50" : ""}`}
                >
                  <I aria-hidden className="size-6 shrink-0" />
                </span>
                {short}
              </Link>
            </li>
          ))}
        </ul>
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
