#!/usr/bin/env node
/**
 * Genera le story del giorno: per ogni card apre /render/ in Chromium, disegna
 * i fotogrammi in modo deterministico (t = n / FPS) e li passa a ffmpeg
 * (H.264, yuv420p, faststart: compatibile con Instagram). Produce anche il PNG
 * del fotogramma finale e l'immagine Open Graph 1200×630.
 *
 *   node scripts/render-stories.mjs --base http://localhost:4321/ --out dist
 */
import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
let chromium;
try {
  ({ chromium } = require("playwright"));
} catch {
  ({ chromium } = await import("playwright"));
}

const args = Object.fromEntries(
  process.argv.slice(2).reduce((acc, a, i, arr) => (a.startsWith("--") ? [...acc, [a.slice(2), arr[i + 1]?.startsWith("--") ? "1" : arr[i + 1] ?? "1"]] : acc), []),
);
const BASE = (args.base || "http://localhost:4321/").replace(/\/?$/, "/");
const OUT = path.resolve(args.out || "dist");
const FPS = 30, D = 10, W = 1080, H = 1920;
const ONLY = args.only ? args.only.split(",") : null;
const FRAMES = args.frames ? Number(args.frames) : FPS * D;
const PARALLEL = Number(args.parallel || 3);

const latest = JSON.parse(fs.readFileSync(path.join(OUT, "data/latest.json"), "utf-8"));
const date = latest.date;
const ids = latest.themes.flatMap((t) => t.cards.map((c) => c.id)).filter((id) => !ONLY || ONLY.includes(id));
const mediaDir = path.join(OUT, "stories/media", date);
fs.mkdirSync(mediaDir, { recursive: true });

function ffmpeg(outFile) {
  const p = spawn("ffmpeg", [
    "-y", "-loglevel", "error",
    "-f", "image2pipe", "-framerate", String(FPS), "-c:v", "mjpeg", "-i", "-",
    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-profile:v", "high", "-level", "4.1",
    "-preset", "medium", "-crf", "19", "-r", String(FPS), "-movflags", "+faststart",
    "-vf", `scale=${W}:${H}`, outFile,
  ], { stdio: ["pipe", "inherit", "inherit"] });
  const done = new Promise((res, rej) => p.on("close", (code) => (code === 0 ? res() : rej(new Error(`ffmpeg exit ${code}`)))));
  return { stdin: p.stdin, done };
}

const browser = await chromium.launch();
const errors = [];

async function renderOne(id) {
  const ctx = await browser.newContext({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  page.on("pageerror", (e) => errors.push(`${id}: ${e.message}`));
  page.on("console", (m) => m.type() === "error" && errors.push(`${id}: ${m.text()}`));
  await page.goto(`${BASE}render/?card=${encodeURIComponent(id)}&date=${date}`, { waitUntil: "networkidle" });
  await page.evaluate(() => window.__ready);
  const canvas = page.locator("#stage");
  const t0 = Date.now();
  const enc = ffmpeg(path.join(mediaDir, `${id}.mp4`));
  for (let f = 0; f < FRAMES; f++) {
    await page.evaluate((t) => window.__frame(t), f / FPS);
    const buf = await canvas.screenshot({ type: "jpeg", quality: 92 });
    if (!enc.stdin.write(buf)) await new Promise((r) => enc.stdin.once("drain", r));
  }
  enc.stdin.end();
  await enc.done;
  await page.evaluate(() => window.__frame(8.2));
  await canvas.screenshot({ path: path.join(mediaDir, `${id}.png`), type: "png" });
  // Open Graph
  await page.setViewportSize({ width: 1200, height: 630 });
  await page.goto(`${BASE}render/?card=${encodeURIComponent(id)}&date=${date}&mode=og`, { waitUntil: "networkidle" });
  await page.evaluate(() => window.__ready);
  await page.locator("#stage").screenshot({ path: path.join(mediaDir, `${id}-og.png`), type: "png" });
  await ctx.close();
  console.log(`  ✓ ${id} (${((Date.now() - t0) / 1000).toFixed(1)} s)`);
}

const queue = [...ids];
await Promise.all(Array.from({ length: Math.min(PARALLEL, queue.length) }, async () => {
  while (queue.length) await renderOne(queue.shift());
}));
await browser.close();

if (ids.length) fs.copyFileSync(path.join(mediaDir, `${ids[0]}-og.png`), path.join(OUT, "og-default.png"));
fs.writeFileSync(path.join(mediaDir, "manifest.json"), JSON.stringify({ date, fps: FPS, seconds: D, width: W, height: H, stories: ids }, null, 1));
if (errors.length) {
  console.error("Errori nella pagina di render:\n" + errors.join("\n"));
  process.exit(1);
}
console.log(`Story generate in ${mediaDir}`);
