/**
 * Post Instagram del giorno: immagini (copertina, una card per tema, chiusura) e
 * didascalia, generate a build time dai dati dell'edizione. Solo dati già sul sito.
 */
import { allThemes, categoryOf, latest } from "./data";
import { fmtDate } from "./format";
import type { DayPackage } from "./types";

export const WEEKDAYS = ["domenica", "lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato"];
export const weekday = (iso: string) => {
  const [y, m, d] = iso.split("-").map(Number);
  return WEEKDAYS[new Date(Date.UTC(y, m - 1, d)).getUTCDay()];
};

/** Immagini del carosello, nell'ordine: copertina, 3 temi, chiusura. */
export function slides(pkg: DayPackage): string[] {
  return ["1-copertina", ...pkg.themes.map((t, i) => `${i + 2}-${t.id}`), `${pkg.themes.length + 2}-fine`];
}

const tag = (s: string) => "#" + s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]/g, "");

/** Didascalia (Instagram: al massimo 2.200 caratteri e 30 hashtag; i link non sono cliccabili). */
export function caption(pkg: DayPackage, host: string | null): string {
  const n = allThemes().length;
  const lines = [`Oggi in Italia in 3 numeri · ${weekday(pkg.date)} ${fmtDate(pkg.date)}`, ""];
  pkg.themes.forEach((t, i) => {
    lines.push(`${i + 1}. ${t.title}`, t.cards[0].title, "");
  });
  lines.push(
    `Scorri per i grafici. Tutti i ${n} temi, la tua regione e le fonti: link in bio${host ? ` (${host})` : ""}.`,
    "",
    "Fonte: ISTAT, dati con licenza CC BY 4.0. Elaborazione indipendente, non affiliata a ISTAT.",
    "",
  );
  const cats = [...new Set(pkg.themes.map((t) => categoryOf(t.category)?.label).filter(Boolean) as string[])];
  const tags = ["#istat", "#dati", "#italia", "#statistica", "#datajournalism", ...cats.map(tag), ...pkg.themes.map((t) => tag(t.title))];
  lines.push([...new Set(tags)].slice(0, 15).join(" "));
  return lines.join("\n").slice(0, 2200);
}

export const today = (): DayPackage | null => latest();
