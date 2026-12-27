"""A measured network leaves a scene and a histogram, and Results lists them (2026-12-27).

Expected values are worked out by hand from the authored points below; the scene keys are
TetraVox's own (its ``docs/AUTOMATION.md``, "Tractograms in a scene"). Reading a T1 and drawing a
figure need the real libraries: ``tests/numerical/test_tract_visuals_real.py``.

Run: .venv/bin/python -m pytest tests/test_tract_visuals.py -q
"""

import json
from pathlib import Path

import numpy as np

from tit import catalog
from tit.paths import get_path_manager
from tit.tract import visuals


def test_slices_cross_where_most_of_the_network_runs():
    # Two far ends of one point each and a bundle of three around (21, 1, 1).
    points = np.array(
        [[-60.0, 0, 0], [60.0, 0, 0], [20.5, 1, 1], [21.0, 1, 1], [21.5, 1, 1]]
    )
    np.testing.assert_allclose(visuals._densest_point(points), [21.0, 1.0, 1.0])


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
