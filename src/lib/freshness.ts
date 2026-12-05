/**
 * Quanto è recente una card: etichette visibili sul fronte della card, calcolate
 * solo da campi già prodotti dalla pipeline (source.updated = giorno in cui è
 * comparso il periodo più recente; source.status = ok | stale | old).
 */
import type { Card } from "./types";
import { fmtDate } from "./format";

/** giorni fra due date ISO (b - a) */
export function daysBetween(a: string, b: string): number {
  const t = (s: string) => Date.UTC(+s.slice(0, 4), +s.slice(5, 7) - 1, +s.slice(8, 10));
  return Math.round((t(b) - t(a)) / 86_400_000);
}

/** un nuovo periodo ISTAT comparso entro 7 giorni dalla data di riferimento */
export const NEW_DAYS = 7;

export function isNew(src: Card["source"], date: string): boolean {
  if (!src.updated) return false;
  const d = daysBetween(src.updated.slice(0, 10), date);
  return d >= 0 && d <= NEW_DAYS;
}

export interface Tag { cls: string; text: string; title: string }

export function freshTags(card: Card, date: string): Tag[] {
  const s = card.source;
  const out: Tag[] = [];
  if (isNew(s, date)) out.push({ cls: "new", text: "nuovo dato", title: `Periodo pubblicato da ISTAT e comparso il ${fmtDate(s.updated!)}` });
  if (s.status === "old") out.push({ cls: "old", text: "dato non recente", title: "ISTAT non ha ancora pubblicato periodi più recenti" });
  if (s.stale) out.push({ cls: "stale", text: "dato in cache", title: "L'ultimo download non è riuscito: è l'ultimo dato valido" });
  return out;
}
