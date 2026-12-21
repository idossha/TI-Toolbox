"""ROI framing of a mask with thousands of connected components.

What it pins (2026-12-21):

* ``plan_framing`` gives **exactly** the plan the per-component implementation
  gave -- rule, rows, regions, their member points, the island count and the
  region map -- on small and medium masks, labelled and binary, axis-aligned and
  oblique.  The reference is that implementation, kept verbatim below as
  ``_old_plan_framing``; it shares only the helpers the fix did not touch
  (``_region_map``, ``_region``, ``_name_for``, ``_rows_for``).
* A tract-density-like mask -- one large bundle plus thousands of isolated
  specks on a head-sized 1 mm grid -- is framed in seconds.  The per-component
  implementation scanned the whole grid once per component (twice for an
  island) and took 471 s on this one, measured natively on 2026-12-21.  The expected
  numbers are by construction: the bundle is a box of known size, every speck is
  one voxel on an even lattice so no two touch, so the island count is the
  number of specks and the cursor is the box centre.

Real numpy/scipy/nibabel (``host_numerical``): the host suite mocks scipy and
nibabel, and the component labelling is what is under test.

  host:      ``.venv/bin/python -m pytest tests/numerical/test_roi_plate_many_components.py -q -m host_numerical``
  container: ``simnibs_python -m pytest tests/numerical/test_roi_plate_many_components.py -q``

The framing rules themselves (single / union / per-region / sphere geometry)
are in ``test_roi_plate.py``.
"""

from __future__ import annotations

import os
import sys
import time

import numpy as np
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from tit.figures import roi_plate  # noqa: E402

pytestmark = pytest.mark.host_numerical

AFFINE = np.array(
    [[1.0, 0, 0, -50.0], [0, 1.0, 0, -60.0], [0, 0, 1.0, -40.0], [0, 0, 0, 1.0]]
)

# A 0.8 x 0.5 x 0.5 mm grid rotated 20 degrees about z: the matrix product in
# apply_affine is no longer a per-axis scale, so a change in the layout or order
# of the indices would show up in the last bits of the world coordinates.
_C, _S = np.cos(np.radians(20.0)), np.sin(np.radians(20.0))
OBLIQUE = np.array(
    [
        [0.8 * _C, -0.5 * _S, 0, -31.7],
        [0.8 * _S, 0.5 * _C, 0, 12.3],
        [0, 0, 0.5, -7.9],
        [0, 0, 0, 1.0],
    ]
)


def _old_plan_framing(mask, affine, *, names=None, spheres=None, span_limit_mm=None):
    """``plan_framing`` as it was before the one-pass fix (one grid scan per region)."""
    import nibabel as nib

    span_limit_mm = roi_plate.SPAN_LIMIT_MM if span_limit_mm is None else span_limit_mm
    array = np.asarray(mask)
    if array.ndim != 3:
        array = np.squeeze(array)
    values = np.rint(array).astype(np.int64)
    if not values.any():
        return roi_plate.FramingPlan(
            rule="empty", regions=[], reason="the mask has no non-zero voxels"
        )
    region_map, ids, kind = roi_plate._region_map(values)
    half = np.abs(np.asarray(affine)[:3, :3]).sum(axis=0) / 2.0
    regions = []
    for value in ids:
        voxels = np.argwhere(region_map == value)
        if not len(voxels):
            continue
        world = nib.affines.apply_affine(affine, voxels)
        regions.append(
            roi_plate._region(
                f"region {value}", world, half, roi_plate.PALETTE[0], value=value
            )
        )
    regions.sort(key=lambda r: r.voxels, reverse=True)
    islands = 0
    if kind == "components" and len(regions) > 1:
        floor = max(
            roi_plate.MIN_REGION_VOXELS,
            roi_plate.MIN_REGION_FRACTION * regions[0].voxels,
        )
        kept = [r for r in regions if r.voxels >= floor] or regions[:1]
        for region in regions[len(kept) :]:
            region_map[region_map == region.value] = kept[0].value
            islands += region.voxels
        regions = kept
    for index, region in enumerate(regions):
        region.color = roi_plate.PALETTE[index % len(roi_plate.PALETTE)]
        lookup = names if kind == "labels" or not isinstance(names, dict) else None
        region.name = roi_plate._name_for(
            lookup, index, region.value, f"region {region.value}"
        )
    if spheres:
        for centre, radius in spheres:
            centre = [float(v) for v in centre]
            target = min(
                regions,
                key=lambda r: sum((a - b) ** 2 for a, b in zip(r.centroid_ras, centre)),
            )
            target.cursor_ras = centre
            target.bbox_min_ras = [v - float(radius) for v in centre]
            target.bbox_max_ras = [v + float(radius) for v in centre]
    return roi_plate._rows_for(regions, spheres, span_limit_mm, islands, region_map)


def _fragmented(shape, n_specks, seed, bundles=((10, 10, 10), (8, 6, 12))):
    """Boxes of known size plus single-voxel specks scattered at random."""
    rng = np.random.default_rng(seed)
    mask = np.zeros(shape, dtype=np.int16)
    for i, size in enumerate(bundles):
        lo = [2 + i * (s // (len(bundles) + 1)) for s in shape]
        mask[tuple(slice(a, a + b) for a, b in zip(lo, size))] = 1
    specks = rng.integers(0, np.asarray(shape), size=(n_specks, 3))
    sizes = rng.integers(1, 15, n_specks)
    for (i, j, k), n in zip(specks, sizes):
        mask[i, j, k : k + n] = 1
    return mask


def _labelled(shape, seed):
    rng = np.random.default_rng(seed)
    mask = np.zeros(shape, dtype=np.int16)
    for value in (3, 7, 12, 40, 41):
        lo = rng.integers(0, np.asarray(shape) - 8)
        size = rng.integers(2, 8, 3)
        mask[tuple(slice(a, a + b) for a, b in zip(lo, size))] = value
    return mask


CASES = {
    "small binary, two boxes and specks": (_fragmented((40, 40, 40), 30, 1), AFFINE),
    "medium binary, hundreds of components": (
        _fragmented((64, 72, 60), 400, 2),
        AFFINE,
    ),
    "medium binary, oblique grid": (_fragmented((64, 72, 60), 400, 3), OBLIQUE),
    "regions only, no islands": (
        _fragmented((90, 90, 90), 0, 4, bundles=((5, 5, 5),) * 6),
        AFFINE,
    ),
    "labelled atlas": (_labelled((50, 60, 40), 5), OBLIQUE),
    "single voxel": (_fragmented((20, 20, 20), 0, 6, bundles=((1, 1, 1),)), AFFINE),
}


@pytest.mark.parametrize("case", sorted(CASES))
def test_the_plan_is_the_one_the_per_component_scan_gave(case):
    mask, affine = CASES[case]
    old = _old_plan_framing(mask.copy(), affine)
    new = roi_plate.plan_framing(mask.copy(), affine)

    assert new.as_dict() == old.as_dict()
    assert new.island_voxels == old.island_voxels
    assert np.array_equal(new.region_map, old.region_map)
    assert new.region_map.dtype == old.region_map.dtype
    assert len(new.regions) == len(old.regions) > 0
    for a, b in zip(new.regions, old.regions):
        # Exact: the same member points in the same order give the same floats.
        assert a.value == b.value
        assert np.array_equal(a.world, b.world)
        assert a.centroid_ras == b.centroid_ras
        assert a.cursor_ras == b.cursor_ras


def test_the_cases_cover_every_rule_and_folding():
    rules = {roi_plate.plan_framing(m.copy(), a).rule for m, a in CASES.values()}
    assert {"single", "union", "per-region"} <= rules
    assert any(
        roi_plate.plan_framing(m.copy(), a).island_voxels > 0 for m, a in CASES.values()
    )


def test_names_and_spheres_follow_the_same_regions():
    mask, affine = CASES["regions only, no islands"]
    names = [f"bundle {i}" for i in range(6)]
    spheres = [([-45.0, -55.0, -35.0], 4.0)]
    old = _old_plan_framing(mask.copy(), affine, names=names, spheres=spheres)
    new = roi_plate.plan_framing(mask.copy(), affine, names=names, spheres=spheres)
    assert new.as_dict() == old.as_dict()


def test_a_mask_with_thousands_of_components_is_framed_in_seconds():
    from scipy.ndimage import label

    shape = (200, 240, 200)  # a head on a 1 mm grid
    mask = np.zeros(shape, dtype=np.int16)
    mask[80:120, 100:140, 80:120] = 1  # the bundle: 40^3 = 64,000 voxels
    lattice = np.stack(
        np.meshgrid(*(np.arange(0, s, 2) for s in shape), indexing="ij"), -1
    ).reshape(-1, 3)
    outside = ~np.all((lattice >= (78, 98, 78)) & (lattice < (122, 142, 122)), axis=1)
    rng = np.random.default_rng(0)
    specks = rng.choice(lattice[outside], size=6000, replace=False)
    mask[specks[:, 0], specks[:, 1], specks[:, 2]] = 1
    components = label(mask > 0)[1]
    # Isolated by construction: an even lattice, clear of the box.
    assert components == 6001

    start = time.perf_counter()
    plan = roi_plate.plan_framing(mask, AFFINE)
    elapsed = time.perf_counter() - start

    # Measured 2026-12-21: 0.9 s native on an Apple M-series laptop, 3.8 s in the
    # amd64 image under emulation; the per-component scan took 471 s natively.
    # 60 s absorbs a slow CI VM.
    assert elapsed < 60.0, f"{components} components framed in {elapsed:.1f} s"
    assert plan.rule == "single"
    assert plan.regions[0].voxels == 64_000
    assert plan.island_voxels == 6000
    # Voxels 80..119 at origin (-50, -60, -40): centres 30..69 / 40..79 / 40..79.
    assert plan.regions[0].centroid_ras == pytest.approx([49.5, 59.5, 59.5])
    assert int(np.count_nonzero(plan.region_map == plan.regions[0].value)) == 70_000
