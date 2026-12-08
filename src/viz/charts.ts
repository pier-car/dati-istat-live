/**
 * Grafici su Canvas 2D, deterministici rispetto a t ∈ [0,1] (avanzamento
 * dell'animazione). La stessa funzione disegna la card sul sito, la story
 * 1080×1920 e ogni fotogramma del video: niente stato, niente random.
 */
import { fmtNum, fmtPeriod, niceTicks, tickDecimals, type NumFmt } from "../lib/format";
import type {
  BarsViz, DumbbellViz, LineViz, LorenzViz, MapViz, PyramidViz, RaceViz, ScatterViz, Viz, WaffleViz,
} from "../lib/types";
import { REGIONS, VIEWBOX } from "./italy-geo";
import { FONT_DISPLAY, FONT_MONO, FONT_SANS, ramp, withAlpha, type Theme } from "./theme";

export interface Box { x: number; y: number; w: number; h: number }
export interface Opts {
  th: Theme;
  /** avanzamento 0..1 */
  t: number;
  /** corpo base del testo in px */
  s: number;
  hover?: { x: number; y: number } | null;
}
export interface Tip { x: number; y: number; title: string; lines: string[] }

// ------------------------------------------------------------------ utilità
export const clamp = (v: number, a = 0, b = 1) => Math.max(a, Math.min(b, v));
export const seg = (t: number, a: number, b: number) => clamp((t - a) / (b - a));
export const easeOut = (t: number) => 1 - (1 - t) ** 3;
export const easeInOut = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2);
const lerp = (a: number, b: number, f: number) => a + (b - a) * f;

export function font(ctx: CanvasRenderingContext2D, fam: "d" | "s" | "m", size: number, weight = 400) {
  const f = fam === "d" ? FONT_DISPLAY : fam === "s" ? FONT_SANS : FONT_MONO;
  ctx.font = `${weight} ${Math.round(size)}px ${f}`;
}

export function wrap(ctx: CanvasRenderingContext2D, text: string, maxW: number): string[] {
  const words = text.split(/\s+/);
  const lines: string[] = [];
  let cur = "";
  for (const w of words) {
    const test = cur ? cur + " " + w : w;
    if (ctx.measureText(test).width > maxW && cur) {
      lines.push(cur);
      cur = w;
    } else cur = test;
  }
  if (cur) lines.push(cur);
  return lines;
}

/** Barra con estremo dati arrotondato e base squadrata. */
function bar(ctx: CanvasRenderingContext2D, x0: number, y: number, x1: number, h: number, r: number) {
  const dir = x1 >= x0 ? 1 : -1;
  const len = Math.abs(x1 - x0);
  if (len < 0.5) return;
  const rr = Math.min(r, len, h / 2);
  ctx.beginPath();
  if (dir > 0) {
    ctx.moveTo(x0, y);
    ctx.lineTo(x1 - rr, y);
    ctx.arcTo(x1, y, x1, y + rr, rr);
    ctx.lineTo(x1, y + h - rr);
    ctx.arcTo(x1, y + h, x1 - rr, y + h, rr);
    ctx.lineTo(x0, y + h);
  } else {
    ctx.moveTo(x0, y);
    ctx.lineTo(x1 + rr, y);
    ctx.arcTo(x1, y, x1, y + rr, rr);
    ctx.lineTo(x1, y + h - rr);
    ctx.arcTo(x1, y + h, x1 + rr, y + h, rr);
    ctx.lineTo(x0, y + h);
  }
  ctx.closePath();
  ctx.fill();
}

function dot(ctx: CanvasRenderingContext2D, x: number, y: number, r: number, fill: string, ring: string, ringW: number) {
  ctx.beginPath();
  ctx.arc(x, y, r + ringW, 0, Math.PI * 2);
  ctx.fillStyle = ring;
  ctx.fill();
  ctx.beginPath();
  ctx.arc(x, y, r, 0, Math.PI * 2);
  ctx.fillStyle = fill;
  ctx.fill();
}

function legend(ctx: CanvasRenderingContext2D, o: Opts, x: number, y: number, items: { label: string; color: string; line?: boolean }[]) {
  font(ctx, "s", o.s * 0.9, 500);
  ctx.textBaseline = "middle";
  let cx = x;
  for (const it of items) {
    ctx.fillStyle = it.color;
    if (it.line) {
      ctx.fillRect(cx, y - o.s * 0.08, o.s * 1.1, Math.max(1.5, o.s * 0.15));
    } else {
      ctx.beginPath();
      ctx.arc(cx + o.s * 0.4, y, o.s * 0.38, 0, Math.PI * 2);
      ctx.fill();
    }
    cx += o.s * (it.line ? 1.5 : 1.15);
    ctx.fillStyle = o.th.ink2;
    ctx.textAlign = "left";
    ctx.fillText(it.label, cx, y);
    cx += ctx.measureText(it.label).width + o.s * 1.2;
  }
  return o.s * 1.6;
}

function seriesColor(th: Theme, c: number) {
  return c < 0 ? th.ink2 : th.series[c % th.series.length];
}

function yAxis(ctx: CanvasRenderingContext2D, o: Opts, b: Box, ticks: number[], y: (v: number) => number, f: NumFmt) {
  const d = Math.max(tickDecimals(ticks), 0);
  font(ctx, "m", o.s * 0.78);
  ctx.textAlign = "right";
  ctx.textBaseline = "middle";
  for (const v of ticks) {
    const yy = Math.round(y(v)) + 0.5;
    ctx.strokeStyle = o.th.grid;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(b.x, yy);
    ctx.lineTo(b.x + b.w, yy);
    ctx.stroke();
    ctx.fillStyle = o.th.ink2;
    ctx.fillText(fmtNum(v, { ...f, d, sign: false, u: f.u && f.u.trim().length <= 2 ? f.u : "" }), b.x - o.s * 0.5, yy);
  }
}

function measureTicks(ctx: CanvasRenderingContext2D, o: Opts, ticks: number[], f: NumFmt) {
  font(ctx, "m", o.s * 0.78);
  const d = tickDecimals(ticks);
  return Math.max(...ticks.map((v) => ctx.measureText(fmtNum(v, { ...f, d, sign: false, u: f.u && f.u.trim().length <= 2 ? f.u : "" })).width));
}

// ------------------------------------------------------------------- linea
function drawLine(ctx: CanvasRenderingContext2D, B: Box, v: LineViz, o: Opts): Tip | null {
  const { th, s } = o;
  const main = v.series.filter((x) => !x.faint);
  let top = B.y;
  if (main.length >= 2 || v.proj) {
    const items = main.map((m) => ({ label: m.name, color: seriesColor(th, m.c) }));
    if (v.proj) items.push({ label: "proiezione", color: th.ink2 });
    top += legend(ctx, o, B.x, B.y + s * 0.6, items);
  }
  const all: number[] = [];
  for (const se of v.series) for (const p of se.pts) all.push(p[1]);
  if (v.band) for (const p of v.band) all.push(p[1], p[2]);
  if (v.proj) for (const p of v.proj) all.push(p[1]);
  if (v.baseline !== undefined) all.push(v.baseline);
  const ticks = niceTicks(Math.min(...all), Math.max(...all), o.s > 20 ? 5 : 4);
  const padL = measureTicks(ctx, o, ticks, v.fmt) + s * 0.9;
  const b: Box = { x: B.x + padL, y: top + s * 0.6, w: B.w - padL - s * 1.2, h: B.y + B.h - top - s * 2.4 };
  const n = v.periods.length;
  const x = (i: number) => b.x + (n <= 1 ? b.w / 2 : (i / (n - 1)) * b.w);
  const y0 = ticks[0], y1 = ticks[ticks.length - 1];
  const y = (val: number) => b.y + b.h - ((val - y0) / (y1 - y0)) * b.h;
  yAxis(ctx, o, b, ticks, y, v.fmt);
  if (v.baseline !== undefined && v.baseline > y0 && v.baseline < y1) {
    ctx.strokeStyle = th.axis;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(b.x, Math.round(y(v.baseline)) + 0.5);
    ctx.lineTo(b.x + b.w, Math.round(y(v.baseline)) + 0.5);
    ctx.stroke();
  }
  // etichette asse x: ~5, sempre prima e ultima osservata
  font(ctx, "m", s * 0.78);
  ctx.fillStyle = th.ink2;
  ctx.textBaseline = "top";
  const lastObs = Math.max(...v.series.flatMap((se) => se.pts.map((p) => p[0])));
  const nLab = Math.max(2, Math.floor(b.w / (s * 6)));
  const lab = new Set<number>([0, lastObs]);
  for (let k = 1; k < nLab - 1; k++) lab.add(Math.round((k / (nLab - 1)) * lastObs));
  if (v.proj && v.proj.length) lab.add(v.proj[v.proj.length - 1][0]);
  const placed: [number, number][] = [];
  for (const i of [...lab].sort((a, c) => a - c)) {
    const txt = fmtPeriod(v.periods[i]);
    const w = ctx.measureText(txt).width;
    let xx = x(i);
    ctx.textAlign = "center";
    if (xx - w / 2 < b.x - padL * 0.5) { ctx.textAlign = "left"; xx = b.x; }
    if (xx + w / 2 > B.x + B.w) { ctx.textAlign = "right"; }
    const l = ctx.textAlign === "left" ? xx : ctx.textAlign === "right" ? xx - w : xx - w / 2;
    if (placed.some(([a, c]) => l < c + s && l + w > a - s)) continue;
    placed.push([l, l + w]);
    ctx.fillText(txt, xx, b.y + b.h + s * 0.6);
  }

  const reveal = easeInOut(seg(o.t, 0, 0.72)) * lastObs;
  const path = (pts: [number, number][]) => {
    ctx.beginPath();
    let started = false;
    for (let k = 0; k < pts.length; k++) {
      const [i, val] = pts[k];
      if (i > reveal) {
        if (k > 0 && started) {
          const [pi, pv] = pts[k - 1];
          const f = (reveal - pi) / (i - pi);
          ctx.lineTo(x(reveal), y(lerp(pv, val, f)));
        }
        break;
      }
      if (!started) { ctx.moveTo(x(i), y(val)); started = true; } else ctx.lineTo(x(i), y(val));
    }
    return started;
  };
  // banda di previsione + proiezione
  const tp = easeOut(seg(o.t, 0.72, 0.95));
  if (v.band && tp > 0) {
    ctx.save();
    ctx.globalAlpha = tp;
    ctx.fillStyle = withAlpha(th.ink2, 0.16);
    ctx.beginPath();
    v.band.forEach(([i, lo], k) => (k ? ctx.lineTo(x(i), y(lo)) : ctx.moveTo(x(i), y(lo))));
    [...v.band].reverse().forEach(([i, , hi]) => ctx.lineTo(x(i), y(hi)));
    ctx.closePath();
    ctx.fill();
    ctx.restore();
  }
  if (v.proj && tp > 0) {
    ctx.save();
    ctx.strokeStyle = th.ink2;
    ctx.lineWidth = Math.max(2, s * 0.14);
    ctx.setLineDash([s * 0.5, s * 0.35]);
    ctx.beginPath();
    const P = v.proj;
    const upto = P[0][0] + (P[P.length - 1][0] - P[0][0]) * tp;
    P.forEach(([i, val], k) => {
      if (i > upto) return;
      if (k) ctx.lineTo(x(i), y(val)); else ctx.moveTo(x(i), y(val));
    });
    ctx.stroke();
    ctx.restore();
  }
  // area leggera sotto la serie principale (solo serie singola)
  if (main.length === 1 && !v.series.some((se) => se.faint)) {
    const pts = main[0].pts;
    if (path(pts)) {
      const endI = Math.min(reveal, pts[pts.length - 1][0]);
      ctx.lineTo(x(endI), b.y + b.h);
      ctx.lineTo(x(pts[0][0]), b.y + b.h);
      ctx.closePath();
      ctx.fillStyle = withAlpha(seriesColor(th, main[0].c), 0.1);
      ctx.fill();
    }
  }
  for (const se of v.series) {
    ctx.strokeStyle = se.faint ? withAlpha(th.ink2, 0.45) : seriesColor(th, se.c);
    ctx.lineWidth = se.faint ? Math.max(1.5, s * 0.1) : Math.max(2, s * 0.17);
    ctx.lineJoin = "round";
    ctx.lineCap = "round";
    if (path(se.pts)) ctx.stroke();
  }
  // etichette di serie (dirette) a fine linea quando >=2
  // marcatori (record ecc.)
  for (const m of v.marks ?? []) {
    if (m.i > reveal + 1e-9) continue;
    const a = easeOut(seg(o.t, (m.i / Math.max(1, lastObs)) * 0.72, (m.i / Math.max(1, lastObs)) * 0.72 + 0.12));
    ctx.save();
    ctx.globalAlpha = a;
    const mx = x(m.i), my = y(m.v);
    dot(ctx, mx, my, s * 0.32, th.ink, th.surface, Math.max(2, s * 0.12));
    font(ctx, "s", s * 0.85, 600);
    ctx.fillStyle = th.ink;
    ctx.textBaseline = "bottom";
    const w = ctx.measureText(m.label).width;
    let lx = mx;
    ctx.textAlign = "center";
    if (mx - w / 2 < b.x) { ctx.textAlign = "left"; lx = mx - s * 0.3; }
    if (mx + w / 2 > b.x + b.w) { ctx.textAlign = "right"; lx = mx + s * 0.3; }
    const above = my - s * 1.6 > b.y;
    ctx.textBaseline = above ? "bottom" : "top";
    ctx.fillText(m.label, lx, above ? my - s * 0.6 : my + s * 0.6);
    ctx.restore();
  }
  // punto finale con valore
  const tEnd = seg(o.t, 0.66, 0.8);
  if (tEnd > 0) {
    for (const se of main) {
      const last = se.pts[se.pts.length - 1];
      ctx.save();
      ctx.globalAlpha = easeOut(tEnd);
      const ex = x(last[0]), ey = y(last[1]);
      dot(ctx, ex, ey, Math.max(4, s * 0.36), seriesColor(th, se.c), th.surface, Math.max(2, s * 0.13));
      if (!v.proj) {
        font(ctx, "s", s * 0.95, 700);
        ctx.fillStyle = th.ink;
        ctx.textAlign = "right";
        ctx.textBaseline = "bottom";
        const lbl = fmtNum(last[1], v.fmt) + (main.length > 1 ? "" : "");
        ctx.fillText(lbl, ex, ey - s * 0.7);
      }
      ctx.restore();
    }
  }
  // hover
  if (o.hover && o.hover.x >= b.x - 4 && o.hover.x <= b.x + b.w + 4 && o.hover.y >= b.y && o.hover.y <= b.y + b.h) {
    const i = clamp(Math.round(((o.hover.x - b.x) / b.w) * (n - 1)), 0, n - 1);
    ctx.strokeStyle = th.axis;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(Math.round(x(i)) + 0.5, b.y);
    ctx.lineTo(Math.round(x(i)) + 0.5, b.y + b.h);
    ctx.stroke();
    const lines: string[] = [];
    for (const se of v.series) {
      const p = se.pts.find((q) => q[0] === i);
      if (p) {
        dot(ctx, x(i), y(p[1]), Math.max(4, s * 0.3), se.faint ? th.ink2 : seriesColor(th, se.c), th.surface, 2);
        lines.push(`${se.name}: ${fmtNum(p[1], v.fmt)}`);
      }
    }
    const pj = v.proj?.find((q) => q[0] === i);
    const bd = v.band?.find((q) => q[0] === i);
    if (pj) lines.push(`proiezione: ${fmtNum(pj[1], v.fmt)}`);
    if (bd) lines.push(`intervallo 90%: ${fmtNum(bd[1], v.fmt)} – ${fmtNum(bd[2], v.fmt)}`);
    if (lines.length) return { x: x(i), y: b.y, title: fmtPeriod(v.periods[i], true), lines };
  }
  return null;
}

// ------------------------------------------------------------------- barre
function drawBars(ctx: CanvasRenderingContext2D, B: Box, v: BarsViz, o: Opts): Tip | null {
  const { th } = o;
  const n = v.items.length;
  const s = Math.min(o.s, ((B.h - (v.ref ? o.s * 1.8 : 0)) / n) * 0.72);
  font(ctx, "s", s * 0.9, 500);
  const labW = Math.min(B.w * 0.38, Math.max(...v.items.map((i) => ctx.measureText(i.label).width)) + s * 0.8);
  font(ctx, "s", s * 0.9, 700);
  const valW = Math.max(...v.items.map((i) => ctx.measureText(fmtNum(i.v, v.fmt)).width)) + s * 0.6;
  const vals = v.items.map((i) => i.v).concat(v.ref ? [v.ref.v] : []);
  const lo = Math.min(0, ...vals), hi = Math.max(0, ...vals);
  const top = v.ref ? s * 1.8 : 0;
  const pb: Box = { x: B.x + labW, y: B.y + top, w: B.w - labW - valW, h: B.h - top };
  const X = (val: number) => pb.x + ((val - lo) / (hi - lo || 1)) * pb.w;
  const rowH = pb.h / n;
  const th_ = Math.min(rowH * 0.66, s * 1.9);
  const anyHl = v.items.some((i) => i.hl);
  let tip: Tip | null = null;
  v.items.forEach((it, k) => {
    const a = (k / n) * 0.45;
    const p = easeOut(seg(o.t, a, a + 0.5));
    const cy = pb.y + rowH * k + rowH / 2;
    const color = !anyHl || it.hl ? th.series[0] : th.muted;
    ctx.fillStyle = color;
    bar(ctx, X(0), cy - th_ / 2, X(0) + (X(it.v) - X(0)) * p, th_, Math.max(3, s * 0.3));
    font(ctx, "s", s * 0.9, it.hl ? 700 : 500);
    ctx.fillStyle = it.hl ? th.ink : th.ink2;
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    ctx.fillText(it.label, pb.x - s * 0.5, cy);
    if (p > 0.05) {
      font(ctx, "s", s * 0.9, it.hl ? 700 : 500);
      ctx.fillStyle = th.ink;
      ctx.globalAlpha = seg(p, 0.3, 1);
      const neg = it.v < 0;
      ctx.textAlign = neg ? "right" : "left";
      ctx.fillText(fmtNum(it.v * (neg ? 1 : 1), v.fmt), X(0) + (X(it.v) - X(0)) * p + (neg ? -s * 0.4 : s * 0.4), cy);
      ctx.globalAlpha = 1;
    }
    if (o.hover && o.hover.y >= cy - rowH / 2 && o.hover.y < cy + rowH / 2 && o.hover.x >= B.x && o.hover.x <= B.x + B.w) {
      tip = { x: X(it.v), y: cy - th_ / 2, title: it.label, lines: [fmtNum(it.v, v.fmt)] };
    }
  });
  if (lo < 0) {
    ctx.fillStyle = th.axis;
    ctx.fillRect(Math.round(X(0)), pb.y, 1, pb.h);
  }
  if (v.ref) {
    const r = easeOut(seg(o.t, 0.55, 0.85));
    if (r > 0) {
      ctx.save();
      ctx.globalAlpha = r;
      const rx = Math.round(X(v.ref.v)) + 0.5;
      ctx.strokeStyle = th.ink;
      ctx.lineWidth = Math.max(1, s * 0.08);
      ctx.beginPath();
      ctx.moveTo(rx, pb.y - s * 0.4);
      ctx.lineTo(rx, pb.y + pb.h);
      ctx.stroke();
      font(ctx, "s", s * 0.8, 600);
      ctx.fillStyle = th.ink;
      ctx.textBaseline = "bottom";
      ctx.textAlign = rx > pb.x + pb.w * 0.7 ? "right" : "left";
      ctx.fillText(`${v.ref.label} ${fmtNum(v.ref.v, v.fmt)}`, rx + (ctx.textAlign === "left" ? s * 0.3 : -s * 0.3), pb.y - s * 0.4);
      ctx.restore();
    }
  }
  return tip;
}

// -------------------------------------------------------------------- mappa
let PATHS: { id: string; name: string; p: Path2D; cx: number; cy: number }[] | null = null;
function regionPaths() {
  if (!PATHS) PATHS = REGIONS.map((r) => ({ id: r.id, name: r.name, p: new Path2D(r.d), cx: r.cx, cy: r.cy }));
  return PATHS;
}

function drawMap(ctx: CanvasRenderingContext2D, B: Box, v: MapViz, o: Opts): Tip | null {
  const { th, s } = o;
  const [, , vw, vh] = VIEWBOX;
  const legendH = s * 3.2;
  const sc = Math.min(B.w / vw, (B.h - legendH) / vh);
  const ox = B.x + (B.w - vw * sc) / 2;
  const oy = B.y;
  const vals = Object.values(v.values);
  const lo = Math.min(...vals), hi = Math.max(...vals);
  const colorOf = (val: number) => {
    if (v.diverging) {
      const m = v.diverging.mid;
      const span = Math.max(hi - m, m - lo) || 1;
      const f = (val - m) / span;
      return f >= 0 ? ramp([th.mid, ...th.seq.slice(2)], f) : ramp([th.mid, ...th.divNeg.slice(1)], -f);
    }
    return ramp(th.seq, (val - lo) / (hi - lo || 1));
  };
  const regs = regionPaths();
  const order = [...regs].sort((a, b) => a.cy - b.cy).map((r) => r.id);
  let tip: Tip | null = null;
  ctx.save();
  ctx.translate(ox, oy);
  ctx.scale(sc, sc);
  ctx.lineJoin = "round";
  for (const r of regs) {
    const val = v.values[r.id];
    const k = order.indexOf(r.id);
    const a = (k / regs.length) * 0.55;
    const p = easeOut(seg(o.t, a, a + 0.3));
    ctx.fillStyle = th.muted;
    ctx.globalAlpha = 0.55;
    ctx.fill(r.p);
    ctx.globalAlpha = 1;
    if (val !== undefined && p > 0) {
      ctx.globalAlpha = p;
      ctx.fillStyle = colorOf(val);
      ctx.fill(r.p);
      ctx.globalAlpha = 1;
    }
    ctx.strokeStyle = th.surface;
    ctx.lineWidth = Math.max(1, 1.6 / sc) ;
    ctx.stroke(r.p);
  }
  let hovered: (typeof regs)[number] | undefined;
  if (o.hover) {
    // isPointInPath: il tracciato segue la trasformazione corrente, il punto è in pixel del dispositivo
    const k = ctx.canvas.clientWidth ? ctx.canvas.width / ctx.canvas.clientWidth : 1;
    const hx = o.hover.x * k, hy = o.hover.y * k;
    hovered = regs.find((r) => ctx.isPointInPath(r.p, hx, hy));
    if (hovered) {
      ctx.strokeStyle = th.ink;
      ctx.lineWidth = 2.5 / sc;
      ctx.stroke(hovered.p);
    }
  }
  ctx.restore();
  if (hovered) {
    const val = v.values[hovered.id];
    tip = { x: ox + hovered.cx * sc, y: oy + hovered.cy * sc, title: hovered.name, lines: [val === undefined ? "dato non disponibile" : fmtNum(val, v.fmt)] };
  }
  // richiami
  const tc = easeOut(seg(o.t, 0.75, 0.95));
  if (tc > 0 && v.callouts) {
    ctx.save();
    ctx.globalAlpha = tc;
    for (const id of v.callouts) {
      const r = regs.find((q) => q.id === id);
      if (!r || v.values[id] === undefined) continue;
      const cx = ox + r.cx * sc, cy = oy + r.cy * sc;
      dot(ctx, cx, cy, Math.max(3, s * 0.22), th.ink, th.surface, 2);
      const right = r.cx < vw * 0.55;
      const lx = right ? Math.max(cx + s * 1.5, ox + vw * sc * 0.62) : Math.min(cx - s * 1.5, ox + vw * sc * 0.38);
      ctx.strokeStyle = th.ink;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.lineTo(lx, cy);
      ctx.stroke();
      ctx.textAlign = right ? "left" : "right";
      ctx.textBaseline = "bottom";
      font(ctx, "s", s * 0.85, 600);
      ctx.fillStyle = th.ink;
      ctx.fillText(v.names[id] ?? r.name, lx + (right ? s * 0.3 : -s * 0.3), cy - s * 0.1);
      ctx.textBaseline = "top";
      font(ctx, "s", s * 0.95, 700);
      ctx.fillText(fmtNum(v.values[id], v.fmt), lx + (right ? s * 0.3 : -s * 0.3), cy + s * 0.1);
    }
    ctx.restore();
  }
  // legenda continua
  const ly = B.y + B.h - legendH + s * 1.4;
  const lw = Math.min(B.w * 0.7, s * 16);
  const lx0 = B.x + (B.w - lw) / 2;
  const grad = ctx.createLinearGradient(lx0, 0, lx0 + lw, 0);
  const steps = 12;
  for (let k = 0; k <= steps; k++) grad.addColorStop(k / steps, colorOf(lo + ((hi - lo) * k) / steps));
  ctx.fillStyle = grad;
  ctx.fillRect(lx0, ly, lw, s * 0.55);
  font(ctx, "m", s * 0.75);
  ctx.fillStyle = th.ink2;
  ctx.textBaseline = "top";
  ctx.textAlign = "left";
  ctx.fillText(fmtNum(lo, v.fmt), lx0, ly + s * 0.8);
  ctx.textAlign = "right";
  ctx.fillText(fmtNum(hi, v.fmt), lx0 + lw, ly + s * 0.8);
  ctx.textAlign = "center";
  ctx.textBaseline = "bottom";
  font(ctx, "s", s * 0.8, 500);
  ctx.fillText(v.legend, lx0 + lw / 2, ly - s * 0.3);
  return tip;
}

// --------------------------------------------------------------- bar race
function drawRace(ctx: CanvasRenderingContext2D, B: Box, v: RaceViz, o: Opts): Tip | null {
  const { th } = o;
  const s = Math.min(o.s, ((B.h - o.s * 3) / v.top) * 0.6);
  const F = v.frames.length;
  const pos = easeInOut(seg(o.t, 0.02, 0.9)) * (F - 1);
  const f0 = Math.min(F - 1, Math.floor(pos));
  const f1 = Math.min(F - 1, f0 + 1);
  const fr = easeInOut(pos - f0);
  const labels = [...new Set(v.frames.flatMap((f) => f.items.map((i) => i.label)))];
  const rankIn = (f: number) => {
    const sorted = [...v.frames[f].items].sort((a, b) => b.v - a.v);
    const m = new Map<string, { r: number; v: number }>();
    sorted.forEach((it, k) => m.set(it.label, { r: k, v: it.v }));
    return m;
  };
  const A = rankIn(f0), Bm = rankIn(f1);
  const rows = labels
    .map((l) => {
      const a = A.get(l) ?? { r: labels.length, v: 0 };
      const b = Bm.get(l) ?? { r: labels.length, v: 0 };
      return { l, r: lerp(a.r, b.r, fr), v: lerp(a.v, b.v, fr) };
    })
    .filter((x) => x.r < v.top + 0.99);
  const maxV = Math.max(...rows.map((r) => r.v), 1e-9);
  font(ctx, "s", s * 0.9, 600);
  const labW = Math.min(B.w * 0.36, Math.max(...labels.map((l) => ctx.measureText(l).width)) + s * 0.8);
  const valW = s * 5;
  const rowH = (B.h - s * 3) / v.top;
  const bh = Math.min(rowH * 0.7, s * 2);
  const appear = easeOut(seg(o.t, 0, 0.12));
  for (const r of rows) {
    const cy = B.y + r.r * rowH + rowH / 2;
    const alpha = clamp(v.top - r.r) * appear;
    ctx.globalAlpha = alpha;
    const w = ((B.w - labW - valW) * r.v) / maxV;
    ctx.fillStyle = r.l === "Italia" ? th.series[0] : th.series[1];
    bar(ctx, B.x + labW, cy - bh / 2, B.x + labW + w, bh, Math.max(3, s * 0.3));
    font(ctx, "s", s * 0.9, 600);
    ctx.fillStyle = th.ink;
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    ctx.fillText(r.l, B.x + labW - s * 0.5, cy);
    ctx.textAlign = "left";
    font(ctx, "s", s * 0.9, 500);
    ctx.fillText(fmtNum(r.v, v.fmt), B.x + labW + w + s * 0.4, cy);
    ctx.globalAlpha = 1;
  }
  font(ctx, "d", s * 3, 600);
  ctx.fillStyle = withAlpha(th.ink2, 0.9);
  ctx.textAlign = "right";
  ctx.textBaseline = "bottom";
  const period = v.frames[fr > 0.5 ? f1 : f0].period;
  ctx.fillText(fmtPeriod(period), B.x + B.w, B.y + B.h);
  return null;
}

// ------------------------------------------------------------------ waffle
function drawWaffle(ctx: CanvasRenderingContext2D, B: Box, v: WaffleViz, o: Opts): Tip | null {
  const { th, s } = o;
  const tall = B.h > B.w * 1.15;
  const legendSpace = tall ? s * 1.9 * v.groups.length + s : 0;
  const side = Math.min(tall ? B.w : B.w * 0.55, B.h - legendSpace);
  const cell = side / 10;
  const gx = tall ? B.x + (B.w - side) / 2 : B.x;
  const gy = B.y + (tall ? 0 : (B.h - side) / 2);
  const colors: string[] = [];
  for (const g of v.groups) for (let k = 0; k < g.n; k++) colors.push(g.c < 0 ? th.muted : th.series[g.c]);
  let tip: Tip | null = null;
  for (let k = 0; k < 100; k++) {
    const row = Math.floor(k / 10), col = k % 10;
    const a = (k / 100) * 0.65;
    const p = easeOut(seg(o.t, a, a + 0.18));
    const cx = gx + col * cell + cell / 2;
    const cy = gy + row * cell + cell / 2;
    ctx.fillStyle = th.grid;
    ctx.beginPath();
    ctx.arc(cx, cy, cell * 0.36, 0, Math.PI * 2);
    ctx.fill();
    if (p > 0) {
      ctx.fillStyle = colors[k] ?? th.muted;
      ctx.beginPath();
      ctx.arc(cx, cy, cell * 0.36 * p, 0, Math.PI * 2);
      ctx.fill();
    }
    if (o.hover && Math.abs(o.hover.x - cx) < cell / 2 && Math.abs(o.hover.y - cy) < cell / 2) {
      let acc = 0;
      const g = v.groups.find((gg) => (acc += gg.n) > k);
      if (g) tip = { x: cx, y: cy - cell / 2, title: g.label, lines: [`${g.n} ${v.unit} su 100`] };
    }
  }
  // legenda
  const lx = tall ? B.x : gx + side + s * 1.5;
  let ly = tall ? gy + side + s * 1.6 : gy + s * 0.8;
  const tl = easeOut(seg(o.t, 0.5, 0.85));
  ctx.globalAlpha = tl;
  for (const g of v.groups) {
    ctx.fillStyle = g.c < 0 ? th.muted : th.series[g.c];
    ctx.beginPath();
    ctx.arc(lx + s * 0.5, ly, s * 0.45, 0, Math.PI * 2);
    ctx.fill();
    font(ctx, "s", s * 1.2, 700);
    ctx.fillStyle = th.ink;
    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    const num = String(g.n);
    ctx.fillText(num, lx + s * 1.4, ly);
    const nw = ctx.measureText(num).width;
    font(ctx, "s", s * 0.9, 500);
    ctx.fillStyle = th.ink2;
    const maxW = (tall ? B.w : B.x + B.w - lx) - nw - s * 2.2;
    const lines = wrap(ctx, g.label, maxW);
    lines.forEach((ln, i) => ctx.fillText(ln, lx + s * 1.4 + nw + s * 0.5, ly + i * s * 1.15));
    ly += Math.max(1, lines.length) * s * 1.15 + s * 0.75;
  }
  ctx.globalAlpha = 1;
  return tip;
}

// ---------------------------------------------------------------- piramide
function drawPyramid(ctx: CanvasRenderingContext2D, B: Box, v: PyramidViz, o: Opts): Tip | null {
  const { th, s } = o;
  const n = v.ages.length;
  const head = s * 1.8;
  font(ctx, "m", s * 0.75);
  const mid = Math.max(...v.ages.map((a) => ctx.measureText(a).width)) + s * 1.2;
  const half = (B.w - mid) / 2;
  const maxV = Math.max(...v.left, ...v.right, ...(v.cmpLeft ?? []), ...(v.cmpRight ?? []));
  const rowH = (B.h - head) / n;
  const bh = Math.max(1, rowH - Math.max(2, s * 0.12));
  const cxL = B.x + half, cxR = B.x + half + mid;
  let tip: Tip | null = null;
  // legenda
  const items = [
    { label: v.leftLabel, color: th.series[1] },
    { label: v.rightLabel, color: th.series[0] },
  ];
  if (v.cmpLeft) items.push({ label: v.cmpLabel ?? "confronto", color: th.ink, line: true } as never);
  legend(ctx, o, B.x, B.y + s * 0.6, items);
  for (let k = 0; k < n; k++) {
    const y = B.y + head + (n - 1 - k) * rowH;
    const a = (k / n) * 0.5;
    const p = easeOut(seg(o.t, a, a + 0.4));
    ctx.fillStyle = th.series[1];
    bar(ctx, cxL, y, cxL - (half * v.left[k] * p) / maxV, bh, Math.max(2, s * 0.2));
    ctx.fillStyle = th.series[0];
    bar(ctx, cxR, y, cxR + (half * v.right[k] * p) / maxV, bh, Math.max(2, s * 0.2));
    if (k % Math.max(1, Math.round(n / 10)) === 0 || n <= 12) {
      font(ctx, "m", s * 0.72);
      ctx.fillStyle = th.ink2;
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(v.ages[k], B.x + half + mid / 2, y + bh / 2);
    }
    if (o.hover && o.hover.y >= y && o.hover.y < y + rowH && o.hover.x >= B.x && o.hover.x <= B.x + B.w) {
      const lines = [`${v.leftLabel}: ${fmtNum(v.left[k], v.fmt)}`, `${v.rightLabel}: ${fmtNum(v.right[k], v.fmt)}`];
      if (v.cmpLeft && v.cmpRight) lines.push(`${v.cmpLabel}: ${fmtNum(v.cmpLeft[k], v.fmt)} / ${fmtNum(v.cmpRight[k], v.fmt)}`);
      tip = { x: B.x + B.w / 2, y, title: `Età ${v.ages[k]}`, lines };
    }
  }
  const tc = easeOut(seg(o.t, 0.6, 0.9));
  if (v.cmpLeft && v.cmpRight && tc > 0) {
    ctx.save();
    ctx.globalAlpha = tc;
    ctx.strokeStyle = th.ink;
    ctx.lineWidth = Math.max(1.5, s * 0.12);
    for (const [arr, sign, cx] of [[v.cmpLeft, -1, cxL], [v.cmpRight, 1, cxR]] as const) {
      ctx.beginPath();
      for (let k = 0; k < n; k++) {
        const y = B.y + head + (n - 1 - k) * rowH;
        const xx = cx + (sign * half * arr[k]) / maxV;
        if (k === 0) ctx.moveTo(xx, y + rowH); else ctx.lineTo(xx, y + rowH);
        ctx.lineTo(xx, y);
      }
      ctx.stroke();
    }
    ctx.restore();
  }
  return tip;
}

// ---------------------------------------------------------------- dumbbell
function drawDumbbell(ctx: CanvasRenderingContext2D, B: Box, v: DumbbellViz, o: Opts): Tip | null {
  const { th } = o;
  const s = Math.min(o.s, (B.h / (v.items.length + 3)) * 0.75);
  const n = v.items.length;
  const head = legend(ctx, { ...o, s }, B.x, B.y + s * 0.6, [
    { label: v.aLabel, color: th.series[1] },
    { label: v.bLabel, color: th.series[0] },
  ]) + s * 0.4;
  font(ctx, "s", s * 0.9, 500);
  const labW = Math.min(B.w * 0.36, Math.max(...v.items.map((i) => ctx.measureText(i.label).width)) + s * 0.8);
  const all = v.items.flatMap((i) => [i.a, i.b]);
  const ticks = niceTicks(Math.min(...all), Math.max(...all), 4);
  const lo = ticks[0], hi = ticks[ticks.length - 1];
  const valW = s * 4.2;
  const pb: Box = { x: B.x + labW, y: B.y + head, w: B.w - labW - valW, h: B.h - head - s * 1.8 };
  const X = (val: number) => pb.x + ((val - lo) / (hi - lo)) * pb.w;
  const rowH = pb.h / n;
  font(ctx, "m", s * 0.75);
  ctx.fillStyle = th.ink2;
  ctx.textAlign = "center";
  ctx.textBaseline = "top";
  const d = tickDecimals(ticks);
  for (const tk of ticks) {
    ctx.fillStyle = th.grid;
    ctx.fillRect(Math.round(X(tk)), pb.y, 1, pb.h);
    ctx.fillStyle = th.ink2;
    ctx.fillText(fmtNum(tk, { ...v.fmt, d, sign: false, u: "" }), X(tk), pb.y + pb.h + s * 0.5);
  }
  let tip: Tip | null = null;
  v.items.forEach((it, k) => {
    const cy = pb.y + rowH * k + rowH / 2;
    const a = (k / n) * 0.4;
    const p = easeInOut(seg(o.t, 0.1 + a, 0.55 + a));
    const r = Math.max(4, Math.min(rowH * 0.28, s * 0.45));
    font(ctx, "s", s * 0.9, 500);
    ctx.fillStyle = th.ink;
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    ctx.fillText(it.label, pb.x - s * 0.6, cy);
    const bx = lerp(it.a, it.b, p);
    ctx.strokeStyle = th.axis;
    ctx.lineWidth = Math.max(2, r * 0.6);
    ctx.lineCap = "round";
    ctx.beginPath();
    ctx.moveTo(X(it.a), cy);
    ctx.lineTo(X(bx), cy);
    ctx.stroke();
    dot(ctx, X(it.a), cy, r, th.series[1], th.surface, 2);
    if (o.t > 0.1) dot(ctx, X(bx), cy, r, th.series[0], th.surface, 2);
    if (p > 0.95) {
      font(ctx, "s", s * 0.85, 700);
      ctx.fillStyle = th.ink;
      ctx.textAlign = "left";
      const right = Math.max(X(it.a), X(it.b));
      ctx.fillText(fmtNum(it.b - it.a, { ...v.fmt, sign: true, u: v.fmt.u?.trim() === "%" ? " p." : v.fmt.u }), right + r + s * 0.5, cy);
    }
    if (o.hover && o.hover.y >= cy - rowH / 2 && o.hover.y < cy + rowH / 2 && o.hover.x >= B.x && o.hover.x <= B.x + B.w) {
      tip = { x: X(it.b), y: cy - r, title: it.label, lines: [`${v.aLabel}: ${fmtNum(it.a, v.fmt)}`, `${v.bLabel}: ${fmtNum(it.b, v.fmt)}`] };
    }
  });
  return tip;
}

// ----------------------------------------------------------------- scatter
function drawScatter(ctx: CanvasRenderingContext2D, B: Box, v: ScatterViz, o: Opts): Tip | null {
  const { th, s } = o;
  const xt = niceTicks(Math.min(...v.points.map((p) => p.x)), Math.max(...v.points.map((p) => p.x)), 4);
  const yt = niceTicks(Math.min(...v.points.map((p) => p.y)), Math.max(...v.points.map((p) => p.y)), 4);
  const padL = measureTicks(ctx, o, yt, v.yFmt) + s * 0.9;
  const b: Box = { x: B.x + padL, y: B.y + s * 1.6, w: B.w - padL - s, h: B.h - s * 4.4 };
  const X = (x: number) => b.x + ((x - xt[0]) / (xt[xt.length - 1] - xt[0])) * b.w;
  const Y = (y: number) => b.y + b.h - ((y - yt[0]) / (yt[yt.length - 1] - yt[0])) * b.h;
  yAxis(ctx, o, b, yt, Y, v.yFmt);
  font(ctx, "m", s * 0.78);
  ctx.textAlign = "center";
  ctx.textBaseline = "top";
  const dx = tickDecimals(xt);
  for (const tk of xt) {
    ctx.fillStyle = th.grid;
    ctx.fillRect(Math.round(X(tk)), b.y, 1, b.h);
    ctx.fillStyle = th.ink2;
    ctx.fillText(fmtNum(tk, { ...v.xFmt, d: dx, u: "" }), X(tk), b.y + b.h + s * 0.5);
  }
  font(ctx, "s", s * 0.8, 500);
  ctx.fillStyle = th.ink2;
  ctx.textAlign = "right";
  ctx.fillText(v.xLabel, b.x + b.w, b.y + b.h + s * 1.8);
  ctx.textAlign = "left";
  ctx.textBaseline = "bottom";
  ctx.fillText(v.yLabel, B.x, b.y - s * 0.5);
  if (v.fit) {
    const tf = easeOut(seg(o.t, 0.6, 0.9));
    if (tf > 0) {
      const x0 = xt[0], x1 = xt[0] + (xt[xt.length - 1] - xt[0]) * tf;
      ctx.save();
      ctx.beginPath();
      ctx.rect(b.x, b.y, b.w, b.h);
      ctx.clip();
      ctx.strokeStyle = th.ink2;
      ctx.lineWidth = Math.max(1.5, s * 0.1);
      ctx.beginPath();
      ctx.moveTo(X(x0), Y(v.fit.intercept + v.fit.slope * x0));
      ctx.lineTo(X(x1), Y(v.fit.intercept + v.fit.slope * x1));
      ctx.stroke();
      ctx.restore();
    }
  }
  const r = Math.max(4, s * 0.42);
  let tip: Tip | null = null;
  let best = Infinity;
  const order = v.points.map((p, i) => ({ p, i })).sort((a, c) => a.p.x - c.p.x);
  order.forEach(({ p }, k) => {
    const a = (k / v.points.length) * 0.5;
    const e = easeOut(seg(o.t, a, a + 0.25));
    if (e <= 0) return;
    const px = X(p.x), py = Y(p.y);
    dot(ctx, px, lerp(b.y + b.h, py, e), r, p.hl ? th.series[0] : withAlpha(th.series[1], 0.85), th.surface, 2);
    if (o.hover) {
      const dd = Math.hypot(o.hover.x - px, o.hover.y - py);
      if (dd < Math.max(18, r * 2.5) && dd < best) {
        best = dd;
        tip = { x: px, y: py - r, title: p.label, lines: [`${v.xLabel}: ${fmtNum(p.x, v.xFmt)}`, `${v.yLabel}: ${fmtNum(p.y, v.yFmt)}`] };
      }
    }
  });
  const tl = easeOut(seg(o.t, 0.7, 0.95));
  if (tl > 0) {
    ctx.globalAlpha = tl;
    font(ctx, "s", s * 0.8, 600);
    ctx.fillStyle = th.ink;
    ctx.textBaseline = "bottom";
    for (const p of v.points.filter((q) => q.hl)) {
      const px = X(p.x), py = Y(p.y);
      ctx.textAlign = px > b.x + b.w * 0.75 ? "right" : "left";
      ctx.fillText(p.label, px + (ctx.textAlign === "left" ? r + 3 : -r - 3), py - r * 0.4);
    }
    ctx.globalAlpha = 1;
  }
  return tip;
}

// ------------------------------------------------------------------ Lorenz
function drawLorenz(ctx: CanvasRenderingContext2D, B: Box, v: LorenzViz, o: Opts): Tip | null {
  const { th, s } = o;
  const side = Math.min(B.w - s * 3, B.h - s * 3);
  const b: Box = { x: B.x + (B.w - side) / 2 + s, y: B.y + s * 0.5, w: side, h: side };
  const X = (x: number) => b.x + x * b.w;
  const Y = (y: number) => b.y + b.h - y * b.h;
  ctx.strokeStyle = th.grid;
  ctx.lineWidth = 1;
  for (let k = 0; k <= 4; k++) {
    ctx.beginPath();
    ctx.moveTo(X(k / 4), b.y);
    ctx.lineTo(X(k / 4), b.y + b.h);
    ctx.moveTo(b.x, Y(k / 4));
    ctx.lineTo(b.x + b.w, Y(k / 4));
    ctx.stroke();
  }
  ctx.strokeStyle = th.axis;
  ctx.lineWidth = Math.max(1.5, s * 0.1);
  ctx.beginPath();
  ctx.moveTo(X(0), Y(0));
  ctx.lineTo(X(1), Y(1));
  ctx.stroke();
  const p = easeInOut(seg(o.t, 0.05, 0.7));
  const pts = v.pts.filter((q) => q[0] <= p + 1e-9);
  const ta = easeOut(seg(o.t, 0.6, 0.85));
  if (ta > 0) {
    ctx.fillStyle = withAlpha(th.series[0], 0.14 * ta);
    ctx.beginPath();
    v.pts.forEach(([x, y], k) => (k ? ctx.lineTo(X(x), Y(y)) : ctx.moveTo(X(x), Y(y))));
    ctx.lineTo(X(0), Y(0));
    ctx.closePath();
    ctx.fill();
  }
  ctx.strokeStyle = th.series[0];
  ctx.lineWidth = Math.max(2, s * 0.17);
  ctx.lineJoin = "round";
  ctx.beginPath();
  pts.forEach(([x, y], k) => (k ? ctx.lineTo(X(x), Y(y)) : ctx.moveTo(X(x), Y(y))));
  ctx.stroke();
  font(ctx, "m", s * 0.75);
  ctx.fillStyle = th.ink2;
  ctx.textAlign = "center";
  ctx.textBaseline = "top";
  for (const k of [0, 50, 100]) ctx.fillText(`${k}%`, X(k / 100), b.y + b.h + s * 0.4);
  ctx.textAlign = "right";
  ctx.textBaseline = "middle";
  for (const k of [50, 100]) ctx.fillText(`${k}%`, b.x - s * 0.3, Y(k / 100));
  font(ctx, "s", s * 0.78, 500);
  ctx.save();
  ctx.translate(X(0.5) - s * 0.6, Y(0.5) - s * 0.6);
  ctx.rotate(-Math.PI / 4);
  ctx.textAlign = "center";
  ctx.textBaseline = "bottom";
  ctx.fillText("uguaglianza perfetta", 0, 0);
  ctx.restore();
  ctx.textAlign = "left";
  ctx.textBaseline = "top";
  ctx.fillText(v.yLabel, b.x + s * 0.3, b.y + s * 0.2);
  ctx.textAlign = "right";
  ctx.textBaseline = "bottom";
  ctx.fillText(v.xLabel, b.x + b.w, b.y + b.h - s * 0.3);
  if (ta > 0) {
    ctx.globalAlpha = ta;
    font(ctx, "d", s * 1.6, 600);
    ctx.fillStyle = th.ink;
    ctx.textAlign = "left";
    ctx.textBaseline = "alphabetic";
    ctx.fillText(`Gini ${fmtNum(v.gini, { d: 3 })}`, X(0.52), Y(0.2));
    ctx.globalAlpha = 1;
  }
  if (o.hover && o.hover.x >= b.x && o.hover.x <= b.x + b.w) {
    const hx = (o.hover.x - b.x) / b.w;
    let near = v.pts[0];
    for (const q of v.pts) if (Math.abs(q[0] - hx) < Math.abs(near[0] - hx)) near = q;
    dot(ctx, X(near[0]), Y(near[1]), Math.max(4, s * 0.3), th.series[0], th.surface, 2);
    return { x: X(near[0]), y: Y(near[1]), title: `Il ${fmtNum(near[0] * 100, { d: 0 })}% con meno`, lines: [`ha il ${fmtNum(near[1] * 100, { d: 1 })}% del totale`] };
  }
  return null;
}

// ---------------------------------------------------------------- dispatch
export function drawViz(ctx: CanvasRenderingContext2D, b: Box, v: Viz, o: Opts): Tip | null {
  ctx.save();
  let tip: Tip | null = null;
  switch (v.type) {
    case "line": tip = drawLine(ctx, b, v, o); break;
    case "bars": tip = drawBars(ctx, b, v, o); break;
    case "map": tip = drawMap(ctx, b, v, o); break;
    case "race": tip = drawRace(ctx, b, v, o); break;
    case "waffle": tip = drawWaffle(ctx, b, v, o); break;
    case "pyramid": tip = drawPyramid(ctx, b, v, o); break;
    case "dumbbell": tip = drawDumbbell(ctx, b, v, o); break;
    case "scatter": tip = drawScatter(ctx, b, v, o); break;
    case "lorenz": tip = drawLorenz(ctx, b, v, o); break;
  }
  ctx.restore();
  return tip;
}
