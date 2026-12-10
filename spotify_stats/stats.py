"""Calcolo delle statistiche. Tutte le funzioni prendono il DataFrame di load_history()."""
from __future__ import annotations

import pandas as pd

MIN_PLAY_MS = 30_000  # Spotify conta come ascolto oltre 30 secondi


def valid_plays(df: pd.DataFrame) -> pd.DataFrame:
    return df[df["ms_played"] >= MIN_PLAY_MS]


def top_artists(df: pd.DataFrame, n: int = 15, by: str = "hours") -> pd.DataFrame:
    g = df.groupby("artist").agg(plays=("track", "size"), ms=("ms_played", "sum"))
    g["hours"] = g["ms"] / 3_600_000
    return g.sort_values(by if by != "plays" else "plays", ascending=False).head(n).reset_index()


def top_tracks(df: pd.DataFrame, n: int = 15) -> pd.DataFrame:
    g = df.groupby(["artist", "track"]).agg(plays=("ms_played", "size"), ms=("ms_played", "sum"))
    g["hours"] = g["ms"] / 3_600_000
    return g.sort_values("plays", ascending=False).head(n).reset_index()


def hours_by_month(df: pd.DataFrame) -> pd.Series:
    s = df.set_index("ts")["ms_played"].resample("MS").sum() / 3_600_000
    s.index = s.index.tz_localize(None)
    return s


def plays_by_hour(df: pd.DataFrame) -> pd.Series:
    return df.groupby(df["ts"].dt.hour).size().reindex(range(24), fill_value=0)


def plays_by_weekday(df: pd.DataFrame) -> pd.Series:
    return df.groupby(df["ts"].dt.dayofweek).size().reindex(range(7), fill_value=0)


def weekday_hour_matrix(df: pd.DataFrame) -> pd.DataFrame:
    """Righe = giorno della settimana (0=lunedì), colonne = ora."""
    m = df.groupby([df["ts"].dt.dayofweek, df["ts"].dt.hour]).size().unstack(fill_value=0)
    return m.reindex(index=range(7), columns=range(24), fill_value=0)


def summary(df: pd.DataFrame) -> dict:
    return {
        "ascolti": int(len(df)),
        "ore_totali": round(df["ms_played"].sum() / 3_600_000, 1),
        "artisti_distinti": int(df["artist"].nunique()),
        "brani_distinti": int(df[["artist", "track"]].drop_duplicates().shape[0]),
        "dal": df["ts"].min().date().isoformat(),
        "al": df["ts"].max().date().isoformat(),
    }
