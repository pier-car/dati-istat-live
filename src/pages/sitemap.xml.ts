/** Mappa del sito per i motori di ricerca: pagine generali, temi, regioni, archivio. */
import type { APIRoute } from "astro";
import { allThemes, archive, latest } from "../lib/data";
import { REGION_LIST } from "../lib/regions";

export const GET: APIRoute = ({ site }) => {
  const base = new URL(import.meta.env.BASE_URL, site ?? "http://localhost:4321");
  const today = latest()?.date;
  const pages: [string, string | undefined][] = [
    ["", today], ["temi/", today], ["regioni/", today], ["stories/", today], ["archivio/", today],
    ["metodo/", undefined], ["come-usare-le-story/", undefined],
    ...allThemes().map((t): [string, string | undefined] => [`temi/${t.id}/`, today]),
    ...REGION_LIST.map((r): [string, string | undefined] => [`regioni/${r.slug}/`, today]),
    ...archive().map((d): [string, string | undefined] => [`archivio/${d.date}/`, d.date]),
  ];
  const body = `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n`
    + pages.map(([p, d]) => `  <url><loc>${new URL(p, base).href}</loc>${d ? `<lastmod>${d}</lastmod>` : ""}</url>`).join("\n")
    + "\n</urlset>\n";
  return new Response(body, { headers: { "Content-Type": "application/xml; charset=utf-8" } });
};
