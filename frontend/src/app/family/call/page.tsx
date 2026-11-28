// /family/call — the elder answers น้องหลาน in LINE (CLAUDE.md §00.1, §00.7 phase 1).
// Opened from the LINE message "น้องหลานโทรมา" (LIFF endpoint /family + /call). LIFF signs the
// elder in; then it is the same call screen and the same pipeline as /call.
import type { Metadata } from "next";

import { CallScreen } from "@/components/call/CallScreen";
import { ApiError, getElderMe } from "@/lib/api";

import { FamilyLiffLogin } from "../FamilyLiffLogin";
import { elderLoginAction } from "./actions";

export const metadata: Metadata = {
  title: "น้องหลานโทรมา",
  robots: { index: false, follow: false },
};

async function me(): Promise<{ id: string; name: string } | null> {
  try {
    return await getElderMe();
  } catch (e) {
    if (e instanceof ApiError && e.status < 500) return null;
    throw e;
  }
}

export default async function ElderCallPage() {
  const elder = await me();
  if (!elder) {
    return (
      <div className="theme-public flex min-h-svh flex-col items-center justify-center bg-[#FFF1EA] p-6">
        <div className="w-full max-w-md text-[18px]">
          <FamilyLiffLogin
            liffId={process.env.LIFF_ID ?? ""}
            login={elderLoginAction}
            liffPath="/call"
            failText='เปิดผ่าน LINE ไม่สำเร็จ กรุณากด "รับสาย" ในข้อความของน้องหลานอีกครั้ง'
          />
        </div>
      </div>
    );
  }
  return (
    <div className="theme-public flex min-h-svh flex-col bg-[#FFF1EA]">
      <CallScreen elders={[elder]} initialElderId={elder.id} mode="elder" />
    </div>
  );
}
