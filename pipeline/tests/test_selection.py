from datetime import date, timedelta

from istat.selection import pick

THEMES = [f"t{i:02d}" for i in range(12)]


def test_deterministic_and_three():
    d = date(2026, 12, 4)
    a = pick(d, THEMES, lambda x: None)
    b = pick(d, list(reversed(THEMES)), lambda x: None)
    assert a == b and len(a) == 3 and len(set(a)) == 3


def test_no_repeat_within_window_with_enough_themes():
    themes = [f"t{i:02d}" for i in range(24)]
    hist = {}
    d0 = date(2026, 3, 1)
    for k in range(30):
        d = d0 + timedelta(days=k)
        hist[d] = pick(d, themes, lambda x: hist.get(x))
    for k in range(7, 30):
        d = d0 + timedelta(days=k)
        recent = {t for j in range(1, 8) for t in hist[d - timedelta(days=j)]}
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
