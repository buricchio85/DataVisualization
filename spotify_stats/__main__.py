"""Uso:
    python -m spotify_stats <cartella_o_file_json> [--out grafici]
    python -m spotify_stats --sample            # prova con dati fittizi
    python -m spotify_stats <export> --api      # unisce export + ascolti raccolti via Web API
    python -m spotify_stats --api               # solo ascolti raccolti via Web API
    python -m spotify_stats --charts <cartella_csv>   # classifiche globali da CSV di Spotify Charts
"""
from __future__ import annotations

import argparse
import tempfile
from pathlib import Path

import pandas as pd

from . import api, charts, sample, spotify_charts, stats
from .loader import load_history, merge_histories


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="spotify_stats", description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("path", nargs="?", help="cartella dell'export Spotify (o singolo file JSON)")
    ap.add_argument("--out", default="output", help="cartella per i grafici (default: output)")
    ap.add_argument("--tz", default="Europe/Rome", help="fuso orario per ora/giorno (default: Europe/Rome)")
    ap.add_argument("--sample", action="store_true", help="usa dati fittizi")
    ap.add_argument("--charts", metavar="CSV_DIR", help="legge i CSV di Spotify Charts (ascolti globali) invece della cronologia personale")
    ap.add_argument("--api", action="store_true", help="aggiunge lo store locale della Web API (vedi spotify_stats.api sync)")
    ap.add_argument("--api-store", default=str(api.STORE_PATH), help="percorso dello store API")
    args = ap.parse_args(argv)

    if args.charts:
        cdf = spotify_charts.load_charts(args.charts)
        print("Riepilogo classifiche:")
        for k, v in spotify_charts.summary(cdf).items():
            print(f"  {k}: {v}")
        print("\nTop 5 brani (stream):")
        print(spotify_charts.top_tracks(cdf, 5)[["artist", "track", "streams"]].to_string(index=False))
        print("\nGrafici salvati:")
        for f in charts.make_charts_all(cdf, args.out):
            print(" ", f)
        return 0

    if args.sample:
        src = sample.generate(Path(tempfile.mkdtemp()) / "sample")
    elif args.path:
        src = Path(args.path)
    elif args.api:
        src = None
    else:
        ap.error("indica un percorso, oppure usa --api o --sample")

    frames = []
    if src is not None:
        frames.append(load_history(src, tz=args.tz))
    if args.api:
        frames.append(api.load_store(args.api_store, tz=args.tz))
    df = merge_histories(frames)
    if df.empty:
        ap.error("nessun dato: controlla il percorso o lancia prima `python -m spotify_stats.api sync`")
    print("Riepilogo:")
    for k, v in stats.summary(df).items():
        print(f"  {k}: {v}")
    print("\nTop 5 artisti (ore):")
    print(stats.top_artists(df, 5)[["artist", "hours", "plays"]].round(1).to_string(index=False))
    files = charts.make_all(df, args.out)
    print("\nGrafici salvati:")
    for f in files:
        print(" ", f)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
