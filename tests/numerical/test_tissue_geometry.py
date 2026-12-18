"""Tissue analysis measures anatomy, not storage order, with real nibabel and scipy (2026-12-17).

The head is authored in world space, so every expected value comes from its geometry and
not from ``tit.pre.tissue_analyzer``: concentric spheres around the head centre give a
brain (labels 3 left / 42 right, brainstem 16) of radius 30 mm, then shells of CSF (label 24)
4 mm thick, bone (515) 6 mm thick and skin (511) 3 mm thick, plus a bone "vertebra" below
the head so superior and inferior are not mirror images. The analysis box (brain
bounding box plus each tissue's padding) never cuts these shells, so the only voxels the
filter may drop are those inferior to ``brain centre - padding``: a count taken here straight
from the world z coordinate.

Each test runs ``run_tissue_analysis`` on a temporary project and reads what it wrote --
``tissue_analysis.json`` with the standard library, ``tissue_thickness.nii.gz`` with nibabel
-- so the record's content and units, and the map's grid, are checked as a reader sees them.
Dataset 000's sub-ernie T1 and ``final_tissues.nii.gz`` are stored ('P', 'S', 'R'), so the
same head is also saved in that order (and flipped to ('L', 'P', 'I')) with the matching
affine; the results must not change, and the map must come back on the stored grid.
``tests/test_pre_tissue.py`` covers the pure helpers with the heavy libraries mocked.

Host (real numpy/scipy/nibabel; matplotlib absent, so the figure is not drawn here)::

    .venv/bin/python -m pytest tests/numerical/test_tissue_geometry.py -q -p no:cacheprovider

The figure, and the check that no number moved since the analyzer before this rewrite, are in
``test_tissue_figure.py`` (real matplotlib, so the image).
"""

from __future__ import annotations

import csv
import io
import json
import logging
from pathlib import Path

import numpy as np
import pytest

pytestmark = pytest.mark.host_numerical

#: Radii of the authored head, mm (brain < 30 <= CSF < 34 <= bone < 40 <= skin < 43).
BRAIN_R, CSF_R, BONE_R, SKIN_R = 30.0, 34.0, 40.0, 43.0
THICKNESS_MM = {"csf": CSF_R - BRAIN_R, "bone": BONE_R - CSF_R, "skin": SKIN_R - BONE_R}
LABEL = {"csf": 24, "bone": 515, "skin": 511}
#: TISSUE_CONFIGS padding (voxels) per tissue, the documented filter parameter.
PADDING = {"csf": 40, "bone": 30, "skin": 35}
SID = "head"


@pytest.fixture(scope="module")
def ta():
    """``tit.pre.tissue_analyzer`` bound to the real nibabel and scipy for this module.

    The module imports both at load time, and the host suite loads it with the mocks;
    the numerical conftest swaps the real packages into ``sys.modules`` but reloads only
    ``tit.stats``. Rebinding the two names (and putting them back) leaves the module as
    the rest of the session expects it.
    """
    import nibabel
    from scipy import ndimage

    import tit.pre.tissue_analyzer as module

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(module, "nib", nibabel)
        mp.setattr(module, "ndimage", ndimage)
        yield module


def _head(shape, zooms, centre_index):
    """Label volume of the authored head on a RAS grid; returns (labels, affine, world)."""
    zooms = np.asarray(zooms, dtype=float)
    affine = np.diag([*zooms, 1.0])
    affine[:3, 3] = -np.asarray(centre_index, dtype=float) * zooms
    world = np.moveaxis(np.indices(shape).astype(float), 0, -1) * zooms + affine[:3, 3]
    r = np.linalg.norm(world, axis=-1)
    labels = np.zeros(shape, dtype=np.int16)
    brain = r < BRAIN_R
    labels[brain & (world[..., 0] < 0)] = 3
    labels[brain & (world[..., 0] >= 0)] = 42
    stem = (
        brain
        & (np.hypot(world[..., 0], world[..., 1]) < 5)
        & (world[..., 2] > -28)
        & (world[..., 2] < -15)
    )
    labels[stem] = 16
    labels[(r >= BRAIN_R) & (r < CSF_R)] = LABEL["csf"]
    labels[(r >= CSF_R) & (r < BONE_R)] = LABEL["bone"]
    labels[(r >= BONE_R) & (r < SKIN_R)] = LABEL["skin"]
    # A vertebra below the head, apart from the skull: superior and inferior differ, so a
    # cut on the wrong end of the axis is not hidden by the head's symmetry.
    vertebra = (
        (np.hypot(world[..., 0], world[..., 1]) < 8)
        & (world[..., 2] > -61)
        & (world[..., 2] < -46)
    )
    labels[vertebra] = LABEL["bone"]
    return labels, affine, world


def _save(path, labels, affine, axcodes=None):
    """Save *labels* (RAS) as NIfTI, reordered to *axcodes* with the matching affine."""
    import nibabel as nib
    from nibabel.orientations import (
        apply_orientation,
        axcodes2ornt,
        inv_ornt_aff,
        ornt_transform,
    )

    if axcodes is not None:
        transform = ornt_transform(axcodes2ornt("RAS"), axcodes2ornt(axcodes))
        affine = affine @ inv_ornt_aff(transform, labels.shape)
        labels = apply_orientation(labels, transform)
    path.parent.mkdir(parents=True, exist_ok=True)
    img = nib.Nifti1Image(np.ascontiguousarray(labels), affine)
    nib.save(img, str(path))
    return nib.load(str(path))


def _labels_path(project: Path) -> Path:
    return (
        project
        / "derivatives/SimNIBS"
        / f"sub-{SID}"
        / f"m2m_{SID}"
        / "segmentation"
        / "labeling.nii.gz"
    )


def _project(root: Path, labels, affine, axcodes=None) -> Path:
    """A project holding *labels* as the subject's charm label volume."""
    _save(_labels_path(root), labels, affine, axcodes)
    return root


def _out(project: Path) -> Path:
    return project / "derivatives/ti-toolbox/tissue_analysis" / f"sub-{SID}"


def _run(ta, project: Path, monkeypatch, tissues=("bone", "csf", "skin")) -> dict:
    """Run the analysis without drawing (no matplotlib on the host) and return the record
    read back from disk."""
    monkeypatch.setattr(ta, "_draw_figure", lambda *a, **k: None)
    ta.run_tissue_analysis(
        str(project), SID, tissues=tissues, logger=logging.getLogger("tissue-test")
    )
    text = (_out(project) / "tissue_analysis.json").read_text(encoding="utf-8")
    return json.loads(text)


def _tissue(record: dict, key: str) -> dict:
    (entry,) = [t for t in record["tissues"] if t["tissue"] == key]
    return entry


def _map(project: Path):
    import nibabel as nib

    return nib.load(str(_out(project) / "tissue_thickness.nii.gz"))


# 1 mm isotropic; the head centre (50, 55, 62) leaves every shell inside the grid.
SHAPE, ZOOMS, CENTRE = (100, 110, 120), (1.0, 1.0, 1.0), (50, 55, 62)


@pytest.fixture(scope="module")
def head():
    return _head(SHAPE, ZOOMS, CENTRE)


def _expected_kept(head, tissue):
    """Tissue voxels not inferior to (brain centre - padding), from world z alone."""
    labels, _, world = head
    # The brain spans world z -29..29 (voxel centres), so its centre is world z 0.
    cutoff = 0.0 - PADDING[tissue] * ZOOMS[2]
    return int(np.sum((labels == LABEL[tissue]) & (world[..., 2] >= cutoff)))


@pytest.fixture(scope="module")
def ras_run(ta, head, tmp_path_factory):
    """One analysis of the RAS head, shared by the tests that only read its outputs."""
    labels, affine, _ = head
    project = _project(tmp_path_factory.mktemp("ras"), labels, affine)
    with pytest.MonkeyPatch.context() as mp:
        return project, _run(ta, project, mp)


@pytest.mark.parametrize("tissue", ["csf", "bone", "skin"])
def test_ras_head_volume_and_thickness_follow_the_geometry(head, ras_run, tissue):
    labels, _, _ = head
    _, record = ras_run
    res = _tissue(record, tissue)

    total = int(np.sum(labels == LABEL[tissue]))
    kept = _expected_kept(head, tissue)
    # CSF reaches 34 mm below the brain centre, inside its 40 mm padding: nothing to cut.
    assert 0 < kept < total if tissue != "csf" else kept == total
    assert (res["voxels_total"], res["voxels_kept"]) == (total, kept)
    assert res["volume_cm3"] == pytest.approx(kept * 1.0 / 1000)
    # The lowest analysed slice is padding voxels below the brain's centre (world z 0).
    assert res["inferior_limit_z_mm"] == pytest.approx(-PADDING[tissue] * ZOOMS[2])

    # A shell of thickness T measured with 1 mm voxels: every statistic within one voxel.
    t = THICKNESS_MM[tissue]
    th = res["thickness_mm"]
    assert t - 1.0 <= th["min"] <= th["p5"] <= th["q1"] <= th["median"]
    assert th["median"] <= th["q3"] <= th["p95"] <= th["max"] <= t + 1.0
    assert th["mean"] == pytest.approx(t, abs=0.75)
    assert th["sd"] < 0.5
    hist = res["histogram"]
    assert sum(hist["counts"]) + hist["beyond"] == th["n"] > 0


def test_record_states_its_units_method_and_files(ras_run):
    project, record = ras_run

    assert record["format_version"] == 1
    assert record["units"]["volume_cm3"] == "cm^3"
    assert record["units"]["thickness_mm"] == "mm"
    assert record["units"]["histogram.counts"] == "medial voxels"
    assert record["units"]["histogram.beyond"] == "medial voxels above the last edge"
    assert record["voxel_size_mm"] == [1.0, 1.0, 1.0]
    assert record["method"]["brain_labels"] == [3, 42, 16]
    assert "Hildebrand" in record["method"]["reference"]
    assert Path(record["input"]).name == "labeling.nii.gz"
    assert [t["tissue"] for t in record["tissues"]] == ["bone", "csf", "skin"]
    assert record["files"]["thickness_map"] == "tissue_thickness.nii.gz"
    assert record["files"]["table"] == "tissue_analysis.csv"

    def refuse(constant):
        raise AssertionError(f"non-finite {constant} in the record")

    # The record is plain JSON: no NaN or Infinity a strict reader would refuse.
    json.loads(
        (_out(project) / "tissue_analysis.json").read_text(encoding="utf-8"),
        parse_constant=refuse,
    )


def test_labels_are_counted_over_the_whole_volume_and_named_from_the_lut(
    ta, head, tmp_path, monkeypatch
):
    labels, affine, _ = head
    project = _project(tmp_path, labels, affine)
    # charm's LUT separates columns with tabs and spaces alike.
    (_labels_path(project).parent / "labeling_LUT.txt").write_text(
        "# No.\tLabel Name:\t\t\tR G B A\n515\t  Bone-Cortical  \t 255 255 255 255\n"
        "516\t  Bone-Cancellous    200 200 200 255\nnot-a-label\tx\n",
        encoding="utf-8",
    )

    bone = _tissue(_run(ta, project, monkeypatch, tissues=("bone",)), "bone")

    assert bone["labels"] == [
        {"label": 515, "name": "Bone-Cortical", "voxels": int(np.sum(labels == 515))},
        {"label": 516, "name": "Bone-Cancellous", "voxels": 0},
    ]


def test_thickness_map_is_on_the_label_grid_and_fills_the_analysed_tissue(
    head, ras_run
):
    """Every analysed voxel carries its shell's thickness (within a voxel); nothing else does."""
    labels, affine, world = head
    project, record = ras_run
    img = _map(project)
    data = np.asarray(img.dataobj)

    assert img.shape == labels.shape
    np.testing.assert_allclose(img.affine, affine)
    assert img.header.get_xyzt_units()[0] == "mm"
    analysed = np.zeros(labels.shape, dtype=bool)
    for tissue, t in THICKNESS_MM.items():
        kept = (labels == LABEL[tissue]) & (world[..., 2] >= -PADDING[tissue])
        assert np.all((data[kept] >= t - 1) & (data[kept] <= t + 1)), tissue
        analysed |= kept
    assert np.all(data[~analysed] == 0)
    assert int((data > 0).sum()) == sum(t["voxels_kept"] for t in record["tissues"])


@pytest.mark.parametrize("axcodes", [("P", "S", "R"), ("L", "P", "I")])
def test_storage_order_does_not_change_any_result(ta, axcodes, tmp_path, monkeypatch):
    """Anisotropic voxels too: the reordered file carries permuted zooms, and the map comes
    back on the grid it was read from."""
    import nibabel as nib

    zooms = (1.0, 0.8, 1.25)
    centre = (50, 70, 50)  # world origin; 43 mm fits in every direction
    labels, affine, _ = _head((100, 140, 100), zooms, centre)
    ras_project = _project(tmp_path / "ras", labels, affine)
    moved_project = _project(tmp_path / "moved", labels, affine, axcodes)
    moved_labels = nib.load(str(_labels_path(moved_project)))
    assert nib.aff2axcodes(moved_labels.affine) == axcodes

    a = _run(ta, ras_project, monkeypatch)
    b = _run(ta, moved_project, monkeypatch)

    for ta_, tb in zip(a["tissues"], b["tissues"]):
        for key in ("voxels_total", "voxels_kept", "volume_cm3"):
            assert tb[key] == pytest.approx(ta_[key]), (ta_["tissue"], key)
        assert tb["histogram"]["counts"] == ta_["histogram"]["counts"]
        for stat, value in ta_["thickness_mm"].items():
            assert tb["thickness_mm"][stat] == pytest.approx(value, abs=1e-9), stat
        assert tb["inferior_limit_z_mm"] == pytest.approx(ta_["inferior_limit_z_mm"])
    bone = _tissue(a, "bone")  # 30 x 1.25 mm padding < 40 mm: the inferior cut is real
    assert bone["voxels_kept"] < bone["voxels_total"]

    moved_map = _map(moved_project)
    assert moved_map.shape == moved_labels.shape
    np.testing.assert_allclose(moved_map.affine, moved_labels.affine)
    np.testing.assert_array_equal(
        np.asarray(nib.as_closest_canonical(moved_map).dataobj),
        np.asarray(_map(ras_project).dataobj),
    )


@pytest.mark.parametrize("axcodes", [None, ("P", "S", "R")])
def test_thickness_is_in_millimetres_across_anisotropic_voxels(
    ta, axcodes, tmp_path, monkeypatch
):
    """A flat bone plate 6 mm thick across 0.5 mm voxels (12 of them) reads 6 mm.

    The plate fills the grid in y and z and the brain sits against it, so nothing is cut
    and every medial voxel is one of the two central layers, 3 mm from either face.
    """
    labels = np.zeros((60, 40, 40), dtype=np.int16)
    labels[:20] = 3
    labels[20:32] = LABEL["bone"]
    project = _project(tmp_path, labels, np.diag([0.5, 1.0, 1.0, 1.0]), axcodes)

    res = _tissue(_run(ta, project, monkeypatch, tissues=("bone",)), "bone")

    assert (res["voxels_total"], res["voxels_kept"]) == (12 * 40 * 40, 12 * 40 * 40)
    assert res["volume_cm3"] == pytest.approx(12 * 40 * 40 * 0.5 / 1000)
    for stat in ("mean", "median", "min", "max", "q1", "q3"):
        assert res["thickness_mm"][stat] == pytest.approx(6.0), stat
    assert res["thickness_mm"]["sd"] == pytest.approx(0.0, abs=1e-12)


def test_brain_centre_closer_to_the_bottom_than_the_padding_removes_nothing(
    ta, tmp_path, monkeypatch
):
    """Brain centre at z index 20, CSF padding 40: the limit is clamped to the first slice."""
    shape, centre = (60, 60, 80), (30, 30, 20)
    affine = np.eye(4)
    affine[:3, 3] = -np.asarray(centre, dtype=float)
    world = np.moveaxis(np.indices(shape).astype(float), 0, -1) + affine[:3, 3]
    r = np.linalg.norm(world, axis=-1)
    labels = np.zeros(shape, dtype=np.int16)
    labels[r < 10] = 3  # brain z index 11..29, centre 20
    labels[(r >= 10) & (r < 14)] = LABEL["csf"]
    labels[(world[..., 2] > 25) & (r >= 30) & (r < 34)] = LABEL["csf"]  # high up
    project = _project(tmp_path, labels, affine)

    res = _tissue(_run(ta, project, monkeypatch, tissues=("csf",)), "csf")

    # Box: z from max(0, 11-40) to 29+40 = 69 > every CSF voxel (<= 53); lateral +-40
    # covers the grid. Nothing is inferior to 20 - 40 < 0, so every CSF voxel is kept.
    total = int(np.sum(labels == LABEL["csf"]))
    assert (res["voxels_total"], res["voxels_kept"]) == (total, total)
    assert res["inferior_limit_z_mm"] == pytest.approx(-20.0)  # slice 0's world z


def test_float32_voxel_sizes_are_recorded_as_plain_numbers(
    ta, head, tmp_path, monkeypatch
):
    """float32 zooms (0.8, 1.0, 1.0), as in Dataset 000 sub-101: 0.8 in the record, and the
    volume from the voxels actually kept."""
    import nibabel as nib

    labels, affine, _ = head
    affine = affine.copy()
    affine[0, 0] = 0.8
    project = _project(tmp_path, labels, affine)
    assert (
        nib.load(str(_labels_path(project))).header.get_zooms()[0].dtype == np.float32
    )

    record = _run(ta, project, monkeypatch, tissues=("bone",))
    bone = _tissue(record, "bone")

    assert record["voxel_size_mm"] == [0.8, 1.0, 1.0]
    assert {r["voxel_size_mm"] for r in _table(project)} == {"0.8x1x1"}
    assert bone["volume_cm3"] == pytest.approx(bone["voxels_kept"] * 0.8 / 1000)


def test_a_missing_tissue_is_recorded_without_thickness(ta, tmp_path, monkeypatch):
    """No skin in the labels: zero voxels, no thickness, no histogram; the others still run."""
    labels, affine, _ = _head(SHAPE, ZOOMS, CENTRE)
    labels[labels == LABEL["skin"]] = 0
    project = _project(tmp_path, labels, affine)

    record = _run(ta, project, monkeypatch)
    skin = _tissue(record, "skin")

    assert (skin["voxels_total"], skin["voxels_kept"], skin["volume_cm3"]) == (0, 0, 0)
    assert skin["thickness_mm"] is None and skin["histogram"] is None
    assert _tissue(record, "bone")["thickness_mm"]["n"] > 0
    (row,) = [r for r in _table(project) if r["tissue"] == "skin"]
    assert (row["voxels_kept"], row["volume_cm3"]) == ("0", "0.0")
    assert all(row[c] == "" for c in TABLE_COLUMNS if c.startswith("thickness_"))


def test_one_load_one_line_per_tissue_and_old_layout_left_in_place(
    ta, head, tmp_path, monkeypatch, caplog
):
    labels, affine, _ = head
    project = _project(tmp_path, labels, affine)
    old = _out(project) / "bone_analysis" / "bone_analysis.txt"
    old.parent.mkdir(parents=True)
    old.write_text("BONE ANALYSIS SUMMARY\n", encoding="utf-8")

    with caplog.at_level(logging.INFO, logger="tissue-test"):
        _run(ta, project, monkeypatch)

    messages = [r.getMessage() for r in caplog.records]
    assert sum(m.startswith("Loading labels") for m in messages) == 1
    for name in ("Bone", "CSF", "Skin"):
        (line,) = [m for m in messages if m.startswith(f"{name}: ")]
        assert "cm³" in line and "median" in line and "IQR" in line, line
    assert any(m.startswith("Tissue analysis finished in") for m in messages)
    assert old.read_text(encoding="utf-8") == "BONE ANALYSIS SUMMARY\n"


def _bone_shell(shape, centre):
    """Bone shell (CSF_R <= r < BONE_R mm) on a 1 mm grid around voxel *centre*: no vertebra."""
    world = np.moveaxis(np.indices(shape).astype(float), 0, -1) - np.asarray(centre)
    r = np.linalg.norm(world, axis=-1)
    return ((r >= CSF_R) & (r < BONE_R)).astype(np.uint8)


def test_views_cut_through_the_tissue_centre_of_mass(ta):
    """The only case that catches cutting at the volume's middle: the shell sits off it.

    The shell is symmetric about its centre voxel, so its centre of mass is that voxel. The
    volume's middle, ``shape // 2`` = (50, 55, 60), misses it on every axis.
    """
    centre = (42, 63, 71)
    mask = _bone_shell(SHAPE, centre)
    assert [s // 2 for s in SHAPE] != list(centre)

    cut = ta._centre_slices(mask)

    assert cut == list(centre)
    for axis, index in enumerate(cut):
        extent = np.nonzero(mask.any(axis=tuple(a for a in range(3) if a != axis)))[0]
        assert extent.min() <= index <= extent.max(), axis
        assert np.take(mask, index, axis=axis).any(), axis


def _distances(sampling, radius=7):
    """Twice the Euclidean distance transform (scipy) inside a ball with a slab beside it.

    A radius of 7 voxels keeps a 1 mm grid's distances under 14 mm, a skull's range.
    """
    from scipy import ndimage

    n = 2 * radius + 16
    grid = np.indices((n, n, n)).astype(float)
    blob = np.linalg.norm(grid - n / 2, axis=0) < radius
    blob[3 : n - 3, 3:8, 3 : n - 3] = True
    d = 2 * ndimage.distance_transform_edt(blob, sampling=sampling)
    return d[blob]


def test_histogram_gives_each_grid_distance_its_own_bar(ta):
    """A 1 mm grid: the distances are ``2*sqrt(k)`` mm, further apart than a bin below 20
    mm, so each one drawn has a 0.1 mm bin of its own; the top 0.5 % is counted apart.
    """
    values = _distances(1.0)
    levels = np.unique(values)
    k = (levels / 2) ** 2
    assert np.allclose(k, np.round(k)), "not the quantised lattice this test is about"
    assert levels.size > 20, "too few distinct distances to check"

    h = ta._histogram(values)
    edges, counts = np.asarray(h["edges_mm"]), np.asarray(h["counts"])

    assert np.allclose(np.diff(edges), 0.1)
    assert edges[0] == pytest.approx(levels[0] - 0.05)
    drawn = levels[levels <= edges[-1]]
    assert np.histogram(drawn, bins=edges)[0].max() == 1, "two distances share a bin"
    assert np.count_nonzero(counts) == drawn.size
    assert counts.sum() + h["beyond"] == values.size
    assert h["beyond"] == np.count_nonzero(values > edges[-1])
    assert h["beyond"] <= 0.005 * values.size
    assert edges[-1] >= np.percentile(values, 99.5) > edges[-2]


def test_histogram_on_an_anisotropic_grid_keeps_equal_bins(ta):
    """Many distinct distances: neighbours share bins of one width, and none is lost."""
    values = _distances((0.8, 1.0, 1.25), radius=13)
    assert np.unique(values).size > ta.MAX_HISTOGRAM_BINS

    h = ta._histogram(values)

    widths = np.diff(h["edges_mm"])
    assert np.allclose(widths, widths[0]) and widths[0] >= 0.1
    assert len(h["counts"]) <= ta.MAX_HISTOGRAM_BINS
    assert sum(h["counts"]) + h["beyond"] == values.size
    assert h["beyond"] <= 0.005 * values.size


# ── tissue_analysis.csv ──────────────────────────────────────────────────────

#: The table's columns, in order, as the wiki documents them.
TABLE_COLUMNS = [
    "subject_id",
    "tissue",
    "labels",
    "voxels_total",
    "voxels_kept",
    "volume_cm3",
    "thickness_mean_mm",
    "thickness_sd_mm",
    "thickness_median_mm",
    "thickness_q1_mm",
    "thickness_q3_mm",
    "thickness_min_mm",
    "thickness_max_mm",
    "thickness_p5_mm",
    "thickness_p95_mm",
    "voxel_size_mm",
    "toolbox_version",
]


def _table(project: Path, sid: str = SID) -> list[dict]:
    path = project / "derivatives/ti-toolbox/tissue_analysis" / f"sub-{sid}"
    with open(path / "tissue_analysis.csv", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == TABLE_COLUMNS
        return list(reader)


def test_the_table_is_the_record_one_row_per_tissue(ras_run):
    project, record = ras_run
    text = (_out(project) / "tissue_analysis.csv").read_text(encoding="utf-8")
    assert not text.startswith("#") and "\r" not in text
    assert text.count("\n") == 1 + len(record["tissues"])

    rows = _table(project)

    assert [r["tissue"] for r in rows] == [t["tissue"] for t in record["tissues"]]
    for row, res in zip(rows, record["tissues"]):
        assert row["subject_id"] == SID
        assert row["labels"] == ";".join(str(lab["label"]) for lab in res["labels"])
        assert int(row["voxels_total"]) == res["voxels_total"]
        assert int(row["voxels_kept"]) == res["voxels_kept"]
        assert float(row["volume_cm3"]) == res["volume_cm3"]
        for stat in ("mean", "sd", "median", "q1", "q3", "min", "max", "p5", "p95"):
            assert float(row[f"thickness_{stat}_mm"]) == res["thickness_mm"][stat], stat
        assert row["voxel_size_mm"] == "1x1x1"
        assert row["toolbox_version"] == record["toolbox_version"]


def test_two_subjects_tables_concatenate_under_one_header(
    ta, head, tmp_path, monkeypatch
):
    labels, affine, _ = head
    project = _project(tmp_path, labels, affine)
    other = project / "derivatives/SimNIBS/sub-other/m2m_other/segmentation"
    _save(other / "labeling.nii.gz", labels, affine)
    _run(ta, project, monkeypatch)
    ta.run_tissue_analysis(str(project), "other", logger=logging.getLogger("t"))

    first, second = (
        (
            project
            / "derivatives/ti-toolbox/tissue_analysis"
            / f"sub-{sid}"
            / "tissue_analysis.csv"
        )
        .read_text(encoding="utf-8")
        .splitlines(keepends=True)
        for sid in (SID, "other")
    )
    assert first[0] == second[0]
    rows = list(csv.DictReader(io.StringIO("".join(first + second[1:]))))

    assert [(r["subject_id"], r["tissue"]) for r in rows] == [
        (sid, t) for sid in (SID, "other") for t in ("bone", "csf", "skin")
    ]
    assert [r["volume_cm3"] for r in rows[:3]] == [r["volume_cm3"] for r in rows[3:]]


def test_the_table_is_written_before_the_record(ta, head, tmp_path, monkeypatch):
    """The record still marks a finished run: when it lands, the table is already there."""
    labels, affine, _ = head
    project = _project(tmp_path, labels, affine)
    seen, replace = [], ta.os.replace

    def spy(src, dst):
        seen.append((Path(dst).name, (_out(project) / "tissue_analysis.csv").is_file()))
        return replace(src, dst)

    monkeypatch.setattr(ta.os, "replace", spy)
    _run(ta, project, monkeypatch)

    assert seen == [("tissue_analysis.json", True)]
