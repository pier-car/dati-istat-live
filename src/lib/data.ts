/** Lettura dei JSON generati dalla pipeline (solo a build time). */
import fs from "node:fs";
import path from "node:path";
import type { DayPackage, ThemeBlock } from "./types";

const DATA = path.resolve(process.cwd(), "public/data");

function readJson<T>(rel: string): T | null {
  const p = path.join(DATA, rel);
  if (!fs.existsSync(p)) return null;
  return JSON.parse(fs.readFileSync(p, "utf-8")) as T;
}

export interface SourceInfo {
  theme: string;
  title: string;
  dataflow: string;
  name: string;
  frequency: string;
  dimensions: string;
  url: string;
  updated: string | null;
  fetched: string | null;
  /** ok: aggiornato · stale: download fallito, ultimo dato valido · old: ultimo periodo datato ·
   *  missing: mai acquisito · error: configurazione, metadati o analisi non validi */
  status: "ok" | "stale" | "old" | "missing" | "error";
  error?: string | null;
  provisional?: boolean;
  estimated?: boolean;
  unit?: string | null;
}

export interface ArchiveEntry { date: string; themes: string[]; headline: string }

export const latest = (): DayPackage | null => readJson<DayPackage>("latest.json");
export const archive = (): ArchiveEntry[] => readJson<ArchiveEntry[]>("archive/index.json") ?? [];
export const day = (date: string): DayPackage | null => readJson<DayPackage>(`archive/${date}.json`);
/** Aree tematiche nell'ordine di visualizzazione, con il colore di serie associato. */
export const CATEGORIES: { id: string; label: string; color: number; lede: string }[] = [
  { id: "lavoro", label: "Lavoro", color: 1, lede: "Occupazione, disoccupazione, giovani, retribuzioni, infortuni." },
  { id: "economia", label: "Economia", color: 2, lede: "Prezzi, industria, fiducia, reddito, pensioni." },
  { id: "popolazione", label: "Popolazione", color: 0, lede: "Residenti, nascite, età, stranieri, speranza di vita." },
  { id: "benessere", label: "Benessere", color: 1, lede: "Istruzione, scuola, salute, sicurezza stradale." },
  { id: "societa", label: "Società", color: 2, lede: "Sicurezza, carceri, donne nei comuni, non profit, sanità, fibra, laureati." },
  { id: "ambiente", label: "Ambiente", color: 0, lede: "Raccolta differenziata, acqua dispersa, energia rinnovabile." },
];

export const categoryOf = (label?: string | null) => CATEGORIES.find((c) => c.label === label);

/** Tutti i temi calcolati oggi (public/data/themes/*.json), ordinati per area e titolo. */
export function allThemes(): (ThemeBlock & { category: string })[] {
  const dir = path.join(DATA, "themes");
  if (!fs.existsSync(dir)) return [];
  const order = (c?: string | null) => { const i = CATEGORIES.findIndex((x) => x.label === c); return i < 0 ? 99 : i; };
  return fs.readdirSync(dir).filter((f) => f.endsWith(".json")).sort()
    .map((f) => JSON.parse(fs.readFileSync(path.join(dir, f), "utf-8")) as ThemeBlock)
    .map((t) => ({ ...t, category: t.category ?? "Altro", color: categoryOf(t.category)?.color ?? 0 }))
    .sort((a, b) => order(a.category) - order(b.category) || a.title.localeCompare(b.title, "it"));
}

export const sources = (): { generated: string; sources: SourceInfo[] } | null => readJson("sources.json");
