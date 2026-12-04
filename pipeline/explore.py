"""Esplorazione dei metadati ISTAT (da lanciare raramente, a mano o in CI).

Scarica l'elenco dei dataflow e, per quelli indicati in explore_targets.json
(per id o per parola chiave nel nome), la struttura (DSD + codelist) e i codici
effettivamente disponibili (availableconstraint). Scrive tutto in pipeline/meta/.
Serve per scrivere i file di configurazione dei temi con codici reali.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from istat.client import IstatClient, IstatError
from istat.sdmx import parse_available, parse_dataflows, parse_structure

ROOT = Path(__file__).parent
META = ROOT / "meta"


def main() -> int:
    targets = json.loads((ROOT / "explore_targets.json").read_text(encoding="utf-8"))
    client = IstatClient(ROOT / ".cache")
    META.mkdir(exist_ok=True)
    (META / "flows").mkdir(exist_ok=True)

    flows = parse_dataflows(client.dataflows().text)
    flows.sort(key=lambda f: f["id"])
    (META / "dataflows.json").write_text(json.dumps(flows, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"{len(flows)} dataflow nell'elenco IT1")

    by_id = {f["id"]: f for f in flows}
    chosen: list[str] = [i for i in targets.get("ids", []) if i in by_id]
    for kw in targets.get("keywords", []):
        rx = re.compile(kw, re.I)
        hits = [f["id"] for f in flows if rx.search(f["name"])]
        print(f"  /{kw}/ -> {len(hits)} risultati")
        for h in hits[: targets.get("per_keyword", 2)]:
            if h not in chosen:
                chosen.append(h)
    chosen = chosen[: targets.get("max_flows", 30)]
    print(f"Ispeziono {len(chosen)} dataflow")

    for fid in chosen:
        out = META / "flows" / f"{fid}.json"
        if out.exists() and not targets.get("refresh"):
            continue
        f = by_id[fid]
        try:
            st = parse_structure(client.structure(f["dsd"]).text)
            av = parse_available(client.available(fid).text)
        except (IstatError, Exception) as e:  # noqa: BLE001 – vogliamo proseguire
            print(f"  x {fid}: {e}")
            out.write_text(json.dumps({"flow": f, "error": str(e)}, ensure_ascii=False), encoding="utf-8")
            continue
        dims = []
        for d in st["dimensions"]:
            names = st["codelists"].get(d["codelist"] or "", {})
            codes = av.get(d["id"], [])
            dims.append(
                {
                    "id": d["id"],
                    "concept": st["concepts"].get(d["id"], ""),
                    "codelist": d["codelist"],
                    "n_available": len(codes),
                    "codes": {c: names.get(c, "") for c in codes[:400]},
                }
            )
        tp = av.get("TIME_PERIOD", [])
        out.write_text(
            json.dumps({"flow": f, "dimensions": dims, "time_period": tp}, ensure_ascii=False, indent=1),
            encoding="utf-8",
        )
        print(f"  ok {fid} {f['name'][:70]} ({len(dims)} dim)")
    print(f"richieste HTTP effettuate: {client.requests_made}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
