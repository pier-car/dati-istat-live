/** Icone dell'app (PWA e schermata Home), dal marchio a tre barre. */
import type { APIRoute, GetStaticPaths } from "astro";
import { pngResponse, renderPng } from "../lib/og";
import { themeFor } from "../scripts/runtime";
import { drawIcon } from "../viz/scene";

export const getStaticPaths = (() => ["180", "192", "512"].map((size) => ({ params: { size } }))) satisfies GetStaticPaths;

export const GET: APIRoute = ({ params }) => {
  const n = Number(params.size);
  return pngResponse(renderPng(n, n, (ctx) => drawIcon(ctx, themeFor(0, "dark"), n)));
};
