"""Draw the field definitions page's TI_normal figure, ``docs/_includes/ti-normal.svg``.

Two points of the central grey-matter surface, each with two channel fields. Every length in the
picture is computed here by ``tit.calc``, so the picture cannot drift from the definition:
``TI_max`` with its direction (``envelope_max``) and ``TI_normal`` (``envelope`` along the normal,
which for two channels is twice the smaller normal component). The dotted lines are the fields'
normal components, which are projections because each field is linear; ``TI_normal`` is not a
projection of ``TI_max``. Colours are the site's tokens, so the figure follows the theme::

    PYTHONPATH=. uv run --no-project --with numpy python dev/build_ti_normal_figure.py [--check]

``--check`` fails when the committed SVG differs from what this script draws.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

from tit.calc import envelope, envelope_max

OUT = Path(__file__).resolve().parents[1] / "docs/_includes/ti-normal.svg"
SCALE = 380  # px per V/m
SURFACE = 262  # y of the central surface
NORMAL = np.array([0.0, 1.0, 0.0])

# (x of the point, E1, E2, the line under it), in V/m with y along the normal.
POINTS = [
    (220, (0.12, 0.22, 0.0), (-0.07, 0.19, 0.0), "Fields along the normal"),
    (470, (0.24, 0.05, 0.0), (0.19, -0.03, 0.0), "Fields along the cortex"),
]


def arrow(x0, y0, vx, vy, cls, head=9.0):
    """A line from (x0, y0) by (vx, vy) in V/m (y up), with an open head."""
    x1, y1 = x0 + vx * SCALE, y0 - vy * SCALE
    d = np.array([x1 - x0, y1 - y0])
    d /= np.linalg.norm(d)
    p = np.array([-d[1], d[0]])
    a, b = np.array([x1, y1]) - head * d + 0.55 * head * p, np.array([x1, y1]) - head * d - 0.55 * head * p
    return (
        f'<path class="{cls}" d="M{x0:.1f} {y0:.1f}L{x1:.1f} {y1:.1f}'
        f'M{a[0]:.1f} {a[1]:.1f}L{x1:.1f} {y1:.1f}L{b[0]:.1f} {b[1]:.1f}"/>'
    )


def point(x, e1, e2, note):
    E1, E2 = np.array([e1]), np.array([e2])
    amp, direction = envelope_max([E1, E2], return_direction=True)
    tmax, n_hat = float(amp[0]), direction[0]
    tnorm = float(envelope([E1, E2], NORMAL)[0])
    y = SURFACE
    top = y - 0.52 * SCALE
    out = [f'<line class="tn-normal" x1="{x}" y1="{y}" x2="{x}" y2="{top:.1f}"/>',
           f'<text class="tn-note" x="{x + 8}" y="{top + 10:.1f}">n̂, the normal</text>']
    for e, cls in ((e1, "tn-e1"), (e2, "tn-e2")):  # the normal components
        ty = y - e[1] * SCALE
        out.append(f'<line class="tn-drop" x1="{x + e[0] * SCALE:.1f}" y1="{ty:.1f}" x2="{x}" y2="{ty:.1f}"/>')
    out.append(f'<line class="tn-bar" x1="{x}" y1="{y}" x2="{x}" y2="{y - tnorm * SCALE:.1f}"/>')
    out.append(arrow(x, y, e1[0], e1[1], "tn-e1"))
    out.append(arrow(x, y, e2[0], e2[1], "tn-e2"))
    out.append(arrow(x, y, tmax * n_hat[0], tmax * n_hat[1], "tn-max"))
    # labels: the fields at their tips, the two results beside their marks
    for e, name, cls in ((e1, "E<tspan baseline-shift=\"sub\" font-size=\"70%\">1</tspan>", "tn-e1"),
                         (e2, "E<tspan baseline-shift=\"sub\" font-size=\"70%\">2</tspan>", "tn-e2")):
        tx, ty = x + e[0] * SCALE, y - e[1] * SCALE
        dx = 10 if e[0] >= 0 else -10
        anchor = "start" if e[0] >= 0 else "end"
        dy = -6 if e[1] >= 0.1 else (16 if e[1] < 0 else -8)
        out.append(f'<text class="tn-label {cls}" x="{tx + dx:.1f}" y="{ty + dy:.1f}" text-anchor="{anchor}">{name}</text>')
    mx, my = x + tmax * n_hat[0] * SCALE, y - tmax * n_hat[1] * SCALE
    vertical = abs(n_hat[1]) > 0.7
    out.append(
        f'<text class="tn-label tn-max" x="{mx + (-10 if vertical else 10):.1f}" y="{my + (0 if vertical else 5):.1f}"'
        f' text-anchor="{"end" if vertical else "start"}">TI_max {tmax:.2f} V/m</text>'
    )
    out.append(
        f'<text class="tn-label tn-strong" x="{x + 10}" y="{y - tnorm * SCALE + (4 if tnorm > 0.15 else -48):.1f}"'
        f' text-anchor="start">TI_normal {tnorm:.2f} V/m</text>'
    )
    out.append(f'<text class="tn-note" x="{x}" y="{SURFACE + 64}" text-anchor="middle">{note}</text>')
    return out, tmax, tnorm


def draw() -> tuple[str, list[tuple[float, float]]]:
    body, values = [], []
    for x, e1, e2, note in POINTS:
        part, tmax, tnorm = point(x, e1, e2, note)
        body += part
        values.append((tmax, tnorm))
    band = [
        f'<rect class="tn-gm" x="40" y="{SURFACE - 24}" width="660" height="48"/>',
        f'<line class="tn-surface" x1="40" y1="{SURFACE}" x2="700" y2="{SURFACE}"/>',
        f'<text class="tn-note" x="52" y="{SURFACE + 16}">grey matter</text>',
    ]
    svg = (
        '<svg class="ti-normal" viewBox="0 0 770 350" role="img" aria-labelledby="ti-normal-title">'
        '<title id="ti-normal-title">Two points of the central grey-matter surface, each with two channel fields, '
        "the TI_max arrow and the TI_normal bar along the surface normal: TI_normal is close to TI_max where both "
        "fields run along the normal, and small where they run along the cortex.</title>"
        + "".join(band + body)
        + "</svg>\n"
    )
    return svg, values


def main() -> int:
    svg, values = draw()
    for (tmax, tnorm), (_, _, _, note) in zip(values, POINTS):
        print(f"{note}: TI_max {tmax:.3f} V/m, TI_normal {tnorm:.3f} V/m")
    if "--check" in sys.argv:
        if OUT.read_text() != svg:
            print(f"{OUT} is stale: run dev/build_ti_normal_figure.py", file=sys.stderr)
            return 1
        return 0
    OUT.write_text(svg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
