"""Genera una cronologia fittizia nel formato Extended streaming history, per provare il programma."""
from __future__ import annotations

import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

ARTISTS = {
    "Artista Alfa": ["Alba", "Tramonto", "Notte Blu"],
    "Band Beta": ["Corsa", "Ritorno", "Vento", "Città"],
    "Gamma Trio": ["Onde", "Sabbia"],
    "DJ Delta": ["Pista", "Luci", "Bassi", "Eco"],
    "Epsilon": ["Quiete", "Pioggia"],
    "Zeta Quartet": ["Preludio", "Sonata", "Finale"],
}


def generate(out_dir: str | Path, n: int = 4000, seed: int = 1) -> Path:
    rng = random.Random(seed)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    start = datetime(2024, 1, 1, tzinfo=timezone.utc)
    weights = [10, 7, 5, 4, 3, 2]
    rows = []
    for _ in range(n):
        artist = rng.choices(list(ARTISTS), weights)[0]
        track = rng.choice(ARTISTS[artist])
        day = start + timedelta(days=rng.randrange(0, 700))
        hour = rng.choices(range(24), [1] * 7 + [4] * 3 + [3] * 8 + [6] * 4 + [2] * 2)[0]
        ts = day.replace(hour=hour, minute=rng.randrange(60), second=rng.randrange(60))
        skipped = rng.random() < 0.15
        ms = rng.randrange(2_000, 25_000) if skipped else rng.randrange(120_000, 280_000)
        rows.append(
            {
                "ts": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "platform": "android",
                "ms_played": ms,
                "master_metadata_track_name": track,
                "master_metadata_album_artist_name": artist,
                "master_metadata_album_album_name": f"Album di {artist}",
                "skipped": skipped,
            }
        )
    path = out_dir / "Streaming_History_Audio_2024-2025_0.json"
    path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    return path
