"""Grafici (matplotlib). Stile sobrio: un solo colore per la grandezza, griglia discreta,
niente doppio asse, sfondo chiaro."""
from __future__ import annotations

from pathlib import Path

import matplotlib
import matplotlib.ticker

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from . import stats  # noqa: E402

INK = "#1f2937"
MUTED = "#6b7280"
GRID = "#e5e7eb"
BAR = "#2a7f62"
SEQ = plt.get_cmap("Greens")
WEEKDAYS = ["Lun", "Mar", "Mer", "Gio", "Ven", "Sab", "Dom"]


def _style(ax, grid_axis="x"):
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=MUTED, length=0)
    ax.grid(axis=grid_axis, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def _barh(ax, labels, values):
    """Barre orizzontali per posizione (dall'alto in basso), non per etichetta:
    etichette uguali (es. due artisti omonimi) restano righe distinte."""
    labels, values = list(labels), list(values)
    pos = range(len(labels))
    ax.barh(pos, values, color=BAR, height=0.6)
    ax.set_yticks(list(pos), labels)
    ax.invert_yaxis()


def _label_bars(ax, values, fmt):
    for y, v in enumerate(values):
        ax.text(v, y, "  " + fmt(v), va="center", color=INK, fontsize=9)


def _save(fig, out: Path, name: str) -> Path:
    p = out / f"{name}.png"
    fig.savefig(p, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return p


def _hbar(labels, values, title, xlabel, out, name):
    fig, ax = plt.subplots(figsize=(8, 0.4 * len(labels) + 1.2))
    _barh(ax, labels, values)
    _style(ax, "x")
    ax.set_title(title, loc="left", color=INK, fontsize=13, fontweight="bold")
    ax.set_xlabel(xlabel, color=MUTED)
    _label_bars(ax, values, lambda v: f"{v:,.0f}" if v >= 10 else f"{v:.1f}")
    return _save(fig, out, name)


def top_artists_chart(df, out: Path, n=15):
    t = stats.top_artists(df, n)
    return _hbar(list(t["artist"]), list(t["hours"]), f"Top {n} artisti per ore ascoltate", "ore", out, "top_artisti")


def top_tracks_chart(df, out: Path, n=15):
    t = stats.top_tracks(stats.valid_plays(df), n)
    labels = [f"{r.track} – {r.artist}" for r in t.itertuples()]
    return _hbar(labels, list(t["plays"]), f"Top {n} brani per numero di ascolti", "ascolti (≥ 30 s)", out, "top_brani")


def monthly_chart(df, out: Path):
    s = stats.hours_by_month(df)
    fig, ax = plt.subplots(figsize=(9, 3.6))
    ax.bar(s.index, s.values, width=22, color=BAR)
    _style(ax, "y")
    ax.set_title("Ore ascoltate per mese", loc="left", color=INK, fontsize=13, fontweight="bold")
    ax.set_ylabel("ore", color=MUTED)
    return _save(fig, out, "ore_per_mese")


def hour_chart(df, out: Path):
    s = stats.plays_by_hour(df)
    fig, ax = plt.subplots(figsize=(9, 3.4))
    ax.bar(s.index, s.values, color=BAR, width=0.7)
    _style(ax, "y")
    ax.set_xticks(range(0, 24, 2))
    ax.set_title("Ascolti per ora del giorno", loc="left", color=INK, fontsize=13, fontweight="bold")
    ax.set_xlabel("ora", color=MUTED)
    return _save(fig, out, "ascolti_per_ora")


def heatmap_chart(df, out: Path):
    m = stats.weekday_hour_matrix(df)
    fig, ax = plt.subplots(figsize=(9, 3.4))
    im = ax.imshow(m.values, aspect="auto", cmap=SEQ)
    ax.set_yticks(range(7), WEEKDAYS)
    ax.set_xticks(range(0, 24, 2))
    ax.set_xlabel("ora", color=MUTED)
    ax.tick_params(colors=MUTED, length=0)
    for side in ax.spines.values():
        side.set_visible(False)
    ax.set_title("Quando ascolti: giorno × ora", loc="left", color=INK, fontsize=13, fontweight="bold")
    cb = fig.colorbar(im, ax=ax, pad=0.02)
    cb.set_label("ascolti", color=MUTED)
    cb.outline.set_visible(False)
    return _save(fig, out, "giorno_ora")


def make_all(df: pd.DataFrame, out: str | Path) -> list[Path]:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    return [
        top_artists_chart(df, out),
        top_tracks_chart(df, out),
        monthly_chart(df, out),
        hour_chart(df, out),
        heatmap_chart(df, out),
    ]


# ---------- Spotify Charts ----------
# 5 tonalità categoriali validate (blu, arancio, acqua, giallo, viola). Il contrasto sul bianco è sotto 3:1
# per alcune, quindi ogni serie ha anche marcatore distinto ed etichetta diretta a fine linea.
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#6a4ce2"]
MARKERS = ["o", "s", "^", "D", "v"]


def _fmt_streams(v: float) -> str:
    return f"{v / 1e6:.2f} M" if v >= 1e6 else f"{v / 1e3:.0f} k"


def charts_top_tracks(df, out: Path, n=15):
    from . import spotify_charts as sc

    t = sc.top_tracks(df, n)
    labels = [f"{r.track} – {str(r.artist).split(',')[0]}" for r in t.itertuples()]
    fig, ax = plt.subplots(figsize=(8, 0.4 * len(labels) + 1.2))
    _barh(ax, labels, t["streams"] / 1e6)
    _style(ax, "x")
    ax.set_title(f"Top {n} brani per stream (Spotify Charts)", loc="left", color=INK, fontsize=13, fontweight="bold")
    ax.set_xlabel("stream, milioni (somma delle classifiche caricate)", color=MUTED)
    _label_bars(ax, t["streams"] / 1e6, lambda v: f"{v:.1f}")
    return _save(fig, out, "charts_top_brani")


def charts_top_artists(df, out: Path, n=15):
    from . import spotify_charts as sc

    t = sc.top_artists(df, n)
    fig, ax = plt.subplots(figsize=(8, 0.4 * len(t) + 1.2))
    _barh(ax, t["artist"], t["streams"] / 1e6)
    _style(ax, "x")
    ax.set_title(f"Top {n} artisti per stream (Spotify Charts)", loc="left", color=INK, fontsize=13, fontweight="bold")
    ax.set_xlabel("stream, milioni (collaborazioni contate per ogni artista)", color=MUTED)
    _label_bars(ax, t["streams"] / 1e6, lambda v: f"{v:.1f}")
    return _save(fig, out, "charts_top_artisti")


def charts_history(df, out: Path, n=5):
    from . import spotify_charts as sc

    h = sc.track_history(df, n)
    if len(h) < 2:
        return None  # una sola data: niente andamento
    fig, ax = plt.subplots(figsize=(9, 4))
    for i, col in enumerate(h.columns):
        s = h[col].dropna()
        ax.plot(s.index, s.values, color=SERIES[i], linewidth=2, marker=MARKERS[i], markersize=6,
                markeredgecolor="white", markeredgewidth=1.2)
        ax.annotate(col, (s.index[-1], s.values[-1]), xytext=(8, 0), textcoords="offset points",
                    va="center", color=INK, fontsize=9)
    _style(ax, "y")
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: _fmt_streams(v)))
    ax.margins(x=0.02)
    ax.set_xticks(list(h.index))
    ax.set_xticklabels([d.strftime("%d %b %Y") for d in h.index], rotation=0 if len(h) <= 6 else 45, ha="center" if len(h) <= 6 else "right")
    fig.subplots_adjust(right=0.7)
    ax.set_title(f"Stream dei top {h.shape[1]} brani nel tempo (Spotify Charts)", loc="left", color=INK, fontsize=13, fontweight="bold")
    return _save(fig, out, "charts_andamento")


def make_charts_all(df, out: str | Path) -> list[Path]:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    files = [charts_top_tracks(df, out), charts_top_artists(df, out), charts_history(df, out)]
    return [f for f in files if f]


# ---------- ListenBrainz (ascolti globali) ----------
def lb_top_artists(df, out: Path, range_: str):
    fig, ax = plt.subplots(figsize=(8, 0.4 * len(df) + 1.2))
    _barh(ax, df["artist"], df["listens"])
    _style(ax, "x")
    ax.set_title(f"Top {len(df)} artisti globali ({range_}) – ListenBrainz", loc="left", color=INK, fontsize=13, fontweight="bold")
    ax.set_xlabel("ascolti", color=MUTED)
    _label_bars(ax, df["listens"], lambda v: f"{v:,.0f}")
    return _save(fig, out, "lb_top_artisti")


def lb_top_tracks(df, out: Path, range_: str):
    labels = [f"{r.track} – {r.artist}" for r in df.itertuples()]
    fig, ax = plt.subplots(figsize=(8, 0.4 * len(df) + 1.2))
    _barh(ax, labels, df["listens"])
    _style(ax, "x")
    ax.set_title(f"Top {len(df)} brani globali ({range_}) – ListenBrainz", loc="left", color=INK, fontsize=13, fontweight="bold")
    ax.set_xlabel("ascolti", color=MUTED)
    _label_bars(ax, df["listens"], lambda v: f"{v:,.0f}")
    return _save(fig, out, "lb_top_brani")


def lb_activity(df, out: Path, range_: str):
    fig, ax = plt.subplots(figsize=(9, 3.6))
    ax.plot(df["start"], df["listens"], color=SERIES[0], linewidth=2, marker="o", markersize=6,
            markeredgecolor="white", markeredgewidth=1.2)
    _style(ax, "y")
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: _fmt_streams(v)))
    ax.set_xticks(list(df["start"]))
    ax.set_xticklabels([d.strftime("%d %b") for d in df["start"]], rotation=0 if len(df) <= 8 else 45,
                       ha="center" if len(df) <= 8 else "right")
    ax.set_title(f"Ascolti globali nel tempo ({range_}) – ListenBrainz", loc="left", color=INK, fontsize=13, fontweight="bold")
    return _save(fig, out, "lb_attivita")


def make_lb_all(artists, tracks, activity, out: str | Path, range_: str) -> list[Path]:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    files = []
    if not artists.empty:
        files.append(lb_top_artists(artists, out, range_))
    if not tracks.empty:
        files.append(lb_top_tracks(tracks, out, range_))
    if len(activity) >= 2:
        files.append(lb_activity(activity, out, range_))
    return files


# ---------- Kworb (classifiche Spotify) ----------
def kworb_top_tracks(df, out: Path, n: int, label: str):
    d = df.head(n)
    labels = [f"{r.track} – {r.artist}" for r in d.itertuples()]
    fig, ax = plt.subplots(figsize=(8.5, 0.4 * len(d) + 1.2))
    _barh(ax, labels, d["streams"] / 1e6)
    _style(ax, "x")
    ax.set_title(f"Top {len(d)} brani Spotify – {label}", loc="left", color=INK, fontsize=13, fontweight="bold")
    ax.set_xlabel("stream, milioni", color=MUTED)
    _label_bars(ax, d["streams"] / 1e6, lambda v: f"{v:.2f}")
    return _save(fig, out, "kworb_top_brani")


def kworb_top_listeners(df, out: Path, n: int, title: str | None = None, name: str = "kworb_ascoltatori_mensili"):
    d = df.head(n)
    fig, ax = plt.subplots(figsize=(8, 0.4 * len(d) + 1.2))
    _barh(ax, d["artist"], d["listeners"] / 1e6)
    _style(ax, "x")
    ax.set_title(title or f"Top {len(d)} artisti per ascoltatori mensili su Spotify", loc="left", color=INK, fontsize=13, fontweight="bold")
    ax.set_xlabel("ascoltatori mensili, milioni", color=MUTED)
    _label_bars(ax, d["listeners"] / 1e6, lambda v: f"{v:.1f}")
    return _save(fig, out, name)


def kworb_top_artists(df, out: Path, n: int, label: str):
    d = df.head(n)
    fig, ax = plt.subplots(figsize=(8, 0.4 * len(d) + 1.2))
    _barh(ax, d["artist"], d["streams"] / 1e6)
    _style(ax, "x")
    ax.set_title(f"Top {len(d)} artisti per stream in classifica – {label}", loc="left", color=INK, fontsize=13, fontweight="bold")
    ax.set_xlabel("stream, milioni (somma dei brani in classifica, artista principale)", color=MUTED)
    _label_bars(ax, d["streams"] / 1e6, lambda v: f"{v:.2f}")
    return _save(fig, out, "kworb_top_artisti")
