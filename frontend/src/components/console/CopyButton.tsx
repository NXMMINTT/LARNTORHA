"use client";
// Small "copy" button for codes the อสม. passes on (referral code, LINE link code).
import { Check, Copy } from "lucide-react";
import { useState } from "react";

export function CopyButton({ text, label = "คัดลอก" }: { text: string; label?: string }) {
  const [done, setDone] = useState(false);
  return (
    <button
      type="button"
      onClick={() => {
        void navigator.clipboard?.writeText(text).then(() => {
          setDone(true);
          window.setTimeout(() => setDone(false), 2000);
        });
      }}
      className="inline-flex min-h-11 items-center gap-2 rounded-full border border-console-line bg-white px-4 text-[14px] font-semibold text-ink hover:bg-console-low"
    >
      {done ? (
        <Check aria-hidden className="size-4 text-ok" />
      ) : (
        <Copy aria-hidden className="size-4" />
      )}
      <span aria-live="polite">{done ? "คัดลอกแล้ว" : label}</span>
    </button>
  );
}
