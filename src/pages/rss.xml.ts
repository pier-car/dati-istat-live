/** Feed RSS: un elemento per edizione, per seguire Istante da un lettore di feed. */
import type { APIRoute } from "astro";
import { archive, day } from "../lib/data";
import { fmtDate, fmtNum } from "../lib/format";

const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

export const GET: APIRoute = ({ site }) => {
  const base = new URL(import.meta.env.BASE_URL, site ?? "http://localhost:4321");
  const items = archive().slice(0, 30).map((d) => {
    const pkg = day(d.date);
    const lines = pkg ? pkg.themes.map((t) => `${t.title}: ${fmtNum(t.cards[0].value, t.cards[0].valueFmt)} — ${t.cards[0].title}`) : [d.headline];
    const link = new URL(`archivio/${d.date}/`, base).href;
    return `    <item>\n      <title>${esc(`Oggi in Italia in 3 numeri — ${fmtDate(d.date)}`)}</title>\n      <link>${link}</link>\n      <guid isPermaLink="true">${link}</guid>\n`
      + `      <pubDate>${new Date(`${d.date}T07:00:00+01:00`).toUTCString()}</pubDate>\n      <description>${esc(lines.join("\n"))}</description>\n    </item>`;
  });
  const body = `<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n  <channel>\n`
    + `    <title>Istante — l'Italia nei dati ISTAT</title>\n    <link>${base.href}</link>\n`
    + `    <atom:link href="${new URL("rss.xml", base).href}" rel="self" type="application/rss+xml" />\n`
    + `    <description>Ogni mattina tre numeri sull'Italia dai dati ISTAT più recenti, con grafici e fonte.</description>\n    <language>it-it</language>\n`
    + items.join("\n") + "\n  </channel>\n</rss>\n";
  return new Response(body, { headers: { "Content-Type": "application/rss+xml; charset=utf-8" } });
};
