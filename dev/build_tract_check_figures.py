# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "h5py", "numba", "matplotlib", "pillow", "fonttools", "brotli"]
# ///
"""Draw the check figure of the network targets page (``docs/wiki/tractography-targets.md``) from the
check's CSVs::

    uv run dev/build_tract_check_figures.py CSV_DIR [docs/assets/imgs/tract-check]

``CSV_DIR`` is the ``figures/`` folder of the check's public package. Writes
``random-{light,dark}.webp`` in the style of
``build_min_distance_figure.py`` (the site's colours and fonts; run it on a Mac). No anatomy is drawn.
"""

from __future__ import annotations

import csv
import sys
import tempfile
from pathlib import Path

import numpy as np
from build_min_distance_figure import DPI, ROOT, THEMES, fonts
from matplotlib import pyplot as plt
from PIL import Image

#: The three tracts, in the CSVs' order; the FEM CSV names them in full.
TRACTS = {
    "T1": "posterior thalamocortical (bilateral)",
    "T2": "superior frontal, callosal",
    "T3": "left hippocampal-cortical",
}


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


FIGURES = {"random": random}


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
