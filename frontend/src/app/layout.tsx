import type { Metadata } from "next";
import { Noto_Sans_Thai } from "next/font/google";
import { cookies } from "next/headers";

import { AutoTranslate } from "@/components/i18n/AutoTranslate";
import { LangToggle } from "@/components/i18n/LangToggle";

import "./globals.css";

const notoThai = Noto_Sans_Thai({
  subsets: ["thai", "latin"],
  variable: "--font-noto-thai",
  display: "swap",
});

export const metadata: Metadata = {
  title: { default: "หลานโทรหา", template: "%s · หลานโทรหา" },
  description: "มีคนถามไถ่ทุกวัน แม้ลูกหลานจะอยู่ไกล",
};

export default async function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  // English for the whole site (§00.3 phase 4): a cookie set by the TH/EN button.
  const lang = (await cookies()).get("lang")?.value === "en" ? "en" : "th";
  return (
    <html lang={lang} className={notoThai.variable}>
      <body className="flex min-h-screen flex-col">
        {children}
        {lang === "en" && <AutoTranslate />}
        <LangToggle lang={lang} />
      </body>
    </html>
  );
}
