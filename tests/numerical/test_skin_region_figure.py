"""valid_skin_region.png shows the allowed scalp in green from the side that has it.

A unit sphere stands in for the head, its upper half allowed. By geometry the view from above
is then all green and the front view is green above the equator and grey below it, whatever
the triangles' winding (both windings are drawn).

Run (in the image; matplotlib is real there)::

    simnibs_python -m pytest tests/numerical/test_skin_region_figure.py -q -p no:cacheprovider
"""

from __future__ import annotations

import numpy as np
import pytest


def _sphere():
    from scipy.spatial import ConvexHull

    i = np.arange(4000) + 0.5
    z = 1 - 2 * i / len(i)
    turn = np.pi * (1 + 5**0.5) * i
    r = np.sqrt(1 - z**2)
    points = np.column_stack([r * np.cos(turn), r * np.sin(turn), z])
    con = ConvexHull(points).simplices
    corners = points[con]
    normal = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    inward = (normal * corners.mean(1)).sum(1) < 0
    con[inward] = con[inward][:, ::-1]
    return points, con


@pytest.mark.parametrize("winding", [1, -1])
def test_the_allowed_half_is_green_and_the_rest_grey(tmp_path, winding) -> None:
    from PIL import Image

    from tit.opt.flex.skin_visualization import _plot_skin_region

    points, con = _sphere()
    out = tmp_path / "skin.png"
    _plot_skin_region(points, con[:, ::winding], points[:, 2] > 0, out)
    rgb = np.asarray(Image.open(out).convert("RGB"), dtype=int)
    # The drawn heads, without the title and the legend.
    rows = slice(int(rgb.shape[0] * 0.25), int(rgb.shape[0] * 0.82))
    top, front = (
        rgb[rows, int(rgb.shape[1] * k / 4) : int(rgb.shape[1] * (k + 1) / 4)]
        for k in (0, 1)
    )

    def green(a):
        return a[..., 1] - a[..., 0] > 40

    def grey(a):
        spread = a.max(-1) - a.min(-1)
        return (spread < 20) & (a.max(-1) < 235)

    assert green(top).sum() > 20 * grey(top).sum()
    rows_green = np.flatnonzero(green(front).any(1))
    rows_grey = np.flatnonzero(grey(front).sum(1) > 20)
    # The boundary is ragged by one triangle, about 15 px here.
    assert rows_green.max() <= rows_grey.min() + 20
    assert 0.8 < green(front).sum() / grey(front).sum() < 1.25
