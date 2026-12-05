"""Persistenza dei dati ISTAT reali: pipeline/store/<tema>/<query>.json.

Ogni file contiene le osservazioni normalizzate di una richiesta SDMX e i
metadati di provenienza: URL, dataflow e versione, DSD e versione, data di
acquisizione, numero di righe, hash del contenuto, ultimo periodo, unità e
stato delle osservazioni.

Regole:
  * una query ancora fresca (acquisita da meno di `max_age_hours`) non viene
    riscaricata: niente download duplicati, il run può riprendere dopo un'interruzione;
  * ogni query riuscita viene salvata subito (scrittura atomica);
  * una risposta vuota, molto più piccola della precedente o che "torna indietro"
    nel tempo NON sostituisce il dato valido: viene scartata e segnalata.
"""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROME = ZoneInfo("Europe/Rome")

DROP_COLS = {"DATAFLOW", "STRUCTURE", "STRUCTURE_ID", "ACTION"}
# attributi SDMX conservati quando presenti nella risposta
# (le DSD ISTAT usano UNIT_MEAS; UNIT_MEASURE è il nome SDMX standard)
KEEP_ATTRS = {"OBS_STATUS", "UNIT_MEAS", "UNIT_MEASURE", "UNIT_MULT", "CONF_STATUS", "BASE_PER", "DECIMALS"}


def normalize(rows: list[dict], dims: list[str]) -> list[dict]:
    """Tiene dimensioni, periodo, valore e gli attributi utili non vuoti."""
    keep = set(dims) | {"TIME_PERIOD", "OBS_VALUE"} | KEEP_ATTRS
    out = []
    for r in rows:
        out.append({k: v for k, v in r.items() if k in keep and k not in DROP_COLS and v not in (None, "")})
    out.sort(key=lambda r: tuple(str(r.get(d, "")) for d in dims) + (r["TIME_PERIOD"],))
    return out


def content_hash(rows: list[dict]) -> str:
    return hashlib.sha256(json.dumps(rows, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def summarize(rows: list[dict]) -> dict:
    periods = sorted({r["TIME_PERIOD"] for r in rows})
    last = periods[-1] if periods else None
    status_last = sorted({r["OBS_STATUS"] for r in rows if r["TIME_PERIOD"] == last and r.get("OBS_STATUS")})
    units = sorted({r.get("UNIT_MEAS") or r["UNIT_MEASURE"] for r in rows if r.get("UNIT_MEAS") or r.get("UNIT_MEASURE")})
    mult = sorted({r["UNIT_MULT"] for r in rows if r.get("UNIT_MULT")})
    return {"rows": len(rows), "first_period": periods[0] if periods else None, "last_period": last,
            "obs_status_last_period": status_last, "unit_measure": units, "unit_mult": mult}


class Rejected(ValueError):
    """Risposta non accettabile come nuova versione dei dati."""


def validate(new: list[dict], old: dict | None, required: list[str]) -> None:
    if not new:
        raise Rejected("risposta senza osservazioni")
    missing = [c for c in required if c not in new[0]]
    if missing:
        raise Rejected(f"colonne mancanti nella risposta: {missing}")
    if old:
        s_new, s_old = summarize(new), old["summary"]
        if s_old["rows"] and s_new["rows"] < 0.5 * s_old["rows"]:
            raise Rejected(f"risposta incompleta: {s_new['rows']} righe contro {s_old['rows']} della versione salvata")
        if s_old["last_period"] and s_new["last_period"] and s_new["last_period"] < s_old["last_period"]:
            raise Rejected(f"ultimo periodo {s_new['last_period']} precedente a quello salvato ({s_old['last_period']})")


@dataclass
class QueryResult:
    rows: list[dict]
    record: dict
    status: str  # "fresh" (non riscaricata), "updated", "unchanged", "cached" (errore: vecchia versione), "missing"
    error: str | None = None
    changed_period: bool = False
    meta: dict = field(default_factory=dict)


class DataStore:
    def __init__(self, root: Path):
        self.root = Path(root)

    def path(self, theme: str, query: str) -> Path:
        return self.root / theme / f"{query}.json"

    def load(self, theme: str, query: str) -> dict | None:
        p = self.path(theme, query)
        if not p.exists():
            return None
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return None

    def is_fresh(self, rec: dict | None, request: dict, max_age_hours: float, now: float | None = None) -> bool:
        """Fresca = stessa richiesta, scaricata da meno di `max_age_hours` E nello stesso giorno
        (ora italiana): un run interrotto riprende senza ripetere richieste, ma ogni nuovo
        giorno ISTAT viene interrogato di nuovo anche se l'ultimo download è di poche ore prima."""
        if not rec or rec.get("request") != request:
            return False
        now = time.time() if now is None else now
        fetched = datetime.fromisoformat(rec["fetched_at"])
        same_day = fetched.astimezone(ROME).date() == datetime.fromtimestamp(now, ROME).date()
        return same_day and (now - fetched.timestamp()) < max_age_hours * 3600

    def save(self, theme: str, query: str, rows: list[dict], request: dict, provenance: dict, fetched_at: float) -> dict:
        old = self.load(theme, query)
        h = content_hash(rows)
        summ = summarize(rows)
        rec = {
            "request": request,
            "provenance": provenance,
            "fetched_at": datetime.fromtimestamp(fetched_at, timezone.utc).isoformat(timespec="seconds"),
            "hash": h,
            "summary": summ,
            # data in cui è comparso un nuovo periodo (novità pubblicata da ISTAT)
            "new_period_seen": (old or {}).get("new_period_seen"),
            "rows": rows,
        }
        if old and old["summary"].get("last_period") != summ["last_period"]:
            rec["new_period_seen"] = rec["fetched_at"][:10]
        p = self.path(theme, query)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(rec, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        tmp.replace(p)
        return rec
