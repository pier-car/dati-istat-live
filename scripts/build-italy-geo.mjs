// Genera src/viz/italy-geo.ts dai tracciati SVG di @svg-maps/italy (CC BY 4.0):
// semplifica i numeri a 1 decimale e calcola i centroidi per etichette e animazioni.
import fs from "node:fs";
import italy from "@svg-maps/italy";

const IT = {
  abruzzo: "Abruzzo", "aosta-valley": "Valle d'Aosta", apulia: "Puglia", basilicata: "Basilicata",
  calabria: "Calabria", campania: "Campania", "emilia-romagna": "Emilia-Romagna",
  "friuli-venezia-giulia": "Friuli-Venezia Giulia", lazio: "Lazio", liguria: "Liguria",
  lombardy: "Lombardia", marche: "Marche", molise: "Molise", piedmont: "Piemonte",
  sardinia: "Sardegna", sicily: "Sicilia", "trentino-south-tyrol": "Trentino-Alto Adige",
  tuscany: "Toscana", umbria: "Umbria", veneto: "Veneto",
};

function parse(d) {
  const tokens = d.match(/[mzMZ]|-?\d*\.?\d+(?:e-?\d+)?/g);
  const rings = [];
  let cur = null, x = 0, y = 0, sx = 0, sy = 0, i = 0, first = false;
  while (i < tokens.length) {
    const t = tokens[i];
    if (t === "m" || t === "M") { cur = []; rings.push(cur); first = true; i++; continue; }
    if (t === "z" || t === "Z") { x = sx; y = sy; i++; continue; }
    const a = +tokens[i], b = +tokens[i + 1]; i += 2;
    if (first) { x += a; y += b; sx = x; sy = y; first = false; } else { x += a; y += b; }
    cur.push([x, y]);
  }
  return rings;
}

const out = italy.locations.map((l) => {
  const rings = parse(l.path);
  let best = null, bestA = 0;
  for (const r of rings) {
    let a = 0, cx = 0, cy = 0;
    for (let k = 0; k < r.length; k++) {
      const [x0, y0] = r[k], [x1, y1] = r[(k + 1) % r.length];
      const c = x0 * y1 - x1 * y0; a += c; cx += (x0 + x1) * c; cy += (y0 + y1) * c;
    }
    a /= 2;
    if (Math.abs(a) > bestA) { bestA = Math.abs(a); best = [cx / (6 * a), cy / (6 * a)]; }
  }
  const d = rings.map((r) => "M" + r.map(([x, y]) => `${x.toFixed(1)} ${y.toFixed(1)}`).join("L") + "Z").join("");
  return { id: l.id, name: IT[l.id], d, cx: +best[0].toFixed(1), cy: +best[1].toFixed(1) };
});
fs.writeFileSync(
  "src/viz/italy-geo.ts",
  "// Generato da scripts/build-italy-geo.mjs — confini regionali da @svg-maps/italy (CC BY 4.0, VictorCazanave/svg-maps).\n" +
  `export const VIEWBOX = ${JSON.stringify(italy.viewBox.split(" ").map(Number))};\n` +
  `export const REGIONS: { id: string; name: string; d: string; cx: number; cy: number }[] = ${JSON.stringify(out)};\n`
);
console.log(out.map((o) => `${o.name} ${o.cx},${o.cy}`).join("\n"), fs.statSync("src/viz/italy-geo.ts").size);
