"""Script di pubblicazione Instagram: logica senza rete (nessuna chiamata reale)."""
import importlib.util
import pathlib

import pytest

spec = importlib.util.spec_from_file_location("ig", pathlib.Path(__file__).parents[2] / "scripts" / "instagram_publish.py")
ig = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ig)

CAP = "Oggi in Italia in 3 numeri · martedì 8 dicembre 2026\n\n1. Tema\nTitolo"


def test_already_posted_matches_first_line_only():
    assert ig.already_posted(CAP, [{"caption": CAP}])
    assert not ig.already_posted(CAP, [{"caption": CAP.replace("8 dicembre", "7 dicembre")}, {"caption": None}, {}])


def test_already_posted_new_format_and_manual_old_format():
    """Didascalia nuova (payoff in 1ª riga, firma con data in 2ª) contro post a mano col formato vecchio."""
    new = "Retribuzioni: 1,9 volte\nOggi in Italia in 3 numeri · martedì 8 dicembre 2026\n\n1. Tema"
    assert ig.already_posted(new, [{"caption": CAP}])          # pubblicato a mano col formato vecchio
    assert ig.already_posted(CAP, [{"caption": new}])
    other = new.replace("8 dicembre", "9 dicembre").replace("martedì", "mercoledì")
    assert not ig.already_posted(other, [{"caption": new}, {"caption": CAP}])
    # stesso payoff ma giorno diverso: non è un doppione
    assert not ig.already_posted(other, [{"caption": "Retribuzioni: 1,9 volte\nAltro"}])


def test_wait_manifest_waits_for_today_then_stops():
    calls = []
    seq = [{"date": "2026-12-07", "images": ["/a.jpg"], "caption": "x"}, {"date": "2026-12-08", "images": ["/a.jpg"], "caption": "x"}]
    m = ig.wait_manifest("2026-12-08", fetch=lambda u: seq.pop(0), sleep=calls.append, tries=5)
    assert m["date"] == "2026-12-08" and calls == [60]
    with pytest.raises(ig.PublishError):
        ig.wait_manifest("2026-12-09", fetch=lambda u: {"date": "2026-12-08"}, sleep=lambda s: None, tries=3)
