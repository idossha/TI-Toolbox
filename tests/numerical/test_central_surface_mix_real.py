"""The central surface carries ``TI_mix_normal`` exactly when its volume mesh carries ``TI_mix``.

Pins (2026-12-01): :func:`tit.volume_fields.central_surface`, run with real SimNIBS on a real
two-channel run (sub-ernie ``L_Insula`` in Dataset 000, scalar conductivity), adds
``TI_mix_normal`` beside ``TI_normal`` when the volume mesh carries ``TI_mix``, and not otherwise;
on the m2m central surfaces and their node normals,

* ``TI_mix_normal >= TI_normal`` at every node (``min(|a|, |b|) <= sqrt(|a b|)``), with both
  finite;
* with the second channel replaced by the first, ``TI_mix_normal == TI_normal`` (both are
  ``2 |E1 . n|``): the two fields use the same interpolated vectors and the same normals.

Where the expected numbers come from: ``TI_normal`` (:func:`tit.calc.envelope`, itself pinned
against SimNIBS's old overlays by tests/numerical/test_central_surface_real.py) and the inequality
above; nothing is read back from ``TI_mix_normal`` to define its own expectation. Tolerance 1e-12
V/m on fields of ~0.01-1 V/m: round-off of one product and one square root.

Gated: ``export TIT_DATASET_000=/path/to/Dataset000`` (read-only); skips with the reason otherwise.
Needs SimNIBS, so it runs in the image::

    docker run --rm --platform linux/amd64 --entrypoint bash -v "$PWD":/ti-toolbox \\
      -w /ti-toolbox -e PYTHONPATH=/ti-toolbox -v /path/to/000:/data/000:ro \\
      -e TIT_DATASET_000=/data/000 idossha/ti-toolbox:v3.1.3 -lc \\
      'simnibs_python -m pytest tests/numerical/test_central_surface_mix_real.py -q -p no:cacheprovider'

Deliberately elsewhere: the closed forms (tests/numerical/test_calc_mix.py) and the simulator and
config wiring (tests/test_sim_volume_fields.py, tests/test_sim_config.py).
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = os.environ.get("TIT_DATASET_000", "")
_SIM = "L_Insula"
_RUN = Path(ROOT) / "derivatives" / "SimNIBS" / "sub-ernie" / "Simulations" / _SIM
pytestmark = pytest.mark.skipif(
    not ROOT or not (_RUN / "TI" / "mesh" / f"{_SIM}_TI.msh").is_file(),
    reason="skipping: TIT_DATASET_000 is unset or has no sub-ernie/L_Insula run "
    "(export TIT_DATASET_000=/path/to/Dataset000, read-only)",
)

#: Run in a fresh interpreter: the host conftest replaces SimNIBS with mocks in this process.
_SCRIPT = r"""
import sys
from pathlib import Path

import numpy as np
from simnibs import mesh_io

from tit import constants as const
from tit.calc import mix_max
from tit.volume_fields import BRAIN_TAGS, central_surface

run, sim = Path(sys.argv[1]), sys.argv[2]
m2m = run.parents[1] / "m2m_ernie"
volume = mesh_io.read_msh(str(run / "TI" / "mesh" / f"{sim}_TI.msh"))
e1, e2 = (
    mesh_io.read_msh(str(run / "high_Frequency" / "mesh" / f"ernie_TDCS_{k}_scalar.msh"))
    .crop_mesh(tags=BRAIN_TAGS).field["E"].value
    for k in (1, 2)
)
volume.elmdata = [d for d in volume.elmdata if d.field_name == "TI_max"]

plain = central_surface(volume, m2m, e_fields=[e1, e2])
assert const.FIELD_TI_MIX_NORMAL not in plain.field, "TI_mix_normal without TI_mix"

volume.add_element_field(mix_max([e1, e2]), const.FIELD_TI_MIX)
surface = central_surface(volume, m2m, e_fields=[e1, e2])
ti_n = np.asarray(surface.field["TI_normal"].value)
mix_n = np.asarray(surface.field["TI_mix_normal"].value)
assert mix_n.shape == ti_n.shape and np.isfinite(mix_n).all() and ti_n.max() > 0
assert (mix_n >= ti_n - 1e-12).all(), float((ti_n - mix_n).max())
assert (mix_n > ti_n + 1e-6).mean() > 0.5  # unequal projections almost everywhere

same = central_surface(volume, m2m, e_fields=[e1, e1])
np.testing.assert_allclose(
    same.field["TI_mix_normal"].value, same.field["TI_normal"].value, rtol=0, atol=1e-12
)
print(f"OK nodes={surface.nodes.nr} median TI_mix_normal/TI_normal="
      f"{np.median(mix_n[ti_n > 0] / ti_n[ti_n > 0]):.3f}")
"""


def test_the_surface_gains_ti_mix_normal_with_ti_mix() -> None:
    pytest.importorskip("simnibs")
    proc = subprocess.run(
        [sys.executable, "-c", _SCRIPT, str(_RUN), _SIM],
        capture_output=True,
        text=True,
        timeout=1800,
    )
    if "No module named 'simnibs'" in proc.stderr:
        pytest.skip("skipping: needs the real SimNIBS (run in the image)")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert proc.stdout.strip().startswith("OK"), proc.stdout
    print(proc.stdout)
