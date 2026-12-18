# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "h5py", "numba", "matplotlib", "pillow", "fonttools", "brotli"]
# ///
"""Draw the search-space figure of the ex-search page (``docs/wiki/ex-search.md``): the same eight sites
as four buckets and as one pool, and every montage each of them makes, on the head "ernie"::

    uv run dev/build_search_space_figure.py M2M_DIR [docs/assets/imgs/ex-search]

Writes ``search-{buckets,pool}-{map,montages}-{light,dark}.webp`` in the style of
``build_min_distance_figure.py`` (the site's colours and fonts; run it on a Mac).
"""

from __future__ import annotations

import csv
import sys
import tempfile
from itertools import combinations, product
from pathlib import Path

import numpy as np
from build_min_distance_figure import DPI, ROOT, THEMES, fonts, key
from matplotlib import pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.patches import Circle
from PIL import Image
from scipy.interpolate import PchipInterpolator

NET = "EEG10-10_UI_Jurak_2007"
BUCKETS = ((("F7", "F3"), ("P7", "P3")), (("F8", "F4"), ("P8", "P4")))  # (E1+, E1-), (E2+, E2-)
POOL = [n for pair in BUCKETS for bucket in pair for n in bucket]
# --pair-a, --pair-b and --pair-b-line of _tokens.scss: the fill of a pair's marks, its lines, text on it
PAIRS = {
    "light": (("#2f7bff", "#2f7bff", "#ffffff"), ("#f2b90f", "#b98600", "#15181d")),
    "dark": (("#2f7bff", "#2f7bff", "#ffffff"), ("#f2b90f", "#f2b90f", "#16181c")),
}
SIZE = (4.0, 4.75)
BOX = 0.745  # the map's share of the height
HEAD = 110.0  # radius of the head outline, in the map's units
SITE = 6.4  # radius of a candidate site


def bucketed():
    ours = [list(product(*pair)) for pair in BUCKETS]
    return [(one, two) for one in ours[0] for two in ours[1]]


def pooled():
    """Three pairings of every four sites, as tit/opt/ex/logic.py counts them."""
    return [m for a, b, c, d in combinations(POOL, 4) for m in (((a, b), (c, d)), ((a, c), (b, d)), ((a, d), (b, c)))]


def same(montage):
    return frozenset(map(frozenset, montage))


def canvas(theme, face, title, under):
    fig = plt.figure(figsize=SIZE, facecolor=theme["bg"])

    def put(x, y, words, font="ui", size=10.5, color="muted", **more):
        fig.text(x, y, words, fontproperties=face[font], fontsize=size, color=theme[color], va="center", **more)

    put(0.01, 0.963, title, "semi", 12.5, "text")
    put(0.01, 0.903, under)
    return fig, put


def head(ax, theme, radius, lw, alpha=1.0, ears=True):
    ax.set_aspect("equal")
    ax.axis("off")
    ax.add_patch(Circle((0, 0), radius, fc="none", ec=theme["line"], lw=lw, alpha=alpha, zorder=1))
    nose = radius * np.array([[-0.08, 0.997], [0, 1.07], [0.08, 0.997]])
    ear = radius * np.array([[0.993, 0.12], [1.03, 0.135], [1.05, 0.09], [1.047, 0.02], [1.055, -0.06], [1.03, -0.13], [0.991, -0.13]])
    for line in (nose, ear, ear * (-1, 1)) if ears else (nose,):
        ax.plot(*line.T, color=theme["line"], lw=lw, alpha=alpha, solid_joinstyle="round", zorder=1)


def cap(theme, face, title, under, at, radius):
    fig, put = canvas(theme, face, title, under)
    lim = radius * 1.06
    ax = fig.add_axes((0, 0.115, 1, BOX))
    half = lim * SIZE[0] / (BOX * SIZE[1])
    ax.set(xlim=(-half, half), ylim=(-radius * 1.02, 2 * lim - radius * 1.02))
    head(ax, theme, radius, 0.8)
    ax.scatter(*np.array([xy for n, xy in at.items() if n not in POOL]).T, s=11, fc=theme["line"], ec=theme["bg"], lw=1, zorder=2)

    def sites(names, fill, ink):
        for n in names:
            ax.add_patch(Circle(at[n], SITE, fc=fill, lw=0, zorder=4))
            ax.text(*at[n], n, fontproperties=face["semi"], fontsize=7.6, color=ink, ha="center", va="center_baseline", zorder=5)

    return fig, put, ax, sites, BOX * SIZE[1] * 72 / (2 * lim)  # points per degree


def buckets_map(theme, pairs, face, at, radius):
    fig, put, ax, sites, point = cap(theme, face, "Bucketed", "Each electrode takes one site of its own bucket", at, radius)
    for k, (pair, (fill, line, ink)) in enumerate(zip(BUCKETS, pairs)):
        ax.add_collection(LineCollection([(at[a], at[b]) for a, b in product(*pair)], colors=line, lw=0.8, alpha=0.65, zorder=3))
        for sign, bucket in zip("+−", pair):
            xy = np.array([at[n] for n in bucket])
            width = 2 * (SITE + 2.6) * point
            for color, wide, alpha in ((line, width + 1.6, 1), (theme["bg"], width, 1), (fill, width, 0.16)):
                ax.plot(*xy.T, color=color, lw=wide, solid_capstyle="round", alpha=alpha, zorder=3)
            sites(bucket, fill, ink)
            side, y = np.sign(xy[0, 0]), xy[:, 1].mean()
            ax.text(side * (np.sqrt(radius**2 - y**2) + 4), y, f"E{k + 1}{sign}", fontproperties=face["semi"], fontsize=10, color=theme["text"], ha="right" if side < 0 else "left", va="center_baseline")
        x = 0.01 + 0.48 * k
        key(fig, theme | {"pair": fill}, x, 0.045, "pair", "pair")
        put(x + 0.055, 0.045, f"channel {k + 1}: 4 pairs")
    return fig


def pool_map(theme, pairs, face, at, radius):
    fig, put, ax, sites, _ = cap(theme, face, "All combinations", "Any site can take any position", at, radius)
    ax.add_collection(LineCollection([(at[a], at[b]) for a, b in combinations(POOL, 2)], colors=theme["keep"], lw=0.7, alpha=0.5, zorder=3))
    sites(POOL, theme["keep"], theme["on"])
    key(fig, theme, 0.01, 0.045, "keep", "keep")
    put(0.065, 0.045, "one pool of 8 sites: 28 pairs")
    return fig


def montages(theme, pairs, face, at, radius, title, under, every, columns, size, ringed=()):
    """Every montage as a small head; ``ringed`` ones stand out, the others step back."""
    fig, put = canvas(theme, face, title, under)
    rows = -(-len(every) // columns)
    w, h = 0.98 / columns, 0.845 / rows
    for i, montage in enumerate(every):
        r, c = divmod(i, columns)
        ax = fig.add_axes((0.01 + c * w, 0.86 - (r + 1) * h, w, h))
        ax.set(xlim=(-radius * 1.16, radius * 1.16), ylim=(-radius * 1.1, radius * 1.16))
        loud = not ringed or same(montage) in ringed
        head(ax, theme | ({"line": theme["text"]} if ringed and loud else {}), radius, 0.9 * size if ringed and loud else 0.6 * size, 1 if loud else 0.5, ears=size == 1)
        for pair, (fill, line, _) in zip(montage, pairs):
            xy = np.array([at[n] for n in pair])
            ax.plot(*xy.T, color=line, lw=1.2 * size, alpha=1 if loud else 0.7, zorder=2)
            ax.scatter(*xy.T, s=15 * size**2, color=fill, lw=0, alpha=1 if loud else 0.7, zorder=3)
    return fig


def topomap(path: Path) -> dict:
    """Every position of the net on a flat head seen from above, nose up.

    Seen from the centre of the sphere fitted to the positions, each one keeps its direction around Cz; its
    distance from the middle is its angle from Cz as a share of the angle, in that direction, of the line
    through the nasion, the ears and the inion, which is the head's outline. So Fpz, Oz, T7 and T8 stand
    about 80 % of the way out and T9, T10 and Iz on the outline, as the 10-10 system defines them.
    """
    rows = [(r[0], r[4].strip(), np.array(r[1:4], float)) for r in csv.reader(path.open())]
    sites = {n: p for kind, n, p in rows if kind != "Fiducial"}
    marks = {n: p for kind, n, p in rows if kind == "Fiducial"}
    pos = np.array(list(sites.values()))
    centre = np.linalg.lstsq(np.c_[2 * pos, np.ones(len(pos))], (pos**2).sum(1), rcond=None)[0][:3]
    up = (sites["Cz"] - centre) / np.linalg.norm(sites["Cz"] - centre)
    front = marks["Nz"] - centre
    front = front - front @ up * up
    front /= np.linalg.norm(front)
    right = np.cross(front, up)

    def seen(p):
        v = (p - centre) / np.linalg.norm(p - centre)
        return np.arctan2(v @ right, v @ front), np.arccos(v @ up)

    turn, reach = np.array(sorted(seen(p) for p in marks.values())).T
    outline = PchipInterpolator(np.r_[turn - 2 * np.pi, turn, turn + 2 * np.pi], np.tile(reach, 3))
    out = {}
    for n, p in sites.items():
        t, angle = seen(p)
        out[n] = HEAD * angle / outline(t) * np.array([np.sin(t), np.cos(t)])
    return out


def main(m2m: str, out: str = str(ROOT / "docs/assets/imgs/ex-search")) -> None:
    at, radius = topomap(Path(m2m) / "eeg_positions" / f"{NET}.csv"), HEAD
    print("share of the way to the outline:", {n: round(float(np.hypot(*at[n]) / HEAD), 2) for n in ("Fpz", "Oz", "T7", "T8", "T9", "T10", "Iz", "F9", "TP10")})
    for a, b in (("F7", "F8"), ("F3", "F4"), ("C3", "C4"), ("P7", "P8"), ("TP9", "TP10")):
        print(f"  {a} mirrors {b} within {np.hypot(*(at[a] * (-1, 1) - at[b])) / HEAD:.1%} of the radius")
    few, many = bucketed(), pooled()
    ringed = {same(m) for m in few}
    assert len(few) == 16 and len({same(m) for m in many}) == len(many) == 210 and ringed <= {same(m) for m in many}
    face = fonts()
    for shade, theme in THEMES.items():
        common = theme, PAIRS[shade], face, at, radius
        figures = {
            "buckets-map": buckets_map(*common),
            "buckets-montages": montages(*common, "16 montages", "4 pairs of channel 1 × 4 pairs of channel 2", few, 4, 1),
            "pool-map": pool_map(*common),
            "pool-montages": montages(*common, "210 montages", "70 sets of 4 sites × 3 ways to pair them", many, 14, 0.55, ringed),
        }
        for name, fig in figures.items():
            fig.canvas.print_figure(png := Path(tempfile.mkdtemp()) / "a.png", dpi=DPI, facecolor=theme["bg"])
            plt.close(fig)
            dest = Path(out) / f"search-{name}-{shade}.webp"
            Image.open(png).convert("RGB").save(dest, "WEBP", quality=90, method=6)
            print(f"  -> {dest.name} {dest.stat().st_size // 1024} KB")


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    main(*sys.argv[1:])
