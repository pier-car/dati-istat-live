# Istante — l'Italia nei dati ISTAT, ogni giorno

Sito statico che ogni mattina scarica dati ufficiali ISTAT dall'API SDMX, li
rianalizza (serie storiche, territorio, persone, disuguaglianze, proporzioni,
relazioni, proiezioni) e pubblica **3 temi × 3 prospettive = 9 card** animate,
ognuna esportabile come **Instagram Story 1080×1920** (MP4 H.264 generato in CI).

Progetto indipendente, non affiliato a ISTAT. Dati ISTAT con licenza CC BY 4.0.

## Come funziona

```
pipeline/ (Python)          public/data/*.json        src/ (Astro + TS)          GitHub Actions
 API SDMX ISTAT  ──fetch──▶  store/<tema>.json   ──▶   pagine statiche      ──▶  Pages + MP4 story
 throttling+cache            themes/, latest,          motore Canvas unico
 analisi + test              archive/, sources         (card, story, OG)
```

1. **`pipeline/build.py`** legge un file TOML per tema (`pipeline/themes/*.toml`),
   scarica i dati con il client `istat/client.py` (1 richiesta ogni 13 s, retry
   con backoff, cache su disco), salva l'ultimo dato valido in `pipeline/store/`,
   calcola le card (`istat/cards.py`, funzioni in `istat/analysis.py`), sceglie i
   temi del giorno (`istat/selection.py`) e scrive i JSON in `public/data/`.
2. **Astro** genera le pagine: home "Oggi in Italia in 3 numeri", `/stories/`,
   `/archivio/` (una pagina per giorno), `/metodo/`, `/come-usare-le-story/`.
3. Il **motore di visualizzazione** (`src/viz/`) è un solo renderer Canvas 2D,
   deterministico rispetto al tempo: lo stesso codice disegna la card sul sito,
   l'anteprima della story, ogni fotogramma del video e l'immagine Open Graph.
4. **`scripts/render-stories.mjs`** apre la pagina tecnica `/render/` in
   Chromium (Playwright), disegna 300 fotogrammi (10 s a 30 fps) e li passa a
   ffmpeg → MP4 H.264 yuv420p `+faststart` (compatibile con Instagram), più
   PNG del fotogramma finale e OG 1200×630.

### Robustezza
- Se un dataset non risponde si usa l'ultimo dato valido di `pipeline/store/`
  (versionato nel repo) e la card mostra "dato in cache" con la data
  dell'ultimo download riuscito. Se un tema non ha dati validi viene escluso.
- Nessun numero inventato: una card che non si può calcolare viene scartata
  (`Skip`), mai riempita con valori di esempio. Le fixture sintetiche esistono
  solo nei test (`pipeline/tests/`) e non finiscono mai nel sito.
- Se non ci sono almeno 3 temi validi, resta pubblicato il pacchetto precedente.

## Aggiungere un dataset (un file per tema)

Crea `pipeline/themes/<id>.toml`:

```toml
title = "Lavoro"                     # nome del tema
dataflow = "151_874"                 # id del dataflow ISTAT
name = "Tasso di disoccupazione"     # nome leggibile della fonte
frequency = "mensile"
dimensions = "territorio, sesso, età" # descrizione per la pagina Metodo
soggetto = "il tasso di disoccupazione"  # usato nei titoli e nelle frasi
fmt = { d = 1, u = "%" }             # formato: decimali, unità

[queries.italia]                     # una richiesta SDMX: dataflow/key
key = "M.IT.UNEM_R.N.9.Y15-74"
start = "2004"

[[cards]]
kind = "trend"                       # vedi elenco sotto
perspective = "tempo"
query = "italia"
```

Tipi di card (`kind`): `trend` (serie, record, "ultima volta che…", anche
`mode = "yoy"` o `"index"`), `seasonal` (destagionalizzazione), `projection`
(trend lineare con intervallo al 90%, `target` per "quanti anni mancano"),
`map` (coropletica), `ranking` (classifica + divario Nord/Mezzogiorno), `race`
(bar chart race), `change` (prima/dopo per regione), `split` (due categorie,
es. uomini/donne), `waffle` ("se l'Italia fosse 100 persone"), `pyramid`,
`gini` (Lorenz + Gini fra regioni), `per_capita` (per 1.000 abitanti),
`scatter` (correlazione con un indicatore di un altro tema). Titolo e frase
sono generati dai numeri; si possono sovrascrivere con `title`/`reading` e
segnaposto `{...}`.

Per scoprire codici e dimensioni di un dataflow: aggiungi l'id in
`pipeline/explore_targets.json` e lancia il workflow **Esplora metadati ISTAT**
(o `cd pipeline && python explore.py`): scrive in `pipeline/meta/` le
dimensioni e i codici realmente presenti.

## In locale

```bash
npm ci
pip install -r pipeline/requirements.txt pytest
cd pipeline && python -m pytest -q && python build.py && cd ..   # dati reali (lento: rate limit ISTAT)
npm run build && npm run preview                                  # http://localhost:4321
npm run lint && npm run check && npm test                         # qualità
node scripts/verify.mjs --base http://localhost:4321/ --out shots # screenshot + errori console/rete
node scripts/render-stories.mjs --base http://localhost:4321/ --out dist  # MP4 (serve ffmpeg + Playwright)
```

`ISTAT_OFFLINE=1 python build.py` ricostruisce tutto da cache/store senza rete.

## GitHub Pages e automazioni

- **`.github/workflows/daily.yml`** — ogni giorno alle 05:20 UTC (06:20 ora
  italiana d'inverno, 07:20 d'estate) e a mano (`workflow_dispatch`, anche con
  una data): dati → commit dei JSON (ultimo dato valido) → build → video delle
  story (artifact `story-del-giorno`, conservato 30 giorni, e pagina
  `/stories/`) → verifica Playwright → deploy su Pages (solo da `main`).
  I video dei 6 giorni precedenti vengono ripresi dal sito pubblicato.
- **`.github/workflows/explore.yml`** — esplorazione dei metadati ISTAT.

Per attivare Pages: *Settings → Pages → Build and deployment → Source: GitHub
Actions*. Con repository privato Pages richiede un piano GitHub a pagamento
(Pro/Team); in alternativa rendere pubblico il repository. Poi lanciare a mano
*Actions → Aggiornamento giornaliero → Run workflow*.

## Scelte (motivate in una riga)

- **Astro + TypeScript**: HTML statico già pronto per SEO e Lighthouse, JS solo
  dove serve (le card), build semplice per GitHub Pages.
- **Canvas 2D invece di SVG/D3 per i grafici**: un'unica funzione disegna web,
  story, video e OG in modo identico e deterministico; accessibilità garantita
  da `aria-label` descrittivi e tabelle dati per ogni card.
- **Nessuna libreria di animazione (GSAP)**: le animazioni sono funzioni pure
  del tempo `t`, necessarie per fotogrammi riproducibili nel video.
- **Python senza pandas**: dipendenze minime (solo `requests`) e calcoli
  trasparenti, tutti testati.
- **Decomposizione classica invece di STL**: implementabile e verificabile in
  poche righe; dichiarata come stima nostra, non destagionalizzazione ufficiale.
- **Rotazione dei temi**: con N temi la garanzia "nessuna ripetizione nei 7
  giorni precedenti" richiede N ≥ 24; con meno temi si sceglie quello a riposo
  da più tempo (con 12 temi nessuna ripetizione per 3 giorni consecutivi).
- **Story sempre in tema scuro**: più contrasto e resa migliore su Instagram.
- **Dati committati nel repo** (`public/data`, `pipeline/store`): l'ultimo dato
  valido sopravvive a qualunque guasto dell'API e l'archivio è versionato.
- **Mappa**: confini regionali da `@svg-maps/italy` (CC BY 4.0), Trentino-Alto
  Adige come regione unica.
- **Palette "Bollettino"** (terracotta, petrolio, ocra, oliva, prugna su carta
  calda / inchiostro notte), validata per daltonismo e contrasto.
