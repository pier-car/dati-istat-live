"""Piccole utilità per filtrare e rimodellare le righe SDMX-CSV (senza pandas)."""
from __future__ import annotations

from collections import defaultdict
from typing import Iterable


def filt(rows: Iterable[dict], **conds) -> list[dict]:
    """Filtra per dimensione: valore singolo o lista/insieme di valori ammessi."""
    out = []
    for r in rows:
        ok = True
        for k, v in conds.items():
            rv = r.get(k)
            if isinstance(v, (list, tuple, set, frozenset)):
                if rv not in v:
                    ok = False
                    break
            elif rv != v:
                ok = False
                break
        if ok:
            out.append(r)
    return out


def series(rows: Iterable[dict]) -> list[tuple[str, float]]:
    """Serie temporale ordinata; se ci sono duplicati per periodo solleva errore (filtro incompleto)."""
    d: dict[str, float] = {}
    for r in rows:
        p = r["TIME_PERIOD"]
        if p in d and d[p] != r["OBS_VALUE"]:
            raise ValueError(f"più valori per il periodo {p}: filtro incompleto")
        d[p] = r["OBS_VALUE"]
    return sorted(d.items())


def by(rows: Iterable[dict], dim: str, period: str | None = None) -> dict[str, float]:
    """{codice dimensione: valore} per un periodo (default: ultimo periodo disponibile)."""
    rows = list(rows)
    if period is None:
        period = max(r["TIME_PERIOD"] for r in rows)
    out: dict[str, float] = {}
    for r in rows:
        if r["TIME_PERIOD"] == period:
            k = r[dim]
            if k in out and out[k] != r["OBS_VALUE"]:
                raise ValueError(f"più valori per {dim}={k} in {period}: filtro incompleto")
            out[k] = r["OBS_VALUE"]
    return out


def panel(rows: Iterable[dict], dim: str) -> dict[str, dict[str, float]]:
    """{periodo: {codice: valore}}"""
    out: dict[str, dict[str, float]] = defaultdict(dict)
    for r in rows:
        out[r["TIME_PERIOD"]][r[dim]] = r["OBS_VALUE"]
    return dict(sorted(out.items()))


def periods(rows: Iterable[dict]) -> list[str]:
    return sorted({r["TIME_PERIOD"] for r in rows})


def distinct(rows: Iterable[dict], dim: str) -> list[str]:
    return sorted({r.get(dim) for r in rows if r.get(dim) is not None})
