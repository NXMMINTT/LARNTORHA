// Prepare the six presentation slides and brand art as web-optimized images.
// The team's source deck uses these fixed file names. Run from frontend/ so `sharp` resolves:
//   node ../microsite/tools/images.mjs "C:\path\to\slide"
import { mkdirSync, readdirSync } from "node:fs";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const require = createRequire(join(process.cwd(), "package.json"));
const sharp = require("sharp");
const here = dirname(fileURLToPath(import.meta.url));
const site = join(here, "..", "site");
const slidesDir = process.argv[2];
if (!slidesDir) throw new Error("Pass the folder containing the six PNG slides.");

const files = readdirSync(slidesDir);
const named = (part) => {
  const matches = files.filter((name) => name.toLowerCase().endsWith(".png") && name.includes(part));
  if (matches.length !== 1) throw new Error(`Expected one PNG containing "${part}", found: ${matches}`);
  return matches[0];
};

// Fixed order confirmed against the deck visually on 21 Nov 2026.
const slides = [
  ["cover", named("หน้าปก")],
  ["problem", "3.png"],
  ["journey", "5.png"],
  ["persona", "4.png"],
  ["status", "6.png"],
  ["closing", named("ร่วมพัฒนา")],
];
for (const [, name] of slides) {
  if (!files.includes(name)) throw new Error(`Missing slide: ${name}`);
}

mkdirSync(join(site, "img", "slides"), { recursive: true });
for (let i = 0; i < slides.length; i += 1) {
  const [key, name] = slides[i];
  const src = join(slidesDir, name);
  const base = join(site, "img", "slides", `${i + 1}-${key}`);
  await sharp(src).resize({ width: 1920, withoutEnlargement: true }).webp({ quality: 84 }).toFile(base + ".webp");
  await sharp(src).resize({ width: 720, withoutEnlargement: true }).webp({ quality: 76 }).toFile(base + "-sm.webp");
  console.log(`slide ${i + 1}: ${key} <- ${name}`);
}

const assets = join(here, "..", "..", "frontend", "src", "assets");
mkdirSync(join(site, "img", "mascot"), { recursive: true });
await sharp(join(assets, "brand", "logo.png")).resize({ height: 120 }).webp({ quality: 90 }).toFile(join(site, "img", "logo.webp"));
await sharp(join(assets, "brand", "face.png")).resize({ width: 192 }).webp({ quality: 90 }).toFile(join(site, "img", "face.webp"));
await sharp(join(assets, "brand", "face.png")).resize({ width: 64 }).png().toFile(join(site, "favicon.png"));
for (const name of ["call.png", "laptop.png", "wink.png"]) {
  await sharp(join(assets, "mascot", name))
    .webp({ quality: 92 })
    .toFile(join(site, "img", "mascot", name.replace(/\.png$/, ".webp")));
}
console.log("original brand art done");
