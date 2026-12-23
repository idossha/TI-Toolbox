"""Real SimNIBS writes a field volume whose name has dots in it (2026-12-23).

Reproduce: ``simnibs_python -m pytest tests/numerical/test_mesh2nii_names.py -q`` in the image;
a subprocess, because ``tests/conftest.py`` mocks ``simnibs`` in-process. One tetrahedron on a
1 mm grid; the value inside it is the element's own. A name ending ``5mA_TI_subject`` after its
dot was taken for a file type, and the simulation failed after the solve.
"""

import subprocess
import sys

import pytest

_CHECK = """
import sys
from pathlib import Path
import nibabel as nib, numpy as np
from simnibs.mesh_tools import mesh_io
from tit.tools.mesh2nii import msh_to_nifti

d, name = Path(sys.argv[1]), sys.argv[2]
corners = np.array([[0, 0, 0], [8, 0, 0], [0, 8, 0], [0, 0, 8.0]])
mesh = mesh_io.Msh(mesh_io.Nodes(corners), mesh_io.Elements(tetrahedra=np.array([[1, 2, 3, 4]])))
mesh.elmdata = [mesh_io.ElementData(np.array([0.25]), "TI_max", mesh)]
mesh_io.write_msh(mesh, str(d / "m.msh"))
nib.save(nib.Nifti1Image(np.zeros((8, 8, 8), "u1"), np.eye(4)), d / "grid.nii")
(d / "out").mkdir()
msh_to_nifti(str(d / "m.msh"), str(d / "grid.nii"), str(d / "out" / name))
written = [p.name for p in (d / "out").iterdir()]
assert written == [f"{name}_TI_max.nii.gz"], written
value = float(np.asarray(nib.load(d / "out" / written[0]).dataobj)[1, 1, 1])
assert abs(value - 0.25) < 1e-6, value
"""


@pytest.mark.parametrize("name", ["plain_subject", "pilot 1.5mA_TI_subject"])
def test_the_volume_is_written_under_the_name_given(name, tmp_path):
    if subprocess.run([sys.executable, "-c", "import simnibs"]).returncode:
        pytest.skip("Real SimNIBS is required; run under simnibs_python")
    done = subprocess.run(
        [sys.executable, "-c", _CHECK, str(tmp_path), name],
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert done.returncode == 0, done.stderr[-2000:]
