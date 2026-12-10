"""Uso:
    python -m spotify_stats <cartella_o_file_json> [--out grafici]
    python -m spotify_stats --sample            # prova con dati fittizi
"""
from __future__ import annotations

import argparse
import tempfile
from pathlib import Path

from . import charts, sample, stats
from .loader import load_history


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="spotify_stats", description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("path", nargs="?", help="cartella dell'export Spotify (o singolo file JSON)")
    ap.add_argument("--out", default="output", help="cartella per i grafici (default: output)")
    ap.add_argument("--tz", default="Europe/Rome", help="fuso orario per ora/giorno (default: Europe/Rome)")
    ap.add_argument("--sample", action="store_true", help="usa dati fittizi")
    args = ap.parse_args(argv)

    if args.sample:
        src = sample.generate(Path(tempfile.mkdtemp()) / "sample")
    elif args.path:
        src = Path(args.path)
    else:
        ap.error("indica un percorso oppure usa --sample")

    df = load_history(src, tz=args.tz)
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
