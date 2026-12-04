import type { APIRoute } from "astro";

export const GET: APIRoute = ({ site }) => {
  const sm = site ? new URL("sitemap.xml", new URL(import.meta.env.BASE_URL, site)).href : null;
  return new Response(`User-agent: *\nDisallow: /render/\n${sm ? `Sitemap: ${sm}\n` : ""}`, { headers: { "Content-Type": "text/plain; charset=utf-8" } });
};
