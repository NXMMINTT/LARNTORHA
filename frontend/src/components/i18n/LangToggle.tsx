"use client";
// TH / EN switch on every page (§00.3 phase 4). The choice is a plain cookie (not personal data).
// Two looks: `inline` sits in a page header (home navbar, SiteHeader; 2 Dec: it looked lonely in
// the corner); pages without one get the floating top-right button. globals.css hides the floating
// one whenever the page has an inline one.
import { Languages } from "lucide-react";

export function LangToggle({ lang, inline = false }: { lang: "th" | "en"; inline?: boolean }) {
  const next = lang === "en" ? "th" : "en";
  return (
    <button
      type="button"
      data-no-translate
      data-lang-toggle={inline ? "inline" : "floating"}
      onClick={() => {
        document.cookie = `lang=${next}; path=/; max-age=31536000; samesite=lax`;
        window.location.reload();
      }}
      aria-label={lang === "en" ? "เปลี่ยนเป็นภาษาไทย" : "Switch to English"}
      className={
        inline
          ? "inline-flex min-h-11 min-w-11 shrink-0 items-center justify-center gap-1.5 rounded-full px-3 text-[15px] font-semibold text-ink-muted transition-colors hover:bg-brand-50 hover:text-brand-600"
          : // Top-right corner, small: at the bottom-left it covered buttons and form fields on a
            // 360 px phone (1 Dec screen audit). The headers keep that corner free.
            "fixed right-2 top-2 z-50 inline-flex min-h-11 min-w-11 items-center justify-center gap-1 rounded-full border border-line bg-white/95 px-3 text-[14px] font-semibold text-ink shadow-sm print:hidden"
      }
    >
      <Languages aria-hidden className="size-4" />
      <span className={inline ? "" : "max-sm:sr-only"}>{lang === "en" ? "ไทย" : "EN"}</span>
    </button>
  );
}
