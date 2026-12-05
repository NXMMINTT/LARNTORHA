import { expect, test, type Page } from "@playwright/test";

// อสม. tools on the elder page (§00.7 phase 3): "AI สรุปไม่ตรง", follow-ups, reading a call back.

async function login(page: Page) {
  await page.goto("/login");
  await page.fill('[name="phone"]', "081-234-5678");
  await page.fill('[name="password"]', "demo-password");
  await page.getByRole("button", { name: "เข้าสู่ระบบ" }).click();
  await page.waitForURL("**/dashboard");
}

test.beforeEach(async ({ request }) => {
  await request.post(`${process.env.E2E_BACKEND_URL ?? "http://localhost:8000"}/v1/demo/reset`, {
    headers: { "X-Internal-Token": process.env.INTERNAL_API_TOKEN ?? "" },
  });
});

test("osm tools: feedback, follow-up, weekly count, transcript page", async ({ page }) => {
  await login(page);
  await page.goto("/dashboard/elders/eld_somsri");

  // "AI สรุปไม่ตรง" on the latest call
  await page.getByText("AI สรุปไม่ตรง").first().click();
  await page.getByLabel("สรุปผิด").first().check();
  await page.getByRole("button", { name: "ส่ง", exact: true }).first().click();
  await expect(page.getByText("แจ้งแล้ว: สรุปผิด").first()).toBeVisible();

  // a home visit, then it shows in the list and in this week's counts
  const panel = page.getByRole("region", { name: "บันทึกการติดตาม" });
  await panel.getByLabel("เยี่ยมบ้าน").check();
  await panel.getByPlaceholder("บันทึก (ไม่บังคับ)").fill("ไปดูที่บ้านแล้ว");
  await panel.getByRole("button", { name: "บันทึก" }).click();
  await expect(panel.getByText("ไปดูที่บ้านแล้ว")).toBeVisible();
  await page.goto("/dashboard");
  const week = page.getByRole("region", { name: "การติดตามสัปดาห์นี้" });
  // heading: title + the week total in a pill (redesign 2026-12-03)
  await expect(week.getByRole("heading", { level: 2 })).toHaveText(/การติดตามสัปดาห์นี้\s*1$/);

  // reading a call back: transcripts are not kept by default
  await page.goto("/dashboard/elders/eld_somsri");
  await page.getByRole("link", { name: "อ่านบทสนทนา" }).first().click();
  await expect(page.getByText("ระบบไม่ได้เก็บบทสนทนาของสายนี้")).toBeVisible();
});

test("osm follows up only after confirming a synthetic proposal", async ({ page, request }) => {
  const fixtureToken = process.env.E2E_FOLLOWUP_CALLS_TOKEN;
  test.skip(!fixtureToken, "Requires the isolated follow-up test backend.");
  const backend = new URL(process.env.E2E_BACKEND_URL ?? "http://127.0.0.1:8000");
  expect(["127.0.0.1", "localhost"]).toContain(backend.hostname);
  const result = await request.post(new URL("/v1/calls", backend).href, {
    headers: { Authorization: `Bearer ${fixtureToken}` },
    data: {
      call_id: "call_e2e_followup",
      elder_id: "eld_somsri",
      started_at: new Date().toISOString(),
      duration_sec: 60,
      outcome: "answered",
      transcript: [{ speaker: "elder", text: "วันนี้เหนื่อยกว่าทุกวัน" }],
    },
  });
  expect(result.ok()).toBeTruthy();
  await login(page);
  await page.goto("/dashboard/elders/eld_somsri");
  const panel = page.getByRole("region", { name: "คิวติดตาม" });
  await expect(panel.getByText("รอตรวจสอบ")).toBeVisible();
  await expect(panel.getByRole("button", { name: "ติดตามเสร็จแล้ว" })).toHaveCount(0);
  await panel.getByRole("button", { name: "ยืนยันติดตาม" }).click();
  await expect(panel.getByText("รอติดตาม")).toBeVisible();
  await panel.getByRole("button", { name: "ติดตามเสร็จแล้ว" }).click();
  await expect(panel).toHaveCount(0);
  await page.reload();
  await expect(panel).toHaveCount(0);
});

test("withdrawing consent (1) asks twice, can be cancelled, then stops the calls", async ({
  page,
}) => {
  await login(page);
  await page.goto("/dashboard/elders/eld_somsri");
  const box = page.getByRole("region", { name: "ถอนความยินยอม" });
  await box.getByRole("button", { name: "ถอนความยินยอม" }).click();
  await expect(box.getByText("แน่ใจไหม? เมื่อถอนแล้ว:")).toBeVisible();
  await box.getByRole("button", { name: "ยกเลิก" }).click();
  await expect(box.getByRole("button", { name: "ถอนความยินยอม" })).toBeVisible();
  await box.getByRole("button", { name: "ถอนความยินยอม" }).click();
  await box.getByRole("button", { name: "ยืนยันถอนความยินยอม" }).click();
  await expect(page.getByText("ถอนความยินยอมการบันทึกการสนทนาแล้ว")).toBeVisible();
  await page.reload();
  await expect(page.getByText("ถอนความยินยอมการบันทึกการสนทนาแล้ว")).toBeVisible();
  await expect(page.getByText(/โดย อสม\./)).toBeVisible();
});

test("osm mobile menu: button on the right, full-screen tiles, closes after a tap", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await login(page);
  const open = page.getByRole("button", { name: "เปิดเมนู" });
  const box = await open.boundingBox();
  expect(box!.x).toBeGreaterThan(390 / 2); // 5 Dec: the menu button is on the right
  await open.click();
  const menu = page.getByRole("dialog", { name: "เมนูคอนโซล อสม." });
  await expect(menu).toBeVisible();
  await expect(menu.getByText("สวัสดี พี่แดง")).toBeVisible();
  for (const name of ["ควรเยี่ยมก่อน", "งาน 9Q", "ผู้สูงอายุทั้งหมด", "คู่มือ อสม."]) {
    await expect(menu.getByRole("link", { name: new RegExp(name) })).toBeVisible();
  }
  await expect(menu.getByRole("button", { name: "ออกจากระบบ" })).toBeVisible();
  await menu.getByRole("link", { name: /ผู้สูงอายุทั้งหมด/ }).click();
  await page.waitForURL("**/dashboard/elders");
  await expect(menu).toBeHidden();
});
