"""Verifica offline dei temi: nessuna richiesta a ISTAT.

Per ogni query costruisce la chiave SDMX dai metadati salvati in pipeline/meta/
(codici verificati sulle codelist) e controlla che le card usino query esistenti.
Uso: python check_themes.py   (exit 1 se un tema non è valido)
"""
from __future__ import annotations

import sys

from build import META, load_themes, resolve_query
from istat.cards import KINDS, PERSPECTIVE_LABEL
from istat.client import IstatUnavailable
from istat.metadata import MetadataError, MetadataStore


def main() -> int:
    meta = MetadataStore(META, None)  # solo metadati già salvati
    bad = 0
    for cfg in load_themes():
        errs = []
        for k in ("title", "categoria", "dataflow", "name", "soggetto", "queries", "cards"):
            if k not in cfg:
                errs.append(f"campo mancante: {k}")
        for qname, q in cfg.get("queries", {}).items():
            try:
                req, prov, _ = resolve_query(meta, cfg, q)
                print(f"  {cfg['id']}/{qname}: data/{req['dataflow']}/{req['key']} {req['params'] or ''}")
            except (MetadataError, IstatUnavailable) as e:
                errs.append(f"{qname}: {e}")
        for i, c in enumerate(cfg.get("cards", [])):
            if c.get("kind") not in KINDS:
                errs.append(f"card {i}: kind sconosciuto {c.get('kind')}")
            if c.get("perspective") not in PERSPECTIVE_LABEL:
                errs.append(f"card {i}: prospettiva sconosciuta {c.get('perspective')}")
            if c.get("query", next(iter(cfg.get("queries", {"": 0})))) not in cfg.get("queries", {}):
                errs.append(f"card {i}: query inesistente {c.get('query')}")
        if cfg.get("categoria") not in ("Lavoro", "Economia", "Popolazione", "Benessere", "Società", "Ambiente"):
            errs.append(f"categoria sconosciuta: {cfg.get('categoria')}")
        if cfg.get("genere", "m") not in ("m", "f"):
            errs.append("genere deve essere m o f")
        if len(cfg.get("cards", [])) < 3:
            errs.append("meno di 3 card")
        print(f"{'OK ' if not errs else 'ERR'} {cfg['id']}" + "".join(f"\n    - {e}" for e in errs))
        bad += bool(errs)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
