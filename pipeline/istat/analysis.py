"""Funzioni di analisi pure (senza I/O), tutte coperte da test in tests/test_analysis.py.

Convenzione: una serie temporale è una lista ordinata di (periodo, valore),
con periodo stringa ISO-like ("2024", "2024-03", "2024-Q2").
"""
from __future__ import annotations

import math
from statistics import fmean
from typing import Iterable, Sequence

Series = list[tuple[str, float]]


# ----------------------------------------------------------------- periodi
def period_step(period: str) -> int:
    """Numero di periodi per anno della frequenza: 1 (annuale), 4 (trimestrale), 12 (mensile)."""
    if "-Q" in period:
        return 4
    if len(period) == 7 and period[4] == "-":
        return 12
    return 1


def period_index(period: str) -> float:
    """Periodo -> numero continuo in anni (2024-03 -> 2024 + 2/12)."""
    y = int(period[:4])
    if "-Q" in period:
        return y + (int(period[-1]) - 1) / 4
    if len(period) == 7:
        return y + (int(period[5:7]) - 1) / 12
    return float(y)


# --------------------------------------------------------------- variazioni
def pct_change(a: float, b: float) -> float:
    """Variazione percentuale da a a b."""
    if a == 0:
        raise ZeroDivisionError("base zero")
    return (b - a) / abs(a) * 100


def yoy(series: Series) -> Series:
    """Variazione % rispetto allo stesso periodo dell'anno precedente."""
    if not series:
        return []
    k = period_step(series[0][0])
    out: Series = []
    for i in range(k, len(series)):
        p0, v0 = series[i - k]
        p1, v1 = series[i]
        if int(p1[:4]) - int(p0[:4]) == 1 and p1[4:] == p0[4:] and v0 != 0:
            out.append((p1, pct_change(v0, v1)))
    return out


def index_base100(series: Series, base_period: str | None = None) -> Series:
    base = dict(series)[base_period] if base_period else series[0][1]
    return [(p, v / base * 100) for p, v in series]


def cagr(v0: float, v1: float, years: float) -> float:
    """Tasso di crescita medio annuo composto, in %."""
    if v0 <= 0 or v1 <= 0 or years <= 0:
        raise ValueError("CAGR richiede valori positivi")
    return ((v1 / v0) ** (1 / years) - 1) * 100


# --------------------------------------------------------------- record
def records(series: Series) -> dict:
    """Massimo e minimo storico, e se l'ultimo valore è un record."""
    hi = max(series, key=lambda x: x[1])
    lo = min(series, key=lambda x: x[1])
    last = series[-1]
    return {
        "max": hi,
        "min": lo,
        "last_is_max": last[1] >= hi[1],
        "last_is_min": last[1] <= lo[1],
    }


def last_time_at_or_beyond(series: Series, direction: str = "above") -> tuple[str, float] | None:
    """'Quando è stata l'ultima volta che…': ultimo periodo precedente all'ultimo
    con valore >= (above) o <= (below) del valore attuale. None = mai (record)."""
    last_v = series[-1][1]
    for p, v in reversed(series[:-1]):
        if (direction == "above" and v >= last_v) or (direction == "below" and v <= last_v):
            return (p, v)
    return None


# --------------------------------------------------------- decomposizione
def moving_average(values: Sequence[float], window: int) -> list[float | None]:
    """Media mobile centrata; per finestre pari usa la 2xm (come nella decomposizione classica)."""
    n = len(values)
    out: list[float | None] = [None] * n
    if window % 2 == 1:
        h = window // 2
        for i in range(h, n - h):
            out[i] = fmean(values[i - h : i + h + 1])
    else:
        h = window // 2
        for i in range(h, n - h):
            s = 0.5 * values[i - h] + sum(values[i - h + 1 : i + h]) + 0.5 * values[i + h]
            out[i] = s / window
    return out


def decompose_additive(values: Sequence[float], period: int) -> dict[str, list[float | None]]:
    """Decomposizione classica additiva: trend (media mobile), stagionalità
    (media per posizione nel ciclo, centrata a zero), residuo."""
    if len(values) < 2 * period:
        raise ValueError("servono almeno due cicli completi")
    trend = moving_average(values, period)
    detr: list[list[float]] = [[] for _ in range(period)]
    for i, (v, t) in enumerate(zip(values, trend)):
        if t is not None:
            detr[i % period].append(v - t)
    seas_raw = [fmean(x) if x else 0.0 for x in detr]
    m = fmean(seas_raw)
    seas_cycle = [s - m for s in seas_raw]
    seasonal = [seas_cycle[i % period] for i in range(len(values))]
    resid = [None if t is None else v - t - s for v, t, s in zip(values, trend, seasonal)]
    adjusted = [v - s for v, s in zip(values, seasonal)]
    return {"trend": trend, "seasonal": seasonal, "resid": resid, "adjusted": adjusted}


# ---------------------------------------------------------- regressione
def linear_fit(xs: Sequence[float], ys: Sequence[float]) -> dict:
    n = len(xs)
    if n < 3:
        raise ValueError("servono almeno 3 punti")
    mx, my = fmean(xs), fmean(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    slope = sxy / sxx
    intercept = my - slope * mx
    res = [y - (intercept + slope * x) for x, y in zip(xs, ys)]
    sse = sum(r * r for r in res)
    s = math.sqrt(sse / (n - 2)) if n > 2 else 0.0
    sst = sum((y - my) ** 2 for y in ys)
    r2 = 1 - sse / sst if sst else 1.0
    return {"slope": slope, "intercept": intercept, "s": s, "n": n, "mx": mx, "sxx": sxx, "r2": r2}


# quantili t di Student al 90% bilaterale (0,95) per gradi di libertà
_T95 = {1: 6.314, 2: 2.920, 3: 2.353, 4: 2.132, 5: 2.015, 6: 1.943, 7: 1.895, 8: 1.860, 9: 1.833,
        10: 1.812, 12: 1.782, 15: 1.753, 20: 1.725, 25: 1.708, 30: 1.697, 40: 1.684, 60: 1.671, 120: 1.658}


def t_quantile_90(df: int) -> float:
    if df <= 0:
        raise ValueError
    keys = sorted(_T95)
    for k in keys:
        if df <= k:
            return _T95[k]
    return 1.645


def project_linear(xs: Sequence[float], ys: Sequence[float], future_xs: Iterable[float]) -> list[dict]:
    """Proiezione lineare con intervallo di previsione al 90%."""
    f = linear_fit(xs, ys)
    t = t_quantile_90(f["n"] - 2)
    out = []
    for x in future_xs:
        yhat = f["intercept"] + f["slope"] * x
        se = f["s"] * math.sqrt(1 + 1 / f["n"] + (x - f["mx"]) ** 2 / f["sxx"])
        out.append({"x": x, "y": yhat, "lo": yhat - t * se, "hi": yhat + t * se})
    return out


def years_to_cross(xs: Sequence[float], ys: Sequence[float], target: float) -> float | None:
    """Anni (dall'ultimo x) perché il trend lineare raggiunga target. None se si allontana."""
    f = linear_fit(xs, ys)
    if f["slope"] == 0:
        return None
    x_cross = (target - f["intercept"]) / f["slope"]
    d = x_cross - xs[-1]
    return d if d > 0 else None


# ------------------------------------------------------- disuguaglianza
def gini(values: Sequence[float], weights: Sequence[float] | None = None) -> float:
    """Indice di Gini (0 = uguaglianza perfetta, 1 = massima concentrazione).
    Con pesi: Gini fra unità con valore medio `values` e popolazione `weights`."""
    if weights is None:
        weights = [1.0] * len(values)
    pairs = sorted(zip(values, weights))
    tw = sum(w for _, w in pairs)
    tv = sum(v * w for v, w in pairs)
    if tw == 0 or tv == 0:
        return 0.0
    # area sotto la curva di Lorenz con trapezi
    cum_w = cum_v = 0.0
    area = 0.0
    for v, w in pairs:
        pw, pv = cum_w, cum_v
        cum_w += w / tw
        cum_v += v * w / tv
        area += (cum_w - pw) * (cum_v + pv) / 2
    return 1 - 2 * area


def lorenz(values: Sequence[float], weights: Sequence[float] | None = None) -> list[tuple[float, float]]:
    if weights is None:
        weights = [1.0] * len(values)
    pairs = sorted(zip(values, weights))
    tw = sum(w for _, w in pairs)
    tv = sum(v * w for v, w in pairs)
    pts = [(0.0, 0.0)]
    cw = cv = 0.0
    for v, w in pairs:
        cw += w / tw
        cv += v * w / tv
        pts.append((cw, cv))
    return pts


def percentile(values: Sequence[float], q: float) -> float:
    """Percentile con interpolazione lineare (metodo 'linear' di numpy)."""
    s = sorted(values)
    if not s:
        raise ValueError
    pos = (len(s) - 1) * q / 100
    lo = math.floor(pos)
    hi = math.ceil(pos)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def max_min_ratio(values: Sequence[float]) -> float:
    return max(values) / min(values)


# ---------------------------------------------------------- relazioni
def pearson(xs: Sequence[float], ys: Sequence[float]) -> float:
    mx, my = fmean(xs), fmean(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den = math.sqrt(sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys))
    return num / den if den else 0.0


def zscores(values: Sequence[float]) -> list[float]:
    m = fmean(values)
    sd = math.sqrt(sum((v - m) ** 2 for v in values) / (len(values) - 1))
    return [(v - m) / sd if sd else 0.0 for v in values]


# ---------------------------------------------------- normalizzazioni
def per_n(value: float, population: float, n: float = 100) -> float:
    return value / population * n


def italy_of_100(shares: dict[str, float]) -> dict[str, int]:
    """Ripartisce 100 'persone' fra categorie con il metodo dei resti maggiori (somma sempre 100)."""
    tot = sum(shares.values())
    raw = {k: v / tot * 100 for k, v in shares.items()}
    floor = {k: int(math.floor(v)) for k, v in raw.items()}
    rest = 100 - sum(floor.values())
    for k in sorted(raw, key=lambda k: raw[k] - floor[k], reverse=True)[:rest]:
        floor[k] += 1
    return floor


def real_value(nominal: Series, price_index: dict[str, float], base_period: str) -> Series:
    """Deflaziona una serie nominale con un indice dei prezzi (valori a prezzi di base_period)."""
    b = price_index[base_period]
    return [(p, v * b / price_index[p]) for p, v in nominal if p in price_index]


# -------------------------------------------------------- territorio
def rank(values: dict[str, float], descending: bool = True) -> list[tuple[str, float, int]]:
    items = sorted(values.items(), key=lambda kv: kv[1], reverse=descending)
    return [(k, v, i + 1) for i, (k, v) in enumerate(items)]


def rank_changes(before: dict[str, float], after: dict[str, float], descending: bool = True) -> dict[str, int]:
    """Posizioni guadagnate (positivo = sale in classifica)."""
    rb = {k: r for k, _, r in rank(before, descending)}
    ra = {k: r for k, _, r in rank(after, descending)}
    return {k: rb[k] - ra[k] for k in ra if k in rb}


def weighted_mean(values: dict[str, float], weights: dict[str, float]) -> float:
    keys = [k for k in values if k in weights]
    tw = sum(weights[k] for k in keys)
    return sum(values[k] * weights[k] for k in keys) / tw
