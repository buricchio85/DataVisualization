"""Artisti per genere musicale: tag di MusicBrainz incrociati con gli ascoltatori mensili di Kworb.

Procedura:
  1. MusicBrainz (ricerca per tag, pagine da 100): artisti il cui tag di genere ha almeno `min_votes` voti.
     I tag sono votati dalla community: con pochi voti sono rumorosi, da qui la soglia.
  2. Incrocio per nome con gli artisti più ascoltati su Spotify (ascoltatori mensili, Kworb).
  3. Verifica per ID Spotify: MusicBrainz collega molti artisti al loro URL Spotify; se punta a un artista
     diverso (omonimo) il candidato viene scartato. Se MusicBrainz non ha il link, il candidato resta
     ma `verified` è False.
Limiti: l'elenco dipende dai tag della community (copertura non completa) e dai primi 500 risultati della ricerca (limite di MusicBrainz).
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

BASE = "https://musicbrainz.org/ws/2"
# MusicBrainz chiede un User-Agent riconoscibile (idealmente con un contatto): aggiungilo qui se lo desideri.
USER_AGENT = "spotify-stats-viz/0.1"
CACHE_DIR = Path("data") / "musicbrainz_cache"
CACHE_TTL_S = 7 * 24 * 3600
MIN_DELAY_S = 1.1  # limite di MusicBrainz: 1 richiesta al secondo
_last = 0.0


class NotFound(Exception):
    pass


def _get_json(url: str, cache_dir: Path = CACHE_DIR, refresh: bool = False) -> dict:
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    f = cache_dir / (hashlib.sha1(url.encode()).hexdigest() + ".json")
    if f.exists() and not refresh and time.time() - f.stat().st_mtime < CACHE_TTL_S:
        data = json.loads(f.read_text(encoding="utf-8"))
        if data.get("_not_found"):
            raise NotFound(url)
        return data
    global _last
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    for attempt in range(4):
        wait = MIN_DELAY_S - (time.time() - _last)
        if wait > 0:
            time.sleep(wait)
        _last = time.time()
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read().decode())
            f.write_text(json.dumps(data), encoding="utf-8")
            return data
        except urllib.error.HTTPError as e:
            if e.code == 404:
                f.write_text(json.dumps({"_not_found": True}), encoding="utf-8")
                raise NotFound(url) from None
            if e.code in (429, 503) and attempt < 3:
                ra = e.headers.get("Retry-After", "")
                time.sleep(min(int(ra) if ra.isdigit() else 5 * (attempt + 1), 30))
                continue
            raise RuntimeError(f"MusicBrainz HTTP {e.code}: {e.read().decode(errors='replace')[:200]}") from None
    raise RuntimeError("troppi tentativi")


def norm(name: str) -> str:
    """Nome normalizzato per il confronto: senza accenti, punteggiatura, maiuscole e 'the' iniziale."""
    s = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return re.sub(r"^the ", "", s)


MAX_PAGES = 5  # MusicBrainz restituisce al massimo 500 risultati per ricerca


def search_by_tag(tag: str, pages: int = MAX_PAGES, min_votes: int = 5, **kw) -> pd.DataFrame:
    """Artisti con il tag `tag` votato almeno `min_votes` volte (prime pages x 100 occorrenze della ricerca)."""
    rows = []
    for p in range(min(pages, MAX_PAGES)):
        q = urllib.parse.urlencode({"query": f'tag:"{tag}"', "fmt": "json", "limit": 100, "offset": p * 100})
        artists = _get_json(f"{BASE}/artist?{q}", **kw).get("artists", [])
        for a in artists:
            tags = {t["name"].lower(): t["count"] for t in a.get("tags", [])}
            votes = tags.get(tag.lower(), 0)
            if votes >= min_votes:
                top = sorted(tags.items(), key=lambda kv: -kv[1])[:3]
                rows.append({"mbid": a["id"], "mb_name": a["name"], "votes": votes,
                             "top_tags": ", ".join(t for t, _ in top), "key": norm(a["name"])})
        if len(artists) < 100:
            break
    return pd.DataFrame(rows, columns=["mbid", "mb_name", "votes", "top_tags", "key"])


def spotify_mbid(spotify_id: str, **kw) -> str | None:
    """MBID dell'artista collegato a quell'ID Spotify su MusicBrainz, o None se non c'è il link."""
    res = urllib.parse.quote(f"https://open.spotify.com/artist/{spotify_id}", safe="")
    try:
        data = _get_json(f"{BASE}/url?resource={res}&inc=artist-rels&fmt=json", **kw)
    except NotFound:
        return None
    for rel in data.get("relations", []):
        if rel.get("artist"):
            return rel["artist"]["id"]
    return None


def top_by_listeners(listeners: pd.DataFrame, tagged: pd.DataFrame, n: int = 10, verify: bool = True,
                     max_lookups: int = 40, **kw) -> pd.DataFrame:
    """Incrocia per nome gli ascoltatori mensili (ordinati) con gli artisti taggati, verificando per ID Spotify."""
    l = listeners.assign(key=listeners["artist"].map(norm))
    cand = l.merge(tagged.sort_values("votes", ascending=False).drop_duplicates("key"), on="key", how="inner")
    cand = cand.sort_values("listeners", ascending=False).reset_index(drop=True)
    out, lookups = [], 0
    for r in cand.itertuples():
        if len(out) >= n:
            break
        verified = False
        if verify and lookups < max_lookups:
            lookups += 1
            mbid = spotify_mbid(r.spotify_id, **kw)
            if mbid is not None and mbid != r.mbid:
                continue  # stesso nome, artista diverso
            verified = mbid == r.mbid
        out.append({**r._asdict(), "verified": verified})
    top = pd.DataFrame(out).drop(columns=["Index", "key"], errors="ignore")
    if not top.empty:
        top.insert(0, "genre_rank", range(1, len(top) + 1))
    return top
