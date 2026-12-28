"""A measured network leaves a scene and a histogram, and Results lists them (2026-12-27).

Expected values are worked out by hand from the authored points below; the scene keys are
TetraVox's own (its ``docs/AUTOMATION.md``, "Tractograms in a scene"). Reading a T1 and drawing a
figure need the real libraries: ``tests/numerical/test_tract_visuals_real.py``.

Run: .venv/bin/python -m pytest tests/test_tract_visuals.py -q
"""

import json
from pathlib import Path

import numpy as np
import pytest

from tit import catalog
from tit.paths import get_path_manager
from tit.tract import visuals


def test_slices_cross_where_most_of_the_network_runs():
    # Two far ends of one point each and a bundle of three around (21, 1, 1).
    points = np.array(
        [[-60.0, 0, 0], [60.0, 0, 0], [20.5, 1, 1], [21.0, 1, 1], [21.5, 1, 1]]
    )
    np.testing.assert_allclose(visuals._densest_point(points), [21.0, 1.0, 1.0])


def _eye_and_up(q):
    """The camera's back and up axes in the world: columns 2 and 1 of the quaternion's matrix."""
    x, y, z, w = q
    return (
        [2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y)],
        [2 * (x * y - z * w), 1 - 2 * (x * x + z * z), 2 * (y * z + x * w)],
    )


@pytest.mark.parametrize(
    "thin, offset, eye, up",
    [
        (0, [-30, 0, 0], [-1, 0, 0], [0, 0, 1]),  # a left tract: from the left
        (0, [30, 0, 0], [1, 0, 0], [0, 0, 1]),  # a right one: from the right
        (1, [0, -40, 0], [0, -1, 0], [0, 0, 1]),  # behind: from behind
        (
            2,
            [0, 0, -40],
            [0, 0, 1],
            [0, 1, 0],
        ),  # flat and low: still from above, front up
    ],
)
def test_the_camera_looks_across_the_network(thin, offset, eye, up):
    # Four corners of a flat sheet, thinnest along one world axis.
    a, b = [axis for axis in range(3) if axis != thin]
    points = np.zeros((4, 3))
    points[:, a] = [-20, -20, 20, 20]
    points[:, b] = [-10, 10, -10, 10]
    got = _eye_and_up(visuals._broadside(points + offset, np.zeros(3)))
    np.testing.assert_allclose(got, [eye, up], atol=1e-5)


@pytest.mark.parametrize(
    "thin",
    [
        (0, 0.26, 0.97),  # leaning front
        (0, -0.26, 0.97),  # back
        (0.26, 0, 0.97),  # right
        (-0.26, 0, 0.97),  # left
        (0.2, -0.25, 0.947),  # back and right, 19 degrees off the vertical
        (0.5, -0.4, 0.768),  # well off it
        (-0.6, 0.7, 0.387),
    ],
)
def test_the_camera_looks_across_a_tilted_network(thin):
    thin = np.array(thin) / np.linalg.norm(thin)
    a = np.cross(thin, [1.0, 2.0, 0.0])
    a /= np.linalg.norm(a)
    b = np.cross(thin, a)
    points = np.array([20 * i * a + 10 * j * b for i in (-1, 1) for j in (-1, 1)])
    eye, up = _eye_and_up(visuals._broadside(points, np.zeros(3)))
    np.testing.assert_allclose(eye, thin, atol=1e-5)
    # Near the vertical the front of the head is up on the screen, elsewhere its top is: that
    # axis has no sideways part, and points up.
    top = np.array([0.0, 1, 0] if thin[2] > 0.94 else [0.0, 0, 1])
    assert np.cross(up, eye) @ top == pytest.approx(0, abs=1e-5)
    assert up @ top > 0


def test_a_failed_picture_does_not_fail_the_job_and_leaves_no_stale_one(tmp_path):
    for old in ("net.tetravox.json", "net.png", "net_histogram.png"):
        (tmp_path / old).write_text("an earlier run")
    visuals.write_all(
        str(tmp_path), "net", str(tmp_path / "missing.nii.gz"), [[0, 0, 0]], {}, {}
    )
    assert list(tmp_path.iterdir()) == []


def _listed(root: Path, files) -> dict:
    pm = get_path_manager(str(root))
    m2m = Path(pm.m2m("S1"))
    m2m.mkdir(parents=True, exist_ok=True)
    (m2m / "S1.msh").write_bytes(b"")
    tract = Path(pm.sim_tract("S1", "M1"))
    tract.mkdir(parents=True, exist_ok=True)
    record = {"pairs": [["a", "b"]], "n_selected": 3}
    (tract / "summary.json").write_text(json.dumps({"bundles": {"net": record}}))
    for name in files:
        (tract / name).write_bytes(b"x")
    (entry,) = catalog._network_analyses(pm, "S1", "M1")
    return entry


def test_results_lists_the_scene_and_the_pictures(tmp_path):
    entry = _listed(
        tmp_path, ["net.tetravox.json", "net.png", "net_histogram.png", "other.png"]
    )
    assert Path(entry["scene"]).name == "net.tetravox.json"
    assert [(Path(f["path"]).name, f["kind"]) for f in entry["figures"]] == [
        ("net.png", "image"),
        ("net_histogram.png", "image"),
    ]


def test_a_network_measured_before_the_pictures_existed_lists_none(tmp_path):
    entry = _listed(tmp_path, [])
    assert entry["scene"] is None and entry["figures"] == []
