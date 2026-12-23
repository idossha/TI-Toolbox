"""A threshold-focality search whose winner is no better than no field says so everywhere.

SimNIBS's goal is ``-100 * (sqrt(2) - dist)``, ``dist = hypot(FPR, 1 - TPR)`` (``measures.ROC``,
``focal=True``), lower is better. With nothing above either threshold FPR = TPR = 0, so dist = 1.
The scores below are computed from that formula and from hand-picked rates, never from
``tit.opt.flex.objectives``; the real ROC is checked in
``tests/numerical/test_flex_no_field_roc.py``. Winner scores of three real runs (sub-101, left
insula, 2026-12-23) are quoted from their ``flex_meta.json``.

The runs use :class:`tests.test_flex_rerun_same_folder.FakeOpt`: score ``-0.25 x scale``, and a
recorded mean ROI field of ``0.25 x scale`` "V/m".
Run: ``python -m pytest tests/test_flex_no_field_warning.py -q``.
"""

from __future__ import annotations

import json
import logging
import math
import re
from pathlib import Path

import pytest

from tests.test_flex_rerun_same_folder import (  # noqa: F401  (flex_project is a fixture)
    flex_config,
    flex_project,
    reports,
)
from tit.opt.config import FlexConfig


def score(tpr: float, fpr: float) -> float:
    return -100.0 * (math.sqrt(2.0) - math.hypot(fpr, 1.0 - tpr))


NO_FIELD = score(0.0, 0.0)
FLAGGED = NO_FIELD / -0.25  # FakeOpt scales
REAL = score(0.8, 0.2) / -0.25  # about -113


@pytest.mark.parametrize(
    "value, flagged",
    [
        (NO_FIELD, True),
        (score(1.0, 1.0), True),  # everything above both thresholds: same distance
        (score(0.85, 1.0), True),  # the strongest montage of an unreachable pair
        (score(0.004, 0.0), True),  # 0.4 % of the ROI reached
        (score(0.02, 0.0), False),  # 2 % of the ROI reached, nothing outside
        (score(0.5, 0.2), False),
        (-41.42135622696357, True),  # v320_F3_foc_fixed
        (
            -41.42135623730952,
            True,
        ),  # v320_F4_foc_adaptive: one float step below the constant
        (-41.24779750774099, True),  # v320_F5_foc_multi, 80/20
        (-88.07340053581434, False),  # v320_F5_foc_multi, 80/40
    ],
)
def test_the_rule_separates_no_field_from_a_result(value, flagged):
    from tit.opt.flex.objectives import no_better_than_no_field

    assert no_better_than_no_field(value) is flagged


def _meta(folder: Path) -> dict:
    return json.loads((folder / "flex_meta.json").read_text())


def test_an_adaptive_run_says_it_in_log_manifest_summary_and_report(
    flex_project, caplog
):
    from tit.opt.flex.drivers import run_adaptive_focality

    pm, scales = flex_project
    scales[:] = [1.6, FLAGGED]
    folder = Path(pm.flex_search("001")) / "deep"
    with caplog.at_level(logging.WARNING, logger="tit.opt.flex.001"):
        result = run_adaptive_focality(
            flex_config(str(folder), goal="focality", mode="flex_adaptive")
        )

    assert result.success  # the job's outcome does not change
    warning = _meta(folder)["result"]["warning"]
    assert warning == (
        "No montage in this search scored clearly better than no field at all with "
        "thresholds 0.08 / 0.32 V/m. The selected montage has a mean ROI field of "
        "41.421 V/m; the calibration run reached 0.400 V/m. Raise the non-ROI threshold, "
        "lower the ROI threshold, or use Threshold-free focality."
    )
    assert [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING] == [
        warning
    ]
    summary = (folder / "summary.txt").read_text()
    assert summary.startswith(f"WARNING: {warning}\n\nGoal: focality\n")
    (page,) = reports(pm)
    verdict = re.search(
        r'<section class="sec" id="verdict".*?</section>', page.read_text(), re.S
    ).group(0)
    assert warning in verdict and 'class="callout warn"' in verdict


@pytest.mark.parametrize(
    "goal, scale",
    [("focality", REAL), ("focality_tf", FLAGGED / 100), ("mean", 1.0)],
)
def test_other_results_carry_no_warning(flex_project, goal, scale):
    from tit.opt.flex.flex import run_flex_search

    pm, scales = flex_project
    scales[:] = [scale]
    folder = Path(pm.flex_search("001")) / "fine"
    thresholds = "0.1,0.2" if goal == "focality" else None
    assert run_flex_search(
        flex_config(str(folder), goal=goal, thresholds=thresholds)
    ).success
    assert _meta(folder)["result"]["warning"] is None
    assert "no field" not in (folder / "summary.txt").read_text()
    assert "no field" not in reports(pm)[0].read_text()


def test_one_threshold_for_both_regions_is_not_told_to_raise_one_of_them(flex_project):
    from tit.opt.flex.flex import run_flex_search

    pm, scales = flex_project
    scales[:] = [FLAGGED]
    folder = Path(pm.flex_search("001")) / "one"
    run_flex_search(flex_config(str(folder), goal="focality", thresholds="0.2"))
    warning = _meta(folder)["result"]["warning"]
    assert "with threshold 0.2 V/m." in warning
    assert warning.endswith("Change the threshold, or use Threshold-free focality.")
    assert "calibration" not in warning


@pytest.mark.parametrize("second, warned", [(REAL, False), (FLAGGED * 0.99, True)])
def test_a_sweep_marks_its_no_field_pairs(flex_project, second, warned):
    from tit.opt.flex.drivers import run_multi_threshold

    pm, scales = flex_project
    scales[:] = [1.6, FLAGGED, second]
    sweep = Path(pm.flex_search("001")) / "sweep"
    run_multi_threshold(
        flex_config(
            str(sweep),
            goal="focality",
            mode="flex_multi_threshold",
            multi_threshold=FlexConfig.MultiThresholdConfig(
                roi_pcts=[80.0], nonroi_pcts=[20.0, 40.0]
            ),
        )
    )
    meta = _meta(sweep)
    results = json.loads((sweep / "multi_threshold_results.json").read_text())
    for points in (results["points"], meta["multi_threshold"]["points"]):
        assert [p["no_better_than_no_field"] for p in points] == [True, warned]
    # A pair that beats no field is promoted over one that does not.
    assert meta["multi_threshold"]["best_point"]["run_index"] == (0 if warned else 1)
    assert bool(meta["result"]["warning"]) is warned
    html = reports(pm)[0].read_text()
    assert html.count("done, no better than no field") == (2 if warned else 1)
