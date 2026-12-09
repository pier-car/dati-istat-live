/**
 * Composizione delle story Instagram (1080×1920) e delle immagini Open Graph
 * (1200×630). Tutto è funzione del tempo: il fotogramma a t secondi è sempre
 * identico, così il video generato in CI e l'anteprima nel browser coincidono.
 */
import { fmtDate, fmtNum, fmtPeriod } from "../lib/format";
import type { Card } from "../lib/types";
import { drawViz, easeInOut, easeOut, font, seg, wrap } from "./charts";
import { REGIONS, VIEWBOX } from "./italy-geo";
import { withAlpha, type Theme } from "./theme";

export const STORY = { W: 1080, H: 1920, D: 10, FPS: 30, FINAL: 8.2 } as const;
export const OG = { W: 1200, H: 630 } as const;
/** Zone riservate all'interfaccia di Instagram (profilo in alto, risposta in basso). */
const SAFE_TOP = 200;
const SAFE_BOTTOM = 250;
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

/** Host pubblico del sito (es. istante.it), mostrato nelle story come invito; null in locale. */
export const SITE_HOST: string | null = (() => {
  try {
    const h = new URL(import.meta.env.SITE ?? "").host;
    return h && !/^(localhost|127\.)/.test(h) ? h : null;
  } catch {
    return null;
  }
})();

/** Avvertenza della card in al massimo 2 righe (font già impostato dal chiamante per la misura). */
/** Grafico parziale (es. 12 regioni su 20 nel dumbbell): da dire, perché il titolo parla di tutte. */
export function partialNote(card: Card): string | null {
  if (card.viz.type !== "dumbbell") return null;
  const k = card.viz.items.length, n = card.table.rows.length;
  return n > k ? `Nel grafico ${k} regioni su ${n}: tutte nella tabella sul sito` : null;
}

function cautionText(ctx: CanvasRenderingContext2D, card: Card, w: number): string[] {
  const part = partialNote(card);
  if (!card.caution && !part) return [];
  font(ctx, "m", 25, 500);
  const txt = !card.caution ? part! : card.perspective === "proiezioni" ? "Proiezione: stima con incertezza, non una previsione" : `Attenzione: ${card.caution}`;
  const l = wrap(ctx, txt, w);
  return l.length > 2 ? [l[0], l[1].replace(/\s*\S*$/, "") + "…"] : l;
}

export function drawStory(ctx: CanvasRenderingContext2D, card: Card, time: number, th: Theme, date: string) {
  const { W, H, D } = STORY;
  const t = Math.max(0, Math.min(D, time));
  const TW = W - 2 * M;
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
  font(ctx, "m", 28, 400);
  ctx.fillStyle = th.ink2;
  ctx.textAlign = "right";
  ctx.fillText(fmtDate(date), W - M, by + 34);
  ctx.textAlign = "left";

  // dissolvenza d'uscita (ultimo secondo) per un loop senza salti
  const out = 1 - easeInOut(seg(t, D - 1.1, D - 0.15));
  const appear = (a: number, b: number) => easeOut(seg(t, a, b)) * out;
  const color = th.series[0];

  let y = by + 116;
  // kicker: tema · punto di vista · periodo dei dati
  ctx.globalAlpha = appear(0.1, 0.7);
  ctx.fillStyle = color;
  ctx.fillRect(M, y - 24, 16, 16);
  font(ctx, "m", 30, 500);
  ctx.fillStyle = th.ink2;
  ctx.fillText(`${card.themeTitle} · ${card.perspectiveLabel}`.toUpperCase(), M + 30, y - 8);
  y += 34;

  // titolo: corpo che si adatta (al massimo 4 righe)
  let tsz = 68;
  font(ctx, "d", tsz, 600);
  let tl = wrap(ctx, card.title, TW);
  while (tl.length > 3 && tsz > 50) {
    tsz -= 4;
    font(ctx, "d", tsz, 600);
    tl = wrap(ctx, card.title, TW);
  }
  tl = tl.slice(0, 4);
  const lh = tsz * 1.1;
  const ta = appear(0.2, 1.0);
  ctx.globalAlpha = ta;
  ctx.fillStyle = th.ink;
  tl.forEach((ln, i) => ctx.fillText(ln, M, y + tsz + i * lh + (1 - ta) * 30));
  y += lh * tl.length + 36;

  // numero chiave (conta da 0) e nota
  const cnt = easeOut(seg(t, 0.6, 2.6));
  const full = numberText(card, 1);
  const nsz = fitSize(ctx, full, "d", 150, TW, 700);
  ctx.globalAlpha = appear(0.5, 1.0);
  font(ctx, "d", nsz, 700);
  ctx.fillStyle = color;
  ctx.fillText(numberText(card, cnt), M, y + nsz * 0.8);
  y += nsz * 0.98;
  if (card.valueNote) {
    font(ctx, "s", 34, 500);
    ctx.fillStyle = th.ink2;
    const nl = wrap(ctx, card.valueNote, TW).slice(0, 2);
    nl.forEach((ln, i) => ctx.fillText(ln, M, y + 30 + i * 42));
    y += 18 + nl.length * 42;
  }
  y += 34;

  // lettura
  font(ctx, "s", 38, 450);
  const rl = wrap(ctx, card.reading, TW).slice(0, 5);
  ctx.globalAlpha = appear(1.3, 2.1);
  ctx.fillStyle = th.ink;
  rl.forEach((ln, i) => ctx.fillText(ln, M, y + 38 + i * 50));
  y += rl.length * 50 + 24;

  // piede: fonte (a capo se serve) e indirizzo del sito
  const footerY = H - SAFE_BOTTOM;
  font(ctx, "m", 25, 400);
  const src = wrap(ctx, `Fonte: ISTAT · dataflow ${card.source.dataflow} · dati ${fmtPeriod(card.period)}`, TW);
  const lines = [...src, `Elaborazione ${BRAND} · non affiliato a ISTAT`];
  const cautionLines = cautionText(ctx, card, TW);
  const footTop = footerY - (lines.length - 1) * 34 - (SITE_HOST ? 52 : 0) - cautionLines.length * 34 - (cautionLines.length ? 6 : 0);

  // grafico: tutto lo spazio rimasto
  const chartTop = y + 40;
  const chartH = footTop - 60 - 28 - chartTop;
  ctx.globalAlpha = out * easeOut(seg(t, 1.0, 1.4));
  if (chartH > 240) {
    ctx.fillStyle = th.surface;
    roundRect(ctx, M - 28, chartTop - 28, W - 2 * M + 56, chartH + 56, 28);
    ctx.fill();
    drawViz(ctx, { x: M, y: chartTop, w: TW, h: chartH }, card.viz, {
      th: { ...th, bg: th.surface },
      t: seg(t, 1.2, 6.6),
      s: 30,
    });
  }

  ctx.globalAlpha = appear(1.5, 2.2);
  ctx.textAlign = "left";
  let fy = footTop;
  if (cautionLines.length) {
    font(ctx, "m", 25, 500);
    ctx.fillStyle = th.ink;
    cautionLines.forEach((ln) => { ctx.fillText(ln, M, fy); fy += 34; });
    fy += 6;
  }
  font(ctx, "m", 25, 400);
  ctx.fillStyle = th.ink2;
  lines.forEach((ln, i) => ctx.fillText(ln, M, fy + i * 34));
  if (SITE_HOST) {
    font(ctx, "m", 30, 500);
    ctx.fillStyle = th.ink;
    ctx.fillText(`Tutti i dati su ${SITE_HOST}`, M, footerY);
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

/** Italia stilizzata (regioni), con una regione evidenziata. */
function drawItaly(ctx: CanvasRenderingContext2D, th: Theme, x: number, y: number, h: number, highlight?: string) {
  const [, , vw, vh] = VIEWBOX;
  const sc = h / vh;
  ctx.save();
  ctx.translate(x - (vw * sc) / 2, y);
  ctx.scale(sc, sc);
  ctx.lineJoin = "round";
  for (const r of REGIONS) {
    const p = new Path2D(r.d);
    ctx.fillStyle = r.id === highlight ? th.series[0] : highlight ? th.muted : withAlpha(th.series[0], 0.35 + ((r.cy / vh) * 0.5));
    ctx.fill(p);
    ctx.strokeStyle = th.bg;
    ctx.lineWidth = 1.6 / sc;
    ctx.stroke(p);
  }
  ctx.restore();
}

export interface SummaryItem { kicker: string; value: string; label: string; color: string }

/**
 * Anteprima 1200×630 "a tabellone": titolo e fino a 4 numeri con didascalia.
 * Usata per l'edizione del giorno, le regioni e le pagine generali.
 */
export function drawSummaryOG(
  ctx: CanvasRenderingContext2D,
  th: Theme,
  o: { kicker: string; title: string; items: SummaryItem[]; foot: string; region?: string; map?: boolean },
) {
  const { W, H } = OG;
  const m = 60;
  ctx.save();
  ctx.fillStyle = th.bg;
  ctx.fillRect(0, 0, W, H);
  ctx.textBaseline = "alphabetic";
  ctx.textAlign = "left";
  const bw = brandMark(ctx, th, m, m - 6, 32);
  font(ctx, "d", 34, 650);
  ctx.fillStyle = th.ink;
  ctx.fillText(BRAND, m + bw + 12, m + 24);
  font(ctx, "m", 20, 500);
  ctx.fillStyle = th.ink2;
  ctx.textAlign = "right";
  ctx.fillText(o.kicker.toUpperCase(), W - m, m + 22);
  ctx.textAlign = "left";

  const withMap = o.map || o.region;
  const colW = withMap ? 820 : W - 2 * m;
  if (withMap) drawItaly(ctx, th, W - m - 120, 110, 440, o.region);

  let ts = 68;
  font(ctx, "d", ts, 600);
  let tl = wrap(ctx, o.title, colW);
  while (tl.length > 2 && ts > 44) {
    ts -= 4;
    font(ctx, "d", ts, 600);
    tl = wrap(ctx, o.title, colW);
  }
  ctx.fillStyle = th.ink;
  tl.slice(0, 3).forEach((ln, i) => ctx.fillText(ln, m, m + 70 + ts + i * ts * 1.06));

  const items = o.items.slice(0, withMap ? 3 : 4);
  const top = 330;
  const gap = 28;
  const cw = (colW - gap * (items.length - 1)) / Math.max(1, items.length);
  items.forEach((it, i) => {
    const x = m + i * (cw + gap);
    ctx.fillStyle = it.color;
    ctx.fillRect(x, top, 44, 6);
    font(ctx, "m", 17, 500);
    ctx.fillStyle = th.ink2;
    ctx.fillText(wrap(ctx, it.kicker.toUpperCase(), cw)[0], x, top + 40);
    const ns = fitSize(ctx, it.value, "d", 72, cw, 700);
    font(ctx, "d", ns, 700);
    ctx.fillStyle = th.ink;
    ctx.fillText(it.value, x, top + 46 + 72 * 0.9);
    font(ctx, "s", 21, 500);
    ctx.fillStyle = th.ink2;
    wrap(ctx, it.label, cw).slice(0, 4).forEach((ln, k) => ctx.fillText(ln, x, top + 146 + k * 26));
  });

  font(ctx, "m", 18, 400);
  ctx.fillStyle = th.ink2;
  ctx.fillText(o.foot, m, H - 34);
  ctx.restore();
}

/** Icona quadrata (PWA, apple-touch-icon): il marchio a tre barre. */
export function drawIcon(ctx: CanvasRenderingContext2D, th: Theme, size: number) {
  ctx.fillStyle = th.bg;
  ctx.fillRect(0, 0, size, size);
  const h = size * 0.5;
  const w = brandMarkWidth(h);
  brandMark(ctx, th, (size - w) / 2, (size - h) / 2, h);
}

function brandMarkWidth(h: number) {
  return 3 * h * 0.26 + 2 * h * 0.1;
}

/* ---------- post Instagram 4:5 (1080×1350): copertina, una card per tema, chiusura ---------- */
export const POST = { W: 1080, H: 1350 } as const;
const PM = 76;

function postHeader(ctx: CanvasRenderingContext2D, th: Theme, date: string, right?: string) {
  const { W } = POST;
  ctx.fillStyle = th.bg;
  ctx.fillRect(0, 0, W, POST.H);
  ctx.textBaseline = "alphabetic";
  ctx.textAlign = "left";
  const bw = brandMark(ctx, th, PM, 64, 36);
  font(ctx, "d", 38, 650);
  ctx.fillStyle = th.ink;
  ctx.fillText(BRAND, PM + bw + 14, 98);
  font(ctx, "m", 26, 400);
  ctx.fillStyle = th.ink2;
  ctx.textAlign = "right";
  ctx.fillText(right ?? fmtDate(date), W - PM, 96);
  ctx.textAlign = "left";
}

function postFooter(ctx: CanvasRenderingContext2D, th: Theme, text: string) {
  font(ctx, "m", 24, 400);
  ctx.fillStyle = th.ink2;
  const l = wrap(ctx, text, POST.W - 2 * PM).slice(0, 2);
  l.forEach((ln, i) => ctx.fillText(ln, PM, POST.H - 64 - (l.length - 1 - i) * 32));
}

export interface PostLead { kicker: string; value: string; note: string | null; title: string; color: string }
export interface PostTeaser { label: string; slide: number; color: string | null }

/**
 * Copertina: UN numero con la sua spiegazione (il payoff, che da solo vale il salvataggio)
 * e gli altri temi come promesse senza numero, con la slide dove si chiudono.
 */
export function drawPostCover(
  ctx: CanvasRenderingContext2D, th: Theme, date: string, weekday: string, lead: PostLead, teasers: PostTeaser[],
) {
  const { W, H } = POST;
  const TW = W - 2 * PM;
  ctx.save();
  postHeader(ctx, th, date, `${weekday} ${fmtDate(date)}`.toUpperCase());
  font(ctx, "m", 26, 500);
  ctx.fillStyle = th.ink2;
  ctx.fillText("OGGI IN ITALIA IN 3 NUMERI", PM, 196);
  ctx.fillStyle = lead.color;
  ctx.fillRect(PM, 236, 16, 16);
  ctx.fillStyle = th.ink2;
  wrap(ctx, lead.kicker.toUpperCase(), TW - 30).slice(0, 1).forEach((ln) => ctx.fillText(ln, PM + 30, 252));
  // il numero
  const ns = fitSize(ctx, lead.value, "d", 230, TW, 700);
  font(ctx, "d", ns, 700);
  ctx.fillStyle = lead.color;
  let y = 290 + ns * 0.8;
  ctx.fillText(lead.value, PM, y);
  y += ns * 0.24;
  if (lead.note) {
    font(ctx, "s", 34, 500);
    ctx.fillStyle = th.ink2;
    wrap(ctx, lead.note, TW).slice(0, 1).forEach((ln) => ctx.fillText(ln, PM, y + 34));
    y += 54;
  }
  // la frase che lo spiega
  let ts = 58;
  font(ctx, "d", ts, 600);
  let tl = wrap(ctx, lead.title, TW);
  while (tl.length > 3 && ts > 42) {
    ts -= 4;
    font(ctx, "d", ts, 600);
    tl = wrap(ctx, lead.title, TW);
  }
  ctx.fillStyle = th.ink;
  tl.slice(0, 4).forEach((ln, i) => ctx.fillText(ln, PM, y + 30 + ts + i * ts * 1.1));
  // le promesse: dove si chiudono
  const rowH = 78;
  let ty = H - 150 - teasers.length * rowH - 50;
  ctx.fillStyle = th.grid;
  ctx.fillRect(PM, ty, TW, 2);
  font(ctx, "m", 24, 500);
  ctx.fillStyle = th.ink2;
  ctx.fillText("DENTRO", PM, ty + 44);
  ty += 60;
  teasers.forEach((t) => {
    if (t.color) {
      ctx.fillStyle = t.color;
      ctx.fillRect(PM, ty + 22, 16, 16);
    } else {
      ctx.strokeStyle = th.ink2;
      ctx.lineWidth = 2;
      ctx.strokeRect(PM + 1, ty + 23, 14, 14);
    }
    font(ctx, "s", 38, 500);
    ctx.fillStyle = th.ink;
    ctx.fillText(wrap(ctx, t.label, TW - 160)[0], PM + 34, ty + 40);
    font(ctx, "m", 30, 500);
    ctx.fillStyle = th.ink2;
    ctx.textAlign = "right";
    ctx.fillText(`→ ${t.slide}`, W - PM, ty + 40);
    ctx.textAlign = "left";
    ty += rowH;
  });
  postFooter(ctx, th, "Scorri → · Fonte: ISTAT · elaborazione indipendente, non affiliata a ISTAT");
  ctx.restore();
}

export interface PostRegionRow { kicker: string; color: string; hi: string; lo: string; italia: string | null }

/** "La tua regione": per ogni tema il valore più alto e il più basso fra le regioni (dalle card territoriali). */
export function drawPostRegions(ctx: CanvasRenderingContext2D, th: Theme, date: string, rows: PostRegionRow[], index?: string) {
  const { W, H } = POST;
  const TW = W - 2 * PM;
  ctx.save();
  postHeader(ctx, th, date, index);
  font(ctx, "d", 84, 600);
  ctx.fillStyle = th.ink;
  ctx.fillText("La tua regione", PM, 250);
  font(ctx, "s", 34, 500);
  ctx.fillStyle = th.ink2;
  const sub = wrap(ctx, "Il valore più alto e il più basso fra le 20 regioni, per i temi di oggi. Dove si colloca la tua?", TW);
  sub.slice(0, 2).forEach((ln, i) => ctx.fillText(ln, PM, 314 + i * 44));
  const top = 314 + Math.min(2, sub.length) * 44 + 40;
  const rowH = Math.min(270, (H - 150 - top) / Math.max(1, rows.length));
  rows.forEach((r, i) => {
    const y = top + i * rowH;
    ctx.fillStyle = th.grid;
    ctx.fillRect(PM, y, TW, 2);
    ctx.fillStyle = r.color;
    ctx.fillRect(PM, y + 30, 16, 16);
    font(ctx, "m", 26, 500);
    ctx.fillStyle = th.ink2;
    ctx.fillText(wrap(ctx, r.kicker.toUpperCase(), TW - 30)[0], PM + 30, y + 46);
    const lines: [string, string][] = [["più alto", r.hi], ["più basso", r.lo]];
    lines.forEach(([k, v], j) => {
      const ly = y + 100 + j * 56;
      font(ctx, "m", 26, 500);
      ctx.fillStyle = th.ink2;
      ctx.fillText(k.toUpperCase(), PM, ly);
      const fs = fitSize(ctx, v, "s", 42, TW - 220, 600);
      font(ctx, "s", fs, 600);
      ctx.fillStyle = th.ink;
      ctx.fillText(v, PM + 220, ly);
    });
    if (r.italia) {
      font(ctx, "s", 30, 450);
      ctx.fillStyle = th.ink2;
      ctx.fillText(r.italia, PM + 220, y + 100 + 2 * 56 - 6);
    }
  });
  postFooter(ctx, th, "Tutte le 20 regioni, tema per tema: link in bio · Fonte: ISTAT · elaborazione indipendente, non affiliata a ISTAT");
  ctx.restore();
}

/** Una card: titolo, numero, grafico, lettura breve e fonte. */
export function drawPost(ctx: CanvasRenderingContext2D, card: Card, th: Theme, date: string, index?: string) {
  const { W, H } = POST;
  const TW = W - 2 * PM;
  ctx.save();
  postHeader(ctx, th, date, index);
  const color = th.series[0];
  let y = 180;
  ctx.fillStyle = color;
  ctx.fillRect(PM, y - 22, 16, 16);
  font(ctx, "m", 26, 500);
  ctx.fillStyle = th.ink2;
  ctx.fillText(`${card.themeTitle} · ${card.perspectiveLabel} · dati ${fmtPeriod(card.period)}`.toUpperCase(), PM + 30, y - 6);
  y += 22;
  let tsz = 60;
  font(ctx, "d", tsz, 600);
  let tl = wrap(ctx, card.title, TW);
  while (tl.length > 3 && tsz > 44) {
    tsz -= 4;
    font(ctx, "d", tsz, 600);
    tl = wrap(ctx, card.title, TW);
  }
  tl = tl.slice(0, 3);
  ctx.fillStyle = th.ink;
  tl.forEach((ln, i) => ctx.fillText(ln, PM, y + tsz + i * tsz * 1.1));
  y += tsz * 1.1 * tl.length + 26;
  const full = numberText(card, 1);
  const nsz = fitSize(ctx, full, "d", 112, TW * 0.62, 700);
  font(ctx, "d", nsz, 700);
  ctx.fillStyle = color;
  ctx.fillText(full, PM, y + nsz * 0.8);
  const nw = ctx.measureText(full).width;
  if (card.valueNote) {
    font(ctx, "s", 28, 500);
    ctx.fillStyle = th.ink2;
    wrap(ctx, card.valueNote, TW - nw - 24).slice(0, 2).forEach((ln, i) => ctx.fillText(ln, PM + nw + 24, y + nsz * 0.8 - (i === 0 ? 30 : -4)));
  }
  y += nsz * 0.95 + 24;

  const cl = cautionText(ctx, card, TW);
  font(ctx, "s", 30, 450);
  const rl = wrap(ctx, card.reading, TW).slice(0, 3);
  const footTop = H - 64 - 32;
  const readTop = footTop - 34 - rl.length * 40 - cl.length * 34 - (cl.length ? 10 : 0);
  const chartTop = y + 30, chartH = readTop - 40 - chartTop;
  if (chartH > 200) {
    ctx.fillStyle = th.surface;
    roundRect(ctx, PM - 24, chartTop - 24, TW + 48, chartH + 48, 24);
    ctx.fill();
    drawViz(ctx, { x: PM, y: chartTop, w: TW, h: chartH }, card.viz, { th: { ...th, bg: th.surface }, t: 1, s: 26 });
  }
  let ry = readTop;
  font(ctx, "s", 30, 450);
  ctx.fillStyle = th.ink;
  rl.forEach((ln, i) => ctx.fillText(ln, PM, ry + 30 + i * 40));
  ry += rl.length * 40 + 10;
  if (cl.length) {
    font(ctx, "m", 25, 500);
    ctx.fillStyle = th.ink;
    cl.forEach((ln, i) => ctx.fillText(ln, PM, ry + 26 + i * 34));
  }
  postFooter(ctx, th, `Fonte: ISTAT · dataflow ${card.source.dataflow} · elaborazione ${BRAND}, non affiliato a ISTAT`);
  ctx.restore();
}

/** Chiusura: dove trovare il resto. */
export function drawPostEnd(ctx: CanvasRenderingContext2D, th: Theme, date: string, nThemes: number) {
  const { W } = POST;
  ctx.save();
  postHeader(ctx, th, date);
  const TW = W - 2 * PM;
  font(ctx, "d", 84, 600);
  ctx.fillStyle = th.ink;
  const tl = wrap(ctx, `Domani altri 3 dei ${nThemes} temi`, TW);
  tl.forEach((ln, i) => ctx.fillText(ln, PM, 300 + i * 92));
  let y = 300 + tl.length * 92 + 40;
  font(ctx, "s", 38, 500);
  ctx.fillStyle = th.ink2;
  const rows = ["Li sceglie l'algoritmo ogni mattina: nemmeno noi sappiamo quali", "Lavoro, prezzi, salute, scuola, sicurezza, ambiente", "La tua regione a confronto con le altre, con fonte e tabella dei dati"];
  rows.forEach((r) => {
    ctx.fillStyle = th.series[0];
    ctx.fillRect(PM, y + 4, 12, 12);
    ctx.fillStyle = th.ink;
    const l = wrap(ctx, r, TW - 36);
    l.forEach((ln, k) => ctx.fillText(ln, PM + 36, y + 18 + k * 48));
    y += l.length * 48 + 30;
  });
  y += 30;
  font(ctx, "m", 40, 500);
  ctx.fillStyle = th.ink;
  ctx.fillText(SITE_HOST ?? BRAND, PM, y + 40);
  font(ctx, "s", 30, 450);
  ctx.fillStyle = th.ink2;
  ctx.fillText("Link in bio · salva e segui per l'edizione di domani", PM, y + 96);
  postFooter(ctx, th, "Dati ISTAT (licenza CC BY 4.0) · elaborazione indipendente, non affiliata a ISTAT");
  ctx.restore();
}
