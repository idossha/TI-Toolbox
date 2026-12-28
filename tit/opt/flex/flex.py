"""Flex-search optimization for TI stimulation.

Orchestrates multi-start differential-evolution runs, selects the best
result, and writes a manifest + HTML report.

Public API
----------
run_flex_search
    Run differential-evolution electrode placement optimization.

See Also
--------
tit.opt.config.FlexConfig : Input configuration.
tit.opt.config.FlexResult : Output result container.
tit.opt.flex.builder : SimNIBS object construction used internally.
"""

import fnmatch
import logging
import os
import re
import shutil
import time
from pathlib import Path

import numpy as np

from tit import constants as const
from tit.cpu import job_cpus
from tit.opt.config import FlexConfig, FlexResult, _as_list
from tit.logger import add_file_handler, stage_heartbeat
from tit.paths import (
    eeg_net_stem,
    get_path_manager,
    is_junk,
    iter_real,
    missing_dti_tensor,
)
from . import builder, utils
from .skin_visualization import create_valid_skin_region_visualization


def run_flex_search(
    config: FlexConfig,
    *,
    report: bool = True,
    reachable_roi_mean: float | None = None,
) -> FlexResult:
    """Run differential-evolution electrode placement optimization.

    Uses ``scipy.optimize.differential_evolution`` (via SimNIBS
    ``TesFlexOptimization``) to find electrode positions that maximize
    field strength, peak intensity, or focality in a target ROI.

    Multiple independent restarts (controlled by
    ``config.n_multistart``) are executed sequentially; the best run's
    output is promoted to the base output folder.

    ``config.mode`` ``"flex_adaptive"`` or ``"flex_multi_threshold"`` runs
    :func:`~tit.opt.flex.drivers.run_adaptive_focality` or
    :func:`~tit.opt.flex.drivers.run_multi_threshold` instead (they write
    their own report; *report* applies to a single run).

    A relative ``output_folder`` names a run folder under the subject's
    ``flex-search/`` directory.

    An existing ``output_folder`` is re-used in place: the outputs a
    previous run wrote there (:data:`RUN_OUTPUTS`) are removed first, so
    the folder describes exactly this run; other files are left alone.

    Parameters
    ----------
    config : FlexConfig
        Fully specified optimization configuration including subject,
        ROI definition, electrode geometry, and DE hyperparameters.
    report : bool, optional
        Write the flex-search report (default). The adaptive and multi-threshold
        drivers pass ``False`` for their intermediate steps and write one
        report for the job's own folder.
    reachable_roi_mean : float, optional
        Mean ROI field (V/m) of the drivers' calibration run, quoted in the warning when a
        threshold-focality winner is no better than no field.

    Returns
    -------
    FlexResult
        ``success``, ``output_folder`` (the run directory under the
        subject's ``flex-search/``), per-restart ``function_values``,
        ``best_value`` and ``best_run_index``.

    Raises
    ------
    ValueError
        If the subject's m2m directory or head mesh is missing, a
        referenced ROI/atlas/EEG-net file is missing, ``cpus`` or
        ``n_multistart`` is below 1, ``min_electrode_distance`` is not
        positive, ``enable_mapping`` is set without ``eeg_net``, or an
        ``"ellipse"`` electrode has unequal dimensions (flex-search
        supports circular electrodes only).

    Notes
    -----
    When every restart fails the function does not raise: it returns a
    :class:`FlexResult` with ``success=False``, ``best_value=inf`` and
    ``best_run_index=-1``.  Always check ``result.success``.

    Examples
    --------
    >>> from tit.opt import FlexConfig, run_flex_search
    >>> cfg = FlexConfig(
    ...     subject_id="ernie", goal="mean", postproc="max_TI", current_mA=1.0,
    ...     electrode=FlexConfig.ElectrodeConfig(shape="ellipse", dimensions=[8.0, 8.0]),
    ...     roi=FlexConfig.SphericalROI(x=-35.0, y=5.0, z=5.0, radius=10.0, use_mni=True),
    ...     n_multistart=3, output_folder="insula_mean",
    ... )
    >>> res = run_flex_search(cfg)  # doctest: +SKIP
    >>> res.success, res.best_run_index, len(res.function_values)  # doctest: +SKIP
    (True, 1, 3)

    See Also
    --------
    FlexConfig : Configuration dataclass for flex-search.
    FlexResult : Result container with per-restart function values.
    tit.opt.ex.ex.run_ex_search : Alternative exhaustive grid search.
    """
    from tit.telemetry import track_operation
    from tit import constants as const

    from tit.opt.masks import validate_mask_paths

    if config.mode is not FlexConfig.Mode.FLEX:
        from .drivers import run_adaptive_focality, run_multi_threshold

        if config.mode is FlexConfig.Mode.FLEX_ADAPTIVE:
            return run_adaptive_focality(config)
        return run_multi_threshold(config)

    validate_mask_paths(config)
    _validate_flex_inputs(config)
    # Set up file logging -- capture both tit and simnibs output -- for this run only.
    logs_dir = get_path_manager().logs(config.subject_id)
    os.makedirs(logs_dir, exist_ok=True)
    log_file = os.path.join(
        logs_dir, f'flex_search_{time.strftime("%Y%m%d_%H%M%S")}.log'
    )
    handlers = [
        (name, add_file_handler(log_file, logger_name=name))
        for name in (f"tit.opt.flex.{config.subject_id}", "simnibs")
    ]
    try:
        with track_operation(const.TELEMETRY_OP_FLEX_SEARCH):
            return _run_flex_search_inner(
                config, report=report, reachable_roi_mean=reachable_roi_mean
            )
    finally:
        for name, handler in handlers:
            logging.getLogger(name).removeHandler(handler)
            handler.close()


#: What a flex-search run, or a sweep built from runs, writes into its folder: restart folders
#: (all digits), the promoted SimNIBS outputs, the ROI plate, the manifest, the net mapping and
#: a sweep's point folders and summary. ``mean_calibration/`` is not listed: the adaptive driver
#: runs its focality step into the folder that already holds it.
RUN_OUTPUTS = (
    "candidate_history",
    "flex_meta.json",
    "electrode_positions.json",
    "electrode_mapping*.json",
    "electrode_channel_*_array_*.png",
    "summary.txt",
    "roi.png",
    "roi.tetravox.json",
    "roi_mask.nii*",
    "valid_skin_region.png",
    ".lg.png",
    "*_tes_flex_opt*",
    "simnibs_optimization_*.log",
    "simnibs_simulation_*.mat",
    "final_sim_*",
    "multi_threshold_results.json",
    # Written for a multi-threshold sweep up to v3.1.3.
    "pareto_results.json",
    "pareto_sweep_plot.png",
    "[0-9]*_roi*_nonroi*",
)


def clear_previous_run(folder: str, logger: logging.Logger | None = None) -> None:
    """Remove a previous run's :data:`RUN_OUTPUTS` from *folder*, leaving anything else.

    Without this a re-run into the same folder crashed on an aborted run's ``00/candidates.csv``
    (the recorder creates it exclusively) and, after a finished run, kept its extra
    ``candidate_history/NN``, ``electrode_mapping_<net>.json`` and ``final_sim_*`` beside the new
    manifest. The server asks before a job replaces an existing run folder.
    """
    removed = []
    # Listed up front: readdir after a removal is unspecified on some (bind-mount, FUSE) filesystems.
    for entry in list(os.scandir(folder)):  # junk-ok: removes only run-output names
        name = entry.name
        if not (
            name.isdigit() or any(fnmatch.fnmatchcase(name, p) for p in RUN_OUTPUTS)
        ):
            continue
        if entry.is_dir(follow_symlinks=False):
            shutil.rmtree(entry.path)
        else:
            os.remove(entry.path)
        removed.append(name)
    if removed and logger is not None:
        logger.info(
            f"Replaced the previous run in {folder}: removed {', '.join(sorted(removed))}"
        )


def _validate_flex_inputs(config: FlexConfig) -> None:
    """Validate user-controlled flex-search inputs before telemetry starts."""
    pm = get_path_manager()
    m2m_dir = Path(pm.m2m(config.subject_id))
    if not m2m_dir.is_dir():
        raise ValueError(
            f"SimNIBS m2m directory not found for subject {config.subject_id}: {m2m_dir}. "
            "Run preprocessing/CHARM before flex-search."
        )
    tensor = missing_dti_tensor(str(m2m_dir), config.anisotropy_type)
    if tensor:
        raise ValueError(
            f"anisotropy_type {config.anisotropy_type!r} needs the subject's DTI tensor "
            f"{tensor}, which does not exist. {const.DTI_TENSOR_FIX}"
        )
    _require_file(
        m2m_dir / f"{config.subject_id}.msh",
        "SimNIBS head mesh",
    )
    if config.cpus is not None and config.cpus < 1:
        raise ValueError("Flex-search cpus must be >= 1.")
    if config.n_multistart < 1:
        raise ValueError("Flex-search n_multistart must be >= 1.")
    if config.min_electrode_distance <= 0:
        raise ValueError("min_electrode_distance must be positive.")
    if config.enable_mapping:
        _require_file(
            utils.eeg_net_csv_path(pm.eeg_positions(config.subject_id), config.eeg_net),
            "mapped EEG net",
        )
    if config.skin_visualization_net:
        _require_file(
            utils.eeg_net_csv_path(
                pm.eeg_positions(config.subject_id), config.skin_visualization_net
            ),
            "skin visualization EEG net",
        )
    if config.avoid_landmark_regions and config.skin_region_margin_mm > 0:
        _require_file(
            Path(pm.eeg_positions(config.subject_id)) / "Fiducials.csv",
            "SimNIBS fiducials",
        )

    for label, roi in (("ROI", config.roi), ("non-ROI", config.non_roi)):
        if roi is None:
            continue
        _validate_roi_input(label, roi)
    if config.postproc is FlexConfig.FieldPostproc.TI_ALONG:
        from tit.tract.target import mask_selection

        mask_selection(pm, config.subject_id, config.roi.atlas_path)


def _require_file(path: Path, description: str) -> None:
    if not path.is_file():
        raise ValueError(f"{description} file not found: {path}")


def _validate_roi_input(label: str, roi) -> None:
    """Check ``roi.atlas_path`` exists on disk -- scalar or a region-union list.

    ``AtlasROI``/``SubcorticalROI.atlas_path`` is ``str | list[str]`` (PR #130's ROI
    unions: one entry per region, often repeating the same file for several labels
    within one hemisphere/atlas -- see the maintainer's own failing config,
    ``atlas_path: [path, path, path]`` for three DK40 labels). ``Path(atlas_path)``
    on a list raises ``TypeError: expected str, bytes or os.PathLike object, not
    list`` before any real validation runs (job ``c45cb53b0e864d02``); ``_as_list``
    plus de-duplication checks every distinct file once, matching how
    :mod:`tit.opt.flex.utils`/``builder`` already read this same field downstream.
    """
    atlas_path = getattr(roi, "atlas_path", None)
    if not atlas_path:
        return

    for path in dict.fromkeys(_as_list(atlas_path)):
        _require_file(Path(path), f"{label} atlas")


def confirm_roi(config, pm, out_dir: str) -> list:
    """Write the ROI plate for this search's volume target, in whatever space.

    Subject space is not exempt: an atlas label with detached islands or a mask
    off by a slice fails the same way an MNI transform does, and neither is
    visible in any number the search produces.
    """
    from tit.roi_confirmation import confirm_rois

    roi = getattr(config, "roi", None)
    if roi is None or not getattr(roi, "atlas_path", None):
        return []
    space = str(getattr(roi, "atlas_space", "subject")).lower()
    paths = roi.atlas_path if isinstance(roi.atlas_path, list) else [roi.atlas_path]
    labels = roi.label if isinstance(roi.label, list) else [roi.label]
    if len(paths) == 1 and len(labels) > 1:
        paths = paths * len(labels)
    entries = [
        {"atlas_path": path, "label": label, "space": space}
        for path, label in zip(paths, labels)
    ]
    return confirm_rois(entries, m2m=pm.m2m(config.subject_id), out_dir=out_dir)


def _confirm_roi_message(config) -> str:
    """The console line for :func:`confirm_roi`, naming the slow part when there is one."""
    roi = getattr(config, "roi", None)
    space = str(getattr(roi, "atlas_space", "subject") or "subject").lower()
    if roi is not None and getattr(roi, "atlas_path", None) and space == "mni":
        return "Confirming ROI placement (warping the MNI atlas into subject space)"
    return "Confirming ROI placement"


def _run_flex_search_inner(
    config: FlexConfig,
    report: bool = True,
    reachable_roi_mean: float | None = None,
) -> FlexResult:
    """Inner implementation of :func:`run_flex_search` (unwrapped)."""
    from .manifest import write_manifest
    from .objectives import no_better_than_no_field, no_field_warning
    from .utils import generate_label, generate_run_dirname

    pm = get_path_manager()
    logger = logging.getLogger(f"tit.opt.flex.{config.subject_id}")

    n = config.n_multistart

    # Resolve base output folder; a relative name is a run under flex-search/, as the server's.
    flex_root = pm.flex_search(config.subject_id)
    if config.output_folder:
        base_folder = os.path.join(flex_root, config.output_folder)
    else:
        os.makedirs(flex_root, exist_ok=True)
        dirname = generate_run_dirname(flex_root)
        base_folder = os.path.join(flex_root, dirname)

    os.makedirs(base_folder, exist_ok=True)
    clear_previous_run(base_folder, logger)

    # The ROI is resolved into this subject BEFORE any optimisation runs, and
    # leaves a plate and a JSON behind: a misplaced ROI is the one error here
    # that no later number can reveal (tit/roi_confirmation.py). An MNI atlas
    # label is warped into subject space here (1-2 min under emulation) with
    # nothing else to say meanwhile, so the heartbeat keeps the console alive.
    with stage_heartbeat(logger, _confirm_roi_message(config)):
        confirm_roi(config, pm, base_folder)

    fvals = np.full(n, float("inf"))

    folders = [os.path.join(base_folder, f"{i:02d}") for i in range(n)]
    # Winning channel current split per restart; stays None unless the
    # optional current-ratio search ran (see objectives.install_ratio_search).
    splits: list[tuple[float, float] | None] = [None] * n
    roi_means: list[float | None] = [None] * n

    # -- Run optimizations --
    for i in range(n):
        opt = builder.build_optimization(config)
        opt.output_folder = folders[i]
        os.makedirs(opt.output_folder, exist_ok=True)
        builder.configure_optimizer_options(opt, config, logger)

        recorder = getattr(opt, "_candidate_recorder", None)
        try:
            # The CPU budget the plan admitted this job with (TIT_JOB_CPUS; the global CPU
            # limit outside a job), so SimNIBS gets the number the plan panel showed rather
            # than its own internal default; an explicit `cpus` is clamped to it.
            budget = job_cpus()
            opt.run(cpus=min(config.cpus, budget) if config.cpus else budget)
            if recorder is not None:
                recorder.finalize(opt)
        finally:
            if recorder is not None:
                recorder.close()
            # Keep every restart's compact records before winner promotion
            # removes the temporary solver directories.
            history = Path(base_folder) / "candidate_history" / f"{i:02d}"
            for name in (
                "candidates.csv",
                "candidate_geometry.jsonl",
                "candidate_manifest.json",
            ):
                source = Path(folders[i]) / name
                if source.is_file():
                    history.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(source), str(history / name))
        # A finite optimizer penalty is not evidence of a valid montage. The
        # recorder ties the returned optimum to its successfully evaluated pose.
        if (
            getattr(opt, "_accepted_candidate_valid", False) is True
            and getattr(opt, "_accepted_candidate_id", None)
            and np.isfinite(opt.optim_funvalue)
        ):
            fvals[i] = opt.optim_funvalue
        else:
            logger.warning("Restart %d did not accept a recorded valid candidate", i)
        splits[i] = getattr(opt, "_best_current_split", None)
        roi_means[i] = getattr(opt, "_accepted_roi_mean", None)

    # -- Select best --
    valid_mask = np.isfinite(fvals)
    if not valid_mask.any():
        logger.error("All optimization runs failed")
        result = FlexResult(
            success=False,
            output_folder=base_folder,
            function_values=fvals.tolist(),
            best_value=float("inf"),
            best_run_index=-1,
        )
        label = generate_label(config)
        write_manifest(base_folder, config, result, label)
        if report:
            _write_report(config, base_folder, logger)
        return result

    best_idx = int(np.argmin(np.where(valid_mask, fvals, np.inf)))
    logger.info(f"Best run: #{best_idx + 1} (value={fvals[best_idx]:.6f})")

    warning = None
    if config.goal == FlexConfig.OptGoal.FOCALITY and no_better_than_no_field(
        fvals[best_idx]
    ):
        warning = no_field_warning(
            config.thresholds, roi_means[best_idx], reachable_roi_mean
        )
        logger.warning(warning)

    # -- Promote best to base folder --
    best_folder = folders[best_idx]
    for path in iter_real(best_folder):
        # SimNIBS draws each electrode's outline, which only repeats the configured size.
        if fnmatch.fnmatchcase(path.name, "electrode_channel_*_array_*.png"):
            continue
        src, dst = str(path), os.path.join(base_folder, path.name)
        if os.path.isdir(src):
            if os.path.exists(dst):
                shutil.rmtree(dst)
            shutil.copytree(
                src, dst, ignore=lambda _, names: [n for n in names if is_junk(n)]
            )
        else:
            shutil.copy2(src, dst)

    # -- Name the net mapping as every reader expects --
    # SimNIBS's mapping step (enable_mapping) writes `electrode_mapping.json`; the catalog, the
    # Simulator and `resolve_flex_montage` read `electrode_mapping_<net>.json`.
    mapping = os.path.join(base_folder, "electrode_mapping.json")
    if config.eeg_net and os.path.isfile(mapping):
        net = eeg_net_stem(config.eeg_net)
        os.replace(mapping, os.path.join(base_folder, f"electrode_mapping_{net}.json"))

    # -- Clean up the "Goal:" line in summary.txt --
    # For callable goals (e.g. focality_tf), SimNIBS logs repr(opt.goal),
    # which prints the raw closure object instead of a readable label.
    summary_path = os.path.join(base_folder, "summary.txt")
    if os.path.isfile(summary_path):
        with open(summary_path, "r") as f:
            summary_text = f.read()
        summary_text = re.sub(
            r"^Goal:(\s*).*$",
            lambda m: f"Goal:{m.group(1)}{config.goal.value}",
            summary_text,
            count=1,
            flags=re.MULTILINE,
        )
        if config.postproc is FlexConfig.FieldPostproc.TI_ALONG:
            # SimNIBS knows this score as its "dir_TI", at the fibers' own points.
            summary_text = summary_text.replace("['dir_TI']", "['ti_along']", 1)
        if warning:
            summary_text = f"WARNING: {warning}\n\n{summary_text}"
        with open(summary_path, "w") as f:
            f.write(summary_text)

    # -- Cleanup temp subdirs --
    for folder in folders:
        if os.path.isdir(folder):
            shutil.rmtree(folder)

    # -- Valid skin-region visualization --
    create_valid_skin_region_visualization(config, base_folder, logger)

    result = FlexResult(
        success=True,
        output_folder=base_folder,
        function_values=fvals.tolist(),
        best_value=float(fvals[best_idx]),
        best_run_index=best_idx,
    )

    # -- Write manifest --
    label = generate_label(config)
    write_manifest(
        base_folder,
        config,
        result,
        label,
        current_split=splits[best_idx],
        warning=warning,
    )
    if report:
        _write_report(config, base_folder, logger)

    return result


def _write_report(config: FlexConfig, run_dir: str, logger) -> None:
    """Write the flex-search report from the run folder; a report never fails the run."""
    from tit.reporting.generators.flex_search import create_flex_search_report

    try:
        path = create_flex_search_report(
            get_path_manager().project_dir, config.subject_id, run_dir
        )
        logger.info(f"Flex-search report: {path}")
    except Exception as exc:  # the optimisation stands without its report
        logger.warning(f"Flex-search report could not be written: {exc}")
