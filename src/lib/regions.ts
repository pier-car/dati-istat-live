/**
 * "La tua regione": per ogni regione, gli indicatori dei temi che hanno una card
 * territoriale (mappa o classifica). Solo valori già calcolati dalla pipeline
 * (campo `regional` delle card): nessun dato aggiunto o stimato qui.
 */
import { allThemes, categoryOf } from "./data";
import { fmtNum, type NumFmt } from "./format";
import type { RegionalBlock } from "./types";
import { REGIONS } from "../viz/italy-geo";

export interface RegionRef { id: string; name: string; slug: string }

export const slugify = (s: string) =>
  s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");

export const REGION_LIST: RegionRef[] = REGIONS.map((r) => ({ id: r.id, name: r.name, slug: slugify(r.name) }))
  .sort((a, b) => a.name.localeCompare(b.name, "it"));

/** "in Campania", "nel Lazio", "nelle Marche"… (stesse eccezioni della pipeline) */
const IN_ART: Record<string, string> = { lazio: "nel Lazio", marche: "nelle Marche" };
export const inRegion = (r: RegionRef) => IN_ART[r.id] ?? `in ${r.name}`;
/** "il Lazio", "le Marche", "la Campania"… per i titoli */
const ART: Record<string, string> = { lazio: "Il Lazio", marche: "Le Marche", molise: "Il Molise", veneto: "Il Veneto", piedmont: "Il Piemonte",
  "trentino-south-tyrol": "Il Trentino-Alto Adige", "friuli-venezia-giulia": "Il Friuli-Venezia Giulia", "aosta-valley": "La Valle d'Aosta",
  "emilia-romagna": "L'Emilia-Romagna", abruzzo: "L'Abruzzo", umbria: "L'Umbria" };
export const theRegion = (r: RegionRef) => ART[r.id] ?? `La ${r.name}`;

export interface Indicator {
  theme: string;
  themeTitle: string;
  category: string;
  color: number;
  cardId: string;
  label: string;
  period: string;
  fmt: NumFmt;
  value: number;
  italia: number | null;
  /** 1 = valore più alto */
  rank: number;
  n: number;
  min: number;
  max: number;
  /** il dato Italia è confrontabile (tasso o media, non un totale) */
  comparable: boolean;
}

/** Indicatori regionali disponibili, un blocco per tema (il primo con valori regionali). */
export function regionalBlocks(): { theme: string; themeTitle: string; category: string; color: number; cardId: string; block: RegionalBlock }[] {
  const out = [];
  for (const t of allThemes()) {
    const c = t.cards.find((x) => x.regional && Object.keys(x.regional.values).length >= 18);
    if (c?.regional) out.push({ theme: t.id, themeTitle: t.title, category: t.category, color: categoryOf(t.category)?.color ?? t.color, cardId: c.id, block: c.regional });
  }
  return out;
}

export function indicatorsFor(regionId: string): Indicator[] {
  return regionalBlocks().flatMap(({ block, ...meta }) => {
    const v = block.values[regionId];
    if (v === undefined) return [];
    const vals = Object.values(block.values);
    const min = Math.min(...vals), max = Math.max(...vals);
    const rank = 1 + vals.filter((x) => x > v).length;
    const comparable = block.italia !== null && block.italia >= min && block.italia <= max;
    return [{ ...meta, label: block.label, period: block.period, fmt: block.fmt, value: v, italia: block.italia, rank, n: vals.length, min, max, comparable }];
  });
}

/** Differenza dal dato nazionale: per le percentuali in punti. */
export function diffText(it: Indicator): string | null {
  if (!it.comparable || it.italia === null) return null;
  const d = it.value - it.italia;
  const f: NumFmt = { ...it.fmt, sign: true, u: it.fmt.u?.trim() === "%" ? " punti" : it.fmt.u };
  const zero = Math.abs(d) < 0.5 * 10 ** -(it.fmt.d ?? 0);
  return zero ? "in linea con l'Italia" : `${fmtNum(d, f)} rispetto all'Italia`;
}

/** "3° valore più alto su 20" / "il più basso su 20": posizione, senza giudizi di merito. */
export function rankText(it: Indicator): string {
  if (it.rank === 1) return `il valore più alto fra ${it.n} regioni`;
  if (it.rank === it.n) return `il valore più basso fra ${it.n} regioni`;
  const fromBottom = it.n - it.rank + 1;
  return it.rank <= it.n / 2 ? `${it.rank}° valore più alto su ${it.n}` : `${fromBottom}° valore più basso su ${it.n}`;
}
