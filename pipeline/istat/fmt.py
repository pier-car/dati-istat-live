"""Formattazione italiana dei numeri e dei periodi per titoli e frasi."""
from __future__ import annotations

MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto",
        "settembre", "ottobre", "novembre", "dicembre"]


def num(v: float, d: int = 0, sign: bool = False, unit: str = "") -> str:
    """1234.5 -> '1.234,5' (raggruppamento sempre, segno meno tipografico)."""
    s = f"{abs(v):,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    if round(abs(v), d) == 0:
        neg = False
    else:
        neg = v < 0
    s = ("−" if neg else ("+" if sign and v > 0 else "")) + s
    return s + unit


def period(p: str) -> str:
    if len(p) == 7 and p[4] == "-" and p[5:].isdigit():
        return f"{MESI[int(p[5:]) - 1]} {p[:4]}"
    if "-Q" in p:
        return f"{['primo', 'secondo', 'terzo', 'quarto'][int(p[-1]) - 1]} trimestre {p[:4]}"
    return p


def date_it(iso: str) -> str:
    y, m, d = iso[:10].split("-")
    return f"{'1°' if d == '01' else int(d)} {MESI[int(m) - 1]} {y}"


def big(v: float) -> tuple[float, dict, str]:
    """Sceglie una scala leggibile: (valore, fmt per il frontend, etichetta testuale)."""
    a = abs(v)
    if a >= 1e9:
        return v, {"d": 1, "div": 1e9, "u": " mld"}, num(v / 1e9, 1) + " miliardi"
    if a >= 1e6:
        return v, {"d": 1 if a < 1e8 else 0, "div": 1e6, "u": " mln"}, num(v / 1e6, 1 if a < 1e8 else 0) + " milioni"
    if a >= 1e4:
        return v, {"d": 0}, num(v, 0)
    return v, {"d": 1 if a < 100 else 0}, num(v, 1 if a < 100 else 0)
