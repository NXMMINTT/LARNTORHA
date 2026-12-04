// /family/settings?elder=… — the family sets up น้องหลาน (CLAUDE.md §00.7 phase 3) and, from the
// LINE menu "ตั้งค่าการแจ้งเตือน" (liff.line.me/<id>/settings, 5 Dec), its LINE notifications.
import type { Metadata } from "next";
import Link from "next/link";
import { cookies } from "next/headers";

import { SiteFooter, SiteHeader } from "@/components/SiteChrome";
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
    <div className="theme-public flex flex-1 flex-col">
      <SiteHeader />
      <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col gap-6 px-4 py-6">
        <Link
          href="/family"
          className="inline-flex min-h-11 items-center text-[16px] font-semibold text-brand-600 underline"
        >
          ← กลับไปหน้าข้อมูลผู้สูงอายุ
        </Link>
        <h1 className="m-0 text-2xl font-bold text-brand-900">
          ตั้งค่า{name && `สำหรับ${name}`}
        </h1>
        {data ? (
          <>
            <NotifyForm elderId={elderId} notifyGreen={data.notify_green ?? true} />
            <div className="rounded-3xl border border-line bg-white p-5 shadow-sm">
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
            <WithdrawConsent
              elderName={name}
              withdrawnAt={data.consent?.withdrawn_at}
              withdrawnBy={data.consent?.withdrawn_by}
              action={withdrawConsentFamilyAction.bind(null, elderId)}
            />
          </>
        ) : !signedIn && liffId ? (
          <FamilyLiffLogin liffId={liffId} liffPath="/settings" />
        ) : (
          <p className="rounded-2xl bg-slate-100 p-4 text-ink-muted">
            เปิดหน้านี้จากเมนู &quot;ข้อมูลผู้สูงอายุ&quot; ใน LINE หลานโทรหา
          </p>
        )}
      </main>
      <SiteFooter />
    </div>
  );
}
