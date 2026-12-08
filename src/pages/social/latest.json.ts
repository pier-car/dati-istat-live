/**
 * Manifest del post Instagram del giorno, letto dal workflow di pubblicazione:
 * data dell'edizione, immagini (percorsi relativi al sito) e didascalia.
 */
import type { APIRoute } from "astro";
import { latest } from "../../lib/data";
import { caption, slides } from "../../lib/social";
import { SITE_HOST } from "../../viz/scene";

export const GET: APIRoute = () => {
  const pkg = latest();
  const body = pkg
    ? { date: pkg.date, images: slides(pkg).map((s) => `/social/${pkg.date}/${s}.jpg`), caption: caption(pkg, SITE_HOST) }
    : { date: null, images: [], caption: "" };
  return new Response(JSON.stringify(body, null, 1), { headers: { "Content-Type": "application/json" } });
};
