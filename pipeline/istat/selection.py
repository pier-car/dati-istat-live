"""Selezione deterministica dei 3 temi del giorno.

Fra tutte le terne possibili si sceglie quella con la penalità più bassa:
1. un tema mostrato negli ultimi REST giorni pesa molto e uno a riposo da più
   tempo è preferito (con 16 temi ogni tema torna dopo 4-8 giorni);
2. temi molto simili ("famiglia": stesso dataflow ISTAT principale, oppure la chiave
   `famiglia` del tema, per esempio i quattro temi sul lavoro) mai nello stesso
   giorno e non in due giorni di fila;
3. varietà: tre aree diverse nel giorno quando possibile; un'area presente ieri e
   l'altro ieri pesa molto; una coppia di temi già uscita insieme di recente pesa
   (così le terne non si ripetono a ciclo fisso);
4. a parità, priorità ai temi con dati pubblicati di recente, poi un ordine
   pseudo-casuale ma deterministico: sha256(data + tema).

La storia dei giorni passati viene dall'archivio (se esiste) oppure ricalcolata
con le stesse regole a partire da EPOCH, così il risultato per una data è
sempre riproducibile.
"""
from __future__ import annotations

import hashlib
import itertools
from collections import Counter
from datetime import date, timedelta
from typing import Callable, Iterable

EPOCH = date(2026, 1, 1)
PER_DAY = 3  # score() è scritto per terne
REST = 4          # giorni di riposo "pieno" di un tema
PAIR_DAYS = 30    # memoria delle coppie già uscite insieme
W = {"rest": 100, "long": 6, "area_run": 60, "area_yday": 3, "same_area": 40, "family": 10,
     "family_yday": 150, "family_today": 1000, "pair": 4, "fresh": 2}


def _h(d: date, theme: str) -> int:
    return int(hashlib.sha256(f"{d.isoformat()}|{theme}".encode()).hexdigest()[:12], 16)


def pick(
    d: date,
    themes: Iterable[str],
    history: Callable[[date], list[str] | None],
    fresh: Callable[[str, date], bool] = lambda t, d: False,
    area: Callable[[str], str | None] = lambda t: None,
    family: Callable[[str], str | None] = lambda t: None,
) -> list[str]:
    """history(d) restituisce i temi di un giorno passato se noti (archivio), altrimenti None.
    area(t): categoria del tema; family(t): chiave dei temi molto simili (None = nessuna)."""
    themes = sorted(set(themes))
    memo: dict[date, list[str]] = {}

    def day(x: date) -> list[str]:
        if x < EPOCH:
            return []
        if x in memo:
            return memo[x]
        known = history(x)
        memo[x] = known if known is not None else _choose(x)
        return memo[x]

    def _choose(x: date) -> list[str]:
        if len(themes) <= PER_DAY:
            return list(themes)
        past = [day(x - timedelta(days=k)) for k in range(1, PAIR_DAYS + 1)]  # past[0] = ieri
        rest = {t: next((k + 1 for k, ts in enumerate(past) if t in ts), PAIR_DAYS + 1) for t in themes}
        areas1 = {area(t) for t in past[0]} - {None}
        areas2 = {area(t) for t in past[1]} - {None}
        fam_y1 = {family(t) for t in past[0]} - {None}
        fam_recent = {family(t) for ts in past[:3] for t in ts} - {None}
        pairs = Counter(frozenset(p) for ts in past for p in itertools.combinations(ts, 2))

        def theme_cost(t: str) -> float:
            r = rest[t]
            c = W["rest"] * max(0, REST - r) - W["long"] * min(r, 8)
            a = area(t)
            if a is not None and a in areas1:
                c += W["area_run"] if a in areas2 else W["area_yday"]
            f = family(t)
            if f is not None and f in fam_y1:
                c += W["family_yday"]
            elif f is not None and f in fam_recent:
                c += W["family"]
            if fresh(t, x):
                c -= W["fresh"]
            return c

        cost = {t: theme_cost(t) for t in themes}
        ar = {t: area(t) for t in themes}
        fa = {t: family(t) for t in themes}
        hx = {t: _h(x, t) for t in themes}
        pc = {(a, b): W["pair"] * pairs[frozenset((a, b))] for a, b in itertools.combinations(themes, 2)}

        def score(tr: tuple[str, ...]) -> tuple[float, int]:
            a, b, c = tr
            s = cost[a] + cost[b] + cost[c] + pc[a, b] + pc[a, c] + pc[b, c]
            for p, q in ((a, b), (a, c), (b, c)):
                if ar[p] is not None and ar[p] == ar[q]:
                    s += W["same_area"]
                if fa[p] is not None and fa[p] == fa[q]:
                    s += W["family_today"]
            return s, (hx[a] + hx[b] + hx[c]) % (1 << 48)

        best = min(itertools.combinations(themes, PER_DAY), key=score)
        # ordine di pagina stabile: prima il tema a riposo da più tempo
        return sorted(best, key=lambda t: (-rest[t], _h(x, t)))

    # calcolo iterativo per non superare la profondità di ricorsione
    x = EPOCH
    while x < d:
        day(x)
        x += timedelta(days=1)
    memo.pop(d, None)
    return _choose(d)
