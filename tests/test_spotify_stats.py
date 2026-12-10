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


# ---------- Spotify Charts CSV ----------
from spotify_stats import spotify_charts as sc

NEW_HDR = "rank,uri,artist_names,track_name,source,peak_rank,previous_rank,days_on_chart,streams\n"


def _write_week(d, date, rows):
    body = "".join(f'{r},spotify:track:{t},"{a}",{t},Label,1,1,5,{s}\n' for r, t, a, s in rows)
    (d / f"regional-global-weekly-{date}.csv").write_text(NEW_HDR + body, encoding="utf-8")


def test_charts_loader_and_stats(tmp_path):
    _write_week(tmp_path, "2025-11-06", [(1, "Alba", "Alfa, Beta", 9_000_000), (2, "Onde", "Gamma", 5_000_000)])
    _write_week(tmp_path, "2025-11-13", [(1, "Onde", "Gamma", 8_000_000), (2, "Alba", "Alfa, Beta", 7_000_000)])
    df = sc.load_charts(tmp_path)
    assert len(df) == 4 and set(df["region"]) == {"global"} and set(df["period"]) == {"weekly"}
    assert df["date"].nunique() == 2
    tt = sc.top_tracks(df, 2)
    assert tt.iloc[0]["track"] == "Alba" and tt.iloc[0]["streams"] == 16_000_000
    ta = sc.top_artists(df)
    assert {"Alfa", "Beta", "Gamma"} <= set(ta["artist"]) and ta.set_index("artist").loc["Alfa", "streams"] == 16_000_000
    assert sc.track_history(df, 2).shape == (2, 2)


def test_charts_old_format_with_title_line(tmp_path):
    (tmp_path / "regional-it-daily-2020-01-01.csv").write_text(
        "Spotify Top 200 Italia\nPosition,Track Name,Artist,Streams,URL\n"
        '1,Alba,Alfa,"1,234,567",https://open.spotify.com/track/x\n', encoding="utf-8")
    df = sc.load_charts(tmp_path)
    assert df.loc[0, "streams"] == 1234567 and df.loc[0, "region"] == "it" and df.loc[0, "period"] == "daily"


def test_charts_cli_end_to_end(tmp_path):
    from spotify_stats.__main__ import main
    _write_week(tmp_path, "2025-11-06", [(1, "Alba", "Alfa", 9_000_000), (2, "Onde", "Gamma", 5_000_000)])
    _write_week(tmp_path, "2025-11-13", [(1, "Onde", "Gamma", 8_000_000), (2, "Alba", "Alfa", 7_000_000)])
    assert main(["--charts", str(tmp_path), "--out", str(tmp_path / "o")]) == 0
    assert (tmp_path / "o" / "charts_andamento.png").exists()


# ---------- ListenBrainz (senza rete) ----------
from spotify_stats import listenbrainz as lb

LB_FAKE = {
    "artists": {"payload": {"artists": [{"artist_name": "Alfa", "listen_count": 900}, {"artist_name": "Beta", "listen_count": 500}]}},
    "recordings": {"payload": {"recordings": [{"track_name": "Alba", "artist_name": "Alfa", "release_name": "A", "listen_count": 300}]}},
    "listening-activity": {"payload": {"listening_activity": [
        {"from_ts": 1735689600, "to_ts": 1738368000, "time_range": "January 2025", "listen_count": 1000},
        {"from_ts": 1738368000, "to_ts": 1740787200, "time_range": "February 2025", "listen_count": 1200}]}},
}


def test_listenbrainz_parsing_and_cli(tmp_path, monkeypatch):
    monkeypatch.setattr(lb, "_get", lambda endpoint, **p: LB_FAKE.get(endpoint))
    a = lb.top_artists("this_week")
    assert list(a["artist"]) == ["Alfa", "Beta"] and a.loc[0, "listens"] == 900
    assert lb.top_tracks().loc[0, "track"] == "Alba"
    assert len(lb.listening_activity("this_year")) == 2
    assert lb.top_albums().empty  # endpoint senza dati (204/None) -> tabella vuota, nessun errore

    from spotify_stats.__main__ import main
    assert main(["--global", "--out", str(tmp_path)]) == 0
    assert (tmp_path / "lb_top_artisti.png").exists() and (tmp_path / "lb_attivita.png").exists()


def test_listenbrainz_non_json_gives_clear_error(monkeypatch):
    import io, pytest

    class R(io.BytesIO):
        status = 200
        def __enter__(self): return self
        def __exit__(self, *a): pass

    monkeypatch.setattr(lb.urllib.request, "urlopen", lambda *a, **k: R(b"<html>Verifying your browser</html>"))
    with pytest.raises(RuntimeError, match="non ha risposto con JSON"):
        lb.top_artists()


def test_bar_charts_keep_duplicate_labels(tmp_path):
    import matplotlib.pyplot as plt
    import pandas as pd
    from spotify_stats import charts

    df = pd.DataFrame({"artist": ["BTS", "Agust D", "BTS"], "listens": [435961, 47060, 18403]})
    fig, ax = plt.subplots()
    charts._barh(ax, df["artist"], df["listens"])
    widths = [p.get_width() for p in ax.patches]
    assert widths == [435961, 47060, 18403]  # tre barre distinte, nell'ordine dei dati
    assert ax.get_ylim()[0] > ax.get_ylim()[1]  # primo elemento in alto
    plt.close(fig)
