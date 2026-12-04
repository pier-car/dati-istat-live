"""Test dei calcoli con valori noti (calcolati a mano o con riferimenti noti)."""
import math

import pytest

from istat import analysis as A


def test_pct_change_and_yoy_monthly():
    assert A.pct_change(100, 110) == pytest.approx(10)
    assert A.pct_change(-50, -25) == pytest.approx(50)
    s = [(f"2023-{m:02d}", 100.0) for m in range(1, 13)] + [("2024-01", 105.0), ("2024-02", 99.0)]
    assert A.yoy(s) == [("2024-01", pytest.approx(5.0)), ("2024-02", pytest.approx(-1.0))]


def test_yoy_annual_skips_gaps():
    s = [("2019", 10.0), ("2020", 12.0), ("2022", 15.0)]
    out = A.yoy(s)
    assert out == [("2020", pytest.approx(20.0))]  # 2020->2022 non è annuale


def test_index_and_cagr():
    s = [("2020", 50.0), ("2021", 75.0)]
    assert A.index_base100(s) == [("2020", 100.0), ("2021", 150.0)]
    assert A.cagr(100, 121, 2) == pytest.approx(10.0)


def test_records_and_last_time():
    s = [("2018", 5.0), ("2019", 9.0), ("2020", 3.0), ("2021", 8.0)]
    r = A.records(s)
    assert r["max"] == ("2019", 9.0) and r["min"] == ("2020", 3.0)
    assert not r["last_is_max"]
    assert A.last_time_at_or_beyond(s, "above") == ("2019", 9.0)
    assert A.last_time_at_or_beyond(s, "below") == ("2020", 3.0)
    assert A.last_time_at_or_beyond([("a", 1.0), ("b", 2.0)], "above") is None


def test_moving_average_odd_even():
    assert A.moving_average([1, 2, 3, 4, 5], 3) == [None, 2, 3, 4, None]
    # 2x4: (0.5*1 + 2 + 3 + 4 + 0.5*5)/4 = 3
    assert A.moving_average([1, 2, 3, 4, 5], 4)[2] == pytest.approx(3)


def test_decompose_recovers_pure_seasonality():
    cycle = [3.0, -1.0, -2.0, 0.0]
    vals = [10 + 0.5 * i + cycle[i % 4] for i in range(16)]
    d = A.decompose_additive(vals, 4)
    for i in range(4):
        assert d["seasonal"][i] == pytest.approx(cycle[i], abs=1e-9)
    assert d["adjusted"][5] == pytest.approx(10 + 0.5 * 5)


def test_linear_fit_and_projection():
    xs = [0, 1, 2, 3, 4]
    ys = [1, 3, 5, 7, 9]
    f = A.linear_fit(xs, ys)
    assert f["slope"] == pytest.approx(2) and f["intercept"] == pytest.approx(1) and f["r2"] == pytest.approx(1)
    p = A.project_linear(xs, ys, [5])[0]
    assert p["y"] == pytest.approx(11) and p["lo"] == pytest.approx(11) and p["hi"] == pytest.approx(11)
    noisy = A.project_linear([0, 1, 2, 3, 4], [1, 2.8, 5.3, 6.9, 9.1], [6])[0]
    assert noisy["lo"] < noisy["y"] < noisy["hi"]
    assert A.years_to_cross(xs, ys, 15) == pytest.approx(3)
    assert A.years_to_cross(xs, ys, -5) is None


def test_t_quantile():
    assert A.t_quantile_90(3) == pytest.approx(2.353)
    assert A.t_quantile_90(11) == pytest.approx(1.782)
    assert A.t_quantile_90(1000) == pytest.approx(1.645)


def test_gini_known_values():
    assert A.gini([1, 1, 1, 1]) == pytest.approx(0)
    # un solo individuo su n ha tutto: G = (n-1)/n
    assert A.gini([0, 0, 0, 10]) == pytest.approx(0.75)
    # [1,2,3,4]: G = 0.25 (formula della differenza media)
    assert A.gini([1, 2, 3, 4]) == pytest.approx(0.25)
    # pesi interi equivalenti a ripetizioni
    assert A.gini([1, 3], [2, 1]) == pytest.approx(A.gini([1, 1, 3]))
    pts = A.lorenz([1, 3])
    assert pts == [(0, 0), (0.5, 0.25), (1, 1)]


def test_percentile_matches_numpy_linear():
    v = [15, 20, 35, 40, 50]
    assert A.percentile(v, 40) == pytest.approx(29)  # numpy.percentile(v, 40) == 29.0
    assert A.percentile(v, 100) == 50 and A.percentile(v, 0) == 15
    assert A.max_min_ratio([2, 5, 10]) == 5


def test_pearson_and_z():
    assert A.pearson([1, 2, 3], [2, 4, 6]) == pytest.approx(1)
    assert A.pearson([1, 2, 3], [3, 2, 1]) == pytest.approx(-1)
    z = A.zscores([2, 4, 4, 4, 5, 5, 7, 9])
    assert z[-1] == pytest.approx((9 - 5) / math.sqrt(32 / 7))


def test_normalizations():
    assert A.per_n(5, 200, 100) == 2.5
    r = A.italy_of_100({"a": 1, "b": 1, "c": 1})
    assert sum(r.values()) == 100 and sorted(r.values()) == [33, 33, 34]
    real = A.real_value([("2020", 100.0), ("2021", 110.0)], {"2020": 100.0, "2021": 110.0}, "2020")
    assert real[1][1] == pytest.approx(100.0)


def test_rank_and_changes():
    before = {"A": 3, "B": 2, "C": 1}
    after = {"A": 1, "B": 2, "C": 3}
    assert A.rank(after)[0] == ("C", 3, 1)
    assert A.rank_changes(before, after) == {"A": -2, "B": 0, "C": 2}
    assert A.weighted_mean({"a": 10, "b": 20}, {"a": 3, "b": 1}) == 12.5


def test_italian_formatting():
    from istat import fmt
    assert fmt.num(1234.5, 1) == "1.234,5"
    assert fmt.num(-0.04, 1) == "0,0"
    assert fmt.num(-3.25, 1) == "−3,2" or fmt.num(-3.25, 1) == "−3,3"
    assert fmt.num(2.5, 1, sign=True, unit=" %") == "+2,5 %"
    assert fmt.period("2024-03") == "marzo 2024" and fmt.period("2024-Q2") == "secondo trimestre 2024"
    assert fmt.date_it("2026-01-01") == "1° gennaio 2026"


def test_region_mapping_aggregates_trentino():
    from istat.regions import to_regions
    r = to_regions({"ITC1": 10, "ITD1": 2, "ITD2": 3}, how="sum")
    assert r == {"piedmont": 10, "trentino-south-tyrol": 5}
    r = to_regions({"ITH1": 4.0, "ITH2": 6.0}, how="mean")
    assert r == {"trentino-south-tyrol": 5.0}
