"""Anonymous usage telemetry for TI-Toolbox.

Collects minimal, non-identifying usage data to help the development team
understand feature adoption, platform distribution, and error rates.  All
network calls are fire-and-forget in daemon threads — they never block or
crash the user's workflow.

Collected Data
--------------
- TI-Toolbox version, OS / platform
- Interface (``gui``, ``agent``, ``api`` or ``cli``)
- Channel (``release``, or ``development`` for a source checkout or CI)
- One ``gui_launch`` event per app start, and one ``job`` event per finished app job (its kind,
  how it ended, exit code or signal, duration) -- the only trace of a job that was cancelled or
  killed, whose own process cannot report
- Operation type (``sim_ti``, ``sim_mti``, ``flex_search``, etc.)
- Operation status (``start``, ``success``, ``error``, ``cancelled``)
- Operation wall-clock duration (seconds, on completion events)
- Error class name on failure (e.g. ``ValueError`` — **no** tracebacks), with the
  first 80 characters of its message after file paths and subject identifiers are
  replaced by ``<path>`` / ``<id>`` (:func:`_scrub`)
- Anonymous client ID (random UUID, stored locally)

**Not** collected: file paths, subject IDs, parameter values, hostnames,
usernames, tracebacks, or any scientific data.

Opt-Out
-------
1. Environment variable: ``TIT_NO_TELEMETRY=1``
2. Config file: user config dir ``telemetry.json`` → ``"enabled": false``
3. App: Settings → Project → Telemetry

Public API
----------
is_enabled
    Check whether telemetry is active.
track_event
    Send a single GA4 event (non-blocking).
track_operation
    Context manager (or decorator) that sends ``start`` + ``success`` / ``error`` events.
consent_prompt_cli
    Show first-run consent prompt in a terminal.
set_enabled
    Programmatically enable or disable telemetry.

See Also
--------
tit.constants : ``GA4_MEASUREMENT_ID``, ``GA4_API_SECRET``, and event names.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import platform
import re
import ssl
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
import uuid
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Generator

import tit
from tit import certs
from tit import constants as const

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration dataclass
# ---------------------------------------------------------------------------


@dataclass
class TelemetryConfig:
    """Persistent telemetry preferences stored as JSON.

    Attributes
    ----------
    enabled : bool
        Whether telemetry events are sent.  Default ``False`` until the
        user gives explicit consent.
    client_id : str
        Random UUID generated once per install.  Never linked to identity.
    consent_shown : bool
        ``True`` after the user has been asked (regardless of answer).
    """

    enabled: bool = False
    client_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    consent_shown: bool = False


# ---------------------------------------------------------------------------
# Config file I/O
# ---------------------------------------------------------------------------


def _config_path() -> Path | None:
    """Return the path to the telemetry config file, or ``None``.

    Uses the **user-level** config directory
    (``PathManager.user_config_dir()``) so that telemetry consent and
    the anonymous client ID persist across projects and container
    restarts.  Inside Docker, this resolves to
    ``/root/.config/ti-toolbox/`` which the Electron launcher mounts
    from the host.

    Returns ``None`` when the user config directory cannot be resolved
    (e.g. the mount is missing and ``/root/.config`` is not writable).
    Callers treat ``None`` as “telemetry unavailable”.

    Returns
    -------
    pathlib.Path or None
        Absolute path to the JSON config file, or ``None``.
    """
    from tit.paths import PathManager

    try:
        config_dir = Path(PathManager.user_config_dir())
        config_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        # A read-only HOME or a missing launcher mount: telemetry is unavailable, and the
        # operation it would have tracked must still run.
        logger.debug("Telemetry config directory unavailable: %s", exc)
        return None
    return config_dir / const.TELEMETRY_CONFIG_FILE


def load_config() -> TelemetryConfig:
    """Load telemetry config from disk, or return defaults.

    Returns ``TelemetryConfig(enabled=False)`` when no project is active
    (i.e. :func:`_config_path` returns ``None``).

    Returns
    -------
    TelemetryConfig
        Loaded or default configuration.
    """
    path = _config_path()
    if path is None:
        return TelemetryConfig()
    try:
        with open(path) as f:
            data = json.load(f)
    except FileNotFoundError:
        return TelemetryConfig()
    except (ValueError, OSError):
        logger.debug("Telemetry config corrupt or unreadable; using defaults.")
        return TelemetryConfig()
    if not isinstance(data, dict):
        logger.debug("Telemetry config is not a JSON object; using defaults.")
        return TelemetryConfig()
    client_id = data.get("client_id")
    return TelemetryConfig(
        # Consent is an explicit JSON true; "false", 1 or null never switch telemetry on.
        enabled=data.get("enabled") is True,
        client_id=(
            client_id if isinstance(client_id, str) and client_id else uuid.uuid4().hex
        ),
        consent_shown=data.get("consent_shown") is True,
    )


def save_config(config: TelemetryConfig) -> None:
    """Persist telemetry config to disk.

    Does nothing when no project is active (no config path available).
    Sets file permissions to ``0o600`` (owner read/write only).

    Parameters
    ----------
    config : TelemetryConfig
        Configuration to write.
    """
    path = _config_path()
    if path is None:
        logger.debug("No project active; telemetry config not saved.")
        return
    try:
        with open(path, "w") as f:
            json.dump(asdict(config), f, indent=2)
        path.chmod(0o600)
    except OSError:
        logger.debug("Could not write telemetry config to %s", path)


# ---------------------------------------------------------------------------
# Enabled check
# ---------------------------------------------------------------------------

# Module-level cache so we read the config file at most once per process.
_cached_config: TelemetryConfig | None = None


def _get_config() -> TelemetryConfig:
    """Return the (lazily cached) telemetry config."""
    global _cached_config
    if _cached_config is None:
        _cached_config = load_config()
    return _cached_config


def _invalidate_cache() -> None:
    """Force config re-read on next access (used after consent/toggle)."""
    global _cached_config
    _cached_config = None


def opted_out_by_env() -> bool:
    """Is ``TIT_NO_TELEMETRY`` set to ``1``, ``true`` or ``yes``?"""
    value = os.environ.get(const.ENV_NO_TELEMETRY, "").strip().lower()
    return value in ("1", "true", "yes")


def is_enabled() -> bool:
    """Check whether telemetry is active.

    Telemetry is active only when **all** of the following are true:

    1. ``config.enabled`` is ``True`` (user gave consent).
    2. The environment variable ``TIT_NO_TELEMETRY`` is **not** set to a
       truthy value (``1``, ``true``, ``yes``).
    3. The GA4 credentials are not still set to placeholders.

    Returns
    -------
    bool
        ``True`` if telemetry events should be sent.
    """
    if opted_out_by_env():
        return False
    cfg = _get_config()
    if cfg.enabled is not True:
        return False
    # Don't send events if GA4 credentials haven't been configured yet.
    if const.GA4_MEASUREMENT_ID == "G-XXXXXXXXXX":
        return False
    return True


def set_enabled(enabled: bool) -> None:
    """Programmatically enable or disable telemetry.

    Writes the change to disk immediately and invalidates the in-process
    cache so subsequent ``is_enabled()`` calls reflect the new state.

    When the user opts in for the first time (``enabled=True`` and consent
    was not previously shown), a one-time ``telemetry_opt_in`` event is sent
    to distinguish new installations from returning users.

    Parameters
    ----------
    enabled : bool
        ``True`` to enable, ``False`` to disable.
    """
    cfg = _get_config()
    is_first_consent = enabled and not cfg.consent_shown
    cfg.enabled = enabled
    cfg.consent_shown = True
    save_config(cfg)
    _invalidate_cache()
    if is_first_consent:
        track_event(const.TELEMETRY_OP_OPT_IN)


# ---------------------------------------------------------------------------
# System parameters (attached to every event)
# ---------------------------------------------------------------------------


# Map of raw OS strings (from any source: Node's os.platform(), Python's
# platform.system(), os.name, or unset) to the canonical lower-case names
# we send to GA4. Keeps dashboards simple — they only need to know about
# 'darwin', 'linux', 'windows' (and 'unknown').
_OS_NAME_CANONICAL = {
    # macOS
    "darwin": "darwin",
    "mac": "darwin",
    "macos": "darwin",
    "osx": "darwin",
    # Linux
    "linux": "linux",
    "linux2": "linux",
    # Windows — Node returns 'win32', Python's os.name returns 'nt',
    # platform.system() returns 'Windows'. All of them mean the same OS.
    "windows": "windows",
    "win32": "windows",
    "win64": "windows",
    "nt": "windows",
    "cygwin": "windows",
    "msys": "windows",
}


def _canonical_os_name() -> str:
    """Return a canonical OS name: 'darwin', 'linux', 'windows', or 'unknown'.

    Resolves from ``TIT_HOST_OS`` (set by the Electron launcher or
    ``loader.py``) when present, otherwise from ``platform.system()``.
    Normalises so dashboards don't need to handle launcher-specific
    aliases (Node's ``os.platform()`` returns ``'win32'`` while Python's
    ``platform.system().lower()`` returns ``'windows'`` — both should
    bucket as ``'windows'``).
    """
    raw = os.environ.get("TIT_HOST_OS") or platform.system() or ""
    return _OS_NAME_CANONICAL.get(raw.strip().lower(), "unknown")


# Map of raw arch strings (from Node's os.arch(), Python's platform.machine(),
# or any other source) to canonical values for GA4 telemetry. Ensures Electron's
# 'x64' and Python's 'x86_64' both report as 'x86_64'.
_OS_ARCH_CANONICAL = {
    "x86_64": "x86_64",
    "amd64": "x86_64",
    "x64": "x86_64",
    "i386": "x86",
    "i686": "x86",
    "x86": "x86",
    "arm64": "arm64",
    "aarch64": "arm64",
    "armv7l": "armv7",
    "armv6l": "armv6",
}


def _canonical_arch() -> str:
    """Return a canonical arch: 'x86_64', 'arm64', 'x86', or 'unknown'.

    Resolves from ``TIT_HOST_ARCH`` (set by the Electron launcher or
    ``loader.py``) when present, otherwise from ``platform.machine()``.
    Normalises so Electron's ``'x64'`` and Python's ``'x86_64'`` both
    bucket as ``'x86_64'`` in telemetry.
    """
    raw = os.environ.get("TIT_HOST_ARCH") or platform.machine() or ""
    return _OS_ARCH_CANONICAL.get(raw.strip().lower(), "unknown")


def _channel() -> str:
    """``"development"`` for a source checkout or a CI machine, else ``"release"``.

    Keeps maintainers' own runs out of the user numbers. The Docker image and an installed package
    carry no ``.git``; a developer's mounted checkout does (a folder, or a file in a worktree).
    """
    checkout = (Path(tit.__file__).resolve().parent.parent / ".git").exists()
    return "development" if checkout or os.environ.get("CI") else "release"


def _system_params() -> dict[str, str]:
    """Return a dict of non-identifying system metadata.

    Uses ``TIT_HOST_*`` environment variables (set by the Electron
    launcher or dev loader) to report the **host** OS, not the Docker
    container's Linux.  Falls back to ``platform`` for non-Docker use.

    ``os_name`` is normalised to one of ``'darwin'``, ``'linux'``,
    ``'windows'``, or ``'unknown'`` regardless of which launcher set
    ``TIT_HOST_OS``.  See :func:`_canonical_os_name`.

    Returns
    -------
    dict[str, str]
        Keys: ``tit_version``, ``os_name``, ``os_version``, ``platform``,
        ``interface``, ``channel``.
    """
    return {
        "tit_version": tit.__version__,
        "os_name": _canonical_os_name(),
        "os_version": os.environ.get("TIT_HOST_OS_VERSION", platform.release()),
        "platform": _canonical_arch(),
        "interface": os.environ.get("TIT_INTERFACE", "cli"),
        "channel": _channel(),
    }


# ---------------------------------------------------------------------------
# GA4 Measurement Protocol sender
# ---------------------------------------------------------------------------


def _ssl_context() -> ssl.SSLContext:
    """A verifying context from :mod:`tit.certs` (SSL_CERT_FILE / certifi / system bundle).

    The conda Python inside the container has no usable default CA bundle; verification is never
    disabled -- telemetry that cannot verify GA4's certificate is dropped like any other failure.
    """
    return certs.ssl_context()


def _send_ga4(payload: dict[str, Any]) -> None:
    """POST a JSON payload to the GA4 Measurement Protocol endpoint.

    Runs synchronously — callers are responsible for offloading to a
    background thread.  Silently swallows all exceptions.

    Never sends from a test run: pytest sets ``PYTEST_VERSION`` for itself and every process it
    starts, so this holds without the suite's own conftest guard.

    Parameters
    ----------
    payload : dict
        GA4 MP JSON body (must include ``client_id`` and ``events``).
    """
    if "PYTEST_VERSION" in os.environ:
        return
    url = (
        f"{const.GA4_ENDPOINT}"
        f"?measurement_id={const.GA4_MEASUREMENT_ID}"
        f"&api_secret={const.GA4_API_SECRET}"
    )
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        ctx = _ssl_context()
        with urllib.request.urlopen(
            req, timeout=const.TELEMETRY_TIMEOUT_S, context=ctx
        ):
            pass  # GA4 MP returns 204 No Content on success
    except (urllib.error.URLError, OSError, ValueError):
        pass  # Network issues, firewall, DNS — silently drop


#: A path: a run of non-space characters holding a ``/`` or a backslash (POSIX, ``C:\...``,
#: ``\\server\...``), together with the word characters right before its first separator,
#: so ``Doe/Data`` -- the tail of ``/Users/John Doe/Data`` -- goes too. A quote ends it, so a
#: quoted path keeps its quotes. The lookbehind starts a match only where a word run starts:
#: without it, a long run with no separator (base64, hex) was rescanned from every position,
#: quadratic in its length, and stalled the failing job for seconds.
_PATH_RE = re.compile(r"(?<![\w.~:$-])[\w.~:$-]*[/\\][^\s'\"]*")
#: Pieces of one path that a space split apart (``<path> <path>``) read as one ``<path>``.
_SPLIT_PATH_RE = re.compile(r"<path>(?:\s+<path>)+")
_ID = r"[A-Za-z0-9_-]+"

#: Subject identifiers in the forms error messages write them: ``sub-101``, ``m2m_101``,
#: ``subject 101``, ``Subject: 101``, ``subject_id='101'``, and the lists
#: ``subjects ['101', '102']`` / ``Subjects: 101, 102`` / ``subjects: ['101', '102']`` /
#: ``Subjects = [101, 102]`` / ``subject_ids: ["101", "102"]``.
_SUBJECT_PATTERNS = (
    (re.compile(rf"\b(sub-|m2m_){_ID}"), r"\1<id>"),
    (
        # The separator never takes "<", so an already scrubbed "subject: <path>" stays intact.
        # Up to six characters cover a list's repr after a colon or "=" (": ['", " = [").
        # A comma-separated list after the keyword is scrubbed id by id.
        re.compile(
            rf"\b(subject(?:_ids?|s)?)([^\w<]{{1,6}})({_ID}(?:['\"]?\s*,\s*['\"]?{_ID})*)",
            re.IGNORECASE,
        ),
        lambda m: m.group(1) + m.group(2) + re.sub(_ID, "<id>", m.group(3)),
    ),
)


#: Other text a user chose or that names a person or machine, outside any path: email and IP
#: addresses, host names, data files, and the name after a word such as ``montage`` or ``participant``.
_NAME_PATTERNS = (
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "<email>"),
    (re.compile(r"(?<![\w.])\d{1,3}(?:\.\d{1,3}){3}(?![\w.])"), "<host>"),
    (
        re.compile(
            r"\b(?:[\w-]+\.)+(?:com|edu|gov|org|net|local|lan|internal)\b", re.I
        ),
        "<host>",
    ),
    (
        re.compile(
            r"(?<![\w.-])(?!config\.json\b)[\w.-]+"
            r"\.(?:nii|gz|mgz|mgh|msh|geo|dcm|csv|tsv|json|hdf5|h5|mat|txt|zip|tar|bval|bvec|annot|label|gii|stl|ply)\b",
            re.I,
        ),
        "<file>",
    ),
    (
        re.compile(
            r"\b(montage|simulation|participant|patient|user|username|host|hostname|project|run|roi|mask)"
            r"(\s*[:=]?\s*)(['\"])[^'\"]+\3",
            re.I,
        ),
        r"\1\2\3<name>\3",
    ),
    (
        re.compile(
            r"\b(participant|patient|user|username|hostname)(\s*[:=]\s*|\s+)(?=\S*\d)[\w-]+",
            re.I,
        ),
        r"\1\2<name>",
    ),
)


#: Characters of a message searched for :data:`_NAME_PATTERNS`.
_NAME_SCAN_LIMIT = 2000


def _scrub(text: str) -> str:
    """*text* with paths, subject identifiers and other names replaced by ``<path>``, ``<id>``, ….

    Subject ids are also removed wherever they appear bare, for the job's own subjects
    (``TIT_JOB_SUBJECT_IDS``, set by ``tit.jobs.runner.runner_env``).
    """
    text = _SPLIT_PATH_RE.sub("<path>", _PATH_RE.sub("<path>", text))
    for pattern, replacement in _SUBJECT_PATTERNS:
        text = pattern.sub(replacement, text)
    active = os.environ.get("TIT_JOB_SUBJECT_IDS", "").split(",")
    for sid in sorted(filter(None, active), key=len, reverse=True):
        text = re.sub(rf"(?<![\w<-]){re.escape(sid)}(?![\w>-])", "<id>", text)
    # The callers keep 80 characters; these patterns are quadratic in an unbroken run, so a base64
    # dump would stall the failing job.
    text = text[:_NAME_SCAN_LIMIT]
    for pattern, replacement in _NAME_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def _error_fingerprint(exc: BaseException) -> str:
    """Return a stable, non-reversible fingerprint for an exception."""
    frames = traceback.extract_tb(exc.__traceback__)
    frame = frames[-1] if frames else None
    location = "<unknown>"
    if frame is not None:
        location = f"{Path(frame.filename).name}:{frame.name}:{frame.lineno}"
    detail = _scrub(str(exc))[:80]
    signature = f"{type(exc).__name__}|{location}|{detail}"
    return hashlib.sha256(signature.encode("utf-8")).hexdigest()[:16]


def _error_detail(exc: BaseException) -> str:
    """Return a short exception detail for telemetry, without paths or subject ids."""
    detail = _scrub(str(exc)).strip()[:80]
    if detail:
        return detail
    frames = traceback.extract_tb(exc.__traceback__)
    frame = frames[-1] if frames else None
    if frame is None:
        return f"{type(exc).__name__} with no message"
    return f"{type(exc).__name__} in {Path(frame.filename).name}:{frame.name}"


def track_event(
    event_name: str,
    params: dict[str, str | int] | None = None,
    *,
    _blocking: bool = False,
) -> None:
    """Send a single GA4 event in a background daemon thread.

    Does nothing if telemetry is disabled.

    Parameters
    ----------
    event_name : str
        GA4 event name (e.g. ``"sim_ti"``, ``"gui_launch"``).
        Must be ≤40 chars, alphanumeric + underscores.
    params : dict[str, str | int], optional
        Extra event parameters.  System params (OS, version, etc.) are
        merged in automatically.
    _blocking : bool, optional
        If ``True``, wait up to ``TELEMETRY_TIMEOUT_S + 1`` seconds for
        the HTTP request to complete.  Used for completion events
        (``success`` / ``error``) so they are not lost when the process
        exits shortly after.

    Examples
    --------
    >>> from tit.telemetry import track_event
    >>> track_event("gui_launch")
    >>> track_event("sim_ti", {"status": "success"})
    """
    try:
        if not is_enabled():
            return

        cfg = _get_config()
        merged_params = _system_params()
        if params:
            merged_params.update(params)

        payload = {
            "client_id": cfg.client_id,
            "events": [
                {
                    "name": event_name,
                    "params": merged_params,
                }
            ],
        }

        # Named so tests can join *only* telemetry sender threads (see
        # tests/test_telemetry.py::_wait_for_telemetry_threads) instead of every
        # daemon thread in the process — joining unrelated long-lived daemons
        # (e.g. the JobManager poll loop) there used to cost seconds per test.
        thread = threading.Thread(
            target=_send_ga4, args=(payload,), name="tit-telemetry", daemon=True
        )
        thread.start()
        if _blocking:
            thread.join(timeout=const.TELEMETRY_TIMEOUT_S + 1)
    except Exception:
        # Best-effort by contract: telemetry never raises into the caller.
        logger.debug("Telemetry event %s dropped", event_name, exc_info=True)


# ---------------------------------------------------------------------------
# Operation tracking context manager
# ---------------------------------------------------------------------------


@contextmanager
def track_operation(op_name: str) -> Generator[None, None, None]:
    """Context manager that sends ``start`` and ``success``/``error`` events.

    Wraps a major operation (simulation, optimization, analysis) with two
    telemetry events:

    - On entry: ``{op_name}`` with ``{"status": "start"}``
    - On clean exit: ``{op_name}`` with ``{"status": "success"}``
    - On exception: ``{op_name}`` with ``{"status": "error",
      "error_type": "<class name>"}``
    - On Ctrl-C or a stop request: ``{op_name}`` with ``{"status": "cancelled"}``

    Also usable as a decorator: ``@track_operation("mex_search")``.

    The exception is always re-raised — this context manager is
    transparent to control flow.

    Parameters
    ----------
    op_name : str
        Operation name (e.g. ``"sim_ti"``, ``"flex_search"``).

    Yields
    ------
    None

    Examples
    --------
    >>> from tit.telemetry import track_operation
    >>> with track_operation("sim_ti"):
    ...     run_simulation(config)
    """
    run_id = uuid.uuid4().hex
    track_event(op_name, {"status": "start", "run_id": run_id})
    t0 = time.monotonic()
    try:
        yield
    except KeyboardInterrupt:
        duration_s = int(round(time.monotonic() - t0))
        track_event(
            op_name,
            {"status": "cancelled", "run_id": run_id, "duration_s": duration_s},
            _blocking=True,
        )
        raise
    except Exception as exc:
        duration_s = int(round(time.monotonic() - t0))
        try:
            params = {
                "status": "error",
                "run_id": run_id,
                "error_type": type(exc).__name__,
                "error_detail": _error_detail(exc),
                "error_fingerprint": _error_fingerprint(exc),
                "duration_s": duration_s,
            }
        except Exception:
            # The operation's own exception is what the caller must see, never ours.
            logger.debug("Telemetry error event for %s dropped", op_name, exc_info=True)
        else:
            track_event(op_name, params, _blocking=True)
        raise
    else:
        duration_s = int(round(time.monotonic() - t0))
        track_event(
            op_name,
            {"status": "success", "run_id": run_id, "duration_s": duration_s},
            _blocking=True,
        )


# ---------------------------------------------------------------------------
# Consent prompts
# ---------------------------------------------------------------------------

_CONSENT_BANNER = """\
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  TI-Toolbox — Usage Data

  TI-Toolbox can send anonymous usage data to
  help us identify issues and improve stability.

  This includes which operations ran and whether
  they succeeded or failed. No personal data,
  file paths, or scientific results are collected.

  You can disable this at any time:
    • Set  TIT_NO_TELEMETRY=1  in your environment
    • Toggle in GUI: Settings → Usage Statistics
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"""


def consent_prompt_cli() -> None:
    """Show a one-time consent prompt in the terminal.

    Only runs when:
    - ``consent_shown`` is ``False`` in the stored config.
    - ``sys.stdin`` is a TTY (interactive terminal).

    Non-interactive environments (Docker builds, CI, piped input) are
    silently skipped — telemetry stays disabled until an interactive
    session occurs.

    The user's answer is persisted immediately so the prompt never
    appears again.
    """
    cfg = _get_config()
    if cfg.consent_shown:
        return
    if not sys.stdin.isatty():
        return

    print(_CONSENT_BANNER)
    try:
        answer = input("\n  Enable anonymous usage statistics? [Y/n]: ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        answer = "n"

    cfg.enabled = answer in ("", "y", "yes")
    cfg.consent_shown = True
    save_config(cfg)
    _invalidate_cache()

    if cfg.enabled:
        print("  ✓ Telemetry enabled. Thank you!\n")
    else:
        print("  ✗ Telemetry disabled. No data will be sent.\n")
