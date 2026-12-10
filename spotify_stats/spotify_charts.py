"""Lettore dei CSV di Spotify Charts (scaricati a mano da https://charts.spotify.com, login anche free).

Colonne riconosciute (nomi case-insensitive, formato attuale e vecchio):
  rank/position, uri/url, artist_names/artist, track_name/track name, streams,
  peak_rank, previous_rank, days_on_chart, source
Dal nome file `regional-<paese>-<daily|weekly>-<AAAA-MM-GG>.csv` ricava paese, periodo e data.
Se il nome è diverso, passa `region=` / `period=` / `date=` a mano o usa le colonne mancanti (NaN).
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

ALIASES = {
    "rank": ["rank", "position"],
    "uri": ["uri", "url"],
    "artist": ["artist_names", "artist_name", "artist", "artists"],
    "track": ["track_name", "track name", "track", "name"],
    "streams": ["streams"],
    "peak_rank": ["peak_rank"],
    "previous_rank": ["previous_rank"],
    "days_on_chart": ["days_on_chart"],
}
OUT_COLS = ["date", "region", "period", "rank", "artist", "track", "streams", "uri", "peak_rank", "days_on_chart"]
_NAME = re.compile(r"regional-(?P<region>[a-z]+)-(?P<period>daily|weekly)-(?P<dates>[\d-]+)", re.I)


def _parse_name(stem: str) -> dict:
    m = _NAME.search(stem)
    if not m:
        return {}
    dates = re.findall(r"\d{4}-\d{2}-\d{2}", m["dates"])
    return {"region": m["region"].lower(), "period": m["period"].lower(), "date": pd.to_datetime(dates[-1]) if dates else pd.NaT}


def _read_one(path: Path, region=None, period=None, date=None) -> pd.DataFrame:
    # Il CSV vecchio (spotifycharts.com) aveva una riga di titolo prima dell'intestazione: la salto.
    # Righe malformate -> errore esplicito, mai scartate in silenzio.
    def read(skip):
        return pd.read_csv(path, encoding="utf-8-sig", thousands=",", skiprows=skip)

    try:
        raw = read(0)
        if not any(str(c).strip().lower() in ALIASES["streams"] for c in raw.columns):
            raw = read(1)
    except pd.errors.ParserError:
        raw = read(1)
    cols = {str(c).strip().lower(): c for c in raw.columns}
    out = pd.DataFrame(index=raw.index)
    for name, options in ALIASES.items():
        src = next((cols[o] for o in options if o in cols), None)
        out[name] = raw[src] if src is not None else pd.NA
    if out["streams"].isna().all() or out["track"].isna().all():
        raise ValueError(f"{path.name}: non trovo le colonne di brano/stream (trovate: {list(raw.columns)})")
    meta = _parse_name(path.stem)
    out["region"] = region or meta.get("region")
    out["period"] = period or meta.get("period")
    out["date"] = pd.to_datetime(date) if date is not None else meta.get("date", pd.NaT)
    out["streams"] = pd.to_numeric(out["streams"], errors="coerce")
    out["rank"] = pd.to_numeric(out["rank"], errors="coerce")
    out["peak_rank"] = pd.to_numeric(out["peak_rank"], errors="coerce")
    out["days_on_chart"] = pd.to_numeric(out["days_on_chart"], errors="coerce")
    return out[OUT_COLS]


def load_charts(path: str | Path, **overrides) -> pd.DataFrame:
    """Carica uno o più CSV (file o cartella, ricorsivo). Restituisce una riga per posizione in classifica."""
    path = Path(path)
    files = [path] if path.is_file() else sorted(path.rglob("*.csv"))
    if not files:
        raise FileNotFoundError(f"Nessun CSV trovato in {path}")
    df = pd.concat([_read_one(f, **overrides) for f in files], ignore_index=True)
    return df.dropna(subset=["track", "streams"]).sort_values(["date", "rank"]).reset_index(drop=True)


# ---------- statistiche ----------
def top_tracks(df: pd.DataFrame, n: int = 15) -> pd.DataFrame:
    """Stream totali per brano sommando tutte le classifiche caricate (confronta file della stessa durata)."""
    g = df.groupby(["artist", "track"], dropna=False).agg(streams=("streams", "sum"), chart_entries=("streams", "size"),
                                                           best_rank=("rank", "min"))
    return g.sort_values("streams", ascending=False).head(n).reset_index()


def top_artists(df: pd.DataFrame, n: int = 15) -> pd.DataFrame:
    """Stream per artista. I brani in collaborazione contano per ciascun artista citato."""
    d = df.assign(artist=df["artist"].fillna("").str.split(r",\s*")).explode("artist")
    d = d[d["artist"] != ""]
    g = d.groupby("artist").agg(streams=("streams", "sum"), tracks=("track", "nunique"))
    return g.sort_values("streams", ascending=False).head(n).reset_index()


def track_history(df: pd.DataFrame, n: int = 5) -> pd.DataFrame:
    """Stream nel tempo per i primi n brani (righe = data, colonne = brano). Serve più di una data."""
    best = top_tracks(df, n)
    keys = set(zip(best["artist"], best["track"]))
    d = df[[(a, t) in keys for a, t in zip(df["artist"], df["track"])]].dropna(subset=["date"])
    label = d["track"] + " – " + d["artist"].fillna("").str.split(r",\s*").str[0]
    return d.assign(label=label).pivot_table(index="date", columns="label", values="streams", aggfunc="sum").sort_index()


def summary(df: pd.DataFrame) -> dict:
    return {
        "righe": int(len(df)),
        "file_date": int(df["date"].nunique()),
        "paesi": sorted(df["region"].dropna().unique().tolist()),
        "periodo": ", ".join(sorted(df["period"].dropna().unique().tolist())) or "n/d",
        "stream_totali": int(df["streams"].sum()),
    }
