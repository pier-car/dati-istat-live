/**
 * Composizione delle story Instagram (1080×1920) e delle immagini Open Graph
 * (1200×630). Tutto è funzione del tempo: il fotogramma a t secondi è sempre
 * identico, così il video generato in CI e l'anteprima nel browser coincidono.
 */
import { fmtDate, fmtNum, fmtPeriod } from "../lib/format";
import type { Card } from "../lib/types";
import { drawViz, easeInOut, easeOut, font, seg, wrap } from "./charts";
import { withAlpha, type Theme } from "./theme";

export const STORY = { W: 1080, H: 1920, D: 10, FPS: 30, FINAL: 8.2 } as const;
export const OG = { W: 1200, H: 630 } as const;
/** Zone riservate all'interfaccia di Instagram (profilo in alto, risposta in basso). */
const SAFE_TOP = 230;
const SAFE_BOTTOM = 290;
const M = 84;

export const BRAND = "Istante";

function brandMark(ctx: CanvasRenderingContext2D, th: Theme, x: number, y: number, h: number) {
  // tre barre a altezze diverse: il "grafico" minimo del marchio
  const w = h * 0.26;
  const hs = [0.55, 1, 0.75];
  hs.forEach((f, i) => {
    ctx.fillStyle = th.series[i === 1 ? 0 : i === 0 ? 1 : 2];
    ctx.fillRect(x + i * (w + h * 0.1), y + h * (1 - f), w, h * f);
  });
  return 3 * w + 2 * h * 0.1;
}

function numberText(card: Card, f: number) {
  return fmtNum(card.value * f, card.valueFmt);
}

/** Riduce il corpo finché il testo sta nella larghezza. */
function fitSize(ctx: CanvasRenderingContext2D, text: string, fam: "d" | "s", max: number, w: number, weight: number) {
  let size = max;
  for (;;) {
    font(ctx, fam, size, weight);
    if (ctx.measureText(text).width <= w || size < 40) return size;
    size -= 6;
  }
}

export function drawStory(ctx: CanvasRenderingContext2D, card: Card, time: number, th: Theme, date: string) {
  const { W, H, D } = STORY;
  const t = Math.max(0, Math.min(D, time));
  ctx.save();
  ctx.fillStyle = th.bg;
  ctx.fillRect(0, 0, W, H);

  // marchio: sempre visibile (anche nei fotogrammi di inizio/fine, per un loop pulito)
  const by = SAFE_TOP;
  const bw = brandMark(ctx, th, M, by, 38);
  font(ctx, "d", 40, 650);
  ctx.fillStyle = th.ink;
  ctx.textBaseline = "alphabetic";
  ctx.textAlign = "left";
  ctx.fillText(BRAND, M + bw + 16, by + 36);
  font(ctx, "m", 26, 400);
  ctx.fillStyle = th.ink2;
  ctx.textAlign = "right";
  ctx.fillText(fmtDate(date), W - M, by + 34);

  // dissolvenza d'uscita (ultimo secondo) per un loop senza salti
  const out = 1 - easeInOut(seg(t, D - 1.1, D - 0.15));
  const appear = (a: number, b: number) => easeOut(seg(t, a, b)) * out;
  const color = th.series[0];

  let y = by + 120;
  // kicker
  ctx.globalAlpha = appear(0.1, 0.7);
  ctx.fillStyle = color;
  ctx.fillRect(M, y - 22, 14, 14);
  font(ctx, "m", 28, 500);
  ctx.fillStyle = th.ink2;
  ctx.textAlign = "left";
  ctx.fillText(`${card.themeTitle} · ${card.perspectiveLabel}`.toUpperCase(), M + 28, y - 8);
  y += 40;

  // titolo
  font(ctx, "d", 84, 600);
  let tl = wrap(ctx, card.title, W - 2 * M);
  let tsz = 84;
  if (tl.length > 3) {
    tsz = 70;
    font(ctx, "d", tsz, 600);
    tl = wrap(ctx, card.title, W - 2 * M);
  }
  const ta = appear(0.2, 1.0);
  tl.forEach((ln, i) => {
    ctx.globalAlpha = ta;
    ctx.fillStyle = th.ink;
    ctx.fillText(ln, M, y + tsz + i * tsz * 1.06 + (1 - ta) * 30);
  });
  y += tsz * 1.06 * tl.length + 30;

  // numero chiave
  const cnt = easeOut(seg(t, 0.6, 2.6));
  const full = numberText(card, 1);
  const nsz = fitSize(ctx, full, "d", 210, W - 2 * M, 700);
  ctx.globalAlpha = appear(0.5, 1.0);
  font(ctx, "d", nsz, 700);
  ctx.fillStyle = color;
  ctx.fillText(numberText(card, cnt), M, y + nsz * 0.82);
  y += nsz * 0.9;
  if (card.valueNote) {
    font(ctx, "s", 34, 500);
    ctx.fillStyle = th.ink2;
    ctx.fillText(card.valueNote, M, y + 30);
    y += 48;
  }
  y += 24;

  // lettura
  font(ctx, "s", 40, 500);
  const rl = wrap(ctx, card.reading, W - 2 * M).slice(0, 4);
  ctx.globalAlpha = appear(1.3, 2.1);
  ctx.fillStyle = th.ink;
  rl.forEach((ln, i) => ctx.fillText(ln, M, y + 40 + i * 52));
  y += rl.length * 52 + 40;

  // grafico
  const footerY = H - SAFE_BOTTOM;
  const chartTop = y + 30;
  const chartH = footerY - 90 - chartTop;
  ctx.globalAlpha = out * easeOut(seg(t, 1.0, 1.4));
  if (chartH > 240) {
    ctx.fillStyle = th.surface;
    roundRect(ctx, M - 28, chartTop - 28, W - 2 * M + 56, chartH + 56, 28);
    ctx.fill();
    drawViz(ctx, { x: M, y: chartTop, w: W - 2 * M, h: chartH }, card.viz, {
      th: { ...th, bg: th.surface },
      t: seg(t, 1.2, 6.6),
      s: 30,
    });
  }

  // fonte
  ctx.globalAlpha = appear(1.5, 2.2);
  font(ctx, "m", 24, 400);
  ctx.fillStyle = th.ink2;
  ctx.textAlign = "left";
  ctx.fillText(`Fonte: ISTAT · dataflow ${card.source.dataflow} · dati ${fmtPeriod(card.period)}`, M, footerY - 30);
  ctx.fillText(`Elaborazione ${BRAND} — progetto indipendente, non affiliato a ISTAT`, M, footerY + 4);
  if (card.caution) {
    ctx.fillStyle = withAlpha(th.ink2, 1);
    ctx.fillText("Proiezione statistica: stima con incertezza, non una previsione certa", M, footerY - 64);
  }
  ctx.restore();
}

function roundRect(ctx: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

/** Immagine di anteprima 1200×630 per Open Graph / social. */
export function drawOG(ctx: CanvasRenderingContext2D, card: Card, th: Theme, date: string) {
  const { W, H } = OG;
  ctx.save();
  ctx.fillStyle = th.bg;
  ctx.fillRect(0, 0, W, H);
  const m = 56;
  const bw = brandMark(ctx, th, m, m - 4, 30);
  font(ctx, "d", 32, 650);
  ctx.fillStyle = th.ink;
  ctx.textAlign = "left";
  ctx.textBaseline = "alphabetic";
  ctx.fillText(BRAND, m + bw + 12, m + 24);
  font(ctx, "m", 20);
  ctx.fillStyle = th.ink2;
  ctx.fillText(`${card.themeTitle} · ${card.perspectiveLabel}`.toUpperCase(), m, m + 84);
  const colW = 560;
  font(ctx, "d", 50, 600);
  const tl = wrap(ctx, card.title, colW).slice(0, 4);
  ctx.fillStyle = th.ink;
  tl.forEach((ln, i) => ctx.fillText(ln, m, m + 140 + i * 54));
  const full = numberText(card, 1);
  const nsz = fitSize(ctx, full, "d", 120, colW, 700);
  font(ctx, "d", nsz, 700);
  ctx.fillStyle = th.series[0];
  ctx.fillText(full, m, H - m - 44);
  font(ctx, "m", 18);
  ctx.fillStyle = th.ink2;
  ctx.fillText(`Fonte: ISTAT · ${card.source.dataflow} · ${fmtDate(date)}`, m, H - m);
  ctx.fillStyle = th.surface;
  roundRect(ctx, 650, 40, W - 690, H - 80, 22);
  ctx.fill();
  drawViz(ctx, { x: 674, y: 62, w: W - 738, h: H - 124 }, card.viz, { th: { ...th, bg: th.surface }, t: 1, s: 15 });
  ctx.restore();
}
