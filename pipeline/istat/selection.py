"""Selezione deterministica dei 3 temi del giorno.

Regole, in ordine:
1. esclusi i temi mostrati nei 7 giorni precedenti, finché ne restano almeno 3
   (con N temi la garanzia piena richiede N >= 24; con meno temi si escludono
   quelli mostrati più di recente: vince il tema "a riposo" da più tempo);
2. a parità di riposo, priorità ai temi con dati pubblicati di recente
   (novità rilevata negli ultimi 10 giorni);
3. a parità, ordine pseudo-casuale ma deterministico: sha256(data + tema).

La storia dei giorni passati viene dall'archivio (se esiste) oppure ricalcolata
con le stesse regole a partire da EPOCH, così il risultato per una data è
sempre riproducibile.
"""
from __future__ import annotations

import hashlib
from datetime import date, timedelta
from typing import Callable, Iterable

EPOCH = date(2026, 1, 1)
PER_DAY = 3
WINDOW = 7


def _h(d: date, theme: str) -> int:
    return int(hashlib.sha256(f"{d.isoformat()}|{theme}".encode()).hexdigest()[:12], 16)


def pick(
    d: date,
    themes: Iterable[str],
    history: Callable[[date], list[str] | None],
    fresh: Callable[[str, date], bool] = lambda t, d: False,
) -> list[str]:
    """history(d) restituisce i temi di un giorno passato se noti (archivio), altrimenti None."""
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
        # giorni di riposo: quanti giorni fa (entro WINDOW) è stato mostrato
        rest: dict[str, int] = {t: WINDOW + 1 for t in themes}
        for k in range(WINDOW, 0, -1):
            for t in day(x - timedelta(days=k)):
                if t in rest:
                    rest[t] = k
        ranked = sorted(themes, key=lambda t: (-rest[t], not fresh(t, x), _h(x, t)))
        return ranked[: min(PER_DAY, len(ranked))]

    # calcolo iterativo per non superare la profondità di ricorsione
    x = EPOCH
    while x < d:
        day(x)
        x += timedelta(days=1)
    memo.pop(d, None)
    return _choose(d)
