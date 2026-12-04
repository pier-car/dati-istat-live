"""Client per l'API SDMX REST di ISTAT (esploradati.istat.it).

Vincoli dell'API: massimo 5 richieste al minuto per IP; oltre, l'IP può essere
bloccato per 1-2 giorni. Per questo il client:
  * esegue una richiesta alla volta, con almeno 20 s fra l'inizio di due richieste
    (3 al minuto, ben sotto il limite) — configurabile con ISTAT_MIN_INTERVAL ma
    mai sotto 15 s;
  * ritenta con backoff esponenziale su timeout, 429 e 5xx, rispettando Retry-After;
  * dopo 2 risposte 429 nello stesso run smette di interrogare l'API
    (circuit breaker): meglio dati in cache che un IP bloccato;
  * ha un budget massimo di richieste per run (ISTAT_MAX_REQUESTS);
  * mette in cache su disco ogni risposta valida (chiave = URL + Accept).
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path

import requests

BASE_URL = os.environ.get("ISTAT_BASE_URL", "https://esploradati.istat.it/SDMXWS/rest")
AGENCY = "IT1"
MIN_INTERVAL_FLOOR = 15.0

ACCEPT_CSV = "application/vnd.sdmx.data+csv;version=1.0.0"
ACCEPT_STRUCTURE = "application/vnd.sdmx.structure+xml;version=2.1"


class IstatError(RuntimeError):
    pass


class IstatUnavailable(IstatError):
    """L'API non va più interrogata in questo run (rate limit o budget esaurito)."""


@dataclass
class FetchResult:
    text: str
    from_cache: bool
    fetched_at: float
    url: str


class IstatClient:
    def __init__(
        self,
        cache_dir: str | Path,
        min_interval: float | None = None,
        max_retries: int = 3,
        timeout: float = 240,
        offline: bool | None = None,
        max_requests: int | None = None,
        sleep=time.sleep,
        session: requests.Session | None = None,
    ) -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        mi = float(os.environ.get("ISTAT_MIN_INTERVAL", "20")) if min_interval is None else min_interval
        self.min_interval = max(MIN_INTERVAL_FLOOR, mi)
        self.max_retries = max_retries
        self.timeout = timeout
        self.offline = bool(os.environ.get("ISTAT_OFFLINE")) if offline is None else offline
        self.max_requests = int(os.environ.get("ISTAT_MAX_REQUESTS", "150")) if max_requests is None else max_requests
        self.sleep = sleep
        self._last_request = -1e9
        self.requests_made = 0
        self.rate_limited = 0
        self.disabled_reason: str | None = None
        self.log: list[dict] = []
        self.session = session or requests.Session()
        self.session.headers["User-Agent"] = "dati-istat-live/1.0 (static site data pipeline)"

    # ------------------------------------------------------------------ cache
    def _cache_path(self, url: str, accept: str) -> Path:
        h = hashlib.sha256(f"{accept}|{url}".encode()).hexdigest()[:24]
        return self.cache_dir / f"{h}.json"

    def _read_cache(self, url: str, accept: str, ttl: float | None) -> FetchResult | None:
        p = self._cache_path(url, accept)
        if not p.exists():
            return None
        try:
            entry = json.loads(p.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return None
        if ttl is not None and time.time() - entry["fetched_at"] > ttl:
            return None
        return FetchResult(entry["text"], True, entry["fetched_at"], url)

    def _write_cache(self, url: str, accept: str, text: str) -> float:
        now = time.time()
        p = self._cache_path(url, accept)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps({"url": url, "accept": accept, "fetched_at": now, "text": text}), encoding="utf-8")
        tmp.replace(p)  # scrittura atomica: un'interruzione non lascia file a metà
        return now

    # ---------------------------------------------------------------- network
    def _throttle(self) -> None:
        wait = self.min_interval - (time.monotonic() - self._last_request)
        if wait > 0:
            self.sleep(wait)
        self._last_request = time.monotonic()

    @staticmethod
    def build_url(path: str, params: dict | None = None) -> str:
        url = f"{BASE_URL}/{path.lstrip('/')}"
        if params:
            url += "?" + "&".join(f"{k}={v}" for k, v in params.items())
        return url

    def get(self, path: str, accept: str, params: dict | None = None, ttl: float | None = 20 * 3600, timeout: float | None = None) -> FetchResult:
        url = self.build_url(path, params)
        hit = self._read_cache(url, accept, ttl)
        if hit:
            return hit
        if self.offline:
            raise IstatUnavailable(f"modalità offline, nessuna cache valida per {url}")
        if self.disabled_reason:
            raise IstatUnavailable(self.disabled_reason)

        delay = 60.0
        last_err: Exception | None = None
        for attempt in range(self.max_retries + 1):
            if self.requests_made >= self.max_requests:
                self.disabled_reason = f"budget di {self.max_requests} richieste esaurito"
                raise IstatUnavailable(self.disabled_reason)
            self._throttle()
            self.requests_made += 1
            t0 = time.monotonic()
            status = None
            try:
                r = self.session.get(url, headers={"Accept": accept}, timeout=timeout or self.timeout)
                status = r.status_code
            except requests.RequestException as e:  # timeout, connessione chiusa…
                last_err = IstatError(f"{type(e).__name__}: {e}")
            else:
                self.log.append({"url": url, "status": status, "seconds": round(time.monotonic() - t0, 1), "bytes": len(r.content)})
                if status == 200 and r.text.strip():
                    fetched = self._write_cache(url, accept, r.text)
                    return FetchResult(r.text, False, fetched, url)
                if status == 200:
                    raise IstatError(f"risposta vuota per {url}")
                if status == 404:
                    # SDMX: 404 = "NoResultsFound" / risorsa inesistente; non va ritentato
                    raise IstatError(f"404 (nessun risultato) per {url}: {r.text[:200]}")
                if status == 429:
                    self.rate_limited += 1
                    if self.rate_limited >= 2:
                        self.disabled_reason = "ISTAT ha risposto 429 due volte: interrompo le richieste per non far bloccare l'IP"
                        raise IstatUnavailable(self.disabled_reason)
                    ra = r.headers.get("Retry-After", "")
                    delay = max(delay, float(ra)) if ra.isdigit() else max(delay, 120.0)
                elif status not in (500, 502, 503, 504):
                    raise IstatError(f"HTTP {status} per {url}: {r.text[:300]}")
                last_err = IstatError(f"HTTP {status}")
            if attempt < self.max_retries:
                print(f"  ! tentativo {attempt + 1} fallito ({last_err}); riprovo fra {delay:.0f} s", flush=True)
                self.sleep(delay)
                delay = min(delay * 2, 600)
        raise IstatError(f"richiesta fallita dopo {self.max_retries + 1} tentativi: {url} ({last_err})")

    # ------------------------------------------------------------- shortcuts
    def dataflows(self) -> FetchResult:
        return self.get(f"dataflow/{AGENCY}/all/latest", ACCEPT_STRUCTURE, ttl=7 * 24 * 3600, timeout=420)

    def datastructure(self, dsd_id: str, version: str = "latest") -> FetchResult:
        # senza references: le codelist si scaricano a parte, solo quelle servono
        return self.get(f"datastructure/{AGENCY}/{dsd_id}/{version}", ACCEPT_STRUCTURE, ttl=30 * 24 * 3600)

    def codelist(self, cl_id: str, agency: str = AGENCY, version: str = "latest") -> FetchResult:
        return self.get(f"codelist/{agency}/{cl_id}/{version}", ACCEPT_STRUCTURE, ttl=30 * 24 * 3600)

    def conceptscheme(self, cs_id: str, agency: str = AGENCY, version: str = "latest") -> FetchResult:
        return self.get(f"conceptscheme/{agency}/{cs_id}/{version}", ACCEPT_STRUCTURE, ttl=30 * 24 * 3600)

    def available(self, flow_id: str, key: str = "all") -> FetchResult:
        return self.get(f"availableconstraint/{flow_id}/{key}/all", ACCEPT_STRUCTURE, {"mode": "available"}, ttl=7 * 24 * 3600, timeout=120)

    def data_csv(self, flow_id: str, key: str = "all", params: dict | None = None, ttl: float | None = 20 * 3600) -> FetchResult:
        return self.get(f"data/{flow_id}/{key}", ACCEPT_CSV, params, ttl=ttl)
