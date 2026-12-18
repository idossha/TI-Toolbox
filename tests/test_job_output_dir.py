"""``GET /api/jobs/{id}`` names the one folder a job's results live in (``output_dir``).

What this pins (2026-10-22)
    The desktop's folder buttons (the run pages' Terminal pane, the Jobs page) opened
    ``code/ti-toolbox/jobs/<id>/``, the job's own bookkeeping record, whenever the job had
    registered no artifact yet, which is the whole time a simulation or a search runs; and a
    finished simulation or flex-search, whose first artifact is the run folder itself, opened that
    folder's parent. The server now answers with the folder: the ``dir`` artifact the runner
    registered, else the folder the plan route names for the job's own spec, else the directory
    of its first registered file.

What this also pins (2026-12-17)
    ``GET /api/jobs/{id}/artifacts`` (the job page's Artifacts tab) lists that same folder. It
    used to read only the registered artifacts, so a pre-processing stage, which registers
    nothing, said "This job has written no outputs" beside a folder button that opened the
    outputs: a tissue analysis on sub-LA in Dataset 000 wrote 15 files and listed none. A job
    with no single folder (two montages) still lists the folder of what it registered. Hidden
    files (``.DS_Store``, ``._*``) are not listed.

Where the expectations come from
    The folders are ``PathManager``'s (``simulation``, ``flex_search_run``, ``ex_search_run``,
    ``m2m``), the runners' own artifact events (``tit/sim/__main__.py`` registers
    ``Simulations/<montage>`` as a ``dir`` first, ``tit/opt/ex/__main__.py`` registers
    ``final_output.csv`` and ``run_config.json`` inside the run folder), and, for an analysis, the
    answer ``POST /api/plan/analyzer`` gives for the same config (the resolver the Analyzer page
    uses). Nothing is typed as a path string. The listed files are the ones each test writes;
    the pre-processing stage folders are ``PathManager``'s, and the tissue job's record is the
    real one's ``spec.json``/``status.json`` with the host measurements left out.

Run: .venv/bin/python -m pytest tests/test_job_output_dir.py -q -p no:cacheprovider
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from tit.config_io import serialize_config  # noqa: E402
from tit.jobs import bootstrap  # noqa: E402
from tit.jobs.manager import JobManager  # noqa: E402
from tit.jobs.spec import Cost  # noqa: E402
from tit.opt.config import FlexConfig  # noqa: E402
from tit.paths import get_path_manager, reset_path_manager  # noqa: E402
from tit.server.app import create_app  # noqa: E402
from tit.server.settings import ServerSettings  # noqa: E402

TOKEN = "test-token-output-dir"
BASE = "http://127.0.0.1:8765"
BEARER = {"Authorization": f"Bearer {TOKEN}"}
SUBJECT = "ernie"


@pytest.fixture()
def project(tmp_path: Path):
    reset_path_manager()
    (tmp_path / "dataset_description.json").write_text("{}")
    pm = get_path_manager(str(tmp_path))
    yield pm
    bootstrap.reset_manager()
    reset_path_manager()


@pytest.fixture()
def manager(project) -> JobManager:
    """A manager that is never started: a submitted job stays queued, like a job that has not
    reported anything yet."""
    manager = JobManager(
        project.project_dir,
        runner_cwd=project.project_dir,
        budget=Cost(cpus=8, mem_gb=64),
    )
    bootstrap.set_manager_for_testing(manager)
    return manager


@pytest.fixture()
def client(project, manager) -> TestClient:
    settings = ServerSettings(project_dir=project.project_dir, token=TOKEN)
    return TestClient(create_app(settings), base_url=BASE)


def _register(manager: JobManager, job_id: str, *artifacts: dict) -> None:
    """The runner's artifact events, applied as the manager applies them while polling."""
    with manager._lock:
        manager._apply_events(
            job_id,
            manager._status[job_id],
            [{"type": "artifact", **artifact} for artifact in artifacts],
        )


def _output_dir(client: TestClient, job_id: str) -> str | None:
    response = client.get(f"/api/jobs/{job_id}", headers=BEARER)
    assert response.status_code == 200
    return response.json()["output_dir"]


def _montage(name: str) -> dict:
    return {
        "_type": "Montage",
        "name": name,
        "mode": "net",
        "electrode_pairs": [["E1", "E2"], ["E3", "E4"]],
        "eeg_net": "GSN-HydroCel-185.csv",
    }


def _sim(manager: JobManager, *names: str) -> str:
    config = {
        "subject_id": SUBJECT,
        "montages": [_montage(name) for name in names],
        "output_fields": ["TI_max"],
    }
    return manager.submit("sim", config, [SUBJECT])["id"]


def _flex(manager: JobManager, **overrides) -> str:
    config = serialize_config(
        FlexConfig(
            subject_id=SUBJECT,
            goal="mean",
            postproc="max_TI",
            current_mA=1.0,
            electrode=FlexConfig.ElectrodeConfig(),
            roi=FlexConfig.SphericalROI(x=0.0, y=0.0, z=0.0, radius=10.0),
            **overrides,
        )
    )
    return manager.submit("flex", config, [SUBJECT])["id"]


def _ex(manager: JobManager, **overrides) -> str:
    config = {
        "subject_id": SUBJECT,
        "leadfield_hdf": "leadfield.hdf5",
        "roi_name": "target.csv",
        "electrodes": {
            "_type": "PoolElectrodes",
            "electrodes": ["E1", "E2", "E3", "E4"],
        },
        "total_current": 2.0,
        "current_step": 1.0,
        **overrides,
    }
    return manager.submit("ex", config, [SUBJECT])["id"]


# --------------------------------------------------------------------------------------------
# simulation
# --------------------------------------------------------------------------------------------


def test_a_running_simulation_answers_with_its_montage_folder(
    client: TestClient, manager: JobManager, project
) -> None:
    """Before the runner has registered anything, the plan names the folder."""
    job_id = _sim(manager, "L_Insula")
    folder = Path(project.simulation(SUBJECT, "L_Insula"))
    folder.mkdir(parents=True)
    assert _output_dir(client, job_id) == str(folder)


def test_a_simulation_whose_folder_does_not_exist_yet_answers_null(
    client: TestClient, manager: JobManager, project
) -> None:
    """A queued job has created nothing; the button must not point at a folder that is not there."""
    job_id = _sim(manager, "L_Insula")
    assert not os.path.exists(project.simulation(SUBJECT, "L_Insula"))
    assert _output_dir(client, job_id) is None


def test_a_finished_simulation_answers_with_the_folder_it_registered_not_its_parent(
    client: TestClient, manager: JobManager, project
) -> None:
    """The runner registers ``Simulations/<montage>`` as a ``dir``, then the mesh inside it."""
    job_id = _sim(manager, "L_Insula")
    folder = Path(project.simulation(SUBJECT, "L_Insula"))
    mesh = Path(project.ti_mesh(SUBJECT, "L_Insula"))
    mesh.parent.mkdir(parents=True)
    mesh.write_bytes(b"")
    _register(
        manager,
        job_id,
        {"path": str(folder), "kind": "dir", "label": "L_Insula"},
        {"path": str(mesh), "kind": "mesh", "label": "L_Insula"},
    )
    assert _output_dir(client, job_id) == str(folder)


def test_a_simulation_of_two_montages_has_no_single_folder(
    client: TestClient, manager: JobManager, project
) -> None:
    job_id = _sim(manager, "L_Insula", "R_Insula")
    for name in ("L_Insula", "R_Insula"):
        Path(project.simulation(SUBJECT, name)).mkdir(parents=True)
    assert _output_dir(client, job_id) is None
    _register(
        manager,
        job_id,
        *(
            {"path": project.simulation(SUBJECT, name), "kind": "dir", "label": name}
            for name in ("L_Insula", "R_Insula")
        ),
    )
    assert _output_dir(client, job_id) is None


# --------------------------------------------------------------------------------------------
# optimisation searches
# --------------------------------------------------------------------------------------------


def test_a_flex_search_with_a_named_folder_answers_before_it_registers_anything(
    client: TestClient, manager: JobManager, project
) -> None:
    run = Path(project.flex_search_run(SUBJECT, "insula_run"))
    job_id = _flex(manager, output_folder=str(run))
    assert _output_dir(client, job_id) is None  # the runner has not created it
    run.mkdir(parents=True)
    assert _output_dir(client, job_id) == str(run)


def test_a_flex_search_that_leaves_the_name_to_the_runner_answers_once_it_registers_it(
    client: TestClient, manager: JobManager, project
) -> None:
    """The plan only previews a timestamp for it, so the plan is not asked."""
    job_id = _flex(manager)
    Path(project.flex_search(SUBJECT)).mkdir(parents=True)
    assert _output_dir(client, job_id) is None
    run = Path(project.flex_search_run(SUBJECT, "20261022_101500"))
    run.mkdir(parents=True)
    assert _output_dir(client, job_id) is None
    _register(
        manager, job_id, {"path": str(run), "kind": "dir", "label": "output_folder"}
    )
    assert _output_dir(client, job_id) == str(run)


def test_an_ex_search_answers_with_the_directory_of_its_results(
    client: TestClient, manager: JobManager, project
) -> None:
    """``tit/opt/ex/__main__.py`` registers ``final_output.csv`` and ``run_config.json``."""
    job_id = _ex(manager)
    assert _output_dir(client, job_id) is None
    run = Path(project.ex_search_run(SUBJECT, "20261022_101500"))
    run.mkdir(parents=True)
    _register(
        manager,
        job_id,
        {"path": str(run / "final_output.csv"), "kind": "csv", "label": "results"},
        {"path": str(run / "run_config.json"), "kind": "json", "label": "config"},
    )
    assert _output_dir(client, job_id) == str(run)


def test_an_ex_search_with_a_run_name_answers_while_it_runs(
    client: TestClient, manager: JobManager, project
) -> None:
    job_id = _ex(manager, run_name="insula_run")
    run = Path(project.ex_search_run(SUBJECT, "insula_run"))
    run.mkdir(parents=True)
    assert _output_dir(client, job_id) == str(run)


# --------------------------------------------------------------------------------------------
# analysis, pre-processing
# --------------------------------------------------------------------------------------------


def test_an_analysis_answers_with_the_folder_the_plan_route_names(
    client: TestClient, manager: JobManager, project
) -> None:
    """The analysis folder, not the folder of whichever file the runner registered first."""
    config = {
        "subject_id": SUBJECT,
        "simulation": "L_Insula",
        "space": "mesh",
        "analysis_type": "spherical",
        "center": [1.0, 2.0, 3.0],
        "radius": 5.0,
    }
    job_id = manager.submit("analyzer", config, [SUBJECT])["id"]
    planned = client.post(
        "/api/plan/analyzer",
        json={"config": config, "subject_ids": [SUBJECT]},
        headers=BEARER,
    ).json()["jobs"]
    (folder,) = [job["output_dir"] for job in planned]
    assert "Analyses" in folder
    Path(folder, "figures").mkdir(parents=True)
    _register(
        manager,
        job_id,
        {"path": f"{folder}/figures/histogram.pdf", "kind": "pdf"},
        {"path": f"{folder}/results.csv", "kind": "csv"},
    )
    assert _output_dir(client, job_id) == folder


def test_a_pre_processing_stage_answers_with_its_subjects_stage_folder(
    client: TestClient, manager: JobManager, project
) -> None:
    from tit.jobs.plans import plan_preprocessing
    from tit.pre.config import PreprocessConfig

    (charm,) = plan_preprocessing(
        PreprocessConfig(subject_ids=[SUBJECT], create_m2m=True), [SUBJECT]
    )
    job_id = manager.submit(charm.kind, charm.config, charm.subject_ids)["id"]
    assert _output_dir(client, job_id) is None  # charm has not created m2m_<id> yet
    Path(project.m2m(SUBJECT)).mkdir(parents=True)
    assert _output_dir(client, job_id) == project.m2m(SUBJECT)


# --------------------------------------------------------------------------------------------
# the Artifacts tab lists the same folder
# --------------------------------------------------------------------------------------------


def _artifacts(client: TestClient, job_id: str) -> dict:
    response = client.get(f"/api/jobs/{job_id}/artifacts", headers=BEARER)
    assert response.status_code == 200
    return response.json()


#: The tissue-analysis job whose Artifacts tab was empty (Dataset 000, sub-LA, 2026-12-17): one
#: stage of a pre-processing group, as its ``spec.json`` and ``status.json`` hold it. It succeeded
#: and registered no artifact, as no pre-processing stage but charm's report does.
_TISSUE_CONFIG = {
    "bids_filters": None,
    "charm_options": None,
    "charm_threads": None,
    "convert_dicom": False,
    "create_m2m": False,
    "extract_dti": False,
    "fastsurfer_threads": None,
    "freesurfer_recon_all": True,
    "freesurfer_subregions": ["thalamus", "hippo-amygdala"],
    "freesurfer_threads": None,
    "project_dir": "/mnt/000",
    "qsi_recon_config": None,
    "qsiprep_config": None,
    "replace_existing_outputs": False,
    "run_fastsurfer": False,
    "run_freesurfer": False,
    "run_qsiprep": False,
    "run_qsirecon": False,
    "run_tissue_analysis": True,
    "skip_existing_outputs": True,
    "subject_ids": ["LA"],
}
_TISSUE_SPEC = {
    "after": [],
    "config": _TISSUE_CONFIG,
    "cost": {"cpus": 2, "mem_gb": 6},
    "created_at": "2026-12-18T04:39:56.793193+00:00",
    "created_by": "gui",
    "env": {},
    "group_id": "69ca9ebe37e94acc",
    "id": "ab19b05398964458",
    "kind": "pre",
    "locks": ["subject:LA:stage:tissue:write"],
    "overwrite": False,
    "subject_ids": ["LA"],
    "tags": ["G3", "tissue"],
}
_TISSUE_STATUS = {
    "artifacts": [],
    "created_at": "2026-12-18T04:39:56.793193+00:00",
    "created_by": "gui",
    "error": None,
    "exit_code": 0,
    "finished_at": "2026-12-18T04:40:44.730392+00:00",
    "group_id": "69ca9ebe37e94acc",
    "id": "ab19b05398964458",
    "kind": "pre",
    "progress": {"i": 0, "n": 0, "pct": 0.0, "stage": "Tissue analysis"},
    "started_at": "2026-12-18T04:40:22.025290+00:00",
    "state": "succeeded",
    "subject_ids": ["LA"],
    "waiting_on": [],
}


def test_a_tissue_analysis_that_registered_nothing_lists_every_file_in_its_folder(
    client: TestClient, manager: JobManager, project
) -> None:
    """Whatever the tissue folder holds is listed, by what is on disk, never by expected names;
    the ``.DS_Store`` Finder left in the real folder, and other hidden files, are not.
    """
    import json

    record = Path(project.project_dir, "code", "ti-toolbox", "jobs", _TISSUE_SPEC["id"])
    record.mkdir(parents=True)
    (record / "spec.json").write_text(json.dumps(_TISSUE_SPEC))
    (record / "status.json").write_text(json.dumps(_TISSUE_STATUS))
    manager._load_existing()  # what a server start reads from the store

    folder = Path(project.tissue_analysis_output("LA"))
    written = [
        "bone_analysis/bone_analysis.txt",
        "tissue_analysis.json",
        "tissue_thickness.png",
    ]
    hidden = [".DS_Store", "._tissue_thickness.png", ".cache/thumbnail.png"]
    for name in written + hidden:
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(b"x" * 7)

    body = _artifacts(client, _TISSUE_SPEC["id"])
    assert body["folder"] == str(folder)
    assert [f["label"] for f in body["files"]] == written
    assert all(f["bytes"] == 7 for f in body["files"])


def test_every_pre_processing_stage_of_a_group_lists_the_folder_it_writes(
    client: TestClient, manager: JobManager, project
) -> None:
    """Tissue analysis beside DICOM conversion, charm, FastSurfer, recon-all, QSIPrep, QSIRecon
    and DTI: each stage job lists its own folder, so none of them reads as having written nothing.
    Conversion writes ``anat/``, ``dwi/`` and ``fmap/``, so its folder is the subject's.
    """
    from tit.jobs.plans import plan_preprocessing
    from tit.pre.config import PreprocessConfig

    recon = Path(project.qsirecon(), "derivatives", "qsirecon-DSI", f"sub-{SUBJECT}")
    folders = {
        "G1": Path(project.bids_subject(SUBJECT)),
        "G2a": Path(project.m2m(SUBJECT)),
        "G2b": Path(project.fastsurfer_subject(SUBJECT)),
        "G2c": Path(project.freesurfer_subject(SUBJECT)),
        "G3": Path(project.tissue_analysis_output(SUBJECT)),
        "G4": Path(project.qsiprep_subject(SUBJECT)),
        "G5": recon,
        "G6": Path(project.m2m(SUBJECT)),
    }
    planned = plan_preprocessing(
        PreprocessConfig(
            subject_ids=[SUBJECT],
            convert_dicom=True,
            create_m2m=True,
            run_fastsurfer=True,
            run_freesurfer=True,
            run_tissue_analysis=True,
            run_qsiprep=True,
            run_qsirecon=True,
            extract_dti=True,
        ),
        [SUBJECT],
    )
    assert sorted(job.tags[0] for job in planned) == sorted(folders)
    written = {
        "G1": "dwi/sub-ernie_dwi.nii.gz",
        "G2a": "ernie.msh",
        "G2b": "mri/aparc.DKTatlas+aseg.deep.mgz",
        "G2c": "surf/lh.pial",
        "G3": "tissue_analysis.json",
        "G4": "dwi/sub-ernie_desc-preproc_dwi.nii.gz",
        "G5": "dwi/sub-ernie_model-tensor_dwimap.nii.gz",
        "G6": "DTI_coregT1_tensor.nii.gz",
    }
    for stage, name in written.items():
        (folders[stage] / name).parent.mkdir(parents=True, exist_ok=True)
        (folders[stage] / name).write_bytes(b"x")

    for job in planned:
        stage = job.tags[0]
        job_id = manager.submit(job.kind, job.config, job.subject_ids, tags=job.tags)[
            "id"
        ]
        body = _artifacts(client, job_id)
        assert body["folder"] == str(folders[stage]), stage
        assert written[stage] in [f["label"] for f in body["files"]], stage


def test_a_simulation_of_two_montages_still_lists_the_first_folder_it_registered(
    client: TestClient, manager: JobManager, project
) -> None:
    """No single folder to open, but the tab keeps listing what the runner reported."""
    job_id = _sim(manager, "L_Insula", "R_Insula")
    first = Path(project.simulation(SUBJECT, "L_Insula"))
    second = Path(project.simulation(SUBJECT, "R_Insula"))
    for folder in (first, second):
        folder.mkdir(parents=True)
        (folder / "field.msh").write_bytes(b"x")
    _register(
        manager,
        job_id,
        {"path": str(first), "kind": "dir"},
        {"path": str(second), "kind": "dir"},
    )
    assert _output_dir(client, job_id) is None
    body = _artifacts(client, job_id)
    assert body["folder"] == str(first)
    assert [f["label"] for f in body["files"]] == ["field.msh"]


def test_a_group_analysis_named_by_its_start_time_lists_the_folder_of_its_summary(
    client: TestClient, manager: JobManager, project
) -> None:
    """Without ``output_dir`` the plan can only preview a folder stamped now, which never exists
    for a run that started earlier; the summary the runner registered says where it wrote.
    """
    config = {
        "mode": "group",
        "subject_id": None,
        "subject_ids": ["001", "002"],
        "simulation": "M1",
        "analysis_type": "spherical",
        "center": [1.0, 2.0, 3.0],
        "radius": 5.0,
        "coordinate_space": "mni",
    }
    job_id = manager.submit("analyzer", config, ["001", "002"])["id"]
    folder = Path(project.project_dir, "derivatives", "ti-toolbox", "group_analysis")
    folder = folder / "M1_20261217_090000"
    folder.mkdir(parents=True)
    (folder / "group_summary.csv").write_text("subject,mean\n")
    (folder / "group_comparison.pdf").write_bytes(b"%PDF")
    _register(
        manager,
        job_id,
        {"path": str(folder / "group_summary.csv"), "kind": "csv"},
        {"path": str(folder / "group_comparison.pdf"), "kind": "pdf"},
    )
    body = _artifacts(client, job_id)
    assert body["folder"] == str(folder)
    assert [f["label"] for f in body["files"]] == [
        "group_comparison.pdf",
        "group_summary.csv",
    ]


# --------------------------------------------------------------------------------------------
# never outside the project
# --------------------------------------------------------------------------------------------


def test_a_folder_outside_the_project_is_never_answered(
    client: TestClient, manager: JobManager, project, tmp_path_factory
) -> None:
    outside = tmp_path_factory.mktemp("elsewhere")
    job_id = _sim(manager, "L_Insula")
    _register(manager, job_id, {"path": str(outside), "kind": "dir"})
    assert _output_dir(client, job_id) is None

    other = _sim(manager, "R_Insula")
    _register(manager, other, {"path": str(outside / "mesh.msh"), "kind": "mesh"})
    assert _output_dir(client, other) is None


def test_the_field_is_declared_in_the_contract(client: TestClient) -> None:
    yaml = pytest.importorskip("yaml")
    contract = yaml.safe_load(
        (Path(__file__).resolve().parents[1] / "contracts" / "openapi.yaml").read_text()
    )
    detail = contract["components"]["schemas"]["JobDetail"]
    assert detail["properties"]["output_dir"]["type"] == ["string", "null"]
    assert "output_dir" not in detail["required"]
