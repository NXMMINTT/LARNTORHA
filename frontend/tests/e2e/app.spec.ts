import { expect, test, type Page } from "@playwright/test";

// /register is step by step (2 Dec): fill a step, press "ถัดไป", and so on to the consents.
async function fillRegister(page: Page, age: string, referral = "osm-demo") {
  const next = () => page.getByRole("button", { name: "ถัดไป" }).click();
  await page.goto("/register");
  // 1. elder
  await page.fill('[name="elder_name"]', "ยายทดสอบ");
  await page.fill('[name="elder_age"]', age);
  await page.fill('[name="elder_phone"]', "0891234567");
  await page.fill('[name="referral_code"]', referral);
  await next();
  // 2. medicines
  await page.fill('[name="med_name"]', "ยาความดัน");
  await page.fill('[name="med_times"]', "8.00");
  await next();
  // 3. call time and plan: defaults
  await next();
  // 4. guardian
  await page.fill('[name="guardian_name"]', "สุดา ทดสอบ");
  await page.fill('[name="guardian_phone"]', "081-234-5678");
  await page.selectOption('[name="relation"]', "ลูกสาว");
  await next();
  // 5. consents
  for (const n of ["consent_record", "consent_family", "osm_explained"]) {
    await page.check(`[name="${n}"]`);
  }
}

async function login(page: Page) {
  await page.goto("/login");
  await page.fill('[name="phone"]', "081-234-5678");
  await page.fill('[name="password"]', "demo-password");
  await page.getByRole("button", { name: "เข้าสู่ระบบ" }).click();
  await page.waitForURL("**/dashboard");
}

test.beforeEach(async ({ request }) => {
  // Fresh seed for every test: call the backend demo reset directly (DEMO_MODE only).
  await request.post(`${process.env.E2E_BACKEND_URL ?? "http://localhost:8000"}/v1/demo/reset`, {
    headers: { "X-Internal-Token": process.env.INTERNAL_API_TOKEN ?? "" },
  });
});

test("register: a step with empty required fields cannot be skipped", async ({ page }) => {
  await page.goto("/register");
  await page.getByRole("button", { name: "ถัดไป" }).click();
  // still on step 1, with the errors shown and the first field focused
  await expect(page.getByText("ขั้นที่ 1 จาก 5")).toBeVisible();
  await expect(page.locator('[name="elder_name"]')).toHaveAttribute("aria-invalid", "true");
  await expect(page.locator('[name="elder_name"]')).toBeFocused();
  await page.fill('[name="elder_name"]', "ยายทดสอบ");
  await page.fill('[name="elder_age"]', "59");
  await page.fill('[name="elder_phone"]', "0891234567");
  await page.getByRole("button", { name: "ถัดไป" }).click();
  await expect(page.locator('[name="elder_age"]')).toHaveAttribute("aria-invalid", "true");
  await expect(page.locator('[name="elder_name"]')).not.toHaveAttribute("aria-invalid", "true");
  await page.fill('[name="elder_age"]', "74");
  await page.getByRole("button", { name: "ถัดไป" }).click();
  await expect(page.getByText("ขั้นที่ 2 จาก 5")).toBeVisible();
});

test("register: invalid input keeps values", async ({ page }) => {
  // the server rejects an unknown อสม. code: that step opens again, every value is still there
  await fillRegister(page, "74", "osm-zzzz");
  await page.getByRole("button", { name: "สมัครบริการ" }).click();
  await expect(page.locator('[name="referral_code"]')).toHaveAttribute("aria-invalid", "true");
  await expect(page.locator('[name="referral_code"]')).toBeVisible();
  await expect(page.locator('[name="elder_age"]')).toHaveValue("74");
  await expect(page.locator('[name="guardian_name"]')).toHaveValue("สุดา ทดสอบ");
  await expect(page.locator('[name="med_name"]')).toHaveValue("ยาความดัน");
  await expect(page.locator('[name="consent_record"]')).toBeChecked();
});

test("register: success shows LTH code", async ({ page }) => {
  await fillRegister(page, "74");
  await page.getByRole("button", { name: "สมัครบริการ" }).click();
  await expect(page.getByText(/LTH-\d{6}/).first()).toBeVisible();
});

test("login: wrong then right", async ({ page }) => {
  await page.goto("/login");
  await page.fill('[name="phone"]', "0812345678");
  await page.fill('[name="password"]', "wrong");
  await page.getByRole("button", { name: "เข้าสู่ระบบ" }).click();
  await expect(page.getByText("เบอร์โทรหรือรหัสผ่านไม่ถูกต้อง")).toBeVisible();
  await login(page);
  await expect(page.getByText("พี่แดง (ตัวอย่าง)").first()).toBeVisible();
});

test("dashboard: risk order and resolve", async ({ page }) => {
  await login(page);
  await page.goto("/dashboard/elders");
  const rows = page.getByTestId("elder-row");
  await expect(rows.first()).toContainText("ตาสมชาย");
  await expect(rows.last()).toContainText("ยายคำ");
  const first = rows.first();
  await first.locator('[name="note"]').fill("โทรหาแล้ว");
  await first.getByRole("button", { name: "ติดตามแล้ว" }).click();
  // Only red row, so it stays first; it is now marked resolved and faded.
  const somchai = rows.filter({ hasText: "ตาสมชาย" });
  await expect(somchai).toHaveClass(/opacity-60/, { timeout: 15_000 });
  await expect(somchai.locator('[name="note"]')).toHaveCount(0);
});

test("dashboard: 390px shows cards, no horizontal scroll", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await login(page);
  await page.goto("/dashboard/elders");
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
  );
  expect(overflow).toBe(false);
  await expect(page.locator("table:has([data-testid=elder-row]) thead")).toBeHidden();
});
