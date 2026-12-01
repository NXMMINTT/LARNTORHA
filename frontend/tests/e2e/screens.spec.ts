import { createHmac } from "node:crypto";
import { mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";

import { expect, test, type Page } from "@playwright/test";

// Every page on a 360 px phone and a laptop, Thai and English: a screenshot in docs/screens/
// and an automatic check for horizontal overflow, things sticking out of the screen, buttons
// on top of each other, and Thai left untranslated in English. Findings go to
// docs/screens/report.json (this test does not fail on them; layout tests elsewhere do).
// Needs the e2e backend with SESSION_SECRET = E2E_SESSION_SECRET and LINE_TO_USER_IDS=Ufamily_e2e
// (dev seed links ยายสำลี's guardian to that LINE id).

const OUT = path.resolve(__dirname, "../../../docs/screens");
const SECRET = process.env.E2E_SESSION_SECRET ?? "";
const b64url = (b: Buffer) => b.toString("base64url");
function session(role: "family" | "elder", sub: string): string {
  const exp = Math.floor(Date.now() / 1000) + 3600;
  const body = b64url(Buffer.from(JSON.stringify({ role, sub, exp })));
  return `${body}.${b64url(createHmac("sha256", SECRET).update(body).digest())}`;
}

const PAGES: { name: string; url: string; who: "public" | "osm" | "family" | "elder" }[] = [
  { name: "home", url: "/", who: "public" },
  { name: "login", url: "/login", who: "public" },
  { name: "register", url: "/register", who: "public" },
  { name: "dashboard", url: "/dashboard", who: "osm" },
  { name: "elder-detail", url: "/dashboard/elders/eld_samlee", who: "osm" },
  { name: "test-report", url: "/dashboard/test-report", who: "osm" },
  { name: "demo", url: "/demo", who: "osm" },
  { name: "call", url: "/call", who: "osm" },
  { name: "family", url: "/family", who: "family" },
  { name: "family-memories", url: "/family/memories", who: "family" },
  { name: "family-settings", url: "/family/settings", who: "family" },
  { name: "family-call", url: "/family/call", who: "elder" },
];
const SIZES = [
  { name: "360", width: 360, height: 780 },
  { name: "laptop", width: 1366, height: 820 },
];

// demo reset also clears the login rate limit (several logins in a row here)
test.beforeEach(async ({ request }) => {
  await request.post(`${process.env.E2E_BACKEND_URL ?? "http://localhost:8000"}/v1/demo/reset`, {
    headers: { "X-Internal-Token": process.env.INTERNAL_API_TOKEN ?? "" },
  });
});

type Finding = { page: string; size: string; lang: string; kind: string; detail: string };
const findings: Finding[] = [];

async function login(page: Page) {
  await page.goto("/login");
  await page.fill('[name="phone"]', "081-234-5678");
  await page.fill('[name="password"]', "demo-password");
  await page.getByRole("button", { name: "เข้าสู่ระบบ" }).click();
  await page.waitForURL("**/dashboard");
}

async function check(page: Page, lang: string) {
  return page.evaluate((en) => {
    const out: { kind: string; detail: string }[] = [];
    const W = window.innerWidth;
    const label = (el: Element) =>
      `${el.tagName.toLowerCase()}${el.id ? "#" + el.id : ""} "${(el.textContent ?? "").trim().slice(0, 40)}"`;
    const visible = (el: Element) => {
      const r = el.getBoundingClientRect();
      const s = getComputedStyle(el);
      return r.width > 0 && r.height > 0 && s.visibility !== "hidden" && s.display !== "none";
    };
    if (document.documentElement.scrollWidth > W + 1) {
      out.push({ kind: "page-scrolls-sideways", detail: `${document.documentElement.scrollWidth}px > ${W}px` });
    }
    const all = [...document.body.querySelectorAll("*")].filter(visible);
    for (const el of all) {
      const r = el.getBoundingClientRect();
      if (r.right > W + 2 && !el.closest("[data-scroll-x]")) {
        const p = el.parentElement;
        if (p && p.getBoundingClientRect().right > W + 2) continue; // report the outermost only
        out.push({ kind: "sticks-out", detail: `${label(el)} right=${Math.round(r.right)}` });
      }
      const s = getComputedStyle(el);
      const srOnly = r.width <= 2 || s.clip === "rect(0px, 0px, 0px, 0px)" || s.position === "absolute" && r.width <= 2;
      if (!srOnly && (s.overflow === "hidden" || s.textOverflow === "ellipsis") && el.scrollWidth > el.clientWidth + 2 && el.children.length === 0) {
        out.push({ kind: "text-cut", detail: label(el) });
      }
    }
    // Inside a closed <details> nothing can be seen or tapped, though Chrome still gives it a box.
    const shown = (el: Element) => {
      const d = el.closest("details");
      return !d || (d as HTMLDetailsElement).open || el.closest("summary") !== null;
    };
    const clickables = [...document.querySelectorAll("a[href],button,input,select,textarea")]
      .filter(visible)
      .filter(shown);
    for (let i = 0; i < clickables.length; i++) {
      for (let j = i + 1; j < clickables.length; j++) {
        const a = clickables[i], b = clickables[j];
        if (a.contains(b) || b.contains(a)) continue;
        const ra = a.getBoundingClientRect(), rb = b.getBoundingClientRect();
        const x = Math.min(ra.right, rb.right) - Math.max(ra.left, rb.left);
        const y = Math.min(ra.bottom, rb.bottom) - Math.max(ra.top, rb.top);
        if (x > 4 && y > 4) out.push({ kind: "buttons-overlap", detail: `${label(a)} × ${label(b)}` });
      }
    }
    const small = clickables.filter((el) => {
      const r = el.getBoundingClientRect();
      return W < 500 && (r.height < 32 || r.width < 32) && el.tagName !== "INPUT";
    });
    for (const el of small.slice(0, 5)) out.push({ kind: "small-tap-target", detail: label(el) });
    if (en) {
      const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      const seen = new Set<string>();
      for (let n = walker.nextNode(); n; n = walker.nextNode()) {
        const t = (n.nodeValue ?? "").trim();
        const el = n.parentElement;
        // Thai letters only (not ฿); what the AI or people said stays Thai on purpose (data-no-translate)
        if (!t || !/[\u0E01-\u0E3A\u0E40-\u0E5B]/.test(t) || !el || !visible(el)) continue;
        if (el.closest("[data-no-translate],script,style,textarea")) continue;
        if (!seen.has(t)) out.push({ kind: "not-translated", detail: t.slice(0, 80) });
        seen.add(t);
      }
    }
    const fonts = new Set(
      [...document.querySelectorAll("h1,h2,p,button,a,label")].filter(visible).map((el) => getComputedStyle(el).fontFamily.split(",")[0]),
    );
    if (fonts.size > 1) out.push({ kind: "fonts", detail: [...fonts].join(" | ") });
    return out;
  }, lang === "en");
}

for (const size of SIZES) {
  for (const lang of ["th", "en"]) {
    test(`screens ${size.name} ${lang}`, async ({ browser, baseURL }) => {
      test.setTimeout(240_000);
      const context = await browser.newContext({ viewport: { width: size.width, height: size.height }, locale: "th-TH" });
      await context.addCookies([
        { name: "ltr_family", value: session("family", "Ufamily_e2e"), url: baseURL! },
        { name: "ltr_elder", value: session("elder", "eld_somsri"), url: `${baseURL}/family/call` },
      ]);
      const page = await context.newPage();
      await login(page); // in Thai: the button is matched by its Thai name
      await context.addCookies([{ name: "lang", value: lang, url: baseURL! }]);
      mkdirSync(OUT, { recursive: true });
      for (const p of PAGES) {
        await page.goto(p.url);
        await page.waitForLoadState("networkidle").catch(() => {});
        await page.waitForTimeout(lang === "en" ? 1500 : 500); // AutoTranslate runs after load
        await page.screenshot({ path: path.join(OUT, `${p.name}-${size.name}-${lang}.png`), fullPage: true });
        for (const f of await check(page, lang)) findings.push({ page: p.name, size: size.name, lang, ...f });
      }
      await context.close();
      const mine = findings.filter((f) => f.size === size.name && f.lang === lang);
      writeFileSync(path.join(OUT, `report-${size.name}-${lang}.json`), JSON.stringify(mine, null, 2));
      // Mostly a report (docs/screens), but no page may scroll sideways (code review T6).
      expect(mine.filter((f) => f.kind === "page-scrolls-sideways")).toEqual([]);
    });
  }
}
