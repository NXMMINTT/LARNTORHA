import { createHmac } from "node:crypto";

import { expect, test, type BrowserContext } from "@playwright/test";

// The family dashboard (/family, LINE rich menu → LIFF). The LIFF login needs LINE itself, so the
// test signs the family session with the e2e backend's SESSION_SECRET. The e2e backend links
// ยายสำลี's guardian to "Ufamily_e2e" at start (LINE_TO_USER_IDS, dev only); the test links a
// second elder with her LTH code through the signed LINE webhook (LINE_CHANNEL_SECRET).
const SECRET = process.env.E2E_SESSION_SECRET ?? "";
const LINE_SECRET = process.env.E2E_LINE_SECRET ?? "";
const BACKEND = process.env.E2E_BACKEND_URL ?? "http://localhost:8000";
const USER = "Ufamily_e2e";

function familySession(): string {
  const b64 = (b: Buffer) => b.toString("base64url");
  const exp = Math.floor(Date.now() / 1000) + 3600;
  const body = b64(Buffer.from(JSON.stringify({ role: "family", sub: USER, exp })));
  return `${body}.${b64(createHmac("sha256", SECRET).update(body).digest())}`;
}

async function signIn(context: BrowserContext, baseURL: string) {
  await context.addCookies([{ name: "ltr_family", value: familySession(), url: baseURL }]);
}

test.beforeEach(async ({ request }) => {
  await request.post(`${BACKEND}/v1/demo/reset`, {
    headers: { "X-Internal-Token": process.env.INTERNAL_API_TOKEN ?? "" },
  });
});

test("family dashboard: today, 7 days, actions, no screening or medicine names", async ({
  page,
  context,
  baseURL,
}) => {
  test.skip(!SECRET, "needs E2E_SESSION_SECRET");
  await page.setViewportSize({ width: 360, height: 780 });
  await signIn(context, baseURL!);
  await page.goto("/family");
  // 5 Dec: the same layout as the อสม. per-elder page, family-safe data only
  await expect(page.getByRole("heading", { name: "ยายสำลี" })).toBeVisible();
  await expect(page.getByText(/สายล่าสุด/).first()).toBeVisible();
  await expect(page.getByRole("heading", { name: "แนวโน้ม 7 วัน" })).toBeVisible();
  await expect(page.getByRole("heading", { name: /ฝากเรื่องให้น้องหลานถาม/ })).toBeVisible();
  const week = page.locator("main ol").first().locator("li");
  await expect(week).toHaveCount(7);
  // the other family pages are in the menu (5 Dec: four items); calling stays a button
  for (const name of ["น้องหลานจำอะไรได้บ้าง", "ตั้งค่าและแจ้งเตือน", "โทรหายายสำลี"]) {
    await expect(page.getByRole("link", { name }).filter({ visible: true })).toBeVisible();
  }
  await expect(page.getByRole("link", { name: "โทรหายายสำลี" })).toHaveAttribute(
    "href",
    /^tel:0\d+/,
  );
  // a dot opens that day's summary
  const dots = page.locator("main ol").first().getByRole("link");
  await dots.first().click();
  await expect(page).toHaveURL(/day=\d{4}-\d{2}-\d{2}/);
  // family-safe: no screening results, no medicine names, no other elder
  const body = (await page.locator("main").innerText()) ?? "";
  for (const banned of [
    "2Q",
    "9Q",
    "ซึมเศร้า",
    "คะแนน",
    "ยาความดัน",
    "ยาเบาหวาน",
    "ยายสมศรี",
    "อารมณ์ (",
    "จากบทสนทนา",
  ]) {
    expect(body).not.toContain(banned);
  }
  // fits a 360 px phone
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
});

test("family daily: one elder, menu tabs, 7 days, family-safe", async ({
  page,
  context,
  baseURL,
}) => {
  test.skip(!SECRET, "needs E2E_SESSION_SECRET");
  await page.setViewportSize({ width: 360, height: 780 });
  await signIn(context, baseURL!);
  await page.goto("/family");
  // 5 Dec: four icons in a bar at the bottom of the phone screen
  const menu = page.getByRole("navigation", { name: "เมนูครอบครัว" }).first();
  await expect(menu.getByRole("link")).toHaveCount(4);
  for (const short of ["ภาพรวม", "รายวัน", "ความจำ", "ตั้งค่า"]) {
    await expect(menu.getByText(short, { exact: true })).toBeVisible();
  }
  const box = await menu.boundingBox();
  expect(box && box.y + box.height).toBeGreaterThanOrEqual(779); // stuck to the bottom
  await expect(menu.getByRole("link", { name: "ภาพรวมวันนี้" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await menu.getByRole("link", { name: "สรุปรายวัน" }).click();
  await expect(page).toHaveURL(/\/family\/daily\?elder=/);
  await expect(page.getByRole("heading", { name: "สรุปรายวัน", level: 1 })).toBeVisible();
  await expect(page.getByText(/น้องหลานโทรทุก/)).toBeVisible();
  const days = page.getByRole("region", { name: "เลือกวัน" }).locator("ol li");
  await expect(days).toHaveCount(7);
  await days.first().getByRole("link").click();
  await expect(page).toHaveURL(/date=\d{4}-\d{2}-\d{2}/);
  const body = (await page.locator("main").innerText()) ?? "";
  for (const banned of [
    "2Q",
    "9Q",
    "ซึมเศร้า",
    "คะแนน",
    "ยาความดัน",
    "ยาเบาหวาน",
    "ยายสมศรี",
    "จากบทสนทนา",
  ]) {
    expect(body).not.toContain(banned);
  }
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
});

test("family dashboard: two linked elders → switch between them", async ({
  page,
  context,
  baseURL,
  request,
}) => {
  test.skip(!SECRET || !LINE_SECRET, "needs E2E_SESSION_SECRET and E2E_LINE_SECRET");
  const raw = JSON.stringify({
    events: [
      {
        type: "message",
        replyToken: "r",
        source: { userId: USER },
        message: { type: "text", text: "LTH-100004" }, // ยายสมศรี's demo code
      },
    ],
  });
  const sig = createHmac("sha256", LINE_SECRET).update(raw).digest("base64");
  const r = await request.post(`${BACKEND}/v1/line/webhook`, {
    data: raw,
    headers: { "Content-Type": "application/json", "x-line-signature": sig },
  });
  expect(r.status()).toBe(200);
  await signIn(context, baseURL!);
  await page.goto("/family");
  const nav = page.getByRole("navigation", { name: "เลือกผู้สูงอายุ" });
  await expect(nav.getByRole("link")).toHaveCount(2);
  await nav.getByRole("link", { name: "ยายสมศรี" }).click();
  await expect(page.getByRole("heading", { name: "ยายสมศรี" })).toBeVisible();
  await expect(
    page.getByRole("link", { name: "ตั้งค่าและแจ้งเตือน" }).filter({ visible: true }),
  ).toHaveAttribute("href", /elder=eld_somsri/);
});
