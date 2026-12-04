/** Animazione delle card: grafico su canvas, conteggio del numero chiave, tooltip, story. */
import { fmtNum, fmtPeriod } from "../lib/format";
import type { Card } from "../lib/types";
import { drawViz, easeOut, type Tip } from "../viz/charts";
import { drawStory, STORY } from "../viz/scene";
import { fitCanvas, loadFonts, reducedMotion, themeFor } from "./runtime";
import { downloadStory, shareStory, type StoryRef } from "./story";
import { shareLink } from "./share";

const DURATION = 2400;

function setupCard(el: HTMLElement) {
  const raw = el.querySelector<HTMLScriptElement>("[data-card-json]")?.textContent;
  if (!raw) return;
  const ref = JSON.parse(raw) as StoryRef;
  const card: Card = ref.card;
  const canvas = el.querySelector<HTMLCanvasElement>(".viz canvas")!;
  const tipEl = el.querySelector<HTMLElement>(".tip")!;
  const numEl = el.querySelector<HTMLElement>("[data-num]")!;
  let t = reducedMotion() ? 1 : 0;
  let hover: { x: number; y: number } | null = null;
  let started = false;

  const render = () => {
    const { ctx, w, h } = fitCanvas(canvas);
    const th = themeFor(ref.color);
    ctx.clearRect(0, 0, w, h);
    const tip: Tip | null = drawViz(ctx, { x: 0, y: 0, w, h }, card.viz, { th: { ...th, bg: th.surface }, t, s: w < 380 ? 12.5 : 13.5, hover });
    if (tip && hover) {
      tipEl.hidden = false;
      const b = document.createElement("b");
      b.textContent = tip.title;
      tipEl.replaceChildren(b, ...tip.lines.flatMap((l, i) => (i ? [document.createElement("br"), l] : [l])));
      const x = Math.max(70, Math.min(w - 70, tip.x));
      tipEl.style.left = `${x}px`;
      tipEl.style.top = `${Math.max(40, tip.y)}px`;
    } else tipEl.hidden = true;
  };

  const animate = () => {
    if (started) return;
    started = true;
    if (reducedMotion()) { t = 1; render(); return; }
    const t0 = performance.now();
    const step = (now: number) => {
      t = Math.min(1, (now - t0) / DURATION);
      numEl.textContent = fmtNum(card.value * easeOut(Math.min(1, t * 1.4)), card.valueFmt);
      render();
      if (t < 1) requestAnimationFrame(step);
      else numEl.textContent = fmtNum(card.value, card.valueFmt);
    };
    requestAnimationFrame(step);
  };

  new IntersectionObserver((entries, obs) => {
    if (entries.some((e) => e.isIntersecting)) { animate(); obs.disconnect(); }
  }, { threshold: 0.35 }).observe(canvas);
  new ResizeObserver(() => render()).observe(canvas);
  window.addEventListener("themechange", () => { render(); thumb(); });
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => render());

  const move = (e: PointerEvent) => {
    if (t < 1) return;
    const r = canvas.getBoundingClientRect();
    hover = { x: e.clientX - r.left, y: e.clientY - r.top };
    render();
  };
  canvas.addEventListener("pointermove", move);
  canvas.addEventListener("pointerdown", move);
  canvas.addEventListener("pointerleave", () => { hover = null; render(); });

  // anteprima della story sul pulsante (fotogramma finale)
  const thumbCanvas = el.querySelector<HTMLCanvasElement>("[data-thumb]");
  const thumb = () => {
    if (!thumbCanvas) return;
    const big = document.createElement("canvas");
    big.width = STORY.W;
    big.height = STORY.H;
    drawStory(big.getContext("2d")!, card, STORY.FINAL, themeFor(ref.color, "dark"), ref.date);
    const c = thumbCanvas.getContext("2d")!;
    c.drawImage(big, 0, 0, thumbCanvas.width, thumbCanvas.height);
  };
  new IntersectionObserver((entries, obs) => {
    if (entries.some((e) => e.isIntersecting)) { thumb(); obs.disconnect(); }
  }, { rootMargin: "200px" }).observe(el);

  el.querySelector<HTMLButtonElement>("[data-story-download]")?.addEventListener("click", (e) => downloadStory(ref, e.currentTarget as HTMLButtonElement));
  el.querySelector<HTMLButtonElement>("[data-story-share]")?.addEventListener("click", (e) => shareStory(ref, e.currentTarget as HTMLButtonElement));
  el.querySelector<HTMLButtonElement>("[data-csv]")?.addEventListener("click", () => {
    const q = (v: string | number) => (/[";\n]/.test(String(v)) ? `"${String(v).replace(/"/g, '""')}"` : String(v));
    const { head, rows } = ref.card.table;
    // separatore ";" e virgola decimale: si apre bene in Excel con impostazioni italiane
    const csv = [head, ...rows].map((r) => r.map(q).join(";")).join("\r\n")
      + `\r\n\r\nFonte: ISTAT, ${ref.card.source.name} (dataflow ${ref.card.source.dataflow}); elaborazione Istante\r\n`;
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob(["\ufeff" + csv], { type: "text/csv;charset=utf-8" }));
    a.download = `istante-${ref.card.id}-${ref.card.period}.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  });
  const link = el.querySelector<HTMLButtonElement>("[data-card-link]");
  link?.addEventListener("click", () => {
    const url = new URL(link.dataset.url ?? "", location.origin).href;
    const text = `${ref.card.title} — ${fmtNum(ref.card.value, ref.card.valueFmt)} (dati ISTAT, ${fmtPeriod(ref.card.period)})`;
    shareLink(ref.card.title, text, url, link.querySelector("[data-label]"));
  });
  render();
}

loadFonts().then(() => document.querySelectorAll<HTMLElement>("[data-card]").forEach(setupCard));
