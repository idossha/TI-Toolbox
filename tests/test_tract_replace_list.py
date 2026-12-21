"""Replace for the Tractography step names exactly the files a rerun overwrites (host, 2026-12-20).

What this pins
    The Pre-processing Replace dialog lists every path that will be lost and nothing else
    (ARCHITECTURE "Pre-processing Replace never touches a raw scan conversion cannot rebuild").
    The G7 ``tract`` job runs track + network and overwrites in place, so its list must be the
    files those two stages write, and only the ones on disk:

    1. ``run_track`` and ``run_network`` write exactly :func:`tit.tract.config.stage_files` of
       their stage (the writers are run here with tracking and labelling stubbed; the names on
       disk afterwards are what the writers produced).
    2. The plan's G7 job config, read back, gives the same names; the plan's ``removes`` over a
       folder holding those files and others is exactly those files, and a folder whose
       tractogram is gone still lists what the rerun would overwrite.

Where the expectations come from
    Set 1 is read off the disk after the writers ran; set 2 is the plan's own job config.
    Neither is a list typed here.

Run: .venv/bin/python -m pytest tests/test_tract_replace_list.py -q
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from tit.paths import get_path_manager, reset_path_manager
from tit.tract import network as tract_network
from tit.tract import tracking
from tit.tract.config import NetworkConfig, TrackConfig, stage_files

SID = "001"


@pytest.fixture
def pm(tmp_path):
    reset_path_manager()
    (tmp_path / "dataset_description.json").write_text("{}")
    yield get_path_manager(str(tmp_path))
    reset_path_manager()


def _written(pm) -> set[str]:
    return {p.name for p in Path(pm.tractography(SID)).iterdir()}


@pytest.mark.parametrize("export_acpc_tck", [True, False])
def test_the_track_stage_writes_its_stage_files(pm, monkeypatch, export_acpc_tck):
    info = {"acpc_to_t1": np.eye(4).tolist(), "dwi_affine": np.eye(4).tolist()}
    monkeypatch.setattr(
        tracking,
        "track_csd",
        lambda *a: ([np.zeros((3, 3)), np.ones((3, 3))], {**info, "seconds": {}}),
    )
    monkeypatch.setattr(
        tracking, "save_tractogram", lambda path, *a: Path(path).write_bytes(b"x")
    )
    cfg = TrackConfig(flip_test=False, export_acpc_tck=export_acpc_tck)
    tracking.run_track(SID, cfg)
    assert _written(pm) == set(stage_files(["track"], cfg))


def test_the_network_stage_writes_its_stage_files(pm, monkeypatch):
    from tit.tract import io as tract_io

    Path(pm.tractography(SID)).mkdir(parents=True)
    ends = [np.array([[0.0, 0, 0], [1, 0, 0]]), np.array([[0.0, 1, 0], [1, 1, 0]])]
    monkeypatch.setattr(tract_io, "load_streamlines", lambda path: ends)
    monkeypatch.setattr(tract_network, "default_label_volume", lambda *a: None)
    monkeypatch.setattr(
        tract_network,
        "region_points",
        lambda *a: (np.zeros((2, 3)), np.array([0, 1]), ["lh.a", "rh.b"]),
    )
    monkeypatch.setattr(
        tract_network,
        "assign_endpoints",
        lambda e, *a: np.array([[0, 1], [0, 1]]),
    )
    tract_network.run_network(SID, NetworkConfig())
    assert _written(pm) == set(stage_files(["network"], TrackConfig()))


def _g7_names() -> tuple[str, ...]:
    from tit.config_io import deserialize_config
    from tit.jobs.plans import plan_preprocessing
    from tit.pre.config import PreprocessConfig
    from tit.tract.config import TractConfig

    config = PreprocessConfig(
        subject_ids=[SID], run_tractography=True, replace_existing_outputs=True
    )
    (job,) = plan_preprocessing(config, [SID])
    data = {k: v for k, v in job.config.items() if k != "project_dir"}
    planned = deserialize_config(TractConfig, data)
    return stage_files(planned.stages, planned.track)


def _replace_list(pm) -> set[str]:
    from tit.pre import preflight

    outputs = preflight.existing_outputs_for_step(
        pm.project_dir, SID, preflight.STEP_TRACTOGRAPHY
    )
    return {p.name for p in preflight.paths_replace_removes(outputs)}


def test_replace_lists_what_the_planned_job_overwrites_and_nothing_else(pm):
    folder = Path(pm.tractography(SID))
    (folder / "own").mkdir(parents=True)
    names = _g7_names()
    survivors = ("tract-preview-100-1.abc.npz", "target_x.json", "summary.json")
    for name in (*names, *survivors):
        (folder / name).write_bytes(b"x")
    assert _replace_list(pm) == set(names)


def test_a_folder_without_its_tractogram_still_lists_what_a_rerun_overwrites(pm):
    folder = Path(pm.tractography(SID))
    folder.mkdir(parents=True)
    names = _g7_names()
    for name in names[1:]:  # everything but the tractogram, the stage's first file
        (folder / name).write_bytes(b"x")
    assert _replace_list(pm) == set(names[1:])
