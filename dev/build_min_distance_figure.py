# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "h5py", "numba", "matplotlib", "pillow", "fonttools", "brotli"]
# ///
"""Draw the minimum-electrode-distance figure of the ex-search page (``docs/wiki/ex-search.md``).

Every two-channel montage of 66 positions of the EEG10-10_UI_Jurak_2007 net on the SimNIBS example
head "ernie" (2,162,160) is scored at 1 mA per channel, then split by its closest pair of electrodes
the way ``min_electrode_distance`` does. RUN is an unfiltered ex-search of the same leadfield: its
target sphere is used, and its ``final_output.csv`` must agree with the scores here or nothing is drawn::

    uv run dev/build_min_distance_figure.py LEADFIELD.hdf5 RUN_DIR [docs/assets/imgs/ex-search]

Writes ``min-distance-{map,30,50}-{light,dark}.webp``. The strength is the mean over every element of the
target; the grey-matter mean is a volume-weighted sample of N_GM elements. In the clouds a pixel's opacity
grows with the number of montages on it and its colour is the share of them that is skipped. Colours and
the heading font are the site's (``docs/_sass/_tokens.scss``); labels use the Mac's system font, the
site's ``--font-ui``, so run it on a Mac.
"""

from __future__ import annotations

import csv
import math
import sys
import tempfile
from itertools import combinations
from pathlib import Path

import h5py
import matplotlib
import numpy as np
from numba import njit, prange

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from matplotlib import font_manager
from matplotlib.colors import to_rgb
from matplotlib.patches import Circle
from PIL import Image
from scipy.interpolate import RBFInterpolator

ROOT = Path(__file__).resolve().parents[1]
LIMITS = (30, 50)
HUB = "F3"  # the electrode whose neighbours the map shows
# Positions at the rim of the cap that are rarely used, two midline sites, and the reference.
LEFT_OUT = {"Fz", "Pz", "TP9", "TP10", "Iz", "I1", "I2", "PO9", "PO10", "Cz"}
RADIUS, N_GM, SEED = 3.0, 4000, 20261218
THEMES = {
    "light": {"bg": "#ffffff", "text": "#15181d", "muted": "#5a6473", "line": "#767f8d", "keep": "#3b5ba9", "skip": "#c2410c", "on": "#ffffff"},
    "dark": {"bg": "#16181c", "text": "#dfe3ea", "muted": "#99a1ae", "line": "#7d8794", "keep": "#93aae2", "skip": "#f98e09", "on": "#16181c"},
}  # fmt: skip
SIZE, DPI = (4.0, 5.3), 270
XLIM, YLIM = (0, 0.31), (0.3, 3.12)


@njit(parallel=True)
def score(field, weight, n_roi, quads):
    """Mean TI_max in the target, and its ratio to the grey matter's, of every montage."""
    out = np.empty((len(quads), 2), np.float32)
    for k in prange(len(quads)):
        a, b, c, d = quads[k]
        roi = gm = 0.0
        for e in range(field.shape[1]):
            aa = bb = ab = 0.0
            for x in range(3):
                u, v = field[a, e, x] - field[b, e, x], field[c, e, x] - field[d, e, x]
                aa += u * u
                bb += v * v
                ab += u * v
            low, dot = min(aa, bb), abs(ab)
            square = low if low <= dot else (aa * bb - dot * dot) / (aa + bb - 2 * dot)
            value = weight[e] * 2 * math.sqrt(max(square, 0.0))
            if e < n_roi:
                roi += value
            else:
                gm += value
        out[k] = roi, roi / gm
    return out


def scores(leadfield: Path, run: Path):
    with h5py.File(leadfield) as f:
        mesh, data = f["mesh_leadfield"], f["mesh_leadfield/leadfields/tdcs_leadfield"]
        names = [n.decode() if isinstance(n, bytes) else str(n) for n in data.attrs["electrode_names"]]
        pos = np.array(data.attrs["electrode_pos"], float)
        corners = mesh["nodes/node_coord"][:][mesh["elm/node_number_list"][:] - 1]
        centre = corners.mean(1)
        volume = np.abs(np.linalg.det(corners[:, 1:] - corners[:, :1])) / 6
        target = np.array(next(csv.reader(next(run.glob("*_subject_space.csv")).open())), float)
        roi = np.flatnonzero(np.linalg.norm(centre - target, axis=1) <= RADIUS)
        gm = np.flatnonzero(mesh["elm/tag1"][:] == 2)
        sample = np.random.default_rng(SEED).choice(gm, N_GM, replace=False, p=volume[gm] / volume[gm].sum())
        at = np.r_[roi, sample]
        field = np.zeros((len(names), len(at), 3), np.float32)  # the reference, first, has no row: zero
        for i in range(1, len(names)):
            field[i] = data[i - 1][at] * 1e-3  # V/m for 1 mA
    weight = np.r_[volume[roi] / volume[roi].sum(), np.full(N_GM, 1 / N_GM)].astype(np.float32)

    number = {n: i for i, n in enumerate(names)}
    rows = list(csv.DictReader((run / "final_output.csv").open()))
    same = [[number[n] for pair in r["Montage"].split("_I1-")[0].split(" <> ") for n in pair.split("_")] for r in rows]
    ours = score(field, weight, len(roi), np.array(same, np.int16))
    theirs = np.array([[float(r["TImean_ROI"]), float(r["Focality"])] for r in rows])
    off = np.abs(ours[:, 0] - theirs[:, 0]).max(), np.median(np.abs(ours[:, 1] / theirs[:, 1] - 1))
    print(f"against {len(rows):,} montages of {run.name}: strength within {off[0]:.5f} V/m, focality {off[1]:.2%} (median)")
    if off[0] > 2e-4 or off[1] > 0.02:
        sys.exit("the scores here do not match the run")

    pool = np.array([i for i, n in enumerate(names) if n not in LEFT_OUT], np.int16)
    four = pool[np.array(list(combinations(range(len(pool)), 4)), np.int16)]
    quads = np.concatenate([four, four[:, [0, 2, 1, 3]], four[:, [0, 3, 1, 2]]])
    apart = np.linalg.norm(pos[:, None] - pos[None], axis=-1)
    closest = np.tile(np.min([apart[four[:, i], four[:, j]] for i, j in combinations(range(4), 2)], axis=0), 3)
    return names, pos, set(pool.tolist()), quads, score(field, weight, len(roi), quads), closest


def fonts():
    folder = Path(tempfile.mkdtemp())

    def face(source, name, **axes):
        font = TTFont(source)
        font.flavor = None
        instantiateVariableFont(font, {a.axisTag: axes.get(a.axisTag, a.defaultValue) for a in font["fvar"].axes}, inplace=True)
        font.save(folder / f"{name}.ttf")
        return font_manager.FontProperties(fname=str(folder / f"{name}.ttf"))

    system = "/System/Library/Fonts/SFNS.ttf"
    return {
        "ui": face(system, "ui", wght=400, opsz=21),
        "semi": face(system, "semi", wght=600, opsz=21),
        "display": face(ROOT / "docs/assets/fonts/jost-latin.woff2", "display", wght=500),
    }


def blank(theme, face):
    fig = plt.figure(figsize=SIZE, facecolor=theme["bg"])

    def put(x, y, words, font="ui", size=11, color="muted", **more):
        fig.text(x, y, words, fontproperties=face[font], fontsize=size, color=theme[color], va="center", **more)

    return fig, put


def key(fig, theme, x, y, fill, edge):
    ax = fig.add_axes((x, y - 0.015, 0.03 * SIZE[1] / SIZE[0], 0.03))
    ax.set(xlim=(-1.3, 1.3), ylim=(-1.3, 1.3), aspect="equal")
    ax.axis("off")
    ax.add_patch(Circle((0, 0), 1, fc=theme[fill], ec=theme[edge], lw=1.6))


def flat(names, pos):
    """The cap flattened about Cz (azimuthal equidistant, nose up), and the distance from HUB on it."""
    centre = np.linalg.lstsq(np.c_[2 * pos, np.ones(len(pos))], (pos**2).sum(1), rcond=None)[0][:3]
    v = (pos - centre) / np.linalg.norm(pos - centre, axis=1, keepdims=True)
    up = v[names.index("Cz")]
    north = np.array([0, 1.0, 0]) - up[1] * up
    north /= np.linalg.norm(north)
    angle, turn = np.degrees(np.arccos(np.clip(v @ up, -1, 1))), np.arctan2(v @ np.cross(north, up), v @ north)
    at = np.c_[angle * np.sin(turn), angle * np.cos(turn)]
    line = np.linspace(-110, 110, 440)
    points = np.stack(np.meshgrid(line, line), -1).reshape(-1, 2)
    hub = pos[names.index(HUB)]
    reach = np.linalg.norm(RBFInterpolator(at, pos)(points) - hub, axis=1).reshape(len(line), -1)
    return at, line, reach


def draw_map(theme, face, names, pos, searched, flattened):
    at, line, reach = flattened
    fig, put = blank(theme, face)
    put(0.01, 0.965, f"With {HUB} in the montage", "semi", 13, "text")
    put(0.01, 0.905, "Straight-line distance, in mm")
    x0, x1, y0, y1 = -90, 35, -16, 90
    ax = fig.add_axes((0, 0.235, 1, SIZE[0] / SIZE[1] * (y1 - y0) / (x1 - x0)))
    ax.set(xlim=(x0, x1), ylim=(y0, y1), aspect="equal")
    ax.axis("off")
    ax.contourf(line, line, reach, levels=[0, 50], colors=[theme["skip"]], alpha=0.10, zorder=0)
    ax.contourf(line, line, reach, levels=[0, 30], colors=[theme["skip"]], alpha=0.14, zorder=0)
    ax.contour(line, line, reach, levels=LIMITS, colors=[theme["skip"]], linewidths=[1.4, 1.1], linestyles=["-", (0, (4, 3))], zorder=1)
    me = names.index(HUB)
    column = reach[:, np.abs(line - at[me][0]).argmin()]
    for limit, gap, side in ((30, 2, "bottom"), (50, -2, "top")):
        foot = line[np.flatnonzero(column < limit).min()]
        ax.text(at[me][0] + 1, foot + gap, f"{limit} mm", fontproperties=face["ui"], fontsize=10, color=theme["skip"], ha="center", va=side, zorder=2)
    away = np.linalg.norm(pos - pos[me], axis=1)
    for i, name in enumerate(names):
        x, y = at[i]
        if i not in searched or not (x0 + 5 < x < x1 - 5 and y0 + 5 < y < y1 - 5):
            continue
        fill, edge, ink = ("text", "text", "bg") if i == me else ("skip", "skip", "on") if away[i] < 30 else ("bg", "skip", "skip") if away[i] < 50 else ("bg", "keep", "keep")
        ax.add_patch(Circle((x, y), 5.4 if i == me else 4.8, fc=theme[fill], ec=theme[edge], lw=1.4, zorder=3))
        ax.text(x, y, name, fontproperties=face["semi"], fontsize=9.5 if i == me else 8, color=theme[ink], ha="center", va="center_baseline", zorder=4)
    for y, fill, edge, words in ((0.170, "skip", "skip", "skipped at 30 mm and at 50 mm"), (0.110, "bg", "skip", "skipped at 50 mm only"), (0.050, "bg", "keep", f"can join {HUB} at both limits")):
        key(fig, theme, 0.01, y, fill, edge)
        put(0.075, y, words)
    return fig


def draw_cloud(theme, face, limit, names, quads, scored, closest):
    strength, focality = scored.T
    worth = strength * focality
    keep = closest >= limit
    full, best = int(np.argmax(worth)), int(np.argmax(np.where(keep, worth, -1)))
    fig, put = blank(theme, face)
    put(0.01, 0.965, f"{limit} mm limit", "semi", 13, "text")
    for x, color, words in ((0.60, "keep", "kept"), (0.765, "skip", "skipped")):
        key(fig, theme, x, 0.965, color, color)
        put(x + 0.055, 0.965, words)
    put(0.01, 0.905, "Focality: target over grey matter")
    box = (0.075, 0.345, 0.915, 0.525)
    ax = fig.add_axes(box)
    ax.set_facecolor("none")
    w, h = int(box[2] * SIZE[0] * DPI / 2), int(box[3] * SIZE[1] * DPI / 2)
    cell = ((focality - YLIM[0]) / (YLIM[1] - YLIM[0]) * h).astype(int) * w + ((strength - XLIM[0]) / (XLIM[1] - XLIM[0]) * w).astype(int)
    count = np.bincount(cell, minlength=w * h).reshape(h, w)  # fails if a montage falls outside the axes
    share = (np.bincount(cell[~keep], minlength=w * h).reshape(h, w) / np.maximum(count, 1))[..., None]
    color = np.array(to_rgb(theme["keep"])) * (1 - share) + np.array(to_rgb(theme["skip"])) * share
    ax.imshow(np.dstack([color, np.clip(0.21 * count**0.40, 0, 0.9) * (count > 0)]), extent=(*XLIM, *YLIM), origin="lower", aspect="auto", interpolation="nearest", zorder=1)
    ax.axhline(1, color=theme["line"], lw=0.9, ls=(0, (4, 3)), zorder=2)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(theme["line"])
    ax.set(xlim=XLIM, ylim=YLIM, xticks=[0.1, 0.2, 0.3], yticks=[1, 2, 3])
    ax.tick_params(length=0, pad=6)
    for label in ax.get_xticklabels() + ax.get_yticklabels():
        label.set(fontproperties=face["ui"], fontsize=11, color=theme["muted"])

    def ring(i, edge, z):
        ax.scatter(strength[i], focality[i], s=95, fc="none", ec=theme["bg"], lw=5.5, zorder=z)
        ax.scatter(strength[i], focality[i], s=95, fc="none", ec=theme[edge], lw=2.2, zorder=z + 1)

    if best != full:
        ring(full, "skip", 4)
        ax.annotate("the best montage\nis skipped", (strength[full], focality[full]), xytext=(2, 11), textcoords="offset points", ha="center", va="bottom", fontproperties=face["ui"], fontsize=10.5, color=theme["skip"], linespacing=1.2)
    ring(best, "text", 6)
    put(0.99, 0.262, "Strength: mean beat in the target, V/m", ha="right")
    put(0.01, 0.170, "Skipped")
    put(0.01, 0.105, f"{100 * (1 - keep.mean()):.0f} %", "display", 25, "skip")
    put(0.36, 0.170, "Best montage left")
    one, two = ("–".join(names[i] for i in quads[best][part]) for part in (slice(0, 2), slice(2, 4)))
    put(0.36, 0.110, f"{one} with {two}", "semi", 12.5, "text")
    below = 100 * (1 - worth[best] / worth[full])
    put(0.36, 0.050, "also the best of all" if best == full else f"{below:.0f} % below the best of all")
    print(f"{limit} mm: {keep.sum():,} of {len(keep):,} left; best {one} with {two}, {below:.1f} % below the best of all")
    return fig


def main(leadfield: str, run: str, out: str = str(ROOT / "docs/assets/imgs/ex-search")) -> None:
    names, pos, searched, quads, scored, closest = scores(Path(leadfield), Path(run))
    face, flattened = fonts(), flat(names, pos)
    for shade, theme in THEMES.items():
        pictures = {"map": draw_map(theme, face, names, pos, searched, flattened)}
        for limit in LIMITS:
            pictures[str(limit)] = draw_cloud(theme, face, limit, names, quads, scored, closest)
        for name, fig in pictures.items():
            fig.canvas.print_figure(png := Path(tempfile.mkdtemp()) / "a.png", dpi=DPI, facecolor=theme["bg"])
            plt.close(fig)
            dest = Path(out) / f"min-distance-{name}-{shade}.webp"
            Image.open(png).convert("RGB").save(dest, "WEBP", quality=88, method=6)
            print(f"  -> {dest.name} {dest.stat().st_size // 1024} KB")


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    main(*sys.argv[1:])
