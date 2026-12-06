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

import csv
import io
import json
import os
import re
import sys
import tomllib
import traceback
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from istat.cards import build_cards
from istat.client import IstatClient, IstatError, IstatUnavailable
from istat.metadata import MetadataError, MetadataStore
from istat.sdmx import parse_csv
from istat.regions import AUTONOMOUS, REGION_CODES
from istat.selection import pick
from istat.store import DataStore, QueryResult, Rejected, normalize, validate

ROOT = Path(__file__).parent
OUT = ROOT.parent / "public" / "data"
STORE = ROOT / "store"
META = ROOT / "meta"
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


# una query scaricata oggi (ora italiana) da meno di FRESH_HOURS ore non si riscarica (ripresa dopo un'interruzione)
FRESH_HOURS = float(os.environ.get("ISTAT_FRESH_HOURS", "4"))
# oltre questo ritardo (in mesi) dell'ultimo periodo rispetto all'edizione il dato è "vecchio"
OLD_AFTER_MONTHS = {"M": 6, "Q": 9, "S": 15, "A": 30}


def period_month(p: str) -> tuple[int, int]:
    """Ultimo mese coperto da un periodo SDMX (2024, 2024-03, 2024-Q2, 2024-S1, 2024-M03)."""
    y = int(p[:4])
    rest = p[5:].upper()
    if not rest:
        return y, 12
    if rest.startswith("Q"):
        return y, int(rest[1:]) * 3
    if rest.startswith("S"):
        return y, int(rest[1:]) * 6
    if rest.startswith("M"):
        return y, int(rest[1:])
    return y, int(rest[:2])


def lag_months(last_period: str, today: date) -> int:
    y, m = period_month(last_period)
    return (today.year - y) * 12 + today.month - m


EDITION_RE = re.compile(r"(\d{4})M(\d{1,2})G(\d{1,2})")


def latest_code(meta: MetadataStore, flow: str, st: dict, dim: str) -> str:
    """Codice più recente di una dimensione "edizione" (formato ISTAT AAAAMmGg, es. 2026M12G2, o AAAA),
    ordinato per data e non alfabeticamente, fra i valori disponibili del dataflow."""
    # le edizioni cambiano a ogni comunicato ISTAT: disponibilità ricontrollata ogni giorno
    av = meta.availability(flow, st, max_age=20 * 3600) or {}
    codes = (av.get("values") or {}).get(dim) or []
    dated = [(tuple(map(int, m.groups())), c) for c in codes if (m := EDITION_RE.fullmatch(c))]
    if not dated:  # edizioni annuali (es. BES: "2026")
        dated = [((int(c), 0, 0), c) for c in codes if re.fullmatch(r"\d{4}", c)]
    if not dated:
        raise MetadataError(f"{flow}: nessun codice {dim} disponibile in formato AAAAMmGg o AAAA")
    return max(dated)[1]


def region_codes(meta: MetadataStore, flow: str, st: dict, dim: str) -> list[str]:
    av = meta.availability(flow, st) or {}
    codes = set((av.get("values") or {}).get(dim) or [])
    regs = sorted(c for c in codes if c in REGION_CODES)
    if not any(REGION_CODES[c][0] == "trentino-south-tyrol" for c in regs):
        regs += sorted(c for c in codes if c in AUTONOMOUS)
    if len(regs) < 18:
        raise MetadataError(f"{flow}: solo {len(regs)} codici regionali disponibili in {dim}")
    return (["IT"] if "IT" in codes else []) + regs


def resolve_query(meta: MetadataStore, cfg: dict, q: dict) -> tuple[dict, dict, list[str] | None]:
    """(richiesta, provenienza, dimensioni DSD). La chiave è costruita dai filtri per
    dimensione e verificata sulle codelist; `key` esplicita resta possibile."""
    flow = q.get("dataflow", cfg["dataflow"])
    params = {}
    if q.get("start"):
        params["startPeriod"] = str(q["start"])
    if q.get("end"):
        params["endPeriod"] = str(q["end"])
    prov: dict = {"dataflow": flow}
    dims = None
    try:
        f = meta.flow(flow)
        st = meta.structure(f["dsd"], f.get("dsd_version"))
        dims = [d["id"] for d in st["dimensions"]]
        prov.update({"dataflow_version": f.get("version"), "agency": f.get("agency"), "name": f.get("name"),
                     "dsd": f["dsd"], "dsd_version": st.get("version")})
        filters = dict(q.get("filters", {}))
        for dim, val in list(filters.items()):
            if val == "@regioni":  # regioni (o province autonome) disponibili nel dataflow + Italia
                filters[dim] = region_codes(meta, flow, st, dim)
        for dim in q.get("latest", []):  # es. EDITION: l'edizione più recente fra quelle disponibili
            filters[dim] = latest_code(meta, flow, st, dim)
        key = q["key"] if "key" in q else meta.build_key(flow, filters)
    except IstatUnavailable:
        if "key" not in q:
            raise MetadataError(f"{flow}: metadati non disponibili, impossibile costruire la chiave dai filtri") from None
        key = q["key"]
    return {"dataflow": flow, "key": key, "params": params}, prov, dims


def fetch_query(client: IstatClient, meta: MetadataStore, ds: DataStore, cfg: dict, qname: str, q: dict) -> QueryResult:
    rec = ds.load(cfg["id"], qname)
    try:
        request, prov, dims = resolve_query(meta, cfg, q)
    except MetadataError as e:
        # chiave non costruibile: si usa la versione salvata solo se la richiesta è quella
        if rec:
            return QueryResult(rec["rows"], rec, "cached", f"metadati: {e}")
        return QueryResult([], {}, "error", f"metadati: {e}")
    if ds.is_fresh(rec, request, FRESH_HOURS):
        return QueryResult(rec["rows"], rec, "fresh")
    try:
        res = client.data_csv(request["dataflow"], request["key"], request["params"] or None, ttl=FRESH_HOURS * 3600)
        parsed = parse_csv(res.text)
        total = sum(1 for _ in csv.DictReader(io.StringIO(res.text.lstrip("﻿"))))
        rows = normalize(parsed, dims or sorted({k for r in parsed for k in r if k.isupper() and k not in ("TIME_PERIOD", "OBS_VALUE")}))
        validate(rows, rec, ["TIME_PERIOD", "OBS_VALUE"])
    except (IstatError, Rejected, ValueError, KeyError) as e:
        status = "cached" if rec else "missing"
        return QueryResult(rec["rows"] if rec else [], rec or {}, status, str(e)[:300])
    prov = {**prov, "url": res.url, "observations_in_response": total, "missing_values_dropped": total - len(parsed)}
    old_hash = (rec or {}).get("hash")
    new = ds.save(cfg["id"], qname, rows, request, prov, res.fetched_at)
    changed = bool(rec) and rec["summary"].get("last_period") != new["summary"]["last_period"]
    return QueryResult(rows, new, "unchanged" if old_hash == new["hash"] else "updated", changed_period=changed)


def fetch_theme(client: IstatClient, meta: MetadataStore, ds: DataStore, cfg: dict, today: date) -> tuple[dict, dict]:
    """Ritorna (dati per query, stato della fonte).

    Stati: ok (dati validi e recenti), stale (download fallito: ultima versione valida),
    old (dati validi ma l'ultimo periodo è molto indietro), missing (mai acquisiti),
    error (configurazione o metadati non validi)."""
    data: dict[str, list[dict]] = {}
    errors, records, statuses = [], [], []
    for qname, q in cfg["queries"].items():
        r = fetch_query(client, meta, ds, cfg, qname, q)
        statuses.append(r.status)
        if r.error:
            errors.append(f"{qname}: {r.error}")
            print(f"  ! {cfg['id']}/{qname}: {r.error}", flush=True)
        else:
            print(f"  {r.status} {cfg['id']}/{qname}: {len(r.rows)} osservazioni, ultimo periodo {r.record['summary']['last_period']}", flush=True)
        if r.rows:
            data[qname] = r.rows
            records.append(r.record)
    err = "; ".join(errors)[:500] or None
    if len(data) < len(cfg["queries"]):
        st = "error" if "error" in statuses else "missing"
        last = max((x["fetched_at"] for x in records), default=None)
        return {}, {"status": st, "error": err, "fetched": last[:10] if last else None, "updated": None, "last_period": None}

    last_period = max(x["summary"]["last_period"] for x in records)
    fetched = max(x["fetched_at"] for x in records)
    seen = [x["new_period_seen"] for x in records if x.get("new_period_seen")]
    status = "stale" if "cached" in statuses else "ok"
    freq = cfg.get("freq", "A")
    if status == "ok" and lag_months(last_period, today) > OLD_AFTER_MONTHS.get(freq, 30):
        status = "old"
    main_rec = records[0]
    obs_last = main_rec["summary"].get("obs_status_last_period", [])
    flags = obs_labels(meta, cfg["dataflow"])
    return data, {
        "status": status, "error": err,
        "fetched": datetime.fromisoformat(fetched).astimezone(ROME).date().isoformat(),
        "updated": max(seen) if seen else None,
        "last_period": last_period,
        # provvisorio: codici OBS_STATUS la cui descrizione ISTAT (CL_FLAG) contiene "provvisorio"
        "provisional": any("provvisori" in flags.get(c, "").lower() for c in obs_last),
        "obs_status": [{"code": c, "label": flags.get(c)} for c in obs_last],
        "estimated": any("stimat" in flags.get(c, "").lower() for c in obs_last),
        "unit_measure": main_rec["summary"].get("unit_measure", []),
        "unit_mult": main_rec["summary"].get("unit_mult", []),
        "provenance": [dict(x["provenance"], query=q, rows=x["summary"]["rows"], hash=x["hash"], fetched_at=x["fetched_at"])
                       for q, x in zip(cfg["queries"], records)],
    }


def _labels(meta: MetadataStore, flow: str, *dims: str) -> dict[str, str]:
    for dim in dims:
        try:
            lab = meta.labels(flow, dim)
        except (MetadataError, IstatUnavailable):
            lab = {}
        if lab:
            return lab
    return {}


def obs_labels(meta: MetadataStore, flow: str) -> dict[str, str]:
    return _labels(meta, flow, "OBS_STATUS")


def unit_label(meta: MetadataStore, flow: str, codes: list[str]) -> str | None:
    if not codes:
        return None
    lab = _labels(meta, flow, "UNIT_MEAS", "UNIT_MEASURE")
    return ", ".join(lab.get(c, c) for c in codes)


def main() -> int:
    today = date.fromisoformat(os.environ["EDITION_DATE"]) if os.environ.get("EDITION_DATE") else datetime.now(ROME).date()
    themes = load_themes()
    client = IstatClient(ROOT / ".cache")
    meta = MetadataStore(META, client)
    ds = DataStore(STORE)
    (OUT / "themes").mkdir(parents=True, exist_ok=True)
    (OUT / "archive").mkdir(parents=True, exist_ok=True)

    print(f"Edizione {today} — {len(themes)} temi configurati", flush=True)
    all_data: dict[str, dict] = {}
    info: dict[str, dict] = {}
    for cfg in themes:
        print(f"• {cfg['id']} ({cfg['dataflow']})", flush=True)
        data, st = fetch_theme(client, meta, ds, cfg, today)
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
            "status": st["status"],
            "last_period": st.get("last_period"),
            "provisional": st.get("provisional", False),
            "estimated": st.get("estimated", False),
            "unit": unit_label(meta, cfg["dataflow"], st.get("unit_measure", [])),
        }
        try:
            # fonte per query: una card che usa un altro dataflow cita quello
            qsrc = {}
            for prov in st.get("provenance", []):
                if prov["dataflow"] != cfg["dataflow"]:
                    qsrc[prov["query"]] = {**source, "dataflow": prov["dataflow"], "name": prov.get("name") or prov["dataflow"],
                                           "url": databrowser_url(prov["dataflow"])}
            cards = build_cards(cfg, all_data[cfg["id"]], all_data, source, {c["id"]: c for c in themes}, qsrc)
        except Exception as e:  # noqa: BLE001 – un tema rotto non deve fermare gli altri
            traceback.print_exc()
            st["status"] = "error"
            st["error"] = f"analisi fallita: {e}"
            continue
        if len(cards) < 3:
            st["status"] = "error"
            st["error"] = f"solo {len(cards)} card valide"
            continue
        block = {"id": cfg["id"], "title": cfg["title"], "category": cfg.get("categoria"), "cards": cards[:3]}
        built[cfg["id"]] = block
        (OUT / "themes" / f"{cfg['id']}.json").write_text(json.dumps(block, ensure_ascii=False, indent=1), encoding="utf-8")

    # niente file di temi non costruiti oggi: una pagina non deve mostrare card vecchie
    for old in (OUT / "themes").glob("*.json"):
        if old.stem not in built:
            old.unlink()

    # fonti
    sources = []
    for cfg in themes:
        st = info[cfg["id"]]
        sources.append({
            "theme": cfg["id"], "title": cfg["title"], "category": cfg.get("categoria"), "dataflow": cfg["dataflow"], "name": cfg["name"],
            "frequency": cfg.get("frequency", ""), "dimensions": cfg.get("dimensions", ""),
            "url": databrowser_url(cfg["dataflow"]),
            "updated": st.get("last_period"), "fetched": st.get("fetched"), "new_data_seen": st.get("updated"),
            "status": st["status"], "error": st.get("error"), "provisional": st.get("provisional", False),
            "estimated": st.get("estimated", False),
            "obs_status": st.get("obs_status", []), "unit": unit_label(meta, cfg["dataflow"], st.get("unit_measure", [])),
            "unit_mult": st.get("unit_mult", []), "provenance": st.get("provenance", []),
        })
    (OUT / "sources.json").write_text(json.dumps({"generated": today.isoformat(), "requests": client.requests_made,
                                                  "istat_unavailable": client.disabled_reason, "sources": sources}, ensure_ascii=False, indent=1), encoding="utf-8")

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

    # area = categoria del tema; famiglia = chiave `famiglia` del tema o stesso dataflow principale di un altro tema
    flows = {cfg["id"]: cfg["dataflow"] for cfg in themes}
    shared = {f for f in flows.values() if list(flows.values()).count(f) > 1}
    cats = {cfg["id"]: cfg.get("categoria") for cfg in themes}
    fams = {cfg["id"]: cfg.get("famiglia") for cfg in themes}
    chosen = pick(today, built.keys(), history, fresh,
                  area=lambda t: cats.get(t), family=lambda t: fams.get(t) or (flows.get(t) if flows.get(t) in shared else None))
    notes = []
    stale = [built[t]["title"] for t in chosen if info[t]["status"] == "stale"]
    if stale:
        notes.append("Download non riuscito oggi per: " + ", ".join(stale) + ". Mostriamo l'ultimo dato valido, con la sua data di aggiornamento.")
    old = [built[t]["title"] for t in chosen if info[t]["status"] == "old"]
    if old:
        notes.append("Dati non recenti per: " + ", ".join(old) + ". ISTAT non ha ancora pubblicato periodi più nuovi.")
    prov = [built[t]["title"] for t in chosen if info[t].get("provisional")]
    if prov:
        notes.append("Dati provvisori nell'ultimo periodo (segnalati da ISTAT in OBS_STATUS) per: " + ", ".join(prov) + ".")
    est = [built[t]["title"] for t in chosen if info[t].get("estimated")]
    if est:
        notes.append("Dati stimati da ISTAT nell'ultimo periodo (OBS_STATUS) per: " + ", ".join(est) + ".")
    def lead_order(ids: list[str]) -> list[list[dict]]:
        """Card in apertura (la prima di ogni tema, quella in grande in home): tipi diversi
        fra i tre temi e, se possibile, diversi da quelli di ieri. Le card restano le stesse."""
        y = OUT / "archive" / f"{(today - timedelta(days=1)).isoformat()}.json"
        yday = {t["cards"][0]["perspective"] for t in json.loads(y.read_text(encoding="utf-8"))["themes"]} if y.exists() else set()
        used: set[str] = set()
        out = []
        for t in ids:
            cards = built[t]["cards"]
            i = min(range(len(cards)), key=lambda k: (cards[k]["perspective"] in used, cards[k]["perspective"] in yday, k))
            used.add(cards[i]["perspective"])
            out.append([cards[i]] + cards[:i] + cards[i + 1:])
        return out

    pkg = {
        "date": today.isoformat(),
        "generated": datetime.now(ROME).isoformat(timespec="seconds"),
        "themes": [dict(built[t], color=i, cards=c) for i, (t, c) in enumerate(zip(chosen, lead_order(chosen)))],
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
