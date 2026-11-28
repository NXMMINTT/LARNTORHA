import { createHmac } from "node:crypto";

import { expect, test } from "@playwright/test";

// The elder's call in LINE (/family/call, CLAUDE.md §00.1). LIFF login needs LINE itself, so the
// test signs an elder session with the e2e backend's SESSION_SECRET (E2E_SESSION_SECRET) — the
// same token the backend issues after checking the LIFF ID token.

const SECRET = process.env.E2E_SESSION_SECRET ?? "";
const b64url = (b: Buffer) => b.toString("base64url");

function elderSession(elderId: string): string {
  const exp = Math.floor(Date.now() / 1000) + 3600;
  const body = b64url(Buffer.from(JSON.stringify({ role: "elder", sub: elderId, exp })));
  const sig = b64url(createHmac("sha256", SECRET).update(body).digest());
  return `${body}.${sig}`;
}

test.beforeEach(async ({ request }) => {
  await request.post(`${process.env.E2E_BACKEND_URL ?? "http://localhost:8000"}/v1/demo/reset`, {
    headers: { "X-Internal-Token": process.env.INTERNAL_API_TOKEN ?? "" },
  });
});

test("elder call in LINE: no session → LINE sign-in, session → answer, talk, hang up", async ({
  page,
  context,
  baseURL,
}) => {
  test.skip(!SECRET, "needs E2E_SESSION_SECRET (the e2e backend's SESSION_SECRET)");
  test.setTimeout(120_000);
  await page.goto("/family/call");
  await expect(page.getByText(/กำลังยืนยันตัวตนกับ LINE|เปิดผ่าน LINE ไม่สำเร็จ/)).toBeVisible();
  // The อสม. demo login does not open the elder's call.
  await expect(page.getByRole("button", { name: "รับสาย" })).toHaveCount(0);

  await page.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = () =>
      Promise.reject(new DOMException("Permission denied", "NotAllowedError"));
  });
  await context.addCookies([
    { name: "ltr_elder", value: elderSession("eld_somsri"), url: `${baseURL}/family/call` },
  ]);
  await page.goto("/family/call");
  await expect(page.getByText("น้องหลานเป็น AI")).toBeVisible();
  await expect(page.getByText(/ข้อมูลสมมติ/)).toHaveCount(0);
  await page.getByRole("button", { name: "รับสาย" }).click();

  await expect(page.getByText("ยังไม่อนุญาตให้ใช้ไมค์")).toBeVisible({ timeout: 40_000 });
  await page.getByPlaceholder("หรือพิมพ์แทนเสียง…").fill("สบายดีจ้า วันนี้ไปรดน้ำผักมา");
  await page.getByRole("button", { name: "ส่งข้อความ" }).click();
  await expect(page.getByText("ยังไม่อนุญาตให้ใช้ไมค์")).toBeVisible({ timeout: 40_000 });
  await page.getByRole("button", { name: "วางสาย" }).click();
  await expect(page.getByText("ขอบคุณที่คุยกับน้องหลานนะครับ")).toBeVisible({ timeout: 40_000 });
  await expect(page.getByText("ไปหน้า Dashboard")).toHaveCount(0);
});
