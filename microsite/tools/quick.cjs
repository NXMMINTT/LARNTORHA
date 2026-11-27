// Build 10 slides (1.png..10.png) and the two upscaled decorations. Run from frontend/.
const sharp = require("sharp");
const fs = require("fs");
const path = require("path");
const site = path.join(__dirname, "..", "site");
const slides = "C:/Users/guyg9/Downloads/slide";
const dl = "C:/Users/guyg9/Downloads";
(async () => {
  const dir = path.join(site, "img", "slides");
  fs.rmSync(dir, { recursive: true, force: true });
  fs.mkdirSync(dir, { recursive: true });
  for (let i = 1; i <= 10; i++) {
    const src = path.join(slides, `${i}.png`);
    await sharp(src).resize({ width: 1920, withoutEnlargement: true }).webp({ quality: 86 }).toFile(path.join(dir, `${i}.webp`));
    await sharp(src).resize({ width: 720 }).webp({ quality: 78 }).toFile(path.join(dir, `${i}-sm.webp`));
  }
  const names = fs.readdirSync(dl);
  const demo = names.find((n) => n.endsWith("(1)-Photoroom (1).png"));
  const top = names.find((n) => n.endsWith("(1)-Photoroom.png"));
  await sharp(path.join(dl, demo)).webp({ quality: 92 }).toFile(path.join(site, "img", "demo-mascot.webp"));
  await sharp(path.join(dl, top)).webp({ quality: 92 }).toFile(path.join(site, "img", "hero-mascot.webp"));
  for (const f of ["demo-mascot.webp", "hero-mascot.webp"]) {
    const m = await sharp(path.join(site, "img", f)).metadata();
    console.log(f, m.width + "x" + m.height);
  }
})();
