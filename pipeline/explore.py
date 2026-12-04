"""Esplorazione dei metadati ISTAT (da lanciare raramente, a mano o in CI).

1. scarica l'elenco dei dataflow (pipeline/meta/dataflows.json) e lo salva subito;
2. per i dataflow scelti (per id o per parola chiave nel nome, vedi
   explore_targets.json) scarica la struttura (DSD + codelist) e un campione di
   dati (ultima osservazione di ogni serie), da cui ricava i codici realmente
   presenti per ogni dimensione;
3. con --commit fa commit e push ogni pochi dataflow, così un timeout non fa
   perdere il lavoro.
Nota: l'endpoint availableconstraint di ISTAT va spesso in timeout: non lo usiamo.
"""
from __future__ import annotations

import json
import re
import os
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

from istat.client import ACCEPT_CSV, IstatClient
from istat.sdmx import parse_csv, parse_dataflows, parse_structure

ROOT = Path(__file__).parent
META = ROOT / "meta"
COMMIT = "--commit" in sys.argv


def commit(msg: str) -> None:
    if not COMMIT:
        return
    subprocess.run(["git", "add", str(META)], check=False)
    if subprocess.run(["git", "diff", "--cached", "--quiet"]).returncode == 0:
        return
    subprocess.run(["git", "commit", "-qm", msg], check=False)
    br = os.environ.get("GITHUB_REF_NAME", "HEAD")
    subprocess.run(["git", "pull", "-q", "--no-rebase", "--no-edit", "origin", br], check=False)
    subprocess.run(["git", "push", "-q", "origin", f"HEAD:{br}"], check=False)


def main() -> int:
    targets = json.loads((ROOT / "explore_targets.json").read_text(encoding="utf-8"))
    client = IstatClient(ROOT / ".cache", timeout=150, max_retries=1)
    META.mkdir(exist_ok=True)
    (META / "flows").mkdir(exist_ok=True)

    flows = parse_dataflows(client.dataflows().text)
    flows.sort(key=lambda f: f["id"])
    with open(META / "dataflows.tsv", "w", encoding="utf-8") as fh:
        for f in flows:
            fh.write(f"{f['id']}\t{f['dsd']}\t{f['name']}\n")
    print(f"{len(flows)} dataflow nell'elenco IT1", flush=True)
    commit("meta: elenco dataflow ISTAT")

    by_id = {f["id"]: f for f in flows}
    chosen: list[str] = [i for i in targets.get("ids", []) if i in by_id]
    for kw in targets.get("keywords", []):
        rx = re.compile(kw, re.I)
        hits = [f["id"] for f in flows if rx.search(f["name"])]
        print(f"  /{kw}/ -> {len(hits)}: " + " | ".join(f"{h} {by_id[h]['name'][:60]}" for h in hits[:12]), flush=True)
        for h in hits[: targets.get("per_keyword", 0)]:
            if h not in chosen:
                chosen.append(h)
    chosen = chosen[: targets.get("max_flows", 30)]
    print(f"Ispeziono {len(chosen)} dataflow", flush=True)

    for n, fid in enumerate(chosen, 1):
        out = META / "flows" / f"{fid}.json"
        if out.exists() and not targets.get("refresh"):
            continue
        f = by_id[fid]
        res: dict = {"flow": f}
        try:
            st = parse_structure(client.structure(f["dsd"]).text)
            res["dimensions"] = [
                {"id": d["id"], "concept": st["concepts"].get(d["id"], ""), "codelist": d["codelist"]} for d in st["dimensions"]
            ]
            names = {d["id"]: st["codelists"].get(d["codelist"] or "", {}) for d in st["dimensions"]}
        except Exception as e:  # noqa: BLE001
            res["structure_error"] = str(e)[:300]
            names = {}
        try:
            key = "all"
            dims = [d["id"] for d in res.get("dimensions", [])]
            terr = [i for i, d in enumerate(dims) if d in ("REF_AREA", "ITTER107", "TERRITORIO")]
            if terr:  # campione: Italia + due regioni (codici validi in tutte le versioni NUTS)
                key = ".".join("IT+ITC1+ITF3+ITC4+ITG1" if i == terr[0] else "" for i in range(len(dims)))
            try:
                txt = client.get(f"data/{fid}/{key}", ACCEPT_CSV, {"lastNObservations": "1"}).text
            except Exception:  # noqa: BLE001
                if key == "all":
                    raise
                key = "all"
                txt = client.get(f"data/{fid}/all", ACCEPT_CSV, {"lastNObservations": "1"}).text
            res["sample_key"] = key
            rows = parse_csv(txt)
            cols = [c for c in (rows[0].keys() if rows else []) if c.isupper() and c not in ("DATAFLOW", "OBS_VALUE")]
            vals: dict[str, Counter] = defaultdict(Counter)
            for r in rows:
                for c in cols:
                    vals[c][r.get(c)] += 1
            res["n_series"] = len(rows)
            res["columns"] = {
                c: {k: names.get(c, {}).get(k, "") for k, _ in vals[c].most_common(150)} | ({"…": f"{len(vals[c])} valori"} if len(vals[c]) > 150 else {})
                for c in cols
            }
            res["sample"] = rows[:3]
        except Exception as e:  # noqa: BLE001
            res["data_error"] = str(e)[:300]
        out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"  {'ok' if 'columns' in res else 'x '} {fid} {f['name'][:70]}", flush=True)
        if n % 4 == 0:
            commit(f"meta: struttura di {n} dataflow")
    commit("meta: esplorazione completata")
    print(f"richieste HTTP effettuate: {client.requests_made}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
