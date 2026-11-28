"use server";
// Delete what น้องหลาน remembers (§00.2): one record, or everything about one elder.
// The backend checks that the LINE account in the family session is this elder's guardian.
import { revalidatePath } from "next/cache";

import { ApiError, deleteAllFamilyMemories, deleteFamilyMemory } from "@/lib/api";

export type MemoryActionState = { ok: boolean; message: string } | null;

const ID = /^[A-Za-z0-9_\-:.]{1,128}$/;

function failed(e: unknown): MemoryActionState {
  if (e instanceof ApiError && e.status === 401) {
    return { ok: false, message: "หมดเวลาเข้าใช้ กรุณาเปิดจากเมนูใน LINE อีกครั้ง" };
  }
  return { ok: false, message: "ขออภัย ลบไม่สำเร็จ ระบบอาจขัดข้องชั่วคราว กรุณาลองใหม่อีกครั้ง" };
}

export async function deleteMemoryAction(
  _prev: MemoryActionState,
  fd: FormData,
): Promise<MemoryActionState> {
  const elderId = String(fd.get("elder_id") ?? "");
  const recordId = String(fd.get("record_id") ?? "");
  if (!ID.test(elderId) || (recordId && !ID.test(recordId))) {
    return { ok: false, message: "ข้อมูลไม่ถูกต้อง" };
  }
  try {
    if (recordId) await deleteFamilyMemory(elderId, recordId);
    else await deleteAllFamilyMemories(elderId);
  } catch (e) {
    return failed(e);
  }
  revalidatePath("/family/memories");
  return { ok: true, message: recordId ? "ลบแล้ว" : "ลบความจำทั้งหมดแล้ว" };
}
