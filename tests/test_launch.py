"""Unit tests for ``tit launch`` (:mod:`tit.launch`, :mod:`tit.cli`).

Nothing here talks to Docker: every test asserts a *pure* function — the compose
parser, the interpolator, the project hash, the argv builder, the CLI parser.
The live check that the argv these produce actually starts a container is a
manual step recorded in ``docs/wiki/installation-cli.md``; what is guarded here
is that the spec cannot drift.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tit import launch
from tit.cli import build_parser

REPO_ROOT = Path(__file__).resolve().parent.parent
COMPOSE = REPO_ROOT / "docker-compose.yml"

# One host directory, used everywhere below so the expected container name is stable.
PROJECT = "/Users/you/datasets/000"


# ---------------------------------------------------------------------------------------
# The run spec has exactly one source of truth
# ---------------------------------------------------------------------------------------


@pytest.mark.skipif(
    not COMPOSE.is_file(), reason="compose file only exists in a checkout"
)
def test_builtin_spec_matches_compose():
    """The wheel's fallback spec must equal what the compose file actually says.

    An installed ``tit`` has no repository above it, so :data:`launch.BUILTIN_SPEC`
    stands in for the file.  If someone edits the compose file, this fails — which
    is the whole point: the two must not describe different containers.
    """
    assert (
        launch.parse_compose(COMPOSE.read_text(encoding="utf-8")) == launch.BUILTIN_SPEC
    )


@pytest.mark.skipif(
    not COMPOSE.is_file(), reason="compose file only exists in a checkout"
)
def test_load_spec_prefers_the_checkout():
    assert launch.load_spec() == launch.parse_compose(
        COMPOSE.read_text(encoding="utf-8")
    )


def test_parse_compose_rejects_a_file_without_the_service():
    with pytest.raises(launch.LaunchError, match="services.tit"):
        launch.parse_compose("services:\n  other:\n    image: x\n")


# ---------------------------------------------------------------------------------------
# Interpolation
# ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("template", "env", "expected"),
    [
        ("${A}", {"A": "x"}, "x"),
        ("${A:-fallback}", {}, "fallback"),
        (
            "${A:-fallback}",
            {"A": ""},
            "fallback",
        ),  # empty counts as unset, as compose does
        ("${A:-}", {}, ""),
        ("p:${A}/q", {"A": "v"}, "p:v/q"),
        ("${MISSING}", {}, ""),
    ],
)
def test_interpolate(template, env, expected):
    assert launch.interpolate(template, env) == expected


def test_interpolate_never_reads_the_ambient_environment(monkeypatch):
    """A stray ``TIT_REPO_DIR`` in the user's shell must not become a bind mount."""
    monkeypatch.setenv("TIT_REPO_DIR", "/somewhere/dangerous")
    assert launch.interpolate("${TIT_REPO_DIR:-}", {}) == ""


# ---------------------------------------------------------------------------------------
# Naming parity with the Electron app
# ---------------------------------------------------------------------------------------


def test_hash8_matches_the_electron_implementation():
    """Verified live on 2026-09-07 against a container the desktop app itself created:
    ``tit.host_project_dir=/Users/idohaber/datasets/000`` was named
    ``ti-toolbox-fad740e5-tit-1``.  Both launchers must derive that same name, or
    ``--status``/``--stop`` and the app's attach-by-label would see two populations.
    """
    assert (
        launch.container_name("/Users/idohaber/datasets/000")
        == "ti-toolbox-fad740e5-tit-1"
    )
    assert launch.project_name("/Users/idohaber/datasets/000") == "ti-toolbox-fad740e5"


def test_hash8_is_eight_lowercase_hex_for_any_input():
    for text in ("", "/", "/a/b/c", "x" * 500, "/ü/nicode"):
        digest = launch.hash8(text)
        assert len(digest) == 8 and digest == digest.lower()
        int(digest, 16)


# ---------------------------------------------------------------------------------------
# The docker run argv
# ---------------------------------------------------------------------------------------


def _argv(**overrides) -> list[str]:
    env = launch.build_env(
        host_project_dir=PROJECT,
        port=8765,
        token="TOK",
        user_config="/home/you/.config/ti-toolbox",
        image_tag="dev",
        **overrides,
    )
    return launch.build_run_argv(
        launch.load_spec(),
        env,
        host_project_dir=PROJECT,
        image="idossha/ti-toolbox:dev",
    )


def _flag_values(argv: list[str], flag: str) -> list[str]:
    return [argv[i + 1] for i, item in enumerate(argv) if item == flag]


def test_argv_carries_all_four_labels():
    labels = dict(pair.split("=", 1) for pair in _flag_values(_argv(), "--label"))
    assert labels == {
        launch.LABEL_PROJECT: "ti-toolbox-" + launch.hash8(PROJECT),
        launch.LABEL_STACK: "ti-toolbox-v3",
        launch.LABEL_SERVICE: "tit",
        launch.LABEL_HOST_DIR: PROJECT,
    }


def test_argv_mounts_the_project_the_docker_socket_and_the_user_config():
    assert _flag_values(_argv(), "--volume") == [
        f"{PROJECT}:/mnt/000",
        "/home/you/.config/ti-toolbox:/root/.config/ti-toolbox",
        "/var/run/docker.sock:/var/run/docker.sock",
    ]


def test_the_dev_repo_mount_is_off_unless_asked_for_by_name():
    """An empty ``TIT_REPO_DIR`` drops the whole volume entry.

    Handing Docker ``:/ti-toolbox`` would be an error; worse, mounting a host
    directory there in a packaged run replaces the image's own ``tit``.
    """
    assert not any(
        entry.endswith(":/ti-toolbox") for entry in _flag_values(_argv(), "--volume")
    )
    with_repo = _flag_values(_argv(repo_dir="/src/TI-toolbox"), "--volume")
    assert "/src/TI-toolbox:/ti-toolbox" in with_repo


def test_argv_publishes_the_same_port_inside_and_out_on_loopback_only():
    env = launch.build_env(
        host_project_dir=PROJECT,
        port=8777,
        token="TOK",
        user_config="/c",
        image_tag="dev",
    )
    argv = launch.build_run_argv(
        launch.load_spec(), env, host_project_dir=PROJECT, image="i:t"
    )
    assert _flag_values(argv, "--publish") == ["127.0.0.1:8777:8777"]
    env_map = dict(pair.split("=", 1) for pair in _flag_values(argv, "--env"))
    assert env_map["TIT_SERVER_PORT"] == "8777"


def test_argv_environment_matches_the_compose_environment_block():
    env_map = dict(pair.split("=", 1) for pair in _flag_values(_argv(), "--env"))
    assert env_map["TIT_SERVER_TOKEN"] == "TOK"
    assert env_map["PROJECT_DIR_NAME"] == "000"
    assert env_map["LOCAL_PROJECT_DIR"] == PROJECT
    assert env_map["PYTHONPATH"] == "/ti-toolbox"
    # Present-and-empty, not absent: see the comment in shared/compose.ts.
    assert env_map["TIT_REPO_DIR"] == ""
    assert env_map["TIT_SERVER_RELOAD"] == ""
    assert env_map["TIT_STATIC_DIR"] == ""


def test_argv_pins_amd64_and_names_the_container_deterministically():
    argv = _argv()
    assert _flag_values(argv, "--platform") == ["linux/amd64"]
    assert _flag_values(argv, "--name") == [
        "ti-toolbox-" + launch.hash8(PROJECT) + "-tit-1"
    ]
    assert argv[-1] == "idossha/ti-toolbox:dev"
    assert "--init" in argv


def test_argv_carries_the_compose_healthcheck():
    argv = _argv()
    assert _flag_values(argv, "--health-cmd") == [
        "curl -fsS http://127.0.0.1:8765/api/health"
    ]


# ---------------------------------------------------------------------------------------
# Image tag resolution
# ---------------------------------------------------------------------------------------


def test_default_image_honours_the_environment(monkeypatch):
    monkeypatch.setenv("TIT_IMAGE_TAG", "3.0.0")
    assert launch.default_image() == "idossha/ti-toolbox:3.0.0"
    monkeypatch.setenv("TIT_IMAGE_TAG", "ghcr.io/someone/ti-toolbox:x")
    assert launch.default_image() == "ghcr.io/someone/ti-toolbox:x"


def test_default_image_uses_the_compose_default(monkeypatch):
    monkeypatch.delenv("TIT_IMAGE_TAG", raising=False)
    spec = launch.parse_compose(
        "services:\n  tit:\n    image: idossha/ti-toolbox:${TIT_IMAGE_TAG:-internal-fixture}"
    )
    monkeypatch.setattr(launch, "load_spec", lambda: spec)
    assert launch.default_image() == "idossha/ti-toolbox:internal-fixture"


def test_default_image_from_wheel_uses_internal_cohort(monkeypatch):
    monkeypatch.delenv("TIT_IMAGE_TAG", raising=False)
    compose_default = launch.default_image()  # the checkout's docker-compose.yml
    monkeypatch.setattr(launch, "compose_path", lambda: None)
    assert launch.default_image() == compose_default


# ---------------------------------------------------------------------------------------
# Session URL and project resolution
# ---------------------------------------------------------------------------------------


def test_session_url_percent_encodes_the_token():
    assert launch.session_url("http://127.0.0.1:8765", "a/b+c=") == (
        "http://127.0.0.1:8765/auth/session?token=a%2Fb%2Bc%3D"
    )


def test_resolve_project_says_what_to_do_when_none_was_given():
    with pytest.raises(launch.LaunchError, match="--project"):
        launch.resolve_project(None)


def test_resolve_project_rejects_a_path_that_is_not_a_directory(tmp_path):
    with pytest.raises(launch.LaunchError, match="does not exist"):
        launch.resolve_project(str(tmp_path / "nope"))


def test_resolve_project_returns_a_real_absolute_path(tmp_path):
    assert launch.resolve_project(str(tmp_path)) == str(Path(tmp_path).resolve())


# ---------------------------------------------------------------------------------------
# CLI surface
# ---------------------------------------------------------------------------------------


def test_cli_parses_the_documented_flags():
    args = build_parser().parse_args(
        ["launch", "--project", "/p", "--port", "8777", "--image", "i:t", "--no-open"]
    )
    assert (args.command, args.project, args.port, args.image, args.no_open) == (
        "launch",
        "/p",
        8777,
        "i:t",
        True,
    )


@pytest.mark.parametrize("flag", ["--stop", "--status", "--logs"])
def test_cli_accepts_each_mode(flag):
    assert (
        getattr(
            build_parser().parse_args(["launch", "--project", "/p", flag]), flag[2:]
        )
        is True
    )


def test_cli_modes_are_mutually_exclusive():
    with pytest.raises(SystemExit):
        build_parser().parse_args(["launch", "--project", "/p", "--stop", "--status"])


def test_cli_project_defaults_to_the_environment(monkeypatch):
    monkeypatch.setenv("TIT_PROJECT_DIR", "/from/env")
    assert build_parser().parse_args(["launch"]).project == "/from/env"


def test_cli_runs_on_a_bare_interpreter_with_no_third_party_imports():
    """``tit launch --help`` must work with nothing installed but the standard library.

    Run in a subprocess with ``-I`` — isolated mode: no user site-packages, no
    ``PYTHONPATH``, no ``sitecustomize`` — with the repository put on ``sys.path`` by
    hand, so an accidental ``import numpy`` anywhere in the launcher's import chain
    fails here rather than on a user's laptop.  ``-I`` also ignores ``PYTHONPATH``,
    which is why the path is injected in the program text rather than the environment.
    """
    program = (
        f"import sys; sys.path.insert(0, {str(REPO_ROOT)!r});"
        "from tit.cli import main; raise SystemExit(main(['launch', '--help']))"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-c", program], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    assert "--project" in result.stdout


# ---------------------------------------------------------------------------------------
# The two front doors: loader.py and loader.sh
# ---------------------------------------------------------------------------------------

LOADER = REPO_ROOT / "loader.py"
LOADER_SH = REPO_ROOT / "loader.sh"


def test_the_entry_points_exist_and_the_v2_ones_are_gone():
    """Exactly two entry points at the root; ``--dev`` replaced every dev-only wrapper."""
    for path in (LOADER, LOADER_SH):
        assert path.is_file(), f"missing entry point: {path}"
    assert not (
        REPO_ROOT / "dev" / "loader"
    ).exists(), "there is one loader; --dev is a flag, not a second script"
    assert not (
        REPO_ROOT / "ti-toolbox.sh"
    ).exists(), "ti-toolbox.sh was replaced by loader.sh"
    assert not (
        REPO_ROOT / "desktop" / "docker"
    ).exists(), "the compose file moved to the root"


@pytest.mark.parametrize("script", [LOADER])
def test_loader_help_is_one_screen(script):
    """``--help`` has to fit a terminal, or nobody reads the one line they needed."""
    result = subprocess.run(
        [sys.executable, str(script), "--help"],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )
    assert result.returncode == 0, result.stderr
    lines = result.stdout.splitlines()
    assert len(lines) <= 45, f"{script.name} --help is {len(lines)} lines"
    # Its own name, not the name of the thing it delegates to.
    assert script.name in result.stdout


@pytest.mark.parametrize("script", [LOADER])
def test_loader_offers_the_same_options_as_tit_launch(script):
    """The front doors share one option set (``tit.cli.launch_arguments``), so this cannot drift."""
    result = subprocess.run(
        [sys.executable, str(script), "--help"],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )
    for flag in (
        "--project",
        "--port",
        "--image",
        "--no-open",
        "--timeout",
        "--stop",
        "--status",
        "--logs",
    ):
        assert flag in result.stdout, f"{script.name} --help does not mention {flag}"


def test_loader_reports_a_missing_project_without_touching_docker():
    """No ``--project`` is a message, not a traceback — and not a Docker call either."""
    result = subprocess.run(
        [sys.executable, str(LOADER), "--status"],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        env={"PATH": "/nonexistent", "HOME": str(REPO_ROOT)},
    )
    assert result.returncode == 1
    assert "python loader.py:" in result.stderr


@pytest.mark.parametrize("script", [LOADER_SH])
def test_shell_loaders_are_executable_and_parse(script):
    """``bash -n`` catches a syntax error that would otherwise surface on a user's machine."""
    assert os.access(script, os.X_OK), f"{script} is not executable"
    result = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


# ---------------------------------------------------------------------------------------
# The dev overrides have one definition too
# ---------------------------------------------------------------------------------------


def test_dev_mode_is_the_only_difference_between_the_front_doors():
    """``--dev`` sets exactly the three overrides the root compose file exposes."""
    from types import SimpleNamespace

    from tit import cli

    user = SimpleNamespace(dev=None, no_mount_repo=False)
    dev = SimpleNamespace(dev=str(REPO_ROOT), no_mount_repo=False)
    unmounted = SimpleNamespace(dev=str(REPO_ROOT), no_mount_repo=True)
    assert cli.dev_overrides(user) == ("", "", False)
    assert cli.dev_overrides(dev) == (str(REPO_ROOT), cli.DEV_RENDERER, True)
    assert cli.dev_overrides(unmounted) == ("", "", False)
    compose = (REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    for key in ("TIT_REPO_DIR", "TIT_SERVER_RELOAD", "TIT_STATIC_DIR"):
        assert key in compose, f"docker-compose.yml does not expose {key}"


def test_dev_overrides_reach_the_container_env():
    """``repo_dir``/``server_reload``/``static_dir`` end up on the ``docker run`` argv."""
    env = launch.build_env(
        host_project_dir=PROJECT,
        port=8765,
        token="t",
        user_config="/tmp/cfg",
        image_tag="dev",
        repo_dir="/checkout",
        static_dir="/ti-toolbox/desktop/out/renderer",
        server_reload=True,
    )
    argv = launch.build_run_argv(
        launch.BUILTIN_SPEC, env, host_project_dir=PROJECT, image="img"
    )
    assert "TIT_REPO_DIR=/checkout" in argv
    assert "TIT_SERVER_RELOAD=1" in argv
    assert "TIT_STATIC_DIR=/ti-toolbox/desktop/out/renderer" in argv
    assert "/checkout:/ti-toolbox" in argv


def test_a_user_run_mounts_no_repo():
    """The default is off: a user run must never bind-mount a host dir over ``/ti-toolbox``."""
    env = launch.build_env(
        host_project_dir=PROJECT,
        port=8765,
        token="t",
        user_config="/tmp/cfg",
        image_tag="3.0.0",
    )
    argv = launch.build_run_argv(
        launch.BUILTIN_SPEC, env, host_project_dir=PROJECT, image="img"
    )
    assert "TIT_REPO_DIR=" in argv
    assert "TIT_SERVER_RELOAD=" in argv
    assert not any(
        a.endswith(":/ti-toolbox") for a in argv
    ), "a user run mounted something at /ti-toolbox"


@pytest.mark.parametrize("host_value", ["1", None])
def test_the_host_telemetry_opt_out_reaches_the_container(monkeypatch, host_value):
    """``TIT_NO_TELEMETRY=1`` on the host was dropped: the container env is built only from the
    compose spec, which did not name it, so jobs and the server kept sending events."""
    if host_value is None:
        monkeypatch.delenv("TIT_NO_TELEMETRY", raising=False)
    else:
        monkeypatch.setenv("TIT_NO_TELEMETRY", host_value)
    env = launch.build_env(
        host_project_dir=PROJECT,
        port=8765,
        token="t",
        user_config="/tmp/cfg",
        image_tag="3.0.0",
    )
    argv = launch.build_run_argv(
        launch.BUILTIN_SPEC, env, host_project_dir=PROJECT, image="img"
    )
    assert f"TIT_NO_TELEMETRY={host_value or ''}" in argv


def test_python_m_tit_cli_is_runnable():
    """The Python CLI must produce help when invoked as a module.

    Regression: the ``if __name__ == "__main__"`` guard went missing once during a
    refactor of this module.  Nothing failed — ``python -m tit.cli launch --status``
    simply printed nothing and exited 0.
    Importing the module is not enough to catch that; it has to be *run*.
    """
    result = subprocess.run(
        [sys.executable, "-m", "tit.cli", "launch", "--help"],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )
    assert result.returncode == 0, result.stderr
    assert "--project" in result.stdout, "python -m tit.cli produced no help output"


@pytest.mark.parametrize("script", [LOADER_SH])
def test_shell_help_does_not_need_python(tmp_path, script):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name in ("cat", "dirname", "bash"):
        (bin_dir / name).symlink_to(shutil.which(name))
    result = subprocess.run(
        ["/bin/bash", str(script), "--help"],
        env=dict(os.environ, PATH=str(bin_dir)),
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "--project" in result.stdout
    assert "no host Python" in result.stdout


@pytest.mark.parametrize("operation", ["--stop", "--status", "--logs"])
def test_standalone_shell_management_needs_no_download_or_python(tmp_path, operation):
    script = tmp_path / "loader.sh"
    script.write_text(LOADER_SH.read_text())
    docker = tmp_path / "docker"
    docker.write_text(
        '#!/bin/sh\ncase "$1" in info) exit 0;; ps) echo fixture;; stop|rm|logs|inspect) exit 0;; *) exit 99;; esac\n'
    )
    docker.chmod(0o755)
    # A minimal PATH has neither Python, curl nor a package installer.
    (tmp_path / "awk").symlink_to(shutil.which("awk"))
    result = subprocess.run(
        ["/bin/bash", str(script), operation, "--project", str(tmp_path)],
        env=dict(os.environ, PATH=str(tmp_path)),
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("folder", ["project space", "projé"])
@pytest.mark.parametrize("dev", [False, True])
def test_shell_start_uses_shared_compose_and_project_identity(tmp_path, dev, folder):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    trace = tmp_path / "args"
    copied_spec = tmp_path / "compose.yml"
    docker = bin_dir / "docker"
    docker.write_text("""#!/bin/sh
case "$1" in
 info|image) exit 0;;
 ps) exit 0;;
 compose)
   [ "$2" != version ] || exit 0
   printf '%s\\n' "$@" > "$TRACE"
   while [ "$#" -gt 0 ]; do
     if [ "$1" = -f ]; then cp "$2" "$COPIED_SPEC"; fi
     shift
   done
   printf '%s\\n' "$TIT_REPO_DIR" "$TIT_STATIC_DIR" "$TIT_SERVER_RELOAD" > "$DEV_ENV_TRACE"
   echo fixture;;
 *) exit 99;;
esac
""")
    docker.chmod(0o755)
    curl = bin_dir / "curl"
    curl.write_text("#!/bin/sh\nexit 0\n")
    curl.chmod(0o755)
    for name in (
        "awk",
        "cat",
        "cp",
        "dirname",
        "mktemp",
        "rm",
        "sed",
        "od",
        "tr",
        "uname",
        "mkdir",
        "bash",
    ):
        (bin_dir / name).symlink_to(shutil.which(name))
    # "projé": /bin/bash 3.2 used to hash the first UTF-8 byte of é, a name no other
    # launcher derives (tests/fixtures/project_hash.json).
    project = tmp_path / folder
    project.mkdir()
    env_trace = tmp_path / "dev-env"
    env = dict(
        os.environ,
        PATH=str(bin_dir),
        TRACE=str(trace),
        COPIED_SPEC=str(copied_spec),
        DEV_ENV_TRACE=str(env_trace),
        XDG_CONFIG_HOME=str(tmp_path / "config"),
        # macOS ignores XDG_CONFIG_HOME (tests/fixtures/user_config_dirs.json): keep the
        # real ~/.config/ti-toolbox/last-project.txt out of the test.
        HOME=str(tmp_path / "home"),
    )
    env.pop("TIT_DEV_REPO_DIR", None)
    env.pop("TIT_IMAGE_TAG", None)
    result = subprocess.run(
        [
            "/bin/bash",
            str(LOADER_SH),
            *(["--dev"] if dev else []),
            "--project",
            str(project),
            "--port",
            "54321",
            "--no-open",
        ],
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    args = trace.read_text().splitlines()
    assert args[args.index("--name") + 1] == launch.container_name(
        str(project.resolve())
    )
    assert f"tit.host_project_dir={project.resolve()}" in args
    assert "--service-ports" in args
    spec = launch.parse_compose(copied_spec.read_text())
    assert spec.image == launch.default_image()
    assert ("${TIT_REPO_DIR:-}:/ti-toolbox" in spec.volumes) == dev
    assert env_trace.read_text().splitlines() == (
        [str(REPO_ROOT), "/ti-toolbox/desktop/out/renderer", "1"]
        if dev
        else ["", "", ""]
    )


def test_compose_override_controls_loaded_image(tmp_path, monkeypatch):
    """User-downloaded YAML overrides both checkout and installed defaults."""
    compose = tmp_path / "downloaded.yml"
    compose.write_text(
        "services:\n  tit:\n    image: idossha/ti-toolbox:user-version\n"
    )
    monkeypatch.setenv("TIT_COMPOSE_FILE", str(compose))
    assert launch.load_spec().image == "idossha/ti-toolbox:user-version"


@pytest.mark.parametrize("kind", ["missing", "directory"])
def test_invalid_explicit_compose_does_not_fall_back(tmp_path, monkeypatch, kind):
    path = tmp_path / "missing.yml" if kind == "missing" else tmp_path
    monkeypatch.setenv("TIT_COMPOSE_FILE", str(path))
    with pytest.raises(
        launch.LaunchError, match="Compose file does not exist or is not a file"
    ):
        launch.load_spec()


# ---------------------------------------------------------------------------------------
# WSL2: a Windows --project path and its /mnt spelling are the same directory
# ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "raw,expected",
    [
        (r"C:\Users\me\project", "/mnt/c/Users/me/project"),
        ("D:/data/bids", "/mnt/d/data/bids"),
        ("/mnt/c/Users/me/project", "/mnt/c/Users/me/project"),
        ("/home/me/project", "/home/me/project"),
        ("", ""),
    ],
)
def test_windows_project_paths_are_translated_on_wsl(monkeypatch, raw, expected):
    """Docker Desktop needs the Linux spelling; loader.sh mirrors this exact rule."""
    monkeypatch.setenv("WSL_DISTRO_NAME", "Ubuntu")
    assert launch.translate_project_path(raw) == expected


def test_nothing_is_translated_off_wsl(monkeypatch):
    """macOS and plain Linux never see a drive letter, and must not invent one."""
    monkeypatch.delenv("WSL_DISTRO_NAME", raising=False)
    monkeypatch.setattr(launch, "is_wsl", lambda: False)
    assert (
        launch.translate_project_path(r"C:\Users\me\project") == r"C:\Users\me\project"
    )


# ---------------------------------------------------------------------------------------
# One loader, two spellings: the same flags and the same refusals
# ---------------------------------------------------------------------------------------


def _flags(text):
    import re

    return set(re.findall(r"--[a-z][a-z-]+", text))


def test_both_loaders_document_exactly_the_same_flags():
    """``loader.sh`` hand-parses what argparse declares, so the two --help screens must agree.

    Byte-identical text is not the promise (argparse lays its own out); the *vocabulary* is,
    because a flag that only one of them knows is a flag a user will type at the wrong one.
    """
    shell = subprocess.run(
        ["bash", str(LOADER_SH), "--help"],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )
    python = subprocess.run(
        [sys.executable, str(LOADER), "--help"],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )
    assert shell.returncode == 0 and python.returncode == 0
    assert _flags(shell.stdout) == _flags(python.stdout), (
        sorted(_flags(shell.stdout) - _flags(python.stdout)),
        sorted(_flags(python.stdout) - _flags(shell.stdout)),
    )


@pytest.mark.parametrize("flag", ["--build", "--web"])
def test_the_developer_shortcuts_refuse_alike_without_dev(flag):
    """Same precondition, same sentence, from both front doors."""
    shell = subprocess.run(
        ["bash", str(LOADER_SH), flag], capture_output=True, text=True, cwd=REPO_ROOT
    )
    python = subprocess.run(
        [sys.executable, str(LOADER), flag],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )
    for result in (shell, python):
        assert result.returncode != 0
        assert "--build and --web need --dev" in result.stderr, result.stderr


@pytest.mark.parametrize(
    "given, built",
    [
        ((), "idossha/ti-toolbox:dev"),
        (("--image", "dev"), "idossha/ti-toolbox:dev"),
        (("--image", "tit:local"), "tit:local"),
    ],
)
def test_build_tags_the_reference_the_same_image_flag_runs(tmp_path, given, built):
    """What ``--build`` tags is what ``--dev --image <same>`` starts, in both loaders."""
    blueprint = tmp_path / "container" / "blueprint" / "build.sh"
    blueprint.parent.mkdir(parents=True)
    blueprint.write_text('#!/bin/bash\nprintf "built %s\\n" "$*"\n')
    blueprint.chmod(0o755)
    (tmp_path / "tit").mkdir()
    (tmp_path / "tit" / "launch.py").touch()
    (tmp_path / "loader.py").touch()
    env = {k: v for k, v in os.environ.items() if not k.startswith("TIT_")}
    run_flags = given or ("--image", "dev")
    for loader in (["bash", str(LOADER_SH)], [sys.executable, str(LOADER)]):
        build = subprocess.run(
            [*loader, "--dev", str(tmp_path), "--build", *given],
            capture_output=True,
            text=True,
            env=env,
        )
        assert f"built --tag {built}\n" in build.stdout, build.stderr
        config = subprocess.run(
            [*loader, "--dev", str(tmp_path), *run_flags, "--print-config"],
            capture_output=True,
            text=True,
            env=env,
        )
        assert f"image     {built}\n" in config.stdout, config.stderr
