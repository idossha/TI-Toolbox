"""Flex-search ``postproc="ti_along"``: what is scored, and what is refused.

The network is the synthetic one of ``tests/test_tract_routes.py``: streamline ``i`` runs along
x from 0 to 4 mm at y = i, so its points (0.5 mm apart: 9 each), its tangent (+x) and the points
left inside a "head" that ends at x = 2.75 mm (6 of 9) are read off the construction, not off
the code. The head model is a stand-in here; the real search runs in the image
(``tests/numerical/test_flex_ti_along.py`` for SimNIBS's side of the hand-over).
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

pytest.importorskip("fastapi")

from tests.test_tract_routes import (  # noqa: E402, F401
    LABELS,
    NAMES,
    client,
    mask_body,
    project,
    tract_dir,
    write_trx,
)
from tit.jobs.preflight import preflight  # noqa: E402
from tit.opt.config import FlexConfig  # noqa: E402
from tit.opt.flex.candidates import CandidateRecorder  # noqa: E402
from tit.opt.flex.flex import _validate_flex_inputs  # noqa: E402
from tit.tract import fields, target  # noqa: E402

HEAD_END = 2.75


class Head:
    """Element 1 contains every point with x < HEAD_END; no element contains the others."""

    def crop_mesh(self, tags):
        assert sorted(tags) == [1, 2, 3]  # white matter, grey matter, CSF
        return self

    def find_tetrahedron_with_points(self, points, compute_baricentric):
        return np.where(points[:, 0] < HEAD_END, 1, -1)


def config(path: str = "/p/masks/tract-net.nii.gz", **over) -> FlexConfig:
    base = {
        "subject_id": "S1",
        "goal": "mean",
        "postproc": "ti_along",
        "current_mA": 1.0,
        "electrode": FlexConfig.ElectrodeConfig(),
        "roi": FlexConfig.SubcorticalROI(path, None, tissues="WM"),
    }
    return FlexConfig(**{**base, **over})


@pytest.fixture
def mask(client, project, monkeypatch) -> str:
    monkeypatch.setattr(
        fields,
        "load_streamlines",
        lambda path: [
            np.array([[float(p), float(i), 0.0] for p in range(5)])
            for i in range(len(LABELS))
        ],
    )
    return client.post("/api/tract/mask", json=mask_body()).json()["path"]


def wanted_streamlines() -> list[int]:
    pair = {"lh.precentral", "Brain-Stem"}
    return [
        i for i, (a, b) in enumerate(LABELS) if a >= 0 and {NAMES[a], NAMES[b]} == pair
    ]


def test_the_points_are_the_networks_fibers_inside_the_head(mask, caplog) -> None:
    ys = wanted_streamlines()
    assert ys and len(ys) < len(LABELS)
    with caplog.at_level(logging.INFO, logger="tit.tract.target"):
        points, directions = target.fiber_points("S1", mask, Head())
    expected = [[x / 2, y, 0.0] for y in ys for x in range(6)]
    np.testing.assert_allclose(points, expected, atol=1e-12)
    np.testing.assert_allclose(
        directions, np.tile([1.0, 0.0, 0.0], (len(points), 1)), atol=1e-12
    )
    assert f"{6 * len(ys)} of {9 * len(ys)} points" in caplog.text
    assert f"{3 * len(ys)} dropped outside" in caplog.text


def test_thinning_is_bounded_and_the_same_every_time(mask) -> None:
    whole, _ = target.fiber_points("S1", mask, Head(), step_mm=0.01)
    a, da = target.fiber_points("S1", mask, Head(), step_mm=0.01, max_points=200)
    b, _ = target.fiber_points("S1", mask, Head(), step_mm=0.01, max_points=200)
    assert len(a) == len(da) <= 200 < len(whole)
    np.testing.assert_array_equal(a, b)
    # Evenly spaced: the thinned mean position stays within one thinned step (0.12 mm).
    assert abs(a[:, 0].mean() - whole[:, 0].mean()) < 0.12


def test_no_fiber_inside_the_head_is_an_error_not_a_zero(mask, monkeypatch) -> None:
    monkeypatch.setattr("tests.test_flex_ti_along.HEAD_END", -1.0)
    with pytest.raises(ValueError, match="lies in the brain tissue"):
        target.fiber_points("S1", mask, Head())


def flex_problems(project: Path, path: str) -> list[str]:
    body = {
        "subject_id": "S1",
        "postproc": "ti_along",
        "roi": {"atlas_path": path, "label": None, "atlas_space": "subject"},
    }
    return [
        m.how_to_fix
        for m in preflight("flex", body, str(project))
        if "network" in m.what
    ]


def test_a_rebuilt_network_is_refused_before_and_by_the_run(mask, project) -> None:
    assert flex_problems(project, mask) == []
    _validate_flex_inputs(config(mask))
    write_trx(tract_dir(project) / "tractogram.trx", len(LABELS), points_each=7)
    assert len(flex_problems(project, mask)) == 1
    with pytest.raises(ValueError, match="rebuilt after"):
        _validate_flex_inputs(config(mask))
    with pytest.raises(ValueError, match="rebuilt after"):
        target.fiber_points("S1", mask, Head())


def test_a_mask_that_names_no_network_is_refused(mask, project) -> None:
    Path(target.mask_sidecar_path(mask)).unlink()
    assert flex_problems(project, mask) == [
        "Create the network target again (Target, Network)."
    ]
    with pytest.raises(ValueError, match="which network it was made from"):
        _validate_flex_inputs(config(mask))


@pytest.mark.parametrize(
    "over, match",
    [
        ({"roi": FlexConfig.SphericalROI(1, 2, 3, volumetric=True)}, "white-matter"),
        ({"roi": FlexConfig.AtlasROI("/p/lh.aparc.annot", 3)}, "white-matter"),
        ({"roi": FlexConfig.SubcorticalROI("/p/aseg.nii.gz", 10)}, "white-matter"),
        (
            {"roi": FlexConfig.SubcorticalROI("/p/drawn.nii.gz", None)},
            "white-matter",
        ),
        (
            {
                "roi": FlexConfig.SubcorticalROI(
                    "/p/tract-a.nii.gz", None, atlas_space="mni"
                )
            },
            "white-matter",
        ),
        ({"goal": "focality_tf"}, "goal 'mean' or 'max'"),
        ({"goal": "focality", "thresholds": "0.1,0.2"}, "goal 'mean' or 'max'"),
        ({"observe_background": True}, "goal 'mean' or 'max'"),
        ({"detailed_results": True}, "detailed_results"),
    ],
)
def test_what_has_no_fibers_is_refused(over, match) -> None:
    with pytest.raises(ValueError, match=match):
        config(**over)


def test_mean_max_and_the_current_ratio_are_accepted() -> None:
    config()
    config(goal="max")
    config(optimize_current_ratio=True)


def test_the_candidate_record_names_the_metric(tmp_path) -> None:
    opt = SimpleNamespace(output_folder=str(tmp_path))
    CandidateRecorder(opt, {"goal": "mean", "postproc": "ti_along"})._start()
    manifest = json.loads((tmp_path / "candidate_manifest.json").read_text())
    assert manifest["definitions"]["postproc"] == "ti_along"
    assert "ti_along" in manifest["metric_definitions"]["roi_mean"]
