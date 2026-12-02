// Footer of the home page, reused on /register and the อสม. console (team decision 2026-11-21).
// Redesign 2 Dec: brand + menu + hotline cards, then a bottom bar with the §7.5 disclaimer.
import { HeartPulse, Siren } from "lucide-react";
import Link from "next/link";

import { Logo } from "@/components/Brand";

const ACCOUNT = [
  ["/register", "สมัครบริการ"],
  ["/login", "เข้าสู่ระบบ อสม."],
  ["/privacy", "นโยบายความเป็นส่วนตัว (ร่าง)"],
] as const;

const HOTLINES = [
  { tel: "1669", label: "เหตุฉุกเฉิน", icon: Siren },
  { tel: "1323", label: "สุขภาพจิต", icon: HeartPulse },
] as const;

const heading = "m-0 text-[14px] font-bold text-[#5b3a31]";
const link =
  "inline-flex min-h-9 items-center text-[15px] text-ink-muted transition-colors hover:text-brand-600";

export function HomeFooter() {
  return (
    <footer className="border-t border-brand-100 bg-[#fff8f5]">
      <div className="mx-auto grid max-w-[1100px] gap-x-10 gap-y-6 px-5 py-8 sm:grid-cols-2 md:px-6 lg:grid-cols-[1.3fr_1fr_1.2fr]">
        {/* brand */}
        <div className="flex flex-col gap-2.5 sm:col-span-2 lg:col-span-1">
          <Logo className="h-11 w-auto self-start" />
          <p className="m-0 max-w-[300px] text-[15px] leading-relaxed text-ink-muted">
            ผู้ช่วย AI โทรไปเป็นเพื่อนคุยกับผู้สูงอายุทุกวัน แล้วส่งสรุปให้ลูกหลานและ อสม. ในพื้นที่
          </p>
        </div>

        {/* account */}
        <nav aria-label="บริการ" className="flex flex-col gap-1">
          <h2 className={heading}>บริการ</h2>
          <ul className="m-0 flex list-none flex-col p-0">
            {ACCOUNT.map(([href, label]) => (
              <li key={href}>
                <Link href={href} className={link}>
                  {label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>

        {/* hotlines */}
        <div className="flex flex-col gap-2.5">
          <h2 className={heading}>สายด่วน</h2>
          <div className="grid grid-cols-2 gap-2">
            {HOTLINES.map(({ tel, label, icon: Icon }) => (
              <a
                key={tel}
                href={`tel:${tel}`}
                className="flex min-h-11 items-center gap-2 rounded-xl bg-white px-3 py-1.5 ring-1 ring-brand-100 transition hover:ring-brand-600/40"
              >
                <span className="flex size-7 shrink-0 items-center justify-center rounded-full bg-brand-50 text-brand-600">
                  <Icon aria-hidden className="size-4" />
                </span>
                <span className="flex flex-col leading-tight">
                  <span className="text-[12px] text-ink-muted">{label}</span>
                  <span className="text-[17px] font-bold text-brand-600">{tel}</span>
                </span>
              </a>
            ))}
          </div>
        </div>
      </div>

      {/* bottom bar */}
      <div className="border-t border-brand-100">
        <div className="mx-auto flex max-w-[1100px] flex-col gap-2 px-5 py-3.5 text-[13px] text-ink-muted md:flex-row md:items-center md:justify-between md:px-6">
          <p className="m-0">
            ไม่ใช่สายด่วน ไม่ใช่ระบบเฝ้าระวัง 24 ชั่วโมง และไม่ใช่การวินิจฉัยโรค · เหตุฉุกเฉินโทร{" "}
            <a href="tel:1669" className="font-bold text-brand-600">
              1669
            </a>
          </p>
          <p className="m-0 shrink-0">© 2569 หลานโทรหา</p>
        </div>
      </div>
    </footer>
  );
}
