/** Manifest dell'app: si può aggiungere Istante alla schermata Home del telefono. */
import type { APIRoute } from "astro";

export const GET: APIRoute = () => {
  const b = import.meta.env.BASE_URL.replace(/\/?$/, "/");
  const m = {
    name: "Istante — l'Italia nei dati ISTAT",
    short_name: "Istante",
    description: "Ogni mattina tre numeri sull'Italia dai dati ISTAT, con grafici, regioni e story.",
    lang: "it",
    start_url: b,
    scope: b,
    display: "standalone",
    background_color: "#12110f",
    theme_color: "#12110f",
    icons: [
      { src: `${b}icon-192.png`, sizes: "192x192", type: "image/png" },
      { src: `${b}icon-512.png`, sizes: "512x512", type: "image/png" },
      { src: `${b}icon-512.png`, sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
  return new Response(JSON.stringify(m, null, 2), { headers: { "Content-Type": "application/manifest+json" } });
};
