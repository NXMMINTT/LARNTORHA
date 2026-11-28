"use client";
// TH / EN switch on every page (§00.3 phase 4). The choice is a plain cookie (not personal data).
import { Languages } from "lucide-react";

export function LangToggle({ lang }: { lang: "th" | "en" }) {
  const next = lang === "en" ? "th" : "en";
  return (
    <button
      type="button"
      data-no-translate
      onClick={() => {
        document.cookie = `lang=${next}; path=/; max-age=31536000; samesite=lax`;
        window.location.reload();
      }}
      aria-label={lang === "en" ? "เปลี่ยนเป็นภาษาไทย" : "Switch to English"}
      className="fixed bottom-4 left-4 z-50 inline-flex min-h-11 items-center gap-1.5 rounded-full border border-line bg-white/95 px-4 text-[15px] font-semibold text-ink shadow-md print:hidden"
    >
      <Languages aria-hidden className="size-4" />
      {lang === "en" ? "ไทย" : "English"}
    </button>
  );
}
