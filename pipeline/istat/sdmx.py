"""Parsing dei messaggi SDMX-ML 2.1 (strutture) e SDMX-CSV (dati)."""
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


def _name(el: ET.Element, lang: str = "it") -> str:
    names = el.findall("com:Name", NS)
    for n in names:
        if n.get(XML_LANG) == lang:
            return (n.text or "").strip()
    return (names[0].text or "").strip() if names else ""


def parse_dataflows(xml_text: str) -> list[dict]:
    root = ET.fromstring(xml_text.encode("utf-8"))
    out = []
    for df in root.iter(f"{{{NS['str']}}}Dataflow"):
        ref = df.find("str:Structure/Ref", NS)
        out.append(
            {
                "id": df.get("id"),
                "version": df.get("version"),
                "agency": df.get("agencyID"),
                "name": _name(df, "it"),
                "name_en": _name(df, "en"),
                "dsd": ref.get("id") if ref is not None else None,
            }
        )
    return out


def parse_structure(xml_text: str) -> dict:
    """Ritorna {dimensions:[{id, position, codelist}], codelists:{id:{code:name}}, concepts:{id:name}}."""
    root = ET.fromstring(xml_text.encode("utf-8"))
    codelists: dict[str, dict[str, str]] = {}
    for cl in root.iter(f"{{{NS['str']}}}Codelist"):
        codelists[cl.get("id")] = {c.get("id"): _name(c) for c in cl.findall("str:Code", NS)}
    concepts: dict[str, str] = {}
    for c in root.iter(f"{{{NS['str']}}}Concept"):
        concepts[c.get("id")] = _name(c)
    dims = []
    for d in root.iter(f"{{{NS['str']}}}Dimension"):
        enum = d.find("str:LocalRepresentation/str:Enumeration/Ref", NS)
        dims.append(
            {
                "id": d.get("id"),
                "position": int(d.get("position") or len(dims) + 1),
                "codelist": enum.get("id") if enum is not None else None,
            }
        )
    dims.sort(key=lambda d: d["position"])
    return {"dimensions": dims, "codelists": codelists, "concepts": concepts}


def parse_available(xml_text: str) -> dict[str, list[str]]:
    root = ET.fromstring(xml_text.encode("utf-8"))
    out: dict[str, list[str]] = {}
    for kv in root.iter(f"{{{NS['com']}}}KeyValue"):
        out[kv.get("id")] = [v.text for v in kv.findall("com:Value", NS) if v.text]
    return out


def parse_csv(text: str) -> list[dict]:
    """SDMX-CSV: una riga per osservazione, colonne = dimensioni + TIME_PERIOD + OBS_VALUE + attributi."""
    text = text.lstrip("﻿")
    reader = csv.DictReader(io.StringIO(text))
    rows = []
    for r in reader:
        v = (r.get("OBS_VALUE") or "").strip()
        if v in ("", "NaN", "."):
            continue
        try:
            r["OBS_VALUE"] = float(v)
        except ValueError:
            continue
        rows.append(r)
    return rows
