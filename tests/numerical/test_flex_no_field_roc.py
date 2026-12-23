"""SimNIBS's own ROC against the no-field rule of threshold focality.

The fields are arrays whose share above each threshold is chosen by hand; the score comes from
``simnibs...measures.ROC`` through the production objective, and is compared with
``-100 * (sqrt(2) - hypot(FPR, 1 - TPR))``. Host half (wording, where it is shown):
``tests/test_flex_no_field_warning.py``.
Run in the image (SimNIBS is real only there; the subprocess avoids the host mocks):
``simnibs_python -m pytest tests/numerical/test_flex_no_field_roc.py -q``.
"""

import subprocess
import sys
from pathlib import Path

import pytest

_SCRIPT = r"""
import numpy as np
from tit.opt.flex.objectives import make_objective, no_better_than_no_field

def region(share_above, above, below):
    values = np.full(1000, below)
    values[: round(1000 * share_above)] = above
    return values

objective = make_objective("focality", thresholds="0.0567,0.2269")  # a real adaptive run
for tpr, fpr, flagged in [
    (0.0, 0.0, True),     # no field above either threshold
    (0.86, 1.0, True),    # strong everywhere: worse than no field
    (0.004, 0.0, True),
    (0.02, 0.0, False),
    (0.5, 0.2, False),
]:
    score = objective(region(tpr, 0.3, 0.0), region(fpr, 0.1, 0.0))
    assert np.isclose(score, -100 * (2**0.5 - np.hypot(fpr, 1 - tpr))), (tpr, fpr, score)
    assert no_better_than_no_field(score) is flagged, (tpr, fpr, score)
"""


def test_simnibs_scores_fall_on_the_expected_side_of_the_rule():
    root = Path(__file__).resolve().parents[2]
    probe = subprocess.run(
        [sys.executable, "-c", "import simnibs"], capture_output=True, text=True
    )
    if probe.returncode:
        pytest.skip(
            "real SimNIBS unavailable; run this test with simnibs_python in the image"
        )
    result = subprocess.run(
        [sys.executable, "-c", _SCRIPT], cwd=root, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stdout + result.stderr
