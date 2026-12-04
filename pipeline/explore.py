"""Acquisizione dei metadati ISTAT (catalogo, DSD, codelist, concept scheme, disponibilità).

Uso:
  python explore.py                 dataflow di explore_targets.json + quelli usati dai temi
  python explore.py 22_289 151_874  solo questi
  python explore.py --commit        commit+push dopo ogni dataflow (in CI): un'interruzione
                                    non fa perdere il lavoro e il run successivo riprende
Scrive in pipeline/meta/ (vedi istat/metadata.py) e un riepilogo leggibile
per dataflow in pipeline/meta/flows/<id>.json. I file ancora validi (TTL) non
vengono riscaricati.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

from istat.client import IstatClient, IstatUnavailable
from istat.metadata import MetadataError, MetadataStore

ROOT = Path(__file__).parent
META = ROOT / "meta"
COMMIT = "--commit" in sys.argv


def commit(msg: str) -> None:
    if not COMMIT:
        return
    subprocess.run(["git", "add", str(META)], check=False)
    if subprocess.run(["git", "diff", "--cached", "--quiet"]).returncode == 0:
        return
    br = os.environ.get("GITHUB_REF_NAME", "HEAD")
    subprocess.run(["git", "commit", "-qm", msg], check=False)
    subprocess.run(["git", "pull", "-q", "--no-rebase", "--no-edit", "origin", br], check=False)
    subprocess.run(["git", "push", "-q", "origin", f"HEAD:{br}"], check=False)


def target_flows() -> list[str]:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if args:
        return args
    ids = json.loads((ROOT / "explore_targets.json").read_text(encoding="utf-8")).get("ids", [])
    for p in sorted((ROOT / "themes").glob("*.toml")):
        cfg = tomllib.loads(p.read_text(encoding="utf-8"))
        for fid in [cfg["dataflow"], *(q.get("dataflow") for q in cfg.get("queries", {}).values())]:
            if fid and fid not in ids:
                ids.append(fid)
    return ids


def main() -> int:
    # metadati: un solo nuovo tentativo, per non bloccare il run su un endpoint lento
    client = IstatClient(ROOT / ".cache", max_retries=1, timeout=180)
    store = MetadataStore(META, client)
    (META / "flows").mkdir(parents=True, exist_ok=True)
    flows = store.dataflows()
    print(f"Catalogo: {len(flows)} dataflow", flush=True)
    with open(META / "dataflows.tsv", "w", encoding="utf-8") as fh:  # indice leggibile/grep
        for f in flows.values():
            fh.write(f"{f['id']}\t{f['version']}\t{f['dsd']}\t{f['name']}\n")
    commit("meta: catalogo dataflow ISTAT")
    for fid in target_flows():
        try:
            d = store.describe(fid)
        except IstatUnavailable as e:
            print(f"  stop: {e}", flush=True)
            break
        except MetadataError as e:
            print(f"  x {fid}: {e}", flush=True)
            continue
        (META / "flows" / f"{fid}.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        dims = ", ".join(f"{x['id']}({x['n_available'] if x['n_available'] is not None else x['n_codes']})" for x in d["dimensions"])
        print(f"  ok {fid} — {d['flow']['name'][:60]} — {dims}", flush=True)
        commit(f"meta: {fid}")
        if client.disabled_reason:
            print(f"  stop: {client.disabled_reason}", flush=True)
            break
    for e in store.errors:
        print(f"  avviso: {e}")
    print(f"Richieste HTTP: {client.requests_made}")
    (META / "last_run.json").write_text(json.dumps({"requests": client.requests_made, "errors": store.errors, "log": client.log}, ensure_ascii=False, indent=1), encoding="utf-8")
    commit("meta: esito esplorazione")
    return 0


if __name__ == "__main__":
    sys.exit(main())
