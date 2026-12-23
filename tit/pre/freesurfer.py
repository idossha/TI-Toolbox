"""Optional FreeSurfer reconstruction in disposable, project-bound containers."""

from __future__ import annotations

import logging
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import uuid

from tit.telemetry import track_operation
from tit import constants as const
from tit.host_path import bind_mount, flavour, get_host_project_dir
from tit.paths import get_path_manager, validate_subject_id
from .qsi.docker_builder import resolve_fs_license_path
from .qsi.utils import format_memory_limit, get_inherited_dood_resources
from .utils import CommandRunner, PreprocessError, _find_anat_files

IMAGE = "idossha/ti-toolbox:freesurfer-20260910"
SUBREGIONS = frozenset({"thalamus", "hippo-amygdala"})
#: The worker gets 16 GiB. The server sees its machine's memory in whole GiB, rounded down,
#: and a Docker VM configured with 16 GB shows Linux ~2.5 % less (the kernel keeps the rest;
#: an 8 GB VM shows 7.8 GB): ~15.6 GiB, seen as 15. A 15 GB VM shows ~14.6, seen as 14.
_MIN_VISIBLE_MEMORY_GIB = 15


def validate_reconstruction(subject_id: str) -> None:
    """Require full recon-all outputs before running T1 subregion segmentation."""
    subject = Path(get_path_manager().freesurfer_subject(subject_id))
    required = (
        "scripts/recon-all.done",
        "mri/norm.mgz",
        "mri/aseg.mgz",
        "mri/wmparc.mgz",
    )
    missing = [name for name in required if not (subject / name).is_file()]
    if missing:
        raise PreprocessError(
            f"FreeSurfer subregions require a completed recon-all for sub-{subject_id}; "
            f"missing {', '.join(missing)}. FastSurfer segmentation alone is insufficient."
        )


def check_environment() -> tuple[str, Path]:
    """Raise unless a FreeSurfer worker can start here; return (host project, license).

    The host path of the project (the worker bind-mounts it), the bundled license and the
    worker's 16 GiB of container memory. :func:`run_freesurfer` calls this first, and a
    replace calls it before deleting the output it would rerun.
    """
    project = Path(get_path_manager().project_dir).resolve()
    # Outside Docker with no LOCAL_PROJECT_DIR the host *is* this machine.
    host_root = str(project)
    if os.environ.get(const.ENV_LOCAL_PROJECT_DIR) or Path("/.dockerenv").exists():
        try:
            host_root = get_host_project_dir()
        except ValueError as exc:
            raise PreprocessError(f"Cannot launch FreeSurfer: {exc}") from exc
    license_path = resolve_fs_license_path()
    if license_path is None:
        raise PreprocessError(
            "FreeSurfer cannot find the license supplied by TI-Toolbox. "
            "Repair or update the TI-Toolbox installation; no personal license is required."
        )
    if get_inherited_dood_resources()[1] < _MIN_VISIBLE_MEMORY_GIB:
        raise PreprocessError(
            "FreeSurfer requires at least 16 GiB of available container memory."
        )
    return host_root, license_path


def _remove_container(name: str, logger: logging.Logger) -> None:
    try:
        result = subprocess.run(
            ["docker", "rm", "-f", name],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        if result.returncode and "No such container" not in result.stderr:
            logger.warning(
                "Could not remove FreeSurfer worker %s: %s", name, result.stderr.strip()
            )
    except (OSError, subprocess.TimeoutExpired) as exc:
        logger.warning("Could not remove FreeSurfer worker %s: %s", name, exc)


@track_operation(const.TELEMETRY_OP_PRE_FREESURFER)
def run_freesurfer(
    subject_id: str,
    *,
    recon_all: bool = True,
    subregions: list[str] | None = None,
    threads: int | None = None,
    runner: CommandRunner,
    logger: logging.Logger,
    bids_filters: dict | None = None,
) -> None:
    """Run recon-all and/or subregions, retaining outputs but removing workers.

    Project data is bind-mounted; no Docker data volume is created. Job labels
    let cancellation also reap workers if the Python process is terminated.
    """
    subject_id = validate_subject_id(subject_id)
    targets = list(dict.fromkeys(subregions or []))
    if set(targets) - SUBREGIONS:
        raise PreprocessError(
            "FreeSurfer subregions must be thalamus or hippo-amygdala."
        )
    if not recon_all and not targets:
        raise PreprocessError("Select recon-all or at least one FreeSurfer subregion.")
    pm = get_path_manager()
    project = Path(pm.project_dir).resolve()
    host_root, license_path = check_environment()
    host_project = flavour(host_root)
    if not recon_all:
        validate_reconstruction(subject_id)
    subjects_dir = Path(pm.freesurfer())
    subject = Path(pm.freesurfer_subject(subject_id))
    commands = []
    if recon_all:
        args = ["recon-all", "-s", f"sub-{subject_id}", "-sd", str(subjects_dir)]
        # Resume existing reconstruction without importing T1 a second time.
        if not (subject / "mri/orig/001.mgz").is_file():
            t1, _ = _find_anat_files(subject_id, bids_filters)
            if not t1:
                raise PreprocessError(f"No T1 file found in {pm.bids_anat(subject_id)}")
            if not Path(t1).resolve().is_relative_to(project):
                raise PreprocessError(
                    "FreeSurfer T1 must be inside the project directory."
                )
            args.extend(["-i", str(t1)])
        commands.append(args)
    cpus, memory = get_inherited_dood_resources()
    # Match the scheduler's FreeSurfer reservation, not the whole server budget.
    from tit.surfer_settings import effective_threads

    cpus = min(cpus, effective_threads("freesurfer", threads))
    memory = 16
    if commands:
        commands[0].extend(["-all", "-parallel", "-openmp", str(cpus)])
    for target in targets:
        commands.append(
            [
                "segment_subregions",
                target,
                "--cross",
                f"sub-{subject_id}",
                "--sd",
                str(subjects_dir),
                "--threads",
                str(cpus),
            ]
        )
    subjects_dir.mkdir(parents=True, exist_ok=True)
    # A unique temporary bind avoids races between concurrent jobs' licenses.
    with tempfile.TemporaryDirectory(prefix=".freesurfer-", dir=project) as stage:
        staged_license = Path(stage) / "license.txt"
        shutil.copyfile(license_path, staged_license)
        staged_license.chmod(0o600)
        host_license = host_project / staged_license.relative_to(project)
        for index, command in enumerate(commands):
            if command[0] == "segment_subregions":
                validate_reconstruction(subject_id)
            name = f"tit-freesurfer-{uuid.uuid4().hex}"
            argv = [
                "docker",
                "run",
                "--rm",
                "--platform",
                "linux/amd64",
                "--name",
                name,
                "--label",
                "tit.kind=freesurfer",
                "--cpus",
                str(cpus),
                "--memory",
                format_memory_limit(memory),
            ]
            if job_id := os.environ.get("TIT_JOB_ID"):
                argv.extend(["--label", f"tit.job_id={job_id}"])
            argv.extend(
                [
                    "-e",
                    "FS_LICENSE=/run/license.txt",
                    "-e",
                    f"OMP_NUM_THREADS={cpus}",
                    *bind_mount(host_project, project),
                    *bind_mount(host_license, "/run/license.txt", readonly=True),
                    IMAGE,
                    *command,
                ]
            )
            logger.info("Running FreeSurfer %s for sub-%s", command[0], subject_id)
            try:
                code = runner.run(argv, logger=logger)
                if code != 0:
                    raise PreprocessError(
                        f"FreeSurfer {command[0]} failed for sub-{subject_id} (exit {code})."
                    )
            finally:
                _remove_container(name, logger)
            if index == 0 and recon_all:
                validate_reconstruction(subject_id)
