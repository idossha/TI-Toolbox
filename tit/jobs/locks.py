"""Advisory, filesystem-based locks.

Keys are **held by the runner process itself** (``with`` :func:`hold_for_job` in every runner's
``__main__``) and *predicted* by the scheduler by reading the same lock directory with
:func:`holders`. Runs outside a job -- a bare ``simnibs_python -m tit.sim cfg.json`` from a
second shell, or ``run_simulation()`` in a notebook -- remain advisory: nothing stops them, they
just don't register a hold.

Storage: one directory per **held (resource, mode, holder)** triple,
``jobs/.locks/<sha1(discriminator)[:16]>/lock.json``, created with :func:`os.mkdir` (atomic on
bind mounts — no ``:`` or arbitrary user text in path components; NTFS-hostile characters never
appear because the directory name is a hash). Reader/writer semantics: a ``"write"`` request
conflicts with *any* existing holder of the same resource (read or write) other than itself; a
``"read"`` request conflicts only with an existing ``"write"`` holder of the same resource — so
concurrent readers each get their own directory (discriminated by job id) and never collide.

The full lock-key table (which kind holds which resource, in which mode) lives in
:func:`keys_for`.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import os
import time
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import psutil

from tit.jobs.registry import _storage_path, jobs_root

logger = logging.getLogger(__name__)

LOCKS_SUBDIR = ".locks"
DESCRIPTOR_FILE = "lock.json"
ENV_STRICT = (
    "TIT_LOCKS"  # "strict" refuses on ANY conflict; write-vs-write always refuses
)


class LockConflictError(RuntimeError):
    """Raised by :func:`hold` on a write-against-write conflict (always), and on any other
    conflict in strict mode (``TIT_LOCKS=strict``)."""


@dataclass(frozen=True)
class LockRequest:
    """One lock a job needs. ``resource`` excludes the mode (e.g. ``"subject:001:m2m"``)."""

    resource: str
    mode: str = "write"  # "write" (exclusive) | "read" (shared among readers)

    @property
    def key(self) -> str:
        """Human-readable key for display (``LockConflict.key``), e.g. ``subject:001:m2m:write``."""
        return f"{self.resource}:{self.mode}"


def locks_dir(project_dir: str) -> str:
    return _storage_path(
        project_dir, os.path.join(jobs_root(project_dir), LOCKS_SUBDIR)
    )


def _discriminator(request: LockRequest, job_id: str) -> str:
    if request.mode == "read":
        return f"{request.resource}::read::{job_id}"
    return request.resource


def _dir_for(project_dir: str, request: LockRequest, job_id: str) -> str:
    digest = hashlib.sha1(_discriminator(request, job_id).encode()).hexdigest()[:16]
    return _storage_path(project_dir, os.path.join(locks_dir(project_dir), digest))


def _is_alive(pid: int, create_time: float) -> bool:
    from tit.jobs.runner import is_alive  # local import: avoid a module-load cycle

    return is_alive(pid, create_time)


def holders(project_dir: str, *, reconcile_stale: bool = True) -> list[dict[str, Any]]:
    """Every currently-held lock, as descriptor dicts (``{key, resource, mode, job_id, pid,
    create_time, ts}``). Stale entries (process gone) are removed as a side effect when
    *reconcile_stale* is true (the default; boot-time reconciliation passes it explicitly, but
    every read benefits since a crashed holder never cleans up after itself).
    """
    base = locks_dir(project_dir)
    found: list[dict[str, Any]] = []
    try:
        entries = os.listdir(base)
    except OSError:
        return found
    for name in entries:
        try:
            directory = _storage_path(project_dir, os.path.join(base, name))
            path = _storage_path(project_dir, os.path.join(directory, DESCRIPTOR_FILE))
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, json.JSONDecodeError):
            continue
        pid = data.get("pid")
        create_time = data.get("create_time")
        if reconcile_stale and pid is not None and create_time is not None:
            if not _is_alive(int(pid), float(create_time)):
                _remove_dir(project_dir, directory)
                continue
        found.append(data)
    return found


def _remove_dir(project_dir: str, path: str) -> None:
    try:
        path = _storage_path(project_dir, path)
        if os.path.islink(path):
            os.unlink(path)
            return
        for name in os.listdir(path):
            with contextlib.suppress(OSError):
                os.remove(os.path.join(path, name))
        os.rmdir(path)
    except OSError:
        pass


def parse_key(key: str) -> LockRequest:
    """Inverse of :attr:`LockRequest.key` (``"<resource>:<mode>"``); unknown/missing mode
    suffix defaults to ``"write"`` (the conservative choice — treat it as exclusive)."""
    if key.endswith(":read"):
        return LockRequest(resource=key[: -len(":read")], mode="read")
    if key.endswith(":write"):
        return LockRequest(resource=key[: -len(":write")], mode="write")
    return LockRequest(resource=key, mode="write")


def release_job(project_dir: str, job_id: str) -> int:
    """Forcibly remove every lock directory held by *job_id*, regardless of liveness.

    Used by :meth:`tit.jobs.manager.JobManager.force` — a job being forced to a terminal state
    isn't waited on, so its locks must be dropped immediately rather than on the next lazy
    :func:`holders` reconciliation. Returns the number of directories removed.
    """
    base = locks_dir(project_dir)
    removed = 0
    try:
        entries = os.listdir(base)
    except OSError:
        return 0
    for name in entries:
        try:
            path = _storage_path(project_dir, os.path.join(base, name))
            descriptor = _storage_path(project_dir, os.path.join(path, DESCRIPTOR_FILE))
            with open(descriptor, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, json.JSONDecodeError):
            continue
        if data.get("job_id") == job_id:
            _remove_dir(project_dir, path)
            removed += 1
    return removed


def reconcile(project_dir: str) -> int:
    """Boot-time sweep: drop lock directories whose holder process is gone.

    Returns the number of stale directories removed.
    """
    before = len(holders(project_dir, reconcile_stale=False))
    after = len(holders(project_dir, reconcile_stale=True))
    return max(before - after, 0)


def match_conflicts(
    requests: list[LockRequest],
    current_holders: list[dict[str, Any]],
    *,
    self_job_id: str | None = None,
) -> list[dict[str, Any]]:
    """Pure function: which of *current_holders* block *requests* (reader/writer rule).

    Takes an already-fetched holder list (rather than reading the lock directory itself) so the
    scheduler can reuse one on-disk scan across every queued job in a tick, and so this rule is
    unit-testable without any filesystem I/O.
    """
    blocking: list[dict[str, Any]] = []
    seen_job_ids: set[str] = set()
    for request in requests:
        for holder in current_holders:
            if holder.get("job_id") == self_job_id:
                continue
            if holder.get("resource") != request.resource:
                continue
            holder_mode = holder.get("mode", "write")
            if request.mode == "write" or holder_mode == "write":
                if holder["job_id"] not in seen_job_ids:
                    blocking.append(holder)
                    seen_job_ids.add(holder["job_id"])
    return blocking


def conflicts(
    project_dir: str,
    requests: list[LockRequest],
    *,
    self_job_id: str | None = None,
) -> list[dict[str, Any]]:
    """Holders that block *requests* (reader/writer rule), excluding *self_job_id*."""
    return match_conflicts(requests, holders(project_dir), self_job_id=self_job_id)


@contextlib.contextmanager
def hold(
    project_dir: str,
    job_id: str,
    requests: list[LockRequest],
    *,
    pid: int | None = None,
    strict: bool | None = None,
) -> Iterator[None]:
    """Acquire *requests* for the duration of the context (called by the runner process).

    Policy has two tiers. A **write against a live write** always raises
    :class:`LockConflictError`, whatever the mode: two processes writing one subject's head
    model is the corruption this whole module exists to prevent, and "warn and proceed" is not
    a policy for it. Every other conflict (a reader against a writer, a writer against readers)
    keeps the historical warn-and-continue default, and ``strict=True`` / ``TIT_LOCKS=strict``
    raises on those too.

    A write lock's directory is named after the resource alone, so two jobs wanting the same
    exclusive resource want the same directory. It is never taken from a live owner: the
    descriptor of a *different, still-running* job is left exactly as it was, so `holders`
    keeps naming the real owner and that owner's own release does not free someone else's lock.
    """
    if strict is None:
        strict = os.environ.get(ENV_STRICT, "").strip().lower() == "strict"
    pid = pid if pid is not None else os.getpid()
    try:
        create_time = psutil.Process(pid).create_time()
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        create_time = time.time()

    held_dirs: list[str] = []
    try:
        blocking = conflicts(project_dir, requests, self_job_id=job_id)
        if blocking:
            msg = (
                f"job {job_id}: lock conflict on "
                f"{sorted({b.get('key', b.get('resource', '?')) for b in blocking})} "
                f"held by {sorted({b['job_id'] for b in blocking})}"
            )
            write_write = _write_against_write(requests, blocking)
            if strict or write_write:
                raise LockConflictError(msg)
            logger.warning(msg)
        os.makedirs(locks_dir(project_dir), exist_ok=True)
        for request in requests:
            path = _dir_for(project_dir, request, job_id)
            try:
                os.mkdir(path)
            except FileExistsError:
                if _owned_by_another_live_job(project_dir, path, job_id):
                    # Someone else's exclusive lock. Do not overwrite the descriptor: that
                    # made `holders` report the wrong owner, and made this job's release
                    # remove the other job's lock directory.
                    raise LockConflictError(
                        f"job {job_id}: {request.key} is held by another live job"
                    ) from None
                # Same (resource, mode, job) re-entered (e.g. a rerun reusing the id), or a
                # dead holder's leftovers — fine to claim.
            descriptor = {
                "key": request.key,
                "resource": request.resource,
                "mode": request.mode,
                "job_id": job_id,
                "pid": pid,
                "create_time": create_time,
                "ts": time.time(),
            }
            descriptor_path = _storage_path(
                project_dir, os.path.join(path, DESCRIPTOR_FILE)
            )
            with open(descriptor_path, "w", encoding="utf-8") as fh:
                json.dump(descriptor, fh)
            held_dirs.append(path)
        yield
    finally:
        for path in held_dirs:
            _remove_dir(project_dir, path)


def hold_for_job(
    kind: str, subject_ids: list[str], config: dict[str, Any]
) -> contextlib.AbstractContextManager[None]:
    """The locks a job runner holds while it runs: :func:`keys_for` *kind*, held by this job.

    A no-op outside a ``tit.jobs`` job (no ``$TIT_JOB_ID``): a bare
    ``simnibs_python -m tit.<module> cfg.json`` registers nothing, as a notebook call does not.
    The project is the active path manager's.
    """
    from tit.jobs.runner import ENV_JOB_ID  # local import: avoid a module-load cycle
    from tit.paths import get_path_manager

    job_id = os.environ.get(ENV_JOB_ID)
    if not job_id:
        return contextlib.nullcontext()
    requests = keys_for(kind, subject_ids, config)
    return hold(get_path_manager().project_dir, job_id, requests)


def _write_against_write(
    requests: list[LockRequest], blocking: list[dict[str, Any]]
) -> bool:
    """True when an exclusive request collides with an exclusive holder of the same resource."""
    wanted = {r.resource for r in requests if r.mode == "write"}
    return any(
        holder.get("mode", "write") == "write" and holder.get("resource") in wanted
        for holder in blocking
    )


def _owned_by_another_live_job(project_dir: str, path: str, job_id: str) -> bool:
    """True when *path* already holds a descriptor of a different job whose process is alive."""
    # An unsafe descriptor is not a missing/dead owner that the caller may overwrite.
    descriptor = _storage_path(project_dir, os.path.join(path, DESCRIPTOR_FILE))
    try:
        with open(descriptor, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return False
    if data.get("job_id") in (None, job_id):
        return False
    pid, create_time = data.get("pid"), data.get("create_time")
    if pid is None or create_time is None:
        return True
    return _is_alive(int(pid), float(create_time))


# ---------------------------------------------------------------------------------------------
# keys_for(): the lock table.
# ---------------------------------------------------------------------------------------------

#: ``PreprocessConfig`` step-flag name -> lock stage name (``tit/pre/config.py``, ``tit.jobs.plans``
#: forces every flag but one False per stage job, so at most one of these is true per "pre" job).
_PRE_STAGE_FLAGS: tuple[tuple[str, str], ...] = (
    ("convert_dicom", "dicom"),
    ("create_m2m", "charm"),
    ("run_fastsurfer", "fastsurfer"),
    ("run_freesurfer", "freesurfer"),
    ("run_tissue_analysis", "tissue"),
    ("run_qsiprep", "qsiprep"),
    ("run_qsirecon", "qsirecon"),
    ("extract_dti", "dti"),
)

# FastSurfer writes derivatives/fastsurfer/, not m2m -- "fastsurfer" is deliberately absent here
# (write access to m2m is charm/subject_atlas/DTI-extraction/leadfield-gen), so G2a and G2b
# hold different lock domains and run in parallel.
_WRITES_M2M = {"charm", "dti", "leadfield"}


def _pre_requests(sid: str, config: dict[str, Any]) -> list[LockRequest]:
    stage = config.get("stage")
    if isinstance(stage, str) and stage:
        stages = [stage]
    else:
        stages = [
            stage_name
            for flag_key, stage_name in _PRE_STAGE_FLAGS
            if config.get(flag_key)
        ]
        stages = list(dict.fromkeys(stages))  # de-dupe, keep order
        if not stages:
            stages = ["pre"]  # unknown shape: one coarse lock rather than none

    requests = [LockRequest(f"subject:{sid}:stage:{s}") for s in stages]
    if any(s in _WRITES_M2M for s in stages):
        requests.append(LockRequest(f"subject:{sid}:m2m", mode="write"))
    if "dicom" in stages or "qsiprep" in stages:
        requests.append(LockRequest(f"subject:{sid}:bids", mode="write"))
    return requests


def keys_for(
    kind: str, subject_ids: list[str], config: dict[str, Any] | None = None
) -> list[LockRequest]:
    """Lock requests one job of *kind* needs, given its (still-serialized) *config*.

    Best-effort against configs whose exact dataclass shape is owned by another lane (marked
    below): falls back to a coarse subject-scoped lock rather than requesting nothing, so two
    jobs of an unrecognised shape still serialize instead of silently racing.
    """
    config = config or {}
    subject_ids = subject_ids or (
        [config["subject_id"]] if config.get("subject_id") else []
    )
    requests: list[LockRequest] = []

    for sid in subject_ids:
        if kind == "pre":
            requests.extend(_pre_requests(sid, config))
        elif kind == "sim":
            requests.append(LockRequest(f"subject:{sid}:m2m", mode="read"))
            requests.append(LockRequest(f"subject:{sid}:m2m:t1mni"))
            for montage in config.get("montages", []) or []:
                name = montage.get("name") if isinstance(montage, dict) else None
                if name:
                    requests.append(LockRequest(f"subject:{sid}:sim:{name}"))
        elif kind in ("flex", "flex_adaptive", "flex_multi_threshold"):
            requests.append(LockRequest(f"subject:{sid}:m2m", mode="read"))
        elif kind in ("ex", "mex"):
            run_name = config.get("run_name") or "default"
            requests.append(LockRequest(f"subject:{sid}:{kind}:{run_name}"))
            requests.append(LockRequest(f"subject:{sid}:leadfields", mode="read"))
            requests.append(LockRequest(f"subject:{sid}:m2m", mode="read"))
            requests.append(LockRequest(f"subject:{sid}:rois", mode="read"))
        elif kind == "leadfield":
            requests.append(LockRequest(f"subject:{sid}:leadfields", mode="write"))
            requests.append(LockRequest(f"subject:{sid}:m2m", mode="write"))
        elif kind == "analyzer":
            output_dir = (
                config.get("output_dir")
                or config.get("analysis_output_dir")
                or "default"
            )
            requests.append(LockRequest(f"subject:{sid}:analysis:{output_dir}"))
            if config.get("analysis_type") == "network":
                # It runs the assess stage, which reads the tractogram and its network.
                requests.append(LockRequest(f"subject:{sid}:tract", mode="read"))
            requests.append(LockRequest(f"subject:{sid}:m2m", mode="read"))
            # On-demand fields and NIfTIs are persisted into the simulation it analyses.
            if config.get("simulation"):
                requests.append(
                    LockRequest(f"subject:{sid}:sim:{config['simulation']}")
                )
        elif kind == "source":
            requests.append(LockRequest(f"subject:{sid}:forward"))
            requests.append(LockRequest(f"subject:{sid}:m2m", mode="read"))
        elif kind == "tract":
            requests.extend(_tract_requests(sid, config))

    if kind == "source":
        # An fsavg_map pair writes <sim>/fsaverage/ inside that simulation.
        for pair in config.get("pairs") or []:
            if (
                isinstance(pair, dict)
                and pair.get("subject_id")
                and pair.get("simulation")
            ):
                requests.append(
                    LockRequest(
                        f"subject:{pair['subject_id']}:sim:{pair['simulation']}"
                    )
                )

    if kind == "stats":
        # GroupComparisonConfig / CorrelationConfig (tit/stats/config.py) -- neither carries an
        # "analysis_type"/"output_dir"/"name" field. The config's own "_type" says which it is
        # (what the app and serialize_config write); a top-level "mode" key is the older
        # spelling and wins when present, as in tit/stats/__main__.py. The human-chosen run
        # name is "analysis_name" on both dataclasses.
        analysis_type = config.get("mode") or (
            "correlation"
            if config.get("_type") == "CorrelationConfig"
            else "group_comparison"
        )
        name = config.get("analysis_name") or "default"
        requests.append(LockRequest(f"project:stats:{analysis_type}/{name}"))
        requests.extend(_simulation_reads(config))
    elif kind == "nifti_average":
        # NiftiAverageConfig (tit/stats/nifti_average_config.py): the runner writes
        # derivatives/ti-toolbox/nifti_average/<output_name>/.
        name = config.get("output_name") or "default"
        requests.append(LockRequest(f"project:nifti_average:{name}"))
        requests.extend(_simulation_reads(config))

    return requests


def _tract_requests(sid: str, config: dict[str, Any]) -> list[LockRequest]:
    """track/network replace the tractogram and target writes beside it; assess only reads it."""
    stages = config.get("stages") or ("track", "network", "assess")
    writes = any(s in stages for s in ("track", "network", "target"))
    requests = [
        LockRequest(f"subject:{sid}:tract", mode="write" if writes else "read"),
        LockRequest(f"subject:{sid}:m2m", mode="read"),
    ]
    if "assess" in stages:
        assess = config.get("assess")
        for sim in (
            (assess.get("simulations") or []) if isinstance(assess, dict) else []
        ):
            requests.append(LockRequest(f"subject:{sid}:sim:{sim}"))
    target = config.get("target")
    if "target" in stages and isinstance(target, dict) and target.get("leadfield_hdf"):
        requests.append(LockRequest(f"subject:{sid}:leadfields", mode="read"))
        if target.get("ex_run"):
            requests.append(
                LockRequest(f"subject:{sid}:ex:{target['ex_run']}", mode="read")
            )
    return requests


def _simulation_reads(config: dict[str, Any]) -> list[LockRequest]:
    """Read locks on every simulation a group tool's config rows name.

    A simulation run write-locks ``subject:<sid>:sim:<montage>`` (above), so a group job
    reading that simulation's NIfTIs waits for a re-run of it instead of averaging or
    testing half-written files. Rows come from the config itself (``subjects`` of
    ``GroupComparisonConfig``/``CorrelationConfig``/``NiftiAverageConfig``), the one place
    that pairs each subject with its simulation.
    """
    keys: dict[str, None] = {}
    for row in config.get("subjects") or []:
        if not isinstance(row, dict):
            continue
        sid, sim = row.get("subject_id"), row.get("simulation_name")
        if sid and sim:
            keys[f"subject:{sid}:sim:{sim}"] = None
    return [LockRequest(resource, mode="read") for resource in keys]
