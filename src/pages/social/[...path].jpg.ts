/**
 * Immagini del post Instagram del giorno (JPEG 1080×1350), in una cartella con la
 * data: /social/AAAA-MM-GG/1-copertina.jpg … così Instagram non legge mai una copia vecchia.
 */
import type { APIRoute, GetStaticPaths } from "astro";
import { allThemes, latest } from "../../lib/data";
import { fmtNum, fmtPeriod } from "../../lib/format";
import { renderJpeg } from "../../lib/og";
import { leadCard, regionRows, slides, weekday } from "../../lib/social";
import { themeFor } from "../../scripts/runtime";
import { drawPost, drawPostCover, drawPostEnd, drawPostRegions, POST, type PostTeaser } from "../../viz/scene";

export const getStaticPaths = (() => {
  const pkg = latest();
  if (!pkg) return [];
  return slides(pkg).map((s) => ({ params: { path: `${pkg.date}/${s}` }, props: { slide: s } }));
}) satisfies GetStaticPaths;

export const GET: APIRoute = ({ props }) => {
  const pkg = latest()!;
  const s = (props as { slide: string }).slide;
  const th = themeFor(0, "dark");
  const col = (c: number) => themeFor(c, "dark").series[0];
  const n = pkg.themes.length;
  const all = slides(pkg);
  const jpg = renderJpeg(POST.W, POST.H, (ctx) => {
    if (s === "1-copertina") {
      const c = leadCard(pkg), t0 = pkg.themes[0];
      const teasers: PostTeaser[] = pkg.themes.slice(1).map((t, i) => ({ label: t.title, slide: i + 3, color: col(t.color) }));
      const ri = all.findIndex((x) => x.endsWith("-regioni"));
      if (ri >= 0) teasers.push({ label: "La tua regione", slide: ri + 1, color: null });
      drawPostCover(ctx, th, pkg.date, weekday(pkg.date), {
        kicker: `${t0.title} · ${c.perspectiveLabel} · dati ${fmtPeriod(c.period)}`,
        value: fmtNum(c.value, c.valueFmt), note: c.valueNote ?? null, title: c.title, color: col(t0.color),
      }, teasers);
    } else if (s.endsWith("-regioni")) {
      const rows = regionRows(pkg).map((r) => ({ ...r, color: col(r.color) }));
      drawPostRegions(ctx, th, pkg.date, rows);
    } else if (s.endsWith("-fine")) {
      drawPostEnd(ctx, th, pkg.date, allThemes().length);
    } else {
      const i = Number(s.split("-")[0]) - 2;
      const t = pkg.themes[i];
      drawPost(ctx, t.cards[0], themeFor(t.color, "dark"), pkg.date, `${i + 1}/${n}`);
    }
  });
  return new Response(jpg as BodyInit, { headers: { "Content-Type": "image/jpeg" } });
};
