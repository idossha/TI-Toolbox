"""``POST /api/plan/{kind}`` -- resolve what running a config would do.

For every kind this route builds the concrete output directory (or directories, for a batch of
subjects/montages) via :class:`~tit.paths.PathManager` -- the UI never recomputes a path
convention itself (design rule R1) -- reports whether it already exists, estimates the job's
resource cost from :mod:`tit.jobs.costs`, and checks for held lock conflicts via
:mod:`tit.jobs.locks` / :mod:`tit.jobs.api` (empty when the job manager, B1, is not wired up yet
in this environment).

``config`` uses the same kind -> dataclass resolution as
:mod:`tit.server.routes.validate` (:func:`~tit.server.routes.validate.cls_for`) -- a body that
fails validation here fails with the same ``ValueError``/``TypeError`` a
``POST /api/validate/{kind}`` call against it would report, just as a 422 instead of a 200
``{ok: false}`` (a plan cannot be computed for a config that does not even deserialize).

Per-kind output-dir resolution
-------------------------------
``sim``
    One :class:`PlanJob` per ``(subject, montage)``. ``config.montages`` applies to every
    subject in the plan, so an XYZ (free-hand / ``flex_free``) montage there is refused (422)
    when the plan names more than one subject
    (:func:`tit.sim.config.check_xyz_montages_one_subject`); the request body's top-level
    ``montage_sources`` field
    (``contracts/openapi.yaml``'s ``MontageSources`` -- ``{"flex": [{"subject"?, "run",
    "electrode_type"?, "eeg_net"?}], "freehand": [{"subject"?, "name"} | "name"]}``) is
    resolved via :mod:`tit.sim.montage_sources` into extra montages attached **only** to
    their own subject (flex-search runs and freehand stim-configs are inherently
    subject-scoped resources, unlike a plain ``montage_list.json`` entry). For one release,
    the pre-contract convention of the same data nested under ``config["montage_sources"]``
    (with ``run_name``/``subject_id`` field names) is still read as a fallback when the
    top-level field is absent -- see :func:`_montage_sources_for_request`. Either shape is
    ignored by :func:`~tit.config_io.deserialize_config` when read from ``config`` (not a
    ``SimulationConfig`` field).
``flex`` / ``flex_adaptive`` / ``flex_multi_threshold``
    ``config.output_folder`` when set, else a previewed
    :func:`~tit.opt.flex.utils.generate_run_dirname` name under ``flex-search/<subject>/`` (the
    real run may pick a different timestamp if run later -- flagged as a warning).
``ex`` / ``mex``
    ``config.run_name`` or a timestamp, under ``ex-search`` / ``m-ex-search``.
    ``resolved.search_space`` gives the exact combination count from
    :mod:`tit.opt.ex.logic` / :mod:`tit.opt.mex.logic` (never materializing the search),
    after ex's ``min_electrode_distance`` (read from the leadfield's attributes) when
    ``search_space.min_electrode_distance_applied``. A leadfield whose positions cannot be read
    yet (not generated, being written, not the subject's own) gives the unfiltered count and a
    warning; a distance that leaves no montage counts 0 with the runner's refusal as a warning.
``leadfield``
    Existing leadfield lookup via ``LeadfieldGenerator.list_leadfields`` (no SimNIBS import).
``analyzer``
    ``config.output_dir`` when set, else :meth:`PathManager.analysis_output_dir` with the
    same arguments the Analyzer passes (field and tissue included; an atlas analysis named
    by its regions as requested). A ``group`` run plans each subject's own default folder
    (output_dir never reaches them) plus one project-level job (``subject=""``) for the
    group summary folder: ``output_dir``, or the timestamped
    ``group_analysis/<name>_<YYYYmmdd_HHMMSS>`` a run started now would name.
``pre``
    :func:`tit.jobs.plans.plan_preprocessing`'s ``G1``-``G6``/``report`` DAG, flattened to one
    :class:`PlanJob` per *stage* per subject (not one per subject) -- exactly the granularity
    ``POST /api/jobs/groups`` submits. Each stage's ``output_dir`` is a best-effort mapping to
    the directory that stage's flag writes to (see :func:`_pre_stage_output_dir`); its
    ``exists`` is :func:`tit.pre.preflight.existing_outputs_for_step` for that stage -- the
    output the run's skip/replace policy acts on -- not the directory's existence (``G2a``
    and ``G6`` both touch ``m2m_<subject>/``). Under "skip", a stage whose output an
    interrupted run left incomplete gets a warning naming the subject and the stage.
    ``removes`` is :func:`tit.pre.preflight.paths_replace_removes` of those outputs (what
    "replace" deletes, the same list the runner deletes), each with the user content inside
    it; ``keeps`` (conversion only) the hand-placed raw scans conversion never touches. The
    stages run one at a time (one job per product), so the ETA is their sum and the cost is
    one stage's.
``source``
    ``forward`` mode: :meth:`PathManager.forward` per subject. ``fsavg_map`` mode:
    :meth:`PathManager.sim_fsaverage` per ``(subject, simulation)`` pair; it exists when
    that spacing's projection does, and is overwritten with ``fsavg_map.overwrite`` or
    when it lacks a requested field.
``tract``
    :meth:`PathManager.tractography` when a stage writes there (track, network, target), and
    ``Simulations/<sim>/tract/`` per assessed simulation; each replaces only what that stage
    writes (:func:`_plan_tract`).
``stats``
    Project-level (``PlanJob.subject`` is ``""``): :meth:`PathManager.stats_output` with the
    literal ``analysis_type`` ``tit.stats.permutation`` itself uses (``"group_comparison"`` /
    ``"correlation"``).
``blender``
    One :class:`PlanJob` whose ``output_dir`` is the directory the matching exporter will
    write into -- see :func:`_blender_output_dir`, which restates each mode's own
    ``_resolve_paths`` formula (the exporters cannot be imported here: they need
    ``bpy``/``trimesh``, which exist only inside the SimNIBS container).
``nifti_average`` / ``nilearn``
    One project-level :class:`PlanJob` (``subject=""``, like ``stats``): ``output_dir`` mirrors
    ``tit.stats.nifti_average.main`` / ``tit.plotting.nilearn.__main__.main``'s own formula
    exactly (``derivatives/ti-toolbox/{nifti_average,nilearn_visuals}/<output_name or
    subdir_name>/``). Real validation/planning since the runners lane registered
    ``NiftiAverageConfig``/``NilearnConfig`` in
    :data:`tit.config_io.CONFIG_CLASS_REGISTRY` -- ``NO_SCHEMA_KINDS`` (see
    :mod:`tit.server.routes.validate`) is empty as a result, kept only as an extension point.
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from tit.jobs.spec import JobKind
from tit.server.schemas import SubjectId
from tit.paths import (
    PathManager,
    get_path_manager,
    has_real_entries,
    is_junk,
    is_within,
)
from tit.server.app_defaults import with_app_defaults
from tit.server.routes.validate import ALL_KINDS, KindNotConfigurable, cls_for

router = APIRouter()

# NOTE: tit.config_io is imported lazily inside plan() below, not at module level -- see the
# matching note in tit.server.routes.validate. tit.paths has no SimNIBS dependency (verified),
# so it stays a normal top-level import.


# ---------------------------------------------------------------------------
# Wire shapes (contracts/openapi.yaml: PlanJob, LockConflict, PlanCost, PlanResolved, PlanResult)
# ---------------------------------------------------------------------------


class PlanRequest(BaseModel):
    config: dict[str, Any]
    subject_ids: list[SubjectId] | None = None
    overwrite: bool = False
    #: contracts/openapi.yaml's MontageSources -- kind=sim only. Top-level field, per the
    #: frozen contract (``{flex: [{subject?, run, electrode_type?, eeg_net?}], freehand:
    #: [{subject?, name}]}``). ``_plan_sim`` also accepts the pre-contract convention of the
    #: same data nested under ``config["montage_sources"]`` (with ``run_name``/``subject_id``
    #: field names) for one release, preferring this field when both are present -- see
    #: _montage_sources_for_request.
    montage_sources: dict[str, Any] | None = None
    #: ``"agent"`` fills the run pages' defaults into ``config`` (:mod:`tit.server.app_defaults`).
    created_by: str | None = None


class PlanRemoval(BaseModel):
    """A path "replace existing outputs" permanently deletes, project-relative POSIX."""

    path: str
    #: User content inside the folder a rerun does not write back (``ROIs/ (3 files)``).
    contains: list[str] = []


class PlanJob(BaseModel):
    kind: JobKind
    subject: str
    output_dir: str
    exists: bool
    will_overwrite: bool
    #: kind ``pre`` only: what Replace would delete, whatever the current policy (the
    #: desktop asks before the policy is chosen). Same list the runner deletes.
    removes: list[PlanRemoval] = []
    #: kind ``pre`` conversion only: raw scans present whose modality has no source files,
    #: which conversion never touches.
    keeps: list[str] = []


class PlanCandidate(BaseModel):
    #: Project-relative POSIX path.
    path: str
    #: pybids entities that tell variants apart (session, acquisition, run, ...), as a
    #: ``bids_filters`` entry takes them.
    entities: dict[str, str | int]


class PlanInput(BaseModel):
    """kind=pre: the raw scan a subject's run reads (:mod:`tit.bids`). ``candidates`` is
    every image of that scan, whatever the filter; ``selected`` is the filter's (or the
    default's) choice, ``None`` when the user must choose or the filter matches none."""

    subject: str
    scan: Literal["T1w", "T2w"]
    selected: str | None
    candidates: list[PlanCandidate]


class LockConflict(BaseModel):
    key: str
    held_by: str
    kind: JobKind
    subject: str
    started_at: str


class PlanSystem(BaseModel):
    """The machine an ``eta_minutes`` was computed for (:mod:`tit.jobs.eta`)."""

    cpus: int
    emulated: bool
    factor: float


class PlanCost(BaseModel):
    cpus: float
    mem_gb: float
    #: Estimated wall-clock minutes for the whole plan on THIS machine, or ``None`` when the
    #: kind has no model (or a leadfield whose cap CSV cannot be read). An estimate: the UI
    #: must label it as one. See :func:`tit.jobs.eta.eta_minutes`.
    eta_minutes: float | None = None
    system: PlanSystem | None = None


class PlanResult(BaseModel):
    jobs: list[PlanJob]
    lock_conflicts: list[LockConflict]
    cost: PlanCost
    warnings: list[str]
    resolved: dict[str, Any] | None = None


# ---------------------------------------------------------------------------
# Cost / lock helpers (both tolerate B1's pieces not being wired up yet)
# ---------------------------------------------------------------------------


def _plan_cost(
    kind: str,
    raw_config: dict[str, Any],
    *,
    resolved: dict[str, Any] | None = None,
    jobs: list[PlanJob] | None = None,
) -> PlanCost:
    """One representative job's resource cost for *kind* plus the plan's ETA.

    ``cpus``/``mem_gb`` are per job (not summed across a multi-job plan -- see this module's
    docstring); ``eta_minutes`` is the opposite, the wall clock of the WHOLE plan, because that
    is the number a user reads before pressing Run.
    """
    try:
        from tit.jobs.costs import default_cost
    except ImportError:
        return PlanCost(cpus=1.0, mem_gb=2.0)
    cost = default_cost(kind, raw_config)
    eta, system = _plan_eta(kind, raw_config, resolved=resolved, jobs=jobs)
    return PlanCost(cpus=cost.cpus, mem_gb=cost.mem_gb, eta_minutes=eta, system=system)


def _plan_eta(
    kind: str,
    raw_config: dict[str, Any],
    *,
    resolved: dict[str, Any] | None,
    jobs: list[PlanJob] | None,
) -> tuple[float | None, PlanSystem | None]:
    """``(eta_minutes, system)`` for the plan; ``(None, system)`` when the kind has no model."""
    try:
        from tit.jobs import eta as eta_model
    except ImportError:  # pragma: no cover - tit.jobs is always importable in-tree
        return None, None
    profile = eta_model.detect_system()
    system = PlanSystem(
        cpus=profile.cpus, emulated=profile.emulated, factor=profile.factor
    )
    job_list = jobs or []
    # One job per product runs at a time (tit.jobs.scheduler.PRODUCT_OF), so a plan's jobs run
    # in one lane. `_plan_pre`'s `resolved["stages"]` already has one entry per (subject, stage),
    # so the stage sum IS the whole plan.
    n_jobs = 1 if kind == "pre" else max(1, len(job_list))
    subject = job_list[0].subject if job_list else None
    minutes = eta_model.eta_minutes(
        kind,
        raw_config,
        resolved=resolved,
        subject_id=subject,
        n_jobs=n_jobs,
        parallel=1,
        system=profile,
    )
    return minutes, system


def _plan_lock_conflicts(
    kind: str, subject_ids: list[str], raw_config: dict[str, Any]
) -> list[LockConflict]:
    try:
        from tit.jobs import api as jobs_api
        from tit.jobs import locks
    except ImportError:
        return []
    try:
        keys = [
            request.key for request in locks.keys_for(kind, subject_ids, raw_config)
        ]
        raw = jobs_api.lock_conflicts(keys)
    except (NotImplementedError, RuntimeError):
        return []
    return [LockConflict(**item) for item in raw]


# ---------------------------------------------------------------------------
# Per-kind planners: each returns (jobs, resolved)
# ---------------------------------------------------------------------------


def _dir_exists(path: str | None) -> bool:
    return bool(path) and os.path.isdir(path)


def _serialize_montage(montage: Any) -> dict[str, Any]:
    return {
        "name": montage.name,
        "mode": montage.mode.value,
        "electrode_pairs": [list(pair) for pair in montage.electrode_pairs],
        "eeg_net": montage.eeg_net,
        "display_name": montage.display_name,
    }


def _montage_sources_for_request(
    request_field: dict[str, Any] | None, raw_config: dict[str, Any]
) -> dict[str, Any]:
    """Resolve the ``MontageSources`` body for kind=sim, new field first.

    ``PlanRequest.montage_sources`` (contracts/openapi.yaml) is the frozen wire shape;
    ``raw_config["montage_sources"]`` was this route's own pre-contract convention (see the
    module docstring's ``sim`` section) and is read as a fallback for one release so existing
    callers keep working while they move to the top-level field. The top-level field wins
    whenever both are present -- no silent merge of two sources for the same kind.
    """
    if request_field:
        return request_field
    return raw_config.get("montage_sources") or {}


def _spec_get(spec: dict[str, Any], *names: str) -> Any:
    """First present key in *spec* from *names*, e.g. the contract's ``run`` vs. the old ``run_name``."""
    for name in names:
        if spec.get(name) is not None:
            return spec[name]
    return None


def _plan_sim(
    kind: str,
    pm: PathManager,
    config: Any,
    raw_config: dict[str, Any],
    subject_ids: list[str],
    warnings: list[str],
    montage_sources_field: dict[str, Any] | None = None,
) -> tuple[list[PlanJob], dict[str, Any]]:
    from tit.sim import montage_sources
    from tit.sim.config import check_xyz_montages_one_subject

    source_montages: dict[str, list[Any]] = {}
    sources = _montage_sources_for_request(montage_sources_field, raw_config)

    for spec in sources.get("flex", []) or []:
        if not isinstance(spec, dict):
            warnings.append(f"flex montage source {spec!r} must be an object")
            continue
        sid = _spec_get(spec, "subject", "subject_id") or config.subject_id
        run_name = _spec_get(spec, "run", "run_name")
        if not sid or not run_name:
            warnings.append(f"flex montage source {spec!r} needs subject and run")
            continue
        try:
            montage = montage_sources.resolve_flex_montage(
                pm,
                sid,
                run_name,
                spec.get("electrode_type", "mapped"),
                eeg_net=spec.get("eeg_net"),
                run_id=spec.get("run_id"),
                display_name=spec.get("display_name"),
            )
        except ValueError as exc:
            warnings.append(f"flex montage source {spec!r}: {exc}")
            continue
        source_montages.setdefault(sid, []).append(montage)

    for spec in sources.get("freehand", []) or []:
        if isinstance(spec, dict):
            sid = _spec_get(spec, "subject", "subject_id") or config.subject_id
            name = spec.get("name")
        else:
            sid, name = config.subject_id, spec
        if not sid or not name:
            warnings.append(f"freehand montage source {spec!r} needs subject and name")
            continue
        try:
            montage = montage_sources.resolve_freehand_montage(pm, sid, name)
        except ValueError as exc:
            warnings.append(f"freehand montage source {name!r}: {exc}")
            continue
        source_montages.setdefault(sid, []).append(montage)

    subjects = list(subject_ids)
    if not subjects and config.subject_id:
        subjects = [config.subject_id]
    for sid in source_montages:
        if sid not in subjects:
            subjects.append(sid)
    # config.montages apply to every subject below; an XYZ one belongs to one head.
    try:
        check_xyz_montages_one_subject(raw_config, subjects)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if not subjects:
        warnings.append(
            "no subjects to plan for (subject_ids empty and config.subject_id unset)"
        )

    resolved_montages = [_serialize_montage(m) for m in config.montages]
    for montages in source_montages.values():
        resolved_montages.extend(_serialize_montage(m) for m in montages)

    jobs: list[PlanJob] = []
    for sid in subjects:
        montages = list(config.montages) + source_montages.get(sid, [])
        if not montages:
            warnings.append(f"{sid}: no montages resolved")
        for montage in montages:
            output_dir = pm.simulation(sid, montage.name)
            exists = _dir_exists(output_dir) and has_real_entries(output_dir)
            jobs.append(
                PlanJob(
                    kind=kind,
                    subject=sid,
                    output_dir=output_dir,
                    exists=exists,
                    will_overwrite=exists,
                )
            )

    return jobs, {"montages": resolved_montages}


def _plan_flex(
    kind: str, pm: PathManager, config: Any, subject_ids: list[str], warnings: list[str]
) -> tuple[list[PlanJob], None]:
    from tit.opt.flex.utils import generate_run_dirname

    subjects = subject_ids or ([config.subject_id] if config.subject_id else [])
    jobs: list[PlanJob] = []
    for sid in subjects:
        if config.output_folder:
            # A bare run name is a folder under flex-search/, as run_flex_search resolves it.
            output_dir = os.path.join(pm.flex_search(sid), config.output_folder)
            exists = _dir_exists(output_dir)
        else:
            flex_root = pm.flex_search(sid)
            dirname = generate_run_dirname(flex_root)
            output_dir = os.path.join(flex_root, dirname)
            exists = False
            warnings.append(
                f"{sid}: output_folder not set; the previewed run name may differ from "
                "the one the run actually picks (both are the current timestamp, "
                "resolved a second apart)"
            )
        jobs.append(
            PlanJob(
                kind=kind,
                subject=sid,
                output_dir=output_dir,
                exists=exists,
                will_overwrite=exists,
            )
        )
    return jobs, None


def _plan_ex(
    kind: str, pm: PathManager, config: Any, subject_ids: list[str], warnings: list[str]
) -> tuple[list[PlanJob], dict[str, Any]]:
    from tit.opt.config import ExConfig
    from tit.opt.ex.logic import (
        count_combinations,
        electrodes_too_close,
        explain_zero_combinations,
        generate_current_ratios,
    )
    from tit.opt.leadfield import leadfield_electrodes

    subjects = subject_ids or ([config.subject_id] if config.subject_id else [])
    jobs: list[PlanJob] = []
    for sid in subjects:
        run_name = config.run_name or time.strftime("%Y%m%d_%H%M%S")
        output_dir = pm.ex_search_run(sid, run_name)
        exists = _dir_exists(output_dir)
        jobs.append(
            PlanJob(
                kind=kind,
                subject=sid,
                output_dir=output_dir,
                exists=exists,
                will_overwrite=exists,
            )
        )

    if isinstance(config.electrodes, ExConfig.PoolElectrodes):
        pool = config.electrodes.electrodes
        e1p = e1m = e2p = e2m = pool
        all_combinations = True
    else:
        e1p = config.electrodes.e1_plus
        e1m = config.electrodes.e1_minus
        e2p = config.electrodes.e2_plus
        e2m = config.electrodes.e2_minus
        all_combinations = False

    ratios = generate_current_ratios(
        config.total_current,
        config.current_step,
        config.channel_limit,
    )
    too_close = None
    distance = config.min_electrode_distance
    if distance > 0:
        from tit.jobs.preflight import _not_own

        # The positions the leadfield was computed with, read from its attributes as the
        # runner does. A leadfield a pipeline has not written yet (or is writing) must not
        # make the plan of a dependent step fail, so the count falls back to unfiltered.
        try:
            leadfield = os.path.join(
                pm.leadfields(config.subject_id), config.leadfield_hdf
            )
            if _not_own(pm, config.subject_id, leadfield):
                raise ValueError(
                    f"{config.leadfield_hdf!r} is not in sub-{config.subject_id}'s "
                    "leadfields"
                )
            _, positions = leadfield_electrodes(leadfield)
            too_close = electrodes_too_close(
                [*e1p, *e1m, *e2p, *e2m], positions, distance
            )
        except (ValueError, OSError) as exc:
            warnings.append(
                f"search-space count ignores min_electrode_distance={distance:g} mm "
                f"(the leadfield's electrode positions could not be read: {exc}); "
                "this is an upper bound"
            )
    n_combinations = count_combinations(
        e1p, e1m, e2p, e2m, ratios, all_combinations, too_close=too_close
    )
    if too_close is not None and n_combinations == 0:
        # The runner refuses this config with the same sentence; say it before Run.
        reason = explain_zero_combinations(
            e1p,
            e1m,
            e2p,
            e2m,
            ratios,
            all_combinations,
            min_electrode_distance=distance,
        )
        warnings.append(f"ex-search has no candidate montages to evaluate: {reason}")
    return jobs, {
        "search_space": {
            "n_combinations": n_combinations,
            "n_current_ratios": len(ratios),
            "min_electrode_distance_applied": too_close is not None,
        }
    }


def _plan_mex(
    kind: str, pm: PathManager, config: Any, subject_ids: list[str], warnings: list[str]
) -> tuple[list[PlanJob], dict[str, Any]]:
    from tit.opt.config import MExConfig
    from tit.opt.mex.logic import count_multipolar_combinations

    subjects = subject_ids or ([config.subject_id] if config.subject_id else [])
    jobs: list[PlanJob] = []
    for sid in subjects:
        run_name = config.run_name or time.strftime("%Y%m%d_%H%M%S")
        output_dir = pm.m_ex_search_run(sid, run_name)
        exists = _dir_exists(output_dir)
        jobs.append(
            PlanJob(
                kind=kind,
                subject=sid,
                output_dir=output_dir,
                exists=exists,
                will_overwrite=exists,
            )
        )

    if isinstance(config.electrodes, MExConfig.PoolElectrodes):
        buckets_or_pool: Any = config.electrodes.electrodes
        all_combinations = True
    else:
        e = config.electrodes
        buckets_or_pool = {
            "e1_plus": e.e1_plus,
            "e1_minus": e.e1_minus,
            "e2_plus": e.e2_plus,
            "e2_minus": e.e2_minus,
            "e3_plus": e.e3_plus,
            "e3_minus": e.e3_minus,
            "e4_plus": e.e4_plus,
            "e4_minus": e.e4_minus,
        }
        all_combinations = False
        if config.symmetric_bucket:
            warnings.append(
                "search-space count ignores symmetric_bucket (an exact count needs the "
                "EEG-position CSV read by build_electrode_mirror_map); this is an upper bound"
            )

    n_combinations = count_multipolar_combinations(
        buckets_or_pool, all_combinations=all_combinations
    )
    return jobs, {"search_space": {"n_combinations": n_combinations}}


def _plan_leadfield(
    kind: str, pm: PathManager, config: Any, subject_ids: list[str], warnings: list[str]
) -> tuple[list[PlanJob], None]:
    from tit.opt.leadfield import LeadfieldGenerator, leadfield_filename

    subjects = subject_ids or [config.subject_id]
    jobs: list[PlanJob] = []
    for sid in subjects:
        generator = LeadfieldGenerator(sid, electrode_cap=config.eeg_net)
        existing = {net: path for net, path, _ in generator.list_leadfields(sid)}
        exists = config.eeg_net in existing
        # Not generated yet: the file SimNIBS will write, not a made-up `<net>.hdf5`.
        output_dir = existing.get(
            config.eeg_net,
            os.path.join(pm.leadfields(sid), leadfield_filename(sid, config.eeg_net)),
        )
        jobs.append(
            PlanJob(
                kind=kind,
                subject=sid,
                output_dir=output_dir,
                exists=exists,
                will_overwrite=exists and config.overwrite,
            )
        )
    if config.tissues != [1, 2]:
        warnings.append(
            "LeadfieldGenerator.generate(tissues=...) currently discards its argument and "
            "always uses [1, 2] -- see tit/opt/leadfield_config.py's Notes"
        )
    return jobs, None


def _plan_analyzer(
    kind: str, pm: PathManager, config: Any, subject_ids: list[str], warnings: list[str]
) -> tuple[list[PlanJob], None]:
    from tit.analyzer.config import AnalysisMode, AnalysisType

    if config.analysis_type == AnalysisType.NETWORK:
        return _plan_group_network(kind, pm, config), None
    group = config.mode == AnalysisMode.GROUP
    if subject_ids:
        subjects = subject_ids
    elif group:
        subjects = list(config.subject_ids)
    else:
        subjects = [config.subject_id] if config.subject_id else []

    jobs: list[PlanJob] = []
    for sid in subjects:
        # A group run never hands output_dir to its per-subject analyses (they would all
        # land in one folder): each writes its own default folder, and output_dir holds the
        # group summary -- the project-level job below.
        if config.output_dir and not group:
            output_dir = config.output_dir
        else:
            try:
                output_dir = _analysis_dir(pm, sid, config)
            except ValueError as exc:
                warnings.append(f"{sid}: {exc}")
                continue
        exists = _dir_exists(output_dir)
        jobs.append(
            PlanJob(
                kind=kind,
                subject=sid,
                output_dir=output_dir,
                exists=exists,
                will_overwrite=exists,
            )
        )

    if group:
        from tit.analyzer.group import group_output_dir, group_run_name

        # Without output_dir the run names its folder by the second it starts; this is the
        # name a run started now gets (a fresh folder, so it never overwrites).
        output_dir = group_output_dir(
            config.output_dir,
            group_run_name(
                config.simulation,
                config.space.value,
                config.analysis_type.value,
                center=config.center,
                radius=config.radius,
                coordinate_space=config.coordinate_space.value,
                region=config.region,
                mask_path=config.mask_path,
                field=config.field,
                tissue_type=config.tissue_type,
            ),
        )
        exists = _dir_exists(output_dir)
        jobs.append(
            PlanJob(
                kind=kind,
                subject="",
                output_dir=output_dir,
                exists=exists,
                will_overwrite=exists,
            )
        )

    return jobs, None


def _plan_group_network(kind: str, pm: PathManager, config: Any) -> list[PlanJob]:
    """Each subject's ``tract/`` folder, then the group's own (``subject=""``).

    A subject's folder counts as existing only when this run replaces its network of that name:
    an up-to-date one is read as it is, and the folder is shared with the other networks. Raises
    ``ValueError`` (``sub-<id>: ...``) when a subject has no such network.
    """
    from tit.analyzer.group import group_output_dir
    from tit.tract.group import group_run_name, needs_replacing, resolve_cohort

    cohort = resolve_cohort(config.subject_ids, config.simulation, config.network)
    jobs = []
    for sid, selection in cohort.items():
        replaces = needs_replacing(sid, config.simulation, selection)
        jobs.append(
            PlanJob(
                kind=kind,
                subject=sid,
                output_dir=pm.sim_tract(sid, config.simulation),
                exists=replaces,
                will_overwrite=replaces,
            )
        )
    output_dir = group_output_dir(
        config.output_dir, group_run_name(config.simulation, config.network)
    )
    exists = _dir_exists(output_dir)
    jobs.append(
        PlanJob(
            kind=kind,
            subject="",
            output_dir=output_dir,
            exists=exists,
            will_overwrite=exists,
        )
    )
    return jobs


def _analysis_dir(pm: PathManager, sid: str, config: Any) -> str:
    """The folder :class:`tit.analyzer.Analyzer` writes *sid*'s analysis of *config* into.

    The same :meth:`PathManager.analysis_output_dir` call the Analyzer makes, from the
    config alone: a sphere by its centre and radius, a mask by
    :func:`~tit.analyzer.masks.mask_region_name`, an atlas analysis by the regions as
    requested (:func:`~tit.analyzer.masks.analysis_region_key`), plus the field and tissue.
    """
    from tit.analyzer.config import AnalysisType
    from tit.analyzer.masks import analysis_region_key, mask_region_name

    common = {
        "sid": sid,
        "sim": config.simulation,
        "space": config.space.value,
        "field": config.field,
        "tissue": config.tissue_type,
    }
    if config.analysis_type == AnalysisType.SPHERICAL:
        return pm.analysis_output_dir(
            **common,
            analysis_type="spherical",
            coordinates=config.center,
            radius=config.radius,
            coordinate_space=config.coordinate_space.value,
        )
    if config.analysis_type == AnalysisType.MASK:
        return pm.analysis_output_dir(
            **common,
            analysis_type="mask",
            region=mask_region_name(config.mask_path, config.coordinate_space.value),
        )
    region = analysis_region_key(config.region)
    return pm.analysis_output_dir(
        **common,
        analysis_type=config.analysis_type.value,
        whole_head=not region,
        region=region or None,
        atlas_name=config.atlas,
    )


#: Best-effort stage -> output-dir mapping for the `pre` DAG (see module docstring's `pre`
#: section for the caveat: several stages share a directory with other content).
def _pre_stage_output_dir(pm: PathManager, sid: str, stage: str) -> str:
    return {
        # Conversion writes anat/, dwi/ and fmap/ (tit.pre.dicom2nifti.MODALITIES).
        "G1": pm.bids_subject(sid),
        "G2a": pm.m2m(sid),
        "G2b": pm.fastsurfer_subject(sid),
        "G2c": pm.freesurfer_subject(sid),
        "G3": pm.tissue_analysis_output(sid),
        "G4": pm.qsiprep_subject(sid),
        "G5": pm.qsirecon_subject(sid),
        "G6": pm.m2m(sid),
        "G7": pm.tractography(sid),
    }.get(stage, "")


def _plan_pre(
    pm: PathManager,
    config: Any,
    subject_ids: list[str],
    warnings: list[str],
) -> tuple[list[PlanJob], dict[str, Any]]:
    from tit.jobs.plans import plan_preprocessing

    subjects = subject_ids or list(config.subject_ids)
    if not subjects:
        warnings.append(
            "no subject_ids given and config.subject_ids is empty; nothing planned"
        )
        return [], {"stages": []}

    from tit.pre import preflight

    # The answer the stage's own skip/replace policy acts on, so the plan's `exists`
    # is what the run will find (and what its runner would refuse to overwrite).
    stage_steps = {
        "G1": preflight.STEP_DICOM,
        "G2a": preflight.STEP_CHARM,
        "G2b": preflight.STEP_FASTSURFER,
        "G3": preflight.STEP_TISSUE,
        "G4": preflight.STEP_QSIPREP,
        "G5": preflight.STEP_QSIRECON,
        "G6": preflight.STEP_DTI,
        "G7": preflight.STEP_TRACTOGRAPHY,
    }

    def rel(path) -> str:
        return Path(path).relative_to(pm.project_dir).as_posix()

    planned = plan_preprocessing(config, subjects)
    jobs: list[PlanJob] = []
    stages: list[dict[str, Any]] = []
    for planned_job in planned:
        sid = planned_job.subject_ids[0] if planned_job.subject_ids else ""
        stage = planned_job.tags[0] if planned_job.tags else planned_job.kind
        output_dir = _pre_stage_output_dir(pm, sid, stage) if sid else ""
        outputs: list = []
        if sid and stage == "G2c":
            outputs = preflight.find_existing_preprocessing_outputs(
                pm.project_dir,
                [sid],
                run_freesurfer=True,
                freesurfer_recon_all=config.freesurfer_recon_all,
                freesurfer_subregions=config.freesurfer_subregions,
            )
        elif sid and stage in stage_steps:
            outputs = preflight.existing_outputs_for_step(
                pm.project_dir, sid, stage_steps[stage]
            )
        if stage == "G5" and outputs:
            # The reconstruction folder is named for the spec that wrote it.
            output_dir = str(outputs[0].path)
        exists = bool(outputs)
        incomplete = [output for output in outputs if not output.complete]
        if incomplete and config.skip_existing_outputs:
            # Names the subject and the stage id, which marks the desktop's cell blocked.
            warnings.append(
                f"{sid} {stage}: {incomplete[0].label} output at {incomplete[0].path} "
                f"is incomplete (no {', '.join(incomplete[0].missing)}); skip existing "
                "outputs will stop this stage. Choose replace existing outputs to rerun it."
            )
        will_overwrite = exists and not config.skip_existing_outputs
        jobs.append(
            PlanJob(
                kind=planned_job.kind,
                subject=sid,
                output_dir=output_dir,
                exists=exists,
                will_overwrite=will_overwrite,
                removes=[
                    PlanRemoval(
                        path=rel(path),
                        contains=preflight.user_content(pm.project_dir, sid, path),
                    )
                    for path in preflight.paths_replace_removes(outputs)
                ],
                keeps=(
                    [rel(p) for p in preflight.kept_raw_scans(pm.project_dir, sid)]
                    if sid and stage == "G1"
                    else []
                ),
            )
        )
        stages.append(
            {
                "label": planned_job.label,
                "kind": planned_job.kind,
                "subject": sid,
                "after": planned_job.after_labels,
                "tags": planned_job.tags,
            }
        )
    inputs = _pre_inputs(pm, config, subjects, warnings)
    return jobs, {"stages": stages, "inputs": inputs}


def _pre_inputs(
    pm: PathManager, config: Any, subjects: list[str], warnings: list[str]
) -> list[dict[str, Any]]:
    """The raw T1w/T2w the run reads per subject: every candidate and the one chosen.

    Rows are :class:`PlanInput`. ``candidates`` ignores the filter; ``selected`` is
    ``None`` with several candidates when the user must choose
    (:func:`tit.bids.select_anat`); a filter that matches none adds a warning. Only
    the scans a selected step reads are listed. Paths are project-relative POSIX.
    """
    from pathlib import Path

    from tit.bids import BidsInputError, candidates, select_anat
    from tit.pre.preflight import _modalities_dicom_conversion_will_produce

    reads_t1w = (
        config.create_m2m
        or config.run_fastsurfer
        or (config.run_freesurfer and config.freesurfer_recon_all)
        or config.run_qsiprep
        or config.extract_dti
    )
    scans = [s for s, on in (("T1w", reads_t1w), ("T2w", config.create_m2m)) if on]
    root = Path(pm.project_dir).absolute()
    out: list[dict[str, Any]] = []
    for sid in subjects:
        converted = _modalities_dicom_conversion_will_produce(
            str(root),
            sid,
            convert_dicom=config.convert_dicom,
            skip_existing_outputs=config.skip_existing_outputs,
        )
        for scan in scans:
            found: list[dict[str, Any]] = []
            selected = None
            filtered = bool((config.bids_filters or {}).get(scan.lower()))
            try:
                found = candidates(root, sid, scan)
                selected = select_anat(root, sid, scan, config.bids_filters)
            except BidsInputError as exc:
                # Ambiguity without a filter is the picker's job; a filter's failure, or
                # an image that cannot be read (an unfetched link), is news.
                if filtered or not found:
                    warnings.append(str(exc))
            if scan in converted and not filtered:
                # This run's conversion writes the plain name, which then wins (select_anat).
                selected = root / f"sub-{sid}" / "anat" / f"sub-{sid}_{scan}.nii.gz"
            row = PlanInput(
                subject=sid,
                scan=scan,
                selected=selected.relative_to(root).as_posix() if selected else None,
                candidates=[
                    PlanCandidate(
                        path=c["path"].relative_to(root).as_posix(),
                        entities=c["entities"],
                    )
                    for c in found
                ],
            )
            out.append(row.model_dump())
    return out


def _plan_source(
    kind: str, pm: PathManager, config: Any, subject_ids: list[str], warnings: list[str]
) -> tuple[list[PlanJob], None]:
    from tit.source.config import SourceMode
    from tit.source.fsaverage import _recorded_carrier_only
    from tit.tools.msh_fields import msh_field_names

    jobs: list[PlanJob] = []
    if config.mode == SourceMode.FORWARD:
        subjects = subject_ids or list(config.subject_ids)
        for sid in subjects:
            output_dir = pm.forward(sid)
            exists = _dir_exists(output_dir)
            jobs.append(
                PlanJob(
                    kind=kind,
                    subject=sid,
                    output_dir=output_dir,
                    exists=exists,
                    will_overwrite=exists and config.forward.overwrite,
                )
            )
    else:
        spacing = config.fsavg_map.fsaverage_spacing
        for pair in config.pairs:
            output_dir = pm.sim_fsaverage(pair.subject_id, pair.simulation)
            # The runner keeps an existing projection unless overwrite is set or it
            # lacks a requested field (tit.source.fsaverage.project_subject's check).
            path = pm.sim_fsaverage_fields(pair.subject_id, pair.simulation, spacing)
            exists = os.path.isfile(path)
            lacks = False
            if exists:
                wanted = set(config.fsavg_map.fields)
                try:
                    if _recorded_carrier_only(pm, pair.subject_id, pair.simulation):
                        wanted -= {"TI_max", "TI_normal"}  # a carrier-only run has none
                except (OSError, ValueError):
                    pass  # the runner fails this pair; nothing is replaced
                names = msh_field_names(path)
                lacks = names is not None and not wanted <= names
            jobs.append(
                PlanJob(
                    kind=kind,
                    subject=pair.subject_id,
                    output_dir=output_dir,
                    exists=exists,
                    will_overwrite=exists and (config.fsavg_map.overwrite or lacks),
                )
            )
    return jobs, None


def _plan_tract(kind: str, pm: PathManager, config: Any) -> tuple[list[PlanJob], None]:
    from tit.tract.config import own_selection_name

    sid = config.subject_id
    tract_dir = pm.tractography(sid)
    jobs: list[PlanJob] = []
    if {"track", "network", "target"} & set(config.stages):
        written = []
        if "track" in config.stages:
            written.append(os.path.join(tract_dir, "tractogram.trx"))
        if "network" in config.stages:
            written.append(os.path.join(tract_dir, "network.npz"))
        if "target" in config.stages:
            name = config.target.selection.name
            written.append(os.path.join(tract_dir, f"target_{name}.json"))
        jobs.append(
            PlanJob(
                kind=kind,
                subject=sid,
                output_dir=tract_dir,
                exists=_dir_exists(tract_dir),
                # Under the Pre-processing page's skip policy an existing output is kept.
                will_overwrite=not config.skip_existing
                and any(os.path.isfile(p) for p in written),
            )
        )
    if "assess" in config.stages:
        for sim in config.assess.simulations:
            output_dir = os.path.join(pm.simulation(sid, sim), "tract")
            if config.assess.own_network:
                # A loaded file's outputs are a folder of their own, replaced together.
                own = own_selection_name(config.assess.own_network)
                output_dir = os.path.join(output_dir, own)
                jobs.append(
                    PlanJob(
                        kind=kind,
                        subject=sid,
                        output_dir=output_dir,
                        exists=_dir_exists(output_dir),
                        will_overwrite=_dir_exists(output_dir),
                    )
                )
                continue
            # A network's run writes that network's files alone, so adding one to the folder
            # replaces nothing. With no selection, or one of kind "all", the job measures the
            # whole tractogram and writes its files too.
            selections = config.assess.selections
            written = [
                Path(output_dir, f"{s.name}.{ext}")
                for s in selections
                for ext in ("trx", "csv")
            ]
            if not selections or any(s.kind == "all" for s in selections):
                written += [Path(output_dir, "edges.json")]
                written += [
                    p for p in Path(output_dir).glob("*.npz") if not is_junk(p.name)
                ]
            # Not the folder: every network of this simulation shares it.
            exists = any(p.is_file() for p in written)
            jobs.append(
                PlanJob(
                    kind=kind,
                    subject=sid,
                    output_dir=output_dir,
                    exists=exists,
                    will_overwrite=exists,
                )
            )
    return jobs, None


def _plan_nifti_average(
    kind: str, pm: PathManager, config: Any
) -> tuple[list[PlanJob], None]:
    """Mirrors ``tit.stats.nifti_average.main``'s own ``output_dir`` formula exactly."""
    from tit import constants as const

    output_dir = os.path.join(
        pm.project_dir,
        const.DIR_DERIVATIVES,
        const.DIR_TI_TOOLBOX,
        "nifti_average",
        config.output_name,
    )
    exists = _dir_exists(output_dir)
    return [
        PlanJob(
            kind=kind,
            subject="",
            output_dir=output_dir,
            exists=exists,
            will_overwrite=exists,
        )
    ], None


def _plan_nilearn(
    kind: str, pm: PathManager, config: Any
) -> tuple[list[PlanJob], None]:
    """Mirrors ``tit.plotting.nilearn.__main__.main``'s own ``output_dir`` formula exactly."""
    from tit import constants as const

    output_dir = os.path.join(
        pm.project_dir,
        const.DIR_DERIVATIVES,
        const.DIR_TI_TOOLBOX,
        "nilearn_visuals",
        config.subdir_name,
    )
    exists = _dir_exists(output_dir)
    return [
        PlanJob(
            kind=kind,
            subject="",
            output_dir=output_dir,
            exists=exists,
            will_overwrite=exists,
        )
    ], None


def _plan_stats(kind: str, pm: PathManager, config: Any) -> tuple[list[PlanJob], None]:
    from tit.stats.config import GroupComparisonConfig

    analysis_type = (
        "group_comparison"
        if isinstance(config, GroupComparisonConfig)
        else "correlation"
    )
    output_dir = pm.stats_output(analysis_type, config.analysis_name)
    exists = _dir_exists(output_dir)
    return [
        PlanJob(
            kind=kind,
            subject="",
            output_dir=output_dir,
            exists=exists,
            will_overwrite=exists,
        )
    ], None


def _blender_output_dir(pm: PathManager, config: Any) -> str:
    """The directory the matching ``tit.blender`` exporter will write into.

    Each exporter's ``_resolve_paths`` computes this itself at run time, inside the SimNIBS
    container; the formulas are one ``os.path.join`` each and are restated here so the Plan
    card can name the real destination before the job starts. Kept in one function, beside
    the file references, so a change to either side is a two-line diff in an obvious place:

    ``RegionConfig``       ``visual_exports/sub-<id>/<sim>/<stl|ply>``  (region_exporter.py)
    ``VectorConfig``       ``visual_exports/sub-<id>/<sim>/vectors``    (vector_field_exporter.py)
    ``MontageConfig``      ``visual_exports/sub-<id>/montage_publication`` (montage_publication.py)
    ``SubcorticalConfig``  ``visual_exports/sub-<id>/sub-cortical``     (subcortical_exporter.py)
    ``TractVisualConfig``  ``visual_exports/sub-<id>/<sim>/networks/<datetime>`` (tract_publication.py)

    An ``output_dir`` already on the config always wins -- montage and sub-cortical both
    accept one, and a caller that set it means it.
    """
    explicit = (getattr(config, "output_dir", None) or "").strip()
    if explicit:
        return explicit

    sid = getattr(config, "subject_id", "") or ""
    if not sid:
        return ""
    base = os.path.join(pm.ti_toolbox(), "visual_exports", f"sub-{sid}")
    name = type(config).__name__
    sim = (getattr(config, "simulation_name", "") or "").strip()

    if name == "MontageConfig":
        return os.path.join(base, "montage_publication")
    if name == "SubcorticalConfig":
        return os.path.join(base, "sub-cortical")
    if not sim:
        # Regions and vectors are simulation-scoped; without one there is no directory to
        # name, and the config's own validation will have rejected it before it runs.
        return ""
    if name == "VectorConfig":
        return os.path.join(base, sim, "vectors")
    if name == "RegionConfig":
        return os.path.join(base, sim, str(config.format).lower())
    if name == "TractVisualConfig":
        from tit.blender.tract_publication import network_output_dir

        return network_output_dir(config, os.path.join(base, sim))
    return ""


def _plan_blender(
    kind: str, pm: PathManager, config: Any, warnings: list[str]
) -> tuple[list[PlanJob], None]:
    output_dir = _blender_output_dir(pm, config)
    if not output_dir:
        warnings.append(
            "This export's output directory cannot be resolved from the configuration yet."
        )
    exists = _dir_exists(output_dir)
    resolved = None
    if type(config).__name__ == "TractVisualConfig":
        from tit.blender.tract_publication import blend_size_mb, planned_outputs

        setup = _network_setup(pm, config)
        resolved = {"planned_outputs": planned_outputs(config)}
        if setup:
            resolved["network_setup"] = setup
        if config.export_blend:
            n_drawn = setup["n_drawn"] if setup else config.max_streamlines
            resolved["blend_size_mb"] = blend_size_mb(n_drawn)
    return [
        PlanJob(
            kind=kind,
            subject=config.subject_id,
            output_dir=output_dir,
            exists=exists,
            will_overwrite=exists,
        )
    ], resolved


def _bundle_selection(pm: PathManager, config: Any) -> Any:
    """An existing bundle, as the Selection of the edges it holds; ``None`` when it has none."""
    name = (config.network_bundle or "").strip()
    if not name or config.network_top_edges:
        return None
    from tit.blender import tract_data as td
    from tit.blender.tract_publication import bundle_selection
    from tit.tract.group import bundle_problem

    if bundle_problem(pm, config.subject_id, config.simulation_name.strip(), name):
        return None  # the render refuses it
    trx = os.path.join(
        pm.simulation(config.subject_id, config.simulation_name.strip()),
        "tract",
        f"{name}.trx",
    )
    try:
        ids = td.read_dps(trx, "edge_id")
        edges = td.bundle_edges(trx)
    except (OSError, ValueError):
        return None
    if ids is None:
        return None
    held = sorted({int(e) for e in ids.tolist()} & set(edges))
    pairs = [[edges[e]["region_a"], edges[e]["region_b"]] for e in held]
    return bundle_selection(name, pairs) if pairs else None


def _network_setup(pm: PathManager, config: Any) -> dict[str, Any] | None:
    """A selection's automatic setup, from the same counts the render will read."""
    from tit.blender.network_setup import resolve_network_setup
    from tit.tract.config import Selection

    own = (config.own_network or "").strip()
    if own:
        from tit.blender.tract_publication import network_slug
        from tit.tract.own import own_counts

        try:
            pairs, counts, unlabelled = own_counts(pm, config.subject_id, own)
        except OSError:
            return None
        selection = Selection(name=network_slug(config), kind="all", pairs=pairs)
        setup = resolve_network_setup(
            selection, counts, config.overrides, n_unlabelled=unlabelled
        )
        setup["opposite_removed"] = None
        return setup
    selection = config.selection or _bundle_selection(pm, config)
    path = os.path.join(pm.tractography(config.subject_id), "network.npz")
    if selection is None or not os.path.isfile(path):
        return None
    import numpy as np

    from tit.tract.presets import PRESETS, opposite_removed, resolve_preset

    with np.load(path, allow_pickle=False) as data:
        names = [str(n) for n in data["names"]]
        pairs, values = data["pairs"], data["counts"]
    counts = {
        (names[a], names[b]): int(n)
        for (a, b), n in zip(pairs.tolist(), values.tolist())
    }
    setup = resolve_network_setup(selection, counts, config.overrides)
    setup["opposite_removed"] = None
    preset = next((p for p in PRESETS if p.id == config.preset), None)
    if preset:
        setup["opposite_removed"] = opposite_removed(
            resolve_preset(preset, names, pairs, values), selection.pairs
        )
    return setup


def _require_outputs_inside_project(pm: PathManager, jobs: list[PlanJob]) -> None:
    """HTTP 422 when a job would write outside the project.

    Every output a config can name -- ``FlexConfig.output_folder``, ``AnalyzerConfig.output_dir``,
    a blender export's ``output_dir``, and the names joined under a project folder (ex/mEx
    ``run_name``, montage names, ``analysis_name``, ``output_name``, ``subdir_name``) -- ends
    up as a :class:`PlanJob` ``output_dir`` above, so this one check covers every kind. It runs
    on ``/api/plan``, on every submission route through
    :func:`tit.server.overwrite_policy.check_overwrite_permission`, and on every proposal step.
    The run pages only ever send folders the server resolved under the project.
    """
    root = pm.project_dir
    if not root:
        return
    outside = [
        job.output_dir
        for job in jobs
        if job.output_dir and not is_within(root, job.output_dir)
    ]
    if outside:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Outputs must stay inside the project folder {root}; "
                f"{', '.join(dict.fromkeys(outside))} is outside it. Use a run name, or a "
                "folder under the project."
            ),
        )


def _plan_kind(
    kind: str, pm: PathManager, config: Any, body: PlanRequest, warnings: list[str]
) -> tuple[list[PlanJob], Any]:
    """The planner of *kind*, called: ``(jobs, resolved)``."""
    subject_ids = list(body.subject_ids or [])
    if kind == "pre":
        return _plan_pre(pm, config, subject_ids, warnings)
    elif kind == "sim":
        return _plan_sim(
            kind,
            pm,
            config,
            body.config,
            subject_ids,
            warnings,
            montage_sources_field=body.montage_sources,
        )
    elif kind in ("flex", "flex_adaptive", "flex_multi_threshold"):
        return _plan_flex(kind, pm, config, subject_ids, warnings)
    elif kind == "ex":
        return _plan_ex(kind, pm, config, subject_ids, warnings)
    elif kind == "mex":
        return _plan_mex(kind, pm, config, subject_ids, warnings)
    elif kind == "leadfield":
        return _plan_leadfield(kind, pm, config, subject_ids, warnings)
    elif kind == "analyzer":
        return _plan_analyzer(kind, pm, config, subject_ids, warnings)
    elif kind == "source":
        return _plan_source(kind, pm, config, subject_ids, warnings)
    elif kind == "tract":
        return _plan_tract(kind, pm, config)
    elif kind == "stats":
        return _plan_stats(kind, pm, config)
    elif kind == "blender":
        return _plan_blender(kind, pm, config, warnings)
    elif kind == "nifti_average":
        return _plan_nifti_average(kind, pm, config)
    elif kind == "nilearn":
        return _plan_nilearn(kind, pm, config)
    else:  # pragma: no cover - ALL_KINDS/NO_SCHEMA_KINDS covers everything else
        return [], None


def plan_jobs(
    kind: str, body: PlanRequest
) -> tuple[list[PlanJob], dict[str, Any] | None, list[str]] | None:
    """The per-kind planners' answer for *body*: ``(jobs, resolved, warnings)``.

    ``None`` when the kind has no config schema to plan from. Raises :class:`HTTPException`
    (404 unknown kind, 422 a config that does not deserialize or an output outside the
    project) exactly as ``POST /api/plan/{kind}`` answers. This is the folder resolution alone;
    :func:`plan` adds the cost estimate and the lock conflicts. The Jobs API reuses it to name a
    job's output folder (:func:`tit.server.job_outputs.job_output_dir`), so the two cannot
    disagree.
    """
    from tit.config_io import deserialize_config

    if kind not in ALL_KINDS:
        raise HTTPException(status_code=404, detail=f"unknown kind: {kind}")
    if body.created_by == "agent":
        body.config = with_app_defaults(kind, body.config)

    warnings: list[str] = []

    try:
        cls = cls_for(kind, body.config)
    except KindNotConfigurable as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if cls is None:
        return None

    config_dict = body.config
    if kind == "pre":
        from tit.pre.config import migrate_legacy_keys

        config_dict = migrate_legacy_keys(config_dict, warnings=warnings)

    from tit.jobs.config_check import runner_view

    try:
        config = deserialize_config(cls, runner_view(kind, config_dict))
        if kind in {"ex", "mex", "flex", "flex_adaptive", "flex_multi_threshold"}:
            from tit.opt.masks import validate_mask_paths

            validate_mask_paths(config)
        elif kind == "analyzer":
            from tit.analyzer.masks import validate_mask_path

            validate_mask_path(config)
    except (ValueError, TypeError, KeyError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    pm = get_path_manager()
    try:
        jobs, resolved = _plan_kind(kind, pm, config, body, warnings)
    except ValueError as exc:  # a name or subject id no folder can have
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    _require_outputs_inside_project(pm, jobs)
    return jobs, resolved, warnings


@router.post(
    "/api/plan/{kind}",
    response_model=PlanResult,
    summary="Resolve what running this config would do (outputs, overwrite conflicts, "
    "lock waits, cost)",
)
def plan(kind: str, body: PlanRequest) -> PlanResult:
    planned = plan_jobs(kind, body)
    if planned is None:
        return PlanResult(
            jobs=[],
            lock_conflicts=[],
            cost=PlanCost(cpus=0.0, mem_gb=0.0, eta_minutes=None),
            warnings=[
                f"kind={kind!r} has no config schema yet; nothing can be planned"
            ],
            resolved=None,
        )
    jobs, resolved, warnings = planned
    subject_ids = list(body.subject_ids or [])

    # One job per product runs at a time, so the plan's jobs run one after another.
    cost = _plan_cost(kind, body.config, resolved=resolved, jobs=jobs)
    lock_conflicts = _plan_lock_conflicts(
        kind, subject_ids or [j.subject for j in jobs if j.subject], body.config
    )

    return PlanResult(
        jobs=jobs,
        lock_conflicts=lock_conflicts,
        cost=cost,
        warnings=warnings,
        resolved=resolved,
    )
