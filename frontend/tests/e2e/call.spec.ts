import { expect, test, type Page } from "@playwright/test";

// /call error handling (M3): no mic permission, typing instead, the internet dropping mid-call,
// and a summary that failed to send. Headless Chromium has a silent fake mic; the first test
// makes getUserMedia refuse, like a user who tapped "Block".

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

const micPanel = (page: Page) => page.getByText("ยังไม่อนุญาตให้ใช้ไมค์");

async function sayTyped(page: Page, text: string) {
  await page.getByPlaceholder("หรือพิมพ์แทนเสียง…").fill(text);
  await page.getByRole("button", { name: "ส่งข้อความ" }).click();
}

test("call: no mic → type instead, internet drop → retry, summary send again", async ({
  page,
  context,
}) => {
  test.setTimeout(150_000);
  await page.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = () =>
      Promise.reject(new DOMException("Permission denied", "NotAllowedError"));
  });
  await login(page);
  await page.goto("/call");
  await page.getByRole("button", { name: "ให้น้องหลานโทรมา (ทดสอบ)" }).click();
  await page.getByRole("button", { name: "รับสาย" }).click();

  // Greeting, then listening fails on the mic: a panel with how to fix it, not a stuck screen.
  await expect(micPanel(page)).toBeVisible({ timeout: 40_000 });
  await expect(page.getByRole("button", { name: "ลองอีกครั้ง" })).toBeVisible();

  await sayTyped(page, "สบายดีจ้า วันนี้ไปรดน้ำผักมา");
  await expect(micPanel(page)).toBeVisible({ timeout: 40_000 }); // replied, then listened again

  // Internet drops while น้องหลาน is answering: banner, then (still offline) a retry panel.
  await context.setOffline(true);
  await sayTyped(page, "กินข้าวแล้วจ้า");
  await expect(page.getByText("อินเทอร์เน็ตหลุด กำลังรอสัญญาณ…")).toBeVisible();
  await expect(page.getByText("อินเทอร์เน็ตหลุด กรุณาตรวจสัญญาณ")).toBeVisible({ timeout: 30_000 });
  await context.setOffline(false);

  // The summary fails to send once (server action dropped), then "ส่งสรุปอีกครั้ง" works.
  let dropped = false;
  await page.route("**/call", async (route) => {
    const r = route.request();
    if (
      !dropped &&
      r.method() === "POST" &&
      (await r.headerValue("next-action")) &&
      (r.postData() ?? "").includes("turns")
    ) {
      dropped = true;
      return route.abort();
    }
    return route.continue();
  });
  await page.getByRole("button", { name: "ลองอีกครั้ง" }).click();
  // The retry answers; the scripted น้องหลาน may also end the call by itself here.
  const failed = page.getByText("ส่งสรุปไม่สำเร็จ");
  await expect(micPanel(page).or(failed)).toBeVisible({ timeout: 40_000 });
  if (await micPanel(page).isVisible()) await page.getByRole("button", { name: "วางสาย" }).click();
  await expect(failed).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "ส่งสรุปอีกครั้ง" }).click();
  await expect(page.getByText(/ส่งสรุปแล้ว · สถานะ/)).toBeVisible({ timeout: 40_000 });

  // The test report shows this call with what the page measured, and exports it as CSV.
  await page.goto("/dashboard/test-report?days=1");
  await expect(page.getByRole("heading", { name: "ผลการทดสอบ" })).toBeVisible();
  await expect(page.getByText("ไมค์ใช้ไม่ได้").first()).toBeVisible();
  await expect(page.getByText("เน็ตหลุด").first()).toBeVisible();
  const csv = await page.request.get("/dashboard/test-report/csv?days=1");
  expect(csv.status()).toBe(200);
  const body = await csv.text();
  expect(body).toContain("first_ms_avg");
  expect(body).toMatch(/demo_call_[0-9a-f]+/);
});

test("call: answered after ringing → the AI intro starts within 1 s (answer_ms in the report)", async ({
  page,
}) => {
  test.setTimeout(120_000);
  await page.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = () =>
      Promise.reject(new DOMException("Permission denied", "NotAllowedError"));
  });
  await login(page);
  await page.goto("/call");
  await page.getByRole("button", { name: "ให้น้องหลานโทรมา (ทดสอบ)" }).click();
  await page.waitForTimeout(2500); // the phone rings a little, as a person takes it
  const tapped = Date.now();
  await page.getByRole("button", { name: "รับสาย" }).click();
  // The fixed intro (it says น้องหลาน is an AI) comes at once, not after the model.
  // ยายสมศรี already answered calls: the shorter intro after the first call (4 Dec), still "AI"
  await expect(page.getByText(/ผม.*ผู้ช่วย AI ครับ/).first()).toBeVisible({ timeout: 1000 });
  expect(Date.now() - tapped).toBeLessThan(1500);
  await expect(micPanel(page)).toBeVisible({ timeout: 40_000 }); // the rest of the opening, then listening
  await sayTyped(page, "สบายดีจ้า");
  await expect(micPanel(page)).toBeVisible({ timeout: 40_000 });
  await page.getByRole("button", { name: "วางสาย" }).click();
  await expect(page.getByText(/ส่งสรุปแล้ว · สถานะ/)).toBeVisible({ timeout: 40_000 });

  const csv = await (await page.request.get("/dashboard/test-report/csv?days=1")).text();
  const [head, row] = csv
    .replace(/^\uFEFF/, "")
    .trim()
    .split("\r\n");
  const ms = Number(row.split(",")[head.split(",").indexOf("answer_ms")]);
  expect(ms).toBeGreaterThanOrEqual(0);
  expect(ms).toBeLessThan(1000);
});

test("call: elder stays quiet → gentle nudge, then 'still there?', then a warm goodbye", async ({
  page,
}) => {
  test.setTimeout(150_000);
  // Chromium's fake mic plays a beep (that counts as speech): give the page a truly silent mic.
  await page.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = async () => {
      const ctx = new AudioContext();
      return ctx.createMediaStreamDestination().stream;
    };
  });
  await login(page);
  await page.goto("/call");
  await page.getByRole("button", { name: "ให้น้องหลานโทรมา (ทดสอบ)" }).click();
  await page.getByRole("button", { name: "รับสาย" }).click();
  // Nobody speaks: a soft nudge first (not "I didn't hear you").
  await expect(page.getByText(/ไม่รีบนะครับ|แล้วยังไงต่อครับ|ผมรอฟังอยู่นะครับ|ค่อย ๆ นึกได้เลยครับ/)).toBeVisible(
    {
      timeout: 60_000,
    },
  );
  await expect(page.getByText(/ยังได้ยินผมอยู่ไหมครับ|ยังอยู่ในสายไหมครับ/)).toBeVisible({
    timeout: 60_000,
  });
  await expect(page.getByText("ขอวางสายก่อนนะครับ")).toBeVisible({ timeout: 60_000 });
  await expect(page.getByRole("button", { name: "โทรใหม่" })).toBeVisible({ timeout: 20_000 });
});

test("call: chest pain mid-call shows the red alert before hang-up", async ({ page, context }) => {
  test.setTimeout(150_000);
  await page.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = () =>
      Promise.reject(new DOMException("Permission denied", "NotAllowedError"));
  });
  await login(page);
  await page.goto("/call?elder=eld_somsri");
  await page.getByRole("button", { name: "ให้น้องหลานโทรมา (ทดสอบ)" }).click();
  await page.getByRole("button", { name: "รับสาย" }).click();
  await expect(micPanel(page)).toBeVisible({ timeout: 40_000 });
  await sayTyped(page, "เมื่อกี้เจ็บหน้าอกมาก");
  await expect(micPanel(page)).toBeVisible({ timeout: 40_000 }); // replied (1669), still in the call

  // a second tab: the อสม. dashboard already shows it, the call has not ended
  const osm = await context.newPage();
  await osm.goto("/dashboard");
  const alerts = osm.getByRole("region", { name: "การ์ดแดงระหว่างสาย" });
  await expect(alerts.getByText("ยายสมศรี")).toBeVisible();
  await expect(alerts.getByText("รอลูกหลานกดรับทราบ (ภายใน 5 นาที)")).toBeVisible();
});
