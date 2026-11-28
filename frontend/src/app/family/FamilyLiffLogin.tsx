"use client";

// Logs a guardian in with LINE (LIFF): LIFF ID token -> server action -> family session cookie.
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { familyLoginAction, type FamilyLoginResult } from "./actions";

const FAIL = 'เปิดผ่าน LINE ไม่สำเร็จ กรุณากดเมนู "ข้อมูลผู้สูงอายุ" ใน LINE อีกครั้ง';

export function FamilyLiffLogin({
  liffId,
  login = familyLoginAction,
  liffPath = "",
  failText = FAIL,
}: {
  liffId: string;
  login?: (idToken: string) => Promise<FamilyLoginResult>;
  liffPath?: string; // the page under the LIFF endpoint (/family), e.g. "/call" for the elder
  failText?: string;
}) {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const liff = (await import("@line/liff")).default;
        await liff.init({ liffId });
        if (!liff.isLoggedIn()) {
          // LINE only redirects back to the registered LIFF endpoint (the public HTTPS URL), so
          // a localhost visit would end on LINE's "400 Bad Request". Go through the LIFF URL.
          if (window.location.hostname === "localhost") {
            window.location.replace(`https://liff.line.me/${liffId}${liffPath}`);
            return;
          }
          liff.login({ redirectUri: window.location.href });
          return;
        }
        const res = await login(liff.getIDToken() ?? "");
        if (cancelled) return;
        if (res.ok) router.refresh();
        else setError(res.error);
      } catch {
        if (!cancelled) setError(failText);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [liffId, router, login, liffPath, failText]);

  if (error) {
    return (
      <p role="alert" className="rounded-2xl border border-danger/30 bg-danger-bg p-4 text-red-800">
        {error}
      </p>
    );
  }
  return (
    <p aria-live="polite" className="rounded-2xl bg-slate-100 p-4 text-ink-muted">
      กำลังยืนยันตัวตนกับ LINE…
    </p>
  );
}
