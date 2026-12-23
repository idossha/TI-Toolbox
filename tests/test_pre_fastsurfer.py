"""Unit tests for :mod:`tit.pre.fastsurfer`.

The runner is always mocked -- FastSurfer itself takes ~5 minutes and 4.8 GiB
per subject (``docs/dev/DECISIONS.md § 2026-09-03 (One Docker image and a real development loop)``). One integration test
at the bottom runs the real thing, and skips unless ``$FASTSURFER_HOME`` points
at a checkout (it will run inside the TI-Toolbox image, per plan D1).
"""

import gzip
import os
import struct
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from tit.paths import get_path_manager, reset_path_manager
from tit.pre import fastsurfer as fs
from tit.pre.utils import PreprocessError
from tit.surfer_settings import ENV_FASTSURFER_THREADS


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A project root with one subject's BIDS T1w in place."""
    reset_path_manager()
    monkeypatch.setenv("PROJECT_DIR", str(tmp_path))
    pm = get_path_manager(str(tmp_path))
    anat = Path(pm.bids_anat("001"))
    anat.mkdir(parents=True)
    (anat / "sub-001_T1w.nii.gz").write_bytes(b"")
    yield tmp_path
    reset_path_manager()


def _t1(path: Path, *voxels: float) -> None:
    """A gzipped NIfTI-1 header (nifti1.h: sizeof_hdr at 0, dim at 40, pixdim at 76)."""
    header = bytearray(352)
    struct.pack_into("<i", header, 0, 348)
    struct.pack_into("<8h", header, 40, 3, 240, 512, 512, 1, 1, 1, 1)
    struct.pack_into("<8f", header, 76, 1, *voxels, 0, 0, 0, 0)
    path.write_bytes(gzip.compress(bytes(header)))


SEG = gzip.compress(os.urandom(4096))


@pytest.fixture
def fake_home(tmp_path, monkeypatch):
    """A directory that looks like a FastSurfer checkout."""
    home = tmp_path / "fastsurfer_home"
    home.mkdir()
    script = home / fs.RUN_SCRIPT
    script.write_text("#!/bin/sh\nexit 0\n")
    script.chmod(0o755)
    monkeypatch.setenv(fs.ENV_FASTSURFER_HOME, str(home))
    return home


# ── capability probe ─────────────────────────────────────────────────────────


class TestAvailability:
    def test_home_defaults_to_the_image_path(self, monkeypatch):
        monkeypatch.delenv(fs.ENV_FASTSURFER_HOME, raising=False)
        assert fs.fastsurfer_home() == Path(fs.DEFAULT_FASTSURFER_HOME)

    def test_empty_env_falls_back_to_the_default(self, monkeypatch):
        monkeypatch.setenv(fs.ENV_FASTSURFER_HOME, "")
        assert fs.fastsurfer_home() == Path(fs.DEFAULT_FASTSURFER_HOME)

    def test_env_wins(self, fake_home):
        assert fs.fastsurfer_home() == fake_home

    def test_available_when_the_script_is_there(self, fake_home):
        assert fs.fastsurfer_available() is True
        assert fs.fastsurfer_script() == fake_home / fs.RUN_SCRIPT

    def test_unavailable_without_the_script(self, tmp_path, monkeypatch):
        monkeypatch.setenv(fs.ENV_FASTSURFER_HOME, str(tmp_path / "nope"))
        assert fs.fastsurfer_available() is False
        assert fs.fastsurfer_script() is None


class TestThreadResolution:
    def test_explicit_argument_wins(self, monkeypatch, roomy_cpus):
        monkeypatch.setenv(ENV_FASTSURFER_THREADS, "9")
        assert fs.resolve_threads(4) == 4

    def test_env_is_read_when_no_argument(self, monkeypatch, roomy_cpus):
        monkeypatch.setenv(ENV_FASTSURFER_THREADS, "7")
        assert fs.resolve_threads() == 7

    def test_garbage_env_falls_back_to_the_default(self, monkeypatch):
        monkeypatch.setenv(ENV_FASTSURFER_THREADS, "many")
        from tit.surfer_settings import effective_threads

        assert fs.resolve_threads() == effective_threads("fastsurfer")

    def test_zero_is_clamped_to_one(self, monkeypatch):
        monkeypatch.delenv(ENV_FASTSURFER_THREADS, raising=False)
        assert fs.resolve_threads(0) == 1


class TestPython:
    def test_defaults_to_simnibs_python(self, monkeypatch):
        monkeypatch.delenv(fs.ENV_FASTSURFER_PYTHON, raising=False)
        assert fs.fastsurfer_python() == "simnibs_python"

    def test_env_override(self, monkeypatch):
        monkeypatch.setenv(fs.ENV_FASTSURFER_PYTHON, "/opt/venv/bin/python3")
        assert fs.fastsurfer_python() == "/opt/venv/bin/python3"


# ── run_fastsurfer ───────────────────────────────────────────────────────────


def _runner(exit_code=0, on_run=None):
    runner = MagicMock()

    def _run(cmd, **kwargs):
        if on_run is not None:
            on_run(cmd)
        return exit_code

    runner.run.side_effect = _run
    return runner


class TestRunFastsurfer:
    @pytest.fixture(autouse=True)
    def cpu_probe(self, monkeypatch):
        monkeypatch.setattr(
            fs, "_probe_device", lambda *args: ("cpu", "No GPU fixture")
        )

    def test_clear_error_when_fastsurfer_is_absent(
        self, project, tmp_path, monkeypatch
    ):
        monkeypatch.setenv(fs.ENV_FASTSURFER_HOME, str(tmp_path / "absent"))
        with pytest.raises(PreprocessError) as exc:
            fs.run_fastsurfer(str(project), "001", logger=MagicMock(), runner=_runner())
        message = str(exc.value)
        assert "FastSurfer is not installed" in message
        assert fs.RUN_SCRIPT in message

    def test_missing_t1_is_an_error(self, project, fake_home):
        pm = get_path_manager(str(project))
        os.remove(Path(pm.bids_anat("001")) / "sub-001_T1w.nii.gz")
        with pytest.raises(PreprocessError, match="No T1 file found"):
            fs.run_fastsurfer(str(project), "001", logger=MagicMock(), runner=_runner())

    def test_command_shape(self, project, fake_home, monkeypatch, roomy_cpus):
        seen = {}

        def capture(cmd):
            seen["cmd"] = cmd
            # Pretend FastSurfer wrote its output.
            pm = get_path_manager(str(project))
            mri = Path(pm.fastsurfer_mri("001"))
            mri.mkdir(parents=True, exist_ok=True)
            (mri / fs.SEG_FILENAME).write_bytes(SEG)

        monkeypatch.setattr(fs, "write_derived_outputs", lambda *a, **k: None)
        fs.run_fastsurfer(
            str(project),
            "001",
            logger=MagicMock(),
            runner=_runner(on_run=capture),
            threads=5,
        )

        cmd = seen["cmd"]
        assert cmd[0] == str(fake_home / fs.RUN_SCRIPT)
        assert "--seg_only" in cmd
        assert (
            "--allow_root" in cmd
        )  # the container runs as root; FastSurfer refuses without it
        # --no_cc is mandatory: without it the CC module downloads 81 MB of
        # unused checkpoints and crashed in the spike.
        assert "--no_cc" in cmd
        assert "--no_cereb" in cmd
        assert "--no_hypothal" in cmd
        assert cmd[cmd.index("--sid") + 1] == "sub-001"
        assert cmd[cmd.index("--device") + 1] == "cpu"
        assert cmd[cmd.index("--viewagg_device") + 1] == "cpu"
        assert cmd[cmd.index("--batch") + 1] == "1"
        assert cmd[cmd.index("--threads") + 1] == "5"
        assert cmd[cmd.index("--py") + 1] == "simnibs_python"

        pm = get_path_manager(str(project))
        assert cmd[cmd.index("--sd") + 1] == str(Path(pm.fastsurfer()))
        # The raw BIDS T1w, not charm's m2m copy.
        assert cmd[cmd.index("--t1") + 1] == str(
            Path(pm.bids_anat("001")) / "sub-001_T1w.nii.gz"
        )
        assert "--vox_size" not in cmd

    @pytest.mark.parametrize(
        "voxels, passed",
        [
            ((0.8, 0.5, 0.5), "0.7"),  # the scan that asked for a 512^3 grid
            ((0.69, 0.69, 0.69), "0.7"),
            ((0.7, 0.7, 0.7), None),  # float32 0.7 is 0.69999999
            ((0.8, 0.8, 0.8), None),
            ((1.0, 1.0, 1.2), None),
        ],
    )
    def test_a_t1w_finer_than_supported_is_segmented_at_0_7_mm(
        self, project, fake_home, voxels, passed
    ):
        t1 = Path(get_path_manager(str(project)).bids_anat("001"))
        _t1(t1 / "sub-001_T1w.nii.gz", *voxels)
        runner, logger = _runner(exit_code=3), MagicMock()
        with pytest.raises(PreprocessError, match="exit 3"):
            fs.run_fastsurfer(str(project), "001", logger=logger, runner=runner)
        cmd = runner.run.call_args.args[0]
        got = cmd[cmd.index("--vox_size") + 1] if "--vox_size" in cmd else None
        assert got == passed
        said = [c.args[0] for c in logger.info.call_args_list if "0.7 mm" in c.args[0]]
        assert len(said) == (1 if passed else 0)

    def test_nonzero_exit_raises(self, project, fake_home):
        with pytest.raises(PreprocessError, match="exit 3"):
            fs.run_fastsurfer(
                str(project),
                "001",
                logger=MagicMock(),
                runner=_runner(exit_code=3),
            )

    def test_exit_zero_without_output_is_not_called_a_success(self, project, fake_home):
        with pytest.raises(PreprocessError, match="stopped before") as exc:
            fs.run_fastsurfer(str(project), "001", logger=MagicMock(), runner=_runner())
        assert "success" not in str(exc.value)
        assert "memory" not in str(exc.value)

    @pytest.mark.parametrize("exit_code", [0, 137])
    def test_a_killed_run_says_memory_ran_out(self, project, fake_home, exit_code):
        runner = _runner(exit_code=exit_code)
        # Verbatim last line of the 0.5 mm run of 2026-12-23.
        runner.last_output_lines = [
            "/opt/fastsurfer/recon_surf/functions.sh: line 52:  9397 Killed"
            '                  "${cmd[@]}"'
        ]
        with pytest.raises(PreprocessError, match="ran out of memory.*Docker"):
            fs.run_fastsurfer(str(project), "001", logger=MagicMock(), runner=runner)

    @pytest.mark.parametrize("leftover", [b"", SEG[: len(SEG) // 2]])
    def test_a_truncated_segmentation_is_rerun_and_never_kept(
        self, project, fake_home, monkeypatch, leftover
    ):
        from tit.pre.preflight import STEP_FASTSURFER, existing_outputs_for_step

        mri = Path(get_path_manager(str(project)).fastsurfer_mri("001"))
        mri.mkdir(parents=True)
        seg = mri / fs.SEG_FILENAME
        seg.write_bytes(leftover)

        (found,) = existing_outputs_for_step(str(project), "001", STEP_FASTSURFER)
        assert found.missing == (f"mri/{fs.SEG_FILENAME}",)

        runner = _runner()  # exits 0 and leaves the truncated file as it is
        with pytest.raises(PreprocessError, match="stopped before"):
            fs.run_fastsurfer(str(project), "001", logger=MagicMock(), runner=runner)
        assert not seg.exists()

        monkeypatch.setattr(fs, "write_derived_outputs", lambda *a, **k: None)
        runner = _runner(on_run=lambda cmd: seg.write_bytes(SEG))
        fs.run_fastsurfer(str(project), "001", logger=MagicMock(), runner=runner)
        (found,) = existing_outputs_for_step(str(project), "001", STEP_FASTSURFER)
        assert found.complete

    def test_skips_when_the_segmentation_exists(self, project, fake_home, monkeypatch):
        pm = get_path_manager(str(project))
        mri = Path(pm.fastsurfer_mri("001"))
        mri.mkdir(parents=True)
        (mri / fs.SEG_FILENAME).write_bytes(SEG)

        calls = []
        monkeypatch.setattr(
            fs, "write_derived_outputs", lambda *a, **k: calls.append("derived")
        )
        runner = _runner()
        fs.run_fastsurfer(str(project), "001", logger=MagicMock(), runner=runner)

        runner.run.assert_not_called()
        # The derived NIfTI/labels are still backfilled for an older run.
        assert calls == ["derived"]


class TestWriteDerivedOutputs:
    def test_missing_segmentation_is_an_error(self, tmp_path):
        with pytest.raises(PreprocessError, match="not found"):
            fs.write_derived_outputs(tmp_path, logger=MagicMock())

    def test_existing_derived_files_are_left_alone(self, tmp_path, monkeypatch):
        (tmp_path / fs.SEG_FILENAME).write_bytes(b"")
        (tmp_path / fs.SEG_NIFTI_FILENAME).write_bytes(b"nifti")
        (tmp_path / fs.SEG_LABELS_FILENAME).write_text("labels")

        def _boom(*args, **kwargs):  # pragma: no cover - must not run
            raise AssertionError("should not rewrite an existing derived file")

        monkeypatch.setattr(fs, "_write_nifti_copy", _boom)
        monkeypatch.setattr(fs, "_write_labels_sidecar", _boom)
        fs.write_derived_outputs(tmp_path, logger=MagicMock())

        assert (tmp_path / fs.SEG_NIFTI_FILENAME).read_bytes() == b"nifti"

    def test_labels_sidecar_name_matches_the_atlas_reader(self):
        """The reader derives the sidecar name from either atlas filename."""
        from tit.atlas.voxel import VoxelAtlasManager

        for atlas in (fs.SEG_FILENAME, fs.SEG_NIFTI_FILENAME):
            stem = os.path.splitext(atlas)[0]
            if stem.endswith(".nii"):
                stem = os.path.splitext(stem)[0]
            assert f"{stem}_labels.txt" == fs.SEG_LABELS_FILENAME

        assert hasattr(VoxelAtlasManager, "list_regions")


# ── integration (real FastSurfer, skipped unless present) ────────────────────


@pytest.mark.skipif(
    not (Path(os.environ.get("FASTSURFER_HOME") or "/opt/fastsurfer")).is_dir(),
    reason="requires a FastSurfer checkout at $FASTSURFER_HOME",
)
def test_real_fastsurfer_checkout_is_runnable():
    """The installed checkout exposes a runnable ``run_fastsurfer.sh``.

    Deliberately does not run a segmentation (~5 min, 4.8 GiB): the full
    smoke command for Phase C is in
    ``docs/dev/DECISIONS.md § 2026-09-03 (One Docker image and a real development loop)``.
    """
    script = fs.fastsurfer_script()
    assert script is not None, f"no {fs.RUN_SCRIPT} under {fs.fastsurfer_home()}"
    assert os.access(script, os.X_OK)
    assert fs.fastsurfer_available() is True


@pytest.mark.parametrize("device", ["auto", "cpu", "mps", "cuda", "cuda:1"])
def test_device_override(monkeypatch, device):
    monkeypatch.setenv(fs.ENV_FASTSURFER_DEVICE, device)
    assert fs.resolve_device() == device


def test_default_uses_upstream_auto_detection(monkeypatch):
    monkeypatch.delenv(fs.ENV_FASTSURFER_DEVICE, raising=False)
    assert fs.resolve_device() == "auto"


def test_invalid_device_fails_before_launch(monkeypatch):
    monkeypatch.setenv(fs.ENV_FASTSURFER_DEVICE, "gpu")
    with pytest.raises(PreprocessError, match="cuda"):
        fs.resolve_device()


def test_mps_fallback_is_child_only_and_preserves_override(monkeypatch):
    monkeypatch.delenv("PYTORCH_ENABLE_MPS_FALLBACK", raising=False)
    assert fs.inference_environment()["PYTORCH_ENABLE_MPS_FALLBACK"] == "1"
    assert "PYTORCH_ENABLE_MPS_FALLBACK" not in os.environ
    monkeypatch.setenv("PYTORCH_ENABLE_MPS_FALLBACK", "0")
    assert fs.inference_environment()["PYTORCH_ENABLE_MPS_FALLBACK"] == "0"


def test_unavailable_explicit_device_explains_access(monkeypatch):
    monkeypatch.setattr(
        fs.subprocess,
        "run",
        lambda *a, **kw: MagicMock(
            returncode=0, stdout='{"device":"cpu","reason":"driver unavailable"}'
        ),
    )
    with pytest.raises(PreprocessError, match="Docker GPU permissions"):
        fs._probe_device("cuda", fs.inference_environment())


def test_probe_uses_selected_interpreter_and_device(monkeypatch):
    monkeypatch.setenv(fs.ENV_FASTSURFER_PYTHON, "/native/fastsurfer/python")
    run = MagicMock(
        return_value=MagicMock(
            returncode=0,
            stdout='{"device":"mps","reason":"GPU computation probe passed"}',
        )
    )
    monkeypatch.setattr(fs.subprocess, "run", run)
    env = fs.inference_environment()
    fs._probe_device("mps", env)
    assert run.call_args.args[0][0] == "/native/fastsurfer/python"
    assert run.call_args.args[0][-1] == "mps"
    assert run.call_args.kwargs["env"] is env


def test_explicit_cpu_does_not_probe(monkeypatch):
    run = MagicMock()
    monkeypatch.setattr(fs.subprocess, "run", run)
    assert fs._probe_device("cpu", fs.inference_environment())[0] == "cpu"
    run.assert_not_called()


@pytest.mark.parametrize("device", ["cuda", "cpu"])
def test_auto_reports_selected_device(monkeypatch, device):
    import json

    run = MagicMock(
        return_value=MagicMock(
            returncode=0,
            stdout=json.dumps({"device": device, "reason": "authored runtime result"}),
        )
    )
    monkeypatch.setattr(fs.subprocess, "run", run)
    assert fs._probe_device("auto", fs.inference_environment()) == (
        device,
        "authored runtime result",
    )
    assert run.call_args.args[0][-1] == "auto"


def test_broken_probe_does_not_silently_choose_cpu(monkeypatch):
    monkeypatch.setattr(
        fs.subprocess,
        "run",
        lambda *a, **kw: MagicMock(returncode=1, stderr="torch import failed"),
    )
    with pytest.raises(PreprocessError, match="torch import failed"):
        fs._probe_device("auto", fs.inference_environment())


@pytest.mark.parametrize(
    "config, memory",
    [
        ({"run_fastsurfer": True}, 8),
        ({"run_fastsurfer": False, "create_m2m": True}, 6),
        ({"run_fastsurfer": True, "memory_gb": 12}, 12),
        ({"run_fastsurfer": True, "mem_gb": 10}, 10),
    ],
)
def test_fastsurfer_memory_budget_only_changes_its_stage(config, memory, monkeypatch):
    from tit import surfer_settings

    monkeypatch.setattr(surfer_settings, "available_threads", lambda: 10)
    monkeypatch.setattr(
        surfer_settings,
        "load_preferences",
        surfer_settings.default_preferences,
    )
    monkeypatch.delenv("TIT_FASTSURFER_THREADS", raising=False)
    from tit.jobs.costs import default_cost

    cost = default_cost("pre", config)
    assert cost.mem_gb == memory
    # FastSurfer and CHARM both default to the whole global CPU limit (available_threads).
    assert cost.cpus == 10


@pytest.mark.parametrize(
    "voxels, memory", [((0.8, 0.5, 0.5), 16), ((0.7,) * 3, 16), ((0.8,) * 3, 8)]
)
def test_the_memory_claim_follows_the_t1w_voxel_size(project, voxels, memory):
    """Upstream README: 8 GB of system memory at 1 and 0.8 mm, 16 GB at 0.7 mm."""
    from tit.jobs.costs import default_cost

    config = {"run_fastsurfer": True, "subject_ids": ["001"]}
    t1 = project / "sub-001" / "anat" / "sub-001_T1w.nii.gz"
    t1.unlink()
    assert default_cost("pre", config, str(project)).mem_gb == 8  # DICOMs still to come
    _t1(t1, *voxels)
    assert default_cost("pre", config, str(project)).mem_gb == memory
    config["memory_gb"] = 6
    assert default_cost("pre", config, str(project)).mem_gb == 6


def test_gpu_probe_exercises_a_kernel_before_accepting_cuda(monkeypatch, capsys):
    """Authored torch double pins actual execution, not an availability-only check."""
    import json
    import sys

    torch = MagicMock()
    torch.cuda.is_available.return_value = True
    torch.nn.functional.conv2d.return_value.sum.return_value.item.return_value = 324
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setattr(sys, "argv", ["probe", "auto"])
    exec(fs._DEVICE_PROBE, {})
    assert json.loads(capsys.readouterr().out)["device"] == "cuda"
    torch.nn.functional.conv2d.assert_called_once()
    assert all(call.kwargs["device"] == "cuda" for call in torch.ones.call_args_list)


def test_gpu_available_but_kernel_denied_is_not_selected(monkeypatch, capsys):
    import json
    import sys

    torch = MagicMock()
    torch.cuda.is_available.return_value = True
    torch.backends.mps.is_available.return_value = False
    torch.nn.functional.conv2d.side_effect = RuntimeError("kernel permission denied")
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setattr(sys, "argv", ["probe", "auto"])
    exec(fs._DEVICE_PROBE, {})
    response = json.loads(capsys.readouterr().out)
    assert response["device"] == "cpu"
    assert "kernel permission denied" in response["reason"]


@pytest.mark.parametrize("device", ["cuda", "cpu"])
def test_explicit_container_device_bypasses_native_worker(
    project, fake_home, monkeypatch, device
):
    monkeypatch.setenv(fs.ENV_FASTSURFER_DEVICE, device)
    monkeypatch.setattr(fs, "_probe_device", lambda *args: (device, "requested"))
    native = MagicMock()
    monkeypatch.setattr(fs, "run_native_fastsurfer", native)
    runner = _runner(exit_code=5)
    with pytest.raises(PreprocessError, match="exit 5"):
        fs.run_fastsurfer(str(project), "001", logger=MagicMock(), runner=runner)
    native.assert_not_called()
    assert runner.run.call_count == 1  # Never retry failed GPU inference on CPU.
    cmd = runner.run.call_args.args[0]
    assert cmd[cmd.index("--device") + 1] == device


def test_auto_prefers_container_gpu_over_native(project, fake_home, monkeypatch):
    monkeypatch.delenv(fs.ENV_FASTSURFER_DEVICE, raising=False)
    monkeypatch.setattr(fs, "_probe_device", lambda *args: ("cuda", "probe passed"))
    native = MagicMock()
    monkeypatch.setattr(fs, "run_native_fastsurfer", native)
    with pytest.raises(PreprocessError, match="exit 5"):
        fs.run_fastsurfer(
            str(project), "001", logger=MagicMock(), runner=_runner(exit_code=5)
        )
    native.assert_not_called()


def test_cpu_fallback_warns_with_reason(project, fake_home, monkeypatch):
    monkeypatch.delenv(fs.ENV_FASTSURFER_DEVICE, raising=False)
    monkeypatch.setattr(
        fs, "_probe_device", lambda *args: ("cpu", "NVIDIA driver inaccessible")
    )
    monkeypatch.setattr(fs, "run_native_fastsurfer", lambda *a, **kw: False)
    logger = MagicMock()
    with pytest.raises(PreprocessError, match="exit 5"):
        fs.run_fastsurfer(
            str(project), "001", logger=logger, runner=_runner(exit_code=5)
        )
    assert "no accessible GPU" in logger.warning.call_args.args[0]
    assert logger.warning.call_args.args[1] == "NVIDIA driver inaccessible"


def test_command_flags_are_accepted_by_upstream_shell(project, monkeypatch):
    """Run upstream's real option parser; --help prevents scientific computation."""
    import subprocess

    home = os.environ.get(fs.ENV_FASTSURFER_HOME)
    if not home or not (Path(home) / fs.RUN_SCRIPT).is_file():
        pytest.skip("requires a FastSurfer checkout at $FASTSURFER_HOME")
    monkeypatch.setattr(fs, "_probe_device", lambda *a: ("cuda", "fixture"))
    monkeypatch.setattr(fs, "write_derived_outputs", lambda *a, **kw: None)

    def parse(cmd):
        result = subprocess.run(
            ["bash", *cmd, "--help"], capture_output=True, text=True, check=False
        )
        assert result.returncode == 0, result.stdout + result.stderr
        mri = Path(get_path_manager(str(project)).fastsurfer_mri("001"))
        mri.mkdir(parents=True)
        (mri / fs.SEG_FILENAME).write_bytes(SEG)

    fs.run_fastsurfer(
        str(project), "001", logger=MagicMock(), runner=_runner(on_run=parse)
    )
