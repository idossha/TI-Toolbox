"""
Shared matplotlib helpers.

Goals:
- Keep plotting code headless-safe (Docker/CI) without forcing backend changes at import-time.
- Avoid importing matplotlib globally when not needed.
"""

from dataclasses import dataclass
from typing import Any


def ensure_headless_matplotlib_backend(backend: str = "Agg") -> None:
    """
    Best-effort backend setup for headless environments.

    Important:
    - This should be called BEFORE importing matplotlib.pyplot.
    - If a backend is already active, we do not force-change it.
    """
    import os
    import matplotlib

    os.environ.setdefault("MPLBACKEND", backend)

    current = str(matplotlib.get_backend() or "")
    if current and current.lower() != backend.lower():
        # Backend already selected; don't override.
        return

    matplotlib.use(backend)  # type: ignore[attr-defined]


#: The look shared by the result figures: plain sans text, no box round the plot.
#: Liberation Sans is the image's metric-compatible Arial.
FIGURE_RC = {
    "font.family": "sans-serif",
    "font.sans-serif": ["Arial", "Liberation Sans", "DejaVu Sans"],
    "font.size": 10,
    "text.color": "#15181d",
    "axes.labelcolor": "#15181d",
    "axes.edgecolor": "#767f8d",
    "axes.linewidth": 0.8,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "xtick.color": "#5a6473",
    "ytick.color": "#5a6473",
    "legend.frameon": False,
}


def set_titles(ax, title: str, subtitle: str = "") -> None:
    """A bold title at the left with an optional grey line under it."""
    ax.set_title(title, loc="left", weight="bold", pad=24 if subtitle else 10)
    if subtitle:
        ax.annotate(
            subtitle,
            (0, 1),
            xytext=(0, 9),
            xycoords="axes fraction",
            textcoords="offset points",
            color="#5a6473",
            fontsize=9.5,
        )


@dataclass(frozen=True, slots=True)
class SaveFigOptions:
    """Options forwarded to ``Figure.savefig``.

    Attributes
    ----------
    dpi : int
        Resolution in dots per inch (default 600).
    bbox_inches : str
        Bounding-box mode passed to *savefig* (default ``"tight"``).
    facecolor : str
        Background colour of the saved figure (default ``"white"``).
    edgecolor : str
        Edge colour of the saved figure (default ``"none"``).
    """

    dpi: int = 600
    bbox_inches: str = "tight"
    facecolor: str = "white"
    edgecolor: str = "none"


def savefig_close(
    fig: Any,
    output_file: str,
    *,
    fmt: str | None = None,
    opts: SaveFigOptions = SaveFigOptions(),
) -> str:
    """
    Save a matplotlib Figure and close it.

    Uses fig.savefig (not plt.savefig) to avoid relying on global pyplot state.
    """
    fig.savefig(
        output_file,
        dpi=opts.dpi,
        bbox_inches=opts.bbox_inches,
        facecolor=opts.facecolor,
        edgecolor=opts.edgecolor,
        format=fmt,
    )
    import matplotlib.pyplot as plt

    plt.close(fig)

    return output_file
