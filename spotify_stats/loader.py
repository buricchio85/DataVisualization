"""Lettura dei file JSON dell'esportazione Spotify.

Supporta i due formati:
- Extended streaming history: Streaming_History_Audio_*.json
  (ts, ms_played, master_metadata_track_name, ...)
- Account data (formato breve): StreamingHistory*.json
  (endTime, artistName, trackName, msPlayed)
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

COLUMNS = ["ts", "artist", "track", "album", "ms_played", "skipped"]


def _find_files(path: Path) -> list[Path]:
    if path.is_file():
        return [path]
    files = sorted(path.rglob("Streaming_History_Audio_*.json"))
    if not files:
        files = sorted(path.rglob("StreamingHistory*.json"))
    return files


def _normalize(records: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(records)
    if df.empty:
        return pd.DataFrame(columns=COLUMNS)

    if "ts" in df.columns:  # extended
        out = pd.DataFrame(
            {
                "ts": pd.to_datetime(df["ts"], utc=True),
                "artist": df.get("master_metadata_album_artist_name"),
                "track": df.get("master_metadata_track_name"),
                "album": df.get("master_metadata_album_album_name"),
                "ms_played": df["ms_played"],
                "skipped": df.get("skipped", pd.Series(False, index=df.index)).fillna(False).astype(bool),
            }
        )
    else:  # formato breve
        out = pd.DataFrame(
            {
                "ts": pd.to_datetime(df["endTime"], utc=True),
                "artist": df["artistName"],
                "track": df["trackName"],
                "album": None,
                "ms_played": df["msPlayed"],
                "skipped": False,
            }
        )
    # Podcast / audiolibri hanno artista e brano nulli: li escludiamo.
    out = out.dropna(subset=["artist", "track"])
    return out[COLUMNS].reset_index(drop=True)


def load_history(path: str | Path, tz: str = "Europe/Rome") -> pd.DataFrame:
    """Carica la cronologia da un file o da una cartella e restituisce un DataFrame
    con colonne: ts (nel fuso `tz`), artist, track, album, ms_played, skipped."""
    path = Path(path)
    files = _find_files(path)
    if not files:
        raise FileNotFoundError(f"Nessun file di cronologia Spotify trovato in {path}")
    records: list[dict] = []
    for f in files:
        with open(f, encoding="utf-8") as fh:
            records.extend(json.load(fh))
    df = _normalize(records)
    df["ts"] = df["ts"].dt.tz_convert(tz)
    return df.sort_values("ts").reset_index(drop=True)


def merge_histories(frames: list[pd.DataFrame]) -> pd.DataFrame:
    """Unisce più cronologie (export + API) eliminando gli ascolti duplicati
    (stesso brano, stesso istante di fine al secondo)."""
    frames = [f for f in frames if not f.empty]
    if not frames:
        return pd.DataFrame(columns=COLUMNS)
    df = pd.concat(frames, ignore_index=True)
    key = df["ts"].dt.floor("s")
    df = df.assign(_k=key).drop_duplicates(subset=["_k", "artist", "track"]).drop(columns="_k")
    return df.sort_values("ts").reset_index(drop=True)
