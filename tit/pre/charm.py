#!/usr/bin/env simnibs_python
"""
SimNIBS CHARM head-mesh creation and subject atlas segmentation.

Wraps the SimNIBS ``charm`` command to generate m2m head-mesh directories
and the ``subject_atlas`` command to create cortical parcellation
``.annot`` files for a2009s, DK40, and HCP_MMP1 atlases.

Public API
----------
run_charm
    Run SimNIBS ``charm`` for a subject.
run_subject_atlas
    Create atlas ``.annot`` files from an existing m2m directory.
copy_charm_report
    Copy SimNIBS's ``charm_report.html`` into the subject's report folder.

See Also
--------
tit.pre.fastsurfer : FastSurfer ``--seg_only`` deep segmentation.
tit.pre.structural.run_pipeline : Full preprocessing pipeline.
"""

import configparser
import json
import os
import shutil
import tempfile
from pathlib import Path

import nibabel as nib

from tit.paths import get_path_manager, has_real_entries
from .utils import CommandRunner, PreprocessError, _find_anat_files


def _get_form_flag(nifti_path: Path) -> str:
    """Return ``--forcesform`` or ``--forceqform`` based on NIfTI header."""
    header = nib.load(str(nifti_path)).header
    if header["sform_code"] > 0:
        return "--forcesform"
    if header["qform_code"] > 0:
        return "--forceqform"
    raise PreprocessError(
        f"Neither sform nor qform is set in {nifti_path}. Fix the NIfTI header."
    )


# All available atlases for subject_atlas command
ATLASES = ["a2009s", "DK40", "HCP_MMP1"]


def _write_thread_settings(
    destination: Path, threads: int, options: dict | None = None
) -> None:
    """Copy installed settings, applying only explicit, validated overrides."""
    from simnibs import SIMNIBSDIR
    from tit.charm_options import validate_charm_options

    options = validate_charm_options(options) or {}

    parser = configparser.ConfigParser(interpolation=None)
    with (Path(SIMNIBSDIR) / "charm.ini").open() as stream:
        parser.read_file(stream)
    parser["general"]["threads"] = str(threads)
    if "denoise" in options:
        parser["preprocess"]["denoise"] = json.dumps(options["denoise"])
    if "segmentation_final_resolution" in options:
        targets = json.loads(parser["segment"]["downsampling_targets"])
        resolution = options["segmentation_final_resolution"]
        if not isinstance(targets, list) or len(targets) < 2 or resolution > targets[0]:
            raise PreprocessError(
                "Final segmentation resolution cannot exceed the installed coarse resolution"
            )
        targets[-1] = resolution
        parser["segment"]["downsampling_targets"] = json.dumps(targets)
    if "skin_facet_size" in options:
        parser["mesh"]["skin_facet_size"] = json.dumps(options["skin_facet_size"])
    with destination.open("w") as stream:
        parser.write(stream)


def run_charm(
    project_dir: str,
    subject_id: str,
    *,
    logger,
    runner: CommandRunner | None = None,
    threads: int | None = None,
    options: dict | None = None,
    bids_filters: dict | None = None,
) -> None:
    """Run SimNIBS ``charm`` to generate a head mesh for a subject.

    Creates an m2m directory at the standard BIDS derivatives location
    containing the volumetric head model required for TI simulations.

    Parameters
    ----------
    project_dir : str
        BIDS project root.
    subject_id : str
        Subject identifier without the ``sub-`` prefix.
    logger : logging.Logger
        Logger used for progress and command output.
    runner : CommandRunner or None, optional
        Subprocess runner used to stream output.
    bids_filters : dict or None, optional
        Which T1w/T2w to use when the subject has several (:mod:`tit.bids`).

    Raises
    ------
    PreprocessError
        If no T1 image is found, or which T1w/T2w to use is ambiguous, a non-empty m2m directory already exists
        (an empty one, or one holding only OS junk files, is removed), or ``charm`` exits with a non-zero code.

    See Also
    --------
    run_subject_atlas : Create atlas ``.annot`` files after CHARM.
    run_fastsurfer : FastSurfer deep segmentation.
    """
    from tit.telemetry import track_operation
    from tit import constants as _const

    with track_operation(_const.TELEMETRY_OP_PRE_CHARM):
        pm = get_path_manager(project_dir)

        simnibs_subject_dir = Path(pm.sub(subject_id))
        simnibs_subject_dir.mkdir(parents=True, exist_ok=True)
        m2m_dir = Path(pm.m2m(subject_id))

        t1_file, t2_file = _find_anat_files(subject_id, bids_filters)
        if not t1_file:
            bids_anat_dir = Path(pm.bids_anat(subject_id))
            raise PreprocessError(f"No T1 image found in {bids_anat_dir}")

        if m2m_dir.exists():
            if has_real_entries(m2m_dir):
                raise PreprocessError(
                    f"m2m output already exists at {m2m_dir}. "
                    "Remove the directory manually before rerunning."
                )
            # An empty folder, or one holding only OS junk files, holds no head model
            # (a Docker bind mount or an older release can leave one); the skip/replace
            # policy does not count it either, so it must not block charm, which creates
            # the folder itself.
            try:
                shutil.rmtree(m2m_dir)
            except OSError as exc:
                raise PreprocessError(
                    f"Could not remove the empty m2m folder {m2m_dir}: {exc}"
                ) from exc

        form_flag = _get_form_flag(t1_file)
        cmd = ["charm", form_flag, subject_id, str(t1_file)]
        if t2_file:
            cmd.append(str(t2_file))

        from tit.surfer_settings import effective_threads

        thread_count = effective_threads("charm", threads)
        logger.info(f"Running SimNIBS charm for subject {subject_id}")
        if runner is None:
            runner = CommandRunner()
        with tempfile.TemporaryDirectory(prefix="tit-charm-") as temporary:
            settings_file = Path(temporary) / "charm.ini"
            _write_thread_settings(settings_file, thread_count, options)
            cmd.extend(["--usesettings", str(settings_file)])
            env = {
                **os.environ,
                "OMP_NUM_THREADS": str(thread_count),
                "ITK_GLOBAL_DEFAULT_NUMBER_OF_THREADS": str(thread_count),
                # OpenBLAS falls back to OMP_NUM_THREADS when OPENBLAS_NUM_THREADS
                # is unset, so raising OMP_NUM_THREADS above also lets OpenBLAS
                # spawn thread_count threads per samseg/gems caller; with several
                # concurrent callers this overflows OpenBLAS's thread-metadata
                # table and deadlocks (seen on many-core Windows hosts).
                "OPENBLAS_NUM_THREADS": "1",
            }
            exit_code = runner.run(
                cmd, logger=logger, cwd=str(simnibs_subject_dir), env=env
            )

        if exit_code != 0:
            raise PreprocessError(
                f"charm failed for subject {subject_id} (exit {exit_code})."
            )

        copy_charm_report(project_dir, subject_id, logger=logger)


def copy_charm_report(project_dir: str, subject_id: str, *, logger) -> Path | None:
    """Copy ``m2m_<id>/charm_report.html`` to ``reports/sub-<id>/charm_report.html``.

    The report is SimNIBS's own, self-contained (images are inline ``data:`` URIs), so one
    file is the whole report. It is copied, not moved: SimNIBS and users expect it in m2m.
    A missing or uncopyable report is logged and never fails the head model.
    """
    pm = get_path_manager(project_dir)
    source = Path(pm.m2m(subject_id)) / "charm_report.html"
    if not source.is_file():
        logger.warning(f"charm wrote no report at {source}")
        return None
    dest = Path(pm.reports()) / f"sub-{subject_id}" / "charm_report.html"
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)
    except OSError as exc:
        logger.warning(f"Could not copy the charm report to {dest}: {exc}")
        return None
    from tit.jobs import events

    events.emit_artifact(str(dest), kind="report", label="Head model (charm) report")
    logger.info(f"charm report: {dest}")
    return dest


def run_subject_atlas(
    project_dir: str,
    subject_id: str,
    *,
    logger,
    runner: CommandRunner | None = None,
) -> None:
    """Run ``subject_atlas`` to create ``.annot`` files for a subject.

    Should be called after ``run_charm`` completes successfully.
    Generates all three atlases: a2009s, DK40, and HCP_MMP1.

    Parameters
    ----------
    project_dir : str
        BIDS project root.
    subject_id : str
        Subject identifier without the ``sub-`` prefix.
    logger : logging.Logger
        Logger used for progress and command output.
    runner : CommandRunner or None, optional
        Subprocess runner used to stream output.

    Raises
    ------
    PreprocessError
        If the m2m directory does not exist or ``subject_atlas`` fails.

    See Also
    --------
    run_charm : Generate the m2m head mesh (prerequisite).
    """

    pm = get_path_manager(project_dir)
    m2m_dir = Path(pm.m2m(subject_id))

    if not m2m_dir.exists():
        raise PreprocessError(f"m2m folder not found at {m2m_dir}. Run charm first.")

    # Output directory for atlas segmentation
    output_dir = m2m_dir / "segmentation"
    output_dir.mkdir(parents=True, exist_ok=True)

    if runner is None:
        runner = CommandRunner()

    logger.info(
        f"Running subject_atlas for subject {subject_id} with atlases: {', '.join(ATLASES)}"
    )

    for atlas in ATLASES:
        cmd = [
            "subject_atlas",
            "-a",
            atlas,
            "-o",
            str(output_dir),
            str(m2m_dir),
        ]

        logger.info(f"  Creating {atlas} atlas...")
        exit_code = runner.run(cmd, logger=logger)
        if exit_code != 0:
            raise PreprocessError(
                f"subject_atlas failed for atlas {atlas} (exit code {exit_code})"
            )

    logger.info(f"All atlases created successfully for subject {subject_id}")
