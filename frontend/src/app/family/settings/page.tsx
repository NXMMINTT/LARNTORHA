// /family/settings?elder=… — the family sets up น้องหลาน (CLAUDE.md §00.7 phase 3) and, from the
// LINE menu "ตั้งค่าการแจ้งเตือน" (liff.line.me/<id>/settings, 5 Dec), its LINE notifications.
import type { Metadata } from "next";
import { cookies } from "next/headers";

import { FamilyShell } from "@/components/family/FamilyShell";
import { jakarta, sarabun } from "@/lib/fonts";
import { WithdrawConsent } from "@/components/WithdrawConsent";
import { ApiError, getAssistantSettings, getFamilyDashboard } from "@/lib/api";
import { FAMILY_COOKIE } from "@/lib/constants";
import type { AssistantSettingsData } from "@/lib/types";

import { FamilyLiffLogin } from "../FamilyLiffLogin";
import { withdrawConsentFamilyAction } from "./actions";
import { CallTimeForm } from "./CallTimeForm";
import { NotifyForm } from "./NotifyForm";
import { SettingsForm } from "./SettingsForm";

export const metadata: Metadata = { title: "ตั้งค่า", robots: { index: false } };

export default async function FamilySettingsPage({
  searchParams,
}: {
  searchParams: Promise<{ elder?: string }>;
}) {
  const { elder } = await searchParams;
  let name = "";
  let elderId = "";
  let data: AssistantSettingsData | null = null;
  const signedIn = (await cookies()).has(FAMILY_COOKIE);
  const liffId = process.env.LIFF_ID ?? "";
  if (signedIn) {
    try {
      const dash = await getFamilyDashboard();
      const picked = dash.elders.find((e) => e.elder.id === elder) ?? dash.elders[0];
      if (picked) {
        elderId = picked.elder.id;
        name = picked.elder.name;
        data = await getAssistantSettings(elderId);
      }
    } catch (e) {
      if (!(e instanceof ApiError && (e.status === 401 || e.status === 404))) throw e;
    }
  }
  return (
    // Same frame as the other family pages (5 Dec): full width, two columns on a laptop.
    <div
      className={`theme-console ${jakarta.variable} ${sarabun.variable} flex min-h-screen flex-col bg-white text-ink antialiased`}
    >
      <FamilyShell nav={Boolean(elderId)} elderId={elderId || undefined}>
        <main className="flex w-full flex-1 flex-col gap-6 px-4 py-6 sm:px-6 lg:px-10 lg:py-8 2xl:px-14">
          <header className="flex flex-col gap-1">
            <h1 className="m-0 text-2xl font-bold text-ink sm:text-3xl">
              ตั้งค่า{name && `สำหรับ${name}`}
            </h1>
            <p className="m-0 text-[16px] text-ink-muted">
              เวลาโทร การแจ้งเตือนใน LINE และน้องหลาน · น้องหลานบอกว่าเป็น AI ทุกสายเสมอ
            </p>
          </header>
          {data ? (
            <div className="grid grid-cols-1 items-start gap-8 lg:grid-cols-12 lg:gap-12">
              <div className="flex flex-col gap-8 lg:col-span-8">
                {data.call_time && data.call_times && (
                  <CallTimeForm
                    elderId={elderId}
                    callTime={data.call_time}
                    autoCall={data.auto_call ?? false}
                    times={data.call_times}
                  />
                )}
                <SettingsForm elderId={elderId} data={data} />
              </div>
              <aside className="flex flex-col gap-8 lg:sticky lg:top-24 lg:col-span-4">
                <NotifyForm elderId={elderId} notifyGreen={data.notify_green ?? true} />
                <WithdrawConsent
                  elderName={name}
                  withdrawnAt={data.consent?.withdrawn_at}
                  withdrawnBy={data.consent?.withdrawn_by}
                  action={withdrawConsentFamilyAction.bind(null, elderId)}
                  flat
                />
              </aside>
            </div>
          ) : !signedIn && liffId ? (
            <FamilyLiffLogin liffId={liffId} liffPath="/settings" />
          ) : (
            <p className="rounded-2xl bg-slate-100 p-4 text-ink-muted">
              เปิดหน้านี้จากเมนู &quot;ข้อมูลผู้สูงอายุ&quot; ใน LINE หลานโทรหา
            </p>
          )}
        </main>
      </FamilyShell>
    </div>
  );
}
