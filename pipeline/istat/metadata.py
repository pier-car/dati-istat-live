"""Metadati SDMX persistenti (pipeline/meta/), con aggiornamento solo se scaduti.

Struttura su disco (versionata nel repository):
  meta/dataflows.json            catalogo dei dataflow (id, versione, nome, DSD)
  meta/structures/<DSD>.json     DSD: dimensioni (ordinate), tempo, attributi, misura
  meta/codelists/<CL>.json       codici con descrizione italiana e codice padre
  meta/concepts/<CS>.json        concept scheme
  meta/availability/<flow>.json  codici effettivamente disponibili (availableconstraint
                                 o, se l'endpoint non risponde, campione di dati)
Ogni file ha `_meta` = {fetched_at, url, version, method}. Un errore di rete non
sovrascrive mai un file valido: si continua con quello che c'è.
"""
from __future__ import annotations

import calendar
import json
import time
from pathlib import Path

from .client import ACCEPT_CSV, IstatClient, IstatError, IstatUnavailable
from .sdmx import parse_available, parse_codelists, parse_conceptschemes, parse_csv, parse_dataflows, parse_datastructure

DAY = 86400
TTL = {"dataflows": 7 * DAY, "structures": 30 * DAY, "codelists": 30 * DAY, "concepts": 30 * DAY, "availability": 7 * DAY}
TERRITORY_DIMS = ("REF_AREA", "ITTER107", "TERRITORIO")


class MetadataError(RuntimeError):
    pass


def _iso(ts: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


class MetadataStore:
    def __init__(self, root: Path, client: IstatClient | None):
        self.root = Path(root)
        self.client = client
        for sub in ("structures", "codelists", "concepts", "availability"):
            (self.root / sub).mkdir(parents=True, exist_ok=True)
        self.errors: list[str] = []

    # ------------------------------------------------------------- utilità
    def _path(self, kind: str, ident: str | None = None) -> Path:
        return self.root / (f"{kind}.json" if ident is None else f"{kind}/{ident}.json")

    def _load(self, kind: str, ident: str | None = None) -> dict | None:
        p = self._path(kind, ident)
        if not p.exists():
            return None
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return None

    def _save(self, kind: str, ident: str | None, payload: dict, url: str, fetched_at: float, version: str | None = None, method: str = "api") -> dict:
        payload = {"_meta": {"fetched_at": _iso(fetched_at), "url": url, "version": version, "method": method}, **payload}
        p = self._path(kind, ident)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(p)
        return payload

    def _fresh(self, doc: dict | None, kind: str, max_age: float | None = None) -> bool:
        if not doc:
            return False
        ts = calendar.timegm(time.strptime(doc["_meta"]["fetched_at"], "%Y-%m-%dT%H:%M:%SZ"))
        return time.time() - ts < (TTL[kind] if max_age is None else max_age)

    def _need_client(self) -> IstatClient:
        if self.client is None:
            raise IstatUnavailable("nessun client: solo metadati già salvati")
        return self.client

    # ------------------------------------------------------------ dataflow
    def dataflows(self, refresh: bool = False) -> dict[str, dict]:
        doc = self._load("dataflows")
        if doc and (self._fresh(doc, "dataflows") and not refresh):
            return {f["id"]: f for f in doc["dataflows"]}
        try:
            res = self._need_client().dataflows()
            flows = sorted(parse_dataflows(res.text), key=lambda f: f["id"])
            if len(flows) < 100:  # risposta anomala: non sostituisce il catalogo valido
                raise MetadataError(f"catalogo sospetto: solo {len(flows)} dataflow")
            doc = self._save("dataflows", None, {"count": len(flows), "dataflows": flows}, res.url, res.fetched_at)
        except (IstatError, MetadataError) as e:
            if not doc:
                raise
            self.errors.append(f"catalogo dataflow non aggiornato: {e}")
        return {f["id"]: f for f in doc["dataflows"]}

    def flow(self, flow_id: str) -> dict:
        flows = self.dataflows()
        if flow_id not in flows:
            raise MetadataError(f"dataflow {flow_id} non presente nel catalogo ISTAT")
        return flows[flow_id]

    # ------------------------------------------------------------------ DSD
    def structure(self, dsd_id: str, version: str | None = None) -> dict:
        doc = self._load("structures", dsd_id)
        if self._fresh(doc, "structures") and (not version or doc["_meta"]["version"] == version):
            return doc
        try:
            res = self._need_client().datastructure(dsd_id, version or "latest")
            st = parse_datastructure(res.text)
            if not st["dimensions"]:
                raise MetadataError(f"DSD {dsd_id} senza dimensioni")
            return self._save("structures", dsd_id, st, res.url, res.fetched_at, st["version"])
        except (IstatError, MetadataError, ValueError) as e:
            if doc:
                self.errors.append(f"DSD {dsd_id} non aggiornata: {e}")
                return doc
            raise MetadataError(f"DSD {dsd_id} non disponibile: {e}") from e

    def codelist(self, ref: dict) -> dict | None:
        cid = ref["id"]
        doc = self._load("codelists", cid)
        if self._fresh(doc, "codelists"):
            return doc
        try:
            res = self._need_client().codelist(cid, ref.get("agency") or "IT1", ref.get("version") or "latest")
            cls = parse_codelists(res.text)
            if cid not in cls or not cls[cid]["codes"]:
                raise MetadataError(f"codelist {cid} vuota")
            return self._save("codelists", cid, cls[cid], res.url, res.fetched_at, cls[cid]["version"])
        except (IstatError, MetadataError, ValueError) as e:
            self.errors.append(f"codelist {cid}: {e}")
            return doc

    def concepts(self, ref: dict) -> dict | None:
        sid = ref.get("scheme")
        if not sid:
            return None
        doc = self._load("concepts", sid)
        if self._fresh(doc, "concepts"):
            return doc
        try:
            res = self._need_client().conceptscheme(sid, ref.get("agency") or "IT1", ref.get("version") or "latest")
            cs = parse_conceptschemes(res.text)
            if sid not in cs:
                raise MetadataError(f"concept scheme {sid} assente")
            return self._save("concepts", sid, cs[sid], res.url, res.fetched_at, cs[sid]["version"])
        except (IstatError, MetadataError, ValueError) as e:
            self.errors.append(f"concept scheme {sid}: {e}")
            return doc

    # ---------------------------------------------------------- disponibilità
    def availability(self, flow_id: str, structure: dict, max_age: float | None = None) -> dict | None:
        """Codici disponibili. Prima availableconstraint (limitato all'Italia se il dataset
        ha una dimensione territoriale, per evitare i timeout), poi un campione di dati
        con lastNObservations=1 limitato all'Italia e a due regioni."""
        doc = self._load("availability", flow_id)
        if self._fresh(doc, "availability", max_age) or (doc and self.client is None):
            return doc
        dims = [d["id"] for d in structure["dimensions"]]
        terr = next((i for i, d in enumerate(dims) if d in TERRITORY_DIMS), None)
        client = self._need_client()
        try:
            key = "all" if terr is None else ".".join("IT" if i == terr else "" for i in range(len(dims)))
            res = client.available(flow_id, key)
            av = parse_available(res.text)
            if not av["values"]:
                raise MetadataError("availableconstraint senza valori")
            return self._save("availability", flow_id, {**av, "key": key}, res.url, res.fetched_at, method="availableconstraint")
        except IstatUnavailable:
            return doc
        except (IstatError, MetadataError, ValueError) as e:
            self.errors.append(f"availableconstraint {flow_id}: {e}")
        try:
            key = "all" if terr is None else ".".join("IT+ITC1+ITF3" if i == terr else "" for i in range(len(dims)))
            res = client.get(f"data/{flow_id}/{key}", ACCEPT_CSV, {"lastNObservations": "1"}, ttl=7 * DAY)
            rows = parse_csv(res.text)
            if not rows:
                raise MetadataError("campione senza osservazioni")
            values = {d: sorted({r[d] for r in rows if r.get(d)}) for d in dims if d in rows[0]}
            periods = sorted({r["TIME_PERIOD"] for r in rows})
            sample = {"values": values, "time_range": {"last_periods": periods[-5:]}, "series_count": len(rows), "key": key,
                      "partial": terr is not None, "attributes_seen": sorted(c for c in rows[0] if c not in dims and c not in ("DATAFLOW", "TIME_PERIOD", "OBS_VALUE"))}
            return self._save("availability", flow_id, sample, res.url, res.fetched_at, method="campione lastNObservations=1")
        except IstatUnavailable:
            return doc
        except (IstatError, MetadataError, ValueError) as e:
            self.errors.append(f"campione dati {flow_id}: {e}")
            return doc

    # ------------------------------------------------------- vista risolta
    def describe(self, flow_id: str, with_availability: bool = True) -> dict:
        """Dataflow + DSD + concetti + codelist (solo codici disponibili, se noti)."""
        f = self.flow(flow_id)
        st = self.structure(f["dsd"], f.get("dsd_version"))
        av = self.availability(flow_id, st) if with_availability else self._load("availability", flow_id)
        dims = []
        for d in st["dimensions"]:
            cs = self.concepts(d["concept"]) if d.get("concept") else None
            cl = self.codelist(d["codelist"]) if d.get("codelist") else None
            avail = (av or {}).get("values", {}).get(d["id"])
            codes = cl["codes"] if cl else {}
            shown = avail if avail is not None else list(codes)[:60]
            dims.append({
                "id": d["id"], "position": d["position"],
                "concept": (cs or {}).get("concepts", {}).get(d["concept"]["id"], "") if d.get("concept") else "",
                "codelist": d["codelist"]["id"] if d.get("codelist") else None,
                "n_codes": len(codes), "n_available": len(avail) if avail is not None else None,
                "codes": {c: (codes.get(c) or {}).get("name", "(non in codelist)") for c in shown},
            })
        attrs = []
        for a in st["attributes"]:
            cl = self.codelist(a["codelist"]) if a.get("codelist") else None
            attrs.append({"id": a["id"], "assignment": a.get("assignment"), "attached_to": a.get("attached_to"),
                          "codelist": a["codelist"]["id"] if a.get("codelist") else None,
                          "codes": {k: v["name"] for k, v in list((cl or {}).get("codes", {}).items())[:40]}})
        return {"flow": f, "dsd": {"id": st["id"], "version": st["version"]}, "dimensions": dims, "attributes": attrs,
                "measure": (st.get("measure") or {}).get("id"), "time_dimension": (st.get("time_dimension") or {}).get("id"),
                "availability": {k: v for k, v in (av or {}).items() if k != "values"}}

    # ------------------------------------------------------------- chiavi
    def build_key(self, flow_id: str, filters: dict[str, str | list[str]]) -> str:
        """Chiave SDMX nell'ordine delle dimensioni della DSD. Ogni codice viene
        verificato sulla codelist: un codice inesistente è un errore (niente invenzioni)."""
        f = self.flow(flow_id)
        st = self.structure(f["dsd"], f.get("dsd_version"))
        ids = [d["id"] for d in st["dimensions"]]
        unknown = set(filters) - set(ids)
        if unknown:
            raise MetadataError(f"{flow_id}: dimensioni inesistenti {sorted(unknown)} (DSD: {ids})")
        parts = []
        for d in st["dimensions"]:
            v = filters.get(d["id"])
            if v is None or v == "":
                parts.append("")
                continue
            codes = [v] if isinstance(v, str) else list(v)
            cl = self.codelist(d["codelist"]) if d.get("codelist") else None
            if cl:
                bad = [c for c in codes if c not in cl["codes"]]
                if bad:
                    raise MetadataError(f"{flow_id}: codici {bad} non presenti nella codelist {d['codelist']['id']} di {d['id']}")
            parts.append("+".join(codes))
        return ".".join(parts)

    def labels(self, flow_id: str, dim: str) -> dict[str, str]:
        f = self.flow(flow_id)
        st = self.structure(f["dsd"], f.get("dsd_version"))
        d = next((x for x in st["dimensions"] + st["attributes"] if x["id"] == dim), None)
        if not d or not d.get("codelist"):
            return {}
        cl = self._load("codelists", d["codelist"]["id"])
        return {k: v["name"] for k, v in (cl or {}).get("codes", {}).items()}
