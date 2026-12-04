"""Parsing SDMX su messaggi SINTETICI (tests/fixtures, scritti a mano secondo lo schema 2.1)."""
from pathlib import Path

import pytest
import requests

from istat import sdmx
from istat.client import IstatClient, IstatError, IstatUnavailable
from istat.metadata import MetadataError, MetadataStore

FX = Path(__file__).parent / "fixtures"


def test_datastructure_order_refs_attributes():
    st = sdmx.parse_datastructure((FX / "dsd.xml").read_text())
    assert st["id"] == "DSD_TEST" and st["version"] == "1.2" and st["name"] == "DSD di prova"
    assert [d["id"] for d in st["dimensions"]] == ["FREQ", "REF_AREA", "SEX"]  # ordinate per position
    ra = st["dimensions"][1]
    assert ra["codelist"]["id"] == "CL_ITTER107" and ra["concept"] == {"id": "ITTER107", "scheme": "CS_TEST", "agency": "IT1", "version": "1.0"}
    assert st["time_dimension"]["id"] == "TIME_PERIOD"
    a = {x["id"]: x for x in st["attributes"]}
    assert a["OBS_STATUS"]["attached_to"] == "observation" and a["UNIT_MEASURE"]["attached_to"] == ["REF_AREA"]
    assert st["measure"]["id"] == "OBS_VALUE"


def test_codelist_italian_names_and_parents():
    cl = sdmx.parse_codelists((FX / "codelist.xml").read_text())["CL_ITTER107"]
    assert cl["codes"]["IT"]["name"] == "Italia"          # preferisce l'italiano
    assert cl["codes"]["ITF3"]["name"] == "Campania"      # ripiega sull'inglese
    assert cl["codes"]["ITC1"]["parent"] == "ITC"


def test_concepts_and_availability():
    cs = sdmx.parse_conceptschemes((FX / "concepts.xml").read_text())
    assert cs["CS_TEST"]["concepts"]["SEX"] == "Sesso"
    av = sdmx.parse_available((FX / "available.xml").read_text())
    assert av["values"]["REF_AREA"] == ["IT", "ITC1"]
    assert av["time_range"] == {"start": "2002-01-01", "end": "2025-12-31"}
    assert av["series_count"] == 42


def test_csv_missing_values_are_dropped_not_zeroed():
    txt = "DATAFLOW,FREQ,REF_AREA,TIME_PERIOD,OBS_VALUE,OBS_STATUS\nX,A,IT,2023,10.5,\nX,A,IT,2024,,\nX,A,IT,2025,NaN,p\nX,A,IT,2022,7,p\n"
    rows = sdmx.parse_csv(txt)
    assert [(r["TIME_PERIOD"], r["OBS_VALUE"], r["OBS_STATUS"]) for r in rows] == [("2023", 10.5, ""), ("2022", 7.0, "p")]


# ------------------------------------------------------------------ client
class FakeResp:
    def __init__(self, status, text="", headers=None):
        self.status_code, self.text, self.headers = status, text, headers or {}
        self.content = text.encode()


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.headers = {}

    def get(self, url, headers=None, timeout=None):
        self.calls.append(url)
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def make(tmp_path, responses, **kw):
    sleeps = []
    c = IstatClient(tmp_path, session=FakeSession(responses), sleep=sleeps.append, offline=False, **kw)
    return c, sleeps


def test_rate_limit_never_below_15s(tmp_path):
    c, sleeps = make(tmp_path, [FakeResp(200, "a"), FakeResp(200, "b")], min_interval=1)
    assert c.min_interval == 15
    c.get("x", "t", ttl=None)
    c.get("y", "t", ttl=None)
    assert sleeps and sleeps[-1] > 14


def test_backoff_on_5xx_and_cache(tmp_path):
    c, sleeps = make(tmp_path, [FakeResp(503), requests.Timeout("lento"), FakeResp(200, "ok")])
    r = c.get("dati", "t")
    assert r.text == "ok" and not r.from_cache
    assert [s for s in sleeps if s >= 60] == [60, 120]  # backoff esponenziale
    again = c.get("dati", "t")  # dalla cache: nessuna nuova richiesta
    assert again.from_cache and c.requests_made == 3


def test_429_circuit_breaker(tmp_path):
    c, _ = make(tmp_path, [FakeResp(429, headers={"Retry-After": "90"}), FakeResp(429)])
    with pytest.raises(IstatUnavailable):
        c.get("x", "t")
    with pytest.raises(IstatUnavailable):  # dopo il blocco nessuna altra richiesta
        c.get("y", "t")
    assert len(c.session.calls) == 2


def test_404_not_retried_and_budget(tmp_path):
    c, _ = make(tmp_path, [FakeResp(404, "NoResultsFound")])
    with pytest.raises(IstatError):
        c.get("x", "t")
    assert len(c.session.calls) == 1
    c2, _ = make(tmp_path, [FakeResp(200, "a")], max_requests=0)
    with pytest.raises(IstatUnavailable):
        c2.get("z", "t")


# ----------------------------------------------------------------- metadati
class FakeClient:
    """Risponde con le fixture; conta le richieste."""
    def __init__(self, fail=False):
        self.n = 0
        self.fail = fail
        self.disabled_reason = None

    def _r(self, name):
        self.n += 1
        if self.fail:
            raise IstatError("rete giù")
        from istat.client import FetchResult
        return FetchResult((FX / name).read_text(), False, 1_900_000_000.0, f"https://x/{name}")

    def dataflows(self):
        flows = "".join(f'<str:Dataflow id="F{i}" agencyID="IT1" version="1.0"><com:Name xml:lang="it">Flusso {i}</com:Name><str:Structure><Ref id="DSD_TEST" agencyID="IT1" version="1.2"/></str:Structure></str:Dataflow>' for i in range(150))
        self.n += 1
        if self.fail:
            raise IstatError("rete giù")
        from istat.client import FetchResult
        xml = ('<mes:Structure xmlns:mes="http://www.sdmx.org/resources/sdmxml/schemas/v2_1/message" xmlns:str="http://www.sdmx.org/resources/sdmxml/schemas/v2_1/structure" '
               'xmlns:com="http://www.sdmx.org/resources/sdmxml/schemas/v2_1/common"><mes:Structures><str:Dataflows>' + flows + "</str:Dataflows></mes:Structures></mes:Structure>")
        return FetchResult(xml, False, 1_900_000_000.0, "https://x/dataflow")

    def datastructure(self, i, v="latest"):
        return self._r("dsd.xml")

    def codelist(self, i, a="IT1", v="latest"):
        return self._r("codelist.xml")

    def conceptscheme(self, i, a="IT1", v="latest"):
        return self._r("concepts.xml")

    def available(self, f, key="all"):
        return self._r("available.xml")


def test_metadata_store_persists_and_builds_keys(tmp_path):
    fc = FakeClient()
    ms = MetadataStore(tmp_path, fc)
    d = ms.describe("F1")
    assert [x["id"] for x in d["dimensions"]] == ["FREQ", "REF_AREA", "SEX"]
    ra = d["dimensions"][1]
    assert ra["concept"] == "Territorio" and ra["codes"] == {"IT": "Italia", "ITC1": "Piemonte"}
    assert (tmp_path / "structures" / "DSD_TEST.json").exists() and (tmp_path / "codelists" / "CL_ITTER107.json").exists()
    # chiave nell'ordine della DSD, con validazione dei codici sulla codelist
    assert ms.build_key("F1", {"REF_AREA": ["IT", "ITC1"]}) == ".IT+ITC1."
    with pytest.raises(MetadataError):
        ms.build_key("F1", {"REF_AREA": "ITZZ"})
    with pytest.raises(MetadataError):
        ms.build_key("F1", {"ETA": "Y0"})


def test_metadata_offline_keeps_valid_files(tmp_path):
    MetadataStore(tmp_path, FakeClient()).describe("F1")
    # rete giù: nessun file valido viene sovrascritto, i metadati restano utilizzabili
    ms = MetadataStore(tmp_path, FakeClient(fail=True))
    assert ms.build_key("F1", {"FREQ": "A"}) == "A.."
