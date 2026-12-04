/** Lettura dei JSON generati dalla pipeline (solo a build time). */
import fs from "node:fs";
import path from "node:path";
import type { DayPackage } from "./types";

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
export const sources = (): { generated: string; sources: SourceInfo[] } | null => readJson("sources.json");
