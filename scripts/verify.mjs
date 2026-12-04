#!/usr/bin/env node
/**
 * Verifica visiva: apre ogni pagina del sito già avviato (astro preview), in
 * desktop e mobile, tema chiaro e scuro; scorre fino in fondo, salva screenshot,
 * raccoglie errori di console, eccezioni e richieste fallite. Esce con codice 1
 * se trova errori.
 *
 *   node scripts/verify.mjs --base http://localhost:4321/ --out shots
 */
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const arg = (k, d) => {
  const i = process.argv.indexOf(`--${k}`);
  return i > 0 ? process.argv[i + 1] : d;
};
const BASE = arg("base", "http://localhost:4321/").replace(/\/?$/, "/");
const OUT = path.resolve(arg("out", "shots"));
fs.mkdirSync(OUT, { recursive: true });

const latest = JSON.parse(fs.readFileSync("dist/data/latest.json", "utf-8"));
const archive = JSON.parse(fs.readFileSync("dist/data/archive/index.json", "utf-8"));
const pages = ["", "temi/", "temi/salute/", "regioni/", "regioni/campania/", "stories/", "archivio/", "metodo/", "come-usare-le-story/", ...archive.slice(0, 2).map((d) => `archivio/${d.date}/`)];
const views = [
  { name: "desktop", viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 },
  { name: "mobile", viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true },
];
const problems = [];
const browser = await chromium.launch();

for (const v of views) {
  for (const scheme of ["light", "dark"]) {
    const ctx = await browser.newContext({ ...v, colorScheme: scheme });
    for (const p of pages) {
      const page = await ctx.newPage();
      const tag = `${v.name}/${scheme}/${p || "home"}`;
      page.on("console", (m) => ["error", "warning"].includes(m.type()) && problems.push(`[console ${m.type()}] ${tag}: ${m.text()}`));
      page.on("pageerror", (e) => problems.push(`[eccezione] ${tag}: ${e.message}`));
      page.on("requestfailed", (r) => problems.push(`[rete] ${tag}: ${r.url()} ${r.failure()?.errorText}`));
      page.on("response", (r) => r.status() >= 400 && !r.url().includes("/stories/media/") && problems.push(`[HTTP ${r.status()}] ${tag}: ${r.url()}`));
      await page.goto(BASE + p, { waitUntil: "networkidle" });
      // scorre per attivare le animazioni (IntersectionObserver)
      await page.evaluate(async () => {
        for (let y = 0; y < document.body.scrollHeight; y += 500) {
          window.scrollTo(0, y);
          await new Promise((r) => setTimeout(r, 120));
        }
        // scorre anche i caroselli orizzontali
        document.querySelectorAll(".cards").forEach((c) => c.scrollTo({ left: 0 }));
        window.scrollTo(0, 0);
      });
      await page.waitForTimeout(2800);
      const file = path.join(OUT, `${v.name}-${scheme}-${(p || "home").replace(/\//g, "_") || "home"}.png`);
      await page.screenshot({ path: file, fullPage: true });
      // canvas vuoti?
      const blank = await page.evaluate(() =>
        [...document.querySelectorAll(".card .viz canvas")].filter((c) => {
          const cv = c;
          if (!cv.width) return true;
          const d = cv.getContext("2d").getImageData(0, 0, cv.width, cv.height).data;
          let ink = 0;
          for (let i = 3; i < d.length; i += 4 * 97) if (d[i] > 0) ink++;
          return ink < 5;
        }).length,
      );
      if (blank && p === "") problems.push(`[canvas vuoti] ${tag}: ${blank}`);
      // pagina più larga dello schermo: sul telefono il browser rimpicciolisce tutto
      // (si confronta con la larghezza del dispositivo, non con innerWidth che si allarga)
      const wide = await page.evaluate(() => document.documentElement.scrollWidth - Math.min(screen.width, window.outerWidth || screen.width));
      if (wide > 1) problems.push(`[pagina troppo larga] ${tag}: +${wide}px`);
      await page.close();
    }
    await ctx.close();
  }
}

// story 1080x1920: fotogramma finale di ciascuna card
const ctx = await browser.newContext({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 });
const page = await ctx.newPage();
page.on("pageerror", (e) => problems.push(`[eccezione] render: ${e.message}`));
const ids = latest.themes.flatMap((t) => t.cards.map((c) => c.id));
for (const id of ids) {
  await page.goto(`${BASE}render/?card=${id}`, { waitUntil: "networkidle" });
  await page.evaluate(() => window.__ready);
  for (const t of [1.5, 8.2]) {
    await page.evaluate((tt) => window.__frame(tt), t);
    await page.locator("#stage").screenshot({ path: path.join(OUT, `story-${id}-${t}.png`) });
  }
}
await browser.close();

fs.writeFileSync(path.join(OUT, "problems.txt"), problems.join("\n"));
if (problems.length) {
  console.error(`${problems.length} problemi:\n` + problems.join("\n"));
  process.exit(1);
}
console.log(`OK: ${pages.length} pagine × 4 viste, ${ids.length} story. Screenshot in ${OUT}`);
