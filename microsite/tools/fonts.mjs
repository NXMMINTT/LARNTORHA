// Copy the main site's self-hosted fonts (Anuphan for headings, Noto Sans Thai for text) from the
// Next.js build output, so the microsite looks the same without loading Google Fonts.
// Usage: node microsite/tools/fonts.mjs   (after `npm run build` in frontend/)
import { copyFileSync, mkdirSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const next = join(here, "..", "..", "frontend", ".next", "static");
const out = join(here, "..", "site", "fonts");
mkdirSync(out, { recursive: true });

const cssFiles = [];
const walk = (d) => {
  for (const e of readdirSync(d, { withFileTypes: true })) {
    if (e.isDirectory()) walk(join(d, e.name));
    else if (e.name.endsWith(".css")) cssFiles.push(join(d, e.name));
  }
};
walk(next);

const want = { Anuphan: "Anuphan", "Noto Sans Thai": "Noto Sans Thai" };
const faces = new Map();
for (const f of cssFiles) {
  const css = readFileSync(f, "utf8");
  for (const m of css.matchAll(/@font-face\s*{[^}]*}/g)) {
    const block = m[0];
    const fam = /font-family:\s*['"]?([^;'"]+)['"]?/.exec(block)?.[1]?.trim();
    if (!fam || !(fam in want)) continue;
    const url = /url\(([^)]+\.woff2)\)/.exec(block)?.[1];
    if (!url) continue;
    const file = url.split("/").pop();
    faces.set(block, file);
  }
}
if (!faces.size) throw new Error("no Anuphan / Noto Sans Thai faces found in " + next);
let css = "/* Fonts copied from the main LarnTorHa site build (next/font, self-hosted). */\n";
for (const [block, file] of faces) {
  copyFileSync(join(next, "media", file), join(out, file));
  css += block.replace(/url\([^)]+\.woff2\)/, `url(${file})`) + "\n";
}
writeFileSync(join(out, "fonts.css"), css);
console.log(`fonts: ${faces.size} faces`);
