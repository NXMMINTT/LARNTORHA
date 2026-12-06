// /dashboard/settings — LINE link and the referral code families use on /register.
// Redesign 2026-12-03: account card on top, then two cards side by side (LINE alerts with a
// clear linked / not linked state, referral code with a copy button and the steps for families).
import {
  CircleCheck,
  CircleDashed,
  ExternalLink,
  LogOut,
  MessageCircle,
  UserPlus,
} from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";

import { logoutAction } from "@/app/login/actions";
import { CopyButton } from "@/components/console/CopyButton";
import { getMe } from "@/lib/api";

import { createLineLinkCodeAction } from "../actions";

export const metadata = { title: "ตั้งค่า / เชื่อม LINE" };

const LINE_OA_URL = process.env.NEXT_PUBLIC_LINE_OA_URL ?? null;
const card = "flex flex-col gap-4 rounded-2xl border border-line bg-white p-5 sm:p-6";
const codeTile =
  "rounded-xl border border-[#f5dccd] bg-[#FFF1EA] px-5 py-3 font-mono text-[28px] font-bold tracking-[0.2em] text-brand-900";

export default async function SettingsPage() {
  const me = await getMe();
  const initial = me.name.trim().charAt(0) || "อ";

  return (
    <div className="flex w-full flex-col gap-6 px-4 py-6 sm:px-6 lg:px-10 lg:py-8 2xl:px-14">
      <div>
        <h1 className="m-0 text-[26px] font-extrabold text-ink sm:text-[30px]">ตั้งค่า</h1>
        <p className="m-0 mt-1 text-[16px] text-ink-muted">
          บัญชี การแจ้งเตือนทาง LINE และรหัสให้ครอบครัวสมัคร
        </p>
      </div>

      {/* Account */}
      <section
        aria-labelledby="acct-title"
        className="flex flex-col gap-4 rounded-2xl border border-line bg-white p-5 sm:flex-row sm:items-center sm:justify-between sm:p-6"
      >
        <div className="flex items-center gap-4">
          <span
            aria-hidden
            className="flex size-14 shrink-0 items-center justify-center rounded-full bg-brand-50 text-[24px] font-bold text-brand-900 ring-1 ring-brand-100"
          >
            {initial}
          </span>
          <div>
            <h2 id="acct-title" className="sr-only">
              บัญชี
            </h2>
            <div className="text-[20px] font-bold text-ink">{me.name}</div>
            <div className="text-[15px] text-ink-muted">อสม. · {me.tambon}</div>
          </div>
        </div>
        <form action={logoutAction}>
          <button
            type="submit"
            className="inline-flex min-h-11 items-center gap-2 rounded-full px-4 text-[15px] font-semibold text-ink-muted hover:bg-slate-100 hover:text-ink"
          >
            <LogOut aria-hidden className="size-4" /> ออกจากระบบ
          </button>
        </form>
      </section>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* LINE alerts */}
        <section aria-labelledby="line-title" className={card}>
          <CardHead
            id="line-title"
            icon={<MessageCircle aria-hidden className="size-5" />}
            iconClass="bg-[#06c755]/15 text-[#06c755]"
            title="แจ้งเตือนทาง LINE"
            pill={
              me.line_linked ? (
                <span className="inline-flex items-center gap-1 rounded-full bg-ok-bg px-3 py-1 text-[13px] font-semibold text-green-800">
                  <CircleCheck aria-hidden className="size-4" /> เชื่อมแล้ว
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 rounded-full bg-warn-bg px-3 py-1 text-[13px] font-semibold text-yellow-800">
                  <CircleDashed aria-hidden className="size-4" /> ยังไม่เชื่อม
                </span>
              )
            }
          />
          {me.line_linked ? (
            <p className="m-0 text-[16px] text-ink">
              ระบบจะส่งแจ้งเตือนเมื่อมีผู้สูงอายุที่เร่งด่วน ต้องติดตาม หรือติดต่อไม่ได้
            </p>
          ) : (
            <>
              <p className="m-0 text-[16px] text-ink-muted">เชื่อมแล้วจะได้รับแจ้งเตือนทันทีเมื่อมีเคสที่ต้องดู</p>
              <ol className="m-0 flex list-none flex-col gap-3 p-0">
                <Step n={1} title="เพิ่มเพื่อน LINE OA หลานโทรหา">
                  {LINE_OA_URL && (
                    <a
                      href={LINE_OA_URL}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex min-h-11 items-center gap-2 self-start rounded-full bg-[#06c755] px-5 text-[15px] font-bold text-white hover:brightness-95"
                    >
                      เปิด LINE OA <ExternalLink aria-hidden className="size-4" />
                    </a>
                  )}
                </Step>
                <Step
                  n={2}
                  title={
                    me.line_link_code ? "พิมพ์รหัสเชื่อมของคุณในแชต" : "สร้างรหัสเชื่อมเฉพาะของคุณ แล้วพิมพ์ในแชต"
                  }
                >
                  {me.line_link_code ? (
                    <div className="flex flex-wrap items-center gap-3">
                      <span className={codeTile}>{me.line_link_code}</span>
                      <CopyButton text={me.line_link_code} label="คัดลอกรหัส" />
                    </div>
                  ) : (
                    <form action={createLineLinkCodeAction}>
                      <button
                        type="submit"
                        className="inline-flex min-h-11 items-center rounded-full border-2 border-[#06c755] bg-white px-5 text-[15px] font-bold text-[#05a648] hover:bg-[#06c755]/10"
                      >
                        สร้างรหัสเชื่อม LINE
                      </button>
                    </form>
                  )}
                </Step>
              </ol>
            </>
          )}
        </section>

        {/* Referral code */}
        <section aria-labelledby="ref-title" className={card}>
          <CardHead
            id="ref-title"
            icon={<UserPlus aria-hidden className="size-5" />}
            iconClass="bg-brand-50 text-brand-900"
            title="รหัสให้ครอบครัวใช้สมัคร"
          />
          <div className="flex flex-wrap items-center gap-3">
            <span className={codeTile}>{me.referral_code}</span>
            <CopyButton text={me.referral_code} label="คัดลอกรหัส" />
          </div>
          <ol className="m-0 flex list-none flex-col gap-3 p-0">
            <Step n={1} title="อธิบายความยินยอม 4 ข้อให้ผู้สูงอายุฟังตัวต่อตัว">
              <Link
                href="/dashboard/guide#consent"
                className="text-[14px] font-semibold text-brand-900 underline underline-offset-4"
              >
                ดูคู่มือ อสม.
              </Link>
            </Step>
            <Step n={2} title="ให้ลูกหลานสมัครที่หน้าสมัครบริการ แล้วใส่รหัสนี้">
              <Link
                href="/register"
                className="text-[14px] font-semibold text-brand-900 underline underline-offset-4"
              >
                เปิดหน้าสมัครบริการ
              </Link>
            </Step>
            <Step n={3} title="ผู้สูงอายุจะเข้ามาอยู่ในรายชื่อของคุณ" />
          </ol>
        </section>
      </div>
    </div>
  );
}

function CardHead({
  id,
  icon,
  iconClass,
  title,
  pill,
}: {
  id: string;
  icon: ReactNode;
  iconClass: string;
  title: string;
  pill?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h2 id={id} className="m-0 flex items-center gap-3 text-[20px] font-bold text-ink">
        <span className={`flex size-10 items-center justify-center rounded-full ${iconClass}`}>
          {icon}
        </span>
        {title}
      </h2>
      {pill}
    </div>
  );
}

function Step({ n, title, children }: { n: number; title: string; children?: ReactNode }) {
  return (
    <li className="flex gap-3">
      <span className="flex size-7 shrink-0 items-center justify-center rounded-full bg-slate-100 text-[14px] font-bold text-ink">
        {n}
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-2 pt-0.5">
        <span className="text-[16px] text-ink">{title}</span>
        {children}
      </div>
    </li>
  );
}
