"""Multipolar (four-channel) exhaustive search optimization.

Public API: ``run_m_ex_search(config) -> MExResult``
"""

import csv
import logging
import os
import time
from pathlib import Path


from tit import constants as const
from tit.telemetry import track_operation
from tit.logger import add_file_handler
from tit.opt.masks import validate_mask_paths
from tit.opt.config import MExConfig, MExResult
from tit.opt.ex.ex import refuse_electrodes_off_leadfield
from tit.opt.ex.results import process_and_save
from tit.opt.ex.roi import (
    atlas_roi_entries,
    confirm_atlas_targets,
    mni_roi_files_to_subject_space,
)
from tit.opt.ex.symmetry import build_symmetry_mirror_map
from tit.paths import get_path_manager

from .engine import MExSearchEngine
from .logic import count_multipolar_combinations, explain_zero_multipolar_combinations


@track_operation(const.TELEMETRY_OP_MEX_SEARCH)
def run_m_ex_search(config: MExConfig) -> MExResult:
    """Run an exhaustive four-channel (eight-electrode) mTI search over a leadfield.

    Enumerates every four-channel combination allowed by
    ``config.electrodes`` at one fixed ``current_mA`` per channel, scores each
    candidate with the joint K-pair envelope maximum
    (:func:`tit.calc.envelope_max`), and writes a ranked CSV plus a
    config JSON under the subject's ``m-ex-search/`` folder.

    Parameters
    ----------
    config : MExConfig
        Fully specified search configuration.

    Returns
    -------
    MExResult
        ``success``, ``output_dir``, ``n_combinations`` evaluated, and the
        ``results_csv`` / ``config_json`` paths.

    Raises
    ------
    ValueError
        If no candidate montage can be enumerated, an electrode is not in
        the leadfield (raised before it is loaded), a referenced ROI CSV or
        atlas file does not exist, or the ROI selects no leadfield mesh
        element (raised before the search; no results are written).
    FileNotFoundError
        If ``config.leadfield_hdf`` cannot be found under the subject's
        ``leadfields/`` directory.

    Examples
    --------
    >>> from tit.opt import MExConfig, run_m_ex_search
    >>> cfg = MExConfig(
    ...     subject_id="ernie",
    ...     leadfield_hdf="ernie_leadfield_EEG10-10_UI_Jurak_2007.hdf5",
    ...     roi_name="L-Insula",
    ...     electrodes=MExConfig.PoolElectrodes(
    ...         electrodes=["Fp1", "Fp2", "F3", "F4", "C3", "C4", "P3", "P4"]),
    ...     current_mA=1.0,
    ... )
    >>> res = run_m_ex_search(cfg)  # doctest: +SKIP
    >>> res.success, res.n_combinations  # doctest: +SKIP
    (True, 105)

    See Also
    --------
    MExConfig : Configuration dataclass for this search.
    MExResult : Returned container.
    tit.opt.ex.ex.run_ex_search : Two-channel (TI) variant.
    """
    return _run_m_ex_search_inner(config)


def _run_m_ex_search_inner(config: MExConfig) -> MExResult:
    validate_mask_paths(config)
    pm = get_path_manager()

    logs_dir = pm.logs(config.subject_id)
    os.makedirs(logs_dir, exist_ok=True)
    log_file = os.path.join(
        logs_dir, f'm_ex_search_{time.strftime("%Y%m%d_%H%M%S")}.log'
    )
    logger_name = f"tit.opt.m_ex_search.{config.subject_id}"
    handlers = [
        (name, add_file_handler(log_file, logger_name=name))
        for name in (logger_name, "simnibs")
    ]
    try:
        return _m_ex_search(config, pm, logging.getLogger(logger_name))
    finally:
        # One process may run many searches (a notebook): close this run's log file.
        for name, handler in handlers:
            logging.getLogger(name).removeHandler(handler)
            handler.close()


def _m_ex_search(config, pm, logger):
    logger.info("%s\nmTI Multipolar Exhaustive Search\n%s", "=" * 60, "=" * 60)
    logger.info("Project: %s", pm.project_dir)
    logger.info("Subject: %s", config.subject_id)

    run_name = config.run_name or time.strftime("%Y%m%d_%H%M%S")
    output_dir = pm.m_ex_search_run(config.subject_id, run_name)

    if isinstance(config.electrodes, MExConfig.PoolElectrodes):
        buckets_or_pool = config.electrodes.electrodes
        all_combinations = True
        symmetry_mirror_map = None
    else:
        buckets_or_pool = {
            "e1_plus": config.electrodes.e1_plus,
            "e1_minus": config.electrodes.e1_minus,
            "e2_plus": config.electrodes.e2_plus,
            "e2_minus": config.electrodes.e2_minus,
            "e3_plus": config.electrodes.e3_plus,
            "e3_minus": config.electrodes.e3_minus,
            "e4_plus": config.electrodes.e4_plus,
            "e4_minus": config.electrodes.e4_minus,
        }
        all_combinations = False
        symmetry_mirror_map = build_symmetry_mirror_map(config, pm, logger)

    # Enumeration is cheap and independent of the leadfield: fail before
    # loading it (and before creating the run directory) when there is
    # nothing to evaluate.
    n_candidates = count_multipolar_combinations(
        buckets_or_pool,
        all_combinations=all_combinations,
        symmetry_mirror_map=symmetry_mirror_map,
        symmetry_pairing=config.symmetry_pairing,
    )
    if n_candidates == 0:
        reason = explain_zero_multipolar_combinations(
            buckets_or_pool,
            all_combinations=all_combinations,
            symmetry_mirror_map=symmetry_mirror_map,
            symmetry_pairing=config.symmetry_pairing,
        )
        raise ValueError(f"m-ex-search has no candidate montages to evaluate: {reason}")
    logger.info("Candidate montages: %d", n_candidates)

    leadfield_path = os.path.join(
        pm.leadfields(config.subject_id), config.leadfield_hdf
    )
    labels = (
        buckets_or_pool
        if all_combinations
        else [label for bucket in buckets_or_pool.values() for label in bucket]
    )
    refuse_electrodes_off_leadfield("m-ex-search", labels, leadfield_path)

    os.makedirs(output_dir, exist_ok=True)
    logger.info("Output: %s", output_dir)

    # Mirrors tit/opt/ex/ex.py. roi_names=[] means "no spherical centers",
    # which is how an atlas-only target is expressed -- roi_name is then just
    # the naming label and no CSV is read.
    roi_names = config.roi_names if config.roi_names is not None else [config.roi_name]
    roi_dir = pm.rois(config.subject_id)
    if roi_names and config.roi_coordinate_space == "mni":
        roi_files = mni_roi_files_to_subject_space(
            roi_names, roi_dir, pm.m2m(config.subject_id), output_dir, logger
        )
    else:
        roi_files = [os.path.join(roi_dir, name) for name in roi_names]
    if len(roi_files) > 1:
        logger.info("Combining %d ROIs into one target: %s", len(roi_files), roi_names)

    # Every atlas target is resolved into the subject first, and leaves an ROI
    # plate and a JSON in the run folder (tit/roi_confirmation.py): a misplaced
    # ROI is invisible in every number this search produces.
    confirm_atlas_targets(config, pm.m2m(config.subject_id), output_dir)

    atlas_entries = atlas_roi_entries(
        config, pm.m2m(config.subject_id), os.path.join(output_dir, "masks")
    )
    if atlas_entries:
        logger.info("Adding %d atlas ROI target(s)", len(atlas_entries))
        roi_files = roi_files + atlas_entries
    roi_target = roi_files

    engine = MExSearchEngine(leadfield_path, roi_target, config.roi_name, logger)
    engine.initialize(roi_radius=config.roi_radius)
    results = engine.run(
        buckets_or_pool,
        all_combinations,
        output_dir,
        current_mA=config.current_mA,
        symmetry_mirror_map=symmetry_mirror_map,
        symmetry_pairing=config.symmetry_pairing,
        n_jobs=config.n_jobs,
    )

    output_info = process_and_save(
        results, config, output_dir, logger, leadfield_path=leadfield_path
    )
    logger.info("Config: %s", output_info["config_json_path"])
    logger.info("CSV: %s", output_info["csv_path"])
    _write_report(config.subject_id, output_dir, logger)

    return MExResult(
        success=True,
        output_dir=output_dir,
        n_combinations=len(results),
        results_csv=output_info.get("csv_path"),
        config_json=output_info.get("config_json_path"),
    )


def _write_report(subject_id: str, run_dir: str, logger) -> None:
    """Write the mEx-search report (the ex-search page, four channels); never fails the search."""
    from tit.reporting.generators.ex_search import create_ex_search_report

    try:
        path = create_ex_search_report(
            get_path_manager().project_dir, subject_id, run_dir
        )
        logger.info("mEx-search report: %s", path)
    except Exception as exc:  # the search results stand without their report
        logger.warning("mEx-search report could not be written: %s", exc)
