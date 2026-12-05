"""Persistenza e validazione dei dati (fixture SINTETICHE, nessun dato ISTAT reale)."""
from __future__ import annotations

import json
import time
from datetime import date

import pytest

import build
from istat.client import FetchResult, IstatError, IstatUnavailable
from istat.metadata import MetadataError
from istat.store import DataStore, Rejected, normalize, summarize, validate

CSV = "DATAFLOW,FREQ,REF_AREA,TIME_PERIOD,OBS_VALUE,OBS_STATUS,UNIT_MEAS\n" + "\n".join(
    f"IT1:X(1.0),A,{a},{y},{v},{'p' if y == 2024 else ''},PC" for a in ("IT", "ITC1") for y, v in ((2022, 1.5), (2023, 2.0), (2024, 2.5))
) + "\nIT1:X(1.0),A,ITF3,2024,NaN,,PC\n"


class FakeClient:
    def __init__(self, texts):
        self.texts = list(texts)
        self.calls = []
        self.requests_made = 0
        self.disabled_reason = None

    def data_csv(self, flow, key, params=None, ttl=None):
        self.calls.append((flow, key, params))
        t = self.texts.pop(0)
        if isinstance(t, Exception):
            raise t
        return FetchResult(t, False, time.time(), f"https://esempio/data/{flow}/{key}")


class FakeMeta:
    def __init__(self, unavailable=False):
        self.unavailable = unavailable

    def flow(self, fid):
        if self.unavailable:
            raise IstatUnavailable("offline")
        return {"id": fid, "version": "1.0", "agency": "IT1", "name": "Flusso di prova", "dsd": "DSD_X", "dsd_version": "1.0"}

    def structure(self, dsd, version):
        return {"id": dsd, "version": "1.0", "dimensions": [{"id": "FREQ"}, {"id": "REF_AREA"}]}

    def build_key(self, fid, filters):
        if filters.get("REF_AREA") == "ZZ":
            raise MetadataError("codici ['ZZ'] non presenti")
        j = lambda v: "+".join(v) if isinstance(v, list) else (v or "")
        return f"{j(filters.get('FREQ'))}.{j(filters.get('REF_AREA'))}"

    def labels(self, fid, dim):
        return {"OBS_STATUS": {"p": "dato provvisorio", "e": "dato stimato"}}.get(dim, {"PC": "percentuale"})

    def availability(self, fid, st, max_age=None):
        return {"values": {"EDITION": ["2026M9G1", "2026M10G29", "2026M12G2", "2026M10G1"]}}


CFG = {"id": "prova", "dataflow": "X", "freq": "A", "queries": {"main": {"filters": {"FREQ": "A", "REF_AREA": ["IT", "ITC1"]}, "start": 2022}}}


def test_normalize_and_summary():
    from istat.sdmx import parse_csv
    rows = normalize(parse_csv(CSV), ["FREQ", "REF_AREA"])
    assert "DATAFLOW" not in rows[0] and rows[0]["UNIT_MEAS"] == "PC"
    s = summarize(rows)
    assert s["rows"] == 6 and s["last_period"] == "2024" and s["obs_status_last_period"] == ["p"]


def test_validate_rejects_empty_shrunk_and_regressing():
    rows = [{"TIME_PERIOD": "2024", "OBS_VALUE": 1.0}] * 10
    old = {"summary": summarize(rows)}
    with pytest.raises(Rejected):
        validate([], old, ["TIME_PERIOD"])
    with pytest.raises(Rejected):
        validate(rows[:3], old, ["TIME_PERIOD"])
    with pytest.raises(Rejected):
        validate([{"TIME_PERIOD": "2023", "OBS_VALUE": 1.0}] * 10, old, ["TIME_PERIOD"])
    validate(rows, old, ["TIME_PERIOD", "OBS_VALUE"])


@pytest.fixture
def ds(tmp_path, monkeypatch):
    monkeypatch.setattr(build, "FRESH_HOURS", 20)
    return DataStore(tmp_path / "store")


def test_fetch_saves_with_provenance_then_skips_fresh(ds):
    c = FakeClient([CSV])
    r = build.fetch_query(c, FakeMeta(), ds, CFG, "main", CFG["queries"]["main"])
    assert r.status == "updated" and c.calls == [("X", "A.IT+ITC1", {"startPeriod": "2022"})]
    rec = json.loads(ds.path("prova", "main").read_text())
    p = rec["provenance"]
    assert p["dsd"] == "DSD_X" and p["dataflow_version"] == "1.0" and p["url"].endswith("A.IT+ITC1")
    assert p["observations_in_response"] == 7 and p["missing_values_dropped"] == 1
    assert rec["summary"]["rows"] == 6 and len(rec["hash"]) == 16
    # secondo run: dato fresco, nessuna richiesta (ripresa senza download duplicati)
    r2 = build.fetch_query(c, FakeMeta(), ds, CFG, "main", CFG["queries"]["main"])
    assert r2.status == "fresh" and len(c.calls) == 1


def test_invalid_response_keeps_previous_version(ds, monkeypatch):
    build.fetch_query(FakeClient([CSV]), FakeMeta(), ds, CFG, "main", CFG["queries"]["main"])
    before = ds.path("prova", "main").read_text()
    monkeypatch.setattr(build, "FRESH_HOURS", 0)
    head = CSV.splitlines()[0]
    for bad in ["", head + "\n", head + "\nIT1:X(1.0),A,IT,2024,1,,PC\n", IstatError("HTTP 503"), IstatUnavailable("429")]:
        r = build.fetch_query(FakeClient([bad]), FakeMeta(), ds, CFG, "main", CFG["queries"]["main"])
        assert r.status == "cached" and r.error and len(r.rows) == 6
        assert ds.path("prova", "main").read_text() == before


def test_first_failure_is_missing_and_bad_code_is_error(ds):
    r = build.fetch_query(FakeClient([IstatError("timeout")]), FakeMeta(), ds, CFG, "main", CFG["queries"]["main"])
    assert r.status == "missing" and not r.rows
    bad = {"filters": {"REF_AREA": "ZZ"}}
    r = build.fetch_query(FakeClient([]), FakeMeta(), ds, CFG, "x", bad)
    assert r.status == "error" and "ZZ" in r.error
    r = build.fetch_query(FakeClient([]), FakeMeta(unavailable=True), ds, CFG, "y", CFG["queries"]["main"])
    assert r.status == "error"


def test_theme_status(ds, monkeypatch):
    data, st = build.fetch_theme(FakeClient([CSV]), FakeMeta(), ds, CFG, date(2025, 6, 1))
    assert st["status"] == "ok" and st["provisional"] and st["last_period"] == "2024" and data["main"]
    assert st["provenance"][0]["query"] == "main"
    monkeypatch.setattr(build, "FRESH_HOURS", 0)
    _, st = build.fetch_theme(FakeClient([IstatError("503")]), FakeMeta(), ds, CFG, date(2025, 6, 1))
    assert st["status"] == "stale"
    _, st = build.fetch_theme(FakeClient([CSV]), FakeMeta(), ds, CFG, date(2028, 1, 1))
    assert st["status"] == "old"


def test_period_lag():
    assert build.lag_months("2024-Q2", date(2024, 12, 1)) == 6
    assert build.lag_months("2024-03", date(2024, 4, 1)) == 1
    assert build.lag_months("2023", date(2024, 1, 1)) == 1


def test_latest_edition_by_date_not_alphabet():
    assert build.latest_code(FakeMeta(), "X", {}, "EDITION") == "2026M12G2"


def test_fresh_only_same_day_in_rome(tmp_path):
    """Scaricato ieri sera alle 23:00, controllato stamattina alle 6:20: va riscaricato
    anche se sono passate poche ore (il caso del run delle 6:20 dopo un run manuale)."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    rome = ZoneInfo("Europe/Rome")
    store = DataStore(tmp_path)
    req = {"dataflow": "X", "key": "all", "params": {}}
    rec = {"request": req, "fetched_at": datetime(2026, 12, 4, 23, 0, tzinfo=rome).isoformat()}
    morning = datetime(2026, 12, 5, 6, 20, tzinfo=rome).timestamp()
    assert not store.is_fresh(rec, req, 20, now=morning)
    same_day = datetime(2026, 12, 4, 23, 30, tzinfo=rome).timestamp()
    assert store.is_fresh(rec, req, 4, now=same_day)
    later = datetime(2026, 12, 5, 4, 0, tzinfo=rome).timestamp()
    assert not store.is_fresh(rec, req, 20, now=later)
    other = {"dataflow": "X", "key": "other", "params": {}}
    assert not store.is_fresh(rec, other, 4, now=same_day)
