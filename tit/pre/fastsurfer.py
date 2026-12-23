#!/usr/bin/env simnibs_python
"""
FastSurfer ``--seg_only`` deep segmentation.

Replaces the FreeSurfer ``recon-all`` stage as the source of a voxel-space
cortical+subcortical parcellation (``aparc.DKTatlas+aseg``). FastSurfer is
Apache-2.0, PyTorch-only, needs no FreeSurfer binaries and no MATLAB runtime,
and its label ids are byte-identical to FreeSurfer's colour table -- so every
existing reader (``VoxelAtlasManager``, ``roi_spec``, the analyzer) works on
its output unchanged.

Public API
----------
fastsurfer_available
    Capability probe: is a runnable FastSurfer checkout present?
fastsurfer_home
    Resolved ``FASTSURFER_HOME`` (env, else ``/opt/fastsurfer``).
run_fastsurfer
    Run ``run_fastsurfer.sh --seg_only`` for one subject.

Notes
-----
Measured on this project's own spike (``docs/dev/DECISIONS.md § 2026-09-03 (One Docker image and a real development loop)``,
sub-ernie, Apple M2, 8 threads, CPU only): ~5 min for the segmentation
itself, 4.84 GiB peak RSS, mean Dice 0.922 (14 subcortical) / 0.914
(20 cortical DKT) against real ``recon-all`` output on the same subject.
``--no_cc`` is mandatory: without it FastSurfer downloads 81 MB of
corpus-callosum checkpoints the toolbox has no use for, and the CC module
crashed in that spike *after* the segmentation was already written.

See Also
--------
tit.pre.charm : SimNIBS charm head-mesh generation (runs in parallel).
tit.pre.structural.run_pipeline : Full preprocessing pipeline.
tit.atlas.segstats : The LUT/label-listing code reused for the sidecar.
"""

from __future__ import annotations

import gzip
import json
import os
import re
import subprocess
import shutil
import tempfile
import zlib
from pathlib import Path

from tit.paths import get_path_manager

from .utils import CommandRunner, PreprocessError, _find_anat_files
from .native_fastsurfer import run_native_fastsurfer
from .qsi.utils import read_nifti_zooms

#: Environment variable naming the FastSurfer checkout.
ENV_FASTSURFER_HOME = "FASTSURFER_HOME"

#: Where the ``idossha/ti-toolbox`` image puts FastSurfer (plan D1).
DEFAULT_FASTSURFER_HOME = "/opt/fastsurfer"

#: Environment override for the interpreter handed to ``--py``.
ENV_FASTSURFER_PYTHON = "TIT_FASTSURFER_PYTHON"

#: FastSurfer's ``--py`` selects the interpreter that imports torch. In the
#: image that is the SimNIBS environment itself (torch is already a charm
#: dependency), so there is no second venv to point at.
DEFAULT_FASTSURFER_PYTHON = "simnibs_python"

ENV_FASTSURFER_DEVICE = "TIT_FASTSURFER_DEVICE"

RUN_SCRIPT = "run_fastsurfer.sh"

#: The one output the toolbox consumes, in FastSurfer's own naming.
SEG_FILENAME = "aparc.DKTatlas+aseg.deep.mgz"

#: NIfTI copy written next to it, for readers that cannot open ``.mgz``.
SEG_NIFTI_FILENAME = "aparc.DKTatlas+aseg.deep.nii.gz"

#: ``mri_segstats --sum``-shaped label sidecar both files share
#: (:meth:`tit.atlas.voxel.VoxelAtlasManager.list_regions` derives exactly
#: this name from either atlas filename).
SEG_LABELS_FILENAME = "aparc.DKTatlas+aseg.deep_labels.txt"

#: Finest grid FastSurfer supports; below it is experimental and needs far more memory.
MIN_VOXEL_MM = 0.7

#: Voxel sizes in a NIfTI-1 header are float32: 0.7 reads back as 0.69999999.
_VOXEL_TOLERANCE_MM = 1e-3


def conform_voxel_size(t1_path: Path) -> float | None:
    """The ``--vox_size`` to pass for *t1_path*, or ``None`` to leave FastSurfer's default.

    The default (``min``) conforms to the smallest voxel side, so a 0.8 x 0.5 x 0.5 mm scan
    becomes a 512^3 volume that runs out of memory.
    """
    zooms = read_nifti_zooms(Path(t1_path))
    if zooms and min(zooms) < MIN_VOXEL_MM - _VOXEL_TOLERANCE_MM:
        return MIN_VOXEL_MM
    return None


def memory_gb(
    project_dir: str, subject_ids: list[str], bids_filters: dict | None = None
) -> int:
    """System memory FastSurfer asks for: 16 GB on a grid finer than 0.8 mm, else 8.

    Upstream's own table (README, "System requirements"). A T1w that is not there yet
    (DICOM conversion still to run) or cannot be chosen counts as 8.
    """
    from tit.bids import BidsInputError, select_anat

    for subject_id in subject_ids:
        try:
            t1 = select_anat(project_dir, subject_id, "T1w", bids_filters)
        except BidsInputError:
            continue
        zooms = read_nifti_zooms(t1) if t1 else None
        if zooms and min(zooms) < 0.8 - _VOXEL_TOLERANCE_MM:
            return 16
    return 8


def segmentation_complete(seg_path: Path) -> bool:
    """Whether *seg_path* was written to its end (a killed run can leave a truncated one)."""
    if not seg_path.is_file():
        return False
    if (seg_path.parent / SEG_LABELS_FILENAME).is_file():
        return True  # written last, from the whole segmentation
    try:
        with gzip.open(seg_path, "rb") as stream:
            if not stream.read(1):
                return False
            while stream.read(1 << 20):
                pass
    except (EOFError, zlib.error, gzip.BadGzipFile):
        return False
    return True


def _finish(mri_dir: Path, output: list[str], *, logger) -> None:
    """Write the derived files, or remove a truncated segmentation and say what happened.

    ``run_fastsurfer.sh`` loses the exit code of the process it starts, so exit 0 does not
    mean the segmentation was written; *output* is the end of its log.
    """
    seg_path = mri_dir / SEG_FILENAME
    if segmentation_complete(seg_path):
        write_derived_outputs(mri_dir, logger=logger)
        return
    seg_path.unlink(missing_ok=True)
    raise PreprocessError(
        f"FastSurfer stopped before it finished writing {seg_path}."
        + (_out_of_memory(output) or " The log above shows where.")
    )


def _out_of_memory(output: list[str]) -> str:
    """What to do when *output* (the end of the log) shows the process was killed, else ``""``."""
    if not any(re.search(r"\bKilled\b", line) for line in output):
        return ""
    return (
        " The system killed it, which means it ran out of memory. Give Docker more memory, "
        "or run it while no other job is running, then rerun with replace existing outputs."
    )


def fastsurfer_home() -> Path:
    """Return the resolved FastSurfer checkout directory.

    ``$FASTSURFER_HOME`` when set and non-empty, else
    :data:`DEFAULT_FASTSURFER_HOME`. The directory is not required to exist
    -- use :func:`fastsurfer_available` for that.
    """
    return Path(os.environ.get(ENV_FASTSURFER_HOME) or DEFAULT_FASTSURFER_HOME)


def fastsurfer_script() -> Path | None:
    """Return the path to ``run_fastsurfer.sh``, or ``None`` if absent."""
    script = fastsurfer_home() / RUN_SCRIPT
    return script if script.is_file() else None


def fastsurfer_available() -> bool:
    """Return ``True`` when a runnable FastSurfer checkout is present.

    Capability-probe shape (same contract as the server's other capability
    probes): filesystem-only, no subprocess, safe to call on any platform.
    """
    return fastsurfer_script() is not None


def check_installed(project_dir: str) -> None:
    """Raise unless :func:`run_fastsurfer` has something to run.

    The FastSurfer checkout, or a connected native (Apple GPU) host. A replace calls
    this before deleting the segmentation it would rerun.
    """
    if fastsurfer_available():
        return
    import logging

    from .native_fastsurfer import _session

    root = Path(project_dir).resolve()
    mailbox = root / "code/ti-toolbox/native-fastsurfer"
    if _session(root, mailbox, logger=logging.getLogger(__name__)) is None:
        raise _missing_fastsurfer_error()


def fastsurfer_python() -> str:
    """Return the interpreter passed to FastSurfer's ``--py`` flag."""
    return os.environ.get(ENV_FASTSURFER_PYTHON) or DEFAULT_FASTSURFER_PYTHON


def resolve_threads(threads: int | None = None) -> int:
    """Resolve explicit, environment, or user-wide automatic thread settings."""
    from tit.surfer_settings import effective_threads

    return effective_threads("fastsurfer", threads)


def resolve_device() -> str:
    """Use FastSurfer's runtime hardware detection unless explicitly overridden."""
    device = (os.environ.get(ENV_FASTSURFER_DEVICE) or "auto").strip().lower()
    if not re.fullmatch(r"auto|cpu|mps|cuda(?::[0-9]+)?", device):
        raise PreprocessError(
            f"{ENV_FASTSURFER_DEVICE} must be auto, cpu, mps, or cuda[:index]."
        )
    return device


def inference_environment() -> dict[str, str]:
    """Enable upstream's required MPS fallback without changing the server env."""
    env = os.environ.copy()
    env.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
    return env


# Run with FastSurfer's interpreter, not the server's potentially different torch.
_DEVICE_PROBE = """
import json, sys, torch
requested = sys.argv[1]
candidates = ["cuda", "mps"] if requested == "auto" else [requested]
failures = []
for device in candidates:
    try:
        if device.startswith("cuda"):
            if not torch.cuda.is_available():
                raise RuntimeError("CUDA is not accessible (check host NVIDIA driver and Docker GPU access)")
        elif not (hasattr(torch.backends, "mps") and torch.backends.mps.is_available()):
            raise RuntimeError("Metal is not accessible in this runtime")
        # Availability alone can pass with incompatible drivers or GPU kernels.
        x = torch.ones((1, 1, 8, 8), device=device)
        kernel = torch.ones((1, 1, 3, 3), device=device)
        value = torch.nn.functional.conv2d(x, kernel).sum().item()
        if value != 324:
            raise RuntimeError("GPU computation returned an unexpected result")
        print(json.dumps({"device": device, "reason": "GPU computation probe passed"}))
        break
    except Exception as error:
        failures.append(device + ": " + str(error))
else:
    print(json.dumps({"device": "cpu", "reason": "; ".join(failures)}))
"""


def _probe_device(device: str, env: dict[str, str]) -> tuple[str, str]:
    """Select an executable accelerator, reporting why CPU is necessary."""
    if device == "cpu":
        return "cpu", "CPU explicitly requested"
    try:
        result = subprocess.run(
            [fastsurfer_python(), "-c", _DEVICE_PROBE, device],
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise PreprocessError(
            f"Cannot check FastSurfer device using {fastsurfer_python()}. "
            f"Check {ENV_FASTSURFER_PYTHON}."
        ) from exc
    try:
        if result.returncode:
            raise ValueError(result.stderr[-2000:])
        selection = json.loads(result.stdout.strip().splitlines()[-1])
        selected, reason = selection["device"], selection["reason"]
        if not isinstance(reason, str) or not isinstance(selected, str):
            raise ValueError("invalid device probe response")
        if not re.fullmatch(r"cpu|mps|cuda(?::[0-9]+)?", selected):
            raise ValueError("invalid selected device")
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise PreprocessError(
            f"FastSurfer GPU probe failed in {fastsurfer_python()}: {exc}"
        ) from exc
    if device != "auto" and selected != device:
        raise PreprocessError(
            f"FastSurfer device {device} is unavailable: {reason}. "
            "Check the host GPU driver, Docker GPU permissions, and PyTorch compatibility. "
            "Apple Metal requires native macOS execution."
        )
    return selected, reason


def _missing_fastsurfer_error() -> PreprocessError:
    return PreprocessError(
        f"FastSurfer is not installed: no {RUN_SCRIPT} under "
        f"{fastsurfer_home()}. Set {ENV_FASTSURFER_HOME} to a FastSurfer "
        "checkout, or use an image that ships one "
        f"(the TI-Toolbox image installs it at {DEFAULT_FASTSURFER_HOME})."
    )


def _write_nifti_copy(mgz_path: Path, nifti_path: Path, *, logger) -> None:
    """Write a ``.nii.gz`` copy of *mgz_path*, preserving integer labels.

    Goes through an uncompressed temporary file and stdlib ``gzip``:
    nibabel's own gzip writer is unreliable on Docker bind mounts (the same
    workaround :func:`tit.pre.qsi.dti_extractor._save_nifti_gz` uses).
    """
    import nibabel as nib
    import numpy as np

    img = nib.load(str(mgz_path))
    data = np.asanyarray(img.dataobj)
    # Label volumes must stay integral: MGH stores DKT+aseg ids as int32 or
    # uint8; float output here would break every `np.unique`-based reader.
    if not np.issubdtype(data.dtype, np.integer):
        data = np.rint(data).astype(np.int32)
    out = nib.Nifti1Image(data, img.affine)
    out.set_data_dtype(data.dtype)

    nifti_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_nii = Path(tmpdir) / "seg.nii"
        tmp_gz = Path(tmpdir) / "seg.nii.gz"
        nib.save(out, str(tmp_nii))
        with open(tmp_nii, "rb") as f_in, gzip.open(str(tmp_gz), "wb") as f_out:
            shutil.copyfileobj(f_in, f_out)
        shutil.copy2(str(tmp_gz), str(nifti_path))
    logger.info(f"Wrote NIfTI copy: {nifti_path}")


def _write_labels_sidecar(atlas_path: Path, labels_path: Path, *, logger) -> None:
    """Write the ``*_labels.txt`` sidecar the atlas readers cache-read.

    Reuses :mod:`tit.atlas.segstats` -- the FreeSurfer-free replacement for
    ``mri_segstats``, validated voxel-for-voxel against the real binary.
    """
    from tit.atlas.segstats import (
        compute_segstats,
        resolve_lut_for_atlas,
        write_segstats_sum,
    )

    lut = resolve_lut_for_atlas(str(atlas_path))
    stats = compute_segstats(str(atlas_path), lut)
    write_segstats_sum(stats, str(labels_path))
    logger.info(f"Wrote {len(stats)} labels: {labels_path}")


def write_derived_outputs(mri_dir: Path, *, logger) -> None:
    """Write the NIfTI copy and label sidecar next to FastSurfer's ``.mgz``.

    Split out of :func:`run_fastsurfer` so a project whose segmentation was
    produced by an earlier run (or by hand) can be brought up to the layout
    the atlas readers expect without re-running the network.

    Raises
    ------
    PreprocessError
        If *mri_dir* holds no :data:`SEG_FILENAME`.
    """
    seg_path = mri_dir / SEG_FILENAME
    if not seg_path.is_file():
        raise PreprocessError(f"FastSurfer segmentation not found at {seg_path}.")

    nifti_path = mri_dir / SEG_NIFTI_FILENAME
    if not nifti_path.is_file():
        _write_nifti_copy(seg_path, nifti_path, logger=logger)

    # Counted from the integer copy: a float segmentation (written by hand) holding
    # 16.9999 is label 17 there, where the .mgz's truncating reader would say 16.
    labels_path = mri_dir / SEG_LABELS_FILENAME
    if not labels_path.is_file():
        _write_labels_sidecar(nifti_path, labels_path, logger=logger)


def run_fastsurfer(
    project_dir: str,
    subject_id: str,
    *,
    logger,
    runner: CommandRunner | None = None,
    threads: int | None = None,
    bids_filters: dict | None = None,
) -> None:
    """Run FastSurfer ``--seg_only`` for one subject.

    Writes ``derivatives/fastsurfer/sub-<id>/mri/aparc.DKTatlas+aseg.deep.mgz``
    plus a ``.nii.gz`` copy and a ``*_labels.txt`` sidecar, then returns.
    Idempotent: an existing segmentation is left alone (only the derived
    NIfTI/labels are backfilled if missing).

    The input is the **raw BIDS T1w**, the same image ``recon-all`` was
    given (segmented at 0.7 mm when its voxels are finer). Two reasons,
    both load-bearing: it keeps this stage independent
    of ``charm`` so the two can run in parallel after DICOM import (the DAG
    in :mod:`tit.jobs.plans` relies on that), and it is the image the
    spike's Dice numbers were measured on -- ``m2m_<id>/T1.nii.gz`` is
    charm's own bias-corrected, re-conformed volume, a different input with
    unmeasured effect on the network's output.

    Parameters
    ----------
    project_dir : str
        BIDS project root.
    subject_id : str
        Subject identifier without the ``sub-`` prefix.
    logger : logging.Logger
        Logger used for progress and streamed command output.
    runner : CommandRunner or None, optional
        Subprocess runner used to stream output and honour cancellation.
    threads : int or None, optional
        Thread count for the inference. Defaults to
        ``$TIT_FASTSURFER_THREADS``, else the user-wide preference (automatic: the global CPU limit).
    bids_filters : dict or None, optional
        Which T1w to use when the subject has several (:mod:`tit.bids`).

    Raises
    ------
    PreprocessError
        If FastSurfer is not installed, no T1w is found, ``run_fastsurfer.sh``
        exits non-zero, or the segmentation is missing or truncated afterwards.

    See Also
    --------
    fastsurfer_available : Probe before offering this step in a UI.
    tit.pre.charm.run_charm : The other post-import stage (G2a).
    """
    from tit.telemetry import track_operation
    from tit import constants as _const

    with track_operation(_const.TELEMETRY_OP_PRE_FASTSURFER):
        pm = get_path_manager(project_dir)

        subject_dir = Path(pm.fastsurfer_subject(subject_id))
        mri_dir = Path(pm.fastsurfer_mri(subject_id))
        seg_path = mri_dir / SEG_FILENAME

        if segmentation_complete(seg_path):
            logger.info(
                f"FastSurfer segmentation already exists at {seg_path}; skipping."
            )
            write_derived_outputs(mri_dir, logger=logger)
            return

        t1_file, _t2_file = _find_anat_files(subject_id, bids_filters)
        if not t1_file:
            bids_anat_dir = Path(pm.bids_anat(subject_id))
            raise PreprocessError(f"No T1 file found in {bids_anat_dir}")

        subjects_root = subject_dir.parent
        subjects_root.mkdir(parents=True, exist_ok=True)

        n_threads = resolve_threads(threads)
        vox_size = conform_voxel_size(t1_file)
        if vox_size is not None:
            logger.info(
                f"The T1w has voxels finer than {vox_size:g} mm, the finest FastSurfer "
                f"supports, so it is segmented at {vox_size:g} mm."
            )
        if runner is None:
            runner = CommandRunner()
        requested_device = resolve_device()
        env = inference_environment()
        device, reason = (
            ("cpu", "Native Metal explicitly requested")
            if requested_device == "mps"
            else _probe_device(requested_device, env)
        )
        if (
            requested_device in ("auto", "mps")
            and device == "cpu"
            and run_native_fastsurfer(
                project_dir,
                subject_id,
                t1_file,
                threads=n_threads,
                vox_size=vox_size,
                logger=logger,
                stop_event=runner.stop_event,
            )
        ):
            _finish(mri_dir, [], logger=logger)
            return

        if requested_device == "mps":
            device, reason = _probe_device("mps", env)
        script = fastsurfer_script()
        if script is None:
            raise _missing_fastsurfer_error()
        if device == "cpu" and requested_device == "auto":
            logger.warning(
                "FastSurfer will use CPU because no accessible GPU passed its computation "
                "probe: %s. On Apple Silicon, enable Apple GPU in the desktop app "
                "to use the project-scoped native runtime.",
                reason,
            )
        else:
            logger.info("FastSurfer selected %s: %s", device, reason)
        cmd = [
            str(script),
            "--seg_only",
            # The image runs FastSurfer as root (the container's only user) and
            # run_fastsurfer.sh 2.x refuses that outright ("pass --allow_root")
            # -- the pre_fastsurfer smoke row failed on exactly this line.
            "--allow_root",
            "--no_cereb",
            "--no_hypothal",
            # Mandatory: see the module docstring's spike note.
            "--no_cc",
            "--sid",
            f"sub-{subject_id}",
            "--sd",
            str(subjects_root),
            "--t1",
            str(t1_file),
            "--device",
            device,
            # CPU aggregation avoids large prediction buffers exhausting GPU memory.
            "--viewagg_device",
            "cpu",
            "--batch",
            "1",
            "--threads",
            str(n_threads),
            "--py",
            fastsurfer_python(),
        ]
        if vox_size is not None:
            cmd += ["--vox_size", f"{vox_size:g}"]

        logger.info(
            f"Running FastSurfer seg_only for subject {subject_id} "
            f"({n_threads} threads, device={device})"
        )
        exit_code = runner.run(cmd, logger=logger, env=env)

        if exit_code != 0:
            raise PreprocessError(
                f"FastSurfer failed for subject {subject_id} (exit {exit_code})."
                + _out_of_memory(runner.last_output_lines)
            )

        _finish(mri_dir, runner.last_output_lines, logger=logger)
