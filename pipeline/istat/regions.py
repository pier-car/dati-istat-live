"""Codici territoriali ISTAT (NUTS 2010 e NUTS 2021) -> regioni della mappa."""
from __future__ import annotations

# codice ISTAT -> (id mappa svg, nome breve)
REGION_CODES: dict[str, tuple[str, str]] = {
    "ITC1": ("piedmont", "Piemonte"),
    "ITC2": ("aosta-valley", "Valle d'Aosta"),
    "ITC3": ("liguria", "Liguria"),
    "ITC4": ("lombardy", "Lombardia"),
    "ITDA": ("trentino-south-tyrol", "Trentino-Alto Adige"),
    "ITD3": ("veneto", "Veneto"),
    "ITH3": ("veneto", "Veneto"),
    "ITD4": ("friuli-venezia-giulia", "Friuli-Venezia Giulia"),
    "ITH4": ("friuli-venezia-giulia", "Friuli-Venezia Giulia"),
    "ITD5": ("emilia-romagna", "Emilia-Romagna"),
    "ITH5": ("emilia-romagna", "Emilia-Romagna"),
    "ITE1": ("tuscany", "Toscana"),
    "ITI1": ("tuscany", "Toscana"),
    "ITE2": ("umbria", "Umbria"),
    "ITI2": ("umbria", "Umbria"),
    "ITE3": ("marche", "Marche"),
    "ITI3": ("marche", "Marche"),
    "ITE4": ("lazio", "Lazio"),
    "ITI4": ("lazio", "Lazio"),
    "ITF1": ("abruzzo", "Abruzzo"),
    "ITF2": ("molise", "Molise"),
    "ITF3": ("campania", "Campania"),
    "ITF4": ("apulia", "Puglia"),
    "ITF5": ("basilicata", "Basilicata"),
    "ITF6": ("calabria", "Calabria"),
    "ITG1": ("sicily", "Sicilia"),
    "ITG2": ("sardinia", "Sardegna"),
}
# province autonome (da aggregare nel Trentino-Alto Adige se manca ITDA)
AUTONOMOUS = {"ITD1": "Bolzano", "ITD2": "Trento", "ITH1": "Bolzano", "ITH2": "Trento"}

MACRO: dict[str, str] = {
    "ITC": "Nord-ovest", "ITD": "Nord-est", "ITH": "Nord-est", "ITE": "Centro", "ITI": "Centro",
    "ITF": "Sud", "ITG": "Isole",
}
NORD = {"piedmont", "aosta-valley", "liguria", "lombardy", "trentino-south-tyrol", "veneto", "friuli-venezia-giulia", "emilia-romagna"}
CENTRO = {"tuscany", "umbria", "marche", "lazio"}
MEZZOGIORNO = {"abruzzo", "molise", "campania", "apulia", "basilicata", "calabria", "sicily", "sardinia"}
NAME_BY_ID = {v[0]: v[1] for v in REGION_CODES.values()}


def area_of(region_id: str) -> str:
    return "Nord" if region_id in NORD else "Centro" if region_id in CENTRO else "Mezzogiorno"


def to_regions(values: dict[str, float], how: str = "sum") -> dict[str, float]:
    """Da {codice ISTAT: valore} a {id mappa: valore}. Se il Trentino-Alto Adige non c'è
    ma ci sono le due province autonome, le aggrega (somma per conteggi, media per tassi
    — media semplice, dichiarata nella nota metodologica)."""
    out: dict[str, float] = {}
    for code, v in values.items():
        if code in REGION_CODES:
            out[REGION_CODES[code][0]] = v
    if "trentino-south-tyrol" not in out:
        prov = [v for c, v in values.items() if c in AUTONOMOUS]
        if len(prov) == 2:
            out["trentino-south-tyrol"] = sum(prov) if how == "sum" else sum(prov) / 2
    return out
