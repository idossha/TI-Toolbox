"""The in-process central surface reproduces SimNIBS's msh2cortex mesh and the overlays' TI_normal.

Pins (2026-10-30, docs/dev/DECISIONS.md "one central surface mesh per run"): the simulator now
writes ``<sim>/<TI|mTI>/mesh/surfaces/<sim>_<TI|mTI>_central.msh`` itself
(:func:`tit.volume_fields.central_surface`) instead of running SimNIBS's surface overlays
(``map_to_surf``) and ``msh2cortex``. On a real run, sub-ernie ``L_Insula`` in Dataset 000 (scalar
conductivity, 2026-11-17), rebuilding the surface from that run's own volume mesh and channel
meshes gives

* the same nodes and triangles, in the same order, as msh2cortex's mesh;
* ``TI_max`` equal to msh2cortex's ``TI_max`` node field;
* ``TI_normal`` equal to the envelope along the node normals of the channels' E as SimNIBS's
  surface overlays carry it (``E_normal``, one scalar ``E_k . n`` per channel).

Where the expected numbers come from: SimNIBS itself, run by this test into ``tmp_path``.
``simnibs.utils.transformations.middle_gm_interpolation`` is the whole of the ``msh2cortex``
command and what ``map_to_surf`` calls; it is given the volume mesh and each channel mesh. The
reference envelope is ``||a + b| - |a - b||`` of the two ``E_normal``, written out here in numpy.
Until 2026-12-23 the references were the files the previous pipeline had left in sub-ernie
``AF3_PO10_and_AF4_Oz``, made by the same two SimNIBS steps; that run is gone from the dataset and
later runs do not write them. Tolerance: ``atol = 1e-10`` V/m on fields of ~0.01-1 V/m; it absorbs
only summation-order rounding of the same interpolation (measured worst case 3e-14 V/m), so any
change of interpolation scheme, element set or normal convention fails it.

Gated: ``export TIT_DATASET_000=/path/to/Dataset000`` (read-only); skips with the reason otherwise.
Needs SimNIBS, so it runs in the image::

    docker run --rm --platform linux/amd64 --entrypoint bash -v "$PWD":/ti-toolbox \\
      -w /ti-toolbox -e PYTHONPATH=/ti-toolbox -v /path/to/000:/data/000:ro \\
      -e TIT_DATASET_000=/data/000 idossha/ti-toolbox:v3.1.2 -lc \\
      'simnibs_python -m pytest tests/numerical/test_central_surface_real.py -q -p no:cacheprovider'

Deliberately elsewhere: the on-demand upgrade of an old run (tests/test_sim_fields_on_demand.py,
synthetic) and the simulator wiring (tests/test_sim_pipeline.py).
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
from simnibs.utils.transformations import middle_gm_interpolation

from tit.volume_fields import BRAIN_TAGS, central_surface

ATOL = 1e-10  # V/m: summation-order rounding only (measured 3e-14)
run, sim, tmp = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
m2m = run.parents[1] / "m2m_ernie"
volume_path = run / "TI" / "mesh" / f"{sim}_TI.msh"
channels = [run / "high_Frequency" / "mesh" / f"ernie_TDCS_{k}_scalar.msh" for k in (1, 2)]


def simnibs_surface(path, field):
    middle_gm_interpolation(str(path), str(m2m), tmp, quantities=["normal"], fields=[field])
    return mesh_io.read_msh(f"{tmp}/{path.stem}_central.msh")


old = simnibs_surface(volume_path, "TI_max")
a, b = (np.asarray(simnibs_surface(p, "E").field["E_normal"].value).ravel() for p in channels)
ref = np.abs(np.abs(a + b) - np.abs(a - b))

e_fields = [
    mesh_io.read_msh(str(p)).crop_mesh(tags=BRAIN_TAGS).field["E"].value for p in channels
]
surface = central_surface(mesh_io.read_msh(str(volume_path)), m2m, e_fields=e_fields)

assert surface.nodes.nr == old.nodes.nr > 100_000, (surface.nodes.nr, old.nodes.nr)
np.testing.assert_array_equal(surface.nodes.node_coord, old.nodes.node_coord)
np.testing.assert_array_equal(surface.elm.node_number_list, old.elm.node_number_list)
d_max = np.abs(surface.field["TI_max"].value - old.field["TI_max"].value).max()
assert old.field["TI_max"].value.max() > 0
np.testing.assert_allclose(surface.field["TI_max"].value, old.field["TI_max"].value,
                           rtol=0, atol=ATOL)

new = np.asarray(surface.field["TI_normal"].value)
assert new.shape == ref.shape and np.isfinite(new).all() and ref.max() > 0
d_normal = np.abs(new - ref).max()
np.testing.assert_allclose(new, ref, rtol=0, atol=ATOL)
print(f"OK nodes={surface.nodes.nr} max|dTI_max|={d_max:.2e} max|dTI_normal|={d_normal:.2e}")
"""


def test_the_central_surface_is_msh2cortex_s_and_ti_normal_the_overlays_s(
    tmp_path,
) -> None:
    pytest.importorskip("simnibs")
    proc = subprocess.run(
        [sys.executable, "-c", _SCRIPT, str(_RUN), _SIM, str(tmp_path)],
        capture_output=True,
        text=True,
        timeout=1800,
    )
    if "No module named 'simnibs'" in proc.stderr:
        pytest.skip("skipping: needs the real SimNIBS (run in the image)")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    ok = [line for line in proc.stdout.splitlines() if line.startswith("OK")]
    assert ok, proc.stdout  # SimNIBS logs its own lines around ours
    print(ok[-1])
