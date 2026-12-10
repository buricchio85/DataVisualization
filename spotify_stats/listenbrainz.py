"""Ascolti globali da ListenBrainz (API pubblica: nessun account né chiave per queste letture).

Attenzione: sono gli ascolti della community ListenBrainz (qualsiasi player), non dati di Spotify.
Endpoint: https://api.listenbrainz.org/1/stats/sitewide/{artists,recordings,releases,listening-activity}
Intervalli (`range`): this_week, this_month, this_year, week, month, quarter, half_yearly, year, all_time.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request

import pandas as pd

BASE = "https://api.listenbrainz.org/1/stats/sitewide"
RANGES = ["this_week", "this_month", "this_year", "week", "month", "quarter", "half_yearly", "year", "all_time"]
USER_AGENT = "spotify-stats-viz/0.1"


def _get(endpoint: str, **params) -> dict | None:
    url = f"{BASE}/{endpoint}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                if r.status == 204:  # statistiche non ancora calcolate per questo intervallo
                    return None
                body = r.read().decode()
                try:
                    return json.loads(body)
                except json.JSONDecodeError:
                    raise RuntimeError(
                        f"ListenBrainz non ha risposto con JSON su {endpoint} (risposta: {body[:80]!r}). "
                        "Può succedere se il sito blocca client automatici o questa rete: riprova più tardi "
                        "o da un'altra rete."
                    ) from None
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 2:
                time.sleep(int(e.headers.get("Retry-After", "2")) + 1)
                continue
            raise RuntimeError(f"ListenBrainz HTTP {e.code} su {endpoint}: {e.read().decode(errors='replace')[:200]}") from None
    raise RuntimeError("troppi tentativi")


def _frame(payload: dict | None, key: str, cols: dict[str, str]) -> pd.DataFrame:
    items = (payload or {}).get("payload", {}).get(key, [])
    df = pd.DataFrame(items)
    names = list(cols) + ["listens"]
    if df.empty:
        return pd.DataFrame(columns=names)
    out = pd.DataFrame({new: df[old] if old in df else None for new, old in cols.items()})
    out["listens"] = df["listen_count"]
    return out


def top_artists(range_: str = "this_week", count: int = 25) -> pd.DataFrame:
    return _frame(_get("artists", range=range_, count=count), "artists", {"artist": "artist_name"})


def top_tracks(range_: str = "this_week", count: int = 25) -> pd.DataFrame:
    return _frame(_get("recordings", range=range_, count=count), "recordings",
                  {"artist": "artist_name", "track": "track_name", "album": "release_name"})


def top_albums(range_: str = "this_week", count: int = 25) -> pd.DataFrame:
    return _frame(_get("releases", range=range_, count=count), "releases",
                  {"artist": "artist_name", "album": "release_name"})


def listening_activity(range_: str = "this_year") -> pd.DataFrame:
    """Ascolti globali nel tempo (una riga per sotto-periodo)."""
    payload = _get("listening-activity", range=range_)
    items = (payload or {}).get("payload", {}).get("listening_activity", [])
    df = pd.DataFrame(items)
    if df.empty:
        return pd.DataFrame(columns=["period", "start", "listens"])
    return pd.DataFrame({"period": df["time_range"],
                         "start": pd.to_datetime(df["from_ts"], unit="s", utc=True).dt.tz_localize(None),
                         "listens": df["listen_count"]})
