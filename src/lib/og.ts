/**
 * Immagini PNG generate a build time (anteprime social 1200×630 e icone) con
 * @napi-rs/canvas: le stesse funzioni di disegno del sito, senza browser.
 * Solo lato server (getStaticPaths / endpoint statici).
 */
import path from "node:path";
import { createRequire } from "node:module";
import type { Theme } from "../viz/theme";

type Ctx = CanvasRenderingContext2D;
const require = createRequire(import.meta.url);
let ready = false;

function setup() {
  if (ready) return;
  const { GlobalFonts, Path2D } = require("@napi-rs/canvas");
  const nm = path.resolve(process.cwd(), "node_modules");
  GlobalFonts.registerFromPath(path.join(nm, "@fontsource-variable/fraunces/files/fraunces-latin-wght-normal.woff2"), "Fraunces Variable");
  GlobalFonts.registerFromPath(path.join(nm, "@fontsource-variable/inter-tight/files/inter-tight-latin-wght-normal.woff2"), "Inter Tight Variable");
  GlobalFonts.registerFromPath(path.join(nm, "@fontsource/ibm-plex-mono/files/ibm-plex-mono-latin-400-normal.woff2"), "IBM Plex Mono");
  GlobalFonts.registerFromPath(path.join(nm, "@fontsource/ibm-plex-mono/files/ibm-plex-mono-latin-500-normal.woff2"), "IBM Plex Mono");
  // i grafici usano Path2D globale (come nel browser)
  (globalThis as unknown as { Path2D: unknown }).Path2D ??= Path2D;
  ready = true;
}

/** Disegna con `draw` su un canvas w×h e restituisce il PNG. */
export function renderPng(w: number, h: number, draw: (ctx: Ctx) => void): Uint8Array {
  setup();
  const { createCanvas } = require("@napi-rs/canvas");
  const canvas = createCanvas(w, h);
  draw(canvas.getContext("2d") as unknown as Ctx);
  return new Uint8Array(canvas.toBuffer("image/png"));
}

/** Come renderPng ma in JPEG: Instagram accetta solo JPEG. */
export function renderJpeg(w: number, h: number, draw: (ctx: Ctx) => void, quality = 92): Uint8Array {
  setup();
  const { createCanvas } = require("@napi-rs/canvas");
  const canvas = createCanvas(w, h);
  draw(canvas.getContext("2d") as unknown as Ctx);
  return new Uint8Array(canvas.encodeSync("jpeg", quality));
}

export function pngResponse(buf: Uint8Array): Response {
  return new Response(buf as BodyInit, { headers: { "Content-Type": "image/png" } });
}

export type { Theme };
