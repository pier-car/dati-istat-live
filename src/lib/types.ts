import type { NumFmt } from "./format";

export type Perspective =
  | "tempo"
  | "territorio"
  | "persone"
  | "disuguaglianza"
  | "normalizzazioni"
  | "relazioni"
  | "proiezioni";

export interface LineSeries {
  name: string;
  /** indice colore categorico (0..4) oppure -1 = neutro */
  c: number;
  /** [indice periodo, valore] */
  pts: [number, number][];
  /** tratto leggero (es. serie grezza dietro la destagionalizzata) */
  faint?: boolean;
}

export interface LineViz {
  type: "line";
  periods: string[];
  series: LineSeries[];
  fmt: NumFmt;
  baseline?: number;
  /** intervallo di previsione: [indice, lo, hi] */
  band?: [number, number, number][];
  /** proiezione centrale: [indice, valore] (tratteggiata) */
  proj?: [number, number][];
  marks?: { i: number; v: number; label: string }[];
  yLabel?: string;
}

export interface BarsViz {
  type: "bars";
  items: { label: string; v: number; hl?: boolean }[];
  fmt: NumFmt;
  ref?: { v: number; label: string };
}

export interface MapViz {
  type: "map";
  /** id regione della mappa (svg-maps) -> valore */
  values: Record<string, number>;
  names: Record<string, string>;
  fmt: NumFmt;
  legend: string;
  /** colori: sequenziale (default) o divergente attorno a mid */
  diverging?: { mid: number };
  callouts?: string[];
}

export interface RaceViz {
  type: "race";
  frames: { period: string; items: { label: string; v: number }[] }[];
  fmt: NumFmt;
  top: number;
}

export interface WaffleViz {
  type: "waffle";
  groups: { label: string; n: number; c: number }[];
  unit: string;
}

export interface PyramidViz {
  type: "pyramid";
  ages: string[];
  left: number[];
  right: number[];
  leftLabel: string;
  rightLabel: string;
  /** profilo di confronto (es. 20 anni prima), stesse classi */
  cmpLeft?: number[];
  cmpRight?: number[];
  cmpLabel?: string;
  fmt: NumFmt;
}

export interface DumbbellViz {
  type: "dumbbell";
  items: { label: string; a: number; b: number }[];
  aLabel: string;
  bLabel: string;
  fmt: NumFmt;
}

export interface ScatterViz {
  type: "scatter";
  points: { label: string; x: number; y: number; hl?: boolean }[];
  xLabel: string;
  yLabel: string;
  xFmt: NumFmt;
  yFmt: NumFmt;
  fit?: { slope: number; intercept: number };
}

export interface LorenzViz {
  type: "lorenz";
  pts: [number, number][];
  gini: number;
  xLabel: string;
  yLabel: string;
}

export type Viz = LineViz | BarsViz | MapViz | RaceViz | WaffleViz | PyramidViz | DumbbellViz | ScatterViz | LorenzViz;

export interface RegionalBlock {
  label: string;
  period: string;
  fmt: NumFmt;
  /** id regione (svg-maps) -> valore */
  values: Record<string, number>;
  italia: number | null;
}

export interface Card {
  id: string;
  theme: string;
  themeTitle: string;
  perspective: Perspective;
  perspectiveLabel: string;
  title: string;
  value: number;
  valueFmt: NumFmt;
  valueNote?: string;
  reading: string;
  viz: Viz;
  alt: string;
  table: { head: string[]; rows: (string | number)[][] };
  method: string;
  caution?: string;
  period: string;
  /** valori regionali strutturati (solo card territoriali: mappa e classifica) */
  regional?: RegionalBlock;
  source: {
    dataflow: string;
    name: string;
    url: string;
    updated: string | null;
    fetched: string;
    stale: boolean;
    /** ok | stale (download fallito, ultimo dato valido) | old (ultimo periodo datato) */
    status?: "ok" | "stale" | "old";
    last_period?: string | null;
    /** OBS_STATUS = P nell'ultimo periodo */
    provisional?: boolean;
    /** OBS_STATUS "dato stimato" nell'ultimo periodo */
    estimated?: boolean;
    /** unità di misura dalla codelist ISTAT (UNIT_MEASURE), se presente nei dati */
    unit?: string | null;
  };
}

export interface ThemeBlock {
  id: string;
  title: string;
  /** area tematica (Lavoro, Economia, Popolazione, Benessere, Società, Ambiente) */
  category?: string | null;
  color: number;
  cards: Card[];
}

export interface DayPackage {
  date: string;
  generated: string;
  themes: ThemeBlock[];
  notes: string[];
}
