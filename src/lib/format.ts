/** Formattazione all'italiana: 1.234,5 (raggruppamento anche sotto le 10.000). */
export interface NumFmt {
  /** decimali */
  d?: number;
  /** suffisso, es. " %", " mln" */
  u?: string;
  /** prefisso, es. "+" automatico se sign=true */
  p?: string;
  /** mostra il segno + per valori positivi */
  sign?: boolean;
  /** divisore (es. 1e6 per mostrare milioni) */
  div?: number;
}

const cache = new Map<number, Intl.NumberFormat>();
function nf(d: number): Intl.NumberFormat {
  let f = cache.get(d);
  if (!f) {
    f = new Intl.NumberFormat("it-IT", {
      minimumFractionDigits: d,
      maximumFractionDigits: d,
      useGrouping: "always",
    } as Intl.NumberFormatOptions);
    cache.set(d, f);
  }
  return f;
}

export function fmtNum(v: number, f: NumFmt = {}): string {
  const d = f.d ?? 0;
  const x = v / (f.div ?? 1);
  let s = nf(d).format(Math.abs(x) < 0.5 * 10 ** -d ? 0 : x);
  s = s.replace("-", "−");
  if (f.sign && x > 0.5 * 10 ** -d) s = "+" + s;
  return (f.p ?? "") + s + (f.u ?? "");
}

/** Tick "puliti" fra min e max (circa n intervalli). */
export function niceTicks(min: number, max: number, n = 4): number[] {
  if (min === max) {
    const pad = Math.abs(min) * 0.1 || 1;
    min -= pad;
    max += pad;
  }
  const span = max - min;
  const raw = span / n;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const norm = raw / mag;
  const step = (norm < 1.5 ? 1 : norm < 3 ? 2 : norm < 7 ? 5 : 10) * mag;
  const start = Math.floor(min / step) * step;
  const out: number[] = [];
  for (let v = start; v <= max + step * 0.5; v += step) out.push(Math.round(v / step) * step);
  if (out[out.length - 1] < max) out.push(out[out.length - 1] + step);
  return out;
}

/** Decimali sufficienti per distinguere i tick. */
export function tickDecimals(ticks: number[]): number {
  if (ticks.length < 2) return 0;
  const step = Math.abs(ticks[1] - ticks[0]);
  return step >= 1 ? 0 : Math.min(3, Math.ceil(-Math.log10(step) - 1e-9));
}

const MESI = ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"];
const MESI_LUNGHI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"];

/** "2024-03" -> "mar 2024", "2024-Q2" -> "II trim. 2024", "2024" -> "2024". */
export function fmtPeriod(p: string, long = false): string {
  const m = /^(\d{4})-(\d{2})$/.exec(p);
  if (m) return `${(long ? MESI_LUNGHI : MESI)[+m[2] - 1]} ${m[1]}`;
  const q = /^(\d{4})-Q(\d)$/.exec(p);
  if (q) return `${["I", "II", "III", "IV"][+q[2] - 1]} trim. ${q[1]}`;
  return p;
}

/** "2026-12-04" -> "4 dicembre 2026" */
export function fmtDate(iso: string): string {
  const [y, mo, d] = iso.slice(0, 10).split("-").map(Number);
  return `${d === 1 ? "1°" : d} ${MESI_LUNGHI[mo - 1]} ${y}`;
}
