"use server";

import { revalidatePath } from "next/cache";

import {
  addFollowUp,
  completeTask,
  createLineLinkCode,
  resolveCall,
  sendAiFeedback,
  giveTesterConsent,
  withdrawTesterConsent,
} from "@/lib/api";
import type { FeedbackReason, FollowUpKind } from "@/lib/types";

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
