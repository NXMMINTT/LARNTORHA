"use server";
// Save what the family sets for น้องหลาน (§00.7 phase 3). The backend validates every field and
// checks that this LINE account is the elder's guardian.
import { revalidatePath } from "next/cache";

import type { WithdrawState } from "@/components/WithdrawConsent";
import {
  ApiError,
  putAssistantSettings,
  putCallTime,
  putFamilyNotify,
  withdrawConsentFamily,
} from "@/lib/api";
import type { AssistantSettings } from "@/lib/types";

export type SettingsState = { ok: boolean; message: string; values?: AssistantSettings } | null;

const DIALECTS = ["central", "isan", "northern", "southern"] as const;

export async function saveSettingsAction(
  _prev: SettingsState,
  fd: FormData,
): Promise<SettingsState> {
  const elderId = String(fd.get("elder_id") ?? "");
  const dialect = String(fd.get("dialect") ?? "central");
  const values: AssistantSettings = {
    assistant_name: String(fd.get("assistant_name") ?? "").trim() || "น้องหลาน",
    voice: String(fd.get("voice") ?? "default"),
    address_as: String(fd.get("address_as") ?? "").trim() || null,
    dialect: (DIALECTS as readonly string[]).includes(dialect)
      ? (dialect as AssistantSettings["dialect"])
      : "central",
    avoid_topics: String(fd.get("avoid_topics") ?? "")
      .split(/[,\n]/)
      .map((t) => t.trim())
      .filter(Boolean)
      .slice(0, 3),
  };
  if (!/^[A-Za-z0-9_-]{1,64}$/.test(elderId)) return { ok: false, message: "ข้อมูลไม่ถูกต้อง", values };
  try {
    await putAssistantSettings(elderId, values);
  } catch (e) {
    if (e instanceof ApiError && e.status === 422) {
      return {
        ok: false,
        message:
          "บางช่องไม่ถูกต้อง: ชื่อและคำเรียกใช้ได้เฉพาะตัวอักษร 2–20 ตัว และห้ามชื่อที่ทำให้เข้าใจผิด เช่น หมอ ธนาคาร",
        values,
      };
    }
    if (e instanceof ApiError && e.status === 401) {
      return { ok: false, message: "หมดเวลาเข้าใช้ กรุณาเปิดจากเมนูใน LINE อีกครั้ง", values };
    }
    return { ok: false, message: "ขออภัย บันทึกไม่สำเร็จ กรุณาลองใหม่อีกครั้ง", values };
  }
  revalidatePath("/family/settings");
  return { ok: true, message: "บันทึกแล้ว ใช้ตั้งแต่สายถัดไป", values };
}

export type CallTimeState = {
  ok: boolean;
  message: string;
  callTime?: string;
  autoCall?: boolean;
} | null;

/** When น้องหลาน calls by itself (4 Dec). The backend checks the time and the guardian link. */
export async function saveCallTimeAction(
  _prev: CallTimeState,
  fd: FormData,
): Promise<CallTimeState> {
  const elderId = String(fd.get("elder_id") ?? "");
  const callTime = String(fd.get("call_time") ?? "");
  const autoCall = fd.get("auto_call") === "on";
  if (!/^[A-Za-z0-9_-]{1,64}$/.test(elderId) || !/^\d{2}:\d{2}$/.test(callTime)) {
    return { ok: false, message: "ข้อมูลไม่ถูกต้อง", callTime, autoCall };
  }
  try {
    await putCallTime(elderId, callTime, autoCall);
  } catch (e) {
    if (e instanceof ApiError && e.status === 401) {
      return { ok: false, message: "หมดเวลาเข้าใช้ กรุณาเปิดจากเมนูใน LINE อีกครั้ง", callTime, autoCall };
    }
    return { ok: false, message: "ขออภัย บันทึกไม่สำเร็จ กรุณาลองใหม่อีกครั้ง", callTime, autoCall };
  }
  revalidatePath("/family/settings");
  return {
    ok: true,
    message: autoCall ? `บันทึกแล้ว น้องหลานจะโทรทุกวันเวลา ${callTime} น.` : "บันทึกแล้ว ปิดโทรอัตโนมัติ",
    callTime,
    autoCall,
  };
}

/** Consent (1) withdrawn by the guardian (the page asked twice). The backend checks the link. */
export async function withdrawConsentFamilyAction(elderId: string): Promise<WithdrawState> {
  if (!/^[A-Za-z0-9_-]{1,64}$/.test(elderId)) return { ok: false, message: "ข้อมูลไม่ถูกต้อง" };
  try {
    const r = await withdrawConsentFamily(elderId);
    revalidatePath("/family/settings");
    if (!r.ok) {
      return {
        ok: false,
        message: "ถอนแล้ว น้องหลานหยุดโทรแล้ว แต่ลบข้อมูลบางส่วนไม่สำเร็จ กรุณากดยืนยันอีกครั้ง",
      };
    }
    return { ok: true, message: "ถอนความยินยอมแล้ว", at: r.withdrawn_at };
  } catch (e) {
    if (e instanceof ApiError && e.status === 401) {
      return { ok: false, message: "หมดเวลาเข้าใช้ กรุณาเปิดจากเมนูใน LINE อีกครั้ง" };
    }
    return { ok: false, message: "ขออภัย ทำรายการไม่สำเร็จ กรุณาลองใหม่อีกครั้ง" };
  }
}

export type NotifyState = { ok: boolean; message: string; notifyGreen?: boolean } | null;

/** LINE menu "ตั้งค่าการแจ้งเตือน": only the green card can be turned off (red etc. always go). */
export async function saveNotifyAction(_prev: NotifyState, fd: FormData): Promise<NotifyState> {
  const elderId = String(fd.get("elder_id") ?? "");
  const notifyGreen = fd.get("green") !== "important";
  if (!/^[A-Za-z0-9_-]{1,64}$/.test(elderId)) {
    return { ok: false, message: "ข้อมูลไม่ถูกต้อง", notifyGreen };
  }
  try {
    await putFamilyNotify(elderId, notifyGreen);
  } catch (e) {
    if (e instanceof ApiError && e.status === 401) {
      return { ok: false, message: "หมดเวลาเข้าใช้ กรุณาเปิดจากเมนูใน LINE อีกครั้ง", notifyGreen };
    }
    return { ok: false, message: "ขออภัย บันทึกไม่สำเร็จ กรุณาลองใหม่อีกครั้ง", notifyGreen };
  }
  revalidatePath("/family/settings");
  return {
    ok: true,
    message: notifyGreen
      ? "บันทึกแล้ว จะส่งสรุปหลังทุกสาย"
      : "บันทึกแล้ว จะส่งเฉพาะเมื่อมีเรื่องควรติดตามหรือเร่งด่วน",
    notifyGreen,
  };
}
