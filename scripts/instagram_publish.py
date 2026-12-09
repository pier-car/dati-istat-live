"""Pubblica su Instagram il carosello del giorno (copertina, 3 temi, chiusura).

Legge dal sito pubblicato il manifest /social/latest.json (data, immagini JPEG,
didascalia) e usa la Content Publishing API di Instagram:
  1. un contenitore per immagine (is_carousel_item), 2. il contenitore CAROUSEL
  con la didascalia, 3. media_publish.

Sicurezza e sobrietà:
- senza IG_USER_ID e IG_ACCESS_TOKEN (o con DRY_RUN=1) non pubblica: stampa solo
  didascalia e immagini (prova a vuoto);
- pubblica solo se l'edizione online è quella di oggi (Europe/Rome): attesa limitata
  (ISTAT_WAIT_TRIES tentativi, uno al minuto) per il deploy di Vercel, poi si ferma;
- mai due post per lo stesso giorno: controlla gli ultimi post dell'account;
- nessun nuovo tentativo automatico se Instagram risponde con un errore.

Variabili: SITE_URL, IG_USER_ID, IG_ACCESS_TOKEN, IG_GRAPH_HOST (graph.instagram.com
per i token "Instagram Login", graph.facebook.com per i token "Facebook Login"),
IG_API_VERSION, DRY_RUN, IG_WAIT_TRIES.
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

SITE = os.environ.get("SITE_URL", "").rstrip("/") or "https://dati-istat-live.vercel.app"
HOST = os.environ.get("IG_GRAPH_HOST") or "graph.instagram.com"
VER = os.environ.get("IG_API_VERSION") or "v23.0"
USER = os.environ.get("IG_USER_ID", "").strip()
TOKEN = os.environ.get("IG_ACCESS_TOKEN", "").strip()
DRY = os.environ.get("DRY_RUN") == "1" or not (USER and TOKEN)
TRIES = int(os.environ.get("IG_WAIT_TRIES", "10"))
UA = {"User-Agent": "dati-istat-live-instagram/1.0"}


class PublishError(Exception):
    pass


def http_json(url: str, data: dict | None = None, timeout: int = 60) -> dict:
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, headers=UA, method="POST" if body else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:500]
        raise PublishError(f"HTTP {e.code} da {urllib.parse.urlsplit(url).netloc}: {detail}") from None


def graph(path: str, data: dict | None = None, **params) -> dict:
    """Chiamata alla Graph API: il token va nel corpo (POST) o nei parametri (GET), mai nei log."""
    url = f"https://{HOST}/{VER}/{path}"
    if data is not None:
        return http_json(url, {**data, "access_token": TOKEN})
    return http_json(url + "?" + urllib.parse.urlencode({**params, "access_token": TOKEN}))


def today_rome() -> str:
    return datetime.now(ZoneInfo("Europe/Rome")).date().isoformat()


def wait_manifest(day: str, fetch=http_json, sleep=time.sleep, tries: int = TRIES) -> dict:
    """Aspetta (al massimo `tries` minuti) che il sito pubblicato mostri l'edizione di `day`."""
    last = None
    for i in range(max(1, tries)):
        try:
            m = fetch(f"{SITE}/social/latest.json?d={day}")
            last = m.get("date")
            if last == day and m.get("images") and m.get("caption"):
                return m
        except (PublishError, urllib.error.URLError, ValueError) as e:
            last = f"errore: {e}"
        if i < tries - 1:
            sleep(60)
    raise PublishError(f"l'edizione online non è quella di oggi ({day}); trovato: {last}. Nessun post.")


SIGNATURE = "Oggi in Italia in 3 numeri ·"


def _day_line(caption: str) -> str:
    """La riga con la data: la firma della serie se c'è (oggi è la 2ª riga, prima era la 1ª), altrimenti la prima."""
    lines = [ln.strip() for ln in caption.splitlines()[:3]]
    return next((ln for ln in lines if ln.startswith(SIGNATURE)), lines[0] if lines else "")


def already_posted(caption: str, recent: list[dict]) -> bool:
    """Stesso giorno = stessa riga con la data fra le prime righe della didascalia (anche se pubblicata a mano)."""
    day = _day_line(caption)
    return bool(day) and any(day in [ln.strip() for ln in (m.get("caption") or "").splitlines()[:3]] for m in recent)


def wait_ready(container: str, sleep=time.sleep, tries: int = 12) -> None:
    for _ in range(tries):
        st = graph(container, fields="status_code").get("status_code")
        if st == "FINISHED":
            return
        if st in ("ERROR", "EXPIRED"):
            raise PublishError(f"contenitore {container}: {st}")
        sleep(5)
    raise PublishError(f"contenitore {container} non pronto dopo {tries * 5} s")


def check_images(urls: list[str]) -> None:
    for u in urls:
        req = urllib.request.Request(u, headers=UA, method="GET")
        with urllib.request.urlopen(req, timeout=60) as r:
            if r.status != 200 or "jpeg" not in r.headers.get("Content-Type", ""):
                raise PublishError(f"immagine non valida: {u} ({r.status}, {r.headers.get('Content-Type')})")


def summary(text: str) -> None:
    print(text)
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(text + "\n")


def main() -> int:
    day = os.environ.get("POST_DATE") or today_rome()
    m = wait_manifest(day)
    urls = [SITE + p for p in m["images"]][:10]
    check_images(urls)
    caption = m["caption"]
    head = "Prova a vuoto (nessun post)" if DRY else "Pubblicazione"
    summary(f"## {head}: edizione {day}\n\nImmagini:\n" + "\n".join(f"- {u}" for u in urls) + f"\n\nDidascalia:\n\n```\n{caption}\n```")
    if DRY:
        if not (USER and TOKEN):
            summary("\nMancano i segreti IG_USER_ID / IG_ACCESS_TOKEN: vedi README, sezione Instagram.")
        return 0
    recent = graph(f"{USER}/media", fields="caption,timestamp", limit="10").get("data", [])
    if already_posted(caption, recent):
        summary("\nGià pubblicato oggi: nessun nuovo post.")
        return 0
    children = []
    for u in urls:
        c = graph(f"{USER}/media", {"image_url": u, "is_carousel_item": "true"})["id"]
        wait_ready(c)
        children.append(c)
    car = graph(f"{USER}/media", {"media_type": "CAROUSEL", "children": ",".join(children), "caption": caption})["id"]
    wait_ready(car)
    media = graph(f"{USER}/media_publish", {"creation_id": car})["id"]
    link = graph(media, fields="permalink").get("permalink", "")
    summary(f"\nPubblicato: {link or media}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except PublishError as e:
        print(f"::error::{e}")
        sys.exit(1)
