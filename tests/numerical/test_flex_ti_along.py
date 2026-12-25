"""SimNIBS's directional envelope, which flex's ``ti_along`` is scored with, is ``tit.calc``'s.

Pins: ``postprocess_e(type="dir_TI")`` of the integration flex runs, with one direction per
point, equals ``tit.calc.envelope`` along the same directions, which is what the Analyzer and
the tract ranking report as ``ti_along``. The two are separate implementations (Grossman's
``||a + b| - |a - b||`` in SimNIBS, the cancellation-free form in ``tit``); each is also held to
``2 min(|a|, |b|)``, the closed form for one pair.

Reproduce in the image: ``simnibs_python -m pytest tests/numerical/test_flex_ti_along.py -q``.
Elsewhere: which points and directions are used, ``tests/test_flex_ti_along.py``.
"""

import subprocess
import sys
from pathlib import Path

import pytest

_SCRIPT = r"""
import numpy as np
from tit.calc import envelope
from tit.opt.flex.runtime import integration_module

rng = np.random.default_rng(7)
e1, e2, t = rng.normal(size=(3, 5000, 3))
t /= np.linalg.norm(t, axis=1, keepdims=True)
got = integration_module().postprocess_e(e1, e2=e2, dirvec=t, type="dir_TI")
closed = 2 * np.minimum(np.abs((e1 * t).sum(1)), np.abs((e2 * t).sum(1)))
np.testing.assert_allclose(got, closed, atol=1e-12)
np.testing.assert_allclose(envelope([e1, e2], t), closed, atol=1e-12)
"""


def test_simnibs_dir_ti_is_the_envelope_along_the_fiber():
    probe = subprocess.run(
        [sys.executable, "-c", "import simnibs"], capture_output=True
    )
    if probe.returncode:
        pytest.skip(
            "real SimNIBS unavailable; run this test with simnibs_python in the image"
        )
    result = subprocess.run(
        [sys.executable, "-c", _SCRIPT],
        cwd=Path(__file__).resolve().parents[2],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
