"""Parsing dei messaggi SDMX-ML 2.1 (strutture) e SDMX-CSV 1.0 (dati).

Le strutture vengono lette seguendo i riferimenti (<Ref>) degli artefatti
originali: dimensione -> concetto (ConceptIdentity) e codelist
(LocalRepresentation/Enumeration). Non si assume alcun ordine o nome fisso
delle dimensioni: l'ordine è quello dichiarato da `position` nella DSD.
"""
from __future__ import annotations

import csv
import io
import xml.etree.ElementTree as ET

NS = {
    "mes": "http://www.sdmx.org/resources/sdmxml/schemas/v2_1/message",
    "str": "http://www.sdmx.org/resources/sdmxml/schemas/v2_1/structure",
    "com": "http://www.sdmx.org/resources/sdmxml/schemas/v2_1/common",
}
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
S = "{%s}" % NS["str"]
C = "{%s}" % NS["com"]


def _root(xml_text: str) -> ET.Element:
    return ET.fromstring(xml_text.encode("utf-8"))


def _names(el: ET.Element, tag: str = "Name") -> dict[str, str]:
    return {n.get(XML_LANG, ""): (n.text or "").strip() for n in el.findall(f"com:{tag}", NS)}


def _it(names: dict[str, str]) -> str:
    """Descrizione italiana se presente, altrimenti inglese, altrimenti la prima disponibile."""
    return names.get("it") or names.get("en") or next(iter(names.values()), "")


def _ref(el: ET.Element | None) -> dict | None:
    if el is None:
        return None
    r = el.find("Ref")
    if r is None:  # alcuni server qualificano Ref con un namespace
        r = next((c for c in el if c.tag.endswith("Ref")), None)
    return dict(r.attrib) if r is not None else None


# ----------------------------------------------------------------- dataflow
def parse_dataflows(xml_text: str) -> list[dict]:
    out = []
    for df in _root(xml_text).iter(f"{S}Dataflow"):
        ref = _ref(df.find("str:Structure", NS))
        names = _names(df)
        out.append({
            "id": df.get("id"),
            "version": df.get("version"),
            "agency": df.get("agencyID"),
            "name": _it(names),
            "name_en": names.get("en", ""),
            "dsd": ref.get("id") if ref else None,
            "dsd_agency": ref.get("agencyID") if ref else None,
            "dsd_version": ref.get("version") if ref else None,
        })
    return out


# ---------------------------------------------------------------------- DSD
def _component(el: ET.Element, kind: str) -> dict:
    concept = _ref(el.find("str:ConceptIdentity", NS))
    enum = _ref(el.find("str:LocalRepresentation/str:Enumeration", NS))
    fmt = el.find("str:LocalRepresentation/str:TextFormat", NS)
    comp = {
        "id": el.get("id"),
        "kind": kind,
        "concept": {"id": concept.get("id"), "scheme": concept.get("maintainableParentID"), "agency": concept.get("agencyID"),
                    "version": concept.get("maintainableParentVersion")} if concept else None,
        "codelist": {"id": enum.get("id"), "agency": enum.get("agencyID"), "version": enum.get("version")} if enum else None,
        "text_format": fmt.get("textType") if fmt is not None else None,
    }
    if el.get("position"):
        comp["position"] = int(el.get("position"))
    if kind == "attribute":
        comp["assignment"] = el.get("assignmentStatus")
        rel = el.find("str:AttributeRelationship", NS)
        if rel is not None:
            if rel.find("str:PrimaryMeasure", NS) is not None:
                comp["attached_to"] = "observation"
            elif rel.find("str:Dimension", NS) is not None:
                comp["attached_to"] = [(_ref(d) or {}).get("id") for d in rel.findall("str:Dimension", NS)]
            elif rel.find("str:None", NS) is not None:
                comp["attached_to"] = "dataset"
    return comp


def parse_datastructure(xml_text: str) -> dict:
    """{id, version, name, dimensions[...ordinate per position], time_dimension, attributes, measure}."""
    root = _root(xml_text)
    dsd = next(root.iter(f"{S}DataStructure"), None)
    if dsd is None:
        raise ValueError("nessuna DataStructure nel messaggio")
    dl = next(dsd.iter(f"{S}DimensionList"), None)
    if dl is None:
        raise ValueError("DSD senza DimensionList")
    # solo i figli diretti: dentro AttributeRelationship compaiono altri <str:Dimension> (riferimenti)
    dims = [_component(d, "dimension") for d in dl.findall("str:Dimension", NS)]
    for i, d in enumerate(dims):
        d.setdefault("position", i + 1)
    dims.sort(key=lambda d: d["position"])
    td = dl.find("str:TimeDimension", NS)
    al = next(dsd.iter(f"{S}AttributeList"), None)
    attrs = [_component(a, "attribute") for a in al.findall("str:Attribute", NS)] if al is not None else []
    ml = next(dsd.iter(f"{S}MeasureList"), None)
    pm = ml.find("str:PrimaryMeasure", NS) if ml is not None else None
    return {
        "id": dsd.get("id"),
        "agency": dsd.get("agencyID"),
        "version": dsd.get("version"),
        "name": _it(_names(dsd)),
        "dimensions": dims,
        "time_dimension": _component(td, "time") if td is not None else None,
        "attributes": attrs,
        "measure": _component(pm, "measure") if pm is not None else None,
    }


# ----------------------------------------------------------- codelist/concetti
def parse_codelists(xml_text: str) -> dict[str, dict]:
    """{id: {agency, version, name, codes: {code: {name, parent}}}}"""
    out = {}
    for cl in _root(xml_text).iter(f"{S}Codelist"):
        codes = {}
        for c in cl.findall("str:Code", NS):
            parent = _ref(c.find("str:Parent", NS))
            codes[c.get("id")] = {"name": _it(_names(c)), **({"parent": parent["id"]} if parent else {})}
        out[cl.get("id")] = {"agency": cl.get("agencyID"), "version": cl.get("version"), "name": _it(_names(cl)), "codes": codes}
    return out


def parse_conceptschemes(xml_text: str) -> dict[str, dict]:
    out = {}
    for cs in _root(xml_text).iter(f"{S}ConceptScheme"):
        out[cs.get("id")] = {
            "agency": cs.get("agencyID"), "version": cs.get("version"), "name": _it(_names(cs)),
            "concepts": {c.get("id"): _it(_names(c)) for c in cs.findall("str:Concept", NS)},
        }
    return out


def parse_available(xml_text: str) -> dict:
    """ContentConstraint (availableconstraint): codi disponibili per dimensione e intervallo temporale."""
    root = _root(xml_text)
    values: dict[str, list[str]] = {}
    time_range: dict[str, str] = {}
    for kv in root.iter(f"{C}KeyValue"):
        vals = [v.text for v in kv.findall("com:Value", NS) if v.text]
        if vals:
            values[kv.get("id")] = vals
        tr = kv.find("com:TimeRange", NS)
        if tr is not None:
            st, en = tr.find("com:StartPeriod", NS), tr.find("com:EndPeriod", NS)
            if st is not None:
                time_range["start"] = (st.text or "")[:10]
            if en is not None:
                time_range["end"] = (en.text or "")[:10]
    series = None
    for a in root.iter(f"{C}Annotation"):
        t = a.find("com:AnnotationTitle", NS)
        if a.findtext("com:AnnotationType", namespaces=NS) == "sdmx_metrics" and t is not None and (t.text or "").isdigit():
            series = int(t.text)
    return {"values": values, "time_range": time_range, "series_count": series}


# --------------------------------------------------------------------- dati
MISSING = {"", "NaN", "nan", ".", "..", "-", ":"}


def parse_csv(text: str) -> list[dict]:
    """SDMX-CSV: una riga per osservazione. Le osservazioni senza valore numerico
    (valori mancanti, riservati, non disponibili) vengono scartate, non azzerate."""
    text = text.lstrip("﻿")
    reader = csv.DictReader(io.StringIO(text))
    rows = []
    for r in reader:
        v = (r.get("OBS_VALUE") or "").strip()
        if v in MISSING:
            continue
        try:
            r["OBS_VALUE"] = float(v.replace(",", "."))
        except ValueError:
            continue
        rows.append(r)
    return rows


def csv_columns(text: str) -> list[str]:
    first = text.lstrip("﻿").split("\n", 1)[0]
    return next(csv.reader([first]))
