"""Flex-search output manifest (``flex_meta.json``).

Every flex-search run writes a manifest alongside its outputs.
This is the single source of truth for run metadata -- downstream
consumers (simulator, GUI) read this instead of parsing folder names.

Public API
----------
write_manifest
    Serialize run metadata to ``flex_meta.json``.
read_manifest
    Load and parse an existing manifest.
MANIFEST_FILENAME
    Canonical filename (``"flex_meta.json"``).
MANIFEST_VERSION
    Integer schema version for forward compatibility.

See Also
--------
tit.opt.flex.flex.run_flex_search : Writes a manifest after each run.
"""

import json
import os
from datetime import datetime

from tit.jobs.spec import current_names
from tit.logger import json_finite
from tit.opt.config import FlexConfig, FlexResult

MANIFEST_FILENAME = "flex_meta.json"
MANIFEST_VERSION = 1


def write_manifest(
    output_folder: str,
    config: FlexConfig,
    result: FlexResult,
    label: str,
    current_split: tuple[float, float] | None = None,
    warning: str | None = None,
) -> str:
    """Write ``flex_meta.json`` to *output_folder*.

    Parameters
    ----------
    output_folder : str
        Directory to write the manifest into.
    config : FlexConfig
        The configuration used for this run.
    result : FlexResult
        The result from the completed run.
    label : str
        Human-readable summary label for GUI display.
    current_split : tuple of float or None
        Optional ``(I1_mA, I2_mA)`` channel split selected by the
        current-ratio search; ``None`` when no ratio search ran.
    warning : str or None
        What a reader must know about a finished run's result: today, that a threshold-focality
        winner is no better than no field.

    Returns
    -------
    str
        Absolute path to the written manifest file.

    See Also
    --------
    read_manifest : Load a previously written manifest.
    """
    data = {
        "version": MANIFEST_VERSION,
        "created": datetime.now().isoformat(timespec="seconds"),
        "subject_id": config.subject_id,
        "goal": (
            str(config.goal.value)
            if hasattr(config.goal, "value")
            else str(config.goal)
        ),
        "postproc": (
            str(config.postproc.value)
            if hasattr(config.postproc, "value")
            else str(config.postproc)
        ),
        "current_mA": config.current_mA,
        "electrode": {
            "shape": config.electrode.shape,
            "dimensions": list(config.electrode.dimensions),
            "gel_thickness": config.electrode.gel_thickness,
        },
        "roi": _serialize_roi(config.roi),
        "non_roi": _serialize_roi(config.non_roi) if config.non_roi else None,
        "non_roi_method": (
            str(config.non_roi_method.value)
            if config.non_roi_method and hasattr(config.non_roi_method, "value")
            else str(config.non_roi_method) if config.non_roi_method else None
        ),
        "thresholds": config.thresholds,
        "intensity_weight": config.intensity_weight,
        "optimize_current_ratio": config.optimize_current_ratio,
        "ratio_total_mA": config.ratio_total_mA,
        "ratio_levels": config.ratio_levels,
        "current_split": (
            [float(current_split[0]), float(current_split[1])]
            if current_split is not None
            else None
        ),
        "n_multistart": config.n_multistart,
        # Flex-search places exactly two electrode pairs (one per TI channel).
        "n_pairs": 2,
        # The net the run's electrodes were mapped onto (electrode_mapping_<net>.json).
        "eeg_net": config.eeg_net if config.enable_mapping else None,
        "min_electrode_distance": config.min_electrode_distance,
        "result": {
            "success": result.success,
            "best_value": result.best_value,
            "best_run_index": result.best_run_index,
            "all_values": result.function_values,
            "warning": warning,
        },
        # A multi-threshold sweep fills this in on the promoted copy
        # (tit.opt.flex.multi_threshold.save_results); a single run has none.
        "multi_threshold": None,
        "label": label,
    }

    path = os.path.join(output_folder, MANIFEST_FILENAME)
    # A failed restart's objective is inf; strict JSON (RFC 8259, the browser's JSON.parse)
    # has no Infinity, so non-finite values are written as null.
    with open(path, "w") as f:
        json.dump(json_finite(data), f, indent=2, allow_nan=False)
    return path


def read_manifest(output_folder: str) -> dict | None:
    """Read ``flex_meta.json`` from a folder.

    Parameters
    ----------
    output_folder : str
        Directory that should contain the manifest.

    Returns
    -------
    dict or None
        Parsed manifest dict, or ``None`` if missing or invalid.

    See Also
    --------
    write_manifest : Create a new manifest.
    """
    path = os.path.join(output_folder, MANIFEST_FILENAME)
    if not os.path.isfile(path):
        return None
    try:
        with open(path) as f:
            return current_names(json.load(f))
    except (json.JSONDecodeError, OSError):
        return None


def _serialize_roi(roi) -> dict:
    """Convert an ROI spec to a plain dict with a ``type`` discriminator."""
    if isinstance(roi, FlexConfig.SphericalROI):
        d = {
            "type": "spherical",
            "x": roi.x,
            "y": roi.y,
            "z": roi.z,
            "radius": roi.radius,
            "use_mni": roi.use_mni,
            "volumetric": roi.volumetric,
        }
        if roi.volumetric:
            d["tissues"] = roi.tissues
        return d
    if isinstance(roi, FlexConfig.AtlasROI):
        return {
            "type": "atlas",
            "atlas_path": roi.atlas_path,
            "label": roi.label,
            "hemisphere": roi.hemisphere,
        }
    if isinstance(roi, FlexConfig.SubcorticalROI):
        return {
            "type": "subcortical",
            "atlas_path": roi.atlas_path,
            "label": roi.label,
            "atlas_space": roi.atlas_space,
            "tissues": roi.tissues,
        }
    raise ValueError(f"Unknown ROI type: {type(roi)}")
