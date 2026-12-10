import json

from spotify_stats import sample, stats
from spotify_stats.loader import load_history


def test_extended_format_and_podcast_filtered(tmp_path):
    rows = [
        {"ts": "2024-03-01T10:00:00Z", "ms_played": 200000, "master_metadata_track_name": "A",
         "master_metadata_album_artist_name": "X", "master_metadata_album_album_name": "Al", "skipped": False},
        {"ts": "2024-03-01T11:00:00Z", "ms_played": 5000, "master_metadata_track_name": None,
         "master_metadata_album_artist_name": None, "master_metadata_album_album_name": None, "skipped": None},
    ]
    (tmp_path / "Streaming_History_Audio_0.json").write_text(json.dumps(rows))
    df = load_history(tmp_path, tz="UTC")
    assert len(df) == 1 and df.loc[0, "artist"] == "X"
    assert stats.summary(df)["ascolti"] == 1


def test_short_format(tmp_path):
    rows = [{"endTime": "2024-03-01 10:00", "artistName": "X", "trackName": "A", "msPlayed": 100000}]
    (tmp_path / "StreamingHistory0.json").write_text(json.dumps(rows))
    assert len(load_history(tmp_path)) == 1


def test_sample_stats(tmp_path):
    df = load_history(sample.generate(tmp_path))
    assert len(df) == 4000
    assert len(stats.plays_by_hour(df)) == 24
    assert stats.weekday_hour_matrix(df).shape == (7, 24)
    assert stats.top_artists(df, 3).iloc[0]["artist"] == "Artista Alfa"


# ---------- Web API (senza rete) ----------
import base64
import hashlib

from spotify_stats import api
from spotify_stats.loader import merge_histories

FAKE_ITEMS = {
    "items": [
        {"played_at": "2025-12-01T10:00:00.123Z",
         "track": {"name": "Alba", "id": "t1", "duration_ms": 200000,
                   "artists": [{"name": "Artista Alfa"}], "album": {"name": "Album"}}},
        {"played_at": "2025-12-01T10:04:00.000Z",
         "track": {"name": "Onde", "id": "t2", "duration_ms": 180000,
                   "artists": [{"name": "Gamma Trio"}], "album": {"name": "Album"}}},
    ]
}


def test_pkce_challenge_matches_verifier():
    v, c = api.make_pkce()
    expected = base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).rstrip(b"=").decode()
    assert c == expected and 43 <= len(v) <= 128


def test_auth_url_has_required_params():
    url = api.build_auth_url("CID", "CH", "ST")
    for part in ("client_id=CID", "code_challenge_method=S256", "code_challenge=CH", "state=ST",
                 "user-read-recently-played", "127.0.0.1%3A8888"):
        assert part in url


def test_recently_played_store_dedup_and_merge(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "_http", lambda url, data=None, headers=None: FAKE_ITEMS)
    rows = api.fetch_recently_played("tok")
    assert rows[0]["artist"] == "Artista Alfa" and rows[0]["duration_ms"] == 200000

    store = tmp_path / "store.json"
    assert api.merge_store(rows, store) == (2, 2)
    assert api.merge_store(rows, store) == (0, 2)  # nessun duplicato

    df_api = api.load_store(store, tz="UTC")
    assert list(df_api.columns) == ["ts", "artist", "track", "album", "ms_played", "skipped"]

    # lo stesso ascolto presente anche nell'export non viene contato due volte
    export = df_api.iloc[[0]].copy()
    assert len(merge_histories([export, df_api])) == 2
