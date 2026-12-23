"""Multi-threshold sweep: one focality optimization per pair of thresholds.

Provides data structures and functions for running a Cartesian-product
sweep over (ROI%, non-ROI%) threshold combinations for TI stimulation
focality optimization.  After all combinations are run, the results are
saved as JSON, and the best point's outputs are promoted into the sweep folder.

Each pair's score is measured against its own thresholds, so scores of different pairs
are not directly comparable.

All thresholds are expressed as percentages of ``achievable_ROI_mean``
-- the mean field in the target ROI at the mean-optimal electrode
configuration obtained in step 1 of the adaptive workflow.

Public API
----------
SweepPoint
    One (roi_pct, nonroi_pct) combination in the sweep grid.
MultiThresholdResult
    Result container for a completed sweep.
compute_sweep_grid
    Build the Cartesian product of threshold percentages.
build_focality_config
    Produce a :class:`~tit.opt.config.FlexConfig` for one sweep point.
build_multi_threshold_manifest_data
    Build the ``multi_threshold`` section for ``flex_meta.json``.
save_results
    Persist sweep results to disk (JSON + best-run promotion).

See Also
--------
tit.opt.flex.flex.run_flex_search : Called once per sweep point.
tit.opt.flex.drivers.run_multi_threshold : The driver that runs the sweep.
"""

import copy
import json
import os
import shutil
from dataclasses import dataclass, field
from itertools import product

from tit.opt.config import FlexConfig
from tit.opt.flex.objectives import no_better_than_no_field
from tit.paths import is_junk, iter_real

# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------


@dataclass
class SweepPoint:
    """One (roi_pct, nonroi_pct) combination in the sweep grid.

    Attributes
    ----------
    roi_pct : float
        ROI threshold expressed as a percentage (e.g. 80.0).
    nonroi_pct : float
        Non-ROI threshold expressed as a percentage (e.g. 20.0).
    roi_threshold : float
        Absolute ROI threshold in V/m
        (``roi_pct / 100 * achievable_ROI_mean``).
    nonroi_threshold : float
        Absolute non-ROI threshold in V/m.
    run_index : int
        Zero-based index; determines the subfolder name.
    output_folder : str
        Absolute path to this run's output directory.
    focality_score : float or None
        ``optim_funvalue`` returned by SimNIBS (lower is better; no
        field at all scores about -41.42).  ``None`` until the run
        completes successfully.
    status : str
        One of ``"pending"``, ``"running"``, ``"done"``, ``"failed"``.
    """

    roi_pct: float
    nonroi_pct: float
    roi_threshold: float
    nonroi_threshold: float
    run_index: int
    output_folder: str
    focality_score: float | None = None
    status: str = "pending"

    @property
    def no_better_than_no_field(self) -> bool:
        """Whether this pair's best montage scored no better than no field at all."""
        return self.focality_score is not None and no_better_than_no_field(
            self.focality_score
        )


@dataclass
class MultiThresholdResult:
    """Result container for a completed (or in-progress) sweep.

    Attributes:
        config: The threshold percentages swept.
        achievable_roi_mean: Mean field strength in V/m from step-1 mean optimization.
        points: Ordered list of :class:`SweepPoint` objects (one per combo).
    """

    config: FlexConfig.MultiThresholdConfig
    achievable_roi_mean: float
    points: list


# ---------------------------------------------------------------------------
# Grid computation
# ---------------------------------------------------------------------------


def compute_sweep_grid(
    roi_pcts: list,
    nonroi_pcts: list,
    achievable_roi_mean: float,
    base_output_folder: str,
) -> list:
    """Return the Cartesian product of (roi_pct, nonroi_pct) as SweepPoints.

    Ordering: ``roi_pcts`` outer loop, ``nonroi_pcts`` inner loop.

    Invalid combinations (``nonroi_pct >= roi_pct``) are not filtered here:
    :class:`~tit.opt.config.FlexConfig.MultiThresholdConfig` rejects them when
    the configuration is built, before any run starts.

    Args:
        roi_pcts: Sequence of ROI threshold percentages.
        nonroi_pcts: Sequence of non-ROI threshold percentages.
        achievable_roi_mean: Mean field strength (V/m) from step-1 mean opt.
        base_output_folder: Parent directory; each point gets a numbered
            subdirectory named ``{idx+1:02d}_roi{roi_pct}_nonroi{nonroi_pct}``.

    Returns:
        List of :class:`SweepPoint` objects, one per combination.
    """
    points = []
    for idx, (roi_pct, nonroi_pct) in enumerate(product(roi_pcts, nonroi_pcts)):
        roi_thr = (roi_pct / 100.0) * achievable_roi_mean
        nonroi_thr = (nonroi_pct / 100.0) * achievable_roi_mean
        folder_name = f"{idx + 1:02d}_roi{int(roi_pct)}_nonroi{int(nonroi_pct)}"
        points.append(
            SweepPoint(
                roi_pct=float(roi_pct),
                nonroi_pct=float(nonroi_pct),
                roi_threshold=roi_thr,
                nonroi_threshold=nonroi_thr,
                run_index=idx,
                output_folder=os.path.join(base_output_folder, folder_name),
            )
        )
    return points


# ---------------------------------------------------------------------------
# Config-based focality configuration
# ---------------------------------------------------------------------------


def build_focality_config(base_config: FlexConfig, point: SweepPoint) -> FlexConfig:
    """Return a new FlexConfig with focality goal and thresholds from *point*.

    Creates a shallow copy of *base_config* and sets:

    - ``goal`` to ``"focality"``
    - ``thresholds`` to ``"<nonroi_threshold>,<roi_threshold>"``
    - ``output_folder`` to ``point.output_folder``
    - ``mode`` to ``"flex"`` (one run, so ``run_flex_search`` does not
      dispatch back to the sweep)

    This decouples the sweep from subprocess command-line building
    and allows calling ``run_flex_search()`` directly.

    Args:
        base_config: The template FlexConfig (unchanged).
        point: The sweep point whose thresholds should be applied.

    Returns:
        A new :class:`FlexConfig` instance configured for focality.
    """
    cfg = copy.copy(base_config)
    cfg.goal = FlexConfig.OptGoal.FOCALITY
    cfg.thresholds = f"{point.nonroi_threshold:.4f},{point.roi_threshold:.4f}"
    cfg.output_folder = point.output_folder
    cfg.mode = FlexConfig.Mode.FLEX
    return cfg


# ---------------------------------------------------------------------------
# Manifest data builder
# ---------------------------------------------------------------------------


def build_multi_threshold_manifest_data(result: MultiThresholdResult) -> dict:
    """Build the ``multi_threshold`` section for flex_meta.json from a sweep result.

    Args:
        result: Completed sweep result.

    Returns:
        The ``multi_threshold`` section :func:`save_results` writes into the promoted
        ``flex_meta.json``.
    """
    done = [
        p for p in result.points if p.status == "done" and p.focality_score is not None
    ]
    best_point = None
    if done:
        best = min(done, key=lambda p: p.focality_score)
        best_point = {
            "run_index": best.run_index,
            "roi_pct": best.roi_pct,
            "nonroi_pct": best.nonroi_pct,
            "focality_score": best.focality_score,
        }

    return {
        "roi_pcts": result.config.roi_pcts,
        "nonroi_pcts": result.config.nonroi_pcts,
        "achievable_roi_mean_vm": result.achievable_roi_mean,
        "best_point": best_point,
        "points": [
            {
                "run_index": p.run_index,
                "roi_pct": p.roi_pct,
                "nonroi_pct": p.nonroi_pct,
                "roi_threshold_vm": p.roi_threshold,
                "nonroi_threshold_vm": p.nonroi_threshold,
                "focality_score": p.focality_score,
                "no_better_than_no_field": p.no_better_than_no_field,
                "status": p.status,
            }
            for p in result.points
        ],
    }


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------


def _promote_best_run(result: MultiThresholdResult, base_folder: str) -> str | None:
    """Copy the best run's optimizer output into *base_folder* and delete numbered subdirs.

    The "best" run is the one with the most negative ``focality_score`` (i.e.
    ``min(focality_score)``) across *all* threshold pairs. Decision (2026-10-22): the sweep
    promotes one montage, so it needs one rule, and this is it; ROC scores at different
    thresholds score different things, so the report lists every pair's thresholds and score
    beside the promoted one rather than calling it best in an absolute sense.

    Every point's ``candidate_history`` is kept as ``candidate_history/point_NNN`` (NNN =
    ``run_index``), which the base manifest's ``multi_threshold.best_point.run_index`` names for the
    promoted point.

    Args:
        result: The completed sweep result.
        base_folder: The parent sweep directory.

    Returns:
        Absolute path of the best point's temporary ``output_folder``, or
        ``None`` if no point reached ``status == "done"``.
    """
    # Preserve replayable trials from every threshold pair; scores retain their
    # own threshold provenance and must not be conflated across objectives.
    for index, point in enumerate(result.points):
        history = os.path.join(point.output_folder, "candidate_history")
        if os.path.isdir(history):
            destination = os.path.join(
                base_folder, "candidate_history", f"point_{index:03d}"
            )
            os.makedirs(os.path.dirname(destination), exist_ok=True)
            shutil.move(history, destination)

    done = [
        p for p in result.points if p.status == "done" and p.focality_score is not None
    ]

    if done:
        best = min(done, key=lambda p: p.focality_score)
        if os.path.isdir(best.output_folder):
            for path in iter_real(best.output_folder):
                src, dst = str(path), os.path.join(base_folder, path.name)
                if os.path.isfile(src):
                    shutil.copy2(src, dst)
                elif os.path.isdir(src):
                    if os.path.exists(dst):
                        shutil.rmtree(dst)
                    shutil.copytree(
                        src,
                        dst,
                        ignore=lambda _, names: [n for n in names if is_junk(n)],
                    )
        best_folder = best.output_folder
    else:
        best_folder = None

    # Remove all numbered subdirs regardless of whether a best run was found
    for p in result.points:
        if os.path.isdir(p.output_folder):
            shutil.rmtree(p.output_folder, ignore_errors=True)

    return best_folder


def save_results(result: MultiThresholdResult, output_folder: str) -> str:
    """Persist the sweep results to disk and promote the best run's output.

    Steps:

    1. Copy the best run's optimizer output files into *output_folder*.
    2. Delete all numbered sweep subdirectories.
    3. Write ``multi_threshold_results.json``.

    Args:
        result: The completed (or partially completed) sweep result.
        output_folder: Parent sweep directory (created if necessary).

    Returns:
        Absolute path of the JSON file.
    """
    os.makedirs(output_folder, exist_ok=True)

    # Promote best run's files and clean up numbered subdirs
    _promote_best_run(result, output_folder)

    # The promoted flex_meta.json is the best point's; record the sweep it came from, so the
    # folder describes itself (catalog, report) as a sweep and not as one focality run.
    meta_path = os.path.join(output_folder, "flex_meta.json")
    if os.path.isfile(meta_path):
        from tit.logger import json_finite

        with open(meta_path) as f:
            meta = json.load(f)
        meta["multi_threshold"] = build_multi_threshold_manifest_data(result)
        with open(meta_path, "w") as f:
            json.dump(json_finite(meta), f, indent=2, allow_nan=False)

    json_path = os.path.join(output_folder, "multi_threshold_results.json")

    done = [
        p for p in result.points if p.status == "done" and p.focality_score is not None
    ]
    best_run = None
    if done:
        best_pt = min(done, key=lambda p: p.focality_score)
        best_run = {
            "roi_pct": best_pt.roi_pct,
            "nonroi_pct": best_pt.nonroi_pct,
            "focality_score": best_pt.focality_score,
        }

    data = {
        "achievable_roi_mean_vm": result.achievable_roi_mean,
        "roi_pcts": result.config.roi_pcts,
        "nonroi_pcts": result.config.nonroi_pcts,
        "best_run": best_run,
        "points": [
            {
                "roi_pct": p.roi_pct,
                "nonroi_pct": p.nonroi_pct,
                "roi_threshold_vm": p.roi_threshold,
                "nonroi_threshold_vm": p.nonroi_threshold,
                "focality_score": p.focality_score,
                "no_better_than_no_field": p.no_better_than_no_field,
                "status": p.status,
            }
            for p in result.points
        ],
    }
    with open(json_path, "w") as f:
        json.dump(data, f, indent=2)

    return json_path
