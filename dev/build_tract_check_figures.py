# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "h5py", "numba", "matplotlib", "pillow", "fonttools", "brotli"]
# ///
"""Draw the figures of the network check page (``docs/wiki/tractography-check.md``) from the check's
CSVs, one per figure, each holding exactly the numbers it draws::

    uv run dev/build_tract_check_figures.py CSV_DIR [docs/assets/imgs/tract-check]

``CSV_DIR`` is the ``figures/`` folder of the check's public package. Writes
``{recompute,align-null,angle,random,specificity,fem}-{light,dark}.webp`` in the style of
``build_min_distance_figure.py`` (the site's colours and fonts; run it on a Mac). No anatomy is drawn.
"""

from __future__ import annotations

import csv
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

import numpy as np
from build_min_distance_figure import DPI, ROOT, THEMES, fonts
from matplotlib import pyplot as plt
from matplotlib.colors import to_rgb
from PIL import Image

#: The three tracts, in the CSVs' order; the FEM CSV names them in full.
TRACTS = {
    "T1": "posterior thalamocortical (bilateral)",
    "T2": "superior frontal, callosal",
    "T3": "left hippocampal-cortical",
}
#: A third colour beside the theme's two: --pair-b-line of _tokens.scss.
THIRD = {"light": "#b98600", "dark": "#f2b90f"}
#: The specificity figure's row labels, shorter than the CSV's.
SHORT = {"mask TI_max": "mask TI_max", "ti_along rank": "ti_along rank", "thalami GM, mask TI_max": "thalami, grey matter",
         "L hippocampus GM, mask TI_max": "left hippocampus, grey matter"}  # fmt: skip


def rows(folder: Path, name: str) -> list[dict]:
    with (folder / f"{name}.csv").open(newline="") as f:
        return list(csv.DictReader(f))


class Canvas:
    """A figure on the theme's ground with a title and a line under it, and the axes styled the site's way."""

    def __init__(self, theme, face, size, title, under):
        self.theme, self.face, self.size = theme, face, size
        self.fig = plt.figure(figsize=size, facecolor=theme["bg"])
        top = 1 - 0.13 / size[1]
        self.put(0.01, top, title, "semi", 12.5, "text")
        self.put(0.01, top - 0.24 / size[1], under)

    def put(self, x, y, words, font="ui", size=10, color="muted", **more):
        self.fig.text(x, y, words, fontproperties=self.face[font], fontsize=size, color=self.theme[color], va="center", **more)

    def axes(self, box, xlabel="", ylabel=""):
        ax = self.fig.add_axes(box)
        ax.set_facecolor("none")
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color(self.theme["line"])
        ax.tick_params(length=3, pad=4, color=self.theme["line"])
        for label in ax.get_xticklabels(which="both") + ax.get_yticklabels(which="both"):
            label.set(fontproperties=self.face["ui"], fontsize=9, color=self.theme["muted"])
        ax.set_xlabel(xlabel, fontproperties=self.face["ui"], fontsize=9.5, color=self.theme["muted"])
        ax.set_ylabel(ylabel, fontproperties=self.face["ui"], fontsize=9.5, color=self.theme["muted"])
        return ax

    def ticks(self, ax):
        """Style the tick labels after the limits and scales are set (matplotlib makes new ones)."""
        for label in ax.get_xticklabels(which="both") + ax.get_yticklabels(which="both"):
            label.set(fontproperties=self.face["ui"], fontsize=9, color=self.theme["muted"])

    def legend(self, ax, **more):
        leg = ax.legend(frameon=False, prop=self.face["ui"], labelcolor=self.theme["text"], **more)
        for text in leg.get_texts():
            text.set_fontsize(9)
        return leg


def colours(shade, theme):
    return (theme["keep"], theme["skip"], THIRD[shade])


def histograms(folder, name, group):
    data = defaultdict(lambda: ([], [], []))
    for r in rows(folder, name):
        lo, hi, n = data[r[group]]
        lo.append(float(r["bin_lo"]))
        hi.append(float(r["bin_hi"]))
        n.append(float(r["count"]))
    return {k: (np.r_[lo, hi[-1]], np.asarray(n)) for k, (lo, hi, n) in data.items()}


def recompute(folder, shade, theme, face):
    c = Canvas(theme, face, (5.6, 3.5), "Separate code against the toolbox", "Relative difference per point, 16.7 million points")
    ax = c.axes((0.12, 0.17, 0.85, 0.56), "relative difference (lowest bin: 1e-12 or less)", "fraction of points")
    names = {"ti_along": "ti_along", "ti_max": "ti_max", "ti_avg (independent: 4000-direction average)": "ti_avg (4,000-direction average)"}
    for (key, (edges, n)), color, style in zip(histograms(folder, "A1_recompute_error", "quantity").items(), colours(shade, theme), ("-", "--", ":")):
        ax.stairs(n / n.sum(), edges, color=color, lw=1.7, ls=style, label=names.get(key, key))
    ax.set(xscale="log", yscale="log")
    c.ticks(ax)
    leg = c.fig.legend(*ax.get_legend_handles_labels(), loc="upper left", bbox_to_anchor=(0.0, 0.84), ncol=3, frameon=False,
                       prop=face["ui"], labelcolor=theme["text"], columnspacing=1.2)
    for text in leg.get_texts():
        text.set_fontsize(9)
    return c.fig


def align_null(folder, shade, theme, face):
    c = Canvas(theme, face, (5.6, 3.5), "align_index with real and with random directions", "Per streamline, 110,049 streamlines, one field")
    ax = c.axes((0.12, 0.17, 0.85, 0.56), "align_index per streamline (no unit)", "fraction of streamlines")
    names = {"streamline tangents": "fibre directions", "tangents shuffled across points": "directions shuffled across points",
             "random unit tangents": "random directions"}  # fmt: skip
    data = histograms(folder, "A3_align_index_null", "tangents")
    for key, color, style in zip(names, colours(shade, theme), ("-", "--", ":")):
        edges, n = data[key]
        ax.stairs(n / n.sum(), edges, color=color, lw=1.7, ls=style, label=names[key])
    ax.axvline(1, color=theme["line"], lw=0.8, ls=(0, (2, 2)))
    ax.set_xlim(0, 2)
    c.ticks(ax)
    leg = c.fig.legend(*ax.get_legend_handles_labels(), loc="upper left", bbox_to_anchor=(0.0, 0.84), ncol=3, frameon=False,
                       prop=face["ui"], labelcolor=theme["text"], columnspacing=1.2)
    for text in leg.get_texts():
        text.set_fontsize(9)
    return c.fig


def angle(folder, shade, theme, face):
    r = rows(folder, "A3_avg_over_max_by_angle")
    c = Canvas(theme, face, (5.6, 3.5), "ti_avg / ti_max against the channels' crossing angle", "Points where the two channels' amplitudes are within 5 %")
    ax = c.axes((0.12, 0.17, 0.85, 0.62), "crossing angle of the two channel fields (degrees, folded to 0–90)", "ti_avg / ti_max (no unit)")
    a = np.radians(np.linspace(0, 90, 181))
    ax.plot(np.degrees(a), (2 - np.cos(a / 2) - np.sin(a / 2)) / (2 * np.cos(a / 2)), color=theme["line"], lw=1.4, label="derived, equal amplitudes")
    mid = [(float(x["angle_lo_deg"]) + float(x["angle_hi_deg"])) / 2 for x in r]
    ax.plot(mid, [float(x["median_ratio"]) for x in r], "o", color=theme["skip"], ms=5, label="median of the points in each 10° bin")
    ax.set_xlim(0, 90)
    ax.set_xticks(range(0, 91, 15))
    c.ticks(ax)
    c.legend(ax, loc="upper center")
    return c.fig


def random(folder, shade, theme, face):
    """Per tract, one panel per optimisation: the 200 random montages on the score it maximised and a line
    at its optimum; flex-search's optimum, which maximised mean TI_max too, is the second line there."""
    W, H = 6.8, 7.4  # inches; the layout below is in inches from the top

    def y(inch):
        return 1 - inch / H

    c = Canvas(theme, face, (W, H), "Each optimum against 200 random montages", "Each panel shows only the score that was optimised")
    scores = (("mask TI_max", "Optimised for mean TI_max in the tract mask"), ("ti_along", "Optimised for ti_along on the streamlines"))
    lines = {"optimum": ("Optimum", theme["keep"], "-"), "flex-search optimum (full simulation)": ("Flex-search optimum (full simulation)", theme["skip"], (0, (4, 2)))}
    data = {t: rows(folder, f"B_random_{t}") for t in TRACTS}
    for kind in {x["kind"] for r in data.values() for x in r}:
        assert kind == "random" or kind in lines, f"a line nobody draws: {kind}"
    for j, (_, heading) in enumerate(scores):
        c.put(0.09 + j * 0.48, y(1.02), heading, "semi", 10, "text")
    for i, (tract, name) in enumerate(TRACTS.items()):
        top = 1.32 + i * 2.0
        c.put(0.01, y(top), f"{tract}  {name}", "ui", 9.5, "text")
        for j, (score, _) in enumerate(scores):
            every = [float(x["value_v_per_m"]) for r in data.values() for x in r if x["score"] == score]
            bins = np.linspace(0, max(every) * 1.04, 36)  # shared by the three tracts on a score
            r = [x for x in data[tract] if x["score"] == score]
            rnd = [float(x["value_v_per_m"]) for x in r if x["kind"] == "random"]
            assert len(rnd) == 200, f"{tract} {score}: {len(rnd)} random montages"
            ax = c.axes((0.09 + j * 0.48, y(top + 1.6), 0.40, 1.35 / H), "V/m" if i == 2 else "", "Configurations" if j == 0 else "")
            ax.hist(rnd, bins=bins, color=theme["line"], alpha=0.45, lw=0, label="Random")
            for x in r:
                if x["kind"] in lines:
                    words, color, style = lines[x["kind"]]
                    ax.axvline(float(x["value_v_per_m"]), color=color, lw=1.8, ls=style, label=words)
            ax.set_xlim(0, bins[-1])
            c.ticks(ax)
    handles = {}
    for ax in c.fig.axes:
        for h, label in zip(*ax.get_legend_handles_labels()):
            handles.setdefault(label, h)
    leg = c.fig.legend(handles.values(), handles.keys(), loc="upper left", bbox_to_anchor=(0.0, y(0.55)), ncol=3,
                       frameon=False, prop=face["ui"], labelcolor=theme["text"], handlelength=2.4, columnspacing=1.2)
    for text in leg.get_texts():
        text.set_fontsize(9)
    return c.fig


def specificity(folder, shade, theme, face):
    """Every optimum scored on every tract, as % over the random median; a tract's own optima ringed."""
    r = rows(folder, "B_specificity")
    targets = list(dict.fromkeys(x["target"] for x in r))
    optima = list(dict.fromkeys(x["optimum"] for x in r))
    label = []
    for o in optima:
        tract, _, score = o.partition(", ")
        label.append(f"{tract}, {SHORT[score]}" if tract in TRACTS else SHORT[o])
    c = Canvas(theme, face, (6.8, 4.1), "Each optimum scored on every tract", "Gain over the mean of 200 random montages, %; ringed: the tract's own optima")
    lo = np.array(to_rgb(theme["bg"]))
    hi = np.array(to_rgb(theme["keep"]))
    for j, (col, title) in enumerate((("timean_gain_pct", "mean TI_max in the tract mask"), ("ti_along_gain_pct", "median ti_along on the streamlines"))):
        M = np.full((len(optima), len(targets)), np.nan)
        for x in r:
            M[optima.index(x["optimum"]), targets.index(x["target"])] = float(x[col])
        ax = c.axes((0.335 + j * 0.34, 0.06, 0.27, 0.68))
        share = np.clip(M / 240, 0, 1)[..., None]
        ax.imshow(lo * (1 - share) + hi * share, aspect="auto", interpolation="nearest")
        for (a, b), v in np.ndenumerate(M):
            ink = theme["on"] if v > 150 else theme["text"]
            ax.text(b, a, f"{round(v):+d}" if round(v) else "0", ha="center", va="center", fontproperties=face["ui"], fontsize=8.5, color=ink)
            if optima[a].split(",")[0] == targets[b]:
                ax.add_patch(plt.Rectangle((b - 0.5, a - 0.5), 1, 1, fc="none", ec=theme["text"], lw=1.4))
        ax.set_xticks(range(len(targets)), [f"on {t}" for t in targets])
        ax.xaxis.tick_top()
        ax.set_yticks(range(len(optima)), label if j == 0 else [""] * len(optima))
        ax.tick_params(length=0)
        for side in ax.spines.values():
            side.set_visible(False)
        c.ticks(ax)
        c.put(0.335 + j * 0.34 + 0.135, 0.815, title, "semi", 9.5, "text", ha="center")
    c.put(0.01, 0.815, "montage optimised for", "semi", 9.5, "text")
    return c.fig


def fem(folder, shade, theme, face):
    r = rows(folder, "B_fem")
    full = {v: k for k, v in TRACTS.items()}
    c = Canvas(theme, face, (6.8, 4.0), "Leadfield score against a full simulation", "The same montage scored both ways, 20 simulations on three tracts; dotted: equal")
    for j, (a, b, title) in enumerate((("lf_timean", "fem_timean", "Mean TI_max in the tract mask (V/m)"), ("lf_ti_along", "fem_ti_along", "Median ti_along on the streamlines (V/m)"))):
        ax = c.axes((0.10 + j * 0.49, 0.14, 0.38, 0.56), "leadfield", "direct FEM")
        c.put(0.04 + j * 0.49, 0.745, title, "semi", 9.5, "text")
        for name, color, marker in zip(TRACTS.values(), colours(shade, theme), "osD"):
            xs = [float(x[a]) for x in r if x["target"] == name]
            ys = [float(x[b]) for x in r if x["target"] == name]
            ax.plot(xs, ys, marker, color=color, ms=5, ls="none", label=f"{full[name]} {name}")
        top = max(float(x[k]) for x in r for k in (a, b)) * 1.08
        ax.plot([0, top], [0, top], color=theme["line"], lw=0.8, ls=(0, (2, 2)))
        ax.set(xlim=(0, top), ylim=(0, top), aspect="equal")
        c.ticks(ax)
    leg = c.fig.legend(*c.fig.axes[0].get_legend_handles_labels(), loc="upper left", bbox_to_anchor=(0.0, 0.855), ncol=3,
                       frameon=False, prop=face["ui"], labelcolor=theme["text"], handletextpad=0.2, columnspacing=1.0)
    for text in leg.get_texts():
        text.set_fontsize(8.5)
    return c.fig


FIGURES = {"recompute": recompute, "align-null": align_null, "angle": angle, "random": random, "specificity": specificity, "fem": fem}


def main(folder: str, out: str = str(ROOT / "docs/assets/imgs/tract-check")) -> None:
    face = fonts()
    Path(out).mkdir(parents=True, exist_ok=True)
    for shade, theme in THEMES.items():
        for name, draw in FIGURES.items():
            fig = draw(Path(folder), shade, theme, face)
            fig.canvas.print_figure(png := Path(tempfile.mkdtemp()) / "a.png", dpi=DPI, facecolor=theme["bg"])
            plt.close(fig)
            dest = Path(out) / f"{name}-{shade}.webp"
            Image.open(png).convert("RGB").save(dest, "WEBP", quality=88, method=6)
            print(f"  -> {dest.name} {Image.open(dest).size} {dest.stat().st_size // 1024} KB")


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    main(*sys.argv[1:])
