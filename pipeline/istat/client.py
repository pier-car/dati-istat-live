"""Client minimale per l'API SDMX REST di ISTAT (esploradati.istat.it).

Vincoli dell'API: rate limit molto basso (circa 5 richieste/minuto per IP;
oltre si viene bloccati per un periodo). Per questo il client:
  * impone un intervallo minimo fra le richieste (default 13 s, ~4,6 req/min);
  * ritenta con backoff esponenziale su 429/5xx/timeout;
  * mette in cache su disco ogni risposta (chiave = URL + Accept), con TTL.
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

ACCEPT_CSV = "application/vnd.sdmx.data+csv;version=1.0.0"
ACCEPT_STRUCTURE = "application/vnd.sdmx.structure+xml;version=2.1"
ACCEPT_GENERIC = "application/vnd.sdmx.genericdata+xml;version=2.1"


class IstatError(RuntimeError):
    pass


@dataclass
class FetchResult:
    text: str
    from_cache: bool
    fetched_at: float


class IstatClient:
    def __init__(
        self,
        cache_dir: str | Path,
        min_interval: float = float(os.environ.get("ISTAT_MIN_INTERVAL", "13")),
        max_retries: int = 4,
        timeout: float = 180,
        offline: bool = bool(os.environ.get("ISTAT_OFFLINE")),
    ) -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.min_interval = min_interval
        self.max_retries = max_retries
        self.timeout = timeout
        self.offline = offline
        self._last_request = 0.0
        self.requests_made = 0
        self.session = requests.Session()
        self.session.headers["User-Agent"] = "dati-istat-live/1.0 (static site data pipeline)"

    # ------------------------------------------------------------------ cache
    def _cache_path(self, url: str, accept: str) -> Path:
        h = hashlib.sha256(f"{accept}|{url}".encode()).hexdigest()[:24]
        return self.cache_dir / f"{h}.json"

    def _read_cache(self, url: str, accept: str, ttl: float | None) -> FetchResult | None:
        p = self._cache_path(url, accept)
        if not p.exists():
            return None
        entry = json.loads(p.read_text(encoding="utf-8"))
        if ttl is not None and time.time() - entry["fetched_at"] > ttl:
            return None
        return FetchResult(entry["text"], True, entry["fetched_at"])

    def _write_cache(self, url: str, accept: str, text: str) -> float:
        now = time.time()
        p = self._cache_path(url, accept)
        p.write_text(json.dumps({"url": url, "accept": accept, "fetched_at": now, "text": text}), encoding="utf-8")
        return now

    def cached_any(self, url: str, accept: str) -> FetchResult | None:
        """Ultima risposta in cache, ignorando il TTL (usata come fallback)."""
        return self._read_cache(url, accept, ttl=None)

    # ---------------------------------------------------------------- network
    def _throttle(self) -> None:
        wait = self.min_interval - (time.monotonic() - self._last_request)
        if wait > 0:
            time.sleep(wait)
        self._last_request = time.monotonic()

    def get(self, path: str, accept: str, params: dict | None = None, ttl: float | None = 20 * 3600) -> FetchResult:
        url = f"{BASE_URL}/{path.lstrip('/')}"
        if params:
            url += "?" + "&".join(f"{k}={v}" for k, v in params.items())
        hit = self._read_cache(url, accept, ttl)
        if hit:
            return hit
        if self.offline:
            stale = self.cached_any(url, accept)
            if stale:
                return stale
            raise IstatError(f"offline e nessuna cache per {url}")

        delay = 30.0
        last_err: Exception | None = None
        for attempt in range(self.max_retries + 1):
            self._throttle()
            self.requests_made += 1
            try:
                r = self.session.get(url, headers={"Accept": accept}, timeout=self.timeout)
            except requests.RequestException as e:  # timeout, reset…
                last_err = e
            else:
                if r.status_code == 200 and r.text.strip():
                    fetched = self._write_cache(url, accept, r.text)
                    return FetchResult(r.text, False, fetched)
                if r.status_code == 404:
                    raise IstatError(f"404 per {url}: {r.text[:200]}")
                if r.status_code not in (429, 500, 502, 503, 504):
                    raise IstatError(f"HTTP {r.status_code} per {url}: {r.text[:300]}")
                last_err = IstatError(f"HTTP {r.status_code}")
            if attempt < self.max_retries:
                print(f"  ! tentativo {attempt + 1} fallito ({last_err}); attendo {delay:.0f}s", flush=True)
                time.sleep(delay)
                delay *= 2
        raise IstatError(f"richiesta fallita dopo {self.max_retries + 1} tentativi: {url} ({last_err})")

    # ------------------------------------------------------------- shortcuts
    def dataflows(self) -> FetchResult:
        return self.get(f"dataflow/{AGENCY}/all/latest", ACCEPT_STRUCTURE, ttl=7 * 24 * 3600)

    def structure(self, dsd_id: str) -> FetchResult:
        return self.get(f"datastructure/{AGENCY}/{dsd_id}/latest", ACCEPT_STRUCTURE, {"references": "children"}, ttl=7 * 24 * 3600)

    def available(self, flow_id: str) -> FetchResult:
        return self.get(f"availableconstraint/{flow_id}/all/all", ACCEPT_STRUCTURE, {"mode": "available"}, ttl=7 * 24 * 3600)

    def data_csv(self, flow_id: str, key: str = "all", params: dict | None = None, ttl: float | None = 20 * 3600) -> FetchResult:
        return self.get(f"data/{flow_id}/{key}", ACCEPT_CSV, params, ttl=ttl)
