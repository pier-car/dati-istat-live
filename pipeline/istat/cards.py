"""Costruzione delle card a partire dai dati e dalla configurazione del tema.

Ogni card nel file TOML ha un `kind` (tipo di analisi) e parametri. Il titolo e
la frase di lettura sono generati dal codice in base ai numeri (con varianti a
seconda del segno) e possono essere sovrascritti nel TOML con segnaposto
{nome} presi dalle variabili calcolate (`vars`).
"""
from __future__ import annotations

import math
import re
from typing import Any, Callable

from . import analysis as A
from .fmt import num, period as fper
from .frame import by, filt, panel, periods, series
from .regions import NAME_BY_ID, area_of, to_regions

PERSPECTIVE_LABEL = {
    "tempo": "Nel tempo",
    "territorio": "Sul territorio",
    "persone": "Fra le persone",
    "disuguaglianza": "Disuguaglianze",
    "normalizzazioni": "In proporzione",
    "relazioni": "Relazioni",
    "proiezioni": "Proiezione",
}


class Skip(Exception):
    """La card non è calcolabile con i dati disponibili (viene scartata, non inventata)."""


class SafeDict(dict):
    def __missing__(self, k):  # segnaposto sconosciuto: lo lascio visibile per accorgermene nei test
        raise KeyError(f"segnaposto sconosciuto: {k}")


def _rows(cfg: dict, data: dict, spec: dict) -> list[dict]:
    rows = data[spec.get("query", next(iter(cfg["queries"])))]
    flt = {**cfg.get("filter", {}), **spec.get("filter", {})}
    rows = filt(rows, **flt) if flt else rows
    if spec.get("start"):
        rows = [r for r in rows if r["TIME_PERIOD"] >= spec["start"]]
    if not rows:
        raise Skip("nessuna riga dopo i filtri")
    return rows


def _fmt(cfg: dict, spec: dict) -> dict:
    return {**cfg.get("fmt", {"d": 1}), **spec.get("fmt", {})}


def _n(v: float, f: dict, sign: bool = False) -> str:
    x = v / f.get("div", 1)
    return num(x, f.get("d", 0), sign=sign, unit=f.get("u", ""))


def _dfmt(f: dict) -> dict:
    """Formato per differenze: fra due tassi in % la distanza è in punti percentuali."""
    return {**f, "u": " punti"} if f.get("u") == "%" else f


# preposizione articolata davanti al nome della regione
_IN_ART = {"lazio": "nel Lazio", "marche": "nelle Marche", "molise": "in Molise"}


def _in(region_id: str) -> str:
    return _IN_ART.get(region_id, f"in {NAME_BY_ID[region_id]}")


def _prep_periodo(p: str) -> str:
    """"a ottobre 2026" per i mesi, "nel 2025" per gli anni e i trimestri."""
    return "a" if A.period_step(p) == 12 else "nel"


def _breve(cfg: dict) -> str:
    """Soggetto breve per i titoli (es. 'la disoccupazione'); di default il soggetto."""
    return cfg.get("breve", cfg["soggetto"])


def _g(cfg: dict, m: str, f: str) -> str:
    """Accordo di genere con il soggetto del tema (genere = "f" per i soggetti femminili)."""
    return f if cfg.get("genere") == "f" else m


def _art(prep: str, when: str) -> str:
    """'nel'/'dal' + periodo con elisione: nel 2023, nell'ottobre 2026, dall'aprile 2020."""
    return f"{prep}l'{when}" if when[:1].lower() in "aeiou" else f"{prep} {when}"


def _del(n: str) -> str:
    """'del 69%', ma 'dell'11%', 'dell'8%', 'dell'81%' (numeri che si leggono con vocale)."""
    m = re.match(r"[\d.,]+", n.lstrip("+−-"))
    d = m.group() if m else ""
    vowel = d.startswith("8") or d.split(",")[0] in ("1", "11")
    return f"dell'{n}" if vowel else f"del {n}"


_DI = (("il ", "del "), ("lo ", "dello "), ("la ", "della "), ("l'", "dell'"), ("i ", "dei "), ("gli ", "degli "), ("le ", "delle "))


def _di(s: str) -> str:
    """'di' + soggetto con preposizione articolata: 'del tasso…', 'della quota…', 'dell'inflazione'."""
    for a, b in _DI:
        if s.startswith(a):
            return b + s[len(a):]
    return "di " + s


def _pct(x: float) -> str:
    return num(abs(x) * 100, 0) + "%"


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def _table_series(name: str, s: list[tuple[str, float]], f: dict, limit: int = 400) -> dict:
    return {"head": ["Periodo", name], "rows": [[fper(p), _n(v, f)] for p, v in s[-limit:]]}


def _regional(rows: list[dict], cfg: dict, spec: dict, period: str | None = None) -> tuple[dict[str, float], str, float | None]:
    dim = spec.get("area_dim", cfg.get("area_dim", "REF_AREA"))
    p = period or max(r["TIME_PERIOD"] for r in rows)
    vals = by(rows, dim, p)
    regs = to_regions(vals, how=spec.get("aggregate", cfg.get("aggregate", "sum")))
    if len(regs) < 18:
        raise Skip(f"solo {len(regs)} regioni nel periodo {p}")
    italia = vals.get("IT")
    return regs, p, italia


def _regional_block(cfg: dict, regs: dict[str, float], p: str, italia: float | None, f: dict) -> dict:
    """Valori regionali strutturati (per la pagina "La tua regione"): gli stessi dati della card."""
    return {"label": _cap(cfg["soggetto"]), "period": p, "fmt": f,
            "values": {k: round(x, 4) for k, x in regs.items()},
            "italia": round(italia, 4) if italia is not None else None}


# =============================================================== kinds
def k_trend(cfg, data, spec, ctx):
    """Serie storica: livello (o variazione annua), record, 'ultima volta che'."""
    rows = _rows(cfg, data, spec)
    s = series(rows)
    f = _fmt(cfg, spec)
    if len(s) < 6:
        raise Skip("serie troppo corta")
    mode = spec.get("mode", "level")  # level | yoy | index
    plot = s
    if mode == "yoy":
        plot = A.yoy(s)
        f = {"d": 1, "u": "%"}
    elif mode == "index":
        plot = A.index_base100(s, spec.get("base"))
        f = {"d": 1}
    pts_periods = [p for p, _ in plot]
    last_p, last_v = plot[-1]
    rec = A.records(plot)
    direction = spec.get("good", "")  # per i testi
    above = A.last_time_at_or_beyond(plot, "above")
    below = A.last_time_at_or_beyond(plot, "below")
    first_p, first_v = plot[0]
    v = {
        "soggetto": cfg["soggetto"], "Soggetto": _cap(cfg["soggetto"]),
        "ultimo": _n(last_v, f), "periodo": fper(last_p), "primo": _n(first_v, f), "periodo_inizio": fper(first_p),
        "max": _n(rec["max"][1], f), "periodo_max": fper(rec["max"][0]),
        "min": _n(rec["min"][1], f), "periodo_min": fper(rec["min"][0]),
    }
    # stesso periodo dell'anno precedente (2026-11 -> 2025-11, 2026-Q3 -> 2025-Q3, 2025 -> 2024)
    prev_p = f"{int(last_p[:4]) - 1}{last_p[4:]}"
    prev_v = dict(plot).get(prev_p)
    yoy_txt = ""
    if prev_v is not None:
        d = last_v - prev_v
        df = {**_dfmt(f), "sign": True}
        # "quasi fermo": differenza invisibile con i decimali mostrati o sotto lo 0,3% del valore
        zero = abs(d) < 0.5 * 10 ** -df.get("d", 0) or (prev_v and abs(d / prev_v) < 0.003)
        v["anno_prima"] = _n(prev_v, f)
        v["periodo_anno_prima"] = fper(prev_p)
        v["delta_anno"] = "invariato" if zero else _n(d, df)
        yoy_txt = f"Un anno prima era {v['anno_prima']} ({v['periodo_anno_prima']})."
    if mode == "yoy":
        # la serie è già una variazione: il titolo dice la variazione, i record vanno nella lettura
        title = spec.get("title_yoy") or f"{_cap(_breve(cfg))}: {v['ultimo']} in un anno ({v['periodo']} rispetto a {fper(prev_p)})"
        estremo = (f" È la variazione più alta dal {v['periodo_inizio']}." if rec["last_is_max"] else
                   f" È la variazione più bassa dal {v['periodo_inizio']}." if rec["last_is_min"] else "")
        reading = (f"Variazione rispetto allo stesso periodo dell'anno prima: {v['ultimo']}.{estremo} Dal {v['periodo_inizio']} "
                   f"la più alta è stata {v['max']} ({v['periodo_max']}), la più bassa {v['min']} ({v['periodo_min']}).")
        when = "record" if rec["last_is_max"] else "minimo" if rec["last_is_min"] else "storico"
    elif rec["last_is_max"]:
        title = spec.get("title_max") or f"{_cap(_breve(cfg))} al massimo dal {first_p[:4]}: {v['ultimo']} {_prep_periodo(last_p)} {v['periodo']}"
        reading = f"{v['Soggetto']} vale {v['ultimo']} ({v['periodo']}): il valore più alto dal {v['periodo_inizio']}, inizio della serie."
        when = "record"
    elif rec["last_is_min"]:
        title = spec.get("title_min") or f"{_cap(_breve(cfg))} al minimo dal {first_p[:4]}: {v['ultimo']} {_prep_periodo(last_p)} {v['periodo']}"
        reading = f"{v['Soggetto']} scende a {v['ultimo']} ({v['periodo']}): il valore più basso dal {v['periodo_inizio']}, inizio della serie."
        when = "minimo"
    else:
        # quando è stata l'ultima volta che il valore era così alto / basso?
        # confronto "non si vedeva dal…" solo se risale ad almeno tre anni prima
        # (altrimenti è più informativo il confronto con l'anno precedente)
        min_gap = 3 * A.period_step(last_p)
        hi_gap = above and (A.period_index(last_p) - A.period_index(above[0]))
        lo_gap = below and (A.period_index(last_p) - A.period_index(below[0]))
        hi_gap = hi_gap if hi_gap and hi_gap >= min_gap else 0
        lo_gap = lo_gap if lo_gap and lo_gap >= min_gap else 0
        if hi_gap and (not lo_gap or hi_gap >= lo_gap):
            v["ultima_volta"] = fper(above[0])
            title = spec.get("title_high") or f"{_cap(_breve(cfg))}: {_g(cfg, 'così alto', 'così alta')} non si vedeva dal {above[0][:4]}"
            reading = f"{v['Soggetto']}, {v['periodo']}: {v['ultimo']}. L'ultima volta a questo livello o più su: {v['ultima_volta']}. {yoy_txt}".strip()
        elif lo_gap:
            v["ultima_volta"] = fper(below[0])
            title = spec.get("title_low") or f"{_cap(_breve(cfg))}: {_g(cfg, 'così basso', 'così bassa')} non si vedeva dal {below[0][:4]}"
            reading = f"{v['Soggetto']}, {v['periodo']}: {v['ultimo']}. L'ultima volta a questo livello o più giù: {v['ultima_volta']}. {yoy_txt}".strip()
        else:
            prep = _prep_periodo(last_p)
            if prev_v is not None and v["delta_anno"] != "invariato":
                verso = _g(cfg, "più alto", "più alta") if last_v > prev_v else _g(cfg, "più basso", "più bassa")
                title = spec.get("title_level") or f"{_cap(_breve(cfg))} {verso} di un anno fa: {v['ultimo']} {prep} {v['periodo']}"
            elif prev_v is not None:
                title = spec.get("title_level") or f"{_cap(_breve(cfg))} quasi ferm{_g(cfg, 'o', 'a')} rispetto a un anno fa: {v['ultimo']} {prep} {v['periodo']}"
            else:
                title = spec.get("title_level") or f"{_cap(cfg['soggetto'])}: {v['ultimo']} {prep} {v['periodo']}"
            reading = (f"{yoy_txt} Dal {v['periodo_inizio']} il massimo è stato "
                       f"{v['max']} ({v['periodo_max']}), il minimo {v['min']} ({v['periodo_min']}).").strip()
        when = "storico"
    marks = []
    idx = {p: i for i, p in enumerate(pts_periods)}
    if when != "record":
        marks.append({"i": idx[rec["max"][0]], "v": rec["max"][1], "label": f"max {fper(rec['max'][0])}"})
    if when != "minimo" and rec["min"][0] != rec["max"][0]:
        marks.append({"i": idx[rec["min"][0]], "v": rec["min"][1], "label": f"min {fper(rec['min'][0])}"})
    viz = {
        "type": "line", "periods": pts_periods, "fmt": f,
        "series": [{"name": spec.get("series_name", _cap(cfg["soggetto"])), "c": 0, "pts": [[i, round(val, 4)] for i, (_, val) in enumerate(plot)]}],
        "marks": marks,
    }
    if mode == "yoy":
        viz["baseline"] = 0
    if mode == "index":
        viz["baseline"] = 100
    method = {
        "level": "Serie storica del valore pubblicato da ISTAT. Record = massimo/minimo della serie disponibile; 'ultima volta' = ultimo periodo precedente con un valore pari o più estremo di quello attuale.",
        "yoy": "Variazione percentuale rispetto allo stesso periodo dell'anno precedente, calcolata sui valori pubblicati. Record e 'ultima volta' sono riferiti alla serie delle variazioni.",
        "index": f"Numero indice: valore di ogni periodo diviso per quello del {fper(spec.get('base') or first_p)}, per 100.",
    }[mode]
    return {
        "value": last_v, "valueFmt": f, "valueNote": spec.get("note", fper(last_p)),
        "title": title, "reading": reading, "viz": viz, "vars": v,
        "alt": f"Grafico a linea: {cfg['soggetto']} {_art('dal', v['periodo_inizio'])} {_art('al', v['periodo'])}. Ultimo valore {v['ultimo']}; massimo {v['max']} ({v['periodo_max']}), minimo {v['min']} ({v['periodo_min']}).",
        "table": _table_series(_cap(cfg["soggetto"]), plot, f), "method": method, "period": last_p,
    }


def k_seasonal(cfg, data, spec, ctx):
    """Dati mensili: serie grezza vs corretta per la stagionalità (decomposizione classica)."""
    rows = _rows(cfg, data, spec)
    s = series(rows)
    f = _fmt(cfg, spec)
    k = A.period_step(s[0][0])
    if k == 1:
        raise Skip("serie annuale: niente stagionalità")
    s = s[-12 * spec.get("years", 8):] if k == 12 else s[-4 * spec.get("years", 10):]
    vals = [x for _, x in s]
    dec = A.decompose_additive(vals, k)
    seas = dec["seasonal"][: k]
    # mese con stagionalità massima / minima
    names = [p for p, _ in s[:k]]
    imax = max(range(k), key=lambda i: seas[i])
    imin = min(range(k), key=lambda i: seas[i])
    pname = lambda p: fper(p).split(" ")[0] if k == 12 else fper(p).split(" trimestre")[0] + " trimestre"  # noqa: E731
    amp = seas[imax] - seas[imin]
    adj_last = dec["adjusted"][-1]
    last_p, last_v = s[-1]
    v = {"soggetto": cfg["soggetto"], "Soggetto": _cap(cfg["soggetto"]), "mese_max": pname(names[imax]), "mese_min": pname(names[imin]),
         "ampiezza": _n(amp, f), "periodo": fper(last_p), "ultimo": _n(last_v, f), "corretto": _n(adj_last, f)}
    title = spec.get("title") or f"Il calendario conta: {v['mese_max']} contro {v['mese_min']}"
    reading = spec.get("reading") or (f"Nello stesso anno {cfg['soggetto']} oscilla in media di {v['ampiezza']} fra {v['mese_min']} (minimo) e {v['mese_max']} (massimo). "
                                      f"Tolto l'effetto stagionale, l'ultimo dato ({v['periodo']}) vale {v['corretto']}.")
    viz = {
        "type": "line", "periods": [p for p, _ in s], "fmt": f,
        "series": [
            {"name": "dato grezzo", "c": -1, "faint": True, "pts": [[i, round(x, 4)] for i, x in enumerate(vals)]},
            {"name": "senza stagionalità (stima)", "c": 0, "pts": [[i, round(x, 4)] for i, x in enumerate(dec["adjusted"])]},
        ],
    }
    return {
        "value": amp, "valueFmt": f, "valueNote": "escursione stagionale media nell'anno",
        "title": title, "reading": reading, "viz": viz, "vars": v,
        "alt": f"Due linee: {cfg['soggetto']} grezzo e corretto per la stagionalità, ultimi {len(s)} periodi. Picco stagionale a {v['mese_max']}, minimo a {v['mese_min']}.",
        "table": {"head": ["Periodo", "Grezzo", "Senza stagionalità"], "rows": [[fper(p), _n(x, f), _n(a, f)] for (p, x), a in zip(s, dec["adjusted"])]},
        "method": f"Decomposizione classica additiva (media mobile centrata {'2×12' if k == 12 else '2×4'}): stagionalità = media per {'mese' if k == 12 else 'trimestre'} degli scarti dal trend, centrata a zero; serie corretta = dato − stagionalità. Stima nostra, non la destagionalizzazione ufficiale ISTAT.",
        "period": last_p,
    }


def k_projection(cfg, data, spec, ctx):
    """Trend lineare sugli ultimi N anni + proiezione con intervallo al 90%."""
    rows = _rows(cfg, data, spec)
    s = series(rows)
    k = A.period_step(s[0][0])
    if k != 1:
        # media annua per serie infra-annuali (solo anni completi)
        acc: dict[str, list[float]] = {}
        for p, x in s:
            acc.setdefault(p[:4], []).append(x)
        s = [(y, sum(xs) / len(xs)) for y, xs in sorted(acc.items()) if len(xs) == k]
    f = _fmt(cfg, spec)
    n = spec.get("fit_years", 10)
    hist = s[-n:]
    if len(hist) < 6:
        raise Skip("troppi pochi anni per una proiezione")
    xs = [float(p[:4]) for p, _ in hist]
    ys = [x for _, x in hist]
    fit = A.linear_fit(xs, ys)
    horizon = spec.get("horizon", 5)
    last_year = int(xs[-1])
    fut = A.project_linear(xs, ys, [last_year + h for h in range(1, horizon + 1)])
    full = s[-max(n, spec.get("show_years", 20)):]
    pers = [p for p, _ in full] + [str(last_year + h) for h in range(1, horizon + 1)]
    idx = {p: i for i, p in enumerate(pers)}
    end = fut[-1]
    v = {"soggetto": cfg["soggetto"], "Soggetto": _cap(cfg["soggetto"]), "anno": str(last_year + horizon),
         "proiezione": _n(end["y"], f), "lo": _n(end["lo"], f), "hi": _n(end["hi"], f),
         "ultimo": _n(ys[-1], f), "anno_ultimo": str(last_year), "pendenza": _n(fit["slope"], f, sign=True), "n": str(len(hist))}
    target = spec.get("target")
    if target is not None:
        yrs = A.years_to_cross(xs, ys, target)
        v["target"] = _n(target, f)
        if yrs is None or yrs > 60:
            raise Skip("il trend non raggiunge la soglia in tempi ragionevoli")
        v["anni"] = num(yrs, 0)
        v["anno_soglia"] = str(round(last_year + yrs))
        title = spec.get("title") or f"Quanti anni mancano a quota {v['target']}?"
        reading = spec.get("reading") or f"Se continuasse la tendenza degli ultimi {v['n']} anni ({v['pendenza']} l'anno), {cfg['soggetto']} arriverebbe a {v['target']} intorno al {v['anno_soglia']}."
        value, vf, note = yrs, {"d": 0, "u": " anni"}, f"al {v['anno_soglia']}, se il trend tiene"
    else:
        title = spec.get("title") or f"Dove porta la tendenza: {cfg['soggetto']} nel {v['anno']}"
        reading = spec.get("reading") or f"Proseguendo il trend degli ultimi {v['n']} anni, nel {v['anno']} {cfg['soggetto']} sarebbe intorno a {v['proiezione']} (intervallo al 90%: {v['lo']}–{v['hi']})."
        value, vf, note = end["y"], f, f"stima {v['anno']}, intervallo {v['lo']}–{v['hi']}"
    viz = {
        "type": "line", "periods": pers, "fmt": f,
        "series": [{"name": _cap(cfg["soggetto"]), "c": 0, "pts": [[idx[p], round(x, 4)] for p, x in full]}],
        "proj": [[idx[str(last_year)], round(ys[-1], 4)]] + [[idx[str(int(q["x"]))], round(q["y"], 4)] for q in fut],
        "band": [[idx[str(last_year)], round(ys[-1], 4), round(ys[-1], 4)]] + [[idx[str(int(q["x"]))], round(q["lo"], 4), round(q["hi"], 4)] for q in fut],
    }
    return {
        "value": value, "valueFmt": vf, "valueNote": note, "title": title, "reading": reading, "viz": viz, "vars": v,
        "alt": f"Linea storica {_di(cfg['soggetto'])} con proiezione tratteggiata fino al {v['anno']} e fascia di incertezza.",
        "table": {"head": ["Anno", "Valore", "Proiezione", "Intervallo 90%"], "rows": [[p, _n(x, f), "", ""] for p, x in full] + [[str(int(q["x"])), "", _n(q["y"], f), f"{_n(q['lo'], f)} – {_n(q['hi'], f)}"] for q in fut]},
        "method": f"Retta dei minimi quadrati sugli ultimi {len(hist)} anni{' (medie annue)' if k != 1 else ''}, R² = {num(fit['r2'], 2)}. Intervallo di previsione al 90% (t di Student). È un'estrapolazione meccanica del trend, non una previsione ISTAT.",
        "caution": "Proiezione: mostra dove porterebbe la tendenza recente se continuasse identica. Shock, politiche e cambiamenti demografici possono cambiarla del tutto.",
        "period": hist[-1][0],
    }


def _region_rows(regs: dict[str, float], f: dict, italia: float | None) -> dict:
    rows = [[NAME_BY_ID[k], _n(x, f)] for k, x in sorted(regs.items(), key=lambda kv: -kv[1])]
    if italia is not None:
        rows.append(["Italia", _n(italia, f)])
    return {"head": ["Regione", "Valore"], "rows": rows}


def k_map(cfg, data, spec, ctx):
    """Mappa coropletica regionale con richiami su massimo e minimo; numero = divario."""
    rows = _rows(cfg, data, spec)
    regs, p, italia = _regional(rows, cfg, spec)
    f = _fmt(cfg, spec)
    hi = max(regs, key=regs.get)
    lo = min(regs, key=regs.get)
    gap = regs[hi] - regs[lo]
    ratio = regs[hi] / regs[lo] if regs[lo] > 0 else None
    v = {"soggetto": cfg["soggetto"], "Soggetto": _cap(cfg["soggetto"]), "periodo": fper(p),
         "reg_max": NAME_BY_ID[hi], "reg_min": NAME_BY_ID[lo], "max": _n(regs[hi], f), "min": _n(regs[lo], f),
         "italia": _n(italia, f) if italia is not None else "n.d.", "rapporto": num(ratio, 1) if ratio else "n.d.", "divario": _n(gap, _dfmt(f))}
    use_ratio = spec.get("number", "ratio" if ratio and ratio >= 1.5 else "gap") == "ratio" and ratio
    subj = _breve(cfg)
    if use_ratio:
        title = spec.get("title") or f"{_cap(_in(hi))} {subj} è {v['rapporto']} volte {_g(cfg, 'quello', 'quella')} {_in(lo)}"
    else:
        title = spec.get("title") or f"{v['max']} {_in(hi)}, {v['min']} {_in(lo)}: {v['divario']} di distanza"
    above = sum(1 for x in regs.values() if italia is not None and x > italia)
    reading = spec.get("reading") or (
        f"{v['Soggetto']}, {v['periodo']}: massimo {_in(hi)} ({v['max']}), minimo {_in(lo)} ({v['min']})."
        + (f" Il dato nazionale è {v['italia']}: {above} regioni su {len(regs)} stanno sopra." if italia is not None and cfg.get("rate", True) else ""))
    viz = {"type": "map", "values": {k: round(x, 4) for k, x in regs.items()}, "names": NAME_BY_ID, "fmt": f, "legend": spec.get("legend", _cap(cfg["soggetto"] if len(cfg["soggetto"]) <= 45 else _breve(cfg))), "callouts": [hi, lo]}
    return {
        "value": ratio if use_ratio else gap, "valueFmt": {"d": 1, "u": " volte"} if use_ratio else _dfmt(f), "valueNote": f"rapporto fra {v['reg_max']} e {v['reg_min']}" if use_ratio else f"fra {v['reg_max']} e {v['reg_min']}",
        "title": title, "reading": reading, "viz": viz, "vars": v,
        "alt": f"Mappa delle regioni italiane colorata per {cfg['soggetto']} ({v['periodo']}): massimo {v['reg_max']} {v['max']}, minimo {v['reg_min']} {v['min']}.",
        "table": _region_rows(regs, f, italia), "regional": _regional_block(cfg, regs, p, italia, f),
        "method": "Valori regionali dell'ultimo periodo disponibile; colori su scala continua dal minimo al massimo." + (" Trentino-Alto Adige ricavato dalle province autonome di Bolzano e Trento." if cfg.get("trentino_note") else ""),
        "period": p,
    }


def k_ranking(cfg, data, spec, ctx):
    """Classifica delle regioni (barre) con riferimento Italia; numero = divario Nord/Mezzogiorno."""
    rows = _rows(cfg, data, spec)
    regs, p, italia = _regional(rows, cfg, spec)
    f = _fmt(cfg, spec)
    desc = not spec.get("ascending", False)
    ranked = A.rank(regs, desc)
    weights = ctx.get("population") or {}
    areas: dict[str, list[str]] = {}
    for k in regs:
        areas.setdefault(area_of(k), []).append(k)
    if weights and all(k in weights for k in regs) and cfg.get("rate", True):
        mean = lambda ks: A.weighted_mean({k: regs[k] for k in ks}, weights)  # noqa: E731
        wnote = "medie di ripartizione ponderate per popolazione"
    else:
        mean = lambda ks: sum(regs[k] for k in ks) / len(ks)  # noqa: E731
        wnote = "medie semplici delle regioni"
    nord, sud = mean(areas["Nord"]), mean(areas["Mezzogiorno"])
    v = {"soggetto": cfg["soggetto"], "Soggetto": _cap(cfg["soggetto"]), "periodo": fper(p),
         "primo": NAME_BY_ID[ranked[0][0]], "ultimo_reg": NAME_BY_ID[ranked[-1][0]],
         "nord": _n(nord, f), "sud": _n(sud, f), "divario": _n(abs(nord - sud), _dfmt(f)),
         "italia": _n(italia, f) if italia is not None else "n.d."}
    hl = {ranked[0][0], ranked[-1][0]}
    alto, basso = _g(cfg, "più alto", "più alta"), _g(cfg, "più basso", "più bassa")
    top, bottom = ranked[0][0], ranked[-1][0]
    if spec.get("ascending"):
        top, bottom = bottom, top
    title = spec.get("title") or f"{_cap(_breve(cfg))}: {alto} {_in(top)}, {basso} {_in(bottom)}"
    sopra = "Nord" if nord > sud else "Mezzogiorno"
    reading = spec.get("reading") or (
        f"Nord {v['nord']}, Mezzogiorno {v['sud']} ({v['periodo']}): {v['divario']} di differenza, "
        f"con il {sopra} sopra." + (f" Italia: {v['italia']}." if italia is not None else ""))
    viz = {"type": "bars", "fmt": f, "items": [{"label": NAME_BY_ID[k], "v": round(x, 4), "hl": k in hl} for k, x, _ in ranked]}
    if italia is not None:
        viz["ref"] = {"v": round(italia, 4), "label": "Italia"}
    return {
        "value": nord - sud, "valueFmt": {**_dfmt(f), "sign": True}, "valueNote": "Nord meno Mezzogiorno",
        "title": title, "reading": reading, "viz": viz, "vars": v,
        "alt": f"Barre orizzontali: {cfg['soggetto']} nelle 20 regioni ({v['periodo']}), da {v['primo']} a {v['ultimo_reg']}.",
        "table": _region_rows(regs, f, italia), "regional": _regional_block(cfg, regs, p, italia, f),
        "method": f"Classifica delle regioni nell'ultimo periodo. Nord = 8 regioni settentrionali, Mezzogiorno = 8 regioni del Sud e Isole; {wnote}.",
        "period": p,
    }


def k_race(cfg, data, spec, ctx):
    """Bar chart race delle regioni nel tempo."""
    rows = _rows(cfg, data, spec)
    dim = spec.get("area_dim", cfg.get("area_dim", "REF_AREA"))
    pan = panel(rows, dim)
    step = spec.get("every", 1)
    pers = list(pan.keys())
    keep = pers[::-1][::step][::-1]
    keep = keep[-spec.get("frames", 12):]
    f = _fmt(cfg, spec)
    frames = []
    for p in keep:
        regs = to_regions(pan[p], how=spec.get("aggregate", cfg.get("aggregate", "sum")))
        if len(regs) < 18:
            continue
        frames.append({"period": p, "items": [{"label": NAME_BY_ID[k], "v": round(x, 4)} for k, x in regs.items()]})
    if len(frames) < 4:
        raise Skip("troppi pochi periodi completi")
    first = {i["label"]: i["v"] for i in frames[0]["items"]}
    last = {i["label"]: i["v"] for i in frames[-1]["items"]}
    ch = A.rank_changes(first, last)
    up = max(ch, key=ch.get)
    lead0 = max(first, key=first.get)
    lead1 = max(last, key=last.get)
    v = {"soggetto": cfg["soggetto"], "da": fper(frames[0]["period"]), "a": fper(frames[-1]["period"]), "sale": up, "posti": str(ch[up]), "leader": lead1}
    title = spec.get("title") or (f"{lead1} sorpassa {lead0}: la corsa delle regioni" if lead0 != lead1 else f"{up} rimonta {ch[up]} posizioni: la corsa delle regioni")
    reading = spec.get("reading") or f"{_cap(_art('dal', v['da']))} {_art('al', v['a'])} {lead1} {'resta' if lead0 == lead1 else 'diventa'} prima per {cfg['soggetto']}; chi sale di più è {up} (+{ch[up]} posizioni)."
    top = spec.get("top", 10)
    return {
        "value": float(ch[up]), "valueFmt": {"d": 0, "sign": True, "u": " posizioni"}, "valueNote": f"{up}, {v['da']}–{v['a']}",
        "title": title, "reading": reading, "viz": {"type": "race", "frames": frames, "fmt": f, "top": top}, "vars": v,
        "alt": f"Classifica animata delle prime {top} regioni per {cfg['soggetto']} {_art('dal', v['da'])} {_art('al', v['a'])}.",
        "table": {"head": ["Regione", fper(frames[0]["period"]), fper(frames[-1]["period"])], "rows": [[k, _n(first.get(k, float('nan')), f), _n(last[k], f)] for k in sorted(last, key=lambda k: -last[k])]},
        "method": "Valori regionali per periodo; posizioni in classifica dal più alto al più basso. 'Posizioni guadagnate' = differenza di rango fra primo e ultimo fotogramma.",
        "period": frames[-1]["period"],
    }


def k_change(cfg, data, spec, ctx):
    """Dumbbell: regioni (o categorie) fra due periodi."""
    rows = _rows(cfg, data, spec)
    pers = periods(rows)
    p1 = pers[-1]
    p0 = spec.get("from") or pers[max(0, len(pers) - 1 - spec.get("years_back", 10) * A.period_step(p1))]
    a, _, _ = _regional(rows, cfg, spec, p0)
    b, _, _ = _regional(rows, cfg, spec, p1)
    f = _fmt(cfg, spec)
    keys = sorted(b, key=lambda k: -(b[k] - a.get(k, b[k])))
    keys = [k for k in keys if k in a]
    delta = {k: b[k] - a[k] for k in keys}
    best, worst = keys[0], keys[-1]
    v = {"soggetto": cfg["soggetto"], "Soggetto": _cap(cfg["soggetto"]), "da": fper(p0), "a": fper(p1),
         "best": NAME_BY_ID[best], "worst": NAME_BY_ID[worst], "d_best": _n(delta[best], _dfmt(f), True), "d_worst": _n(delta[worst], _dfmt(f), True)}
    n_up = sum(1 for k in keys if delta[k] > 0)
    N = len(keys)
    subj = _breve(cfg)
    salito, sceso = _g(cfg, "salito", "salita"), _g(cfg, "sceso", "scesa")
    if n_up == N:
        title = f"{_cap(_art('dal', v['da']))} {subj} è {salito} in tutte le {N} regioni"
    elif n_up == 0:
        title = f"{_cap(_art('dal', v['da']))} {subj} è {sceso} in tutte le {N} regioni"
    elif n_up >= N / 2:
        title = f"{_cap(_art('dal', v['da']))} {subj} è {salito} in {n_up} regioni su {N}"
    else:
        title = f"{_cap(_art('dal', v['da']))} {subj} è {sceso} in {N - n_up} regioni su {N}"
    title = spec.get("title") or title
    if n_up and n_up < N:
        reading = (f"Fra {v['da']} e {v['a']} l'aumento maggiore è {_in(best)} ({v['d_best']}), "
                   f"il calo più forte {_in(worst)} ({v['d_worst']}).")
    else:
        big, small = (best, worst) if n_up == N else (worst, best)
        reading = (f"Fra {v['da']} e {v['a']} la variazione più ampia è {_in(big)} ({_n(delta[big], _dfmt(f), True)}), "
                   f"la più contenuta {_in(small)} ({_n(delta[small], _dfmt(f), True)}).")
    reading = spec.get("reading") or reading
    show = keys if len(keys) <= 12 else keys[:6] + keys[-6:]
    return {
        # il numero segue il titolo: regioni in aumento se sono la maggioranza, altrimenti regioni in calo
        "value": float(n_up if n_up >= N / 2 else N - n_up), "valueFmt": {"d": 0, "u": f" su {N}"},
        "valueNote": "regioni in aumento" if n_up >= N / 2 else "regioni in calo",
        "title": title, "reading": reading, "vars": v,
        "viz": {"type": "dumbbell", "aLabel": fper(p0), "bLabel": fper(p1), "fmt": f, "items": [{"label": NAME_BY_ID[k], "a": round(a[k], 4), "b": round(b[k], 4)} for k in show]},
        "alt": f"Grafico a manubrio: {cfg['soggetto']} per regione nel {v['da']} e nel {v['a']}.",
        "table": {"head": ["Regione", v["da"], v["a"]], "rows": [[NAME_BY_ID[k], _n(a[k], f), _n(b[k], f)] for k in keys]},
        "method": f"Confronto fra {v['da']} e {v['a']}." + (" Nel grafico le 6 regioni con la variazione più alta e le 6 con la più bassa; tutte in tabella." if len(keys) > 12 else ""),
        "period": p1,
    }


def k_split(cfg, data, spec, ctx):
    """Confronto fra due categorie di una dimensione (es. uomini/donne) nel tempo."""
    rows = _rows(cfg, data, spec)
    dim = spec["split_dim"]
    ca, cb = spec["a"], spec["b"]
    sa = series(filt(rows, **{dim: ca}))
    sb = series(filt(rows, **{dim: cb}))
    common = sorted(set(p for p, _ in sa) & set(p for p, _ in sb))
    da, db = dict(sa), dict(sb)
    if len(common) < 5:
        raise Skip("serie troppo corte")
    f = _fmt(cfg, spec)
    la, lb = spec["a_label"], spec["b_label"]
    p0, p1 = common[0], common[-1]
    gap1 = db[p1] - da[p1]
    gap0 = db[p0] - da[p0]
    v = {"soggetto": cfg["soggetto"], "a": la, "b": lb, "periodo": fper(p1), "inizio": fper(p0),
         "va": _n(da[p1], f), "vb": _n(db[p1], f), "gap": _n(abs(gap1), _dfmt(f)), "gap0": _n(abs(gap0), _dfmt(f))}
    rel = (abs(gap1) - abs(gap0)) / abs(gap0) if gap0 else 0.0
    crossed = gap0 != 0 and gap1 != 0 and (gap0 > 0) != (gap1 > 0)
    if crossed:
        title = f"{la} {v['va']}, {lb.lower()} {v['vb']}: ordine invertito rispetto {_art('al', v['inizio'])}"
    elif 0.45 <= -rel <= 0.55:
        title = f"{la} {v['va']}, {lb.lower()} {v['vb']}: divario dimezzato {_art('dal', v['inizio'])}"
    elif rel < -0.08:
        title = f"{la} {v['va']}, {lb.lower()} {v['vb']}: divario ridotto {_del(_pct(rel))} {_art('dal', v['inizio'])}"
    elif rel > 0.08:
        title = f"{la} {v['va']}, {lb.lower()} {v['vb']}: divario cresciuto {_del(_pct(rel))} {_art('dal', v['inizio'])}"
    elif v["gap"] == v["gap0"]:
        title = f"{la} {v['va']}, {lb.lower()} {v['vb']}: divario invariato {_art('dal', v['inizio'])}"
    else:
        # variazione entro l'8%: i due valori, non un giudizio ("quasi invariato" nascondeva la direzione)
        title = f"{la} {v['va']}, {lb.lower()} {v['vb']}: divario da {v['gap0']} {_art('nel', v['inizio'])} a {v['gap']} {_art('nel', v['periodo'])}"
    title = spec.get("title") or title
    sopra = la if da[p1] > db[p1] else lb
    sopra0 = la if da[p0] > db[p0] else lb
    # formulazioni senza accordo di genere/numero con le etichette (Uomini, Alimentari, Casa ed energia…)
    reading = spec.get("reading") or (
        f"{_cap(cfg['soggetto'])} {_art('nel', v['periodo'])}: {la.lower()} {v['va']}, {lb.lower()} {v['vb']}. "
        f"Distanza attuale {v['gap']} ({sopra.lower()} sopra); {_art('nel', v['inizio'])} era {v['gap0']}." if not crossed else
        f"{_cap(cfg['soggetto'])} {_art('nel', v['periodo'])}: {la.lower()} {v['va']}, {lb.lower()} {v['vb']}. "
        f"{_cap(_art('nel', v['inizio']))} l'ordine era opposto: {sopra0.lower()} sopra di {v['gap0']}.")
    idx = {p: i for i, p in enumerate(common)}
    return {
        "value": abs(gap1), "valueFmt": _dfmt(f), "valueNote": f"di distanza fra {la.lower()} e {lb.lower()}",
        "title": title, "reading": reading, "vars": v,
        "viz": {"type": "line", "periods": common, "fmt": f, "series": [
            {"name": la, "c": 1, "pts": [[idx[p], round(da[p], 4)] for p in common]},
            {"name": lb, "c": 0, "pts": [[idx[p], round(db[p], 4)] for p in common]},
        ]},
        "alt": f"Due linee: {cfg['soggetto']} per {la.lower()} e {lb.lower()} {_art('dal', v['inizio'])} {_art('al', v['periodo'])}.",
        "table": {"head": ["Periodo", la, lb], "rows": [[fper(p), _n(da[p], f), _n(db[p], f)] for p in common]},
        "method": f"Valori pubblicati da ISTAT per {la.lower()} e {lb.lower()}; distanza = differenza assoluta nello stesso periodo.",
        "period": p1,
    }


def k_waffle(cfg, data, spec, ctx):
    """'Se l'Italia fosse 100 persone': quote di una dimensione categoriale."""
    rows = _rows(cfg, data, spec)
    dim = spec["split_dim"]
    vals = by(rows, dim)
    p = max(r["TIME_PERIOD"] for r in rows)
    cats = spec["categories"]  # lista di [codice, etichetta]
    shares = {lab: sum(vals.get(c, 0) for c in (code if isinstance(code, list) else [code])) for code, lab in cats}
    if any(x <= 0 for x in shares.values()):
        raise Skip("categorie mancanti")
    hundred = A.italy_of_100(shares)
    labels = list(shares)
    top = labels[spec.get("focus", 0)]
    v = {"soggetto": cfg["soggetto"], "periodo": fper(p), "focus": top, "n": str(hundred[top])}
    title = spec.get("title") or f"Se l'Italia fosse 100 persone, {hundred[top]} sarebbero: {top.lower()}"
    reading = spec.get("reading") or ("Su 100: " + ", ".join(f"{l} {hundred[l]}" for l in labels) + f" ({v['periodo']}). Quote arrotondate in modo che la somma faccia 100.")
    colors = spec.get("colors", list(range(len(labels))))
    return {
        "value": float(hundred[top]), "valueFmt": {"d": 0, "u": " su 100"}, "valueNote": top.lower(),
        "title": title, "reading": reading, "vars": v,
        "viz": {"type": "waffle", "unit": spec.get("unit", "persone"), "groups": [{"label": l, "n": hundred[l], "c": colors[i]} for i, l in enumerate(labels)]},
        "alt": f"Griglia di 100 punti: " + ", ".join(f"{hundred[l]} {l.lower()}" for l in labels) + ".",
        "table": {"head": ["Categoria", "Valore ISTAT", "Su 100"], "rows": [[l, _n(shares[l], _fmt(cfg, spec)), hundred[l]] for l in labels]},
        "method": "Quote calcolate sui valori ISTAT dell'ultimo periodo e arrotondate a 100 con il metodo dei resti maggiori (la somma fa sempre 100).",
        "period": p,
    }


def k_pyramid(cfg, data, spec, ctx):
    rows = _rows(cfg, data, spec)
    age_dim, sex_dim = spec["age_dim"], spec["sex_dim"]
    ages = spec["ages"]  # lista di [codice o lista codici, etichetta]
    p1 = max(r["TIME_PERIOD"] for r in rows)
    pers = periods(rows)
    p0 = spec.get("compare") or pers[0]

    def prof(p, sex):
        d = by(filt(rows, **{sex_dim: sex}), age_dim, p)
        return [sum(d.get(c, 0) for c in (code if isinstance(code, list) else [code])) for code, _ in ages]

    L, R = prof(p1, spec["left"]), prof(p1, spec["right"])
    L0, R0 = prof(p0, spec["left"]), prof(p0, spec["right"])
    if sum(L) == 0 or sum(R) == 0:
        raise Skip("profilo vuoto")
    f = _fmt(cfg, spec)
    labels = [lab for _, lab in ages]
    old = spec.get("old_from", len(ages) - 4)
    sh1 = (sum(L[old:]) + sum(R[old:])) / (sum(L) + sum(R)) * 100
    sh0 = (sum(L0[old:]) + sum(R0[old:])) / (sum(L0) + sum(R0)) * 100 if sum(L0) else None
    v = {"periodo": fper(p1), "confronto": fper(p0), "quota": num(sh1, 1), "quota0": num(sh0, 1) if sh0 else "n.d.", "classe": labels[old]}
    title = spec.get("title") or f"Dal {p0[:4]} a oggi la piramide si è capovolta?"
    reading = spec.get("reading") or f"Le persone con {v['classe']} anni e più sono il {v['quota']}% (nel {v['confronto']} erano il {v['quota0']}%)."
    return {
        "value": sh1, "valueFmt": {"d": 1, "u": "%"}, "valueNote": f"ha {v['classe']} anni o più",
        "title": title, "reading": reading, "vars": v,
        "viz": {"type": "pyramid", "ages": labels, "left": L, "right": R, "leftLabel": spec.get("left_label", "Uomini"), "rightLabel": spec.get("right_label", "Donne"),
                "cmpLeft": L0, "cmpRight": R0, "cmpLabel": fper(p0), "fmt": f},
        "alt": f"Piramide delle età {v['periodo']} con il profilo del {v['confronto']} per confronto.",
        "table": {"head": ["Età", f"{spec.get('left_label', 'Uomini')} {p1}", f"{spec.get('right_label', 'Donne')} {p1}", f"Totale {p0}"], "rows": [[labels[i], _n(L[i], f), _n(R[i], f), _n(L0[i] + R0[i], f)] for i in range(len(labels))]},
        "method": f"Popolazione per classe di età e sesso al {v['periodo']}; linea = profilo al {v['confronto']}.",
        "period": p1,
    }


def k_gini(cfg, data, spec, ctx):
    """Concentrazione fra regioni: curva di Lorenz e indice di Gini (ponderato per popolazione)."""
    rows = _rows(cfg, data, spec)
    regs, p, _ = _regional(rows, cfg, spec)
    pop = ctx.get("population") or {}
    mode = spec.get("weights", "population")  # population: valori per persona; none: quote
    if mode == "population":
        if not all(k in pop for k in regs):
            raise Skip("popolazione regionale non disponibile")
        w = [pop[k] for k in regs]
        totals = [regs[k] * pop[k] for k in regs] if spec.get("per_capita", True) else list(regs.values())
        vals = [t / pw for t, pw in zip(totals, w)]
    else:
        w = None
        vals = list(regs.values())
    g = A.gini(vals, w)
    pts = A.lorenz(vals, w)
    # quanta parte del totale va al 20% di popolazione con valori più bassi
    bottom = next(y for x, y in pts if x >= 0.2 - 1e-9) if pts else 0
    v = {"soggetto": cfg["soggetto"], "gini": num(g, 3), "periodo": fper(p), "quota20": num(bottom * 100, 1)}
    title = spec.get("title") or f"Quanto è diseguale l'Italia per {spec.get('tema', cfg['soggetto'])}?"
    reading = spec.get("reading") or f"Indice di Gini fra regioni: {v['gini']} (0 = tutte uguali, 1 = tutto in una). Il primo 20% della popolazione, nelle regioni dai valori più bassi, ha il {v['quota20']}% del totale ({v['periodo']})."
    return {
        "value": g, "valueFmt": {"d": 3}, "valueNote": "indice di Gini fra regioni",
        "title": title, "reading": reading, "vars": v,
        "viz": {"type": "lorenz", "pts": [[round(x, 4), round(y, 4)] for x, y in pts], "gini": round(g, 4), "xLabel": "quota di popolazione", "yLabel": f"quota del totale"},
        "alt": f"Curva di Lorenz {_di(cfg['soggetto'])} fra le regioni, indice di Gini {v['gini']}.",
        "table": {"head": ["Quota popolazione", "Quota cumulata"], "rows": [[num(x * 100, 1) + "%", num(y * 100, 1) + "%"] for x, y in pts]},
        "method": "Indice di Gini fra regioni ponderato per popolazione residente (curva di Lorenz a trapezi). Misura le differenze fra medie regionali, non fra individui: la disuguaglianza fra persone è più alta.",
        "period": p,
    }


def k_per_capita(cfg, data, spec, ctx):
    """Valori assoluti regionali rapportati alla popolazione (per 1.000 o 100.000 abitanti)."""
    rows = _rows(cfg, data, spec)
    regs, p, italia = _regional(rows, cfg, spec)
    pop = ctx.get("population") or {}
    if not all(k in pop for k in regs):
        raise Skip("popolazione regionale non disponibile")
    per = spec.get("per", 1000)
    rate = {k: A.per_n(regs[k], pop[k], per) for k in regs}
    it = A.per_n(sum(regs.values()), sum(pop[k] for k in regs), per)
    f = {"d": spec.get("d", 1)}
    ranked = A.rank(rate)
    hi, lo = ranked[0][0], ranked[-1][0]
    perlab = num(per, 0)
    v = {"soggetto": cfg["soggetto"], "per": perlab, "periodo": fper(p), "reg_max": NAME_BY_ID[hi], "reg_min": NAME_BY_ID[lo],
         "max": num(rate[hi], f["d"]), "min": num(rate[lo], f["d"]), "italia": num(it, f["d"])}
    title = spec.get("title") or f"Ogni {perlab} abitanti: {v['reg_max']} in testa, {v['reg_min']} in coda"
    reading = spec.get("reading") or f"In Italia {v['italia']} ogni {perlab} abitanti ({v['periodo']}). Si va da {v['min']} in {v['reg_min']} a {v['max']} in {v['reg_max']}."
    return {
        "value": it, "valueFmt": f, "valueNote": f"ogni {perlab} abitanti, Italia",
        "title": title, "reading": reading, "vars": v,
        "viz": {"type": "bars", "fmt": f, "ref": {"v": round(it, 4), "label": "Italia"}, "items": [{"label": NAME_BY_ID[k], "v": round(x, 4), "hl": k in (hi, lo)} for k, x, _ in ranked]},
        "alt": f"Barre: {cfg['soggetto']} ogni {perlab} abitanti per regione ({v['periodo']}).",
        "table": {"head": ["Regione", f"Ogni {perlab} ab."], "rows": [[NAME_BY_ID[k], num(x, f["d"])] for k, x, _ in ranked]},
        "method": f"Valore regionale diviso per la popolazione residente della regione (dataset popolazione ISTAT, ultimo anno disponibile), moltiplicato per {perlab}. La media Italia è calcolata sulla somma delle regioni.",
        "period": p,
    }


def k_scatter(cfg, data, spec, ctx):
    """Relazione fra due indicatori regionali (x da un altro tema)."""
    rows = _rows(cfg, data, spec)
    yreg, p, _ = _regional(rows, cfg, spec)
    other = ctx["all_data"].get(spec["x_theme"])
    ocfg = ctx["configs"].get(spec["x_theme"])
    if not other or not ocfg:
        raise Skip("tema x non disponibile")
    xrows = _rows(ocfg, other, {"query": spec.get("x_query"), "filter": spec.get("x_filter", {})})
    xreg, px, _ = _regional(xrows, ocfg, {"aggregate": spec.get("x_aggregate", ocfg.get("aggregate", "sum"))})
    keys = [k for k in yreg if k in xreg]
    xs = [xreg[k] for k in keys]
    ys = [yreg[k] for k in keys]
    r = A.pearson(xs, ys)
    fit = A.linear_fit(xs, ys)
    z = A.zscores([y - (fit["intercept"] + fit["slope"] * x) for x, y in zip(xs, ys)])
    outlier = keys[max(range(len(keys)), key=lambda i: abs(z[i]))]
    fy, fx = _fmt(cfg, spec), spec.get("x_fmt", ocfg.get("fmt", {"d": 1}))
    strength = "forte" if abs(r) >= 0.7 else "moderata" if abs(r) >= 0.4 else "debole"
    v = {"r": num(r, 2), "forza": strength, "x": spec["x_label"], "y": spec["y_label"], "fuori": NAME_BY_ID[outlier]}
    title = spec.get("title") or f"{spec['y_label']} e {spec['x_label'].lower()} vanno insieme?"
    reading = spec.get("reading") or (f"Fra le regioni la correlazione è {strength} (r = {v['r']}): {'dove uno è più alto, tende a esserlo anche l’altro' if r > 0 else 'dove uno è più alto, l’altro tende a essere più basso'}. "
                                      f"La regione più lontana dalla tendenza è {v['fuori']}.")
    return {
        "value": r, "valueFmt": {"d": 2}, "valueNote": "correlazione di Pearson (r)",
        "title": title, "reading": reading, "vars": v,
        "viz": {"type": "scatter", "xLabel": spec["x_label"], "yLabel": spec["y_label"], "xFmt": fx, "yFmt": fy, "fit": {"slope": fit["slope"], "intercept": fit["intercept"]},
                "points": [{"label": NAME_BY_ID[k], "x": round(xreg[k], 4), "y": round(yreg[k], 4), "hl": k == outlier or xreg[k] in (max(xs), min(xs))} for k in keys]},
        "alt": f"Grafico a dispersione delle regioni: {spec['x_label']} (asse orizzontale, {fper(px)}) e {spec['y_label']} (verticale, {fper(p)}), r = {v['r']}.",
        "table": {"head": ["Regione", spec["x_label"], spec["y_label"]], "rows": [[NAME_BY_ID[k], _n(xreg[k], fx), _n(yreg[k], fy)] for k in keys]},
        "method": f"Correlazione di Pearson fra i valori regionali ({spec['x_label']}: {fper(px)}; {spec['y_label']}: {fper(p)}) e retta dei minimi quadrati. Regione evidenziata = residuo con z-score più alto. Correlazione non è causalità.",
        "period": p,
    }


KINDS: dict[str, Callable[..., dict]] = {
    "trend": k_trend, "seasonal": k_seasonal, "projection": k_projection, "map": k_map, "ranking": k_ranking,
    "race": k_race, "change": k_change, "split": k_split, "waffle": k_waffle, "pyramid": k_pyramid,
    "gini": k_gini, "per_capita": k_per_capita, "scatter": k_scatter,
}


def population_weights(all_data: dict, configs: dict) -> dict[str, float]:
    cfg = configs.get("popolazione")
    if not cfg or "popolazione" not in all_data or "pop_query" not in cfg:
        return {}
    rows = _rows(cfg, all_data["popolazione"], {"query": cfg["pop_query"], "filter": cfg.get("pop_filter", {})})
    regs, _, _ = _regional(rows, cfg, {"aggregate": "sum"})
    return regs


def _check(card: dict) -> None:
    """Controlli di coerenza: niente NaN/inf, titoli e frasi non vuoti, segnaposto risolti."""
    def walk(x: Any):
        if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
            raise Skip("valore non finito")
        if isinstance(x, dict):
            for y in x.values():
                walk(y)
        elif isinstance(x, list):
            for y in x:
                walk(y)
    walk({k: v for k, v in card.items() if k != "table"})
    for k in ("title", "reading"):
        if not card[k] or "{" in card[k]:
            raise Skip(f"{k} non valido")


def build_cards(cfg: dict, data: dict, all_data: dict, source: dict, configs: dict | None = None,
                query_sources: dict | None = None) -> list[dict]:
    configs = configs or {}
    ctx = {"population": population_weights(all_data, configs), "all_data": all_data, "configs": configs}
    out = []
    for i, spec in enumerate(cfg["cards"]):
        try:
            res = KINDS[spec["kind"]](cfg, data, spec, ctx)
        except (Skip, ValueError, KeyError, ZeroDivisionError) as e:
            print(f"    – card {cfg['id']}#{i} ({spec['kind']}) scartata: {type(e).__name__}: {e}")
            continue
        v = SafeDict(res.pop("vars"))
        if "title" in spec and spec["kind"] not in ("trend",):
            res["title"] = spec["title"].format_map(v)
        if "reading" in spec:
            res["reading"] = spec["reading"].format_map(v)
        persp = spec["perspective"]
        card = {
            "id": f"{cfg['id']}-{spec.get('slug', persp)}",
            "theme": cfg["id"], "themeTitle": cfg["title"],
            "perspective": persp, "perspectiveLabel": PERSPECTIVE_LABEL[persp],
            "source": (query_sources or {}).get(spec.get("query", next(iter(cfg["queries"]))), source),
            **res,
        }
        if spec.get("method_note"):
            card["method"] += " " + spec["method_note"]
        if spec.get("caution"):
            card["caution"] = spec["caution"]
        try:
            _check(card)
        except Skip as e:
            print(f"    – card {card['id']} scartata: {e}")
            continue
        if card.get("regional") and any(c.get("regional", {}).get("values") == card["regional"]["values"] for c in out):
            print(f"    – card {card['id']} scartata: stessi dati regionali di una card precedente")
            continue
        out.append(card)
    return out
