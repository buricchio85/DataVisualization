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
