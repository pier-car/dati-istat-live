/**
 * Palette "Bollettino": carta calda / inchiostro notte. Categorica validata con
 * lo script dataviz (CVD e contrasto) sui due fondi: terracotta, petrolio, ocra,
 * oliva, prugna. Sequenziale = una sola tinta (terracotta), divergente = petrolio
 * <-> terracotta con grigio caldo al centro.
 */
export interface Theme {
  mode: "light" | "dark";
  bg: string;
  surface: string;
  ink: string;
  ink2: string;
  grid: string;
  axis: string;
  muted: string;
  series: string[];
  seq: string[];
  divNeg: string[];
  mid: string;
}

export const LIGHT: Theme = {
  mode: "light",
  bg: "#f4efe6",
  surface: "#fbf8f2",
  ink: "#1b1814",
  ink2: "#5f574d",
  grid: "#e6dfd3",
  axis: "#b9ae9f",
  muted: "#d3cabd",
  series: ["#c4452c", "#0079a8", "#dca01b", "#4f8a2b", "#9b3f7a"],
  seq: ["#f6e0d5", "#efbea7", "#e4977a", "#d26a4b", "#b3462b", "#83301c"],
  divNeg: ["#d4e6ef", "#94c4dc", "#4a9cc4", "#0079a8", "#0a5a7c"],
  mid: "#e9e3d9",
};

export const DARK: Theme = {
  mode: "dark",
  bg: "#12110f",
  surface: "#1c1a17",
  ink: "#f2ece2",
  ink2: "#a89f92",
  grid: "#2e2a25",
  axis: "#4d463e",
  muted: "#4a443d",
  series: ["#e0603c", "#2f98cb", "#c8900f", "#3f8f3c", "#c766a6"],
  seq: ["#3b2620", "#5e3022", "#8c3d24", "#c0532f", "#e9774f", "#ffad8a"],
  divNeg: ["#203039", "#1d4a63", "#1f6a8f", "#2f98cb", "#7cc3e6"],
  mid: "#35312b",
};

export const FONT_DISPLAY = '"Fraunces Variable", "Fraunces", Georgia, serif';
export const FONT_SANS = '"Inter Tight Variable", "Inter Tight", system-ui, sans-serif';
export const FONT_MONO = '"IBM Plex Mono", ui-monospace, monospace';

function hexToRgb(h: string): [number, number, number] {
  const n = parseInt(h.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

/** Interpolazione lungo una rampa di colori, t in [0,1]. */
export function ramp(stops: string[], t: number): string {
  const x = Math.max(0, Math.min(1, t)) * (stops.length - 1);
  const i = Math.min(stops.length - 2, Math.floor(x));
  const f = x - i;
  const a = hexToRgb(stops[i]);
  const b = hexToRgb(stops[i + 1]);
  const c = a.map((v, k) => Math.round(v + (b[k] - v) * f));
  return `rgb(${c[0]},${c[1]},${c[2]})`;
}

export function withAlpha(hex: string, a: number): string {
  const [r, g, b] = hexToRgb(hex);
  return `rgba(${r},${g},${b},${a})`;
}

/** Colore dell'etichetta dentro un riempimento. */
export function inkOn(hex: string): string {
  const [r, g, b] = hexToRgb(hex).map((v) => {
    const c = v / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  const L = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  return L > 0.4 ? "#12110f" : "#ffffff";
}
