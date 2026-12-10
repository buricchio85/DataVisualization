"""Classifiche Spotify da kworb.net (aggregazione pubblica delle classifiche ufficiali di Spotify Charts).

Dati disponibili: classifica giornaliera/settimanale per paese (stream del giorno, ultimi 7 giorni, totale
storico del brano) e artisti per ascoltatori mensili. Non è un'API ufficiale: il sito può cambiare layout o
bloccare i client automatici. Rispetto per il sito: User-Agent identificabile, pausa tra le richieste e cache su disco.
robots.txt di kworb.net: `Allow: /`.
"""
from __future__ import annotations

import re
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

import pandas as pd

BASE = "https://kworb.net/spotify"
USER_AGENT = "spotify-stats-viz/0.1 (progetto personale di visualizzazione dati)"
CACHE_DIR = Path("data") / "kworb_cache"
CACHE_TTL_S = 3 * 3600
MIN_DELAY_S = 2.0
_last_request = 0.0


# ---------- rete + cache ----------
def fetch(url: str, refresh: bool = False, cache_dir: Path = CACHE_DIR) -> str:
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    f = cache_dir / (re.sub(r"[^A-Za-z0-9._-]+", "_", url.split("//", 1)[-1]) + ".html")
    if f.exists() and not refresh and time.time() - f.stat().st_mtime < CACHE_TTL_S:
        return f.read_text(encoding="utf-8")
    global _last_request
    wait = MIN_DELAY_S - (time.time() - _last_request)
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            html = r.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"kworb.net ha risposto HTTP {e.code} per {url}") from None
    _last_request = time.time()
    f.write_text(html, encoding="utf-8")
    return html


# ---------- parsing ----------
class _Table(HTMLParser):
    """Estrae la prima tabella: per ogni riga, testo delle celle e, nella cella del titolo, i link artista/brano."""

    def __init__(self):
        super().__init__()
        self.rows: list[list[dict]] = []
        self._in_table = False
        self._done = False
        self._row: list[dict] | None = None
        self._cell: dict | None = None
        self._link: dict | None = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "table" and not self._done:
            self._in_table = True
        elif not self._in_table:
            return
        elif tag == "tr":
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = {"text": "", "links": []}
        elif tag == "a" and self._cell is not None:
            self._link = {"href": a.get("href", ""), "text": ""}

    def handle_endtag(self, tag):
        if not self._in_table:
            return
        if tag == "a" and self._link is not None and self._cell is not None:
            self._cell["links"].append(self._link)
            self._link = None
        elif tag in ("td", "th") and self._cell is not None and self._row is not None:
            self._cell["text"] = re.sub(r"\s+", " ", self._cell["text"]).strip()
            self._row.append(self._cell)
            self._cell = None
        elif tag == "tr" and self._row is not None:
            if self._row:
                self.rows.append(self._row)
            self._row = None
        elif tag == "table":
            self._in_table, self._done = False, True

    def handle_data(self, data):
        if self._cell is not None:
            self._cell["text"] += data
            if self._link is not None:
                self._link["text"] += data


def _num(text: str):
    t = text.replace(",", "").replace("+", "").strip()
    return int(t) if re.fullmatch(r"-?\d+", t) else None


def _page_date(html: str):
    m = re.search(r"(\d{4})/(\d{2})/(\d{2})", html[: html.find("<table")] if "<table" in html else html)
    return pd.Timestamp(f"{m[1]}-{m[2]}-{m[3]}") if m else pd.NaT


def parse_chart(html: str, period: str = "daily") -> pd.DataFrame:
    """Classifica giornaliera/settimanale -> DataFrame (una riga per brano)."""
    p = _Table()
    p.feed(html)
    date = _page_date(html)
    rows = []
    for r in p.rows[1:]:  # la prima è l'intestazione
        if len(r) < 9:
            continue
        title = r[2]["links"]
        artists = [l["text"] for l in title if "/artist/" in l["href"]]
        tracks = [l["text"] for l in title if "/track/" in l["href"]]
        if not artists or not tracks:
            continue
        rec = {"date": date, "rank": _num(r[0]["text"]), "artist": artists[0], "all_artists": ", ".join(artists),
               "track": tracks[0], "days_on_chart": _num(r[3]["text"]), "peak": _num(r[4]["text"]),
               "streams": _num(r[6]["text"]), "streams_delta": _num(r[7]["text"])}
        if period == "daily":
            rec |= {"streams_7d": _num(r[8]["text"]), "total_streams": _num(r[10]["text"])}
        else:
            rec |= {"total_streams": _num(r[8]["text"])}
        rows.append(rec)
    return pd.DataFrame(rows)


def parse_listeners(html: str) -> pd.DataFrame:
    """Artisti per ascoltatori mensili. Le colonne si riconoscono dall'intestazione: la pagina 1 ha una colonna
    'Peak' in più rispetto alle successive."""
    p = _Table()
    p.feed(html)
    if not p.rows:
        return pd.DataFrame()
    idx = {c["text"].strip().lower(): i for i, c in enumerate(p.rows[0])}
    want = {"rank": "#", "artist": "artist", "listeners": "listeners", "daily_change": "daily +/-",
            "peak_rank": "peak", "peak_listeners": "pklisteners"}

    def sid(r):
        m = re.search(r"artist/([A-Za-z0-9]+)_songs", r[idx["artist"]]["links"][0]["href"]) if r[idx["artist"]]["links"] else None
        return m[1] if m else None

    rows = []
    for r in p.rows[1:]:
        if len(r) < len(idx):
            continue
        rec = {k: (_num(r[idx[h]]["text"]) if h in idx else None) for k, h in want.items() if k != "artist"}
        rec["artist"] = r[idx["artist"]]["text"]
        rec["spotify_id"] = sid(r)
        rows.append(rec)
    return pd.DataFrame(rows, columns=["rank", "artist", "spotify_id", "listeners", "daily_change", "peak_rank", "peak_listeners"])


# ---------- API ad alto livello ----------
def chart(country: str = "global", period: str = "daily", refresh: bool = False) -> pd.DataFrame:
    if period not in ("daily", "weekly"):
        raise ValueError("period deve essere 'daily' o 'weekly'")
    html = fetch(f"{BASE}/country/{country.lower()}_{period}.html", refresh)
    df = parse_chart(html, period)
    if df.empty:
        raise RuntimeError(f"Nessuna riga trovata per {country}/{period}: il layout di kworb.net potrebbe essere cambiato.")
    return df


def monthly_listeners(refresh: bool = False, pages: int = 1) -> pd.DataFrame:
    """Artisti per ascoltatori mensili. Ogni pagina ha 2.500 artisti (pagina 1 = i più ascoltati)."""
    frames = [parse_listeners(fetch(f"{BASE}/listeners{'' if i == 1 else i}.html", refresh)) for i in range(1, pages + 1)]
    df = pd.concat(frames, ignore_index=True)
    if df.empty:
        raise RuntimeError("Nessuna riga trovata in listeners.html: il layout di kworb.net potrebbe essere cambiato.")
    return df


def artists_from_chart(df: pd.DataFrame) -> pd.DataFrame:
    """Stream del giorno/settimana sommati per artista principale (solo brani in classifica)."""
    g = df.groupby("artist").agg(streams=("streams", "sum"), tracks=("track", "nunique"))
    return g.sort_values("streams", ascending=False).reset_index()
