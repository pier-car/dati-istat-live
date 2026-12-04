"""Pipeline giornaliera: scarica i dati ISTAT, calcola le card, sceglie i temi del giorno.

Uso:  python build.py            (edizione di oggi, ora italiana)
      EDITION_DATE=2026-12-04 python build.py
      ISTAT_OFFLINE=1 python build.py   (solo cache/store, nessuna richiesta)

Output (in ../public/data):
  themes/<tema>.json    le 3 card calcolate per ogni tema disponibile
  latest.json           il pacchetto del giorno (3 temi × 3 card)
  archive/<data>.json   copia del pacchetto, per l'archivio
  archive/index.json    elenco delle edizioni
  sources.json          stato delle fonti (per la pagina Metodo)
Dati normalizzati (ultimo dato valido) in store/<tema>.json, versionati nel repo.
"""
from __future__ import annotations

import json
import os
import sys
import tomllib
import traceback
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from istat.cards import build_cards
from istat.client import IstatClient, IstatError
from istat.sdmx import parse_csv
from istat.selection import pick

ROOT = Path(__file__).parent
OUT = ROOT.parent / "public" / "data"
STORE = ROOT / "store"
ROME = ZoneInfo("Europe/Rome")


def load_themes() -> list[dict]:
    themes = []
    for p in sorted((ROOT / "themes").glob("*.toml")):
        cfg = tomllib.loads(p.read_text(encoding="utf-8"))
        cfg.setdefault("id", p.stem)
        themes.append(cfg)
    return themes


def databrowser_url(flow: str) -> str:
    return f"https://esploradati.istat.it/databrowser/#/it/dw/categories/IT1,{flow},1.0"


def keep_columns(rows: list[dict]) -> list[dict]:
    drop = {"DATAFLOW", "STRUCTURE", "STRUCTURE_ID", "ACTION"}
    out = []
    for r in rows:
        out.append({k: v for k, v in r.items() if k not in drop and v not in (None, "") and (k.isupper())})
    return out


def fetch_theme(client: IstatClient, cfg: dict, today: date) -> tuple[dict, dict]:
    """Ritorna (dati per query, info stato). Usa lo store se il download fallisce."""
    store_p = STORE / f"{cfg['id']}.json"
    stored = json.loads(store_p.read_text(encoding="utf-8")) if store_p.exists() else None
    data: dict[str, list[dict]] = {}
    errors = []
    fetched_at = None
    for qname, q in cfg["queries"].items():
        flow = q.get("dataflow", cfg["dataflow"])
        params = {}
        if q.get("start"):
            params["startPeriod"] = q["start"]
        try:
            res = client.data_csv(flow, q["key"], params or None)
            rows = keep_columns(parse_csv(res.text))
            if not rows:
                raise IstatError("risposta senza osservazioni")
            data[qname] = rows
            ts = datetime.fromtimestamp(res.fetched_at, timezone.utc).astimezone(ROME).date().isoformat()
            fetched_at = max(fetched_at or ts, ts)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{qname}: {e}")
            print(f"  ! {cfg['id']}/{qname}: {e}", flush=True)
    status = "ok"
    if errors:
        if stored and all(q in stored["data"] for q in cfg["queries"]):
            data = {q: (data.get(q) or stored["data"][q]) for q in cfg["queries"]}
            fetched_at = stored["fetched"]
            status = "stale"
        else:
            return {}, {"status": "missing", "error": "; ".join(errors)[:500], "fetched": stored["fetched"] if stored else None, "updated": stored.get("updated") if stored else None}

    # data della novità: quando cambia l'ultimo periodo disponibile
    last_period = max(r["TIME_PERIOD"] for rows in data.values() for r in rows)
    updated = None
    if stored:
        updated = stored.get("updated")
        if status == "ok" and stored.get("last_period") != last_period:
            updated = today.isoformat()
    if status == "ok":
        STORE.mkdir(exist_ok=True)
        store_p.write_text(
            json.dumps({"fetched": fetched_at, "updated": updated, "last_period": last_period, "data": data}, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
    return data, {"status": status, "fetched": fetched_at, "updated": updated, "last_period": last_period, "error": "; ".join(errors)[:500] if errors else None}


def main() -> int:
    today = date.fromisoformat(os.environ["EDITION_DATE"]) if os.environ.get("EDITION_DATE") else datetime.now(ROME).date()
    themes = load_themes()
    client = IstatClient(ROOT / ".cache")
    (OUT / "themes").mkdir(parents=True, exist_ok=True)
    (OUT / "archive").mkdir(parents=True, exist_ok=True)

    print(f"Edizione {today} — {len(themes)} temi configurati", flush=True)
    all_data: dict[str, dict] = {}
    info: dict[str, dict] = {}
    for cfg in themes:
        print(f"• {cfg['id']} ({cfg['dataflow']})", flush=True)
        data, st = fetch_theme(client, cfg, today)
        info[cfg["id"]] = st
        if data:
            all_data[cfg["id"]] = data

    built: dict[str, dict] = {}
    for cfg in themes:
        if cfg["id"] not in all_data:
            continue
        st = info[cfg["id"]]
        source = {
            "dataflow": cfg["dataflow"],
            "name": cfg["name"],
            "url": databrowser_url(cfg["dataflow"]),
            "updated": st.get("updated"),
            "fetched": st["fetched"],
            "stale": st["status"] == "stale",
        }
        try:
            cards = build_cards(cfg, all_data[cfg["id"]], all_data, source, {c["id"]: c for c in themes})
        except Exception as e:  # noqa: BLE001 – un tema rotto non deve fermare gli altri
            traceback.print_exc()
            st["status"] = "missing"
            st["error"] = f"analisi fallita: {e}"
            continue
        if len(cards) < 3:
            st["status"] = "missing"
            st["error"] = f"solo {len(cards)} card valide"
            continue
        block = {"id": cfg["id"], "title": cfg["title"], "cards": cards[:3]}
        built[cfg["id"]] = block
        (OUT / "themes" / f"{cfg['id']}.json").write_text(json.dumps(block, ensure_ascii=False, indent=1), encoding="utf-8")

    # fonti
    sources = []
    for cfg in themes:
        st = info[cfg["id"]]
        sources.append({
            "theme": cfg["id"], "title": cfg["title"], "dataflow": cfg["dataflow"], "name": cfg["name"],
            "frequency": cfg.get("frequency", ""), "dimensions": cfg.get("dimensions", ""),
            "url": databrowser_url(cfg["dataflow"]),
            "updated": st.get("last_period"), "fetched": st.get("fetched"),
            "status": st["status"] if cfg["id"] in built or st["status"] == "missing" else "missing",
            "error": st.get("error"),
        })
    (OUT / "sources.json").write_text(json.dumps({"generated": today.isoformat(), "sources": sources}, ensure_ascii=False, indent=1), encoding="utf-8")

    if len(built) < 3:
        print(f"Solo {len(built)} temi disponibili: non genero il pacchetto del giorno (resta quello precedente).")
        return 0 if (OUT / "latest.json").exists() else 1

    # selezione del giorno
    def history(d: date) -> list[str] | None:
        p = OUT / "archive" / f"{d.isoformat()}.json"
        if p.exists():
            return [t["id"] for t in json.loads(p.read_text(encoding="utf-8"))["themes"]]
        return None

    def fresh(t: str, d: date) -> bool:
        u = info.get(t, {}).get("updated")
        return bool(u) and 0 <= (d - date.fromisoformat(u)).days <= 10

    chosen = pick(today, built.keys(), history, fresh)
    notes = []
    stale = [built[t]["title"] for t in chosen if info[t]["status"] == "stale"]
    if stale:
        notes.append("Download non riuscito oggi per: " + ", ".join(stale) + ". Mostriamo l'ultimo dato valido, con la sua data di aggiornamento.")
    pkg = {
        "date": today.isoformat(),
        "generated": datetime.now(ROME).isoformat(timespec="seconds"),
        "themes": [dict(built[t], color=i) for i, t in enumerate(chosen)],
        "notes": notes,
    }
    js = json.dumps(pkg, ensure_ascii=False, separators=(",", ":"))
    (OUT / "latest.json").write_text(js, encoding="utf-8")
    (OUT / "archive" / f"{today.isoformat()}.json").write_text(js, encoding="utf-8")

    index = []
    for p in sorted((OUT / "archive").glob("????-??-??.json"), reverse=True):
        d = json.loads(p.read_text(encoding="utf-8"))
        index.append({"date": d["date"], "themes": [t["title"] for t in d["themes"]], "headline": d["themes"][0]["cards"][0]["title"]})
    (OUT / "archive" / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Temi del giorno: {', '.join(chosen)} — richieste HTTP: {client.requests_made}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
