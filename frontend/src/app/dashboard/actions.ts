"use server";

import { revalidatePath } from "next/cache";
import { unstable_rethrow } from "next/navigation";

import {
  ApiError,
  addFollowUp,
  createElderLineCode,
  ringElder,
  setAutoCall,
  putOsmNotice,
  completeTask,
  createLineLinkCode,
  resolveCall,
  sendAiFeedback,
  giveTesterConsent,
  withdrawTesterConsent,
  updateFollowUpReview,
  withdrawConsentOsm,
} from "@/lib/api";
import type { WithdrawState } from "@/components/WithdrawConsent";
import type { FeedbackReason, FollowUpKind, ReviewAction } from "@/lib/types";

const REASONS: FeedbackReason[] = ["wrong_status", "wrong_summary", "misheard"];
const KINDS: FollowUpKind[] = ["callback", "home_visit", "refer_rpst", "call_1669"];

function note(fd: FormData, max: number): string | null {
  const v = String(fd.get("note") ?? "").trim();
  return v ? v.slice(0, max) : null;
}

// Ownership is enforced by the backend from the session — ids here are just routing.
export async function resolveCallAction(elderId: string, callId: string, fd: FormData) {
  await resolveCall(elderId, callId, note(fd, 300));
  revalidatePath("/dashboard", "layout"); // overview, visit, elders and the sidebar counts
}

export async function completeTaskAction(elderId: string, taskId: string, fd: FormData) {
  await completeTask(elderId, taskId, note(fd, 300));
  revalidatePath("/dashboard", "layout");
}

export async function createLineLinkCodeAction() {
  await createLineLinkCode();
  revalidatePath("/dashboard", "layout"); // overview banner + /dashboard/settings + sidebar
}

/** "AI สรุปไม่ตรง" (§00.7, CareCall staff dashboard): reason + short note, kept on the call. */
export async function aiFeedbackAction(elderId: string, callId: string, fd: FormData) {
  const reason = String(fd.get("reason") ?? "") as FeedbackReason;
  if (!REASONS.includes(reason)) return;
  await sendAiFeedback(elderId, callId, reason, note(fd, 200));
  revalidatePath(`/dashboard/elders/${elderId}`);
}

/** A follow-up by type (โทรกลับ / เยี่ยมบ้าน / ส่งต่อ รพ.สต. / แจ้ง 1669), counted per week. */
export async function followUpAction(elderId: string, fd: FormData) {
  const kind = String(fd.get("kind") ?? "") as FollowUpKind;
  if (!KINDS.includes(kind)) return;
  await addFollowUp(elderId, kind, note(fd, 300));
  revalidatePath("/dashboard", "layout");
}

export async function followUpReviewAction(elderId: string, callId: string, action: ReviewAction) {
  try {
    await updateFollowUpReview(elderId, callId, action);
  } catch (e) {
    if (!(e instanceof ApiError && e.status === 409)) throw e;
  }
  revalidatePath(`/dashboard/elders/${encodeURIComponent(elderId)}`);
}

/** Tester PDPA consent (§00.3 phase 5). */
export async function testerConsentAction(fd: FormData) {
  if (fd.get("agree") !== "on") return;
  await giveTesterConsent(fd.get("contact_ok") === "on");
  revalidatePath("/dashboard", "layout");
}

export async function withdrawTesterConsentAction() {
  await withdrawTesterConsent();
  revalidatePath("/dashboard", "layout");
}

export type ElderLineState = { ok: boolean; message: string; code?: string } | null;

const ID = /^[A-Za-z0-9_-]{1,64}$/;

/** The elder's own LINE (§00.1): a one-time code LTE-xxxxxx (7 days) for the OA chat. */
export async function elderLineCodeAction(
  _prev: ElderLineState,
  fd: FormData,
): Promise<ElderLineState> {
  const elderId = String(fd.get("elder_id") ?? "");
  if (!ID.test(elderId)) return { ok: false, message: "ข้อมูลไม่ถูกต้อง" };
  try {
    const { code } = await createElderLineCode(elderId);
    return {
      ok: true,
      code,
      message: "ให้ผู้สูงอายุเพิ่มเพื่อน LINE หลานโทรหา แล้วพิมพ์รหัสนี้ในแชต (ใช้ได้ 7 วัน ครั้งเดียว)",
    };
  } catch {
    return { ok: false, message: "สร้างรหัสไม่สำเร็จ กรุณาลองใหม่" };
  }
}

/** "น้องหลานโทรมา": a LINE message with a button that opens the call in LIFF. */
export async function ringElderAction(
  _prev: ElderLineState,
  fd: FormData,
): Promise<ElderLineState> {
  const elderId = String(fd.get("elder_id") ?? "");
  if (!ID.test(elderId)) return { ok: false, message: "ข้อมูลไม่ถูกต้อง" };
  try {
    await ringElder(elderId);
    return { ok: true, message: 'ส่ง "น้องหลานโทรมา" ไปที่ LINE ของผู้สูงอายุแล้ว' };
  } catch (e) {
    if (e instanceof ApiError && e.status === 409) {
      return { ok: false, message: "ผู้สูงอายุยังไม่ได้เชื่อม LINE กรุณาสร้างรหัสก่อน" };
    }
    if (e instanceof ApiError && e.status === 503) {
      return { ok: false, message: "ยังไม่ได้ตั้งค่า LIFF ของระบบ" };
    }
    return { ok: false, message: "ส่งไม่สำเร็จ กรุณาลองใหม่" };
  }
}

/** The notice of the day น้องหลาน slips into today's calls once (4 Dec). */
export async function osmNoticeAction(
  _prev: ElderLineState,
  fd: FormData,
): Promise<ElderLineState> {
  const key = String(fd.get("notice") ?? "");
  if (key && !/^[a-z0-9_]{1,20}$/.test(key)) return { ok: false, message: "ข้อมูลไม่ถูกต้อง" };
  try {
    await putOsmNotice(key || null);
    revalidatePath("/dashboard");
    return {
      ok: true,
      message: key ? "บันทึกแล้ว น้องหลานจะบอกในสายวันนี้ 1 ครั้ง" : "ยกเลิกประกาศของวันนี้แล้ว",
    };
  } catch {
    return { ok: false, message: "บันทึกไม่สำเร็จ กรุณาลองใหม่" };
  }
}

/** Calls by themselves at call_time on/off (Dashboard switch, 4 Dec). */
export async function autoCallAction(_prev: ElderLineState, fd: FormData): Promise<ElderLineState> {
  const elderId = String(fd.get("elder_id") ?? "");
  const enabled = String(fd.get("enabled") ?? "") === "true";
  if (!ID.test(elderId)) return { ok: false, message: "ข้อมูลไม่ถูกต้อง" };
  try {
    await setAutoCall(elderId, enabled);
    revalidatePath(`/dashboard/elders/${elderId}`);
    return {
      ok: true,
      message: enabled ? "เปิดโทรอัตโนมัติตามเวลาแล้ว" : "ปิดโทรอัตโนมัติแล้ว (ยังกดส่งเองได้)",
    };
  } catch {
    return { ok: false, message: "บันทึกไม่สำเร็จ กรุณาลองใหม่" };
  }
}

/** Consent (1) withdrawn by the อสม. (the page asked twice). Ownership is checked by the backend. */
export async function withdrawConsentOsmAction(elderId: string): Promise<WithdrawState> {
  try {
    const r = await withdrawConsentOsm(elderId);
    revalidatePath(`/dashboard/elders/${encodeURIComponent(elderId)}`);
    revalidatePath("/dashboard");
    if (!r.ok) {
      return {
        ok: false,
        message: "ถอนแล้ว น้องหลานหยุดโทรแล้ว แต่ลบข้อมูลบางส่วนไม่สำเร็จ กรุณากดยืนยันอีกครั้ง",
      };
    }
    return { ok: true, message: "ถอนความยินยอมแล้ว", at: r.withdrawn_at };
  } catch (e) {
    unstable_rethrow(e); // an expired session redirects to /login
    return { ok: false, message: "ขออภัย ทำรายการไม่สำเร็จ กรุณาลองใหม่อีกครั้ง" };
  }
}
