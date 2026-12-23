"""``/api/jobs`` and ``/api/jobs/groups`` — thin HTTP wrappers over :mod:`tit.jobs.manager`.

Every rule that decides *whether* a job can run (dependencies, locks, budget) lives in
:mod:`tit.jobs`; this module only translates HTTP into :class:`~tit.jobs.manager.JobManager`
calls, plus the group/DAG seam into :mod:`tit.jobs.plans`. ``/api/jobs/groups`` covers every
per-subject kind (``pre``, ``sim``, ``flex``, ``flex_adaptive``, ``flex_multi_threshold``, ``ex``, ``mex``);
the concurrency cap it carries is enforced by the scheduler, never by client-side POST timing.
"""

from __future__ import annotations

import json
import logging
from typing import Annotated, Any

from fastapi import APIRouter, Body, HTTPException, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from tit.server.schemas import MissingInputs, PreflightResult, SubjectId
from starlette.concurrency import run_in_threadpool

from tit.jobs.bootstrap import get_manager
from tit.jobs.config_check import check_job_config
from tit.jobs.manager import JobManager
from tit.jobs.preflight import preflight
from tit.jobs.spec import CREATED_BY_VALUES, JOB_KINDS, JOB_STATES
from tit.paths import is_valid_subject_id
from tit.server.app_defaults import with_app_defaults
from tit.server.job_outputs import RUN_FOLDER_FIELD, job_output_dir
from tit.server.overwrite_policy import (
    check_overwrite_permission,
    planned_outputs,
    refuse_outputs_of_active_jobs,
    refuse_unconfirmed_overwrite,
)
from tit.server.routes.validate import refuse_unknown_keys

logger = logging.getLogger(__name__)

router = APIRouter()


def _checked_subject_ids(subject_ids: Any) -> list[str]:
    """*subject_ids* as a list, or an HTTP 422 naming the first one that is not a subject id.

    Enforced here, before the job is persisted: a subject id becomes a path component
    (``sub-<id>``) in every runner downstream, and one carrying a separator or ``..`` used to
    reach outside the project (``tit.paths.validate_subject_id``, which is the same grammar).
    """
    if not isinstance(subject_ids, list):
        raise HTTPException(status_code=422, detail="subject_ids must be an array")
    for sid in subject_ids:
        if not is_valid_subject_id(sid):
            raise HTTPException(
                status_code=422,
                detail=(
                    f"invalid subject id {sid!r}: letters, digits, '_' and '-' only, "
                    f"starting with a letter or digit, at most 64 characters"
                ),
            )
    return list(subject_ids)


#: Why a direct agent submission is refused while approval is required (ARCHITECTURE §6).
AGENT_NEEDS_APPROVAL = (
    "TI-Toolbox requires the user's approval for agent-submitted jobs. Propose the work with "
    "propose_pipeline (POST /api/proposals) and wait for the user to approve it in the app; "
    "approved steps are queued by the app itself. The user can allow direct agent submissions "
    "in Settings > Project > AI assistant."
)


def _created_by(body: dict[str, Any]) -> str:
    """Who submitted: ``"gui"`` unless the client names itself (the agent plugin sends
    ``"agent"``). Recorded in ``spec.json`` and passed to the runner as ``TIT_INTERFACE``; the
    job itself runs identically whoever submitted it.

    ``"agent"`` is refused (403) unless the project setting ``agent_auto_submit`` is on: an
    agent proposes (``/api/proposals``) and the user approves. A rule for a cooperating agent,
    not a security boundary -- whoever holds the server token can do anything the app can.
    """
    value = body.get("created_by", "gui")
    if value not in CREATED_BY_VALUES:
        raise HTTPException(
            status_code=422,
            detail=f"created_by must be one of {list(CREATED_BY_VALUES)}",
        )
    if value == "agent":
        from tit.server.routes.settings import agent_auto_submit

        if not agent_auto_submit():
            raise HTTPException(status_code=403, detail=AGENT_NEEDS_APPROVAL)
    return value


def _manager(request: Request) -> JobManager:
    return get_manager(request.app)


@router.get("/api/jobs", summary="List jobs, most recent first")
def list_jobs(
    request: Request,
    state: str | None = Query(default=None),
    subject: Annotated[SubjectId | None, Query()] = None,
    kind: str | None = Query(default=None),
    limit: int | None = Query(default=None, ge=1),
) -> list[dict[str, Any]]:
    if state is not None and state not in JOB_STATES:
        raise HTTPException(status_code=422, detail=f"invalid state: {state!r}")
    if kind is not None and kind not in JOB_KINDS:
        raise HTTPException(status_code=422, detail=f"invalid kind: {kind!r}")
    return _manager(request).list_jobs(
        state=state, subject=subject, kind=kind, limit=limit
    )


def _check_config(kind: str, config: dict[str, Any]) -> None:
    """HTTP 422 unless the runner can read *config* and it has no key the runner would ignore.

    ``check_job_config`` is the runner's own deserialisation, strict; ``refuse_unknown_keys``
    is ``POST /api/validate``'s unknown-key rule for the kinds ``check_job_config`` does not
    cover. A misspelled key used to be accepted here and silently ignored by the runner.
    """
    try:
        check_job_config(kind, config)
        refuse_unknown_keys(kind, config)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _check_subjects_agree(
    kind: str, config: dict[str, Any], subject_ids: list[str]
) -> None:
    """HTTP 422 when the body's *subject_ids* and the config's subjects differ.

    The record and the locks name the body's subjects, the runner reads the config's: a body
    naming A over a config naming B held A's locks while B was processed. A cohort config
    (:func:`runs_once_for_all_subjects`) names its own rows and is not compared.
    """
    if not subject_ids or runs_once_for_all_subjects(kind, config):
        return
    field = "subject_ids" if kind == "pre" else "subject_id"
    named = config.get(field)
    named = named if isinstance(named, list) else [named] if named else []
    if named and set(named) != set(subject_ids):
        raise HTTPException(
            status_code=422,
            detail=f"subject_ids {subject_ids} do not match the config's {field} "
            f"{config.get(field)!r}; send the same subjects in both.",
        )


def _check_freesurfer_inputs(
    kind: str, config: dict[str, Any], subject_ids: list[str]
) -> None:
    """Reject unavailable optional FreeSurfer inputs before queuing a computation."""
    if kind != "pre" or not config.get("run_freesurfer"):
        return
    from tit.paths import get_path_manager
    from tit.pre.preflight import find_missing_preprocessing_inputs

    problems = find_missing_preprocessing_inputs(
        get_path_manager().project_dir,
        subject_ids or config.get("subject_ids", []),
        run_freesurfer=True,
        freesurfer_recon_all=config.get("freesurfer_recon_all", True),
        freesurfer_subregions=config.get("freesurfer_subregions", []),
        convert_dicom=config.get("convert_dicom", False),
        skip_existing_outputs=config.get("skip_existing_outputs", False),
        bids_filters=config.get("bids_filters"),
    )
    if problems:
        raise HTTPException(
            status_code=422, detail="; ".join(p.message for p in problems)
        )


def _preflight(kind: str, config: dict[str, Any], project_dir: str) -> list[Any]:
    """:func:`tit.jobs.preflight.preflight`; a name or id no path can have is HTTP 422."""
    try:
        return preflight(kind, config, project_dir)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _missing_inputs(
    manager: JobManager, jobs: list[tuple[str, dict[str, Any], list[str]]]
) -> JSONResponse | None:
    """HTTP 422 ``{detail: "Missing inputs", missing: [...]}``, or ``None`` when every job's
    required inputs are on disk.

    Runs the :mod:`tit.jobs.preflight` sweep over each ``(kind, config, subject_ids)`` before
    anything is persisted: a job whose required file is not on disk used to be accepted and
    then die minutes later inside the runner (an analyzer job in voxel space whose subject
    has no FastSurfer parcellation, say). A ``pre`` config carries its subjects in the body,
    not the config, so they are merged in for that kind.
    """
    missing = []
    for kind, config, subject_ids in jobs:
        if kind == "pre" and subject_ids and not config.get("subject_ids"):
            config = {**config, "subject_ids": subject_ids}
        for item in _preflight(kind, config, manager.project_dir):
            if item not in missing:
                missing.append(item)
    if not missing:
        return None
    return JSONResponse(
        status_code=422,
        content={"detail": "Missing inputs", "missing": [m.to_dict() for m in missing]},
    )


@router.post(
    "/api/jobs/preflight",
    response_model=PreflightResult,
    summary="Check a job's required inputs without submitting it",
)
def preflight_job(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    kind = body.get("kind")
    if kind not in JOB_KINDS:
        raise HTTPException(
            status_code=422, detail=f"invalid or missing kind: {kind!r}"
        )
    config = body.get("config")
    if not isinstance(config, dict):
        raise HTTPException(status_code=422, detail="config must be an object")
    subject_ids = _checked_subject_ids(body.get("subject_ids") or [])
    if body.get("created_by") == "agent":
        config = with_app_defaults(kind, config)
    if kind == "pre" and subject_ids and not config.get("subject_ids"):
        config = {**config, "subject_ids": subject_ids}
    found = _preflight(kind, config, _manager(request).project_dir)
    return {"missing": [m.to_dict() for m in found]}


@router.post(
    "/api/jobs",
    status_code=201,
    summary="Submit one job",
    responses={
        422: {"model": MissingInputs, "description": "missing inputs or a bad body"}
    },
)
def submit_job(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    kind = body.get("kind")
    if kind not in JOB_KINDS:
        raise HTTPException(
            status_code=422, detail=f"invalid or missing kind: {kind!r}"
        )
    config = body.get("config")
    if not isinstance(config, dict):
        raise HTTPException(status_code=422, detail="config must be an object")
    subject_ids = _checked_subject_ids(body.get("subject_ids"))
    created_by = _created_by(body)
    # An agent sends only what it chose; the rest is the run pages' (tit.server.app_defaults).
    if created_by == "agent":
        config = with_app_defaults(kind, config)
    # A config the runner cannot deserialise (a `sim` config with no `subject_id`/`montages`)
    # used to be accepted, written to config.json, and only died minutes later inside
    # `tit/sim/__main__.py`; one with a misspelled key ran with that key ignored.
    _check_config(kind, config)
    _check_subjects_agree(kind, config, subject_ids)
    _check_freesurfer_inputs(kind, config, subject_ids)
    refused = _missing_inputs(_manager(request), [(kind, config, subject_ids)])
    if refused is not None:
        return refused
    check_overwrite_permission(
        kind,
        config,
        subject_ids,
        manager=_manager(request),
        overwrite=bool(body.get("overwrite", False)),
    )
    try:
        return _manager(request).submit(
            kind,
            config,
            subject_ids,
            after=body.get("after"),
            tags=body.get("tags"),
            overwrite=bool(body.get("overwrite", False)),
            created_by=created_by,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post(
    "/api/jobs/groups",
    status_code=201,
    summary="Submit one job per subject with a shared group id and a scheduler-enforced cap",
    responses={
        422: {"model": MissingInputs, "description": "missing inputs or a bad body"}
    },
)
def submit_group(request: Request, body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Submit a per-subject job group (R3).

    ``kind=pre`` expands into ``tit.jobs.plans.plan_preprocessing``'s G1-G6/report DAG;
    ``sim``/``flex``/``flex_adaptive``/``flex_multi_threshold``/``ex``/``mex`` expand into one independent
    job per ``(subject, config)`` entry via ``tit.jobs.plans.plan_per_subject``.

    The whole group is created queued in this one request; tit.jobs.scheduler.evaluate() runs one
    job per product at a time, so its jobs run one after another. A `parallel_subjects` field from
    an older client is ignored.

    `subject_configs` (optional, additive) carries per-subject resolved configs -- a page whose
    config depends on the subject (an ROI resolved against that subject's atlas, a leadfield
    path) sends one entry per job instead of one template. Entries are matched to
    `subject_ids` by their `subject_id`; a subject with no entry uses `config`. Whatever the
    caller sends, each generated config's `subject_id` is forced to its own subject.
    """
    from tit.jobs.plans import GROUP_KINDS

    kind = body.get("kind")
    if kind not in GROUP_KINDS:
        raise HTTPException(
            status_code=422,
            detail=f"kind must be one of {GROUP_KINDS} for a job group, got {kind!r}",
        )
    config = body.get("config")
    if not isinstance(config, dict):
        raise HTTPException(
            status_code=422, detail="config must be an object and subject_ids an array"
        )
    subject_ids = _checked_subject_ids(body.get("subject_ids"))
    created_by = _created_by(body)
    subject_configs = body.get("subject_configs")
    # An agent sends only what it chose; the rest is the run pages' (tit.server.app_defaults).
    if created_by == "agent":
        config = with_app_defaults(kind, config)
        if isinstance(subject_configs, list):
            subject_configs = [
                (
                    {**e, "config": with_app_defaults(kind, e.get("config"))}
                    if isinstance(e, dict)
                    else e
                )
                for e in subject_configs
            ]
    tags = body.get("tags") or []
    if not isinstance(tags, list):
        raise HTTPException(status_code=422, detail="tags must be an array")
    try:
        planned = plan_submission(
            _manager(request),
            kind,
            config,
            subject_ids,
            subject_configs=subject_configs,
            tags=tags,
            overwrite=bool(body.get("overwrite", False)),
        )
    except InputsMissing as exc:
        return exc.response
    return _manager(request).submit_plan(planned, created_by=created_by)


#: Kinds whose config names its whole cohort and has no ``subject_id`` field (``subjects`` /
#: ``subject_simulation_pairs`` rows, a source run's ``subject_ids`` or ``pairs``): one job runs
#: every subject, as the run pages submit it. A job per subject would repeat the whole run.
ONCE_FOR_ALL_SUBJECTS_KINDS: tuple[str, ...] = (
    "stats",
    "nifti_average",
    "nilearn",
    "source",
)


def runs_once_for_all_subjects(kind: str, config: dict[str, Any]) -> bool:
    """True when one job of *kind* with *config* covers all its subjects (see
    :data:`ONCE_FOR_ALL_SUBJECTS_KINDS`), and for an analyzer config in group mode."""
    return kind in ONCE_FOR_ALL_SUBJECTS_KINDS or (
        kind == "analyzer" and config.get("mode") == "group"
    )


class InputsMissing(Exception):
    """:func:`plan_submission`'s refusal: ``response`` is the route's 422 body as sent."""

    def __init__(self, response: JSONResponse) -> None:
        super().__init__("Missing inputs")
        self.response = response
        self.missing: list[dict[str, Any]] = json.loads(response.body)["missing"]


def plan_submission(
    manager: JobManager,
    kind: str,
    config: dict[str, Any],
    subject_ids: list[str],
    *,
    subject_configs: Any = None,
    tags: list[str] | None = None,
    overwrite: bool = False,
) -> list[Any]:
    """Every check ``POST /api/jobs/groups`` makes, returning the jobs it would submit.

    Shared with the proposal engine (:mod:`tit.server.proposals`), which queues an approved
    step through exactly this path. Group kinds expand as :func:`submit_group` documents; a
    config that runs once for all its subjects (:func:`runs_once_for_all_subjects`) is one job,
    as its run page submits it; any other kind becomes one job per subject with that subject's
    id in its config (what the agent plugin's ``submit_job`` sends to ``POST /api/jobs``).
    Raises :class:`HTTPException` (422/409/501) or :class:`InputsMissing`.
    """
    from tit.jobs.plans import GROUP_KINDS
    from tit.jobs.spec import PlannedJob

    tags = list(tags or [])
    if kind == "pre":
        _check_config(kind, config)
        _check_subjects_agree(kind, config, subject_ids)
        planned = _plan_pre_group(config, subject_ids)
        _check_freesurfer_inputs(kind, config, subject_ids)
        # The whole group's flags at once: an early stage (DICOM conversion) supplies what a
        # later one (charm) needs, which a per-stage sweep could not know.
        refused = _missing_inputs(manager, [(kind, config, subject_ids)])
    else:
        if runs_once_for_all_subjects(kind, config):
            _check_config(kind, config)
            planned = [
                PlannedJob(
                    label=f"all:{kind}",
                    kind=kind,
                    config=dict(config),
                    subject_ids=list(subject_ids),
                    tags=tags,
                    overwrite=overwrite,
                )
            ]
        elif kind in GROUP_KINDS:
            planned = _plan_generic_group(
                kind,
                config,
                subject_ids,
                {"subject_configs": subject_configs},
                tags,
                overwrite,
            )
        else:
            planned = []
            for sid in subject_ids:
                entry = {**config, "subject_id": sid}
                _check_config(kind, entry)
                planned.append(
                    PlannedJob(
                        label=f"{sid}:{kind}",
                        kind=kind,
                        config=entry,
                        subject_ids=[sid],
                        tags=tags,
                        overwrite=overwrite,
                    )
                )
        refused = _missing_inputs(
            manager, [(j.kind, j.config, j.subject_ids) for j in planned]
        )
    if refused is not None:
        raise InputsMissing(refused)
    receipts = [
        (
            job,
            planned_outputs(
                job.kind, job.config, job.subject_ids, overwrite=job.overwrite
            ),
        )
        for job in planned
    ]
    # Two jobs into one folder is refused before the overwrite question is asked: no answer
    # to "replace what is on disk?" makes such a group safe.
    _refuse_shared_output_dirs(receipts)
    refuse_outputs_of_active_jobs(
        manager, [(job.kind, job.config, outputs) for job, outputs in receipts]
    )
    for job, outputs in receipts:
        refuse_unconfirmed_overwrite(job.kind, outputs, overwrite=job.overwrite)
    return planned


def _refuse_shared_output_dirs(receipts: list[tuple[Any, list[Any]]]) -> None:
    """HTTP 422 when two jobs of one submission would write one output folder.

    The scheduler runs a group's jobs one after another, nothing exists at submit, and no
    runner refuses an existing folder of its own kind, so the second job silently replaced the
    first's results (two Simulator rows with one montage name; two Ex targets sharing a run
    name). One output folder belongs to one job, as it already does for analyses.
    """
    claims: dict[str, int] = {}
    for job, outputs in receipts:
        field = RUN_FOLDER_FIELD.get(job.kind)
        if field and not job.config.get(field):
            continue
        for output in outputs:
            claims[output.output_dir] = claims.get(output.output_dir, 0) + 1
    shared = [folder for folder, count in claims.items() if count > 1]
    if shared:
        raise HTTPException(
            status_code=422,
            detail=(
                f"{claims[shared[0]]} jobs of this group would write the same folder "
                f"{shared[0]}; the last to run would replace the others' results. Give "
                "each job its own montage or run name."
            ),
        )


def _plan_pre_group(config: dict[str, Any], subject_ids: list[str]) -> list[Any]:
    try:
        from tit.jobs.plans import plan_preprocessing
    except ImportError as exc:
        raise HTTPException(
            status_code=501,
            detail=(
                "job groups are not available yet: tit.jobs.plans.plan_preprocessing has not "
                "been implemented (Stage 1, B3)"
            ),
        ) from exc

    try:
        from tit.config_io import deserialize_config
        from tit.pre.config import PreprocessConfig, migrate_legacy_keys

        # A key from before the FastSurfer stage means what the runner and the plan route
        # read it as (`run_recon` is the FastSurfer stage), not nothing.
        pre_config = deserialize_config(PreprocessConfig, migrate_legacy_keys(config))
    except Exception as exc:  # invalid config shape -> 422, not a 500
        raise HTTPException(
            status_code=422, detail=f"invalid PreprocessConfig: {exc}"
        ) from exc

    try:
        return plan_preprocessing(pre_config, subject_ids)
    except NotImplementedError as exc:
        raise HTTPException(
            status_code=501, detail=f"job groups are not available yet: {exc}"
        ) from exc


def _plan_generic_group(
    kind: str,
    config: dict[str, Any],
    subject_ids: list[str],
    body: dict[str, Any],
    tags: list[str],
    overwrite: bool,
) -> list[Any]:
    """One job per (subject, config) entry -- see `submit_group`'s `subject_configs` note."""
    from tit.jobs.plans import plan_per_subject

    entries: list[tuple[str, dict[str, Any]]] = []
    raw_entries = body.get("subject_configs")
    if raw_entries is not None and not isinstance(raw_entries, list):
        raise HTTPException(status_code=422, detail="subject_configs must be an array")
    by_subject: dict[str, list[dict[str, Any]]] = {}
    for entry in raw_entries or []:
        if (
            not isinstance(entry, dict)
            or not isinstance(entry.get("subject_id"), str)
            or not isinstance(entry.get("config"), dict)
        ):
            raise HTTPException(
                status_code=422,
                detail="each subject_configs entry needs a subject_id string and a config object",
            )
        by_subject.setdefault(entry["subject_id"], []).append(entry["config"])
    unknown = set(by_subject) - set(subject_ids)
    if unknown:
        raise HTTPException(
            status_code=422,
            detail=f"subject_configs names subjects not in subject_ids: {sorted(unknown)}",
        )
    if kind == "sim":
        from tit.sim.config import check_xyz_montages_one_subject

        # Each config with the subjects it would run for (the template: every subject without
        # an entry), before the loop below overwrites its `subject_id` with the job's.
        uses = [(c, [s]) for s, configs in by_subject.items() for c in configs]
        uses.append((config, [s for s in subject_ids if s not in by_subject]))
        try:
            for entry_config, subjects in uses:
                if subjects:
                    check_xyz_montages_one_subject(entry_config, subjects)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    for subject_id in subject_ids:
        if not isinstance(subject_id, str):
            raise HTTPException(
                status_code=422, detail="subject_ids must be an array of strings"
            )
        for entry_config in by_subject.get(subject_id) or [config]:
            # `plan_per_subject` round-trips each config through its dataclass, which drops
            # a key the class does not have: refuse it first, as /api/validate would.
            _check_config(kind, {**entry_config, "subject_id": subject_id})
            entries.append((subject_id, entry_config))

    try:
        return plan_per_subject(kind, entries, tags=tags, overwrite=overwrite)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (
        TypeError,
        KeyError,
    ) as exc:  # a config that does not fit the kind's dataclass
        raise HTTPException(
            status_code=422, detail=f"invalid config for kind {kind!r}: {exc}"
        ) from exc


@router.get("/api/jobs/{job_id}", summary="One job's spec, live status, and artifacts")
def get_job(request: Request, job_id: str) -> dict[str, Any]:
    detail = _manager(request).get_detail(job_id)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"unknown job: {job_id}")
    spec = detail["spec"]
    # The folder the desktop's folder buttons open (see tit.server.job_outputs).
    return {
        **detail,
        "output_dir": job_output_dir(
            spec["kind"], spec["config"], spec["subject_ids"], detail["artifacts"]
        ),
    }


@router.delete(
    "/api/jobs/{job_id}",
    status_code=204,
    summary="Forget a finished job (queued/running jobs must be cancelled first)",
)
def delete_job(request: Request, job_id: str) -> None:
    try:
        result = _manager(request).delete(job_id)
    except OSError as exc:
        raise HTTPException(
            status_code=500,
            detail="Could not remove the job from disk; retry after checking filesystem access.",
        ) from exc
    if result == "not_found":
        raise HTTPException(status_code=404, detail=f"unknown job: {job_id}")
    if result == "not_terminal":
        raise HTTPException(
            status_code=409, detail="job is still queued/running; cancel it first"
        )


@router.get(
    "/api/jobs/{job_id}/events",
    summary="Events since a given sequence number (reconnect/backfill; live tailing uses /ws/jobs)",
)
def get_events(
    request: Request, job_id: str, since: int = Query(default=0, ge=0)
) -> list[dict[str, Any]]:
    events = _manager(request).get_events(job_id, since=since)
    if events is None:
        raise HTTPException(status_code=404, detail=f"unknown job: {job_id}")
    return events


@router.get(
    "/api/jobs/{job_id}/log",
    response_class=PlainTextResponse,
    summary="Raw stdout/stderr log tail",
)
def get_log(
    request: Request, job_id: str, tail: int | None = Query(default=None, ge=1)
) -> str:
    log = _manager(request).get_log(job_id, tail=tail)
    if log is None:
        raise HTTPException(status_code=404, detail=f"unknown job: {job_id}")
    return log


@router.get(
    "/api/jobs/{job_id}/artifacts",
    summary="The job's output folder as it is on disk (every file, with sizes)",
)
async def get_artifacts(request: Request, job_id: str) -> dict[str, Any]:
    # A directory walk: keep it off the event loop.
    outputs = await run_in_threadpool(_job_outputs, _manager(request), job_id)
    if outputs is None:
        raise HTTPException(status_code=404, detail=f"unknown job: {job_id}")
    return outputs


def _job_outputs(manager: JobManager, job_id: str) -> dict[str, Any] | None:
    """The folder the header's folder button opens (``output_dir``), listed from disk.

    A pre-processing stage registers no artifact, so the registered list alone left its
    Artifacts tab empty beside a button that opened its outputs. A job with no single folder
    (two montages) still lists the folder of what it registered (``JobManager.get_outputs``).
    """
    detail = manager.get_detail(job_id)
    if detail is None:
        return None
    spec = detail["spec"]
    folder = job_output_dir(
        spec["kind"], spec["config"], spec["subject_ids"], detail["artifacts"]
    )
    return manager.get_outputs(job_id, folder)


@router.post(
    "/api/jobs/{job_id}/cancel",
    summary="Cancel a queued or running job (tree snapshot -> SIGTERM -> SIGKILL)",
)
async def cancel_job(request: Request, job_id: str) -> dict[str, Any]:
    # cancel() blocks up to the SIGTERM grace period; keep it off the request-handling loop.
    status = await run_in_threadpool(_manager(request).cancel, job_id)
    if status is None:
        raise HTTPException(status_code=404, detail=f"unknown job: {job_id}")
    return status


@router.post(
    "/api/jobs/{job_id}/force",
    summary="Force a stuck/lost job to a terminal state without waiting for the process",
)
def force_job(request: Request, job_id: str) -> dict[str, Any]:
    status = _manager(request).force(job_id)
    if status is None:
        raise HTTPException(status_code=404, detail=f"unknown job: {job_id}")
    return status
