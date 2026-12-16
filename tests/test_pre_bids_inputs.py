"""Pre-processing reads its raw inputs through tit.bids, everywhere, with one choice.

What it pins: several T1w and no ``bids_filters`` stop a run before anything runs, on
both surfaces (``run_pipeline`` and the server's job check), naming the candidates; a
filter makes the same choice for charm, the input check, the plan and QSIPrep; QSIPrep
gets a ``--bids-filter-file`` exactly when it needs one; DWI and fieldmaps are found in
session folders with inherited sidecars, and a repaired sidecar is written beside the
image, never into the shared one. Plain projects behave as before (the rest of
tests/test_pre_*.py).

Every tree is authored in ``tmp_path``; expected files are the ones written. External
commands are stubbed (charm, Docker). Reproduce:
``.venv/bin/python -m pytest tests/test_pre_bids_inputs.py -q``; the resolver itself is
tested in tests/test_bids.py. 2026-12-15.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

pytest.importorskip("bids", reason="pybids is not installed")

from tit.paths import get_path_manager, reset_path_manager  # noqa: E402
from tit.pre.preflight import find_missing_preprocessing_inputs  # noqa: E402
from tit.pre.utils import PreprocessError  # noqa: E402

TWO_SESSIONS = (
    "sub-01/ses-01/anat/sub-01_ses-01_T1w.nii.gz",
    "sub-01/ses-02/anat/sub-01_ses-02_T1w.nii.gz",
)
PICK_02 = {"t1w": {"session": "02"}}


def make(root: Path, *rels: str) -> list[Path]:
    out = []
    for rel in rels:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"")
        out.append(path)
    return out


@pytest.fixture
def project(tmp_path):
    reset_path_manager()
    get_path_manager(str(tmp_path))
    yield tmp_path
    reset_path_manager()


@pytest.fixture
def licensed():
    with patch("tit.surfer_settings.freesurfer_license_status") as status:
        status.return_value = {"configured": True}
        yield


# -- the input check ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "flag", ["create_m2m", "run_fastsurfer", "run_freesurfer", "run_qsiprep"]
)
def test_ambiguous_t1w_is_a_problem_naming_the_candidates(project, licensed, flag):
    make(project, *TWO_SESSIONS)
    problems = find_missing_preprocessing_inputs(str(project), ["01"], **{flag: True})
    messages = " ".join(p.message for p in problems)
    for name in TWO_SESSIONS:
        assert name in messages
    chosen = find_missing_preprocessing_inputs(
        str(project), ["01"], bids_filters=PICK_02, **{flag: True}
    )
    assert not [p for p in chosen if "T1w" in p.message]


def test_dti_checks_the_raw_t1w_choice_too(project):
    make(project, *TWO_SESSIONS)
    problems = find_missing_preprocessing_inputs(str(project), ["01"], extract_dti=True)
    assert any(TWO_SESSIONS[0] in p.message for p in problems)


def test_charm_also_needs_one_t2w(project):
    make(
        project,
        "sub-01/anat/sub-01_T1w.nii.gz",
        "sub-01/anat/sub-01_acq-a_T2w.nii.gz",
        "sub-01/anat/sub-01_acq-b_T2w.nii.gz",
    )
    (problem,) = find_missing_preprocessing_inputs(
        str(project), ["01"], create_m2m=True
    )
    assert "2 T2w images" in problem.message
    # FastSurfer reads no T2w.
    assert not find_missing_preprocessing_inputs(
        str(project), ["01"], run_fastsurfer=True
    )
    assert not find_missing_preprocessing_inputs(
        str(project),
        ["01"],
        create_m2m=True,
        bids_filters={"t2w": {"acquisition": "b"}},
    )


def test_a_filter_that_matches_nothing_is_reported(project):
    make(project, "sub-01/anat/sub-01_T1w.nii.gz")
    (problem,) = find_missing_preprocessing_inputs(
        str(project), ["01"], create_m2m=True, bids_filters=PICK_02
    )
    assert "matches bids_filters.t1w" in problem.message


def test_one_filter_applies_to_every_subject(project):
    make(
        project,
        *TWO_SESSIONS,
        "sub-02/ses-02/anat/sub-02_ses-02_T1w.nii.gz",
        "sub-03/anat/sub-03_T1w.nii.gz",
    )
    problems = find_missing_preprocessing_inputs(
        str(project), ["01", "02", "03"], create_m2m=True, bids_filters=PICK_02
    )
    assert [p.subject_id for p in problems] == ["03"]


def test_server_job_check_reads_the_configs_filter(project):
    from tit.jobs.preflight import preflight

    make(project, *TWO_SESSIONS)
    config = {"subject_ids": ["01"], "create_m2m": True}
    (missing,) = preflight("pre", config, str(project))
    assert TWO_SESSIONS[1] in missing.how_to_fix
    assert preflight("pre", {**config, "bids_filters": PICK_02}, str(project)) == []


def test_freesurfer_submit_check_reads_the_configs_filter(project, licensed):
    from fastapi import HTTPException

    from tit.server.routes.jobs import _check_freesurfer_inputs

    make(project, *TWO_SESSIONS)
    config = {"subject_ids": ["01"], "run_freesurfer": True}
    with pytest.raises(HTTPException) as err:
        _check_freesurfer_inputs("pre", config, ["01"])
    assert "2 T1w images" in err.value.detail
    _check_freesurfer_inputs("pre", {**config, "bids_filters": PICK_02}, ["01"])


# -- run_pipeline -------------------------------------------------------------------------


def test_run_pipeline_stops_before_anything_runs(project):
    from tit.pre.structural import run_pipeline

    make(project, *TWO_SESSIONS)
    with patch("tit.pre.structural.run_charm") as charm:
        with pytest.raises(PreprocessError, match="2 T1w images"):
            run_pipeline(["01"], create_m2m=True)
    charm.assert_not_called()
    assert not (project / "derivatives").exists()


def test_run_pipeline_gives_charm_the_filtered_t1w(project):
    from tit.pre.structural import run_pipeline
    from tit.pre.utils import _find_anat_files

    _, ses2 = make(project, *TWO_SESSIONS)
    seen = {}

    def fake_charm(project_dir, sid, *, bids_filters=None, **_):
        seen["t1"], seen["t2"] = _find_anat_files(sid, bids_filters)

    with (
        patch("tit.pre.structural.run_charm", side_effect=fake_charm),
        patch("tit.pre.structural.run_subject_atlas"),
    ):
        assert run_pipeline(["01"], create_m2m=True, bids_filters=PICK_02) == 0
    assert seen == {"t1": ses2.absolute(), "t2": None}


def test_run_pipeline_refuses_a_malformed_filter(project):
    from tit.pre.structural import run_pipeline

    with pytest.raises(PreprocessError, match="flair"):
        run_pipeline(["01"], create_m2m=True, bids_filters={"flair": {}})


def test_find_anat_files_raises_preprocess_error_on_ambiguity(project):
    from tit.pre.utils import _find_anat_files

    make(project, *TWO_SESSIONS)
    with pytest.raises(PreprocessError, match="2 T1w images"):
        _find_anat_files("01")


# -- the config ---------------------------------------------------------------------------


def test_config_validates_and_round_trips_bids_filters():
    from tit.config_io import deserialize_config, serialize_config
    from tit.pre.config import PreprocessConfig

    filters = {"t1w": {"session": "01", "acquisition": None}, "dwi": {"run": [1, 2]}}
    config = PreprocessConfig(subject_ids=["01"], bids_filters=filters)
    data = json.loads(json.dumps(serialize_config(config)))
    assert deserialize_config(PreprocessConfig, data).bids_filters == filters
    assert PreprocessConfig(subject_ids=["01"]).bids_filters is None
    with pytest.raises(ValueError, match="sess"):
        PreprocessConfig(subject_ids=["01"], bids_filters={"t1w": {"sess": "01"}})


def test_cli_passes_bids_filters_to_run_pipeline(tmp_path):
    from tit.pre import __main__ as cli

    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {
                "project_dir": str(tmp_path),
                "subject_ids": ["01"],
                "bids_filters": PICK_02,
            }
        )
    )
    try:
        with (
            patch.object(cli.sys, "argv", ["tit.pre", str(path)]),
            patch.object(cli, "run_pipeline", return_value=0) as pipeline,
            patch.object(cli.sys, "exit"),
            patch("tit.logger.add_stream_handler"),
        ):
            cli.main()
    finally:
        reset_path_manager()
    assert pipeline.call_args.kwargs["bids_filters"] == PICK_02


# -- the plan -----------------------------------------------------------------------------


def test_plan_lists_every_candidate_and_the_selection(project):
    from fastapi.testclient import TestClient

    from tit.server.app import create_app
    from tit.server.settings import ServerSettings

    make(project, *TWO_SESSIONS, "sub-01/ses-01/anat/sub-01_ses-01_acq-x_T2w.nii.gz")
    make(project, "sub-02/anat/sub-02_T1w.nii.gz")
    client = TestClient(
        create_app(ServerSettings(project_dir=str(project), token="t")),
        base_url="http://127.0.0.1:8765",
    )

    def plan(**config):
        resp = client.post(
            "/api/plan/pre",
            json={"config": {"subject_ids": ["01", "02"], **config}},
            headers={"Authorization": "Bearer t"},
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        return body, {(r["subject"], r["scan"]): r for r in body["resolved"]["inputs"]}

    _, rows = plan(create_m2m=True)
    assert set(rows) == {("01", "T1w"), ("01", "T2w"), ("02", "T1w"), ("02", "T2w")}
    both = [
        {"path": TWO_SESSIONS[0], "entities": {"session": "01"}},
        {"path": TWO_SESSIONS[1], "entities": {"session": "02"}},
    ]
    assert rows["01", "T1w"] == {
        "subject": "01",
        "scan": "T1w",
        "selected": None,
        "candidates": both,
    }
    t2w = "sub-01/ses-01/anat/sub-01_ses-01_acq-x_T2w.nii.gz"
    assert rows["01", "T2w"]["candidates"] == [
        {"path": t2w, "entities": {"acquisition": "x", "session": "01"}}
    ]
    assert rows["01", "T2w"]["selected"] == t2w
    assert rows["02", "T1w"]["selected"] == "sub-02/anat/sub-02_T1w.nii.gz"
    assert rows["02", "T2w"]["candidates"] == []

    # The filter moves `selected`, never the candidate list; a subject it matches
    # nothing for is a readable warning, not an error status.
    body, rows = plan(create_m2m=True, bids_filters=PICK_02)
    assert rows["01", "T1w"]["selected"] == TWO_SESSIONS[1]
    assert rows["01", "T1w"]["candidates"] == both
    assert rows["02", "T1w"]["selected"] is None
    assert any("sub-02" in w and "bids_filters.t1w" in w for w in body["warnings"])

    _, rows = plan(run_qsirecon=True)
    assert rows == {}  # QSIRecon reads no raw anatomy


# -- QSIPrep and DWI ----------------------------------------------------------------------


def test_qsiprep_gets_a_filter_pinning_the_chosen_t1w(project):
    from tit.pre.qsi.qsiprep import run_qsiprep

    make(
        project,
        "sub-01/anat/sub-01_T1w.nii.gz",
        "sub-01/anat/sub-01_acq-fast_T1w.nii.gz",
    )
    mod = "tit.pre.qsi.qsiprep"
    with (
        patch(f"{mod}.validate_dood_environment", return_value=(True, None)),
        patch(f"{mod}.validate_bids_dwi", return_value=(True, None)),
        patch(f"{mod}.validate_qsiprep_output", return_value=(True, None)),
        patch(f"{mod}.pull_image_if_needed", return_value=True),
        patch(f"{mod}.DockerCommandBuilder") as builder,
    ):
        build = builder.return_value.build_qsiprep_cmd
        build.return_value = ["docker"]
        runner = MagicMock()
        runner.run.return_value = 0
        run_qsiprep(str(project), "01", logger=MagicMock(), runner=runner)
        assert build.call_args.args[0].bids_filter == {"t1w": {"acquisition": None}}

        (project / "sub-01/anat/sub-01_acq-fast_T1w.nii.gz").unlink()
        run_qsiprep(str(project), "01", logger=MagicMock(), runner=runner)
        assert build.call_args.args[0].bids_filter is None


def test_docker_command_carries_the_filter_file_only_when_set(tmp_path):
    from tit.pre.qsi.config import QSIPrepConfig
    from tit.pre.qsi.docker_builder import DockerCommandBuilder

    mod = "tit.pre.qsi.docker_builder"
    pin = {"t1w": {"session": "02", "acquisition": None}}
    with (
        patch(f"{mod}.get_host_project_dir", return_value="/host/somewhere/else"),
        patch(f"{mod}.get_inherited_dood_resources", return_value=(4, 16)),
    ):
        builder = DockerCommandBuilder(str(tmp_path))
        assert "--bids-filter-file" not in builder.build_qsiprep_cmd(
            QSIPrepConfig(subject_id="01")
        )
        cmd = builder.build_qsiprep_cmd(QSIPrepConfig(subject_id="01", bids_filter=pin))
    inside = cmd[cmd.index("--bids-filter-file") + 1]
    # The project is /data in the sibling, whatever the host path is.
    assert inside == "/data/.qsiprep_bids_filter_sub-01.json"
    assert json.loads((tmp_path / Path(inside).name).read_text()) == pin
    assert cmd.index("--bids-filter-file") > cmd.index("participant")


def test_dwi_in_a_session_with_inherited_gradients_validates(project, write_dwi):
    from tit.pre.qsi.utils import validate_bids_dwi

    dwi_dir = project / "sub-01/ses-1/dwi"
    write_dwi(dwi_dir, "sub-01_ses-1_dwi")
    for ext in ("bval", "bvec"):
        (dwi_dir / f"sub-01_ses-1_dwi.{ext}").rename(project / f"dwi.{ext}")
    assert validate_bids_dwi(str(project), "01", MagicMock()) == (True, None)
    ok, error = validate_bids_dwi(
        str(project), "01", MagicMock(), bids_filters={"dwi": {"session": "2"}}
    )
    assert not ok and "matches bids_filters.dwi" in error


def test_readout_time_repair_never_edits_an_inherited_sidecar(project, write_dwi):
    from tit.pre.qsi.utils import ensure_total_readout_time

    dwi_dir = project / "sub-01/ses-1/dwi"
    write_dwi(dwi_dir, "sub-01_ses-1_dwi", sidecar={})
    shared = project / "sub-01/sub-01_dwi.json"
    shared.write_text(json.dumps({"PhaseEncodingDirection": "j-"}))
    before = shared.read_bytes()

    ok, error = ensure_total_readout_time(str(project), "01", logger=MagicMock())

    assert (ok, error) == (True, None)
    assert shared.read_bytes() == before
    own = json.loads((dwi_dir / "sub-01_ses-1_dwi.json").read_text())
    assert set(own) == {"TotalReadoutTime"}


def test_fieldmap_in_a_session_is_wired_with_the_session_path(project, write_dwi):
    from tests.test_pre_qsi_sdc import _nifti
    from tit.pre.qsi.utils import plan_distortion_correction

    write_dwi(project / "sub-01/ses-1/dwi", "sub-01_ses-1_dwi")
    write_dwi(project / "sub-01/ses-2/dwi", "sub-01_ses-2_dwi")
    fmap = _nifti(
        project / "sub-01/ses-1/fmap/sub-01_ses-1_acq-dwi_dir-PA_epi.nii.gz",
        (4, 64, 64, 40, 2),
    )
    shared = project / "sub-01/ses-1/sub-01_ses-1_epi.json"
    shared.write_text(
        json.dumps({"PhaseEncodingDirection": "j", "TotalReadoutTime": 0.05})
    )

    plan = plan_distortion_correction(str(project), "01", logger=MagicMock())

    assert plan.mode == "fieldmap" and plan.fieldmaps == (fmap.absolute(),)
    own = json.loads(fmap.with_name("sub-01_ses-1_acq-dwi_dir-PA_epi.json").read_text())
    assert own == {"IntendedFor": ["ses-1/dwi/sub-01_ses-1_dwi.nii.gz"]}
    assert "IntendedFor" not in json.loads(shared.read_text())


def test_qsiprep_output_in_a_session_counts(tmp_path):
    from tit.pre.qsi.utils import validate_qsiprep_output

    out = tmp_path / "derivatives/qsiprep/sub-01/ses-1/dwi"
    out.mkdir(parents=True)
    assert validate_qsiprep_output(str(tmp_path), "01")[0] is False
    (out / "sub-01_ses-1_space-ACPC_desc-preproc_dwi.nii.gz").write_bytes(b"")
    assert validate_qsiprep_output(str(tmp_path), "01") == (True, None)


# -- discovery and the catalog ------------------------------------------------------------


def test_subjects_with_only_session_anatomy_are_discovered(tmp_path):
    from tit.pre.utils import discover_subjects

    make(
        tmp_path,
        "sub-01/ses-1/anat/sub-01_ses-1_T1w.nii.gz",
        "sub-02/anat/sub-02_FLAIR.nii.gz",
    )
    assert discover_subjects(str(tmp_path)) == ["01"]


def test_catalog_sees_dwi_and_ct_in_sessions(project):
    from tit.catalog import _has_image

    pm = get_path_manager(str(project))
    make(project, "sub-01/ses-1/dwi/sub-01_ses-1_dwi.nii.gz")
    make(project, "sub-01/ses-1/anat/sub-01_ses-1_ct.nii.gz")
    assert _has_image(pm, "01", "dwi", "dwi")
    assert _has_image(pm, "01", "anat", "ct")
    assert not _has_image(pm, "02", "anat", "ct")
    assert not _has_image(pm, "02", "dwi", "dwi")


def test_the_dwi_tag_needs_a_scan_not_just_the_folder(tmp_path):
    """An empty ``dwi/`` showed the tag while QSIPrep said there is no DWI."""
    from tit.catalog import subject_detail
    from tit.paths import PathManager

    folder = tmp_path / "sub-01" / "dwi"
    folder.mkdir(parents=True)
    pm = PathManager(str(tmp_path))
    assert subject_detail(pm, "01")["has_dwi"] is False
    (folder / "sub-01_dwi.bval").write_text("0")
    assert subject_detail(pm, "01")["has_dwi"] is False
    (folder / "sub-01_dir-AP_dwi.nii.gz").write_bytes(b"x")
    assert subject_detail(pm, "01")["has_dwi"] is True
