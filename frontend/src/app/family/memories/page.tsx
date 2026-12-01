// /family/memories — "น้องหลานจำอะไรเกี่ยวกับแม่บ้าง" (CLAUDE.md §00.2, §00.7 phase 3).
// Families see what is kept (AgentCore Memory) and delete it, one item or all. Nothing about
// 2Q/9Q is ever shown (the backend hides it; "delete all" still removes it).
import { Bot, Brain, Heart } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { cookies } from "next/headers";

import { SiteFooter, SiteHeader } from "@/components/SiteChrome";
import { ApiError, getFamilyMemories } from "@/lib/api";
import { FAMILY_COOKIE } from "@/lib/constants";
import { formatThaiDate } from "@/lib/format";
import type { FamilyMemories } from "@/lib/types";

import { DeleteButton } from "./DeleteButton";

export const metadata: Metadata = { title: "น้องหลานจำอะไรบ้าง", robots: { index: false } };

const card = "rounded-3xl border border-line bg-white p-5 shadow-sm";

export default async function FamilyMemoriesPage() {
  let data: FamilyMemories | null = null;
  if ((await cookies()).has(FAMILY_COOKIE)) {
    try {
      data = await getFamilyMemories();
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 401)) throw e;
    }
  }
  return (
    <div className="theme-public flex flex-1 flex-col">
      <SiteHeader />
      <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col gap-6 px-4 py-6">
        <Link href="/family" className="inline-flex min-h-11 items-center text-[16px] font-semibold text-brand-600 underline">
          ← กลับไปหน้าข้อมูลผู้สูงอายุ
        </Link>
        <h1 className="m-0 text-2xl font-bold text-brand-900">น้องหลานจำอะไรได้บ้าง</h1>
        <p className="m-0 text-[16px] text-ink-muted">
          น้องหลานจำเรื่องที่เล่าในสาย เพื่อชวนคุยต่อในวันถัดไป (ใช้ไม่เกิน 2 เรื่องต่อสาย) · ไม่จำเลขบัญชี ที่อยู่
          หรือผลการคัดกรอง · ลบได้ทุกเมื่อ
        </p>
        {!data && (
          <p className="rounded-2xl bg-slate-100 p-4 text-ink-muted">
            เปิดหน้านี้จากเมนู &quot;ข้อมูลผู้สูงอายุ&quot; ใน LINE หลานโทรหา
          </p>
        )}
        {data?.elders.map((e) => (
          <section key={e.elder_id} className={card} aria-label={e.elder_name}>
            <h2 className="m-0 flex items-center gap-2 text-xl font-bold text-ink">
              <Brain aria-hidden className="size-5 text-brand-600" /> {e.elder_name}
            </h2>
            {!e.enabled ? (
              <p className="m-0 mt-3 text-[16px] text-ink-muted">ยังไม่ได้เปิดใช้ความจำสำหรับคนนี้</p>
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
                          <Heart aria-hidden className="mt-1 size-4 shrink-0 text-brand-600" />
                        ) : (
                          <Bot aria-hidden className="mt-1 size-4 shrink-0 text-brand-600" />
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
      </main>
      <SiteFooter />
    </div>
  );
}
