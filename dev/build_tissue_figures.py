#!/usr/bin/env python3
"""Draw the tissue conductivity figures of the website from docs/_data/tissue_conductivity.json.

Writes docs/_includes/tissue/{ranges,comparison,frequency,table}.html: SimNIBS's default
conductivities in the range of reported values (for /learn/) and against the IT'IS database, the Gabriel model over frequency, and their numbers. Plain HTML and
inline SVG, coloured by the theme (docs/_sass/_tissue.scss), so no script or picture is loaded.

Run after changing the data::

    python dev/build_tissue_figures.py
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

DOCS = Path(__file__).resolve().parent.parent / "docs"
EPS0 = 8.8541878e-12  # F/m
LOW, HIGH = 2e3, 2e4  # Hz, the zoom
AXIS = math.log10(0.002), math.log10(5)  # S/m, the comparison's axis
X0, X1, Y0, Y1, WIDTH, HEIGHT = 104, 448, 14, 280, 500, 310
NAME_GAP = 15.5  # px between two names


def model(tissue: dict, hz) -> tuple[np.ndarray, np.ndarray]:
    """Conductivity (S/m) and relative permittivity of the four-term Cole-Cole model."""
    g, w = tissue["gabriel"], 2 * np.pi * np.asarray(hz, float)
    eps = g["ef"] + sum(d / (1 + (1j * w * tau) ** (1 - a)) for d, tau, a in g["poles"])
    return g["sigma"] - w * EPS0 * eps.imag, eps.real


def spread(heights: list[float], low: float, high: float) -> list[float]:
    """Push heights at least NAME_GAP apart, in their order and inside the plot."""
    order = np.argsort(heights)
    y = np.array(heights, float)[order]
    for _ in range(500):
        for i in range(len(y) - 1):
            push = (NAME_GAP - (y[i + 1] - y[i])) / 2
            if push > 0:
                y[i] -= push
                y[i + 1] += push
        y[0], y[-1] = max(y[0], low), min(y[-1], high)
    out = np.empty_like(y)
    out[order] = y
    return list(out)


def short(value: float) -> str:
    return f"{value:.2g}" if value < 0.05 else f"{value:.2f}"


def span(ends: list[str]) -> str:
    return ends[0] if ends[0] == ends[1] else " to ".join(ends)


def at(value: float) -> str:
    """Where a conductivity stands on the comparison's axis."""
    return f"{100 * (math.log10(value) - AXIS[0]) / (AXIS[1] - AXIS[0]):.1f}%"


def axis() -> str:
    ticks = "".join(f'<span style="left: {at(v)}">{v:g}</span>' for v in (0.01, 0.1, 1))
    return f'  <div class="ruler__axis" aria-hidden="true">{ticks}</div>'


def ranges(tissues: list[dict]) -> str:
    """The value the toolbox uses in the range of reported ones, and nothing else."""
    out = [
        '<figure class="ruler cond" aria-labelledby="cond-title">',
        '  <figcaption id="cond-title">Tissue conductivity in siemens per meter, on a logarithmic scale</figcaption>',
        '  <p class="cond__key"><span><i class="cond__sim"></i>Used in TI-Toolbox (SimNIBS default)</span>'
        '<span><i class="cond__range"></i>Range of reported values</span></p>',
    ]
    for t in tissues:
        low, high = t["low_frequency"]["min"], t["low_frequency"]["max"]
        out.append(
            f'  <div class="ruler__row">\n    <p>{t["name"]} <span>{t["simnibs"]:g}, reported {short(low)} to {short(high)}</span></p>\n'
            f'    <div class="ruler__track"><span class="cond__range" style="left: {at(low)}; width: calc({at(high)} - {at(low)})"></span>'
            f'<span class="cond__sim" style="left: {at(t["simnibs"])}"></span></div>\n  </div>'
        )
    out.append(axis())
    out.append(
        "  <p class=\"cond__source\">Low-frequency values. <a href=\"{{ '/wiki/tissue-conductivity/' | relative_url }}\">Where they come from, and how conductivity changes with frequency</a></p>\n</figure>"
    )
    return "\n".join(out) + "\n"


def comparison(tissues: list[dict]) -> str:
    out = [
        '<figure class="ruler cond" aria-labelledby="cond-title">',
        '  <figcaption id="cond-title">Tissue conductivity in siemens per meter, on a logarithmic scale</figcaption>',
        '  <p class="cond__key"><span><i class="cond__sim"></i>SimNIBS default</span>'
        '<span><i class="cond__mean"></i>IT\'IS low-frequency mean</span>'
        '<span><i class="cond__range"></i>IT\'IS low-frequency range</span>'
        '<span><i class="cond__gab"></i>IT\'IS Gabriel model, 10 kHz</span></p>',
    ]
    for t in tissues:
        lf, gabriel = t["low_frequency"], float(model(t, 1e4)[0])
        if math.log10(gabriel) < AXIS[0]:
            mark = f'<span class="cond__gab" style="left: 0"></span><span class="cond__off">{gabriel:.1g}, off the scale</span>'
        else:
            mark = f'<span class="cond__gab" style="left: {at(gabriel)}"></span>'
        out.append(
            f'  <div class="ruler__row">\n    <p>{t["name"]} <span>SimNIBS {t["simnibs"]:g}, IT\'IS {short(lf["mean"])}</span></p>\n'
            f'    <div class="ruler__track"><span class="cond__range" style="left: {at(lf["min"])}; width: calc({at(lf["max"])} - {at(lf["min"])})"></span>'
            f'<span class="cond__mean" style="left: {at(lf["mean"])}"></span>{mark}'
            f'<span class="cond__sim" style="left: {at(t["simnibs"])}"></span></div>\n  </div>'
        )
    out.append(axis() + "\n</figure>")
    return "\n".join(out) + "\n"


def plot(
    tissues: list[dict], which: int, hz: tuple, values: tuple, ticks: list, label: str
) -> str:
    """One SVG: `which` is 0 for conductivity, 1 for permittivity. The names stand at the left ends."""
    (f0, f1), (v0, v1) = np.log10(hz), np.log10(values)
    whole = hz[0] < LOW

    def x(f):
        return X0 + (X1 - X0) * (np.log10(f) - f0) / (f1 - f0)

    def y(v):
        return Y1 - (Y1 - Y0) * (np.log10(v) - v0) / (v1 - v0)

    out = [
        f'<svg class="freq__svg" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-label="{label}">'
    ]
    if whole:
        out.append(
            f'<rect class="freq__band" x="{x(LOW):.1f}" y="{Y0}" width="{x(HIGH) - x(LOW):.1f}" height="{Y1 - Y0}"/>'
        )
    first, last = math.ceil(v0 - 1e-9), math.floor(v1 + 1e-9)
    for k in range(first, last + 1, 2 if last - first > 5 else 1):
        text = (
            f"{10.0**k:g}"
            if k <= 2
            else (
                "1,000"
                if k == 3
                else "10" + str(k).translate(str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹"))
            )
        )
        at = y(10.0**k)
        out.append(
            f'<line class="freq__grid" x1="{X0}" x2="{X1}" y1="{at:.1f}" y2="{at:.1f}"/><text x="{X1 + 8}" y="{at + 4:.1f}">{text}</text>'
        )
    out.append(f'<line class="freq__axis" x1="{X0}" x2="{X1}" y1="{Y1}" y2="{Y1}"/>')
    for f, text in ticks:
        out.append(
            f'<text x="{x(f):.1f}" y="{Y1 + 19}" text-anchor="{"end" if f == hz[1] else "middle"}">{text}</text>'
        )
    # Grey and white matter start at one conductivity: their names take the order just after it.
    near = hz[0] * (1.5 if whole and which == 0 else 1)
    names = spread([float(y(model(t, near)[which])) for t in tissues], Y0 + 4, Y1 - 2)
    f = np.logspace(f0, f1, 120)
    for t, name in zip(tissues, names):
        line = "L".join(f"{a:.1f} {b:.1f}" for a, b in zip(x(f), y(model(t, f)[which])))
        start, kind = float(y(model(t, hz[0])[which])), f'freq__line--{t["kind"]}'
        out.append(
            f'<path class="freq__line {kind}" d="M{line}"/><path class="freq__lead {kind}" d="M{X0 - 2} {start:.1f}L{X0 - 12} {name:.1f}"/>'
            f'<text class="freq__name" x="{X0 - 16}" y="{name + 4:.1f}" text-anchor="end">{t["line"]}</text>'
        )
    return "".join(out) + "</svg>"


def frequency(tissues: list[dict]) -> str:
    whole = [
        (10, "10 Hz"),
        (1e3, "1 kHz"),
        (1e5, "100 kHz"),
        (1e7, "10 MHz"),
        (1e9, "1 GHz"),
    ]
    zoom = [(2e3, "2 kHz"), (5e3, "5 kHz"), (1e4, "10 kHz"), (2e4, "20 kHz")]
    panels = []
    for which, title, full, near in (
        (0, "Conductivity, in siemens per meter", (1e-4, 5), (1e-4, 5)),
        (1, "Relative permittivity", (10, 1e8), (50, 2e5)),
    ):
        what = title.split(",")[0]
        a = plot(
            tissues,
            which,
            (10, 1e9),
            full,
            whole,
            f"{what} of nine head tissues from 10 Hz to 1 GHz",
        )
        b = plot(
            tissues,
            which,
            (LOW, HIGH),
            near,
            zoom,
            f"{what} of nine head tissues from 2 to 20 kHz",
        )
        panels.append(
            f'<div class="freq__panel"><p>{title}</p><div class="freq__all">{a}</div><div class="freq__zoom">{b}</div></div>'
        )
    return (
        '<figure class="freq">\n<fieldset class="lesson__choice"><legend>Frequency range</legend>'
        '<label><input type="radio" name="freq" value="all" checked><span>10 Hz to 1 GHz</span></label>'
        '<label><input type="radio" name="freq" value="zoom"><span>2 to 20 kHz</span></label></fieldset>\n'
        '<div class="freq__panels">\n' + "\n".join(panels) + "\n</div>\n"
        "<figcaption>The Gabriel model in the IT'IS database. The shaded band is 2 to 20 kHz.</figcaption>\n</figure>\n"
    )


def table(tissues: list[dict]) -> str:
    out = [
        "<table>\n<thead><tr><th>Tissue</th><th>SimNIBS default</th><th>IT'IS mean (range)</th>"
        "<th>Gabriel, 2 to 20 kHz</th><th>Permittivity, 2 to 20 kHz</th></tr></thead>\n<tbody>"
    ]
    for t in tissues:
        lf, (sigma, eps) = t["low_frequency"], model(t, [LOW, HIGH])
        e = [f"{float(f'{v:.3g}'):,.0f}" for v in eps]
        out.append(
            f'<tr><td>{t["name"]}</td><td>{t["simnibs"]:g}</td><td>{short(lf["mean"])} ({short(lf["min"])} to {short(lf["max"])})</td>'
            f"<td>{span([f'{v:.2g}' for v in sigma])}</td><td>{span(e)}</td></tr>"
        )
    return "\n".join(out) + "\n</tbody>\n</table>\n"


def main() -> None:
    tissues = json.loads((DOCS / "_data/tissue_conductivity.json").read_text())[
        "tissues"
    ]
    folder = DOCS / "_includes/tissue"
    folder.mkdir(exist_ok=True)
    for name, draw in (
        ("ranges", ranges),
        ("comparison", comparison),
        ("frequency", frequency),
        ("table", table),
    ):
        (folder / f"{name}.html").write_text(draw(tissues), encoding="utf-8")


if __name__ == "__main__":
    main()
