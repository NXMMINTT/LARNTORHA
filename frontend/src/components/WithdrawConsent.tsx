"use client";
// Withdraw consent (1) (Mymint approved 3 Dec): asked twice before anything happens. Used on
// /family/settings (guardian) and on the elder's page of the อสม.
import { ShieldOff } from "lucide-react";
import { useState, useTransition } from "react";

import { formatThaiDate } from "@/lib/format";

export type WithdrawState = { ok: boolean; message: string; at?: string };

export function WithdrawConsent({
  elderName,
  withdrawnAt,
  withdrawnBy,
  action,
  flat = false,
}: {
  elderName: string;
  withdrawnAt?: string | null;
  withdrawnBy?: "guardian" | "osm" | null;
  action: () => Promise<WithdrawState>;
  /** a section with a line on top instead of a box (the family settings page) */
  flat?: boolean;
}) {
  const [step, setStep] = useState<0 | 1>(0);
  const [result, setResult] = useState<WithdrawState | null>(null);
  const [pending, start] = useTransition();
  const at = result?.ok ? result.at : withdrawnAt;

  if (at) {
    return (
      <div
        className={`${flat ? "border-t border-slate-200 pt-6" : "rounded-2xl border border-line bg-slate-50 p-4"} text-[16px] text-ink`}
        role="status"
      >
        <p className="m-0 font-semibold">ถอนความยินยอมการบันทึกการสนทนาแล้ว</p>
        <p className="m-0 mt-1 text-ink-muted">
          เมื่อ {formatThaiDate(at)}
          {withdrawnBy && ` · โดย${withdrawnBy === "guardian" ? "ลูกหลาน" : " อสม."}`} ·
          น้องหลานจะไม่โทรหา
          {elderName}อีก หากต้องการกลับมาใช้บริการ กรุณาติดต่อ อสม. ในพื้นที่
        </p>
        {result && !result.ok && <p className="m-0 mt-2 text-danger">{result.message}</p>}
      </div>
    );
  }

  return (
    <section
      aria-label="ถอนความยินยอม"
      className={
        flat ? "border-t border-slate-200 pt-6" : "rounded-2xl border border-danger/30 bg-white p-4"
      }
    >
      <h2 className="m-0 flex items-center gap-2 text-[17px] font-bold text-ink">
        <ShieldOff aria-hidden className="size-5 text-danger" /> ถอนความยินยอมการบันทึกการสนทนา
      </h2>
      {step === 0 ? (
        <>
          <p className="m-0 mt-1 text-[15px] text-ink-muted">
            ข้อ (1) ของความยินยอม เมื่อถอนแล้วน้องหลานจะหยุดโทรหา{elderName}
          </p>
          <button
            type="button"
            onClick={() => setStep(1)}
            className="mt-3 inline-flex min-h-11 items-center rounded-full border border-danger px-5 text-[16px] font-semibold text-danger"
          >
            ถอนความยินยอม
          </button>
        </>
      ) : (
        <div
          className="mt-2 flex flex-col gap-3"
          role="alertdialog"
          aria-label="ยืนยันการถอนความยินยอม"
        >
          <p className="m-0 text-[16px] font-semibold text-ink">แน่ใจไหม? เมื่อถอนแล้ว:</p>
          <ul className="m-0 flex flex-col gap-1 pl-5 text-[15px] text-ink">
            <li>น้องหลานหยุดโทรหา{elderName}ทันที</li>
            <li>ลบความจำของน้องหลาน บทสนทนาที่เก็บไว้ และคำถามที่ลูกหลานฝากไว้ (กู้คืนไม่ได้)</li>
            <li>ระบบเก็บไว้เพียงว่าถอนเมื่อไหร่และโดยใคร</li>
            <li>ลูกหลานและ อสม. จะได้รับข้อความแจ้งทาง LINE</li>
          </ul>
          {result && !result.ok && (
            <p className="m-0 text-[15px] text-danger" role="alert">
              {result.message}
            </p>
          )}
          <div className="flex flex-wrap gap-3">
            <button
              type="button"
              disabled={pending}
              onClick={() =>
                start(async () => {
                  setResult(await action());
                })
              }
              className="inline-flex min-h-11 items-center rounded-full bg-danger px-5 text-[16px] font-semibold text-white disabled:opacity-60"
            >
              {pending ? "กำลังถอน…" : "ยืนยันถอนความยินยอม"}
            </button>
            <button
              type="button"
              disabled={pending}
              onClick={() => {
                setStep(0);
                setResult(null);
              }}
              className="inline-flex min-h-11 items-center rounded-full border border-line px-5 text-[16px] font-semibold text-ink"
            >
              ยกเลิก
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
