#!/usr/bin/env simnibs_python
"""
Preprocessing pipeline orchestration.

This module contains the top-level ``run_pipeline`` function that drives
all preprocessing steps for one or more subjects: DICOM conversion,
SimNIBS CHARM, FastSurfer deep segmentation, tissue analysis, DWI
preprocessing (QSIPrep, optional QSIRecon), and DTI tensor extraction
(DIPY on QSIPrep output).

Public API
----------
run_pipeline
    Run the full preprocessing pipeline for one or more subjects.

See Also
--------
tit.pre : Package-level overview and convenience re-exports.
"""

import signal
import threading
import time
from collections.abc import Callable, Iterable

from tit import constants as const
from tit.bids import validate_filters
from tit.paths import get_path_manager, validate_subject_id

from .charm import run_charm, run_subject_atlas
from .dicom2nifti import run_dicom_to_nifti
from .fastsurfer import check_installed as check_fastsurfer_installed, run_fastsurfer
from .freesurfer import check_environment as check_freesurfer_environment
from .freesurfer import run_freesurfer as run_freesurfer_worker
from .qsi import extract_dti_tensor, run_qsiprep, run_qsirecon
from .tissue_analyzer import run_tissue_analysis
from .preflight import (
    STEP_CHARM,
    STEP_DTI,
    STEP_FASTSURFER,
    STEP_FREESURFER,
    FREESURFER_SUBREGION_STEPS,
    STEP_QSIPREP,
    STEP_QSIRECON,
    STEP_TISSUE,
    existing_outputs_for_step,
    find_missing_preprocessing_inputs,
    missing_inputs_for_step,
    remove_preprocessing_output,
)
from .utils import (
    CommandRunner,
    PreprocessCancelled,
    PreprocessError,
    build_logger,
    ensure_bidsignore,
    ensure_dataset_descriptions,
    ensure_subject_dirs,
)


def _install_sigterm_handler(runner: "CommandRunner") -> Callable[[], None]:
    """Stop *runner* on SIGTERM; returns a callable that puts the previous handler back.

    ``run_pipeline`` owns *runner* (the only thing holding references to the
    live subprocesses), so it is the one place that can act on a job-manager
    cancellation: ``tit.jobs`` SIGTERMs the runner process, and this
    handler forwards that into ``CommandRunner.request_stop()``, which
    terminates the charm/FastSurfer/QSIPrep children (each in their own
    session, see :func:`tit.pre.utils.CommandRunner.run`) so they are not
    orphaned, and sets the stop event so no further command starts.

    A no-op outside the main thread: ``signal.signal`` only works there, and
    ``run_pipeline`` may also be called from a worker thread (a notebook or a
    test harness), where the process's own signal handling is someone else's
    responsibility.
    """
    if threading.current_thread() is not threading.main_thread():
        return lambda: None

    def _handle_sigterm(signum, frame) -> None:
        runner.request_stop()

    try:
        previous = signal.signal(signal.SIGTERM, _handle_sigterm)
    except (ValueError, OSError):
        return lambda: None
    # None: the previous handler was not installed from Python; the default is the closest.
    return lambda: signal.signal(
        signal.SIGTERM, signal.SIG_DFL if previous is None else previous
    )


def _run_step(label: str, func, logger) -> float:
    """Execute a single pipeline step with logging.

    Emits a ``stage`` event (a no-op unless ``$TIT_EVENTS_FILE`` is set, see
    :mod:`tit.jobs.events`) so a job driving one or more subjects through
    ``run_pipeline`` reports which named step (DICOM conversion, SimNIBS
    charm, FastSurfer, ...) is currently running -- orchestration only, the
    step function itself (``run_charm``, ``run_fastsurfer``, ...) is
    unchanged.

    Returns
    -------
    float
        Wall-clock duration of the step in seconds.
    """
    from tit.jobs import events

    events.emit_stage(label)
    logger.info(f"{label}: Started")
    t0 = time.time()
    func()
    duration = time.time() - t0
    logger.info(f"{label}: ✓ Complete ({duration:.1f}s)")
    return duration


def _check_before_replace(
    project_dir: str, subject_id: str, step: str, qsirecon_atlases, bids_filters
) -> None:
    """Raise unless *step* can start now: its inputs, and the environment it runs in.

    Called immediately before a replace deletes the step's output, so a rerun that
    cannot start (the T1w moved away, FreeSurfer short of memory, no FastSurfer) never
    costs the user the output it was meant to replace.
    """
    problems = missing_inputs_for_step(
        project_dir,
        subject_id,
        step,
        qsirecon_atlases=qsirecon_atlases,
        bids_filters=bids_filters,
    )
    if problems:
        raise PreprocessError(
            "Nothing was deleted: the rerun could not start.\n"
            + _format_input_problems(problems)
        )
    try:
        if step == STEP_FREESURFER or step in FREESURFER_SUBREGION_STEPS.values():
            check_freesurfer_environment()
        elif step == STEP_FASTSURFER:
            check_fastsurfer_installed(project_dir)
    except PreprocessError as exc:
        raise PreprocessError(
            f"Nothing was deleted: the rerun could not start. {exc}"
        ) from exc


def _should_run_output_step(
    project_dir: str,
    subject_id: str,
    step: str,
    *,
    logger,
    skip_existing_outputs: bool,
    replace_existing_outputs: bool,
    bids_filters: dict | None,
    qsirecon_atlases=(),
) -> bool:
    """Apply the selected existing-output policy for one pipeline step."""
    existing_outputs = existing_outputs_for_step(project_dir, subject_id, step)
    if not existing_outputs:
        return True

    paths = ", ".join(str(output.path) for output in existing_outputs)
    label = existing_outputs[0].label

    if replace_existing_outputs:
        _check_before_replace(
            project_dir, subject_id, step, qsirecon_atlases, bids_filters
        )
        logger.warning(f"{label}: replacing existing output(s): {paths}")
        for output in existing_outputs:
            remove_preprocessing_output(output, logger)
        return True

    if skip_existing_outputs:
        missing = [name for output in existing_outputs for name in output.missing]
        if missing:
            # A partial run is not done, and skip never deletes: only replace may.
            raise PreprocessError(
                f"{label} output for subject {subject_id} is incomplete: {paths} has "
                f"no {', '.join(missing)}, so an earlier run did not finish. Choose "
                "replace existing outputs to rerun it."
            )
        logger.info(f"{label}: skipping because output already exists: {paths}")
        return False

    raise PreprocessError(
        f"{label} output already exists for subject {subject_id}: {paths}. "
        "Choose skip existing outputs, replace existing outputs, or disable this step."
    )


def _format_input_problems(problems) -> str:
    lines = ["Missing required preprocessing inputs:"]
    for problem in problems:
        lines.append(
            f"- sub-{problem.subject_id} {problem.label}: {problem.message} "
            f"Checked: {problem.path}"
        )
    return "\n".join(lines)


def _run_subject_pipeline(
    project_dir: str,
    subject_id: str,
    *,
    runner: CommandRunner,
    convert_dicom: bool = False,
    run_fastsurfer_step: bool = False,
    charm_threads: int | None = None,
    charm_options: dict | None = None,
    fastsurfer_threads: int | None = None,
    run_freesurfer: bool = False,
    freesurfer_recon_all: bool = True,
    freesurfer_subregions: list[str] | None = None,
    freesurfer_threads: int | None = None,
    create_m2m: bool = False,
    run_tissue: bool = False,
    run_qsiprep_step: bool = False,
    run_qsirecon_step: bool = False,
    qsiprep_config: dict | None = None,
    qsi_recon_config: dict | None = None,
    extract_dti_step: bool = False,
    skip_existing_outputs: bool = False,
    replace_existing_outputs: bool = False,
    bids_filters: dict | None = None,
) -> dict[str, float | None]:
    """Run the full preprocessing sequence for a single subject.

    Returns
    -------
    dict[str, float | None]
        Mapping of step name to duration in seconds, or ``None`` when skipped.
    """
    logger = build_logger("preprocess", subject_id, project_dir)

    logger.info(f"Beginning pre-processing for subject: {subject_id}")

    durations: dict[str, float | None] = {}

    if convert_dicom:
        # The converter applies the policy itself, per modality: "skip" leaves converted
        # modalities alone and still ingests one added later (a T2w after the T1w), and
        # "replace" swaps a modality's files only once its new NIfTI exists.
        durations["DICOM Conversion"] = _run_step(
            "DICOM conversion",
            lambda: run_dicom_to_nifti(
                project_dir,
                subject_id,
                logger=logger,
                runner=runner,
                skip_existing=skip_existing_outputs,
                replace_existing=replace_existing_outputs,
            ),
            logger,
        )

    if create_m2m:
        if _should_run_output_step(
            project_dir,
            subject_id,
            STEP_CHARM,
            logger=logger,
            skip_existing_outputs=skip_existing_outputs,
            replace_existing_outputs=replace_existing_outputs,
            bids_filters=bids_filters,
        ):
            durations["SimNIBS charm"] = _run_step(
                "SimNIBS charm",
                lambda: run_charm(
                    project_dir,
                    subject_id,
                    threads=charm_threads,
                    options=charm_options,
                    logger=logger,
                    runner=runner,
                    bids_filters=bids_filters,
                ),
                logger,
            )
            durations["Subject Atlas Segmentation"] = _run_step(
                "Subject atlas segmentation",
                lambda: run_subject_atlas(
                    project_dir,
                    subject_id,
                    logger=logger,
                    runner=runner,
                ),
                logger,
            )
        else:
            durations["SimNIBS charm"] = None
            durations["Subject Atlas Segmentation"] = None

    if run_fastsurfer_step:
        if _should_run_output_step(
            project_dir,
            subject_id,
            STEP_FASTSURFER,
            logger=logger,
            skip_existing_outputs=skip_existing_outputs,
            replace_existing_outputs=replace_existing_outputs,
            bids_filters=bids_filters,
        ):
            durations["FastSurfer segmentation"] = _run_step(
                "FastSurfer segmentation",
                lambda: run_fastsurfer(
                    project_dir,
                    subject_id,
                    logger=logger,
                    runner=runner,
                    threads=fastsurfer_threads,
                    bids_filters=bids_filters,
                ),
                logger,
            )
        else:
            durations["FastSurfer segmentation"] = None

    if run_freesurfer:
        do_recon = freesurfer_recon_all and _should_run_output_step(
            project_dir,
            subject_id,
            STEP_FREESURFER,
            logger=logger,
            skip_existing_outputs=skip_existing_outputs,
            replace_existing_outputs=replace_existing_outputs,
            bids_filters=bids_filters,
        )
        targets = [
            target
            for target in dict.fromkeys(freesurfer_subregions or [])
            if _should_run_output_step(
                project_dir,
                subject_id,
                FREESURFER_SUBREGION_STEPS[target],
                logger=logger,
                skip_existing_outputs=skip_existing_outputs,
                replace_existing_outputs=replace_existing_outputs,
                bids_filters=bids_filters,
            )
        ]
        durations["FreeSurfer"] = (
            _run_step(
                "FreeSurfer",
                lambda: run_freesurfer_worker(
                    subject_id,
                    recon_all=do_recon,
                    subregions=targets,
                    threads=freesurfer_threads,
                    runner=runner,
                    logger=logger,
                    bids_filters=bids_filters,
                ),
                logger,
            )
            if do_recon or targets
            else None
        )

    if run_tissue:
        if _should_run_output_step(
            project_dir,
            subject_id,
            STEP_TISSUE,
            logger=logger,
            skip_existing_outputs=skip_existing_outputs,
            replace_existing_outputs=replace_existing_outputs,
            bids_filters=bids_filters,
        ):
            durations["Tissue Analysis"] = _run_step(
                "Tissue analysis",
                lambda: run_tissue_analysis(
                    project_dir,
                    subject_id,
                    logger=logger,
                ),
                logger,
            )
        else:
            durations["Tissue Analysis"] = None

    # QSI pipeline steps (DWI preprocessing)
    if run_qsiprep_step:
        qsiprep_cfg = qsiprep_config or {}
        if _should_run_output_step(
            project_dir,
            subject_id,
            STEP_QSIPREP,
            logger=logger,
            skip_existing_outputs=skip_existing_outputs,
            replace_existing_outputs=replace_existing_outputs,
            bids_filters=bids_filters,
        ):
            durations["QSIPrep"] = _run_step(
                "QSIPrep DWI preprocessing",
                lambda: run_qsiprep(
                    project_dir,
                    subject_id,
                    logger=logger,
                    output_resolution=qsiprep_cfg.get("output_resolution"),
                    cpus=qsiprep_cfg.get("cpus"),
                    memory_gb=qsiprep_cfg.get("memory_gb"),
                    omp_threads=qsiprep_cfg.get(
                        "omp_threads", const.QSI_DEFAULT_OMP_THREADS
                    ),
                    image_tag=qsiprep_cfg.get("image_tag", const.QSI_QSIPREP_IMAGE_TAG),
                    skip_bids_validation=qsiprep_cfg.get("skip_bids_validation", True),
                    denoise_method=qsiprep_cfg.get("denoise_method", "dwidenoise"),
                    unringing_method=qsiprep_cfg.get("unringing_method", "auto"),
                    mni_normalization=qsiprep_cfg.get("mni_normalization", False),
                    use_gpu=qsiprep_cfg.get("use_gpu", False),
                    runner=runner,
                    bids_filters=bids_filters,
                ),
                logger,
            )
        else:
            durations["QSIPrep"] = None

    if run_qsirecon_step:
        recon_cfg = qsi_recon_config or {}
        recon_specs = recon_cfg.get("recon_specs") if recon_cfg else None
        atlases = recon_cfg.get("atlases") if recon_cfg else None
        if _should_run_output_step(
            project_dir,
            subject_id,
            STEP_QSIRECON,
            logger=logger,
            skip_existing_outputs=skip_existing_outputs,
            replace_existing_outputs=replace_existing_outputs,
            bids_filters=bids_filters,
            qsirecon_atlases=list(atlases or []),
        ):
            durations["QSIRecon"] = _run_step(
                "QSIRecon reconstruction",
                lambda: run_qsirecon(
                    project_dir,
                    subject_id,
                    logger=logger,
                    recon_specs=recon_specs,
                    atlases=atlases,
                    use_gpu=recon_cfg.get("use_gpu", False),
                    cpus=recon_cfg.get("cpus"),
                    memory_gb=recon_cfg.get("memory_gb"),
                    omp_threads=recon_cfg.get(
                        "omp_threads", const.QSI_DEFAULT_OMP_THREADS
                    ),
                    image_tag=recon_cfg.get("image_tag", const.QSI_QSIRECON_IMAGE_TAG),
                    skip_odf_reports=recon_cfg.get("skip_odf_reports", True),
                    runner=runner,
                ),
                logger,
            )
        else:
            durations["QSIRecon"] = None

    if extract_dti_step:
        if _should_run_output_step(
            project_dir,
            subject_id,
            STEP_DTI,
            logger=logger,
            skip_existing_outputs=skip_existing_outputs,
            replace_existing_outputs=replace_existing_outputs,
            bids_filters=bids_filters,
        ):
            durations["DTI Tensor Extraction"] = _run_step(
                "DTI tensor extraction",
                lambda: extract_dti_tensor(
                    project_dir,
                    subject_id,
                    logger=logger,
                    bids_filters=bids_filters,
                ),
                logger,
            )
        else:
            durations["DTI Tensor Extraction"] = None

    logger.info(f"Pre-processing completed successfully for subject: {subject_id}")
    return durations


def run_pipeline(
    subject_ids: Iterable[str],
    *,
    convert_dicom: bool = False,
    run_fastsurfer: bool = False,
    charm_threads: int | None = None,
    charm_options: dict | None = None,
    fastsurfer_threads: int | None = None,
    run_freesurfer: bool = False,
    freesurfer_recon_all: bool = True,
    freesurfer_subregions: list[str] | None = None,
    freesurfer_threads: int | None = None,
    create_m2m: bool = False,
    run_tissue_analysis: bool = False,
    run_qsiprep: bool = False,
    run_qsirecon: bool = False,
    qsiprep_config: dict | None = None,
    qsi_recon_config: dict | None = None,
    extract_dti: bool = False,
    run_tractography: bool = False,
    skip_existing_outputs: bool = False,
    replace_existing_outputs: bool = False,
    stop_event: object | None = None,
    runner: CommandRunner | None = None,
    bids_filters: dict | None = None,
) -> int:
    """Run the preprocessing pipeline for one or more subjects.

    Orchestrates DICOM conversion, SimNIBS CHARM, FastSurfer deep
    segmentation, tissue analysis, QSIPrep/QSIRecon DWI preprocessing and
    DTI tensor extraction.  Steps are enabled via boolean flags; disabled
    steps are skipped.

    All step flags default to ``False``; pass keyword arguments only.

    Parameters
    ----------
    subject_ids : iterable of str
        Subject identifiers without the ``sub-`` prefix (e.g.
        ``["ernie", "101"]``).  Subjects run sequentially.
    convert_dicom : bool, optional
        Run DICOM-to-NIfTI conversion (``sourcedata/sub-<id>/`` to
        ``sub-<id>/anat/``).
    run_fastsurfer : bool, optional
        Run FastSurfer ``--seg_only`` deep segmentation.
    charm_threads : int or None, optional
        Thread count for SimNIBS ``charm``; ``None`` uses its default.
    charm_options : dict or None, optional
        ``charm`` overrides: ``{"denoise": bool,
        "segmentation_final_resolution": 0.5-2.0,
        "skin_facet_size": 0.5-10.0}`` (keys optional; unknown keys
        raise ``ValueError``).  ``None`` keeps the installed defaults.
    fastsurfer_threads : int or None, optional
        Thread count for FastSurfer inference.
    run_freesurfer : bool, optional
        Run FreeSurfer (requires a FreeSurfer install, which the standard
        image does not ship).
    freesurfer_recon_all : bool, optional
        With *run_freesurfer*, run ``recon-all`` (default ``True``); set
        ``False`` to run only *freesurfer_subregions* on an existing
        reconstruction.
    freesurfer_subregions : list of str or None, optional
        FreeSurfer subregion segmentations to add: any of
        ``"thalamus"``, ``"hippo-amygdala"``.
    freesurfer_threads : int or None, optional
        Thread count for FreeSurfer.
    create_m2m : bool, optional
        Run SimNIBS ``charm`` to build ``m2m_<id>`` (also runs
        ``subject_atlas`` for ``.annot`` files).
    run_tissue_analysis : bool, optional
        Run tissue-volume and thickness analysis.
    run_qsiprep : bool, optional
        Run QSIPrep DWI preprocessing via Docker.
    run_qsirecon : bool, optional
        Run QSIRecon reconstruction via Docker.
    qsiprep_config : dict or None, optional
        Extra configuration passed to ``run_qsiprep``.
    qsi_recon_config : dict or None, optional
        Extra configuration passed to ``run_qsirecon``.
    extract_dti : bool, optional
        Extract DTI tensor for SimNIBS anisotropic conductivity.
    run_tractography : bool, optional
        Check tractography's inputs (QSIPrep output, unless this run makes it)
        with the others before anything runs. Tractography itself is not run
        here: ``python -m tit.pre`` runs it after this returns, and the job
        route plans it as its own ``tract`` stage.
    skip_existing_outputs : bool, optional
        Skip selected preprocessing steps whose output already exists
        (DICOM conversion: per modality). An output an interrupted run left
        incomplete is never skipped or deleted: the step raises
        ``PreprocessError`` asking for *replace_existing_outputs*.
    replace_existing_outputs : bool, optional
        Permanently delete selected existing outputs before rerunning their
        steps, once each step's inputs and environment were checked again just
        before its deletion. DICOM conversion replaces per modality, and only
        once the new NIfTI is written; a scan whose modality has no
        ``sourcedata`` files is never touched.
    stop_event : object or None, optional
        Threading event used to cancel running steps.
    runner : CommandRunner or None, optional
        Subprocess runner used to stream command output.
    bids_filters : dict or None, optional
        Which raw image each step reads when a subject has several, for every
        subject of the run: ``{"t1w": {"session": "01"}, "t2w": ..., "dwi": ...,
        "fmap": ...}`` (the ``--bids-filter-file`` shape; see :mod:`tit.bids`).

    Returns
    -------
    int
        ``0`` once every subject's selected steps have finished. A failure
        raises (see Raises); ``1`` is never returned.

    Raises
    ------
    PreprocessError
        If no subjects are provided, both *skip_existing_outputs* and
        *replace_existing_outputs* are set, a required input is missing
        for a selected step (checked for every subject before anything
        runs), or a preprocessing step fails.
    PreprocessCancelled
        If *stop_event* is set during execution.

    Examples
    --------
    >>> from tit.pre import run_pipeline
    >>> run_pipeline(["ernie"], convert_dicom=True, create_m2m=True)  # doctest: +SKIP
    0
    >>> run_pipeline(["ernie", "101"], create_m2m=True,
    ...              charm_options={"denoise": True},
    ...              skip_existing_outputs=True)  # doctest: +SKIP
    0

    See Also
    --------
    run_dicom_to_nifti : DICOM-to-NIfTI conversion step.
    run_fastsurfer : FastSurfer deep-segmentation step.
    run_charm : SimNIBS CHARM head-mesh step.
    run_tissue_analysis : Tissue analysis step.
    run_qsiprep : QSIPrep DWI preprocessing step.
    run_qsirecon : QSIRecon reconstruction step.
    extract_dti_tensor : DTI tensor extraction step.
    """
    from tit.telemetry import track_operation
    from tit import constants as _const

    subject_list = [str(s).strip() for s in subject_ids if str(s).strip()]
    if not subject_list:
        raise PreprocessError("No subjects provided.")
    if skip_existing_outputs and replace_existing_outputs:
        raise PreprocessError(
            "skip_existing_outputs and replace_existing_outputs cannot both be true."
        )
    try:
        bids_filters = validate_filters(bids_filters)
    except ValueError as exc:
        raise PreprocessError(str(exc)) from exc

    pm = get_path_manager()
    project_dir = pm._root()
    input_problems = find_missing_preprocessing_inputs(
        project_dir,
        subject_list,
        convert_dicom=convert_dicom,
        create_m2m=create_m2m,
        run_fastsurfer=run_fastsurfer,
        run_freesurfer=run_freesurfer,
        freesurfer_recon_all=freesurfer_recon_all,
        freesurfer_subregions=freesurfer_subregions or [],
        run_tissue_analysis=run_tissue_analysis,
        run_qsiprep=run_qsiprep,
        run_qsirecon=run_qsirecon,
        extract_dti=extract_dti,
        run_tractography=run_tractography,
        skip_existing_outputs=skip_existing_outputs,
        qsiprep_config=qsiprep_config,
        qsi_recon_config=qsi_recon_config,
        bids_filters=bids_filters,
    )
    if input_problems:
        raise PreprocessError(_format_input_problems(input_problems))

    with track_operation(_const.TELEMETRY_OP_PRE_PIPELINE):
        return _run_pipeline_inner(
            subject_list,
            convert_dicom=convert_dicom,
            run_fastsurfer=run_fastsurfer,
            charm_threads=charm_threads,
            charm_options=charm_options,
            fastsurfer_threads=fastsurfer_threads,
            run_freesurfer=run_freesurfer,
            freesurfer_recon_all=freesurfer_recon_all,
            freesurfer_subregions=freesurfer_subregions,
            freesurfer_threads=freesurfer_threads,
            create_m2m=create_m2m,
            run_tissue_analysis=run_tissue_analysis,
            run_qsiprep=run_qsiprep,
            run_qsirecon=run_qsirecon,
            qsiprep_config=qsiprep_config,
            qsi_recon_config=qsi_recon_config,
            extract_dti=extract_dti,
            skip_existing_outputs=skip_existing_outputs,
            replace_existing_outputs=replace_existing_outputs,
            stop_event=stop_event,
            runner=runner,
            bids_filters=bids_filters,
        )


def _run_pipeline_inner(
    subject_ids,
    *,
    convert_dicom=False,
    run_fastsurfer=False,
    charm_threads=None,
    charm_options=None,
    fastsurfer_threads=None,
    run_freesurfer=False,
    freesurfer_recon_all=True,
    freesurfer_subregions=None,
    freesurfer_threads=None,
    create_m2m=False,
    run_tissue_analysis=False,
    run_qsiprep=False,
    run_qsirecon=False,
    qsiprep_config=None,
    qsi_recon_config=None,
    extract_dti=False,
    skip_existing_outputs=False,
    replace_existing_outputs=False,
    stop_event=None,
    runner=None,
    bids_filters=None,
) -> int:
    """Inner implementation of :func:`run_pipeline`."""
    subject_list = list(subject_ids)
    # One grammar, checked at the entrypoint: `run_pipeline` is reachable from a script and
    # from `simnibs_python -m tit.pre config.json`, neither of which came through the API's
    # own check (tit.server.routes.jobs).
    for sid in subject_list:
        validate_subject_id(sid)

    pm = get_path_manager()
    project_dir = pm._root()

    for sid in subject_list:
        ensure_subject_dirs(project_dir, sid)

    datasets = {"root", "ti-toolbox"}
    if run_fastsurfer:
        datasets.add("fastsurfer")
    if run_freesurfer:
        datasets.add("freesurfer")
    if create_m2m:
        datasets.add("simnibs")
    ensure_dataset_descriptions(project_dir, datasets)
    ensure_bidsignore(project_dir)

    if runner is None:
        runner = CommandRunner(stop_event=stop_event)
    elif stop_event is not None and runner.stop_event is not stop_event:
        runner.stop_event = stop_event

    restore_sigterm = _install_sigterm_handler(runner)

    common = dict(
        charm_threads=charm_threads,
        charm_options=charm_options,
        fastsurfer_threads=fastsurfer_threads,
        run_freesurfer=run_freesurfer,
        freesurfer_recon_all=freesurfer_recon_all,
        freesurfer_subregions=freesurfer_subregions,
        freesurfer_threads=freesurfer_threads,
        qsiprep_config=qsiprep_config,
        qsi_recon_config=qsi_recon_config,
        runner=runner,
        skip_existing_outputs=skip_existing_outputs,
        replace_existing_outputs=replace_existing_outputs,
        bids_filters=bids_filters,
    )

    # One subject at a time: FastSurfer peaks at ~4.8 GiB RSS per subject
    # (docs/dev/DECISIONS.md § 2026-09-03 (One Docker image and a real development loop)), so parallelism across subjects
    # is the job scheduler's memory-budgeted decision (tit.jobs), not a
    # thread pool inside this loop.
    try:
        for sid in subject_list:
            _run_subject_pipeline(
                project_dir,
                sid,
                convert_dicom=convert_dicom,
                run_fastsurfer_step=run_fastsurfer,
                create_m2m=create_m2m,
                run_tissue=run_tissue_analysis,
                run_qsiprep_step=run_qsiprep,
                run_qsirecon_step=run_qsirecon,
                extract_dti_step=extract_dti,
                **common,
            )
    finally:
        restore_sigterm()

    return 0
