// /family/memories — "น้องหลานจำอะไรเกี่ยวกับแม่บ้าง" (CLAUDE.md §00.2, §00.7 phase 3).
// Families see what is kept (AgentCore Memory) and delete it, one item or all. Nothing about
// 2Q/9Q is ever shown (the backend hides it; "delete all" still removes it).
import { Bot, Brain, Heart, ShieldCheck } from "lucide-react";
import type { Metadata } from "next";
import { cookies } from "next/headers";

import { FamilyShell } from "@/components/family/FamilyShell";
import { jakarta, sarabun } from "@/lib/fonts";
import { ApiError, getFamilyMemories } from "@/lib/api";
import { FAMILY_COOKIE } from "@/lib/constants";
import { formatThaiDate } from "@/lib/format";
import type { FamilyMemories } from "@/lib/types";

import { DeleteButton } from "./DeleteButton";

export const metadata: Metadata = { title: "น้องหลานจำอะไรบ้าง", robots: { index: false } };

const card = "border-t border-slate-200 pt-6"; // flat sections, like the overview (5 Dec)

export default async function FamilyMemoriesPage({
  searchParams,
}: {
  searchParams: Promise<{ elder?: string }>;
}) {
  const { elder } = await searchParams;
  let data: FamilyMemories | null = null;
  if ((await cookies()).has(FAMILY_COOKIE)) {
    try {
      data = await getFamilyMemories();
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 401)) throw e;
    }
  }
  // One elder at a time, like the rest of the family pages (the menu keeps ?elder=).
  const shown = data?.elders.filter((e) => e.elder_id === elder) ?? [];
  const elders = shown.length ? shown : (data?.elders ?? []);
  return (
    // Same frame as the other family pages (5 Dec): full width, the list left, the rules right.
    <div
      className={`theme-console ${jakarta.variable} ${sarabun.variable} flex min-h-screen flex-col bg-white text-ink antialiased`}
    >
      <FamilyShell nav={elders.length > 0} elderId={elders[0]?.elder_id}>
        <main className="flex w-full flex-1 flex-col gap-6 px-4 py-6 sm:px-6 lg:px-10 lg:py-8 2xl:px-14">
          <header className="flex flex-col gap-1">
            <h1 className="m-0 text-2xl font-bold text-ink sm:text-3xl">
              น้องหลานจำอะไรได้บ้าง{elders.length === 1 && ` · ${elders[0].elder_name}`}
            </h1>
            <p className="m-0 text-[16px] text-ink-muted">
              เรื่องที่เล่าในสาย เพื่อชวนคุยต่อในวันถัดไป ดูและลบได้ทุกเมื่อ
            </p>
          </header>
          {!data && (
            <p className="rounded-2xl bg-slate-100 p-4 text-ink-muted">
              เปิดหน้านี้จากเมนู &quot;ข้อมูลผู้สูงอายุ&quot; ใน LINE หลานโทรหา
            </p>
          )}
          {data && (
            <div className="grid grid-cols-1 items-start gap-8 lg:grid-cols-12 lg:gap-12">
              <div className="flex flex-col gap-6 lg:col-span-8">
                {elders.map((e) => (
                  <section key={e.elder_id} className={card} aria-label={e.elder_name}>
                    <h2 className="m-0 flex items-center gap-2 text-xl font-bold text-ink">
                      <Brain aria-hidden className="size-5 text-brand-600" /> {e.elder_name}
                    </h2>
                    {!e.enabled ? (
                      <p className="m-0 mt-3 text-[16px] text-ink-muted">
                        ยังไม่ได้เปิดใช้ความจำสำหรับคนนี้
                      </p>
                    ) : e.records.length === 0 && e.hidden === 0 ? (
                      <p className="m-0 mt-3 text-[16px] text-ink-muted">
                        ยังไม่มีเรื่องที่จำไว้ (ความจำจะขึ้นหลังวางสายสักครู่)
                      </p>
                    ) : (
                      <ul className="m-0 mt-4 flex list-none flex-col gap-3 p-0">
                        {e.records.map((r) => (
                          <li
                            key={r.id}
                            className="flex flex-col gap-2 rounded-2xl bg-brand-50/60 p-4 sm:flex-row sm:items-center sm:justify-between"
                          >
                            <div>
                              <p className="m-0 flex items-start gap-2 text-[17px] text-ink">
                                {r.kind === "preferences" ? (
                                  <Heart
                                    aria-hidden
                                    className="mt-1 size-4 shrink-0 text-brand-600"
                                  />
                                ) : (
                                  <Bot
                                    aria-hidden
                                    className="mt-1 size-4 shrink-0 text-brand-600"
                                  />
                                )}
                                {r.text}
                              </p>
                              <p className="m-0 mt-1 text-[13px] text-ink-muted">
                                {r.kind === "preferences" ? "ความชอบ" : "เรื่องที่เล่า"}
                                {r.created_at && ` · ${formatThaiDate(r.created_at)}`}
                                {!r.used_in_calls && " · ไม่ใช้ชวนคุย"}
                              </p>
                            </div>
                            <DeleteButton elderId={e.elder_id} recordId={r.id} label="ลบเรื่องนี้" />
                          </li>
                        ))}
                      </ul>
                    )}
                    {e.enabled && (e.records.length > 0 || e.hidden > 0) && (
                      <div className="mt-4">
                        <DeleteButton elderId={e.elder_id} label="ลบความจำทั้งหมดของคนนี้" />
                      </div>
                    )}
                  </section>
                ))}
              </div>
              <aside className={`${card} flex flex-col gap-3 lg:col-span-4`}>
                <h2 className="m-0 flex items-center gap-2 text-lg font-bold text-ink">
                  <ShieldCheck aria-hidden className="size-5 text-brand-600" />{" "}
                  น้องหลานใช้ความจำอย่างไร
                </h2>
                <ul className="m-0 flex list-disc flex-col gap-2 pl-5 text-[16px] text-ink-muted">
                  <li>หยิบเรื่องเก่ามาชวนคุยไม่เกิน 2 เรื่องต่อสาย เมื่อเข้ากับบทสนทนา</li>
                  <li>ไม่จำเลขบัญชี ที่อยู่ละเอียด หรือผลการคัดกรอง</li>
                  <li>ไม่ถามโรคประจำตัวซ้ำทุกวัน</li>
                  <li>ลบทีละเรื่องหรือทั้งหมดได้ ถ้าถอนความยินยอม ความจำทั้งหมดจะถูกลบ</li>
                </ul>
              </aside>
            </div>
          )}
        </main>
      </FamilyShell>
    </div>
  );
}
