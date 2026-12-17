"""Report slice panels are drawn to scale through real reorientation of anisotropic grids.

Pins (2026-12-17): a 24 mm sphere stored in a grid of 0.8 x 0.5 x 0.5, 2 x 1 x 1 or 1 x 1 x 3 mm
voxels -- as RAS, flipped (LPS), permuted (PSR, ernie's storage order) or rotated 10 degrees
(oblique) -- is round in the axial, coronal and sagittal panel that ``canonical`` + ``oriented``
draw, its centre sits where its voxel position says at the smallest voxel size per pixel, and it is
on the image right in axial and coronal panels (it is at subject right; neurological convention).
Before, ``oriented`` drew one pixel per voxel and sub-101's 0.8 x 0.5 x 0.5 mm T1 came out squashed
left-right in axial and coronal panels.

Every expectation comes from where the sphere was placed in world mm and from the grid's voxel
sizes; the grids are built with nibabel's orientation helpers, not with the code under test.
Reproduce: ``pytest tests/numerical/test_slices_anisotropic.py -m host_numerical`` (numpy and
nibabel only). The host-mocked version on RAS grids is tests/test_plotting_slices.py.
"""

import numpy as np
import pytest

pytestmark = pytest.mark.host_numerical

EXTENT = np.array([96.0, 84.0, 72.0])  # world box (mm) about the origin; multiples of 12 mm
CENTRE = np.array([30.0, 6.0, 0.0])  # subject right
RADIUS = 12.0


def _rotation(deg: float) -> np.ndarray:
    """About z then x by *deg*: an oblique grid that is still closest to its unrotated axes."""
    t = np.radians(deg)
    c, s = np.cos(t), np.sin(t)
    rz = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
    rx = np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
    return rz @ rx


def _grid(zooms, codes=("R", "A", "S"), deg=0.0):
    """A sphere stored with voxel sizes *zooms* (of the RAS axes), reordered to *codes*, rotated by
    *deg*; returns (data, affine)."""
    from nibabel.orientations import (
        apply_orientation,
        axcodes2ornt,
        inv_ornt_aff,
        ornt_transform,
    )

    zooms = np.asarray(zooms, float)
    shape = tuple(np.round(EXTENT / zooms).astype(int))
    ras = np.diag([*zooms, 1.0])
    ras[:3, :3] = _rotation(deg) @ ras[:3, :3]
    ras[:3, 3] = -ras[:3, :3] @ ((np.array(shape) - 1) / 2)  # grid centred on the origin
    ijk = np.indices(shape, dtype=float).reshape(3, -1)
    world = (ras[:3, :3] @ ijk).T + ras[:3, 3]
    sphere = (np.linalg.norm(world - CENTRE, axis=1) <= RADIUS).reshape(shape)
    tr = ornt_transform(axcodes2ornt(("R", "A", "S")), axcodes2ornt(codes))
    return apply_orientation(sphere, tr), ras @ inv_ornt_aff(tr, shape)


CASES = [
    pytest.param((0.8, 0.5, 0.5), ("R", "A", "S"), 0.0, id="sub101-RAS"),
    pytest.param((0.8, 0.5, 0.5), ("L", "P", "S"), 0.0, id="sub101-LPS"),
    pytest.param((2.0, 1.0, 1.0), ("P", "S", "R"), 0.0, id="2x1x1-PSR"),
    pytest.param((1.0, 1.0, 3.0), ("L", "P", "S"), 0.0, id="1x1x3-LPS"),
    pytest.param((0.8, 0.5, 0.5), ("R", "A", "S"), 10.0, id="sub101-oblique10"),
    pytest.param((1.0, 1.0, 3.0), ("P", "S", "R"), 10.0, id="1x1x3-PSR-oblique10"),
]


@pytest.mark.parametrize("zooms,codes,deg", CASES)
def test_a_world_sphere_is_round_and_in_place_in_every_plane(zooms, codes, deg):
    import nibabel as nib

    from tit.plotting import slices as sl

    data, affine = _grid(zooms, codes, deg)
    assert nib.aff2axcodes(affine) == codes
    canon, canon_aff = sl.canonical(data, affine)
    vox = np.asarray(nib.affines.voxel_sizes(canon_aff))
    assert np.allclose(vox, zooms)  # canonical undid the reorder: RAS axes, RAS voxel sizes
    centre = np.linalg.solve(canon_aff[:3, :3], CENTRE - canon_aff[:3, 3])  # voxel position
    step = min(zooms)
    for axis, (rv, cu) in {2: (1, 0), 1: (2, 0), 0: (2, 1)}.items():
        panel = sl.oriented(canon, canon_aff, axis, int(round(centre[axis])))
        assert panel.shape[:2] == tuple(
            round(canon.shape[a] * vox[a] / step) for a in (rv, cu)
        )
        rows, cols = np.nonzero(panel > 0.5)
        h, w = rows.max() - rows.min(), cols.max() - cols.min()
        # One coarse voxel quantises the sphere's edge on either side.
        tol = max(vox[rv], vox[cu]) / step + 1
        assert abs(h - w) <= tol, (axis, h, w)
        assert abs((w + 1) * step - 2 * RADIUS) <= tol * step, (axis, w)
        # Rows run from the top (high index) down; voxel centres sit at (index + 0.5) voxels.
        row = (canon.shape[rv] - centre[rv] - 0.5) * vox[rv] / step - 0.5
        col = (centre[cu] + 0.5) * vox[cu] / step - 0.5
        assert abs((rows.min() + rows.max()) / 2 - row) <= tol, axis
        assert abs((cols.min() + cols.max()) / 2 - col) <= tol, axis
        if axis != 0:
            assert (cols.min() + cols.max()) / 2 > panel.shape[1] / 2  # right on the right
