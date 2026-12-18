"""tit.pre.tissue_analyzer's pure helpers and its refusals, on the host (scipy/nibabel mocked).

What this pins (2026-12-17): the parts of the analysis that need only numpy -- the analysis
box and inferior limit, the thickness statistics, the LUT reader -- and what
``run_tissue_analysis`` does before it reads any voxel (no label volume: an error; no known
tissue: nothing written). Expected values are worked out by hand in each test from the
definitions in the module docstrings (bounding box plus padding, upper bound exclusive as in
every release; numpy's default linear percentiles; population SD).

The analysis on real label volumes -- volumes, thickness of shells of known width, the
record's units, the thickness map's grid, storage-order invariance -- is in
``tests/numerical/test_tissue_geometry.py`` (real scipy and nibabel); the figure and the
numbers against the analyzer before the 2026-12 rewrite in ``tests/numerical/test_tissue_figure.py``.

Reproduce: ``.venv/bin/python -m pytest tests/test_pre_tissue.py -q``.
"""

from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from tit.pre import tissue_analyzer as ta
from tit.pre.utils import PreprocessError

MODULE = "tit.pre.tissue_analyzer"


# ── the analysis box ─────────────────────────────────────────────────────────────────────


def test_box_is_the_brain_bounding_box_grown_by_the_padding_from_the_limit_up():
    brain = np.zeros((100, 100, 100), dtype=bool)
    brain[10:20, 30:41, 50:61] = True  # indices 10..19, 30..40, 50..60

    box, limit = ta._analysis_box(brain, 5)

    # lo = min - 5 (clamped at 0); hi = max + 5, used as an exclusive slice end.
    # limit = (50 + 60) // 2 - 5 = 50, above lo_z = 45, so the box starts there.
    assert box == (slice(5, 24), slice(25, 45), slice(50, 65))
    assert limit == 50


def test_box_is_clamped_to_the_grid_and_the_limit_to_the_first_slice():
    brain = np.zeros((40, 40, 40), dtype=bool)
    brain[2:38, 1:39, 3:10] = True  # z 3..9, centre 6

    box, limit = ta._analysis_box(brain, 30)

    # 2-30, 1-30 and 3-30 clamp to 0; 37+30 and 38+30 clamp to 40; 9+30 = 39;
    # 6 - 30 < 0, so the limit is slice 0 (a negative start would cut from the top).
    assert box == (slice(0, 40), slice(0, 40), slice(0, 39))
    assert limit == 0


def test_without_brain_labels_everything_counts():
    box, limit = ta._analysis_box(np.zeros((5, 6, 7), dtype=bool), 30)

    assert box == (slice(None),) * 3
    assert limit is None


# ── statistics, histogram, views ─────────────────────────────────────────────────────────


def test_thickness_statistics_of_five_known_values():
    stats = ta._thickness_stats(np.array([2.0, 2.0, 2.0, 4.0, 6.0]))

    # mean 16/5; population SD sqrt((3 * 1.2^2 + 0.8^2 + 2.8^2) / 5) = sqrt(2.56) = 1.6.
    # Linear percentiles over sorted [2, 2, 2, 4, 6] at rank p/100 * 4:
    # p5 -> 0.2 (2), q1 -> 1 (2), median -> 2 (2), q3 -> 3 (4), p95 -> 3.8 (4 + 0.8 * 2).
    assert stats == pytest.approx(
        {
            "n": 5,
            "mean": 3.2,
            "sd": 1.6,
            "median": 2.0,
            "q1": 2.0,
            "q3": 4.0,
            "min": 2.0,
            "max": 6.0,
            "p5": 2.0,
            "p95": 5.6,
        }
    )
    assert all(type(v) in (int, float) for v in stats.values()), "plain JSON numbers"


def test_a_single_thickness_value_gets_one_bin_around_it():
    assert ta._histogram_edges(np.array([3.0, 3.0])).tolist() == [2.5, 3.5]


def test_histogram_edges_fall_halfway_between_distinct_values():
    edges = ta._histogram_edges(np.array([2.0, 2.0, 3.0, 5.0]))

    # Midpoints 2.5 and 4.0; the outer edges mirror them about the end values.
    assert edges.tolist() == [1.5, 2.5, 4.0, 6.0]


def test_views_cut_through_the_centre_of_mass():
    mask = np.zeros((9, 9, 9), dtype=bool)
    mask[1, 2, 3] = mask[5, 6, 7] = True

    assert ta._centre_slices(mask) == [3, 4, 5]


# ── label names ──────────────────────────────────────────────────────────────────────────


def test_label_names_read_charm_lut_columns_however_they_are_separated(tmp_path):
    lut = tmp_path / "labeling_LUT.txt"
    lut.write_text(
        "# No.\tLabel Name:\t\t\tR    G    B    A\n"
        "515\tBone-Cortical\t\t\t255  255  255  255\n"
        "516   Bone-Cancellous   200 200 200 255\n"
        "\n"
        "x\tnot-a-number\n"
        "511\tScalp:\n",
        encoding="utf-8",
    )

    assert ta._label_names(lut) == {
        515: "Bone-Cortical",
        516: "Bone-Cancellous",
        511: "Scalp",
    }


def test_a_missing_lut_gives_no_names(tmp_path):
    assert ta._label_names(tmp_path / "absent.txt") == {}


# ── run_tissue_analysis before any voxel is read ─────────────────────────────────────────


def _pm(tmp_path, *, labels=True):
    pm = MagicMock()
    label_path = tmp_path / "labeling.nii.gz"
    if labels:
        label_path.touch()
    pm.tissue_labeling.return_value = str(label_path)
    pm.tissue_analysis_output.return_value = str(tmp_path / "out")
    pm.ensure.side_effect = lambda p: p
    return pm


def test_missing_label_volume_is_an_error(tmp_path):
    with patch(f"{MODULE}.get_path_manager", return_value=_pm(tmp_path, labels=False)):
        with pytest.raises(PreprocessError, match="labeling.nii.gz not found"):
            ta.run_tissue_analysis("/proj", "001", logger=MagicMock())


def test_only_unknown_tissues_writes_nothing(tmp_path):
    logger = MagicMock()
    with (
        patch(f"{MODULE}.get_path_manager", return_value=_pm(tmp_path)),
        patch(f"{MODULE}.nib") as nib,
    ):
        result = ta.run_tissue_analysis(
            "/proj", "001", tissues=["cartilage"], logger=logger
        )

    assert result == {}
    logger.warning.assert_called_once()
    assert "cartilage" in logger.warning.call_args.args[0]
    nib.load.assert_not_called()
    assert not (tmp_path / "out").exists()


def test_the_default_tissues_are_the_three_configured_ones():
    assert ta.DEFAULT_TISSUES == ("bone", "csf", "skin")
    assert set(ta.DEFAULT_TISSUES) == set(ta.TISSUE_CONFIGS)
    # charm's labels: bone cortical/cancellous, scalp; FreeSurfer's cerebral cortex
    # left/right and brainstem are the brain the analysis box is grown from.
    assert ta.TISSUE_CONFIGS["bone"]["labels"] == (515, 516)
    assert ta.TISSUE_CONFIGS["skin"]["labels"] == (511,)
    assert ta.BRAIN_LABELS == (3, 42, 16)
