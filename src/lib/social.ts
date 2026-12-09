/**
 * Post Instagram del giorno: immagini (copertina, una card per tema, chiusura) e
 * didascalia, generate a build time dai dati dell'edizione. Solo dati già sul sito.
 */
import { allThemes, categoryOf, latest } from "./data";
import { fmtDate, fmtNum, fmtPeriod } from "./format";
import { REGION_LIST } from "./regions";
import type { Card, DayPackage } from "./types";

export const WEEKDAYS = ["domenica", "lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato"];
export const weekday = (iso: string) => {
  const [y, m, d] = iso.split("-").map(Number);
  return WEEKDAYS[new Date(Date.UTC(y, m - 1, d)).getUTCDay()];
};

/** Firma della serie: sta sempre nella didascalia e identifica il giorno (anti-doppioni). */
export const signature = (pkg: DayPackage) => `Oggi in Italia in 3 numeri · ${weekday(pkg.date)} ${fmtDate(pkg.date)}`;

/** Il numero di copertina: la prima card del primo tema (l'ordine lo decide la pipeline). */
export const leadCard = (pkg: DayPackage): Card => pkg.themes[0].cards[0];

export interface RegionRow { themeId: string; kicker: string; color: number; hi: string; lo: string; italia: string | null }

/** Per ogni tema con una card territoriale: regione col valore più alto e più basso (dati già sul sito). */
export function regionRows(pkg: DayPackage): RegionRow[] {
  const name = (id: string) => REGION_LIST.find((r) => r.id === id)?.name ?? id;
  return pkg.themes.flatMap((t) => {
    const b = t.cards.find((c) => c.regional)?.regional;
    if (!b) return [];
    const vals = Object.entries(b.values).filter(([, v]) => Number.isFinite(v)).sort((x, y) => y[1] - x[1]);
    if (vals.length < 2) return [];
    const [hi, lo] = [vals[0], vals[vals.length - 1]];
    return [{
      themeId: t.id,
      kicker: `${t.title} · dati ${fmtPeriod(b.period)}`,
      color: t.color,
      hi: `${name(hi[0])} ${fmtNum(hi[1], b.fmt)}`,
      lo: `${name(lo[0])} ${fmtNum(lo[1], b.fmt)}`,
      italia: b.italia != null ? `Italia ${fmtNum(b.italia, b.fmt)}` : null,
    }];
  });
}

/** Immagini del carosello, nell'ordine: copertina, 3 temi, la tua regione (se ci sono dati regionali), chiusura. */
export function slides(pkg: DayPackage): string[] {
  const out = ["1-copertina", ...pkg.themes.map((t, i) => `${i + 2}-${t.id}`)];
  if (regionRows(pkg).length) out.push(`${out.length + 1}-regioni`);
  out.push(`${out.length + 1}-fine`);
  return out;
}

const tag = (s: string) => "#" + s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]/g, "");

/** Didascalia (Instagram: al massimo 2.200 caratteri e 30 hashtag; i link non sono cliccabili). */
export function caption(pkg: DayPackage, host: string | null): string {
  const n = allThemes().length;
  // prima riga = il payoff (è ciò che si legge nel feed prima del "altro"); poi la firma con la data
  const lines = [leadCard(pkg).title, signature(pkg), ""];
  pkg.themes.forEach((t, i) => {
    lines.push(`${i + 1}. ${t.title}`, t.cards[0].title, "");
  });
  const reg = regionRows(pkg).length ? " e la tua regione" : "";
  lines.push(
    `Scorri: ${pkg.themes.length} temi${reg}. Tutti i ${n} temi e le fonti: link in bio${host ? ` (${host})` : ""}.`,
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
