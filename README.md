# Istante — l'Italia nei dati ISTAT, ogni giorno

Sito statico che ogni mattina scarica dati ufficiali ISTAT dall'API SDMX, li
rianalizza (serie storiche, territorio, persone, disuguaglianze, proporzioni,
relazioni, proiezioni) e pubblica **3 temi × 3 prospettive = 9 card** animate,
ognuna esportabile come **Instagram Story 1080×1920** (registrata nel browser; MP4 H.264 anche in CI, su richiesta).

Progetto indipendente, non affiliato a ISTAT. Dati ISTAT con licenza CC BY 4.0.

## Come funziona

```
pipeline/ (Python)          public/data/*.json        src/ (Astro + TS)          GitHub Actions
 API SDMX ISTAT  ──fetch──▶  store/<tema>.json   ──▶   pagine statiche      ──▶  Vercel + MP4 story
 throttling+cache            themes/, latest,          motore Canvas unico
 analisi + test              archive/, sources         (card, story, OG)
```

1. **`pipeline/build.py`** legge un file TOML per tema (`pipeline/themes/*.toml`),
   costruisce le chiavi SDMX dai filtri per dimensione verificandole sulle
   codelist (`istat/metadata.py`, metadati in `pipeline/meta/`), scarica i dati
   con `istat/client.py` (1 richiesta ogni 20 s, mai in parallelo, backoff
   esponenziale su timeout/5xx/429, stop dopo un secondo 429, budget massimo di
   richieste per run, cache su disco), salva ogni query in
   `pipeline/store/<tema>/<query>.json` con provenienza (`istat/store.py`),
   calcola le card (`istat/cards.py`, funzioni in `istat/analysis.py`), sceglie i
   temi del giorno (`istat/selection.py`) e scrive i JSON in `public/data/`.
2. **Astro** genera le pagine: home "Oggi in Italia in 3 numeri", `/temi/`
   (tutti i temi per area, una pagina per tema), `/regioni/` (una pagina per
   regione con gli indicatori delle card territoriali, confrontati con l'Italia:
   campo `regional` delle card, nessun calcolo aggiuntivo), `/stories/`,
   `/archivio/` (una pagina per giorno), `/metodo/`, `/come-usare-le-story/`.
   Per la diffusione: anteprime social 1200×630 generate in build
   (`src/pages/og/`, con `@napi-rs/canvas` e lo stesso motore di disegno),
   `sitemap.xml`, `robots.txt`, feed `rss.xml`, manifest e icone per
   "aggiungi a schermata Home", pulsanti Condividi / WhatsApp / Copia link.
3. Il **motore di visualizzazione** (`src/viz/`) è un solo renderer Canvas 2D,
   deterministico rispetto al tempo: lo stesso codice disegna la card sul sito,
   l'anteprima della story, ogni fotogramma del video e l'immagine Open Graph.
4. **`scripts/render-stories.mjs`** apre la pagina tecnica `/render/` in
   Chromium (Playwright), disegna 300 fotogrammi (10 s a 30 fps) e li passa a
   ffmpeg → MP4 H.264 yuv420p `+faststart` (compatibile con Instagram), più
   PNG del fotogramma finale e OG 1200×630.

### Robustezza
- Ogni file di `pipeline/store/` registra URL, dataflow e versione, DSD e
  versione, data di acquisizione, righe, valori mancanti scartati, hash,
  ultimo periodo, unità (`UNIT_MEASURE`, `UNIT_MULT`) e `OBS_STATUS`.
- Una query acquisita da meno di 20 ore (`ISTAT_FRESH_HOURS`) non viene
  riscaricata: un run interrotto riprende senza download duplicati.
- Una risposta vuota, con meno della metà delle righe salvate o con un ultimo
  periodo precedente **non sostituisce** il dato valido.
- Stato di ogni fonte in `sources.json` e nelle card: `ok` (aggiornato),
  `stale` (download fallito: ultimo dato valido), `old` (ultimo periodo
  molto indietro rispetto alla frequenza), `missing` (mai acquisito),
  `error` (codici non presenti nelle codelist, metadati o analisi non validi).
  I valori con `OBS_STATUS = P` sono segnalati come provvisori.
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

[queries.italia]                     # una richiesta SDMX
filters = { FREQ = "M", REF_AREA = "IT" }   # per dimensione: chiave costruita e verificata sulle codelist
start = "2004"                       # startPeriod (anche end = endPeriod)
# key = "M.IT...."                   # in alternativa, chiave SDMX esplicita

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
`pipeline/explore_targets.json` (il push avvia il workflow **ISTAT · metadati**,
oppure `cd pipeline && python explore.py <id>`): scrive in `pipeline/meta/`
catalogo, DSD, codelist, concept scheme e disponibilità, con data e URL di
acquisizione, e un riepilogo per dataflow in `pipeline/meta/flows/<id>.json`.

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

## Deploy (Vercel) e automazioni

Il sito è pubblicato da **Vercel** (build `npm run build`, output `dist/`), che
legge i JSON committati in `public/data/` e pubblica ogni push su `main`.

- **`.github/workflows/istat-dati.yml`** — ogni giorno alle 05:20 UTC (06:20
  ora italiana d'inverno, 07:20 d'estate; lo `schedule` di GitHub parte solo da
  `main`), a mano (`workflow_dispatch`, con data ed eventuali video delle story)
  e al push di `pipeline/themes/**` sul branch di sviluppo: test → acquisizione →
  verifica del sito con i nuovi dati (lint, tipi, test, build) → commit sul
  branch da cui è partito il run. Da `main` l'edizione del giorno va quindi in
  produzione da sola. `public/data` si aggiorna solo se la verifica del sito
  passa; `pipeline/store` e `pipeline/meta` (ultimo dato valido) vengono salvati
  comunque.
- **`.github/workflows/istat-metadati.yml`** — metadati SDMX, commit dopo ogni
  dataflow.
- I due workflow condividono il gruppo di concorrenza `istat-api`: ISTAT non
  viene mai interrogato da due run contemporaneamente. Nessun rilancio
  automatico.

### Instagram (post automatico del giorno)

Ogni build genera un carosello del giorno, 1080×1350 JPEG:
- copertina con **un** numero e la sua spiegazione (prima card del primo tema), più gli
  altri temi come anticipazioni senza numero, ciascuna con la slide in cui si trova;
- una slide per ognuno dei 3 temi;
- "La tua regione": valore più alto e più basso fra le regioni per ogni tema con una
  card territoriale;
- chiusura ("Domani altri 3 dei 34 temi").

I file sono in `/social/<data>/*.jpg`. `/social/latest.json` riporta data, immagini e
didascalia: la prima riga è il numero di copertina, la seconda la firma con la data
("Oggi in Italia in 3 numeri · …"), che lo script usa per non pubblicare due volte lo
stesso giorno, anche se il post è stato fatto a mano. Seguono fonte ISTAT e licenza
CC BY 4.0.

- **`.github/workflows/instagram.yml`** parte quando il run *giornaliero* di
  `istat-dati.yml` su `main` finisce con successo (per `workflow_run` il file
  deve essere su `main`), oppure a mano: in quel caso è una prova a secco
  (`dry_run`), salvo indicazione contraria.
- `scripts/instagram_publish.py` attende con tentativi limitati che il deploy
  Vercel pubblichi `latest.json` con la data di oggi e controlla che le immagini
  rispondano. Se nelle ultime pubblicazioni c'è già il post di quella data non
  ripubblica. Altrimenti crea i contenitori del carosello e lo pubblica. Nessun
  rilancio automatico: se qualcosa fallisce il run si chiude con errore.
- Senza segreti il workflow fa solo la prova a secco.

**Pubblicazione a mano** (finché manca il token, o in alternativa): la pagina
**`/social/`** mostra le immagini del giorno, con "Condividi tutte", "Scarica" e
"Copia didascalia". Non è pubblica: è `noindex`, fuori da sitemap e menu, e
`middleware.ts` (Vercel Routing Middleware) chiede una password. La password si
imposta su Vercel → Settings → Environment Variables → `SOCIAL_PASSWORD`
(Production), poi si rifà il deploy; il nome utente può essere qualsiasi. Senza la
variabile la pagina resta chiusa. Immagini e `latest.json` restano pubblici,
perché servono a Instagram.

Configurazione (una volta):

1. Account Instagram **professionale** (Business o Creator).
2. Su developers.facebook.com creare un'app con il prodotto **Instagram API
   with Instagram Login**, con permessi `instagram_business_basic` e
   `instagram_business_content_publish`, e generare un **token di lunga
   durata**: scade dopo 60 giorni, va rinnovato (refresh) prima della scadenza.
3. In GitHub → Settings → Secrets and variables → Actions:
   - segreti `IG_USER_ID` (ID dell'account Instagram) e `IG_ACCESS_TOKEN`;
   - variabili facoltative `SITE_URL` (dominio del sito),
     `IG_GRAPH_HOST` (`graph.facebook.com` se si usa il login Facebook,
     altrimenti `graph.instagram.com`) e `IG_API_VERSION`.
4. Prova: Actions → *Instagram · post del giorno* → Run workflow con `dry_run`
   attivo. Poi un run con `dry_run` disattivato pubblica davvero.

### Motori di ricerca

- Ogni pagina ha titolo e descrizione propri, URL canonico, anteprima social e
  dati strutturati schema.org (`WebSite` in home, `Dataset` e `BreadcrumbList`
  su temi e regioni), `robots` con `max-image-preview:large` (Google Discover).
- `sitemap.xml` e `robots.txt` si generano a ogni build con l'indirizzo del sito
  (`SITE_URL`, altrimenti il dominio di produzione Vercel).
- **Google Search Console**: aggiungere la proprietà; per la verifica con meta
  tag impostare su Vercel la variabile `GOOGLE_SITE_VERIFICATION` (solo il
  codice) e rifare il deploy, oppure verificare il dominio via DNS. Poi inviare
  `https://<dominio>/sitemap.xml`.
- Con un dominio proprio: aggiungerlo su Vercel come dominio di produzione e
  impostare `SITE_URL=https://<dominio>` così canonici, sitemap e story usano
  quell'indirizzo.

## Scelte (motivate in una riga)

- **Astro + TypeScript**: HTML statico già pronto per SEO e Lighthouse, JS solo
  dove serve (le card), build statica semplice su Vercel.
- **Canvas 2D invece di SVG/D3 per i grafici**: un'unica funzione disegna web,
  story, video e OG in modo identico e deterministico; accessibilità garantita
  da `aria-label` descrittivi e tabelle dati per ogni card.
- **Nessuna libreria di animazione (GSAP)**: le animazioni sono funzioni pure
  del tempo `t`, necessarie per fotogrammi riproducibili nel video.
- **Python senza pandas**: dipendenze minime (solo `requests`) e calcoli
  trasparenti, tutti testati.
- **Decomposizione classica invece di STL**: implementabile e verificabile in
  poche righe; dichiarata come stima nostra, non destagionalizzazione ufficiale.
- **Rotazione dei temi** (`pipeline/istat/selection.py`): fra tutte le terne si
  sceglie quella con la penalità più bassa. Con 16 temi ogni tema torna dopo 4-8
  giorni; i temi simili (chiave `famiglia` nel tema o stesso dataflow, per esempio
  i quattro sul lavoro) non escono mai insieme né in due giorni di fila; aree
  diverse nello stesso giorno quando possibile; le terne non si ripetono a ciclo
  fisso. La prima card di ogni tema in home cambia tipo (tempo, territorio,
  persone…) fra i tre temi e rispetto al giorno prima.
- **Story sempre in tema scuro**: più contrasto e resa migliore su Instagram.
- **Dati committati nel repo** (`public/data`, `pipeline/store`): l'ultimo dato
  valido sopravvive a qualunque guasto dell'API e l'archivio è versionato.
- **Mappa**: confini regionali da `@svg-maps/italy` (CC BY 4.0), Trentino-Alto
  Adige come regione unica.
- **Palette "Bollettino"** (terracotta, petrolio, ocra, oliva, prugna su carta
  calda / inchiostro notte), validata per daltonismo e contrasto.
