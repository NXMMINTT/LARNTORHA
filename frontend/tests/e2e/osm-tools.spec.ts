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
  await expect(week.getByText("การติดตามสัปดาห์นี้ (1)")).toBeVisible();

  // reading a call back: transcripts are not kept by default
  await page.goto("/dashboard/elders/eld_somsri");
  await page.getByRole("link", { name: "อ่านบทสนทนา" }).first().click();
  await expect(page.getByText("ระบบไม่ได้เก็บบทสนทนาของสายนี้")).toBeVisible();
});
