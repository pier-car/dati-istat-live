/**
 * Immagini del post Instagram del giorno (JPEG 1080×1350), in una cartella con la
 * data: /social/AAAA-MM-GG/1-copertina.jpg … così Instagram non legge mai una copia vecchia.
 */
import type { APIRoute, GetStaticPaths } from "astro";
import { allThemes, latest } from "../../lib/data";
import { fmtNum } from "../../lib/format";
import { renderJpeg } from "../../lib/og";
import { slides, weekday } from "../../lib/social";
import { themeFor } from "../../scripts/runtime";
import { drawPost, drawPostCover, drawPostEnd, POST } from "../../viz/scene";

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
  const jpg = renderJpeg(POST.W, POST.H, (ctx) => {
    if (s === "1-copertina") {
      drawPostCover(ctx, th, pkg.date, weekday(pkg.date), pkg.themes.map((t) => ({
        kicker: t.title, value: fmtNum(t.cards[0].value, t.cards[0].valueFmt), label: t.cards[0].title, color: col(t.color),
      })));
    } else if (s === `${n + 2}-fine`) {
      drawPostEnd(ctx, th, pkg.date, allThemes().length);
    } else {
      const i = Number(s.split("-")[0]) - 2;
      const t = pkg.themes[i];
      drawPost(ctx, t.cards[0], themeFor(t.color, "dark"), pkg.date, `${i + 1}/${n}`);
    }
  });
  return new Response(jpg as BodyInit, { headers: { "Content-Type": "image/jpeg" } });
};
