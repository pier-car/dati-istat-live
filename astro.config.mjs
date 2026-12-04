// @ts-check
import { defineConfig } from "astro/config";

// URL pubblico: SITE_URL esplicito, altrimenti quello fornito da Vercel; in locale localhost.
const vercel = process.env.VERCEL_PROJECT_PRODUCTION_URL || process.env.VERCEL_URL;
const site = process.env.SITE_URL || (vercel ? `https://${vercel}` : "http://localhost:4321");
const base = process.env.BASE_PATH || "/";

export default defineConfig({
  site,
  base,
  trailingSlash: "always",
  build: { inlineStylesheets: "auto" },
  devToolbar: { enabled: false },
});
