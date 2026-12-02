// Home hero figure (redesign 3 Dec, Mymint picked "one call, three people"): what one call gives
// each person, as three stacked cards: the elder's call (น้องหลาน, labelled AI) → the family's LINE
// card → the อสม.'s Dashboard row. Decorative (aria-hidden); the hero text carries the meaning.
// Seed content only. No medicine names (§00.2): น้องหลาน asks about "the morning medicine".
import {
  Bot,
  CircleCheck,
  Heart,
  LayoutDashboard,
  MessageCircle,
  Phone,
  Pill,
  Siren,
} from "lucide-react";
import type { ReactNode } from "react";

import { Mascot } from "@/components/Brand";

/** Plump four-point sparkle (decorative). */
function Sparkle({ className }: { className: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="currentColor" className={className}>
      <path d="M12 1.5Q14.4 9.6 22.5 12Q14.4 14.4 12 22.5Q9.6 14.4 1.5 12Q9.6 9.6 12 1.5Z" stroke="currentColor" strokeWidth={1.5} strokeLinejoin="round" />
    </svg>
  );
}

function Label({ icon: I, children }: { icon: typeof Phone; children: ReactNode }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-[12px] font-bold uppercase tracking-wide text-[#8a6f69]">
      <I className="size-3.5" />
      {children}
    </span>
  );
}

function Ai({ children }: { children: ReactNode }) {
  return (
    <div className="flex items-end gap-1.5">
      <span className="flex size-7 shrink-0 items-center justify-center overflow-hidden rounded-full bg-white shadow-sm ring-1 ring-[#f3e4e0]">
        <Mascot pose="headset" className="size-[94%] w-auto" />
      </span>
      <span className="rounded-2xl rounded-bl-md bg-[#fff6f2] px-3 py-1.5 text-[13px] leading-snug text-[#3b2420]">
        {children}
      </span>
    </div>
  );
}

function Elder({ children }: { children: ReactNode }) {
  return (
    <span className="self-end rounded-2xl rounded-br-md bg-brand-600 px-3 py-1.5 text-[13px] leading-snug text-white">
      {children}
    </span>
  );
}

/** A dashed connector with a short caption between two cards. */
function Step({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <div className={`flex items-center gap-2 pl-6 text-[12px] font-semibold text-brand-600 ${className}`}>
      <span className="h-7 border-l-2 border-dashed border-brand-600/40" />
      {children}
    </div>
  );
}

const card = "rounded-3xl bg-white p-4 shadow-[0_18px_40px_-18px_rgba(80,20,25,.35)] ring-1 ring-[#f3e4e0]";

export function HeroFlow() {
  return (
    <div aria-hidden className="relative mx-auto w-full max-w-[500px] py-4">
      {/* backdrop */}
      {/* soft glow: two blurred patches, no hard edge */}
      <span className="absolute -left-10 top-4 size-[340px] rounded-full bg-[#ffc4ae] opacity-70 blur-3xl max-sm:left-0 max-sm:size-[240px]" />
      <span className="absolute -right-10 bottom-0 size-[320px] rounded-full bg-[#ffb1bc] opacity-60 blur-3xl max-sm:right-0 max-sm:size-[220px]" />
      {/* scattered sparkles and hearts, soft so the cards stay the focus */}
      <Sparkle className="absolute -left-6 -top-4 size-7 text-brand-600 max-sm:hidden" />
      <Sparkle className="absolute -left-1 top-12 size-3 text-brand-600 max-sm:hidden" />
      <Sparkle className="absolute right-2 top-0 size-8 text-brand-600" />
      <Sparkle className="absolute -right-6 top-24 size-4 text-[#f6b8b0] max-sm:hidden" />
      <Sparkle className="absolute -left-8 top-[52%] size-5 text-[#f6b8b0] max-sm:hidden" />
      <Sparkle className="absolute -bottom-6 left-10 size-5 text-[#f6b8b0]" />
      <Heart className="absolute -left-4 bottom-20 size-6 -rotate-12 fill-brand-600/80 text-brand-600/80 max-sm:hidden" />
      <Heart className="absolute -right-2 top-[42%] size-4 rotate-12 fill-[#f6b8b0] text-[#f6b8b0] max-sm:hidden" />

      <div className="relative flex flex-col">
        {/* 1. the elder's call */}
        <div className={`${card} sm:mr-16`}>
          <div className="flex items-center justify-between">
            <Label icon={Phone}>ผู้สูงอายุ · รับสาย</Label>
            <span className="inline-flex items-center gap-1 rounded-full bg-brand-50 px-2 py-0.5 text-[11px] font-bold text-brand-600">
              <Bot className="size-3" /> น้องหลานเป็น AI
            </span>
          </div>
          <div className="mt-3 flex flex-col gap-2">
            <Ai>สวัสดีครับคุณยาย ผมน้องหลาน ผู้ช่วย AI ครับ</Ai>
            <Elder>ผักบุ้งที่ปลูกขึ้นแล้วจ้า</Elder>
            <Ai>เก่งจังครับ กินยาตอนเช้าแล้วหรือยังครับ</Ai>
            <Elder>กินแล้วจ้า หลังข้าวเช้า</Elder>
          </div>
        </div>

        <Step>Amazon Bedrock สรุปสาย + จัดระดับ</Step>

        {/* 2. the family's LINE card */}
        <div className={`${card} sm:ml-16`}>
          <Label icon={MessageCircle}>ลูกหลาน · LINE</Label>
          <div className="mt-2 flex items-center gap-2">
            <CircleCheck className="size-5 shrink-0 text-ok" />
            <span className="text-[15px] font-bold text-[#3b2420]">ยายสมศรี — ปกติ</span>
          </div>
          <p className="m-0 mt-1.5 rounded-2xl bg-ok-bg px-3 py-2 text-[13px] leading-snug text-[#14532d]">
            วันนี้เล่าว่า ผักบุ้งที่ปลูกไว้ขึ้นแล้ว อารมณ์ดี
          </p>
          <p className="m-0 mt-1.5 flex items-center gap-1.5 text-[12px] text-ink-muted">
            <Pill className="size-3.5" /> กินยาตอนเช้าแล้ว · สรุปโดย AI
          </p>
        </div>

        <Step>อสม. เห็นว่าควรเยี่ยมใครก่อน</Step>

        {/* 3. the อสม.'s Dashboard */}
        <div className={`${card} sm:mr-28`}>
          <Label icon={LayoutDashboard}>อสม. · Dashboard</Label>
          <ul className="m-0 mt-2 flex list-none flex-col gap-1.5 p-0 text-[13px]">
            <li className="flex items-center gap-2 rounded-xl bg-danger-bg px-3 py-1.5">
              <Siren className="size-4 shrink-0 text-danger" />
              <span className="font-bold text-[#3b2420]">ตาสมชาย</span>
              <span className="truncate text-[#7f1d1d]">เจ็บหน้าอก — แนะนำ 1669 แล้ว</span>
            </li>
            <li className="flex items-center gap-2 rounded-xl bg-slate-50 px-3 py-1.5">
              <CircleCheck className="size-4 shrink-0 text-ok" />
              <span className="font-bold text-[#3b2420]">ยายสมศรี</span>
              <span className="truncate text-ink-muted">ปกติ</span>
            </li>
          </ul>
        </div>
      </div>

      {/* mascot beside the cards */}
      <Mascot
        pose="front"
        priority
        className="absolute -bottom-4 -right-8 h-60 w-auto drop-shadow-[0_18px_22px_rgba(80,20,25,.25)] max-sm:hidden"
      />
    </div>
  );
}
