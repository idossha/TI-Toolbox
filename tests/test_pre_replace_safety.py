"""Replace never destroys what it cannot rebuild: raw scans, and derivatives whose rerun cannot start.

What this pins (2026-12-15), the invariants of the pre-processing Replace contract:

- I1: a raw scan in ``sub-<id>/<datatype>/`` is a conversion output only when its modality's
  ``sourcedata/sub-<id>/<modality>/`` holds files. Otherwise no policy deletes, lists or counts it.
- I2: conversion writes the new files first, then swaps them in per modality. Under Replace a
  modality's old files go only after its new NIfTI exists; a modality that fails keeps its old
  files and the step raises naming it, after converting the others.
- I3: a derivative is deleted only after its step's inputs and environment were checked again,
  immediately before the deletion; every deleted path is logged.
- I8: ``run_pipeline`` hands every option to its input check.

S1 is the v3.1.3 report: BIDS NIfTIs placed in ``sub-X/anat`` (and dwi/fmap), an empty
``sourcedata/``, Convert ticked, Replace chosen. Before this fix the raw T1w/T2w/dwi/fmap were
deleted as "conversion outputs", conversion converted nothing and reported Complete, and charm's
Replace deleted the whole m2m folder before charm found no T1w.

Where the expectations come from: the bytes each test writes itself, and the BIDS names the
conversion stage documents. Only external commands are faked: ``dcm2niix`` writes the files its
``-f``/``-o`` arguments name, ``charm`` writes an m2m folder, ``subject_atlas`` succeeds, and
charm's NIfTI header probe (nibabel) answers ``--forcesform``. Everything else is the real
``run_pipeline``.

Reproduce: ``pytest tests/test_pre_replace_safety.py -q`` (host), and in a Linux container
(case-sensitive filesystem) with ``simnibs_python -m pytest tests/test_pre_replace_safety.py``.

Deliberately elsewhere: the per-stage guard/skip/plan matrix
(``tests/test_pre_existing_output_contract.py``), the plan's ``removes``/``keeps`` wire shape
(``tests/test_plan_pre_removes.py``).
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from unittest.mock import patch

import pytest

from tit.paths import get_path_manager
from tit.pre.utils import PreprocessCancelled, PreprocessError

LOGGER = logging.getLogger("tests.pre.replace")

RAW = {
    "anat": ("sub-{s}_T1w.nii.gz", "sub-{s}_T1w.json", "sub-{s}_T2w.nii.gz"),
    "dwi": ("sub-{s}_dwi.nii.gz", "sub-{s}_dwi.bval", "sub-{s}_dwi.bvec"),
    "fmap": ("sub-{s}_dir-PA_epi.nii.gz", "sub-{s}_dir-PA_epi.json"),
}


def _dicom_bytes() -> bytes:
    """PS3.10 section 7.1: 128-byte preamble, then the 4-byte prefix 'DICM'."""
    return b"\0" * 128 + b"DICM" + b"payload"


class FakeRunner:
    """Stands in for ``CommandRunner``: fakes dcm2niix, charm and subject_atlas.

    ``fail`` holds BIDS stems dcm2niix exits non-zero for; ``on_cmd`` runs before each command.
    """

    def __init__(self, project: Path, fail: tuple[str, ...] = (), on_cmd=None):
        import threading

        self.project = project
        self.fail = fail
        self.on_cmd = on_cmd
        self.stop_event = threading.Event()
        self.calls: list[list[str]] = []

    def request_stop(self) -> None:
        self.stop_event.set()

    def run(self, cmd, *, logger, cwd=None, env=None) -> int:
        cmd = list(cmd)
        self.calls.append(cmd)
        if self.on_cmd is not None:
            self.on_cmd(cmd)
        if cmd[0] == "dcm2niix":
            stem = cmd[cmd.index("-f") + 1]
            out = Path(cmd[cmd.index("-o") + 1])
            if stem in self.fail:
                # dcm2niix killed mid-write: a truncated gzip of the image, then exit 1.
                out.mkdir(parents=True, exist_ok=True)
                (out / f"{stem}.nii.gz").write_bytes(b"\x1f\x8b\x08\x00trunc")
                return 1
            out.mkdir(parents=True, exist_ok=True)
            (out / f"{stem}.nii.gz").write_bytes(b"NEW " + stem.encode())
            (out / f"{stem}.json").write_text('{"PhaseEncodingDirection": "j"}')
            if stem.endswith("_dwi"):
                (out / f"{stem}.bval").write_text("0 1000\n")
                (out / f"{stem}.bvec").write_text("0 1\n0 0\n0 0\n")
            return 0
        if cmd[0] == "charm":
            sid = cmd[2]
            m2m = Path(cwd) / f"m2m_{sid}"
            assert not m2m.exists() or not any(m2m.iterdir())
            m2m.mkdir(parents=True, exist_ok=True)
            (m2m / f"{sid}.msh").write_bytes(b"NEW mesh")
            (m2m / "final_tissues.nii.gz").write_bytes(b"NEW tissues")
            (m2m / "T1.nii.gz").write_bytes(b"NEW T1")
            return 0
        if cmd[0] == "subject_atlas":
            return 0
        raise AssertionError(f"unexpected command {cmd}")


def _project(tmp_path: Path) -> Path:
    get_path_manager(str(tmp_path))
    (tmp_path / "dataset_description.json").write_text("{}")
    return tmp_path


def _write(path: Path, data: bytes = b"x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def _place_raw(project: Path, sid: str) -> dict[Path, bytes]:
    """Hand-placed BIDS NIfTIs, as a user copies them in; returns path -> bytes."""
    placed = {}
    for datatype, names in RAW.items():
        for name in names:
            path = project / f"sub-{sid}" / datatype / name.format(s=sid)
            placed[path] = f"RAW {path.name}".encode()
            _write(path, placed[path])
    return placed


def _m2m(project: Path, sid: str) -> Path:
    return project / "derivatives" / "SimNIBS" / f"sub-{sid}" / f"m2m_{sid}"


def _place_m2m(project: Path, sid: str) -> Path:
    m2m = _m2m(project, sid)
    _write(m2m / f"{sid}.msh", b"OLD mesh")
    _write(m2m / "final_tissues.nii.gz", b"OLD tissues")
    _write(m2m / "T1.nii.gz", b"OLD T1")
    _write(m2m / "ROIs" / "my_roi.nii.gz", b"user roi")
    return m2m


def _source(project: Path, sid: str, modality: str) -> Path:
    path = project / "sourcedata" / f"sub-{sid}" / modality / "dicom"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _run(project: Path, subjects, runner: FakeRunner, **flags) -> None:
    from tit.pre.structural import run_pipeline

    with (
        patch("tit.pre.structural._install_sigterm_handler", return_value=lambda: None),
        patch("tit.pre.charm._get_form_flag", return_value="--forcesform"),
        # Reads SimNIBS's own charm.ini, which the host's stubbed simnibs lacks.
        patch("tit.pre.charm._write_thread_settings"),
    ):
        run_pipeline(list(subjects), runner=runner, **flags)


def _assert_unchanged(placed: dict[Path, bytes]) -> None:
    for path, data in placed.items():
        assert path.is_file(), f"{path} was deleted"
        assert path.read_bytes() == data, f"{path} was overwritten"


def _no_staging_left(project: Path) -> None:
    assert not [
        p for p in project.rglob(".tit-convert-*")
    ], "staging folder left behind"


# --------------------------------------------------------------------------- S1


def test_s1_replace_with_empty_sourcedata_keeps_raw_scans_and_runs_charm(tmp_path):
    project = _project(tmp_path)
    placed = _place_raw(project, "101")
    m2m = _place_m2m(project, "101")
    runner = FakeRunner(project)

    _run(
        project,
        ["101"],
        runner,
        convert_dicom=True,
        create_m2m=True,
        replace_existing_outputs=True,
    )

    _assert_unchanged(placed)
    assert not [c for c in runner.calls if c[0] == "dcm2niix"]
    [charm] = [c for c in runner.calls if c[0] == "charm"]
    assert charm[3] == str(project / "sub-101" / "anat" / "sub-101_T1w.nii.gz")
    assert (m2m / "101.msh").read_bytes() == b"NEW mesh"
    _no_staging_left(project)


# --------------------------------------------------------------------------- S2-S5


def test_s2_partial_sourcedata_replaces_only_the_modality_with_a_source(tmp_path):
    project = _project(tmp_path)
    placed = _place_raw(project, "101")
    t1w = project / "sub-101" / "anat" / "sub-101_T1w.nii.gz"
    (_source(project, "101", "T1w") / "IM0001").write_bytes(_dicom_bytes())
    runner = FakeRunner(project)

    _run(project, ["101"], runner, convert_dicom=True, replace_existing_outputs=True)

    assert t1w.read_bytes() == b"NEW sub-101_T1w"
    _assert_unchanged(
        {p: d for p, d in placed.items() if not p.name.startswith("sub-101_T1w")}
    )
    assert [c[c.index("-f") + 1] for c in runner.calls] == ["sub-101_T1w"]
    _no_staging_left(project)


def test_s3_convert_with_no_sources_and_no_t1w_stops_before_anything_runs(tmp_path):
    project = _project(tmp_path)
    m2m = _place_m2m(project, "101")
    runner = FakeRunner(project)

    with pytest.raises(PreprocessError, match="requires a BIDS T1w image"):
        _run(
            project,
            ["101"],
            runner,
            convert_dicom=True,
            create_m2m=True,
            replace_existing_outputs=True,
        )

    assert runner.calls == []
    assert (m2m / "ROIs" / "my_roi.nii.gz").read_bytes() == b"user roi"


def test_s4_tissue_replace_without_a_segmentation_deletes_nothing(tmp_path):
    """I8: run_pipeline's own input check now sees run_tissue_analysis."""
    project = _project(tmp_path)
    report = _write(
        project
        / "derivatives"
        / "ti-toolbox"
        / "tissue_analysis"
        / "sub-101"
        / "bone_analysis"
        / "bone_analysis.txt"
    )

    with (
        patch("tit.pre.structural.run_tissue_analysis") as tissue,
        pytest.raises(PreprocessError, match="segmentation"),
    ):
        _run(
            project,
            ["101"],
            FakeRunner(project),
            run_tissue_analysis=True,
            replace_existing_outputs=True,
        )

    tissue.assert_not_called()
    assert report.is_file()


def test_s5_two_subjects_one_without_source(tmp_path):
    project = _project(tmp_path)
    placed_b = _place_raw(project, "102")
    _write(project / "sub-101" / "anat" / "sub-101_T1w.nii.gz", b"OLD")
    (_source(project, "101", "T1w") / "IM0001").write_bytes(_dicom_bytes())
    runner = FakeRunner(project)

    _run(
        project,
        ["101", "102"],
        runner,
        convert_dicom=True,
        create_m2m=True,
        replace_existing_outputs=True,
    )

    assert (
        project / "sub-101" / "anat" / "sub-101_T1w.nii.gz"
    ).read_bytes() == b"NEW sub-101_T1w"
    _assert_unchanged(placed_b)
    assert [c[2] for c in runner.calls if c[0] == "charm"] == ["101", "102"]


# --------------------------------------------------------------------------- I2


def test_a_failed_modality_keeps_its_old_files_and_the_others_still_convert(tmp_path):
    project = _project(tmp_path)
    anat = project / "sub-101" / "anat"
    old_t1 = _write(anat / "sub-101_T1w.nii.gz", b"OLD T1")
    _write(anat / "sub-101_T1w.json", b"{}")
    _write(anat / "sub-101_T2w.nii.gz", b"OLD T2")
    for modality in ("T1w", "T2w"):
        (_source(project, "101", modality) / "IM0001").write_bytes(_dicom_bytes())
    runner = FakeRunner(project, fail=("sub-101_T1w",))

    with pytest.raises(
        PreprocessError, match=r"sub-101: T1w .*sub-101_T1w.nii.gz is kept"
    ):
        _run(
            project, ["101"], runner, convert_dicom=True, replace_existing_outputs=True
        )

    assert old_t1.read_bytes() == b"OLD T1"
    assert (anat / "sub-101_T1w.json").read_bytes() == b"{}"
    assert (anat / "sub-101_T2w.nii.gz").read_bytes() == b"NEW sub-101_T2w"
    _no_staging_left(project)


def test_cancel_mid_conversion_keeps_the_unconverted_modality_and_cleans_staging(
    tmp_path,
):
    project = _project(tmp_path)
    anat = project / "sub-101" / "anat"
    _write(anat / "sub-101_T1w.nii.gz", b"OLD T1")
    _write(anat / "sub-101_T2w.nii.gz", b"OLD T2")
    for modality in ("T1w", "T2w"):
        (_source(project, "101", modality) / "IM0001").write_bytes(_dicom_bytes())

    def cancel_at_t2w(cmd):
        if cmd[0] == "dcm2niix" and cmd[cmd.index("-f") + 1] == "sub-101_T2w":
            # What CommandRunner.run does when the job is cancelled mid-command.
            raise PreprocessCancelled("Pre-processing cancelled.")

    runner = FakeRunner(project, on_cmd=cancel_at_t2w)

    with pytest.raises(PreprocessCancelled):
        _run(
            project, ["101"], runner, convert_dicom=True, replace_existing_outputs=True
        )

    assert (anat / "sub-101_T1w.nii.gz").read_bytes() == b"NEW sub-101_T1w"
    assert (anat / "sub-101_T2w.nii.gz").read_bytes() == b"OLD T2"
    _no_staging_left(project)


def test_a_source_folder_holding_only_a_readme_converts_nothing_and_keeps_the_scan(
    tmp_path,
):
    """The README makes T1w a conversion output (I1), but nothing replaces the scan."""
    project = _project(tmp_path)
    placed = _place_raw(project, "101")
    m2m = _place_m2m(project, "101")
    _write(project / "sourcedata" / "sub-101" / "T1w" / "README.txt", b"notes")
    runner = FakeRunner(project)

    with pytest.raises(PreprocessError, match="T1w .*holds 1 file"):
        _run(
            project,
            ["101"],
            runner,
            convert_dicom=True,
            create_m2m=True,
            replace_existing_outputs=True,
        )

    _assert_unchanged(placed)
    assert (m2m / "101.msh").read_bytes() == b"OLD mesh"
    _no_staging_left(project)


@pytest.mark.parametrize("folder", ["CT", "ct"])
def test_a_ct_source_in_either_case_owns_the_ct_scan(tmp_path, folder):
    """The source folder is matched case-insensitively; the scaffolded empty ct/ is no source."""
    from tit.pre.preflight import STEP_DICOM, existing_outputs_for_step
    from tit.pre.utils import ensure_subject_dirs

    project = _project(tmp_path)
    ct = _write(project / "sub-101" / "anat" / "sub-101_ct.nii.gz", b"OLD CT")
    ensure_subject_dirs(str(project), "101")  # scaffolds an empty ct/dicom
    assert existing_outputs_for_step(str(project), "101", STEP_DICOM) == []

    _write(project / "sourcedata" / "sub-101" / folder / "IM0001", _dicom_bytes())
    assert [
        o.path for o in existing_outputs_for_step(str(project), "101", STEP_DICOM)
    ] == [ct]

    _run(
        project,
        ["101"],
        FakeRunner(project),
        convert_dicom=True,
        replace_existing_outputs=True,
    )
    assert ct.read_bytes() == b"NEW sub-101_ct"


def test_a_fieldmap_converted_under_replace_points_at_the_dwi_in_place(tmp_path):
    """Staging must not break IntendedFor: the DWI is swapped in before the fieldmap is named."""
    import json

    project = _project(tmp_path)
    for modality in ("dwi", "fmap"):
        (_source(project, "101", modality) / "IM0001").write_bytes(_dicom_bytes())

    with patch("tit.pre.dicom2nifti._series_label", return_value="PA"):
        _run(project, ["101"], FakeRunner(project), convert_dicom=True)

    sidecar = project / "sub-101" / "fmap" / "sub-101_dir-PA_epi.json"
    assert json.loads(sidecar.read_text())["IntendedFor"] == ["dwi/sub-101_dwi.nii.gz"]
    _no_staging_left(project)


# --------------------------------------------------------------------------- I3


def test_t1w_gone_between_the_run_check_and_the_deletion_leaves_m2m_intact(tmp_path):
    project = _project(tmp_path)
    t1w = _write(project / "sub-101" / "anat" / "sub-101_T1w.nii.gz")
    m2m = _place_m2m(project, "101")
    runner = FakeRunner(project)

    # run_pipeline checked its inputs; the T1w goes before charm's replace starts.
    with (
        patch(
            "tit.pre.structural.ensure_bidsignore", side_effect=lambda _: t1w.unlink()
        ),
        pytest.raises(PreprocessError, match="Nothing was deleted"),
    ):
        _run(project, ["101"], runner, create_m2m=True, replace_existing_outputs=True)

    assert (m2m / "ROIs" / "my_roi.nii.gz").is_file()
    assert (m2m / "101.msh").read_bytes() == b"OLD mesh"
    assert runner.calls == []


def _subject_pipeline(project: Path, **flags) -> None:
    from tit.pre.structural import _run_subject_pipeline

    with patch("tit.pre.structural.build_logger", return_value=LOGGER):
        _run_subject_pipeline(
            str(project),
            "101",
            runner=FakeRunner(project),
            replace_existing_outputs=True,
            **flags,
        )


def test_freesurfer_short_of_memory_does_not_delete_the_reconstruction(tmp_path):
    project = _project(tmp_path)
    _write(project / "sub-101" / "anat" / "sub-101_T1w.nii.gz")
    recon = _write(
        project / "derivatives" / "freesurfer" / "sub-101" / "mri" / "aseg.mgz"
    )
    license_file = _write(tmp_path / "license.txt")

    with (
        patch("tit.pre.freesurfer.resolve_fs_license_path", return_value=license_file),
        # Inside a container the host path is read from the environment; not this test's subject.
        patch("tit.pre.freesurfer.get_host_project_dir", return_value=str(project)),
        patch("tit.pre.freesurfer.get_inherited_dood_resources", return_value=(8, 8)),
        patch("tit.pre.structural.run_freesurfer_worker") as worker,
        pytest.raises(PreprocessError, match="Nothing was deleted.*16 GiB"),
    ):
        _subject_pipeline(project, run_freesurfer=True)

    worker.assert_not_called()
    assert recon.is_file()


def test_fastsurfer_not_installed_does_not_delete_the_segmentation(
    tmp_path, monkeypatch
):
    project = _project(tmp_path)
    _write(project / "sub-101" / "anat" / "sub-101_T1w.nii.gz")
    seg = _write(
        project
        / "derivatives"
        / "fastsurfer"
        / "sub-101"
        / "mri"
        / "aparc.DKTatlas+aseg.deep.mgz"
    )
    monkeypatch.setenv("FASTSURFER_HOME", str(tmp_path / "no-fastsurfer"))

    with (
        patch("tit.pre.structural.run_fastsurfer") as fastsurfer,
        pytest.raises(PreprocessError, match="Nothing was deleted.*not installed"),
    ):
        _subject_pipeline(project, run_fastsurfer_step=True)

    fastsurfer.assert_not_called()
    assert seg.is_file()


def test_every_deleted_path_is_logged(tmp_path, caplog):
    project = _project(tmp_path)
    _write(project / "sub-101" / "anat" / "sub-101_T1w.nii.gz")
    m2m = _place_m2m(project, "101")

    with (
        caplog.at_level(logging.WARNING, logger=LOGGER.name),
        patch("tit.pre.structural.build_logger", return_value=LOGGER),
    ):
        _run(
            project,
            ["101"],
            FakeRunner(project),
            create_m2m=True,
            replace_existing_outputs=True,
        )

    assert f"Permanently deleting {m2m}" in caplog.text


# --------------------------------------------------------------------------- I7, I8


def test_skip_and_no_policy_still_behave_as_before_for_plain_names(tmp_path):
    """I7: converted plain names with their sources: skip keeps them, no policy refuses."""
    project = _project(tmp_path)
    t1w = _write(project / "sub-101" / "anat" / "sub-101_T1w.nii.gz", b"OLD")
    (_source(project, "101", "T1w") / "IM0001").write_bytes(_dicom_bytes())
    runner = FakeRunner(project)

    _run(project, ["101"], runner, convert_dicom=True, skip_existing_outputs=True)
    assert t1w.read_bytes() == b"OLD" and runner.calls == []

    with pytest.raises(PreprocessError, match="already exists"):
        _run(project, ["101"], runner, convert_dicom=True)
    assert t1w.read_bytes() == b"OLD" and runner.calls == []


def test_run_pipeline_hands_every_option_to_its_input_check(tmp_path):
    """I8: the options the check reads (tissue, QSIPrep and QSIRecon settings) all reach it."""
    import inspect

    from tit.pre.preflight import find_missing_preprocessing_inputs
    from tit.pre.structural import run_pipeline

    project = _project(tmp_path)
    options = {
        "convert_dicom": True,
        "create_m2m": True,
        "run_fastsurfer": True,
        "run_freesurfer": True,
        "freesurfer_recon_all": False,
        "freesurfer_subregions": ["thalamus"],
        "run_tissue_analysis": True,
        "run_qsiprep": True,
        "run_qsirecon": True,
        "extract_dti": True,
        "run_tractography": True,
        "skip_existing_outputs": True,
        "qsiprep_config": {"mni_normalization": True},
        "qsi_recon_config": {"atlases": ["AAL116"]},
        "bids_filters": {"t1w": {"session": "01"}},
    }
    checked = set(inspect.signature(find_missing_preprocessing_inputs).parameters)
    assert set(options) == checked - {"project_dir", "subject_ids", "steps"}

    with (
        patch(
            "tit.pre.structural.find_missing_preprocessing_inputs", return_value=[]
        ) as check,
        patch("tit.pre.structural._run_pipeline_inner"),
    ):
        run_pipeline(["101"], **options)

    assert check.call_args.kwargs == options
    assert check.call_args.args == (str(project), ["101"])


def _two_sessions(project: Path, sid: str) -> tuple[Path, Path, Path]:
    scans = [
        _write(
            project / f"sub-{sid}/ses-0{n}/anat/sub-{sid}_ses-0{n}_T1w.nii.gz",
            b"RAW %d" % n,
        )
        for n in (1, 2)
    ]
    return _place_m2m(project, sid), *scans


def test_replace_with_a_filter_rebuilds_the_head_model_from_the_chosen_scan(tmp_path):
    """The check right before deletion reads the run's own ``bids_filters``."""
    project = _project(tmp_path)
    m2m, _first, second = _two_sessions(project, "101")
    runner = FakeRunner(project)

    _run(
        project,
        ["101"],
        runner,
        create_m2m=True,
        replace_existing_outputs=True,
        bids_filters={"t1w": {"session": "02"}},
    )

    [charm] = [cmd for cmd in runner.calls if cmd[0] == "charm"]
    assert str(second) in charm
    assert (m2m / "101.msh").read_bytes() == b"NEW mesh"


@pytest.mark.parametrize("filters", [None, {"t1w": {"session": "03"}}])
def test_replace_without_one_chosen_scan_deletes_nothing(tmp_path, filters):
    project = _project(tmp_path)
    m2m, *_scans = _two_sessions(project, "101")
    runner = FakeRunner(project)

    with pytest.raises(PreprocessError, match="ses-02"):
        _run(
            project,
            ["101"],
            runner,
            create_m2m=True,
            replace_existing_outputs=True,
            bids_filters=filters,
        )

    assert runner.calls == []
    assert (m2m / "101.msh").read_bytes() == b"OLD mesh"
    assert (m2m / "ROIs" / "my_roi.nii.gz").exists()


# --------------------------------------------------------------------------- review fixes


def _annex_link(path: Path) -> Path:
    """A git-annex/DataLad file never fetched: a link to an object that is not there."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.symlink_to(f"../../.git/annex/objects/XX/{path.name}")
    return path


def test_an_unfetched_annex_t1w_is_no_t1w_and_replace_keeps_m2m(tmp_path):
    project = _project(tmp_path)
    _annex_link(project / "sub-101" / "anat" / "sub-101_T1w.nii.gz")
    m2m = _place_m2m(project, "101")
    runner = FakeRunner(project)

    with pytest.raises(PreprocessError, match="not downloaded.*datalad get"):
        _run(project, ["101"], runner, create_m2m=True, replace_existing_outputs=True)

    assert (m2m / "ROIs" / "my_roi.nii.gz").is_file()
    assert runner.calls == []


@pytest.mark.parametrize(
    "flags",
    [
        {"create_m2m": True},
        {"run_fastsurfer": True},
        {"run_freesurfer": True},
        {"run_qsiprep": True},
    ],
)
def test_every_t1w_reader_reports_an_unfetched_link(tmp_path, flags):
    from tit.pre.preflight import find_missing_preprocessing_inputs

    project = _project(tmp_path)
    _annex_link(project / "sub-101" / "anat" / "sub-101_T1w.nii.gz")

    problems = find_missing_preprocessing_inputs(str(project), ["101"], **flags)

    assert any("not downloaded" in p.message for p in problems), problems


def test_an_unfetched_annex_dwi_is_reported_to_qsiprep(tmp_path):
    from tit.pre.qsi.utils import validate_bids_dwi

    project = _project(tmp_path)
    _annex_link(project / "sub-101" / "dwi" / "sub-101_dwi.nii.gz")

    ok, error = validate_bids_dwi(str(project), "101", LOGGER)

    assert not ok and "not downloaded" in error


def test_a_fetched_image_wins_over_an_unfetched_variant(tmp_path):
    from tit.bids import select_anat

    project = _project(tmp_path)
    _annex_link(project / "sub-101" / "anat" / "sub-101_acq-fast_T1w.nii.gz")
    real = _write(project / "sub-101" / "anat" / "sub-101_T1w.nii.gz")

    assert select_anat(project, "101", "T1w") == real


@pytest.mark.parametrize(
    "policy", [{}, {"skip_existing_outputs": True}, {"replace_existing_outputs": True}]
)
def test_a_read_only_raw_tree_with_nothing_to_convert_is_never_written(
    tmp_path, policy
):
    project = _project(tmp_path)
    t1w = _write(project / "sub-101" / "anat" / "sub-101_T1w.nii.gz", b"RAW")
    subject = project / "sub-101"
    for path in (t1w, t1w.parent, subject):
        path.chmod(path.stat().st_mode & ~0o222)
    try:
        _run(project, ["101"], FakeRunner(project), convert_dicom=True, **policy)
    finally:
        for path in (subject, t1w.parent, t1w):
            path.chmod(path.stat().st_mode | 0o200)

    assert t1w.read_bytes() == b"RAW"
    _no_staging_left(project)


@pytest.mark.skipif(
    hasattr(os, "geteuid") and os.geteuid() == 0,
    reason="skipping: root writes into a read-only folder",
)
def test_an_unwritable_subject_folder_with_a_source_is_a_clear_error(tmp_path):
    project = _project(tmp_path)
    (_source(project, "101", "T1w") / "IM0001").write_bytes(_dicom_bytes())
    subject = project / "sub-101"
    (subject / "anat").mkdir(parents=True)
    subject.chmod(0o555)
    try:
        with pytest.raises(PreprocessError, match="cannot write into .*sub-101"):
            _run(project, ["101"], FakeRunner(project), convert_dicom=True)
    finally:
        subject.chmod(0o755)


def test_staging_a_killed_conversion_left_is_removed_on_the_next_run(tmp_path):
    project = _project(tmp_path)
    stale = _write(project / "sub-101" / ".tit-convert-dead" / "T1w" / "x.nii.gz")
    (_source(project, "101", "T1w") / "IM0001").write_bytes(_dicom_bytes())

    _run(project, ["101"], FakeRunner(project), convert_dicom=True)

    assert not stale.exists()
    _no_staging_left(project)


def test_a_failed_conversion_with_nothing_before_leaves_nothing_in_anat(tmp_path):
    project = _project(tmp_path)
    (_source(project, "101", "T1w") / "IM0001").write_bytes(_dicom_bytes())

    with pytest.raises(PreprocessError, match="sub-101: T1w"):
        _run(
            project,
            ["101"],
            FakeRunner(project, fail=("sub-101_T1w",)),
            convert_dicom=True,
        )

    anat = project / "sub-101" / "anat"
    assert not anat.exists() or not list(anat.iterdir())
    _no_staging_left(project)


def test_every_overwritten_file_is_logged_not_only_the_known_old_ones(tmp_path, caplog):
    project = _project(tmp_path)
    anat = project / "sub-101" / "anat"
    _write(anat / "sub-101_T1w.nii.gz", b"OLD")
    extra = _write(anat / "sub-101_T1wa.nii.gz", b"OLD extra series")
    (_source(project, "101", "T1w") / "IM0001").write_bytes(_dicom_bytes())

    def second_series(cmd):
        if cmd[0] == "dcm2niix":
            _write(Path(cmd[cmd.index("-o") + 1]) / "sub-101_T1wa.nii.gz", b"NEW")

    with (
        caplog.at_level(logging.WARNING),
        patch("tit.pre.structural.build_logger", return_value=LOGGER),
    ):
        _run(
            project,
            ["101"],
            FakeRunner(project, on_cmd=second_series),
            convert_dicom=True,
            replace_existing_outputs=True,
        )

    assert extra.read_bytes() == b"NEW"
    assert f"Permanently replaced {extra}" in caplog.text


def test_a_swap_that_fails_leaves_the_old_files_intact(tmp_path):
    project = _project(tmp_path)
    anat = project / "sub-101" / "anat"
    old = {
        _write(anat / "sub-101_T1w.nii.gz", b"OLD"): b"OLD",
        _write(anat / "sub-101_T1w.json", b"{}"): b"{}",
    }
    (_source(project, "101", "T1w") / "IM0001").write_bytes(_dicom_bytes())

    with (
        patch("tit.pre.dicom2nifti.shutil.move", side_effect=OSError("disk full")),
        pytest.raises(OSError, match="disk full"),
    ):
        _run(
            project,
            ["101"],
            FakeRunner(project),
            convert_dicom=True,
            replace_existing_outputs=True,
        )

    _assert_unchanged(old)
    _no_staging_left(project)


@pytest.mark.parametrize("sessions", [["01"], ["01", "02"]])
def test_the_plan_selects_the_t1w_this_runs_conversion_writes(tmp_path, sessions):
    """With T1w sources, conversion writes the plain T1w, which then wins over sessions."""
    import sys
    from unittest.mock import MagicMock

    pytest.importorskip("fastapi")
    for mod in ("scipy.ndimage", "scipy.stats"):
        sys.modules.setdefault(mod, MagicMock())
    from fastapi.testclient import TestClient

    from tit.server.app import create_app
    from tit.server.settings import ServerSettings

    project = _project(tmp_path)
    for ses in sessions:
        _write(
            project
            / "sub-101"
            / f"ses-{ses}"
            / "anat"
            / f"sub-101_ses-{ses}_T1w.nii.gz"
        )
    (_source(project, "101", "T1w") / "IM0001").write_bytes(_dicom_bytes())
    client = TestClient(
        create_app(ServerSettings(project_dir=str(project), token="t")),
        base_url="http://127.0.0.1:8765",
    )
    config = {"subject_ids": ["101"], "convert_dicom": True, "create_m2m": True}
    resp = client.post(
        "/api/plan/pre",
        json={"config": config, "subject_ids": ["101"]},
        headers={"Authorization": "Bearer t"},
    )
    assert resp.status_code == 200, resp.text
    [row] = [i for i in resp.json()["resolved"]["inputs"] if i["scan"] == "T1w"]

    get_path_manager(str(project))
    runner = FakeRunner(project)
    _run(project, ["101"], runner, convert_dicom=True, create_m2m=True)

    [charm] = [c for c in runner.calls if c[0] == "charm"]
    assert row["selected"] == Path(charm[3]).relative_to(project).as_posix()
    assert row["selected"] == "sub-101/anat/sub-101_T1w.nii.gz"


def test_the_plan_reports_an_unfetched_t1w_instead_of_failing(tmp_path):
    import sys
    from unittest.mock import MagicMock

    pytest.importorskip("fastapi")
    for mod in ("scipy.ndimage", "scipy.stats"):
        sys.modules.setdefault(mod, MagicMock())
    from fastapi.testclient import TestClient

    from tit.server.app import create_app
    from tit.server.settings import ServerSettings

    project = _project(tmp_path)
    _annex_link(project / "sub-101" / "anat" / "sub-101_T1w.nii.gz")
    client = TestClient(
        create_app(ServerSettings(project_dir=str(project), token="t")),
        base_url="http://127.0.0.1:8765",
    )
    resp = client.post(
        "/api/plan/pre",
        json={"config": {"subject_ids": ["101"], "create_m2m": True}},
        headers={"Authorization": "Bearer t"},
    )

    assert resp.status_code == 200, resp.text
    [row] = [i for i in resp.json()["resolved"]["inputs"] if i["scan"] == "T1w"]
    assert row["selected"] is None and row["candidates"] == []
    assert any("not downloaded" in w for w in resp.json()["warnings"])
