"""OS junk files beside real inputs change nothing a pipeline step reads, picks or refuses.

What this pins (2026-12-18)
    macOS writes ``.DS_Store`` and ``._<name>`` AppleDouble files onto network shares, exFAT
    drives and Docker bind mounts; Windows writes ``Thumbs.db`` and ``desktop.ini``; zip files
    carry ``__MACOSX/``. Before this change a head-model folder holding only ``.DS_Store``
    blocked charm and QSIPrep, the simulation planner said "will overwrite" over it, ``._x.hdf5``
    was a leadfield, ``._<run>.json`` was read as a free-hand montage, a ``._`` twin of the
    preprocessed DWI made the DTI step refuse "one DWI series per subject", and a flex/multi-threshold
    best run was promoted with its junk.

How
    Two tables of cases, each a function ``case(tmp_path, junk) -> result``. ``TWINS``: the real
    input is on disk either way, ``junk=True`` adds a junk twin (``._<real name>``,
    ``.DS_Store``, ``Thumbs.db``, sometimes ``__MACOSX/``); the result must equal the result
    without it. ``EMPTY``: the folder holds only junk; the step must treat it as empty, exactly
    as it treats an empty folder. Every expectation is the junk-free run of the same code, not a
    retyped value. Each case fails on main before this change (checked once, 2026-12-18, by
    running this file against ``git archive origin/main tit``).

Deliberately elsewhere: listing routes (``tests/test_hidden_files_not_listed.py``), the name
table (``tests/test_junk_names.py``), the source guard (``tests/test_no_raw_dir_scans.py``).

Run: .venv/bin/python -m pytest tests/test_junk_scan_sites.py -q -p no:cacheprovider
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from tit.paths import get_path_manager, reset_path_manager

SID = "001"


@pytest.fixture(autouse=True)
def _fresh_path_manager():
    reset_path_manager()
    yield
    reset_path_manager()


def _junk(folder: Path, real: str | None = None, content: bytes = b"") -> None:
    """Junk files beside *real* (or alone): its AppleDouble twin, Finder's and Explorer's files."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / ".DS_Store").write_bytes(b"\x00\x00\x00\x01Bud1")
    (folder / "Thumbs.db").write_bytes(b"\xd0\xcf\x11\xe0")
    (folder / "desktop.ini").write_text("[.ShellClassInfo]\n")
    if real is not None:
        (folder / f"._{real}").write_bytes(content)


def _project(tmp_path: Path) -> Path:
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "dataset_description.json").write_text("{}")
    anat = tmp_path / f"sub-{SID}" / "anat"
    anat.mkdir(parents=True)
    (anat / f"sub-{SID}_T1w.nii.gz").write_bytes(b"t1")
    get_path_manager(str(tmp_path))
    return tmp_path


# --------------------------------------------------------------------------- twins


def discover_subjects_case(tmp_path: Path, junk: bool):
    from tit.pre.utils import discover_subjects

    real = tmp_path / "sourcedata" / "sub-a" / "T1w"
    real.mkdir(parents=True)
    (real / "x.dcm").write_bytes(b"DICM")
    if junk:
        ghost = tmp_path / "sourcedata" / "sub-ghost" / "T1w"
        _junk(ghost, "x.dcm", b"DICM")
        (ghost / "__MACOSX").mkdir()
        _junk(tmp_path / "sourcedata" / "sub-ghost2")
        (tmp_path / "sourcedata" / "sub-ghost2" / "._x.tgz").write_bytes(b"\x1f\x8b")
    return discover_subjects(str(tmp_path))


def voxel_field_case(tmp_path: Path, junk: bool):
    from tit.analyzer.field_selector import _select_voxel

    niftis = tmp_path / "TI" / "niftis"
    niftis.mkdir(parents=True)
    (niftis / "renamed_TI_max.nii.gz").write_bytes(b"nii")
    if junk:
        _junk(niftis, "renamed_TI_max.nii.gz", b"nii")
    path, field = _select_voxel(tmp_path, "sim", False, "both", None)
    return path.name, field


def list_leadfields_case(tmp_path: Path, junk: bool):
    from tit.opt.leadfield import LeadfieldGenerator

    pm = get_path_manager(str(_project(tmp_path)))
    folder = Path(pm.leadfields(SID))
    folder.mkdir(parents=True)
    name = f"{SID}_leadfield_EEG10-10.hdf5"
    (folder / name).write_bytes(b"0" * 1024)
    if junk:
        _junk(folder, name, b"0" * 1024)
    return [
        (net, Path(p).name) for net, p, _ in LeadfieldGenerator(SID).list_leadfields()
    ]


def blender_mesh_candidates_case(tmp_path: Path, junk: bool):
    from tit.blender.config import tetrahedral_mesh_candidates

    for sub, name in (("TI", "sim_TI_final.msh"), ("high_Frequency", "sim_TDCS_1.msh")):
        folder = tmp_path / sub / "mesh"
        folder.mkdir(parents=True)
        (folder / name).write_bytes(b"")
        if junk:
            _junk(folder, name)
    return sorted(Path(p).name for p in tetrahedral_mesh_candidates(str(tmp_path)))


def skin_mesh_fallback_case(tmp_path: Path, junk: bool):
    from tit.opt.flex import skin_visualization

    pm = get_path_manager(str(_project(tmp_path)))
    m2m = Path(pm.m2m(SID))
    m2m.mkdir(parents=True)
    (m2m / "head.msh").write_bytes(b"")  # not <id>.msh: the fallback scan picks
    if junk:
        _junk(m2m, "head.msh")
        (m2m / ".a.msh").write_bytes(b"")
    read = []

    def stop(path):
        read.append(Path(path).name)
        raise RuntimeError("stop after the mesh is chosen")

    with patch("simnibs.mesh_tools.mesh_io.read_msh", side_effect=stop):
        skin_visualization.create_valid_skin_region_visualization(
            MagicMock(subject_id=SID), str(tmp_path), MagicMock()
        )
    return read


def multi_threshold_promote_case(tmp_path: Path, junk: bool):
    from tit.opt.flex.multi_threshold import (
        MultiThresholdResult,
        SweepPoint,
        _promote_best_run,
    )

    base = tmp_path / "sweep"
    best = base / "point_000"
    (best / "sub").mkdir(parents=True)
    (best / "result.txt").write_text("best")
    (best / "sub" / "x.txt").write_text("x")
    if junk:
        _junk(best, "result.txt", b"best")
        _junk(best / "sub", "x.txt", b"x")
        (best / "__MACOSX").mkdir()
    point = SweepPoint(80.0, 20.0, 0.1, 0.02, 0, str(best), -0.05, "done")
    _promote_best_run(
        MultiThresholdResult(config=None, achievable_roi_mean=0.1, points=[point]),
        str(base),
    )
    return sorted(
        str(p.relative_to(base)) for p in base.rglob("*") if best not in p.parents
    )


def dicom_iter_files_case(tmp_path: Path, junk: bool):
    from tit.pre.dicom2nifti import _iter_files

    folder = tmp_path / "T1w"
    folder.mkdir(parents=True)
    (folder / "x.dcm").write_bytes(b"DICM")
    if junk:
        _junk(folder, "x.dcm", b"DICM")
        (folder / "__MACOSX").mkdir()
        (folder / "__MACOSX" / "x.dcm").write_bytes(b"DICM")
    return sorted(p.name for p in _iter_files(folder))


def dti_inputs_case(tmp_path: Path, junk: bool):
    from tit.pre.qsi.dti_extractor import qsiprep_inputs

    stem = f"sub-{SID}_space-ACPC"
    dwi, anat = tmp_path / "dwi", tmp_path / "anat"
    names = {
        dwi: [
            f"{stem}_desc-preproc_dwi.nii.gz",
            f"{stem}_desc-preproc_dwi.b",
            f"{stem}_desc-brain_mask.nii.gz",
        ],
        anat: [
            f"sub-{SID}_from-ACPC_to-anat_mode-image_xfm.mat",
            f"{stem}_desc-preproc_T1w.nii.gz",
            f"{stem}_desc-brain_mask.nii.gz",
        ],
    }
    for folder, files in names.items():
        folder.mkdir(parents=True)
        for name in files:
            (folder / name).write_bytes(b"x")
            if junk:
                _junk(folder, name, b"x")
    return {k: v.name for k, v in qsiprep_inputs(tmp_path).items()}


def freehand_montage_case(tmp_path: Path, junk: bool):
    from tit.sim.montage_sources import resolve_freehand_montage

    pm = get_path_manager(str(_project(tmp_path)))
    stim = Path(pm.m2m(SID)) / "stim_configs"
    stim.mkdir(parents=True)
    positions = {f"E{i}": [float(i), 0.0, 0.0] for i in range(4)}
    (stim / "hand.json").write_text(
        json.dumps({"name": "hand", "electrode_positions": positions})
    )
    if junk:
        other = {k: [9.0, 9.0, 9.0] for k in positions}
        twin = json.dumps({"name": "hand", "electrode_positions": other}).encode()
        _junk(stim, "hand.json", twin)
    return resolve_freehand_montage(pm, SID, "hand").electrode_pairs


def fieldmap_check_case(tmp_path: Path, junk: bool):
    from tit.pre.qsi.utils import _subject_has_fieldmaps

    project = _project(tmp_path)
    fmap = project / f"sub-{SID}" / "fmap"
    fmap.mkdir()
    if junk:
        _junk(fmap, f"sub-{SID}_dir-PA_epi.nii.gz", b"x")
    return _subject_has_fieldmaps(str(project), SID)


TWINS = [
    discover_subjects_case,
    voxel_field_case,
    list_leadfields_case,
    blender_mesh_candidates_case,
    skin_mesh_fallback_case,
    multi_threshold_promote_case,
    dicom_iter_files_case,
    dti_inputs_case,
    freehand_montage_case,
    fieldmap_check_case,
]


@pytest.mark.parametrize("case", TWINS, ids=[c.__name__ for c in TWINS])
def test_a_junk_twin_changes_nothing(case, tmp_path):
    clean = case(tmp_path / "clean", False)
    assert clean not in (None, [], {}) or case is fieldmap_check_case
    assert case(tmp_path / "junk", True) == clean


# --------------------------------------------------------------------------- empty


def charm_case(tmp_path: Path, junk: bool) -> bool:
    """``True`` if charm refused to start over the folder."""
    from tit.pre.charm import run_charm
    from tit.pre.utils import PreprocessError

    pm = get_path_manager(str(_project(tmp_path)))
    m2m = Path(pm.m2m(SID))
    m2m.mkdir(parents=True)
    if junk:
        _junk(m2m)
        (m2m / "__MACOSX").mkdir()
    runner = MagicMock()
    runner.run.return_value = 0
    with (
        patch("tit.pre.charm._find_anat_files", return_value=(tmp_path / "t1", None)),
        patch("tit.pre.charm._get_form_flag", return_value="--forcesform"),
        patch("tit.pre.charm._write_thread_settings"),
        patch("tit.pre.charm.copy_charm_report"),
    ):
        try:
            run_charm(str(tmp_path), SID, logger=MagicMock(), runner=runner)
        except PreprocessError as exc:
            assert "already exists" in str(exc)
            return True
    assert runner.run.call_args.args[0][:3] == ["charm", "--forcesform", SID]
    return False


class _PastTheGuard(Exception):
    pass


def qsiprep_case(tmp_path: Path, junk: bool) -> bool:
    """``True`` if QSIPrep refused to start over the folder."""
    from tit.pre.qsi.qsiprep import run_qsiprep
    from tit.pre.utils import PreprocessError

    pm = get_path_manager(str(_project(tmp_path)))
    out = Path(pm.qsiprep_subject(SID))
    out.mkdir(parents=True)
    if junk:
        _junk(out)
    module = "tit.pre.qsi.qsiprep"
    with (
        patch(f"{module}.validate_dood_environment", return_value=(True, None)),
        patch(f"{module}.validate_bids_dwi", return_value=(True, None)),
        patch(f"{module}.ensure_total_readout_time", return_value=(True, None)),
        patch(f"{module}.qsiprep_filter", side_effect=_PastTheGuard),
    ):
        try:
            run_qsiprep(str(tmp_path), SID, logger=logging.getLogger(__name__))
        except PreprocessError as exc:
            assert "already exists" in str(exc)
            return True
        except _PastTheGuard:
            return False
    raise AssertionError("run_qsiprep returned without reaching its next step")


def preflight_case(tmp_path: Path, junk: bool) -> bool:
    """``True`` if preflight reports the folder as an existing output."""
    from tit.pre.preflight import _single_path_output

    folder = tmp_path / "derivatives" / "fastsurfer" / f"sub-{SID}"
    folder.mkdir(parents=True)
    if junk:
        _junk(folder)
    return bool(_single_path_output(str(tmp_path), SID, "fastsurfer", folder))


def initializer_case(tmp_path: Path, junk: bool) -> bool:
    """``True`` if the folder counts as holding project data."""
    from tit.project_init.initializer import has_project_data_or_markers

    tmp_path.mkdir(parents=True)
    if junk:
        _junk(tmp_path, "scan.nii.gz", b"x")
        _junk(tmp_path / "derivatives")
        (tmp_path / "sourcedata" / "__MACOSX").mkdir(parents=True)
        (tmp_path / "sourcedata" / "__MACOSX" / "x.nii").write_bytes(b"x")
        (tmp_path / "sourcedata" / "._x.dcm").write_bytes(b"x")
    return has_project_data_or_markers(tmp_path)


def plan_route_case(tmp_path: Path, junk: bool) -> bool:
    """``True`` if the simulation planner says it will overwrite the folder."""
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    from tests.test_jobs_routes import seed_head_model
    from tit.server.app import create_app
    from tit.server.settings import ServerSettings

    tmp_path.mkdir(parents=True)
    seed_head_model(tmp_path, SID)
    pm = get_path_manager(str(tmp_path))
    sim = Path(pm.simulation(SID, "m1"))
    sim.mkdir(parents=True)
    if junk:
        _junk(sim)
    config = {
        "subject_id": SID,
        "montages": [
            {
                "_type": "Montage",
                "name": "m1",
                "mode": "net",
                "electrode_pairs": [["E1", "E2"], ["E3", "E4"]],
                "eeg_net": "GSN-HydroCel-185.csv",
            }
        ],
    }
    client = TestClient(
        create_app(ServerSettings(project_dir=str(tmp_path), token="t")),
        base_url="http://127.0.0.1:8765",
    )
    resp = client.post(
        "/api/plan/sim",
        json={"config": config, "subject_ids": [SID]},
        headers={"Authorization": "Bearer t"},
    )
    assert resp.status_code == 200, resp.text
    [job] = resp.json()["jobs"]
    assert job["exists"] == job["will_overwrite"]
    return job["will_overwrite"]


EMPTY = [charm_case, qsiprep_case, preflight_case, initializer_case, plan_route_case]


@pytest.mark.parametrize("case", EMPTY, ids=[c.__name__ for c in EMPTY])
def test_a_folder_of_only_junk_counts_as_empty(case, tmp_path):
    assert case(tmp_path / "empty", False) is False
    assert case(tmp_path / "junk", True) is False
