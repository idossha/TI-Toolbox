"""The recorder accepts every rectangle SimNIBS itself orients (2026-12-23).

Reproduce: ``simnibs_python -m pytest tests/numerical/test_flex_rect_pose_real.py -q`` in the
image; a subprocess, because ``tests/conftest.py`` mocks ``simnibs`` in-process. The poses come
from SimNIBS's own ellipsoid and ``get_node_mask_rectangular_electrode``, steps as in its
``get_node_coords_from_electrode_pos``; the radii are those fitted to sub-101's scalp. The unit
tests had used a perfectly square pose, which SimNIBS never produces, and every flex-search with
rectangular electrodes failed after its last solve.
"""

import subprocess
import sys

import pytest

_CHECK = """
import numpy as np
from simnibs.optimization.tes_flex_optimization.ellipsoid import Ellipsoid
from simnibs.optimization.tes_flex_optimization.tes_flex_optimization import (
    get_node_mask_rectangular_electrode,
)
from tit.opt.flex.candidates import _canonical_pose

shape = Ellipsoid(center=np.zeros(3), radii=np.array([128.5, 100.1, 88.3]), rotmat=np.eye(3))
unit = lambda v: v / np.linalg.norm(v)
rng, skew, step = np.random.default_rng(0), [], 1e-2
for _ in range(300):
    beta, lam, alpha = rng.uniform([-1.5, -3.1, -3.1], [1.5, 3.1, 3.1])
    at = lambda b, l: shape.jacobi2cartesian(coords=np.array([b, l])).ravel()
    centre = at(beta, lam)
    a, b = unit(at(beta - step, lam) - centre), unit(at(beta, lam - step) - centre)
    y = unit(a * np.cos(alpha) + b * np.sin(alpha))
    n = shape.get_normal(coords=centre[np.newaxis]).ravel()
    _, pose = get_node_mask_rectangular_electrode(centre[np.newaxis], centre, y, n, 20, 10)
    skew.append(abs(y @ n))
    fixed, reflected = _canonical_pose(pose)
    axes = fixed[:3, :3]
    assert reflected and np.allclose(axes.T @ axes, np.eye(3), atol=1e-12)
    assert np.linalg.det(axes) > 0
    assert np.allclose(axes[:, 2], n) and np.array_equal(fixed[:3, 3], centre)
    assert axes[:, 1] @ y > 1 - skew[-1] ** 2, "y turned more than the skew removed"
assert min(skew) > 1e-6 and max(skew) > 5e-3, (min(skew), max(skew))
"""


def test_every_rectangle_simnibs_orients_is_accepted():
    if subprocess.run([sys.executable, "-c", "import simnibs"]).returncode:
        pytest.skip("Real SimNIBS is required; run under simnibs_python")
    done = subprocess.run(
        [sys.executable, "-c", _CHECK], capture_output=True, text=True, timeout=300
    )
    assert done.returncode == 0, done.stderr[-2000:]
