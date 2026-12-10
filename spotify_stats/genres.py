"""Artisti per genere musicale: Wikidata (genere + ID Spotify) incrociato con gli ascoltatori mensili di Kworb.

Wikidata è una base dati pubblica e gratuita (nessuna chiave). La copertura non è completa: un artista compare
solo se su Wikidata ha un genere e un ID artista Spotify (P1902). I sottogeneri sono inclusi di default
(es. "heavy metal" comprende thrash, death, black metal...).
"""
from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

API = "https://www.wikidata.org/w/api.php"
SPARQL = "https://query.wikidata.org/sparql"
USER_AGENT = "spotify-stats-viz/0.1 (progetto personale di visualizzazione dati)"
CACHE_DIR = Path("data") / "wikidata_cache"
CACHE_TTL_S = 7 * 24 * 3600
MUSIC_GENRE = "Q188451"
_last = 0.0


def _get_json(url: str, cache_dir: Path = CACHE_DIR, refresh: bool = False) -> dict:
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    f = cache_dir / (hashlib.sha1(url.encode()).hexdigest() + ".json")
    if f.exists() and not refresh and time.time() - f.stat().st_mtime < CACHE_TTL_S:
        return json.loads(f.read_text(encoding="utf-8"))
    global _last
    wait = 1.0 - (time.time() - _last)
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                data = json.loads(r.read().decode())
            break
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and attempt < 3:  # rate limit: rispetta Retry-After (max 60 s)
                ra = e.headers.get("Retry-After", "")
                time.sleep(min(int(ra) if ra.isdigit() else 15 * (attempt + 1), 60))
                continue
            raise RuntimeError(f"Wikidata HTTP {e.code}: {e.read().decode(errors='replace')[:200]}") from None
    _last = time.time()
    f.write_text(json.dumps(data), encoding="utf-8")
    return data


def _sparql(query: str, **kw) -> list[dict]:
    url = f"{SPARQL}?{urllib.parse.urlencode({'query': query, 'format': 'json'})}"
    return _get_json(url, **kw)["results"]["bindings"]


def find_genre(name: str, **kw) -> tuple[str, str]:
    """Cerca il genere musicale per nome (anche approssimato). Restituisce (QID, etichetta)."""
    url = f"{API}?{urllib.parse.urlencode({'action': 'wbsearchentities', 'search': name, 'language': 'en', 'type': 'item', 'limit': 15, 'format': 'json'})}"
    hits = _get_json(url, **kw).get("search", [])
    if not hits:
        raise LookupError(f"Nessun risultato su Wikidata per '{name}'")
    ids = " ".join(f"wd:{h['id']}" for h in hits)
    rows = _sparql(f"SELECT ?g WHERE {{ VALUES ?g {{ {ids} }} ?g wdt:P31/wdt:P279* wd:{MUSIC_GENRE} . }}", **kw)
    genres = {r["g"]["value"].rsplit("/", 1)[-1] for r in rows}
    for h in hits:  # rispetta l'ordine di rilevanza della ricerca
        if h["id"] in genres:
            return h["id"], h.get("label", name)
    raise LookupError(f"'{name}' non risulta un genere musicale su Wikidata (trovati: {[h.get('label') for h in hits[:5]]})")


def artists_in_genre(qid: str, subgenres: bool = True, **kw) -> pd.DataFrame:
    """Artisti (con ID Spotify) il cui genere è `qid` o, se subgenres, un suo sottogenere."""
    path = "wdt:P279*" if subgenres else ""
    q = f"""SELECT ?spotify_id ?name ?genreLabel WHERE {{
      ?g {path} wd:{qid} .
      ?artist wdt:P136 ?g ; wdt:P1902 ?spotify_id ; rdfs:label ?name . FILTER(LANG(?name) = "en")
      ?g rdfs:label ?genreLabel . FILTER(LANG(?genreLabel) = "en")
    }}"""
    rows = _sparql(q, **kw)
    df = pd.DataFrame([{"spotify_id": r["spotify_id"]["value"], "wd_name": r["name"]["value"],
                        "genre": r["genreLabel"]["value"]} for r in rows])
    if df.empty:
        return pd.DataFrame(columns=["spotify_id", "wd_name", "genres"])
    g = df.groupby("spotify_id").agg(wd_name=("wd_name", "first"), genres=("genre", lambda s: ", ".join(sorted(set(s)))))
    return g.reset_index()


def top_by_listeners(listeners: pd.DataFrame, genre_artists: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    """Incrocia gli ascoltatori mensili (Kworb) con gli artisti del genere tramite ID Spotify."""
    m = listeners.merge(genre_artists, on="spotify_id", how="inner").sort_values("listeners", ascending=False)
    m = m.assign(genre_rank=range(1, len(m) + 1))
    return m.head(n).reset_index(drop=True)
