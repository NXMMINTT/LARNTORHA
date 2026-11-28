"use server";

import { cookies } from "next/headers";

import { revalidatePath } from "next/cache";

import { ApiError, askFamilyQuestion, familyLogin } from "@/lib/api";
import { FAMILY_COOKIE } from "@/lib/constants";

export type FamilyLoginResult = { ok: true } | { ok: false; error: string };

/** LIFF ID token -> backend verifies it with LINE -> family session cookie. */
export async function familyLoginAction(idToken: string): Promise<FamilyLoginResult> {
  if (!idToken) return { ok: false, error: "ไม่สามารถยืนยันตัวตนกับ LINE ได้ กรุณาลองใหม่" };
  let result;
  try {
    result = await familyLogin(idToken);
  } catch (e) {
    if (e instanceof ApiError && e.status === 403) {
      return {
        ok: false,
        error:
          "บัญชี LINE นี้ยังไม่ได้เชื่อมกับผู้สูงอายุ กรุณาพิมพ์รหัสเชื่อม LINE (เช่น LTH-123456) ในแชตหลานโทรหาก่อน",
      };
    }
    if (e instanceof ApiError && e.status === 429) {
      return { ok: false, error: "ลองเข้าใช้หลายครั้งเกินไป กรุณารอสักครู่แล้วลองใหม่" };
    }
    if (e instanceof ApiError && e.status < 500) {
      return { ok: false, error: "ไม่สามารถยืนยันตัวตนกับ LINE ได้ กรุณาเปิดจากเมนูใน LINE อีกครั้ง" };
    }
    return { ok: false, error: "ระบบขัดข้องชั่วคราว กรุณาลองใหม่อีกครั้ง" };
  }
  (await cookies()).set(FAMILY_COOKIE, result.session, {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    path: "/family",
    expires: new Date(result.expires_at),
  });
  return { ok: true };
}

export type AskState = { ok: boolean; message: string; text?: string } | null;

/** The family's question of the day (one per elder per day, checked again by the backend). */
export async function askQuestionAction(_prev: AskState, fd: FormData): Promise<AskState> {
  const elderId = String(fd.get("elder_id") ?? "");
  const text = String(fd.get("text") ?? "").trim();
  if (!/^[A-Za-z0-9_-]{1,64}$/.test(elderId)) return { ok: false, message: "ข้อมูลไม่ถูกต้อง" };
  if (text.length < 4) return { ok: false, message: "พิมพ์เรื่องที่อยากให้ถามอย่างน้อย 4 ตัวอักษร", text };
  try {
    await askFamilyQuestion(elderId, text.slice(0, 120));
  } catch (e) {
    if (e instanceof ApiError && e.status === 409) {
      return { ok: false, message: "วันนี้ฝากไปแล้ว 1 เรื่อง พรุ่งนี้ฝากใหม่ได้", text };
    }
    if (e instanceof ApiError && e.status === 422) {
      const why = typeof e.detail === "string" ? e.detail : e.code;
      return { ok: false, message: why || "ฝากเรื่องนี้ไม่ได้", text };
    }
    if (e instanceof ApiError && e.status === 401) {
      return { ok: false, message: "หมดเวลาเข้าใช้ กรุณาเปิดจากเมนูใน LINE อีกครั้ง", text };
    }
    return { ok: false, message: "ขออภัย ระบบขัดข้องชั่วคราว กรุณาลองใหม่อีกครั้ง", text };
  }
  revalidatePath("/family");
  return { ok: true, message: "ฝากแล้ว น้องหลานจะถามในสายถัดไป" };
}
