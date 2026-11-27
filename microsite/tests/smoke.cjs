// Local smoke and visual check for the static microsite.
// Usage: NODE_PATH=../frontend/node_modules node smoke.cjs <url> <screenshot-dir>
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");

const [base, out] = process.argv.slice(2);
fs.mkdirSync(out, { recursive: true });

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROME_EXE || undefined });
  const errors = [];
  const bad = [];
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const page = await context.newPage();
  page.on("console", (m) => m.type() === "error" && errors.push(`console: ${m.text()}`));
  page.on("pageerror", (e) => errors.push(`page: ${e.message}`));
  page.on("response", (r) => r.status() >= 400 && bad.push(`${r.status()} ${r.url()}`));
  await page.goto(base, { waitUntil: "networkidle" });
  if ((await page.locator("#slide-count").textContent()).trim() !== "1 / 10") throw new Error("wrong first slide");
  for (let i = 2; i <= 10; i++) {
    await page.locator("#next").click();
    await page.waitForFunction((n) => document.querySelector("#slide-count").textContent.trim() === `${n} / 10`, i);
    await page.waitForFunction(() => {
      const img = document.querySelector("#slide-image");
      return img.complete && img.naturalWidth > 600 && img.currentSrc.includes(`${document.querySelector("#slide-count").textContent.trim().split(" ")[0]}-`);
    });
  }
  const href = await page.locator("#demo .demo-button").getAttribute("href");
  if (href !== "https://la-9f0c86215a594b23b4c8d9bb2ea44061.ecs.ap-southeast-1.on.aws/demo") throw new Error("wrong demo link: " + href);
  await page.locator('[data-lang="en"]').click();
  if ((await page.locator("html").getAttribute("lang")) !== "en") throw new Error("English toggle failed");
  
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  if (overflow > 1) throw new Error(`desktop horizontal overflow: ${overflow}px`);
  await page.screenshot({ path: path.join(out, "desktop-en.png"), fullPage: true });
  await page.locator('[data-lang="th"]').click();
  await page.screenshot({ path: path.join(out, "desktop-th.png"), fullPage: true });

  const mobile = await browser.newPage({ viewport: { width: 390, height: 844 }, isMobile: true });
  mobile.on("console", (m) => m.type() === "error" && errors.push(`mobile console: ${m.text()}`));
  mobile.on("pageerror", (e) => errors.push(`mobile page: ${e.message}`));
  await mobile.goto(base, { waitUntil: "networkidle" });
  for (let i = 2; i <= 10; i++) await mobile.locator("#next").click();
  await mobile.waitForTimeout(350);
  const mobileOverflow = await mobile.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  if (mobileOverflow > 1) throw new Error(`mobile horizontal overflow: ${mobileOverflow}px`);
  await mobile.screenshot({ path: path.join(out, "mobile-th.png"), fullPage: true });
  await mobile.close();

  console.log(JSON.stringify({ errors, badResponses: bad, demoHref: href, desktopOverflow: overflow, mobileOverflow }, null, 2));
  if (errors.length || bad.length) process.exitCode = 1;
  await browser.close();
})().catch((e) => {
  console.error("MICROSITE SMOKE FAILED:", e.stack || e);
  process.exit(1);
});

