"""Uso:
    python -m spotify_stats <cartella_o_file_json> [--out grafici]
    python -m spotify_stats --sample            # prova con dati fittizi
    python -m spotify_stats <export> --api      # unisce export + ascolti raccolti via Web API
    python -m spotify_stats --api               # solo ascolti raccolti via Web API
    python -m spotify_stats --charts <cartella_csv>   # classifiche globali da CSV di Spotify Charts
    python -m spotify_stats --global [--range this_week]  # ascolti globali da ListenBrainz (automatico)
    python -m spotify_stats --kworb [--country global] [--period daily]  # classifiche Spotify da kworb.net
    python -m spotify_stats --genre "heavy metal" --count 10             # top artisti di un genere per ascoltatori mensili
"""
from __future__ import annotations

import argparse
import tempfile
from pathlib import Path

import pandas as pd

from . import api, charts, genres, kworb, listenbrainz, sample, spotify_charts, stats
from .loader import load_history, merge_histories


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="spotify_stats", description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("path", nargs="?", help="cartella dell'export Spotify (o singolo file JSON)")
    ap.add_argument("--out", default="output", help="cartella per i grafici (default: output)")
    ap.add_argument("--tz", default="Europe/Rome", help="fuso orario per ora/giorno (default: Europe/Rome)")
    ap.add_argument("--sample", action="store_true", help="usa dati fittizi")
    ap.add_argument("--charts", metavar="CSV_DIR", help="legge i CSV di Spotify Charts (ascolti globali) invece della cronologia personale")
    ap.add_argument("--global", dest="glob", action="store_true", help="ascolti globali da ListenBrainz (nessun account né download)")
    ap.add_argument("--range", default="this_week", choices=listenbrainz.RANGES, help="intervallo per --global (default: this_week)")
    ap.add_argument("--count", type=int, default=None, help="quante posizioni (default: 25; 10 per --genre)")
    ap.add_argument("--kworb", action="store_true", help="classifiche Spotify (stream reali) e ascoltatori mensili da kworb.net")
    ap.add_argument("--country", default="global", help="paese per --kworb: global, it, us, gb... (default: global)")
    ap.add_argument("--period", default="daily", choices=["daily", "weekly"], help="periodo per --kworb (default: daily)")
    ap.add_argument("--refresh", action="store_true", help="ignora la cache di --kworb")
    ap.add_argument("--genre", help="tag di genere (es. \"heavy metal\"; più tag separati da virgola): top artisti per ascoltatori mensili Spotify")
    ap.add_argument("--min-votes", type=int, default=10, help="con --genre: voti minimi del tag su MusicBrainz (default: 10)")
    ap.add_argument("--mb-pages", type=int, default=5, help="con --genre: pagine di risultati MusicBrainz, 100 ciascuna (massimo 5, default: 5)")
    ap.add_argument("--no-verify", action="store_true", help="con --genre: salta la verifica per ID Spotify (più veloce)")
    ap.add_argument("--pages", type=int, default=2, help="con --genre: pagine di Kworb da incrociare, 2.500 artisti ciascuna (default: 2)")
    ap.add_argument("--api", action="store_true", help="aggiunge lo store locale della Web API (vedi spotify_stats.api sync)")
    ap.add_argument("--api-store", default=str(api.STORE_PATH), help="percorso dello store API")
    args = ap.parse_args(argv)

    if args.genre:
        n = args.count or 10
        tags = [g.strip() for g in args.genre.split(",") if g.strip()]
        tagged = pd.concat([genres.search_by_tag(t, args.mb_pages, args.min_votes) for t in tags], ignore_index=True)
        lst = kworb.monthly_listeners(args.refresh, args.pages)
        top = genres.top_by_listeners(lst, tagged, n, verify=not args.no_verify)
        if top.empty:
            ap.error("nessun artista di questo genere tra quelli più ascoltati: prova --min-votes più basso o aggiungi tag affini (es. \"heavy metal,thrash metal\")")
        gname = " + ".join(tags)
        print(f"Genere: {gname} (tag MusicBrainz con almeno {args.min_votes} voti): {len(tagged)} artisti taggati, "
              f"incrociati con i primi {len(lst)} per ascoltatori mensili su Spotify (Kworb)\n")
        print(top[["genre_rank", "artist", "listeners", "rank", "votes", "top_tags", "verified"]].rename(
            columns={"genre_rank": "#", "rank": "pos_globale", "listeners": "ascoltatori_mensili", "votes": "voti_tag"}).to_string(index=False))
        if not top["verified"].all():
            print("\nverified=False: MusicBrainz non ha il link Spotify di quell'artista, il nome coincide ma non è verificato.")
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        f = charts.kworb_top_listeners(top, out, n, f"Top {len(top)} artisti {gname} per ascoltatori mensili su Spotify",
                                       "genere_" + "".join(c if c.isalnum() else "_" for c in gname.lower()))
        print("\nGrafico salvato:\n ", f)
        return 0

    if args.kworb:
        c = kworb.chart(args.country, args.period, args.refresh)
        lst = kworb.monthly_listeners(args.refresh)
        label = f"{args.country} {args.period} ({c['date'].iloc[0].date()})"
        print(f"Classifica Spotify {label}, top 10:")
        print(c.head(10)[["rank", "artist", "track", "streams", "total_streams"]].to_string(index=False))
        print("\nTop 10 artisti per ascoltatori mensili:")
        print(lst.head(10)[["rank", "artist", "listeners"]].to_string(index=False))
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        files = [charts.kworb_top_tracks(c, out, args.count or 25, label),
                 charts.kworb_top_artists(kworb.artists_from_chart(c), out, args.count or 25, label),
                 charts.kworb_top_listeners(lst, out, args.count or 25)]
        print("\nGrafici salvati:")
        for f in files:
            print(" ", f)
        return 0

    if args.glob:
        a = listenbrainz.top_artists(args.range, args.count or 25)
        t = listenbrainz.top_tracks(args.range, args.count or 25)
        act = listenbrainz.listening_activity(args.range)
        if a.empty and t.empty:
            ap.error(f"ListenBrainz non ha ancora statistiche per l'intervallo '{args.range}': prova un altro --range")
        print(f"Top artisti globali ({args.range}), ListenBrainz:")
        print(a.head(10).to_string(index=False))
        print("\nTop brani globali:")
        print(t.head(10)[["artist", "track", "listens"]].to_string(index=False))
        print("\nGrafici salvati:")
        for f in charts.make_lb_all(a, t, act, args.out, args.range):
            print(" ", f)
        return 0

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
