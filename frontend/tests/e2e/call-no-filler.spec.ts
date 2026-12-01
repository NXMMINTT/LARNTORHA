import { createHmac } from "node:crypto";

import { expect, test, type Page } from "@playwright/test";

import { FILLERS, TOPIC_LINES } from "../../src/components/call/voice";

// Code review M1: this test came from the branch without fillers. Since F1 a slow reply gets one
// short filler or acknowledgement; those lines are left out here, the rest must stay exact.
const SHORT_LINES = new Set<string>([...FILLERS, ...TOPIC_LINES]);

const INTRO = "สวัสดีครับ ผมน้องหลาน ผู้ช่วย AI ที่ลูกหลานสมัครไว้ครับ";
const FALLBACK = "วันนี้เป็นยังไงบ้างครับ";
const OPENING = "วันนี้คุณยายอยากเล่าเรื่องอะไรให้ฟังไหมครับ";
const REPLY = "รดน้ำผักแต่เช้าเลยนะครับ";
const MIC_PANEL = "ยังไม่อนุญาตให้ใช้ไมค์";

function deferred() {
  let resolve!: () => void;
  const promise = new Promise<void>((done) => { resolve = done; });
  return { promise, resolve };
}

// A short synthetic WAV. No ElevenLabs, local audio files, or browser speech synthesis.
function tone(): Buffer {
  const rate = 8000;
  const size = rate / 4;
  const wav = Buffer.alloc(44 + size * 2);
  wav.write("RIFF", 0);
  wav.writeUInt32LE(wav.length - 8, 4);
  wav.write("WAVEfmt ", 8);
  wav.writeUInt32LE(16, 16);
  wav.writeUInt16LE(1, 20);
  wav.writeUInt16LE(1, 22);
  wav.writeUInt32LE(rate, 24);
  wav.writeUInt32LE(rate * 2, 28);
  wav.writeUInt16LE(2, 32);
  wav.writeUInt16LE(16, 34);
  wav.write("data", 36);
  wav.writeUInt32LE(size * 2, 40);
  for (let i = 0; i < size; i += 1) wav.writeInt16LE(Math.round(1200 * Math.sin(2 * Math.PI * 180 * i / rate)), 44 + 2 * i);
  return wav;
}

async function routes(page: Page) {
  const opening = { request: deferred(), release: deferred() };
  const answer = { request: deferred(), release: deferred() };
  const requests: string[] = [];
  await page.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = () =>
      Promise.reject(new DOMException("Permission denied", "NotAllowedError"));
    document.addEventListener("playing", (event) => {
      if (event.target instanceof HTMLAudioElement) {
        const root = document.documentElement;
        root.dataset.voiceStarts = String(Number(root.dataset.voiceStarts || "0") + 1);
      }
    }, true);
  });
  await page.route("**/call/warm", (route) => route.fulfill({ json: { intro: INTRO } }));
  await page.route("**/call/tts", async (route) => {
    const { text } = route.request().postDataJSON() as { text: string };
    if (!SHORT_LINES.has(text)) requests.push(text);
    await route.fulfill({ contentType: "audio/wav", body: tone() });
  });
  await page.route("**/call/turn", async (route) => {
    const { history } = route.request().postDataJSON() as { history: { speaker: string }[] };
    const first = history.at(-1)?.speaker === "ai";
    const gate = first ? opening : answer;
    gate.request.resolve();
    await gate.release.promise;
    const text = first ? OPENING : REPLY;
    const done = { type: "done", turn: { speaker: "ai", text, end: false, source: "script", urgent: null } };
    await route.fulfill({ contentType: "application/x-ndjson",
      body: [JSON.stringify({ type: "sentence", text }), JSON.stringify(done), ""].join("\n") });
  });
  return { opening, answer, requests, releaseAll: () => {
    opening.release.resolve();
    answer.release.resolve();
  } };
}

const voiceStarts = (page: Page) => page.locator("html").getAttribute("data-voice-starts");

async function login(page: Page) {
  await page.goto("/login");
  await page.locator('[name="phone"]').fill("081-234-5678");
  await page.locator('[name="password"]').fill("demo-password");
  await page.getByRole("button", { name: /^เข้าสู่ระบบ$/ }).click();
  await page.waitForURL("**/dashboard");
}

test("/call: slow opening and late reply stay silent, then speak only the actual answer", async ({ page }) => {
  const f = await routes(page);
  try {
    await login(page);
    await page.goto("/call");
    await page.getByRole("button", { name: "ให้น้องหลานโทรมา (ทดสอบ)" }).click();
    await f.opening.request.promise;
    await page.getByRole("button", { name: "รับสาย" }).click();
    await expect(page.getByText(INTRO, { exact: true })).toBeVisible();
    // Both sample holds exceed the old 1500 ms threshold; the first stays below the opening cutoff.
    await page.waitForTimeout(1850);
    expect(f.requests).toEqual([INTRO]);
    expect(Number(await voiceStarts(page))).toBeGreaterThanOrEqual(1);
    f.opening.release.resolve();
    await expect(page.getByText(MIC_PANEL)).toBeVisible();
    await page.getByPlaceholder("หรือพิมพ์แทนเสียง…").fill("เมื่อเช้าไปรดน้ำผักมาจ้า");
    await page.getByRole("button", { name: "ส่งข้อความ" }).click();
    await f.answer.request.promise;
    await page.waitForTimeout(1800);
    expect(f.requests).toEqual([INTRO, OPENING]);
    expect(Number(await voiceStarts(page))).toBeGreaterThanOrEqual(2);
    f.answer.release.resolve();
    await expect.poll(() => f.requests, { timeout: 1400 }).toEqual([INTRO, OPENING, REPLY]);
    await expect(page.getByText(MIC_PANEL)).toBeVisible();
    expect(f.requests).toEqual([INTRO, OPENING, REPLY]);
    expect(Number(await voiceStarts(page))).toBeGreaterThanOrEqual(3);
    await test.info().attach("voice-requests", { body: JSON.stringify(f.requests), contentType: "application/json" });
  } finally {
    f.releaseAll();
  }
});

test("/family/call: stalled opening speaks one plain fallback and ignores late audio", async ({ page, context, baseURL }) => {
  const secret = process.env.E2E_SESSION_SECRET;
  test.skip(!secret || !baseURL, "requires local test backend E2E_SESSION_SECRET and baseURL");
  const f = await routes(page);
  try {
    const body = Buffer.from(JSON.stringify({ role: "elder", sub: "eld_somsri", exp: Math.floor(Date.now() / 1000) + 3600 })).toString("base64url");
    const signature = createHmac("sha256", secret!).update(body).digest("base64url");
    await context.addCookies([{ name: "ltr_elder", value: `${body}.${signature}`, url: `${baseURL}/family/call` }]);
    await page.goto("/family/call");
    await expect(page.getByText("น้องหลานเป็น AI")).toBeVisible();
    await f.opening.request.promise;
    await page.getByRole("button", { name: "รับสาย" }).click();
    await expect(page.getByText(INTRO, { exact: true })).toBeVisible();
    // intro + one filler after SLOW_MS + OPENING_MAX_WAIT_MS, then the plain question
    await expect.poll(() => f.requests, { timeout: 10000 }).toEqual([INTRO, FALLBACK]);
    await expect(page.getByText(MIC_PANEL)).toBeVisible();
    const late = page.waitForResponse((res) => res.url().endsWith("/family/call/turn"));
    f.opening.release.resolve();
    await (await late).finished();
    // Give the NDJSON consumer an opportunity to enqueue a late request, if it incorrectly tried.
    await page.waitForTimeout(350);
    expect(f.requests).toEqual([INTRO, FALLBACK]);
    expect(Number(await voiceStarts(page))).toBeGreaterThanOrEqual(2);
    await test.info().attach("voice-requests", { body: JSON.stringify(f.requests), contentType: "application/json" });
  } finally {
    f.releaseAll();
  }
});
