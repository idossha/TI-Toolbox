"""The final simulation's summary covers a target that lies outside grey matter.

Pins: ``make_summary_text`` of the integration flex runs summarised grey matter only, so a
white-matter target (every network mask) had no element left and the run ended in an
``IndexError`` after its search and its simulations (2026-12-24, sub-001 of Dataset 000).

The mesh is two tetrahedra of white matter at 0.4 V/m and two of grey at 0.1 V/m, so a
white-matter ROI's median is 0.4 by construction. A grey-matter ROI still leaves white matter out.

Reproduce in the image: ``simnibs_python -m pytest tests/numerical/test_flex_summary_tissue.py -q``.
"""

import subprocess
import sys
from pathlib import Path

import pytest

_SCRIPT = r"""
import numpy as np
from simnibs.mesh_tools import mesh_io
from tit.opt.flex.runtime import integration_module

unit = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], float)
nodes = mesh_io.Nodes(np.vstack([unit + 5 * i for i in range(4)]))

def summary(roi):
    elements = mesh_io.Elements(tetrahedra=np.arange(1, 17).reshape(4, 4))
    elements.tag1 = elements.tag2 = np.array([1, 1, 2, 2])  # white, grey matter
    mesh = mesh_io.Msh(nodes, elements)
    mesh.add_element_field(np.array([0.4, 0.4, 0.1, 0.1]), "max_TI")
    mesh.add_element_field(np.array(roi, float), "ROI")
    return integration_module().make_summary_text(None, mesh)

white, grey = summary([1, 1, 0, 0]), summary([0, 0, 1, 1])
assert "4.00e-01" in white.split("Median fields per ROI")[1], white
assert "1.00e-01" in grey.split("Median fields per ROI")[1], grey
assert "4.00e-01" not in grey, grey
"""


def test_a_white_matter_target_is_summarised_in_its_own_tissue():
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
