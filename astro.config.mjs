// @ts-check
import { defineConfig } from "astro/config";

// SITE e BASE arrivano dal workflow di GitHub Pages (actions/configure-pages);
// in locale il sito gira alla radice.
const site = process.env.SITE_URL || "http://localhost:4321";
const base = process.env.BASE_PATH || "/";

export default defineConfig({
  site,
  base,
  trailingSlash: "always",
  build: { inlineStylesheets: "auto" },
  devToolbar: { enabled: false },
});
