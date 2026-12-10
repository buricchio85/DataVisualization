"""Grafici (matplotlib). Stile sobrio: un solo colore per la grandezza, griglia discreta,
niente doppio asse, sfondo chiaro."""
from __future__ import annotations

from pathlib import Path

import matplotlib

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


def _save(fig, out: Path, name: str) -> Path:
    p = out / f"{name}.png"
    fig.savefig(p, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return p


def _hbar(labels, values, title, xlabel, out, name):
    fig, ax = plt.subplots(figsize=(8, 0.4 * len(labels) + 1.2))
    ax.barh(labels[::-1], values[::-1], color=BAR, height=0.6)
    _style(ax, "x")
    ax.set_title(title, loc="left", color=INK, fontsize=13, fontweight="bold")
    ax.set_xlabel(xlabel, color=MUTED)
    for y, v in enumerate(values[::-1]):
        ax.text(v, y, f"  {v:,.0f}" if v >= 10 else f"  {v:.1f}", va="center", color=INK, fontsize=9)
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
