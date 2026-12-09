"""Test delle card su dati SINTETICI (fixture di test: non sono dati ISTAT e non finiscono nel sito)."""
import pytest

from istat.cards import build_cards
from istat.regions import REGION_CODES

REG = ["ITC1", "ITC2", "ITC3", "ITC4", "ITDA", "ITD3", "ITD4", "ITD5", "ITE1", "ITE2", "ITE3", "ITE4",
       "ITF1", "ITF2", "ITF3", "ITF4", "ITF5", "ITF6", "ITG1", "ITG2"]
SRC = {"dataflow": "TEST", "name": "fixture", "url": "", "updated": None, "fetched": "2026-01-01", "stale": False}


def rows_regional(years, f):
    out = []
    for y in years:
        for i, c in enumerate(REG):
            out.append({"REF_AREA": c, "TIME_PERIOD": str(y), "OBS_VALUE": float(f(i, y))})
        out.append({"REF_AREA": "IT", "TIME_PERIOD": str(y), "OBS_VALUE": 50.0})
    return out


def cfg(cards, **kw):
    return {"id": "t", "title": "Test", "soggetto": "il valore", "dataflow": "TEST", "name": "x",
            "queries": {"q": {"key": "all"}}, "fmt": {"d": 1}, "cards": cards, **kw}


def test_map_ratio_and_callouts():
    data = {"q": rows_regional([2024], lambda i, y: i + 1)}  # 1..20
    c = build_cards(cfg([{"kind": "map", "perspective": "territorio"}]), data, {}, SRC)[0]
    assert c["value"] == pytest.approx(20.0)  # rapporto max/min = 20/1
    assert c["viz"]["callouts"] == [REGION_CODES["ITG2"][0], REGION_CODES["ITC1"][0]]
    assert "Sardegna" in c["title"] and "Piemonte" in c["title"]


def test_ranking_north_south_gap_simple_mean():
    # Nord (prime 8 regioni) = 10, Centro = 5, Mezzogiorno = 2
    f = lambda i, y: 10 if i < 8 else 5 if i < 12 else 2
    c = build_cards(cfg([{"kind": "ranking", "perspective": "territorio"}]), {"q": rows_regional([2024], f)}, {}, SRC)[0]
    assert c["value"] == pytest.approx(8.0)
    assert c["viz"]["ref"]["v"] == 50.0


def test_trend_record_and_last_time():
    s = [5, 7, 9, 6, 4, 8]
    data = {"q": [{"TIME_PERIOD": str(2018 + i), "OBS_VALUE": float(v)} for i, v in enumerate(s)]}
    c = build_cards(cfg([{"kind": "trend", "perspective": "tempo"}]), data, {}, SRC)[0]
    assert c["value"] == 8
    assert "2020" in c["title"]  # ultima volta >= 8: 2020 (valore 9)


def test_trend_level_compares_with_year_before_without_repeating_value():
    # ultimo valore né record né "ultima volta" lontana: confronto con l'anno prima
    s = [5, 9, 4, 6, 7, 6.5]
    data = {"q": [{"TIME_PERIOD": str(2018 + i), "OBS_VALUE": float(v)} for i, v in enumerate(s)]}
    c = build_cards(cfg([{"kind": "trend", "perspective": "tempo"}], breve="il valore", genere="m"), data, {}, SRC)[0]
    assert c["title"].startswith("Il valore più basso di un anno fa")
    assert "Un anno prima era 7,0 (2022)" in c["reading"]
    assert "6,5" not in c["reading"]  # il valore è già nel titolo e nel numero


def test_regional_block_matches_card_values():
    data = {"q": rows_regional([2024], lambda i, y: i + 1)}
    c = build_cards(cfg([{"kind": "map", "perspective": "territorio"}]), data, {}, SRC)[0]
    r = c["regional"]
    assert r["values"] == c["viz"]["values"] and r["italia"] == 50.0 and r["period"] == "2024"


def test_projection_has_caution_and_band():
    data = {"q": [{"TIME_PERIOD": str(2010 + i), "OBS_VALUE": 100.0 + 2 * i + (0.5 if i % 2 else -0.5)} for i in range(12)]}
    c = build_cards(cfg([{"kind": "projection", "perspective": "proiezioni", "horizon": 3}]), data, {}, SRC)[0]
    assert c["caution"]
    assert len(c["viz"]["band"]) == 4
    lo, hi = c["viz"]["band"][-1][1:]
    assert lo < c["value"] < hi
    assert c["value"] == pytest.approx(100 + 2 * 14, abs=1.0)


def test_waffle_sums_to_100():
    data = {"q": [{"TIME_PERIOD": "2024", "CAT": k, "OBS_VALUE": v} for k, v in (("a", 1.0), ("b", 1.0), ("c", 1.0))]}
    spec = {"kind": "waffle", "perspective": "normalizzazioni", "split_dim": "CAT", "categories": [["a", "A"], ["b", "B"], ["c", "C"]]}
    c = build_cards(cfg([spec]), data, {}, SRC)[0]
    assert sum(g["n"] for g in c["viz"]["groups"]) == 100


def test_skip_instead_of_inventing():
    data = {"q": [{"TIME_PERIOD": "2024", "REF_AREA": "ITC1", "OBS_VALUE": 1.0}]}
    assert build_cards(cfg([{"kind": "map", "perspective": "territorio"}]), data, {}, SRC) == []


def test_per_capita_with_population():
    pop_rows = rows_regional([2024], lambda i, y: 1000)
    popcfg = cfg([], id="popolazione", pop_query="q")
    popcfg["id"] = "popolazione"
    data = {"q": rows_regional([2024], lambda i, y: 10)}
    c = build_cards(cfg([{"kind": "per_capita", "perspective": "normalizzazioni", "per": 1000}]), data,
                    {"popolazione": {"q": pop_rows}}, SRC, {"popolazione": popcfg})[0]
    assert c["value"] == pytest.approx(10.0)


def test_gini_equal_regions_is_zero():
    pop_rows = rows_regional([2024], lambda i, y: 1000 + i)
    popcfg = cfg([], pop_query="q")
    popcfg["id"] = "popolazione"
    data = {"q": rows_regional([2024], lambda i, y: 7)}
    c = build_cards(cfg([{"kind": "gini", "perspective": "disuguaglianza"}]), data,
                    {"popolazione": {"q": pop_rows}}, SRC, {"popolazione": popcfg})[0]
    assert c["value"] == pytest.approx(0, abs=1e-9)


def test_change_value_follows_title_direction():
    """'Scesa in tutte le 20 regioni' non deve mostrare '0 su 20 regioni in aumento'."""
    from istat.cards import k_change
    from istat.regions import REGION_CODES
    ids = [k for k in REGION_CODES if k != "IT"]
    rows = [{"REF_AREA": k, "TIME_PERIOD": str(y), "OBS_VALUE": 10.0 - (y - 2018) - i * 0.1} for i, k in enumerate(ids) for y in (2018, 2025)]
    cfg = {"id": "x", "soggetto": "la prova", "breve": "la prova", "genere": "f", "fmt": {"d": 1}, "queries": {"dati": {}}}
    res = k_change(cfg, {"dati": rows}, {"years_back": 7}, {})
    assert "scesa in tutte" in res["title"]
    n = int(res["valueFmt"]["u"].split()[-1])
    assert res["value"] == n and res["valueNote"] == "regioni in calo"


def test_split_small_gap_change_shows_both_values():
    """Variazione del divario entro l'8%: titolo con i due valori, non "quasi invariato"."""
    years = range(2008, 2025)
    data = {"q": [r for y in years for r in (
        {"TIME_PERIOD": str(y), "SEX": "F", "OBS_VALUE": 100.0},
        {"TIME_PERIOD": str(y), "SEX": "M", "OBS_VALUE": 100.0 + (76.24 if y == 2008 else 80.96)},
    )]}
    spec = {"kind": "split", "perspective": "persone", "split_dim": "SEX", "a": "F", "b": "M", "a_label": "Donne", "b_label": "Uomini"}
    c = build_cards(cfg([spec], fmt={"d": 2}), data, {}, SRC)[0]
    assert "quasi invariato" not in c["title"]
    assert "divario da 76,24 nel 2008 a 80,96 nel 2024" in c["title"]
