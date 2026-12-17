"""tit.plotting.slices: one orientation convention for every report panel.

Pins (2026-09-28, ARCHITECTURE.md §14): on a RAS voxel grid, panels are neurological —
subject left on image left, anterior up in axial panels, superior up in coronal and sagittal
panels, anterior on the right in sagittal panels; slice choice never lands on a (nearly) empty
slice; mosaics centre tiles in equal cells. Panels are never cropped (2026-10-31): every panel
is the whole slice, and every mosaic cell frames it in ``MARGIN`` black voxels, so a head that fills
its grid still has a margin. Expected positions come from where the markers were planted, not from
the code under test. Reordering LAS / PSR grids to RAS (``canonical``) needs
the real nibabel and is pinned in tests/numerical/test_dti_advisories.py.

Panels are drawn to scale (2026-12-17): a 30 mm sphere in an anisotropic grid (2 x 1 x 1,
1 x 1 x 3, and sub-101's 0.8 x 0.5 x 0.5 mm) is round in every plane, and its centre sits at the
pixel its world position gives on a grid of the smallest voxel size. Before, ``oriented`` drew one
pixel per voxel, so sub-101's simulation report squashed the axial and coronal panels left-right
by 0.5 / 0.8. Expected pixels come from the sphere's world centre and the grid's edges, not from
the code. Real ``canonical`` with flipped and oblique grids: tests/numerical/test_slices_anisotropic.py.
"""

import numpy as np
import pytest

from tit.plotting import slices as sl

SHAPE = (
    20,
    30,
    40,
)  # x (L->R), y (P->A), z (I->S): asymmetric so an axis mix-up is loud
EYE = np.eye(4)  # 1 mm isotropic: panels are the voxels as stored


def _marker(x, y, z) -> np.ndarray:
    vol = np.zeros(SHAPE)
    vol[x, y, z] = 1
    return vol


def _where(panel: np.ndarray) -> tuple[int, int]:
    r, c = np.argwhere(panel)[0]
    return int(r), int(c)


def test_axial_left_on_left_anterior_up():
    panel = sl.oriented(_marker(2, 27, 10), EYE, 2, 10)
    assert panel.shape == (30, 20)
    row, col = _where(panel)
    assert col < 10 and row < 15  # left voxel -> left half; anterior voxel -> top half


def test_coronal_left_on_left_superior_up():
    panel = sl.oriented(_marker(2, 5, 36), EYE, 1, 5)
    assert panel.shape == (40, 20)
    row, col = _where(panel)
    assert col < 10 and row < 20


def test_sagittal_anterior_right_superior_up():
    panel = sl.oriented(_marker(4, 27, 36), EYE, 0, 4)
    assert panel.shape == (40, 30)
    row, col = _where(panel)
    assert col > 15 and row < 20


def test_trailing_channels_kept():
    rgb = np.zeros(SHAPE + (3,))
    assert sl.oriented(rgb, EYE, 2, 3).shape == (30, 20, 3)


def test_pick_slice_skips_empty_slices_and_uses_the_coordinate():
    mask = np.zeros(SHAPE, bool)
    mask[:, :, 5:35] = True
    mask[:, :, 20] = False  # the slice nearest the target is empty: never chosen
    z_coord = np.broadcast_to(
        np.arange(40, dtype=float) - 20, SHAPE
    )  # z index 20 is coordinate 0
    assert sl.pick_slice(2, 0.0, z_coord, mask) in (19, 21)
    assert sl.pick_slice(2, 100.0, z_coord, mask) == 34


def test_pick_slice_raises_when_nothing_qualifies():
    with pytest.raises(ValueError):
        sl.pick_slice(2, 0.0, np.zeros(SHAPE), np.zeros(SHAPE, bool))


@pytest.mark.parametrize("axis", [0, 1, 2])
def test_a_head_filling_its_grid_is_whole_and_framed_in_every_orientation(axis):
    # Nonzero to the grid's faces: the bounding box is the whole volume, as for a head at the edge.
    head = np.ones(SHAPE)
    i = SHAPE[axis] // 2
    out, (h, w) = sl.mosaic([sl.oriented(head, EYE, axis, i)], cols=1)
    face = [s for a, s in enumerate(SHAPE) if a != axis]  # the slice's two extents
    m = sl.MARGIN
    assert m > 0 and out.shape == (h, w)
    assert out.sum() == np.prod(face)  # every voxel of the slice is drawn
    inner = out[m : h - m, m : w - m]
    assert sorted(inner.shape) == sorted(face) and inner.all()
    ring = out.copy()
    ring[m : h - m, m : w - m] = 0
    assert not ring.any()  # a black margin on all four sides


def test_mosaic_centres_tiles():
    tiles = [np.ones((4, 6)), np.ones((2, 2))]
    out, tile = sl.mosaic(tiles, cols=2, gap=1, margin=0)
    assert tile == (4, 6) and out.shape == (4, 13)
    assert out[1:3, 9:11].all() and not out[0, 7:13].any()


# ── drawn to scale ───────────────────────────────────────────────────────

# World box of the grid (mm), asymmetric; every extent is a multiple of 12 mm, so a whole number
# of voxels of every size tested.
EDGE_LO = np.array([-84.0, -102.0, -60.0])
EDGE_HI = np.array([84.0, 90.0, 84.0])
CENTRE = np.array([40.0, 10.0, 5.0])  # subject right, a little anterior and superior
RADIUS = 15.0


def _sphere(zooms):
    """A RAS grid with voxel sizes *zooms* over the world box, the sphere marked, and its affine."""
    zooms = np.asarray(zooms, float)
    shape = np.round((EDGE_HI - EDGE_LO) / zooms).astype(int)
    centres = [EDGE_LO[a] + (np.arange(shape[a]) + 0.5) * zooms[a] for a in range(3)]
    d2 = sum(
        ((c - CENTRE[a]) ** 2).reshape([-1 if b == a else 1 for b in range(3)])
        for a, c in enumerate(centres)
    )
    affine = np.diag([*zooms, 1.0])
    affine[:3, 3] = EDGE_LO + zooms / 2  # voxel (0, 0, 0)'s centre
    return d2 <= RADIUS**2, affine


def _box(panel):
    rows, cols = np.nonzero(
        np.asarray(panel) > 0.5
    )  # a resampled mask is float: its edge is 0.5
    return rows.min(), rows.max(), cols.min(), cols.max()


#: (rows from, columns from) per plane: the world axis that runs down the rows (top = its high
#: end) and the one that runs along the columns (left = its low end), by the stated convention.
PLANES = {2: (1, 0), 1: (2, 0), 0: (2, 1)}


@pytest.mark.parametrize("zooms", [(2, 1, 1), (1, 1, 3), (0.8, 0.5, 0.5)])
@pytest.mark.parametrize("axis", [2, 1, 0])
def test_a_sphere_is_round_and_where_its_world_position_says(zooms, axis):
    mask, affine = _sphere(zooms)
    i = int(
        (CENTRE[axis] - EDGE_LO[axis]) // zooms[axis]
    )  # the slice holding the centre
    panel = sl.oriented(mask, affine, axis, i)
    step = min(zooms)
    row_ax, col_ax = PLANES[axis]
    assert panel.shape[:2] == (
        round((EDGE_HI[row_ax] - EDGE_LO[row_ax]) / step),
        round((EDGE_HI[col_ax] - EDGE_LO[col_ax]) / step),
    )
    r0, r1, c0, c1 = _box(panel)
    # One coarse voxel quantises the sphere's edge on either side.
    tol = max(zooms[row_ax], zooms[col_ax]) / step + 1
    assert abs((r1 - r0) - (c1 - c0)) <= tol, (r1 - r0, c1 - c0)
    assert abs((c1 - c0 + 1) * step - 2 * RADIUS) <= tol * step
    row = (EDGE_HI[row_ax] - CENTRE[row_ax]) / step - 0.5
    col = (CENTRE[col_ax] - EDGE_LO[col_ax]) / step - 0.5
    assert abs((r0 + r1) / 2 - row) <= tol and abs((c0 + c1) / 2 - col) <= tol
    if axis != 0:  # neurological: subject right (x = +40) on image right
        assert (c0 + c1) / 2 > panel.shape[1] / 2


def test_every_panel_of_a_grid_shares_one_scale_and_rgb_keeps_its_channels():
    mask, affine = _sphere((1, 1, 3))
    rgb = np.repeat(mask[..., None], 3, axis=-1).astype(np.float32)
    panels = [sl.oriented(rgb, affine, a, 10) for a in (2, 1, 0)]
    # 168 x 192 x 144 mm at 1 mm per pixel, whatever the slice thickness
    assert [p.shape for p in panels] == [(192, 168, 3), (144, 168, 3), (144, 192, 3)]
