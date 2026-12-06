// /dashboard/guide — short handbook for อสม. Wording follows .kiro/steering/product.md
// (alert policy, 2Q protocol, PDPA consent; safety limits as one line, the footer has the rest). Static page, no data.
// Redesign 2026-12-03: emergency numbers first, jump links, status as "when → what to do",
// 2Q as four steps, consent as four cards with what happens if the elder says no.
import { ArrowRight, ClipboardList, HeartHandshake, Phone, ShieldCheck } from "lucide-react";

import { STATUS_META } from "@/components/Badge";
import type { ElderStatus } from "@/lib/types";

const STATUS_GUIDE: { status: ElderStatus; when: string; todo: string; bar: string }[] = [
  {
    status: "red",
    when: "ผู้สูงอายุพูดว่าล้ม เจ็บหน้าอก หายใจไม่ออก หรือขอความช่วยเหลือ หรือมีอาการอันตราย เช่น เวียนหัวมาก ปวดหัวรุนแรง แขนขาอ่อนแรง พูดไม่ชัด",
    todo: "AI แนะนำให้โทร 1669 ระหว่างสายแล้ว และส่ง LINE ถึงลูกหลานกับ อสม. ทันที ให้ติดต่อผู้สูงอายุหรือครอบครัวโดยเร็ว ถ้าจำเป็นโทร 1669 · สถานะเร่งด่วนค้างอยู่จนกว่า อสม. จะกด “ติดตามแล้ว” แม้สายวันต่อมาจะปกติ",
    bar: "bg-danger",
  },
  {
    status: "yellow",
    when: "ผู้สูงอายุพูดชัดว่าไม่สบาย ยังไม่กินยา เหงาหรือซึม คัดกรอง 2Q ผลบวก หรือลืมยาติดกัน 3 วันขึ้นไป",
    todo: "คนจริงต้องตรวจสอบ โทรถามหรือเยี่ยมบ้าน แล้วกด “ติดตามแล้ว” พร้อมบันทึก",
    bar: "bg-warn",
  },
  {
    status: "unreachable",
    when: "ไม่รับสาย 2 ครั้ง ห่างกัน 15 นาที",
    todo: "ระบบไม่ได้ตีความว่าเกิดเหตุ ให้ประสานลูกหลานหรือเพื่อนบ้านเพื่อตรวจสอบ",
    bar: "bg-yellow-700",
  },
  {
    status: "green",
    when: "ไม่พบสัญญาณผิดปกติในสาย (ฟังไม่ชัดถือว่า “ไม่ทราบ” ไม่ใช่ต้องติดตาม)",
    todo: "ไม่ได้ยืนยันว่าปลอดภัย ยังเยี่ยมบ้านตามรอบปกติ · ถ้ามีหมายเหตุ “สัญญาณไม่ชัด” ให้โทรถามสักครั้ง",
    bar: "bg-ok",
  },
  {
    status: "pending",
    when: "สมัครแล้วแต่ยังไม่มีสายแรก",
    todo: "สายแรกจะขอให้ผู้สูงอายุยืนยันความยินยอมด้วยเสียง",
    bar: "bg-slate-400",
  },
];

const TWO_Q_STEPS = [
  "AI ถาม 2Q สัปดาห์ละครั้ง เฉพาะผู้สูงอายุที่ยินยอมข้อ 4",
  "ตอบ “ใช่” ข้อใดข้อหนึ่ง = ผลคัดกรองเบื้องต้นเป็นบวก สถานะจะเป็น “ต้องติดตาม”",
  "ระบบสร้างงาน 9Q ให้ อสม. ไปประเมินที่บ้านภายใน 7 วัน",
  "ประเมินแล้วกด “ประเมินแล้ว” ในกล่องงาน 9Q ไม่ต้องใส่คะแนน",
];

// [label, required, what happens without it] — required ones match lib/register-validation.ts
const CONSENTS: [string, boolean, string][] = [
  ["บันทึกบทสนทนา", true, "ไม่ยินยอม = ใช้บริการไม่ได้"],
  ["ส่งสรุปให้ลูกหลาน", true, "ไม่ยินยอม = ใช้บริการไม่ได้"],
  ["ส่งข้อมูลให้ อสม.", false, "ไม่ยินยอม = ไม่แสดงใน Dashboard นี้"],
  ["คัดกรองซึมเศร้า 2Q สัปดาห์ละครั้ง", false, "ไม่ยินยอม = ระบบไม่ถาม 2Q"],
];

const JUMPS: [string, string][] = [
  ["#g-status", "สถานะแต่ละสี"],
  ["#g-2q", "2Q และ 9Q"],
  ["#consent", "ความยินยอม"],
];

const section = "scroll-mt-24 border-t border-slate-200 pt-6";
const h2 = "m-0 flex items-center gap-2 text-[20px] font-bold text-ink";

export const metadata = { title: "คู่มือ อสม." };

export default function GuidePage() {
  return (
    <div className="flex w-full flex-col gap-8 px-4 py-6 sm:px-6 lg:px-10 lg:py-8 2xl:px-14">
      <header className="flex flex-col gap-4">
        <div>
          <h1 className="m-0 text-[26px] font-extrabold text-ink sm:text-[30px]">คู่มือ อสม.</h1>
          <p className="m-0 mt-1 text-[16px] text-ink-muted">
            หลานโทรหาเป็นผู้ช่วยของ อสม. ไม่ได้มาแทน อสม. หรือลูกหลาน
          </p>
        </div>

        {/* Emergency numbers first: the one thing to remember */}
        <div className="flex flex-col gap-3 rounded-2xl bg-danger-bg p-4 sm:flex-row sm:items-center sm:justify-between sm:p-5">
          <p className="m-0 text-[16px] font-semibold text-red-900">เหตุฉุกเฉินโทรได้ทันที ไม่ต้องรอระบบ</p>
          <div className="flex flex-wrap gap-2">
            <a
              href="tel:1669"
              className="inline-flex min-h-11 items-center gap-2 rounded-full bg-danger px-5 text-[16px] font-bold text-white hover:bg-red-700"
            >
              <Phone aria-hidden className="size-4" /> เหตุฉุกเฉิน 1669
            </a>
            <a
              href="tel:1323"
              className="inline-flex min-h-11 items-center gap-2 rounded-full border border-danger/30 bg-white px-5 text-[16px] font-bold text-danger hover:bg-red-50"
            >
              <HeartHandshake aria-hidden className="size-4" /> สุขภาพจิต 1323
            </a>
          </div>
        </div>

        <nav aria-label="ในหน้านี้" className="flex flex-wrap gap-2">
          {JUMPS.map(([href, label]) => (
            <a
              key={href}
              href={href}
              className="inline-flex min-h-10 items-center rounded-full bg-console-low px-4 text-[14px] font-semibold text-ink hover:bg-console"
            >
              {label}
            </a>
          ))}
        </nav>
      </header>

      {/* Status: when → what to do */}
      <section id="g-status" aria-labelledby="g-status-h" className={section}>
        <h2 id="g-status-h" className={h2}>
          สถานะแต่ละสี และสิ่งที่ควรทำ
        </h2>
        <div
          aria-hidden
          className="mt-4 hidden grid-cols-[12rem_1fr_1.2fr] gap-6 px-5 pb-2 text-[14px] font-semibold text-ink-muted lg:grid"
        >
          <span>สถานะ</span>
          <span>เกิดเมื่อ</span>
          <span>อสม. ทำอะไร</span>
        </div>
        <ul className="m-0 mt-3 flex list-none flex-col gap-3 p-0 lg:mt-0">
          {STATUS_GUIDE.map((g) => {
            const m = STATUS_META[g.status];
            const I = m.icon;
            return (
              <li
                key={g.status}
                className="relative grid grid-cols-1 gap-3 overflow-hidden rounded-2xl border border-line bg-white py-4 pl-6 pr-5 lg:grid-cols-[12rem_1fr_1.2fr] lg:gap-6"
              >
                <span aria-hidden className={`absolute inset-y-0 left-0 w-1.5 ${g.bar}`} />
                <div className="flex items-center gap-2.5 self-start">
                  <span
                    className={`flex size-9 shrink-0 items-center justify-center rounded-full ${m.solid}`}
                  >
                    <I aria-hidden className="size-5" />
                  </span>
                  <span className={`text-[17px] font-bold ${m.text}`}>{m.label}</span>
                </div>
                <div>
                  <div className="text-[13px] font-semibold text-ink-muted lg:hidden">เกิดเมื่อ</div>
                  <p className="m-0 text-[15px] leading-relaxed text-ink">{g.when}</p>
                </div>
                <div className="rounded-xl bg-console-low/70 px-3.5 py-2.5">
                  <div className="text-[13px] font-semibold text-ink-muted lg:hidden">
                    อสม. ทำอะไร
                  </div>
                  <p className="m-0 flex gap-2 text-[15px] font-medium leading-relaxed text-ink">
                    <ArrowRight aria-hidden className="mt-1 size-4 shrink-0 text-brand-900" />
                    <span>{g.todo}</span>
                  </p>
                </div>
              </li>
            );
          })}
        </ul>
        <p className="m-0 mt-3 text-[14px] text-ink-muted">
          AI ไม่แนะนำยา ขนาดยา หรือการรักษา และไม่ถามเรื่องเงินหรือรหัส OTP ถ้าผู้สูงอายุเล่าว่ามีคนโทรมาถาม
          ให้ระวังมิจฉาชีพ · ผู้สูงอายุสั่งหยุดสายได้ทุกเมื่อ ระบบจะแจ้งลูกหลานให้โทรเอง
        </p>
      </section>

      {/* 2Q → 9Q in four steps */}
      <section id="g-2q" aria-labelledby="g-2q-h" className={section}>
        <h2 id="g-2q-h" className={h2}>
          <ClipboardList aria-hidden className="size-5" /> คัดกรอง 2Q และงาน 9Q
        </h2>
        <ol className="m-0 mt-4 grid list-none grid-cols-1 gap-3 p-0 sm:grid-cols-2 xl:grid-cols-4">
          {TWO_Q_STEPS.map((t, i) => (
            <li key={t} className="flex gap-3 rounded-2xl border border-line bg-white p-4">
              <span className="flex size-8 shrink-0 items-center justify-center rounded-full bg-brand-900 text-[15px] font-bold text-white">
                {i + 1}
              </span>
              <p className="m-0 text-[15px] leading-relaxed text-ink">{t}</p>
            </li>
          ))}
        </ol>
        <p className="m-0 mt-3 text-[14px] text-ink-muted">
          เป็นการคัดกรองเพื่อส่งต่อ ไม่ใช่การวินิจฉัย และไม่แสดงคะแนนใน LINE ของลูกหลาน
        </p>
      </section>

      {/* Consent: four cards */}
      <section id="consent" aria-labelledby="g-consent" className={section}>
        <h2 id="g-consent" className={h2}>
          <ShieldCheck aria-hidden className="size-5 text-console-green" /> ความยินยอม 4 ข้อ (PDPA)
        </h2>
        <p className="m-0 mt-2 max-w-3xl text-[15px] text-ink">
          ข้อมูลสุขภาพเป็นข้อมูลอ่อนไหว อสม. ควรอธิบายให้ผู้สูงอายุฟังตัวต่อตัวทีละข้อ แต่ละข้อแยกกัน และไม่มีการติ๊กไว้ล่วงหน้า
        </p>
        <ol className="m-0 mt-4 grid list-none grid-cols-1 gap-3 p-0 sm:grid-cols-2 xl:grid-cols-4">
          {CONSENTS.map(([c, required, without], i) => (
            <li key={c} className="flex flex-col gap-2 rounded-2xl border border-line bg-white p-4">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[14px] font-bold text-ink-muted">ข้อ {i + 1}</span>
                <span
                  className={`rounded-full px-2.5 py-0.5 text-[12px] font-semibold ${required ? "bg-brand-50 text-brand-900" : "bg-console-low text-ink-muted"}`}
                >
                  {required ? "จำเป็นต่อการให้บริการ" : "เลือกได้"}
                </span>
              </div>
              <p className="m-0 text-[16px] font-bold text-ink">{c}</p>
              <p className="m-0 mt-auto text-[14px] text-ink-muted">{without}</p>
            </li>
          ))}
        </ol>
        <p className="m-0 mt-3 text-[14px] text-ink-muted">
          สายแรกระบบจะแนะนำตัวว่าเป็นผู้ช่วย AI และขอให้ผู้สูงอายุยืนยันความยินยอมด้วยเสียง
        </p>
      </section>
    </div>
  );
}
