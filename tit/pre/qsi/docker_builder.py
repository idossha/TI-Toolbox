#!/usr/bin/env simnibs_python
# -*- coding: utf-8 -*-

"""
Docker command builder for QSI containers.

This module constructs Docker run commands for QSIPrep and QSIRecon,
handling volume mounts, resource allocation, and pipeline arguments.
"""

import json
import os
import re
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path

from tit import constants as const

# Mirrors tit.jobs.runner.ENV_JOB_ID. Not imported directly: tit.jobs already imports
# tit.pre.config (tit/jobs/plans.py), so tit.pre importing back from tit.jobs would cycle the
# two packages at import time -- tit.pre stays the lower layer, tit.jobs the orchestration
# layer that spawns it, matching every other module boundary in this repo (N0.6 spike).
_JOB_ID_ENV_VAR = "TIT_JOB_ID"

# Custom pipeline YAMLs shipped in resources/qsirecon_pipelines/.
# These work around upstream QSIRecon bugs or missing features.
_CUSTOM_PIPELINE_MAP = {
    # dsi_studio_gqi scalars only: no connectivity node (avoids the plot_reports
    # bug and the mandatory --atlases requirement in QSIRecon >= 1.2.0) and no
    # 5M-streamline tractography nobody here reads.
    "dsi_studio_gqi": "dsi_studio_gqi_scalar.yaml",
}

# GPU eddy on a QSIPrep image older than 26.1 (26.1 and later take --gpu eddy).
# eddy_params_gpu.json is the image's default eddy_params.json with use_cuda on, nothing
# else. QSIPrep 26.0.0 then calls eddy_cuda10.2, but its image ships only eddy_cuda11.0
# (PennLINC/qsiprep#1067), so a shim of that name goes on the container's PATH. Written
# from here rather than copied from a file: a checkout with CRLF line endings would
# break the shebang.
_EDDY_GPU_CONFIG_FILE = "eddy_params_gpu.json"
_EDDY_GPU_CONFIG_CONTAINER_PATH = "/tmp/eddy_params_gpu.json"
_EDDY_CUDA_SHIM = b'#!/bin/sh\nexec eddy_cuda11.0 "$@"\n'
_EDDY_CUDA_SHIM_CONTAINER_PATH = "/usr/local/bin/eddy_cuda10.2"

#: The template QSIPrep before 26.2 normalized to by default, and QSIRecon's atlases use.
_MNI_SPACE = "MNI152NLin2009cAsym"

#: The scratch directories under ``derivatives/`` the QSIPrep and QSIRecon containers
#: get as ``-w``. Rebuildable: ``tit.storage`` counts them as cache, not "Other".
QSIPREP_WORK_DIR = ".qsiprep_work"
QSIRECON_WORK_DIR = ".qsirecon_work"

from .config import QSIPrepConfig, QSIReconConfig
from tit.host_path import bind_mount, flavour, get_host_project_dir
from .utils import (
    get_inherited_dood_resources,
    format_memory_limit,
)


class DockerBuildError(Exception):
    """Raised when Docker command construction fails."""


def qsiprep_has_26_1_cli(image_tag: str) -> bool:
    """Whether a QSIPrep image takes the command line 26.1 reorganized.

    A tag set by hand or saved in preferences may be older, and a cohort started on
    it should finish on it, so an older tag keeps the flags it understands. A tag that
    names no version (``latest``, ``unstable``) is taken to be current.
    """
    return _qsiprep_at_least(image_tag, (26, 1))


def qsiprep_has_output_spaces(image_tag: str) -> bool:
    """Whether a QSIPrep image takes ``--output-spaces``, which 26.2 put in place of
    ``--output-resolution`` and ``--skip-anat-based-spatial-normalization``."""
    return _qsiprep_at_least(image_tag, (26, 2))


def _qsiprep_at_least(image_tag: str, minimum: tuple[int, int]) -> bool:
    version = re.match(r"(\d+)\.(\d+)", image_tag)
    return version is None or (int(version[1]), int(version[2])) >= minimum


def _acpc_space(resolution_mm: float) -> str:
    """``1.7`` -> ``acpc:res-1p7mm``: digits only, ``p`` for the point, as 26.2 reads sizes."""
    size = f"{resolution_mm:.6f}".rstrip("0").rstrip(".")
    return f"acpc:res-{size.replace('.', 'p')}mm"


@dataclass
class DockerPaths:
    """Container-side mount points for QSI containers.

    QSI containers expect BIDS data at ``/data`` and write outputs to
    ``/out``.

    Attributes
    ----------
    bids_dir : str
        Container path for BIDS input data.
    output_dir : str
        Container path for pipeline outputs.
    work_dir : str
        Container path for intermediate working files.
    license_file : str
        Container path for the FreeSurfer license.
    """

    bids_dir: str = "/data"
    output_dir: str = "/out"
    work_dir: str = "/work"
    license_file: str = "/opt/freesurfer/license.txt"


def resolve_fs_license_path() -> Path | None:
    """Return a readable FreeSurfer license file, or ``None``.

    Used by optional FreeSurfer reconstruction/subregions and by QSI workflows
    whose images require FreeSurfer. The core FastSurfer workflow needs none.

    Optional overrides resolve first: ``$FS_LICENSE``, the app's stored override,
    then :data:`tit.constants.FS_LICENSE_PATH`. Every installed toolbox includes
    its own license as the default; no user registration or configuration is
    required. Empty placeholders do not override it. Paths resolve on the server
    before being staged onto the shared project mount for sibling containers.
    """
    from tit.surfer_settings import BUNDLED_FS_LICENSE_PATH, freesurfer_license_path

    candidates = [
        os.environ.get("FS_LICENSE"),
        str(freesurfer_license_path()),
        const.FS_LICENSE_PATH,
        str(BUNDLED_FS_LICENSE_PATH),
    ]
    for candidate in candidates:
        if not candidate:
            continue
        path = Path(candidate)
        try:
            if path.is_file() and path.stat().st_size > 0:
                return path
        except OSError:
            continue
    return None


class DockerCommandBuilder:
    """Build Docker ``run`` commands for QSIPrep and QSIRecon containers.

    Handles volume mounts (host ↔ container), resource limits (CPU /
    memory), FreeSurfer license staging, and custom pipeline YAML
    staging for Docker-outside-of-Docker (DooD) execution.

    Parameters
    ----------
    project_dir : str
        Path to the BIDS project directory **inside the current
        container** (used to resolve relative paths).
    paths : DockerPaths or None, optional
        Container path configuration.  Uses ``DockerPaths()`` defaults
        when *None*.

    Attributes
    ----------
    project_dir : str
        Container-side BIDS project directory.
    paths : DockerPaths
        Resolved container path configuration.

    Raises
    ------
    DockerBuildError
        If Docker is not available or required paths cannot be resolved.

    See Also
    --------
    tit.pre.qsi.config : ``QSIPrepConfig`` and ``QSIReconConfig`` dataclasses.
    """

    def __init__(
        self,
        project_dir: str,
        paths: DockerPaths | None = None,
    ) -> None:
        self.project_dir = project_dir
        self.paths = paths or DockerPaths()

        self._host_project_dir = flavour(get_host_project_dir())
        self._host_license_path = self._stage_fs_license()

    def _label_args(self, kind: str) -> list[str]:
        """``--label`` argv fragments identifying this sibling container to
        ``tit/jobs/runner.py``'s ``stop_docker_siblings(job_id)`` (N0.6 spike -- previously no
        ``--label`` was ever emitted here, so a cancelled QSIPrep/QSIRecon job's sibling
        container was never found and never stopped: dead code, not merely untested).

        ``tit.job_id`` is read from the environment because the QSI Docker builder runs *inside*
        the "pre" job's own process (spawned by ``tit/jobs/runner.py``'s ``LocalPopenRunner``
        with ``runner_env(job_id=...)``, which already sets this exact env var) -- i.e. this is
        the same top-level job id ``JobManager.cancel()`` later passes to
        ``stop_docker_siblings``. Omitted (only ``tit.kind`` is set) when the env var isn't
        present, e.g. this builder invoked outside a job (a script, a test).
        """
        labels = ["--label", f"tit.kind={kind}"]
        job_id = os.environ.get(_JOB_ID_ENV_VAR)
        if job_id:
            labels.extend(["--label", f"tit.job_id={job_id}"])
        return labels

    def _stage_fs_license(self) -> str | None:
        """Copy the FreeSurfer license into the project dir for DooD siblings."""
        src = resolve_fs_license_path()
        if src is None:
            return None
        dest = Path(self.project_dir) / ".freesurfer_license.txt"
        shutil.copy2(src, dest)
        return str(self._host_project_dir / ".freesurfer_license.txt")

    def _stage_custom_pipeline(self, yaml_filename: str) -> tuple[str, str]:
        """Stage a custom pipeline YAML into the project root for DooD mounting."""
        src = (
            Path(__file__).resolve().parents[3]
            / "resources"
            / "qsirecon_pipelines"
            / yaml_filename
        )
        if not src.is_file():
            raise DockerBuildError(f"Custom pipeline YAML not found: {src}")

        # Stage to project root — always exists, always writable
        staged_name = ".qsirecon_spec.yaml"
        dest = Path(self.project_dir) / staged_name
        shutil.copy2(src, dest)

        host_spec = str(self._host_project_dir / staged_name)
        container_path = "/tmp/recon_spec.yaml"
        return container_path, host_spec

    def _stage_eddy_gpu_files(self) -> tuple[str, str]:
        """Stage the GPU eddy config and the CUDA name shim into the project root.

        Returns their host paths, for DooD mounting, as ``(config, shim)``.
        """
        src = (
            Path(__file__).resolve().parents[3]
            / "resources"
            / "qsiprep"
            / _EDDY_GPU_CONFIG_FILE
        )
        if not src.is_file():
            raise DockerBuildError(f"GPU eddy config not found: {src}")

        config_name = ".qsiprep_eddy_params_gpu.json"
        shutil.copy2(src, Path(self.project_dir) / config_name)

        shim_name = ".qsiprep_eddy_cuda_shim"
        shim = Path(self.project_dir) / shim_name
        shim.write_bytes(_EDDY_CUDA_SHIM)
        shim.chmod(0o755)

        return (
            str(self._host_project_dir / config_name),
            str(self._host_project_dir / shim_name),
        )

    def _stage_bids_filter(self, config: QSIPrepConfig) -> str:
        """Write the filter into the project root; return its path inside QSIPrep.

        The project is mounted at ``/data``, so the file needs no mount of its own and
        works whatever the host path is. pybids (QSIPrep's too) skips dotfiles.
        """
        name = f".qsiprep_bids_filter_sub-{config.subject_id}.json"
        (Path(self.project_dir) / name).write_text(
            json.dumps(config.bids_filter, indent=2) + "\n", encoding="utf-8"
        )
        return f"{self.paths.bids_dir}/{name}"

    def build_qsiprep_cmd(self, config: QSIPrepConfig) -> list[str]:
        """
        Build Docker command for QSIPrep.

        Parameters
        ----------
        config : QSIPrepConfig
            QSIPrep configuration.

        Returns
        -------
        list[str]
            Complete Docker command as a list of arguments.
        """
        image = f"{const.QSI_QSIPREP_IMAGE}:{config.image_tag}"
        cli_26_1 = qsiprep_has_26_1_cli(config.image_tag)
        # 26.1 needs no FreeSurfer license and refuses --fs-license-file.
        license_path = None if cli_26_1 else self._host_license_path
        inherited_cpus, inherited_mem_gb = get_inherited_dood_resources()
        effective_cpus = (
            config.resources.cpus
            if config.resources.cpus is not None
            else inherited_cpus
        )
        effective_mem_gb = (
            config.resources.memory_gb
            if config.resources.memory_gb is not None
            else inherited_mem_gb
        )
        # omp_threads defaults from the raw host CPU count; nthreads is
        # cgroup-aware, so clamp to avoid --omp-nthreads > --nthreads.
        effective_omp = min(config.resources.omp_threads, effective_cpus)

        # Build base docker run command
        cmd = [
            "docker",
            "run",
            "--rm",
            "--platform",
            "linux/amd64",
            "--name",
            f"qsiprep_{config.subject_id}_{uuid.uuid4().hex[:8]}",
            *self._label_args("qsiprep"),
        ]

        if config.use_gpu:
            cmd.extend(["--gpus", "all"])

        # Resource limits
        cmd.extend(
            [
                "--cpus",
                str(effective_cpus),
                "--memory",
                format_memory_limit(effective_mem_gb),
            ]
        )

        # Environment variables
        cmd.extend(["-e", f"OMP_NUM_THREADS={effective_omp}"])
        if license_path:
            cmd.extend(["-e", f"FS_LICENSE={self.paths.license_file}"])

        # Volume mounts - mount host project directory
        # BIDS data is at project root
        cmd.extend(
            bind_mount(self._host_project_dir, self.paths.bids_dir, readonly=True)
        )

        qsiprep_output = str(self._host_project_dir / "derivatives" / "qsiprep")
        cmd.extend(bind_mount(qsiprep_output, self.paths.output_dir))

        work_dir = str(self._host_project_dir / "derivatives" / QSIPREP_WORK_DIR)
        cmd.extend(bind_mount(work_dir, self.paths.work_dir))

        if license_path:
            cmd.extend(bind_mount(license_path, self.paths.license_file, readonly=True))

        if config.use_gpu and not cli_26_1:
            host_eddy_config, host_eddy_shim = self._stage_eddy_gpu_files()
            cmd.extend(
                bind_mount(
                    host_eddy_config, _EDDY_GPU_CONFIG_CONTAINER_PATH, readonly=True
                )
            )
            cmd.extend(
                bind_mount(
                    host_eddy_shim, _EDDY_CUDA_SHIM_CONTAINER_PATH, readonly=True
                )
            )

        cmd.append(image)

        # QSIPrep arguments
        cmd.extend(
            [
                self.paths.bids_dir,
                self.paths.output_dir,
                "participant",
            ]
        )

        cmd.extend(["--participant-label", config.subject_id])
        # SyN SDC places its fieldmap prior through the anat->MNI transform, so it
        # needs the normalization; otherwise only QSIRecon atlases do.
        normalize = config.mni_normalization or config.use_syn_sdc
        if qsiprep_has_output_spaces(config.image_tag):
            # A standard space is normalized to only when it is listed.
            cmd.extend(["--output-spaces", _acpc_space(config.output_resolution)])
            if normalize:
                cmd.append(_MNI_SPACE)
        else:
            cmd.extend(["--output-resolution", str(config.output_resolution)])
            if not normalize:
                cmd.append("--skip-anat-based-spatial-normalization")
        cmd.extend(["-w", self.paths.work_dir])
        cmd.extend(["--nthreads", str(effective_cpus)])
        cmd.extend(["--omp-nthreads", str(effective_omp)])
        cmd.extend(["--mem-mb", str(effective_mem_gb * 1024)])

        if license_path:
            cmd.extend(["--fs-license-file", self.paths.license_file])

        if config.skip_bids_validation:
            cmd.append("--skip-bids-validation")

        if config.bids_filter:
            cmd.extend(["--bids-filter-file", self._stage_bids_filter(config)])

        cmd.extend(["--denoise-method", config.denoise_method])
        cmd.extend(["--unringing-method", config.unringing_method])
        # Stated explicitly so an upstream default change cannot move our results.
        if cli_26_1:
            cmd.extend(["--hmc-method", "eddy", "--sdc-method", "topup"])
            if config.use_gpu:
                cmd.extend(["--gpu", "eddy"])
        else:
            cmd.extend(["--hmc-model", "eddy", "--pepolar-method", "TOPUP"])
            if config.use_gpu:
                cmd.extend(["--eddy-config", _EDDY_GPU_CONFIG_CONTAINER_PATH])
        cmd.extend(["--b0-threshold", f"{const.QSI_B0_THRESHOLD:g}"])
        if config.use_syn_sdc:
            if cli_26_1:
                cmd.extend(
                    [
                        "--sdc-fieldmapless-method",
                        "syn",
                        "--sdc-anat-reference",
                        "invt1w",
                    ]
                )
            else:
                cmd.extend(["--use-syn-sdc", "warn"])

        return cmd

    def build_qsirecon_cmd(self, config: QSIReconConfig, recon_spec: str) -> list[str]:
        """
        Build Docker command for QSIRecon with a specific recon spec.

        Parameters
        ----------
        config : QSIReconConfig
            QSIRecon configuration.
        recon_spec : str
            The reconstruction specification to use.

        Returns
        -------
        list[str]
            Complete Docker command as a list of arguments.
        """
        image = f"{const.QSI_QSIRECON_IMAGE}:{config.image_tag}"
        inherited_cpus, inherited_mem_gb = get_inherited_dood_resources()
        effective_cpus = (
            config.resources.cpus
            if config.resources.cpus is not None
            else inherited_cpus
        )
        effective_mem_gb = (
            config.resources.memory_gb
            if config.resources.memory_gb is not None
            else inherited_mem_gb
        )
        # omp_threads defaults from the raw host CPU count; nthreads is
        # cgroup-aware, so clamp to avoid --omp-nthreads > --nthreads.
        effective_omp = min(config.resources.omp_threads, effective_cpus)

        cmd = [
            "docker",
            "run",
            "--rm",
            "--platform",
            "linux/amd64",
            "--name",
            f"qsirecon_{config.subject_id}_{recon_spec.replace('-', '_')}_{uuid.uuid4().hex[:8]}",
            *self._label_args("qsirecon"),
        ]

        if config.use_gpu:
            cmd.extend(["--gpus", "all"])

        cmd.extend(
            [
                "--cpus",
                str(effective_cpus),
                "--memory",
                format_memory_limit(effective_mem_gb),
            ]
        )

        cmd.extend(["-e", f"OMP_NUM_THREADS={effective_omp}"])
        if self._host_license_path:
            cmd.extend(["-e", f"FS_LICENSE={self.paths.license_file}"])

        qsiprep_output = str(self._host_project_dir / "derivatives" / "qsiprep")
        cmd.extend(bind_mount(qsiprep_output, self.paths.bids_dir, readonly=True))

        qsirecon_output = str(self._host_project_dir / "derivatives" / "qsirecon")
        cmd.extend(bind_mount(qsirecon_output, self.paths.output_dir))

        work_dir = str(self._host_project_dir / "derivatives" / QSIRECON_WORK_DIR)
        cmd.extend(bind_mount(work_dir, self.paths.work_dir))

        if self._host_license_path:
            cmd.extend(
                bind_mount(
                    self._host_license_path, self.paths.license_file, readonly=True
                )
            )

        # Determine recon spec and stage custom YAML before appending image,
        # so we can add the file mount with the other mounts.
        container_spec = recon_spec
        if not config.atlases and recon_spec in _CUSTOM_PIPELINE_MAP:
            container_spec, host_yaml = self._stage_custom_pipeline(
                _CUSTOM_PIPELINE_MAP[recon_spec]
            )
            cmd.extend(bind_mount(host_yaml, container_spec, readonly=True))

        cmd.append(image)

        cmd.extend(
            [
                self.paths.bids_dir,
                self.paths.output_dir,
                "participant",
            ]
        )

        cmd.extend(["--participant-label", config.subject_id])
        cmd.extend(["--recon-spec", container_spec])
        cmd.extend(["--input-type", "qsiprep"])
        cmd.extend(["-w", self.paths.work_dir])
        cmd.extend(["--nthreads", str(effective_cpus)])
        cmd.extend(["--omp-nthreads", str(effective_omp)])
        cmd.extend(["--mem-mb", str(effective_mem_gb * 1024)])

        if self._host_license_path:
            cmd.extend(["--fs-license-file", self.paths.license_file])

        if config.atlases:
            cmd.append("--atlases")
            cmd.extend(config.atlases)

        if config.skip_odf_reports:
            cmd.append("--skip-odf-reports")

        return cmd
