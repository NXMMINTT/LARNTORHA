"use client";
// Navigation of the อสม. console (/dashboard/*, /demo), option B chosen by the team on
// 2026-11-21: sidebar on desktop (lg+), top bar + drawer on mobile. Only real pages are listed.
import {
  Gauge,
  BookOpen,
  CalendarDays,
  ClipboardList,
  FlaskConical,
  LayoutDashboard,
  LogOut,
  MapPinHouse,
  Menu,
  MessageCircle,
  Settings,
  Users,
  X,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

import { logoutAction } from "@/app/login/actions";
import { Face, Logo } from "@/components/Brand";
import { LangToggle } from "@/components/i18n/LangToggle";

export interface ConsoleUser {
  name: string;
  tambon: string;
  referralCode: string;
  lineLinked: boolean;
}

type NavItem = {
  label: string;
  href: string;
  icon: LucideIcon;
  badge?: number;
  /** "alert" = red count (needs action), default = neutral count. */
  tone?: "alert";
};
type NavGroup = { title: string; items: NavItem[] };

const PAGES: [prefix: string, title: string][] = [
  ["/dashboard/visit", "ควรเยี่ยมก่อน"],
  ["/dashboard/tasks", "งาน 9Q"],
  ["/dashboard/elders/", "สรุปรายวันผู้สูงอายุ"],
  ["/dashboard/elders", "ผู้สูงอายุทั้งหมด"],
  ["/dashboard/digest", "สรุปรายวันย้อนหลัง"],
  ["/dashboard/test-report", "ผลการทดสอบ"],
  ["/dashboard/guide", "คู่มือ อสม."],
  ["/dashboard/settings", "ตั้งค่า"],
  ["/demo", "โหมดเดโม"],
];

function pageTitle(pathname: string): string {
  return PAGES.find(([p]) => pathname.startsWith(p))?.[1] ?? "ภาพรวมวันนี้";
}

/** Every nav item is its own page; the longest matching prefix owns the current page. */
const NAV_PAGES = [
  "/dashboard/visit",
  "/dashboard/tasks",
  "/dashboard/elders", // list and /dashboard/elders/[id]
  "/dashboard/digest",
  "/dashboard/test-report",
  "/dashboard/guide",
  "/dashboard/settings",
  "/demo",
];

function activeHref(pathname: string): string {
  return NAV_PAGES.find((p) => pathname === p || pathname.startsWith(`${p}/`)) ?? "/dashboard";
}

export function ConsoleNav({
  user,
  counts,
  demo,
  lang,
}: {
  user: ConsoleUser;
  counts: { visitFirst: number; tasks: number; elders: number };
  demo: boolean;
  lang: "th" | "en";
}) {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const close = () => setOpen(false);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", onKey);
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden"; // the page behind the menu does not scroll
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = prev;
    };
  }, [open]);

  const groups: NavGroup[] = [
    {
      title: "งานวันนี้",
      items: [
        { label: "ภาพรวมวันนี้", href: "/dashboard", icon: LayoutDashboard },
        {
          label: "ควรเยี่ยมก่อน",
          href: "/dashboard/visit",
          icon: MapPinHouse,
          badge: counts.visitFirst,
          tone: "alert",
        },
        {
          label: "งาน 9Q",
          href: "/dashboard/tasks",
          icon: ClipboardList,
          badge: counts.tasks,
          tone: "alert",
        },
        { label: "ผู้สูงอายุทั้งหมด", href: "/dashboard/elders", icon: Users, badge: counts.elders },
      ],
    },
    {
      title: "ย้อนหลัง",
      items: [
        { label: "สรุปรายวัน", href: "/dashboard/digest", icon: CalendarDays },
        { label: "ผลการทดสอบ", href: "/dashboard/test-report", icon: Gauge },
      ],
    },
    {
      title: "เครื่องมือ",
      items: [
        ...(demo ? [{ label: "โหมดเดโม", href: "/demo", icon: FlaskConical }] : []),
        { label: "คู่มือ อสม.", href: "/dashboard/guide", icon: BookOpen },
        { label: "ตั้งค่า / เชื่อม LINE", href: "/dashboard/settings", icon: Settings },
      ],
    },
  ];
  const current = activeHref(pathname);

  return (
    <>
      {/* ---------------------------------------------------------- mobile top bar */}
      {/* 5 Dec: logo on the left, language and the menu button on the right (thumb side) */}
      <header className="sticky top-0 z-40 flex min-h-14 items-center justify-between gap-2 border-b border-slate-200 bg-white/95 px-3 backdrop-blur lg:hidden">
        <Link href="/dashboard" aria-label="หลานโทรหา ภาพรวมวันนี้" className="flex items-center">
          <Logo priority className="h-9 w-auto" />
        </Link>
        <div className="flex items-center gap-1">
          <LangToggle lang={lang} inline />
          <button
            type="button"
            onClick={() => setOpen(true)}
            aria-expanded={open}
            aria-controls="console-menu"
            aria-label="เปิดเมนู"
            className="inline-flex size-11 items-center justify-center rounded-full text-ink hover:bg-slate-100"
          >
            <Menu aria-hidden className="size-6" />
          </button>
        </div>
      </header>

      {/* ---------------------------------------------------------- desktop top bar */}
      <div className="sticky top-0 z-30 hidden min-h-16 items-center justify-between gap-4 border-b border-slate-200 bg-white/95 px-10 backdrop-blur lg:ml-64 lg:flex">
        <span className="text-[15px] font-semibold text-ink">{pageTitle(pathname)}</span>
        <LangToggle lang={lang} inline />
      </div>

      {/* ---------------------------------------------------------- mobile menu (full screen) */}
      {open && (
        <div
          id="console-menu"
          role="dialog"
          aria-modal="true"
          aria-label="เมนูคอนโซล อสม."
          className="fixed inset-0 z-50 flex flex-col bg-white lg:hidden"
        >
          <div className="flex min-h-14 shrink-0 items-center justify-between gap-2 px-3">
            <Link href="/dashboard" onClick={close} aria-label="หลานโทรหา ภาพรวมวันนี้">
              <Logo className="h-9 w-auto" />
            </Link>
            <button
              type="button"
              onClick={close}
              aria-label="ปิดเมนู"
              className="inline-flex size-11 items-center justify-center rounded-full bg-slate-100 text-ink hover:bg-slate-200"
            >
              <X aria-hidden className="size-5" />
            </button>
          </div>

          <div className="flex flex-1 flex-col gap-3 overflow-y-auto px-4 pb-3">
            <div className="flex items-center gap-3 rounded-2xl bg-brand-50 p-3">
              <span className="flex size-14 shrink-0 items-center justify-center rounded-full bg-white">
                <Face className="size-11" />
              </span>
              <div className="min-w-0 leading-snug">
                <p className="m-0 truncate text-[17px] font-bold text-ink">สวัสดี {user.name}</p>
                <p className="m-0 truncate text-[14px] text-ink-muted">อสม. {user.tambon}</p>
              </div>
            </div>

            <nav aria-label="เมนูหลัก">
              <ul className="m-0 grid list-none grid-cols-2 gap-2.5 p-0">
                {groups
                  .flatMap((g) => g.items)
                  .map(({ label, href, icon: I, badge, tone }) => {
                    const on = href === current;
                    return (
                      <li key={href}>
                        <Link
                          href={href}
                          onClick={close}
                          aria-current={on ? "page" : undefined}
                          className={`relative flex min-h-24 h-full flex-col items-center justify-center gap-2 rounded-2xl border px-2 py-3 text-center text-[15px] leading-snug transition-colors ${on ? "border-brand-600 bg-brand-50 font-bold text-brand-900" : "border-slate-200 font-semibold text-ink hover:bg-slate-50"}`}
                        >
                          <I aria-hidden className="size-6 shrink-0 text-brand-600" />
                          {label}
                          {badge ? (
                            <span
                              className={`absolute right-2 top-2 inline-flex min-w-6 items-center justify-center rounded-full px-1.5 text-[12px] font-bold ${tone === "alert" ? "bg-brand-900 text-white" : "bg-slate-100 text-ink-muted"}`}
                            >
                              {badge}
                              <span className="sr-only"> รายการ</span>
                            </span>
                          ) : null}
                        </Link>
                      </li>
                    );
                  })}
              </ul>
            </nav>
          </div>

          <div className="flex shrink-0 flex-col gap-2 border-t border-slate-200 px-4 pb-[max(1rem,env(safe-area-inset-bottom))] pt-3">
            <div className="flex items-center justify-between gap-2 text-[14px]">
              <span className="text-ink-muted">รหัสให้ครอบครัวสมัคร</span>
              <span className="rounded-md bg-slate-100 px-2 py-0.5 font-mono text-[14px] font-bold tracking-wider text-brand-900">
                {user.referralCode}
              </span>
            </div>
            <Link
              href="/dashboard/settings"
              onClick={close}
              className="flex min-h-9 items-center gap-1.5 text-[14px] hover:underline"
            >
              <MessageCircle
                aria-hidden
                className={`size-4 ${user.lineLinked ? "text-[#06c755]" : "text-ink-muted"}`}
              />
              <span className={user.lineLinked ? "text-ink" : "text-ink-muted"}>
                {user.lineLinked ? "เชื่อม LINE แล้ว" : "ยังไม่ได้เชื่อม LINE"}
              </span>
            </Link>
            <form action={logoutAction}>
              <button
                type="submit"
                className="inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-full bg-brand-600 px-6 text-[17px] font-bold text-white transition hover:bg-brand-900"
              >
                <LogOut aria-hidden className="size-5" /> ออกจากระบบ
              </button>
            </form>
          </div>
        </div>
      )}

      {/* ---------------------------------------------------------- sidebar (laptop) */}
      <aside
        id="console-sidebar"
        aria-label="เมนูคอนโซล อสม."
        className="fixed inset-y-0 left-0 z-50 hidden w-64 flex-col border-r border-slate-200 bg-white lg:flex"
      >
        <div className="flex min-h-16 items-center justify-between gap-2 px-4">
          <Link href="/dashboard" aria-label="หลานโทรหา ภาพรวมวันนี้">
            <Logo className="h-11 w-auto" />
          </Link>
        </div>

        <nav aria-label="เมนูหลัก" className="flex flex-1 flex-col gap-4 overflow-y-auto px-3 pt-1">
          {groups.map((g) => (
            <div key={g.title} className="flex flex-col gap-0.5">
              <div className="px-3 pb-1 text-[11px] font-semibold text-ink-muted/80">{g.title}</div>
              {g.items.map(({ label, href, icon: I, badge, tone }) => {
                const on = href === current;
                return (
                  <Link
                    key={href}
                    href={href}
                    onClick={close}
                    aria-current={on ? "page" : undefined}
                    className={`flex min-h-11 items-center gap-3 rounded-xl px-3 text-[14px] transition-colors ${on ? "bg-brand-50 font-bold text-brand-900" : "font-medium text-ink-muted hover:bg-slate-100 hover:text-ink"}`}
                  >
                    <I aria-hidden className="size-5 shrink-0" />
                    <span className="flex-1">{label}</span>
                    {badge ? (
                      <span
                        className={`inline-flex min-w-6 items-center justify-center rounded-full px-1.5 text-[12px] font-bold ${tone === "alert" ? "bg-brand-900 text-white" : "bg-slate-100 text-ink-muted"}`}
                      >
                        {badge}
                        <span className="sr-only"> รายการ</span>
                      </span>
                    ) : null}
                  </Link>
                );
              })}
            </div>
          ))}
        </nav>

        <div className="flex flex-col gap-1.5 border-t border-slate-200 px-4 py-3 text-[12px]">
          <div className="flex items-center justify-between gap-2">
            <span className="text-ink-muted">รหัสให้ครอบครัวสมัคร</span>
            <span className="rounded-md bg-slate-100 px-2 py-0.5 font-mono text-[13px] font-bold tracking-wider text-brand-900">
              {user.referralCode}
            </span>
          </div>
          <Link
            href="/dashboard/settings"
            onClick={close}
            className="flex min-h-8 items-center gap-1.5 hover:underline"
          >
            <MessageCircle
              aria-hidden
              className={`size-4 ${user.lineLinked ? "text-[#06c755]" : "text-ink-muted"}`}
            />
            <span className={user.lineLinked ? "text-ink" : "text-ink-muted"}>
              {user.lineLinked ? "เชื่อม LINE แล้ว" : "ยังไม่ได้เชื่อม LINE"}
            </span>
          </Link>
        </div>

        <div className="flex items-center gap-2 border-t border-slate-200 px-4 py-3">
          <span
            aria-hidden
            className="flex size-9 shrink-0 items-center justify-center rounded-full bg-brand-100 text-sm font-bold text-brand-900"
          >
            {user.name.replace(/^พี่/, "").slice(0, 1)}
          </span>
          <span className="flex min-w-0 flex-1 flex-col leading-tight">
            <span className="truncate text-[13px] font-bold text-ink">{user.name}</span>
            <span className="truncate text-[12px] text-ink-muted">อสม. {user.tambon}</span>
          </span>
          <form action={logoutAction}>
            <button
              type="submit"
              title="ออกจากระบบ"
              aria-label="ออกจากระบบ"
              className="inline-flex size-11 items-center justify-center rounded-full text-ink-muted hover:bg-slate-100 hover:text-ink"
            >
              <LogOut aria-hidden className="size-[18px]" />
            </button>
          </form>
        </div>
      </aside>
    </>
  );
}
