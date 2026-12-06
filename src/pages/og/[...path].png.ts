/**
 * Anteprime social 1200×630 generate a build time: un'immagine per l'edizione
 * del giorno, per ogni tema e per ogni regione, con i numeri del giorno.
 */
import type { APIRoute, GetStaticPaths } from "astro";
import { allThemes, latest } from "../../lib/data";
import { fmtDate, fmtNum } from "../../lib/format";
import { pngResponse, renderPng } from "../../lib/og";
import { REGION_LIST, indicatorsFor, regionalBlocks, theRegion } from "../../lib/regions";
import { themeFor } from "../../scripts/runtime";
import { drawOG, drawSummaryOG, OG, SITE_HOST } from "../../viz/scene";

type Props = { kind: "default" | "oggi" | "regioni" } | { kind: "tema"; id: string } | { kind: "regione"; slug: string };

export const getStaticPaths = (() => [
  { params: { path: "default" }, props: { kind: "default" } },
  { params: { path: "oggi" }, props: { kind: "oggi" } },
  { params: { path: "regioni" }, props: { kind: "regioni" } },
  ...allThemes().map((t) => ({ params: { path: `temi/${t.id}` }, props: { kind: "tema", id: t.id } })),
  ...REGION_LIST.map((r) => ({ params: { path: `regioni/${r.slug}` }, props: { kind: "regione", slug: r.slug } })),
]) satisfies GetStaticPaths;

const site = SITE_HOST ?? "Istante";

export const GET: APIRoute = ({ props }) => {
  const p = props as Props;
  const pkg = latest();
  const date = pkg?.date ?? new Date().toISOString().slice(0, 10);
  const th = themeFor(0, "dark");
  const col = (c: number) => themeFor(c, "dark").series[0];
  const foot = `Fonte: ISTAT · elaborazione Istante, non affiliato a ISTAT · ${site}`;
  const png = renderPng(OG.W, OG.H, (ctx) => {
    if (p.kind === "tema") {
      const t = allThemes().find((x) => x.id === p.id)!;
      drawOG(ctx, t.cards[0], themeFor(t.color, "dark"), date);
    } else if (p.kind === "oggi" && pkg) {
      drawSummaryOG(ctx, th, {
        kicker: fmtDate(date), title: "Oggi in Italia in 3 numeri", foot,
        items: pkg.themes.map((t) => ({ kicker: t.title, value: fmtNum(t.cards[0].value, t.cards[0].valueFmt), label: t.cards[0].title, color: col(t.color) })),
      });
    } else if (p.kind === "regione") {
      const r = REGION_LIST.find((x) => x.slug === p.slug)!;
      const items = indicatorsFor(r.id);
      drawSummaryOG(ctx, th, {
        kicker: "La tua regione", title: `${theRegion(r)} in ${items.length} numeri`, foot, region: r.id,
        // un indicatore per area (lavoro, economia, popolazione, benessere, società, ambiente), poi gli altri
        items: [...items.filter((i, k) => items.findIndex((x) => x.category === i.category) === k), ...items].filter((i, k, a) => a.indexOf(i) === k).slice(0, 3).map((i) => ({
          kicker: i.themeTitle, value: fmtNum(i.value, i.fmt), color: col(i.color),
          label: i.comparable && i.italia !== null ? `${i.label} · Italia ${fmtNum(i.italia, i.fmt)}` : i.label,
        })),
      });
    } else {
      const nThemes = allThemes().length;
      drawSummaryOG(ctx, th, {
        kicker: p.kind === "regioni" ? "La tua regione" : "Dati ISTAT, ogni giorno",
        title: p.kind === "regioni" ? "Com'è messa la tua regione?" : "L'Italia nei dati ISTAT, ogni giorno",
        foot, map: true,
        items: [
          { kicker: "Temi", value: String(nThemes), label: "lavoro, economia, popolazione, benessere, società, ambiente", color: col(1) },
          { kicker: "Regioni", value: "20", label: `${regionalBlocks().length} indicatori confrontati con l'Italia`, color: col(2) },
          { kicker: "Ogni mattina", value: "3", label: "numeri del giorno, con grafici e story", color: col(0) },
        ],
      });
    }
  });
  return pngResponse(png);
};
