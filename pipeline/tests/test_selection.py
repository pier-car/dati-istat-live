from datetime import date, timedelta

from istat.selection import pick

THEMES = [f"t{i:02d}" for i in range(12)]


def test_deterministic_and_three():
    d = date(2026, 12, 4)
    a = pick(d, THEMES, lambda x: None)
    b = pick(d, list(reversed(THEMES)), lambda x: None)
    assert a == b and len(a) == 3 and len(set(a)) == 3


def test_no_repeat_within_rest_window_with_enough_themes():
    themes = [f"t{i:02d}" for i in range(24)]
    hist = {}
    d0 = date(2026, 3, 1)
    for k in range(30):
        d = d0 + timedelta(days=k)
        hist[d] = pick(d, themes, lambda x: hist.get(x))
    for k in range(5, 30):
        d = d0 + timedelta(days=k)
        recent = {t for j in range(1, 6) for t in hist[d - timedelta(days=j)]}
        assert not recent & set(hist[d])


def test_with_12_themes_avoids_last_three_days():
    hist = {}
    d0 = date(2026, 5, 1)
    for k in range(20):
        d = d0 + timedelta(days=k)
        hist[d] = pick(d, THEMES, lambda x: hist.get(x))
    for k in range(4, 20):
        d = d0 + timedelta(days=k)
        recent = {t for j in range(1, 4) for t in hist[d - timedelta(days=j)]}
        assert not recent & set(hist[d])


def test_fresh_breaks_ties():
    d = date(2026, 6, 10)
    chosen = pick(d, THEMES, lambda x: [] if x < d else None, fresh=lambda t, x: t == "t07")
    assert "t07" in chosen


def test_history_from_archive_is_respected():
    d = date(2026, 6, 10)
    hist = {d - timedelta(days=1): ["t00", "t01", "t02"]}
    chosen = pick(d, THEMES, lambda x: hist.get(x, []) if x >= d - timedelta(days=7) else [])
    assert not {"t00", "t01", "t02"} & set(chosen)


# 16 temi come quelli reali: 4 aree, due famiglie (stesso dataflow)
AREA = {"occ": "L", "dis": "L", "gio": "L", "neet": "L", "fid": "E", "inf": "E", "prod": "E", "red": "E",
        "nas": "P", "pop": "P", "spe": "P", "str": "P", "vec": "P", "inc": "B", "ist": "B", "sal": "B"}
FAM = {"occ": "lav", "dis": "lav", "gio": "lav", "neet": "lav", "nas": "f2", "spe": "f2", "vec": "f2"}


def _simulate(days=120):
    hist = {}
    d0 = date(2026, 1, 1)  # = EPOCH: storia tutta nota, niente ricalcoli
    out = []
    for k in range(days):
        d = d0 + timedelta(days=k)
        hist[d] = pick(d, AREA, lambda x: hist.get(x), area=AREA.get, family=FAM.get)
        out.append(hist[d])
    return out


def test_variety_across_days():
    out = _simulate()
    # temi simili (stessa famiglia, come i quattro sul lavoro): mai in due giorni di fila
    for prev, cur in zip(out, out[1:]):
        assert not ({FAM.get(t) for t in prev} & {FAM.get(t) for t in cur}) - {None}, (prev, cur)
    # ogni tema torna: non prima di 3 giorni, non dopo 9
    last = {}
    for i, ts in enumerate(out):
        for t in ts:
            if t in last:
                assert 3 <= i - last[t] <= 9, (t, i - last[t])
            last[t] = i
    # le terne non si ripetono a ciclo fisso
    assert len({frozenset(ts) for ts in out}) > 0.8 * len(out)


def test_no_two_similar_themes_same_day():
    for ts in _simulate(60):
        fams = [FAM[t] for t in ts if t in FAM]
        assert len(fams) == len(set(fams))
