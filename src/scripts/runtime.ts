/** Utilità condivise dal browser: tema corrente, font, canvas ad alta densità. */
import { DARK, LIGHT, type Theme } from "../viz/theme";

export function currentMode(): "light" | "dark" {
  const t = document.documentElement.dataset.theme;
  if (t === "light" || t === "dark") return t;
  return matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

/** Tema con la serie primaria ruotata sul colore della sezione (0..2). */
export function themeFor(color: number, mode: "light" | "dark" = currentMode()): Theme {
  const base = mode === "dark" ? DARK : LIGHT;
  const k = ((color % base.series.length) + base.series.length) % base.series.length;
  return { ...base, series: [...base.series.slice(k), ...base.series.slice(0, k)] };
}

let fontsReady: Promise<unknown> | null = null;
export function loadFonts(): Promise<unknown> {
  if (!fontsReady) {
    const specs = [
      '600 40px "Fraunces Variable"',
      '700 40px "Fraunces Variable"',
      '500 20px "Inter Tight Variable"',
      '700 20px "Inter Tight Variable"',
      '400 20px "IBM Plex Mono"',
      '500 20px "IBM Plex Mono"',
    ];
    fontsReady = Promise.all(specs.map((s) => document.fonts.load(s).catch(() => null))).then(() => document.fonts.ready);
  }
  return fontsReady;
}

export function reducedMotion(): boolean {
  return matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/** Ridimensiona il canvas alla sua dimensione CSS × devicePixelRatio; ritorna il contesto già scalato. */
export function fitCanvas(c: HTMLCanvasElement): { ctx: CanvasRenderingContext2D; w: number; h: number } {
  const dpr = Math.min(2.5, window.devicePixelRatio || 1);
  const w = c.clientWidth, h = c.clientHeight;
  if (c.width !== Math.round(w * dpr) || c.height !== Math.round(h * dpr)) {
    c.width = Math.round(w * dpr);
    c.height = Math.round(h * dpr);
  }
  const ctx = c.getContext("2d")!;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  return { ctx, w, h };
}

export function baseUrl(p: string): string {
  return import.meta.env.BASE_URL.replace(/\/$/, "") + p;
}
