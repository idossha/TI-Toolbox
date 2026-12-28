"""The scene and histogram of a measured network, with real nibabel and matplotlib.

Expected values are arithmetic on the authored network: 100 points on a line, ``ti_along`` 0 to
0.99 V/m, in a 1 mm T1 whose two central surfaces span x -60 to 60.

Run in the image: simnibs_python -m pytest tests/numerical/test_tract_visuals_real.py -q
"""

import json

import numpy as np
import pytest

from tit.figures.roi_plate import PANEL_PX
from tit.paths import get_path_manager
from tit.tract import visuals


@pytest.fixture()
def written(tmp_path):
    points = np.column_stack([np.linspace(1, 3, 100), np.ones(100), np.ones(100)])
    return _write(tmp_path, points)


def _write(tmp_path, points, *, cortex=True):
    import nibabel as nib

    get_path_manager(str(tmp_path))  # a scene's paths are relative inside the project
    m2m, out = tmp_path / "m2m_S1", tmp_path / "Simulations" / "M1" / "tract"
    (m2m / "surfaces").mkdir(parents=True)
    out.mkdir(parents=True)
    affine = np.eye(4)
    affine[:3, 3] = -20
    t1 = nib.Nifti1Image(np.full((40, 40, 40), 100, np.int16), affine)
    nib.save(t1, m2m / "T1.nii.gz")
    for side, x in (("lh", -60.0), ("rh", 60.0)) if cortex else ():
        vertices = np.array([[x, 0, 0], [0, 10, 0], [0, 0, 10]], np.float32)
        faces = np.array([[0, 1, 2]], np.int32)
        nib.save(
            nib.gifti.GiftiImage(
                darrays=[
                    nib.gifti.GiftiDataArray(vertices, "NIFTI_INTENT_POINTSET"),
                    nib.gifti.GiftiDataArray(faces, "NIFTI_INTENT_TRIANGLE"),
                ]
            ),
            m2m / "surfaces" / f"{side}.central.gii",
        )
    along = np.arange(100) / 100
    visuals.write_all(
        str(out),
        "net",
        str(m2m / "T1.nii.gz"),
        points,
        {"ti_along": along, "ti_max": 2 * along},
        {"ti_max_mean": [0.2, 0.4, 0.6], "ti_along_mean": [0.1, 0.2, 0.3]},
    )
    return out


def test_scene_shows_the_fibers_inside_the_cortex(written):
    scene = json.loads((written / "net.tetravox.json").read_text())
    kinds = [d["kind"] for d in scene["datasets"]]
    assert kinds == ["volume", "tractogram", "surface", "surface"]
    # Relative, so the scene opens on the host as well as in the container.
    assert [(written / d["path"]).is_file() for d in scene["datasets"]] == [
        True,
        False,  # the .trx is the assess stage's
        True,
        True,
    ]
    assert scene["datasets"][1]["path"] == "net.trx"
    along, peak = [layer for layer in scene["layers"] if layer["kind"] == "tracts"]
    assert (along["field"], along["visible"]) == ("ti_along", True)
    assert (peak["field"], peak["visible"]) == ("ti_max", False)
    assert along["scale"]["lo"] == 0
    assert along["scale"]["hi"] == pytest.approx(0.99, abs=2e-3)
    np.testing.assert_allclose(scene["cursor"], [2, 1, 1], atol=1e-6)
    # Framed on the cortex, x -60..60, y and z 0..10, not on the T1's box or the cursor.
    np.testing.assert_allclose(scene["view3d"]["camera"]["target"], [0, 5, 5])
    assert [s["camera"]["mmPerPx"] for s in scene["slices"]] == pytest.approx(
        [1.2 * 120 / PANEL_PX] * 3, abs=1e-6
    )
    for layer in (along, peak):
        assert (layer["colormap"], layer["slabMm"]) == ("plasma", 5)
        assert layer["showColorbar"] is True


@pytest.mark.parametrize("cortex", [True, False])
def test_the_3d_view_holds_every_fiber(tmp_path, cortex):
    line = np.linspace(-15, 15, 100)
    points = np.column_stack([line, line, line])
    out = _write(tmp_path, points, cortex=cortex)
    camera = json.loads((out / "net.tetravox.json").read_text())["view3d"]["camera"]
    if cortex:  # the box is 120 x 30 x 30 mm, and a brain leaves its corners empty
        half_diagonal = 0.5 * np.sqrt(120**2 + 30**2 + 30**2)
        assert camera["distance"] == pytest.approx(
            0.8 * half_diagonal / np.sin(np.radians(17.5)), abs=1e-3
        )
    x, y, z, w = camera["rotation"]
    back = np.array([2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y)])
    to_point = points - (np.array(camera["target"]) + camera["distance"] * back)
    cosine = to_point @ -back / np.linalg.norm(to_point, axis=1)
    widest = np.degrees(np.arccos(np.minimum(cosine, 1))).max()
    assert (0 if cortex else 16) < widest < camera["fovYDeg"] / 2


def test_histogram_is_a_picture(written):
    assert (written / "net_histogram.png").read_bytes().startswith(b"\x89PNG")
