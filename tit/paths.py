#!/usr/bin/env simnibs_python
# -*- coding: utf-8 -*-

"""BIDS-compliant path management for TI-Toolbox.

Provides a singleton :class:`PathManager` that resolves all file and
directory paths within a BIDS-structured TI-Toolbox project.  Paths cover
subject anatomical data, SimNIBS derivatives, FastSurfer outputs, analysis
results, and optimization runs.

Public API
----------
PathManager
    Central path resolver — instantiated as a singleton via
    :func:`get_path_manager`.
get_path_manager
    Return (and optionally initialise) the global ``PathManager`` singleton.
reset_path_manager
    Destroy the singleton so the next call creates a fresh instance.

Examples
--------
>>> from tit.paths import get_path_manager
>>> pm = get_path_manager("/data/project")  # doctest: +SKIP
>>> pm.list_simnibs_subjects()  # doctest: +SKIP
['001', '002']
>>> pm.m2m("001")  # doctest: +SKIP
'/data/project/derivatives/SimNIBS/sub-001/m2m_001'

See Also
--------
tit.constants : Project-wide constants used for directory/file names.
"""

import hashlib
import logging
import os
import re
from typing import TYPE_CHECKING

from . import constants as const

if TYPE_CHECKING:
    from pathlib import Path

_log = logging.getLogger(__name__)


def natural_key(text: str) -> list[int | str]:
    """Sort key: ``sub-2`` before ``sub-10`` (digits compared numerically)."""
    return [int(c) if c.isdigit() else c.lower() for c in re.split("([0-9]+)", text)]


# ============================================================================
# PACKAGE RESOURCES (N0.6 spike -- docs/dev/DECISIONS.md § 2026-09-03 (One Docker image and a real development loop))
# ============================================================================
#
# Distinct from everything else in this module: PathManager resolves *project* directories
# (BIDS data a user points the app at); the two functions below resolve the *package*
# resources/ tree (atlases, EEG net coordinate files, electrode templates) tit's own code
# reads at runtime -- previously hard-coded as the container's absolute
# "/ti-toolbox/resources/..." path in a handful of call sites (tit/tools/montage_visualizer.py,
# tit/atlas/constants.py, tit/blender/montage_publication.py), which only ever existed inside
# the Docker image, never on a bare host.


def resolve_resources_dir() -> str:
    """Resolve the ``resources/`` directory tit's resource-bearing modules read from.

    Resolution order, first match wins:

    1. ``TIT_RESOURCES_DIR`` env var, if set and an existing directory -- the override a
       native (non-Docker) launcher or a packaged install can set explicitly. This is also
       the *only* way to point at resources/ from a wheel install today: a wheel only ships
       the ``tit`` package itself (``pyproject.toml``'s
       ``[tool.setuptools.packages.find] include = ["tit*"]`` excludes the top-level
       ``resources/`` tree entirely), so a packaged app with no override and no
       ``/ti-toolbox`` present has no resources/ directory to find -- moving these files
       inside the package and reading them via ``importlib.resources`` is the real fix,
       tracked as an N1 follow-up, not attempted here.
    2. ``/ti-toolbox/resources`` -- the Docker image's own layout (the container copies the
       checkout to ``/ti-toolbox``); kept working unchanged for the existing container path.
    3. ``<repo_root>/resources`` -- checkout-relative, ``repo_root`` being two levels above
       this file (``tit/paths.py`` -> ``tit/`` -> repo root). What a native run from a git
       checkout has on disk today. Returned even when it doesn't exist, so callers get a
       stable, informative path for error messages instead of ``None``.

    Examples
    --------
    >>> resolve_resources_dir()  # doctest: +SKIP
    '/Users/.../TI-toolbox/resources'
    """
    env_dir = os.environ.get("TIT_RESOURCES_DIR")
    if env_dir and os.path.isdir(env_dir):
        return env_dir
    container_dir = "/ti-toolbox/resources"
    if os.path.isdir(container_dir):
        return container_dir
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(repo_root, "resources")


def resolve_resource_path(*parts: str) -> str:
    """``resolve_resources_dir()`` joined with *parts*.

    Examples
    --------
    >>> resolve_resource_path("amv", "GSN-256.csv")  # doctest: +SKIP
    '/Users/.../TI-toolbox/resources/amv/GSN-256.csv'
    """
    return os.path.join(resolve_resources_dir(), *parts)


#: The subject-id grammar, enforced everywhere a subject id becomes a path component.
#:
#: BIDS labels are alphanumeric only; this is deliberately one notch wider (``_`` and ``-``,
#: which existing TI-Toolbox projects use) and matches ``tit.catalog.is_safe_name``, the rule
#: already applied to every other user-supplied filename component. What it excludes is the
#: point: path separators, ``..``, NUL, whitespace and a leading punctuation character. A
#: subject id of ``../../../outside`` used to build ``<project>/sub-../../../outside/anat``
#: and `tit.pre.utils.ensure_subject_dirs` then created it, outside the project entirely.
SUBJECT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


def is_valid_subject_id(sid: object) -> bool:
    """``True`` if *sid* may be used as a ``sub-<id>`` path component.

    An id that already carries the prefix is not one: it would name ``sub-sub-<id>``.
    """
    return (
        isinstance(sid, str)
        and bool(SUBJECT_ID_RE.match(sid))
        and not sid.startswith(const.PREFIX_SUBJECT)
    )


def validate_subject_id(sid: object) -> str:
    """Return *sid* unchanged, or raise ``ValueError`` naming the rule it broke.

    Called by every :class:`PathManager` accessor that puts a subject id in a path, so a
    traversal cannot reach the filesystem however it entered the process — an API body, a
    config file, or a script argument.
    """
    if not is_valid_subject_id(sid):
        if isinstance(sid, str) and sid.startswith(const.PREFIX_SUBJECT):
            raise ValueError(
                f"invalid subject id {sid!r}: leave out the 'sub-' prefix, write "
                f"{sid.removeprefix(const.PREFIX_SUBJECT)!r}"
            )
        raise ValueError(
            f"invalid subject id {sid!r}: letters, digits, '_' and '-' only, "
            f"starting with a letter or digit, at most 64 characters"
        )
    return sid  # type: ignore[return-value]


def is_within(root: str, path: str) -> bool:
    """``True`` if *path* resolves inside *root* (containment check for created directories)."""
    root_real = os.path.realpath(root)
    candidate = os.path.realpath(path)
    return candidate == root_real or candidate.startswith(
        root_real.rstrip(os.sep) + os.sep
    )


#: Names operating systems and file servers write into folders on their own, compared
#: case-insensitively (Windows and default macOS volumes are case-insensitive). Dot-names
#: and ``~$`` Office lock files are matched by prefix in :func:`is_junk`.
_JUNK_NAMES = frozenset(
    {
        "icon\r",  # macOS custom folder icon
        "__macosx",  # macOS resource forks inside a zip
        "network trash folder",  # macOS AFP server
        "temporary items",  # macOS AFP server
        "thumbs.db",  # Windows thumbnail cache
        "ehthumbs.db",  # Windows Media Center
        "ehthumbs_vista.db",
        "desktop.ini",  # Windows folder settings
        "$recycle.bin",  # Windows recycle bin on a removable drive
        "system volume information",  # Windows volume metadata
        "@eadir",  # Synology NAS thumbnails
    }
)


def is_junk(name: str) -> bool:
    """``True`` for a file the OS wrote, not the user, which nothing the app reads or shows includes.

    Any dot-name -- Finder's ``.DS_Store``, the ``._<name>`` AppleDouble files macOS writes
    beside every file on a network share, exFAT drive or Docker bind mount, ``.Spotlight-V100``,
    ``.Trashes``, ``.fseventsd``, Linux ``.Trash-1000``, ``.nfs*``, ``.fuse_hidden*``, and
    dot-folders such as ``.git`` -- plus ``~$`` Office lock files and :data:`_JUNK_NAMES`.
    Editor backups (``*~``) are not matched: they can be real user files. *name* is one
    path component, not a path.
    """
    return name.startswith((".", "~$")) or name.lower() in _JUNK_NAMES


def iter_real(directory: str | os.PathLike[str]) -> "list[Path]":
    """The entries of *directory* that are not :func:`is_junk`, sorted by name."""
    from pathlib import Path

    return sorted(p for p in Path(directory).iterdir() if not is_junk(p.name))


def has_real_entries(directory: str | os.PathLike[str]) -> bool:
    """``True`` if *directory* holds anything but :func:`is_junk` entries.

    A folder holding only ``.DS_Store`` or ``Thumbs.db`` counts as empty. One that
    cannot be read counts as holding something: callers hide or replace empty folders.
    """
    try:
        with os.scandir(directory) as entries:
            return any(not is_junk(entry.name) for entry in entries)
    except PermissionError:
        return True


#: The grammar of every other user-supplied name that becomes one path component:
#: simulation, run, montage, ROI, atlas, EEG net, notebook and scene names. Wider than :data:`SUBJECT_ID_RE` -- a dot is allowed inside, so
#: ``EEG10-10_Cutini_2011.csv`` and ``MNI_Glasser_HCP_v1.0`` pass, and so is an inner
#: space, because v2 wrote flex runs and EEG nets with spaces in their names and those
#: projects must keep opening -- but a name can never start with a dot or a space (no
#: hidden files, no ``..``), never contain a separator, NUL, tab or newline, and is
#: capped at 128 characters. New names created through the API are held to the
#: stricter ``tit.catalog.is_safe_name``.
NAME_RE = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9._ -]{0,127}$")
#: A run of characters :data:`NAME_RE` never allows; an atlas label carrying them is
#: rewritten before it becomes part of an analysis folder name.
_NAME_UNSAFE = re.compile(r"[^A-Za-z0-9._ -]+")


def is_valid_name(value: object) -> bool:
    """``True`` if *value* may be used as a single path component."""
    # fullmatch, not match: ``$`` also matches before a trailing newline, so ``"x\n"`` passed.
    return (
        isinstance(value, str) and bool(NAME_RE.fullmatch(value)) and ".." not in value
    )


def validate_name(value: object, what: str = "name") -> str:
    """Return *value* unchanged, or raise ``ValueError`` naming the rule it broke.

    *what* names the field in the message (``"simulation"``, ``"montage"``, ...).
    This is the allowlist half of the sanitizer contract (see
    ``dev/security/SECURITY_MASTER_DOCUMENT.md``); :func:`resolve_under` is the
    containment half, applied where the component becomes a path.
    """
    if not is_valid_name(value):
        raise ValueError(
            f"invalid {what} {value!r}: letters, digits, '.', '_', '-' and inner "
            f"spaces only, not starting with '.', at most 128 characters"
        )
    return value  # type: ignore[return-value]


def eeg_net_stem(net: str) -> str:
    """EEG net *net* without ``.csv``: the form leadfield and mapping file names carry."""
    return net[:-4] if net.lower().endswith(".csv") else net


def eeg_net_file(net: str) -> str:
    """EEG net *net* with ``.csv``: its file name in ``eeg_positions/``.

    The one rule by which every config takes a net with or without the suffix.
    """
    return net if net.lower().endswith(".csv") else f"{net}.csv"


def missing_dti_tensor(m2m_dir: str, conductivity: object) -> str | None:
    """The DTI tensor path if model *conductivity* reads one and *m2m_dir* has none.

    SimNIBS stops at the first solve without it, after the job has started.
    """
    if conductivity not in const.CONDUCTIVITY_MODELS[1:]:
        return None
    tensor = os.path.join(m2m_dir, const.FILE_DTI_TENSOR)
    return None if os.path.isfile(tensor) else tensor


def resolve_under(root: str, *parts: str) -> str:
    """Join *parts* under *root* and return the path, or raise if it escapes *root*.

    The lexical half of the sanitizer contract: the normalised join must start
    with ``<root>/``, so ``..``, an absolute part and an empty result are all
    refused. Pure string work, no filesystem access, which is why every
    :class:`PathManager` accessor can afford it. Symlinks are not followed here:
    a subject directory linked from another disk keeps resolving for scripts,
    and it is :func:`resolve_within` -- at the I/O boundary -- that decides
    whether the link may be read.

    Raises ``ValueError``, the same class :func:`validate_subject_id` and
    :func:`validate_name` raise, so one ``except ValueError`` at a route
    boundary covers all three.

    Examples
    --------
    >>> resolve_under("/p", "derivatives", "sub-01")
    '/p/derivatives/sub-01'
    >>> resolve_under("/p", "../etc/passwd")
    Traceback (most recent call last):
    ValueError: path '/etc/passwd' escapes '/p'
    """
    root_norm = os.path.normpath(root)
    candidate = os.path.normpath(os.path.join(root_norm, *parts))
    if not candidate.startswith(root_norm.rstrip(os.sep) + os.sep):
        raise ValueError(f"path {candidate!r} escapes {root_norm!r}")
    return candidate


def resolve_within(jail: str, path: str) -> str:
    """*path* with symlinks resolved, or raise if it then lies outside *jail*.

    The physical half of the sanitizer contract, applied right before a read,
    listing or write: ``realpath(path)`` must start with ``realpath(jail)/``.
    A symlink planted inside the project therefore cannot lead outside it,
    while a project-local link (a run directory linked from elsewhere in the
    same project) still works. The value returned is the resolved path, so
    what is checked is exactly what is opened. Equal to :func:`is_within` in
    what it accepts, but it returns the path and raises ``ValueError``.

    Examples
    --------
    >>> resolve_within("/p", "/p/derivatives/x")  # doctest: +SKIP
    '/p/derivatives/x'
    """
    jail_real = os.path.realpath(jail)
    resolved = os.path.realpath(path)
    if not resolved.startswith(jail_real.rstrip(os.sep) + os.sep):
        raise ValueError(f"path {path!r} resolves outside {jail_real!r}")
    return resolved


def resolve_leaf_within(jail: str, path: str) -> str:
    """*path* with its parent resolved and its leaf kept, or raise if either escapes *jail*.

    For writes and deletes: :func:`resolve_within` follows the leaf, so
    replacing or unlinking what it returns would touch the *target* of a
    planted link instead of the link itself. This form resolves only the
    parent, keeps the leaf's own name, and checks both the entry and what the
    leaf points at, so the caller replaces or unlinks the alias -- never the
    file behind it.
    """
    jail_real = os.path.realpath(jail)
    parent = os.path.realpath(os.path.dirname(path))
    entry = os.path.normpath(os.path.join(parent, os.path.basename(path)))
    if not entry.startswith(jail_real.rstrip(os.sep) + os.sep):
        raise ValueError(f"path {path!r} resolves outside {jail_real!r}")
    resolve_within(jail_real, entry)
    return entry


# ============================================================================
# THE PROJECT DOT-DIRECTORY  (docs/dev/DECISIONS.md § 2026-09-17)
# ============================================================================
#
# Everything the toolbox can rebuild from the project's own data lives under one
# hidden directory at the project root, so what a user sees in their project is
# only their data and their results.

#: The one hidden directory TI-Toolbox writes regenerable state into.
DOT_DIR_NAME = ".ti-toolbox"

#: What ``.bidsignore`` must list so bids-validator ignores the whole tree.
DOT_BIDSIGNORE_LINE = ".ti-toolbox/"

_DOT_README = """\
This directory is TI-Toolbox scratch space.

Everything under cache/ is regenerable from the project's own data:

  cache/scene/sub-<id>/   surface payloads the viewer panes stream (.tvsc/.gii)
  cache/masks/sub-<id>/   ROI masks warped into subject space for the optimizer
  cache/stats/            per-volume intensity statistics for viewer windowing
  cache/storage/          the project disk-usage scan shown on the Overview page

Deleting this directory is safe at any time; the next run rebuilds what it
needs. Nothing here is a scientific output, and nothing here is BIDS.
"""

#: ``(legacy path relative to the project, new path relative to the project)``.
#: Migrated by renaming on first access -- a rename within one filesystem is
#: instant whatever the directory holds, so no cache is ever rebuilt needlessly.
#: Per-subject prepared-mask directories are migrated separately, by
#: :func:`migrate_legacy_caches`, because their legacy home is inside ``m2m_*``.
LEGACY_CACHE_MOVES: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = (
    (
        ("derivatives", "ti-toolbox", "scene_cache"),
        (DOT_DIR_NAME, "cache", "scene"),
    ),
    (
        ("code", "ti-toolbox", "viewer", "cache"),
        (DOT_DIR_NAME, "cache", "stats"),
    ),
    (
        ("code", "ti-toolbox", "cache"),
        (DOT_DIR_NAME, "cache", "storage"),
    ),
)

#: Projects whose legacy caches have already been looked at in this process.
_MIGRATED: set[str] = set()


def dot_dir(project_dir: str) -> str:
    """``<project>/.ti-toolbox`` (not created)."""
    return os.path.join(project_dir, DOT_DIR_NAME)


def cache_dir(project_dir: str, *parts: str) -> str:
    """``<project>/.ti-toolbox/cache/<parts...>`` (not created)."""
    for part in parts:
        if not part or part in (".", "..") or "/" in part or "\\" in part:
            raise ValueError(f"invalid cache path component: {part!r}")
    return os.path.join(dot_dir(project_dir), "cache", *parts)


def scene_cache_dir_for(project_dir: str, sid: str) -> str:
    """``<project>/.ti-toolbox/cache/scene/sub-<id>/`` (not created)."""
    return cache_dir(project_dir, "scene", f"sub-{validate_subject_id(sid)}")


def ensure_bidsignore(project_dir: str) -> None:
    """Append :data:`DOT_BIDSIGNORE_LINE` to the project's ``.bidsignore`` once.

    Idempotent, and never rewrites a line a user put there by hand. A failure
    (read-only project, for instance) is swallowed: the only consequence is a
    bids-validator warning, and refusing to serve a scene over it would be worse.
    """
    target = os.path.join(project_dir, ".bidsignore")
    try:
        with open(target, encoding="utf-8") as fh:
            existing = fh.read().splitlines()
    except OSError:
        existing = []
    if DOT_BIDSIGNORE_LINE in existing:
        return
    lines = [*existing, DOT_BIDSIGNORE_LINE] if existing else [DOT_BIDSIGNORE_LINE]
    try:
        with open(target, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
    except OSError:
        pass


def migrate_legacy_caches(project_dir: str) -> list[tuple[str, str]]:
    """Move pre-``.ti-toolbox`` cache locations into the dot-directory.

    Each move is a plain rename, and only ever when the destination does not
    exist yet, so a half-migrated project can never overwrite a fresh cache. A
    rename that fails (cross-device, permissions, another process mid-move) is
    ignored: the legacy directory is then simply left where it is and the new
    cache is rebuilt, which costs time but never correctness.

    Returns the ``(old, new)`` pairs actually moved -- for tests and logging.
    """
    moved: list[tuple[str, str]] = []
    pairs = [
        (os.path.join(project_dir, *old), os.path.join(project_dir, *new))
        for old, new in LEGACY_CACHE_MOVES
    ]
    simnibs_dir = os.path.join(project_dir, "derivatives", "SimNIBS")
    try:
        subjects = sorted(os.listdir(simnibs_dir))
    except OSError:
        subjects = []
    for entry in subjects:
        if not entry.startswith("sub-") or not is_valid_subject_id(entry[4:]):
            continue
        sid = entry[4:]
        pairs.append(
            (
                os.path.join(simnibs_dir, entry, f"m2m_{sid}", "masks", ".prepared"),
                cache_dir(project_dir, "masks", entry),
            )
        )
    for old, new in pairs:
        if not os.path.exists(old) or os.path.exists(new):
            continue
        try:
            os.makedirs(os.path.dirname(new), exist_ok=True)
            os.rename(old, new)
        except OSError:
            continue
        moved.append((old, new))
    return moved


def ensure_cache_dir(project_dir: str, *parts: str) -> str:
    """Create ``<project>/.ti-toolbox/cache/<parts...>`` and return it.

    The first call for a project also migrates the legacy cache locations,
    drops the README that says the tree is disposable, and lists the
    dot-directory in ``.bidsignore``.
    """
    target = cache_dir(project_dir, *parts)
    if project_dir not in _MIGRATED:
        _MIGRATED.add(project_dir)
        migrate_legacy_caches(project_dir)
        try:
            os.makedirs(dot_dir(project_dir), exist_ok=True)
            readme = os.path.join(dot_dir(project_dir), "README")
            if not os.path.exists(readme):
                with open(readme, "w", encoding="utf-8") as fh:
                    fh.write(_DOT_README)
        except OSError:
            pass
        ensure_bidsignore(project_dir)
    os.makedirs(target, exist_ok=True)
    return target


class PathManager:
    """BIDS-compliant path resolution for TI-Toolbox projects.

    Provides methods to resolve file and directory paths within a
    BIDS-structured project, including subject anatomical data, SimNIBS
    derivatives, FastSurfer outputs, optimization runs, and analysis results.

    The project directory can be set explicitly or auto-detected from the
    ``PROJECT_DIR`` / ``PROJECT_DIR_NAME`` environment variables (useful
    inside Docker containers).

    Parameters
    ----------
    project_dir : str or None, optional
        Root directory of the BIDS project.  If *None*, the directory is
        auto-detected from environment variables on first access.

    Attributes
    ----------
    project_dir : str or None
        Resolved project root, or *None* if not yet set / detected.
    project_dir_name : str or None
        Basename of :attr:`project_dir`.

    See Also
    --------
    get_path_manager : Obtain the global singleton instance.
    reset_path_manager : Destroy the singleton for testing or re-init.
    """

    def __init__(self, project_dir: str | None = None):
        self._project_dir: str | None = None
        if project_dir:
            self.project_dir = project_dir

    # ------------------------------------------------------------------
    # Core properties
    # ------------------------------------------------------------------

    @property
    def project_dir(self) -> str | None:
        """Project root directory, auto-detected from environment if unset."""
        if self._project_dir is None:
            project_dir = os.environ.get(const.ENV_PROJECT_DIR)
            if project_dir and os.path.isdir(project_dir):
                self._project_dir = project_dir
            if self._project_dir is None:
                project_dir_name = os.environ.get(const.ENV_PROJECT_DIR_NAME)
                if project_dir_name:
                    mnt_path = os.path.join(const.DOCKER_MOUNT_PREFIX, project_dir_name)
                    if os.path.isdir(mnt_path):
                        self._project_dir = mnt_path
        return self._project_dir

    @project_dir.setter
    def project_dir(self, path: str) -> None:
        if not os.path.isdir(path):
            raise ValueError(f"Project directory does not exist: {path}")
        self._project_dir = path

    @property
    def project_dir_name(self) -> str | None:
        """Basename of :attr:`project_dir`, or the ``PROJECT_DIR_NAME`` env var."""
        if self._project_dir:
            return os.path.basename(self._project_dir)
        return os.environ.get(const.ENV_PROJECT_DIR_NAME)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _root(self) -> str:
        """Return project_dir or raise if unset."""
        root = self.project_dir
        if root is None:
            raise RuntimeError("Project directory not set")
        return root

    def _under(self, root: str, *parts: str) -> str:
        """:func:`resolve_under`; every accessor that places a user name joins through it."""
        return resolve_under(root, *parts)

    # ------------------------------------------------------------------
    # Project-level paths (zero args)
    # ------------------------------------------------------------------

    def derivatives(self) -> str:
        """Path to ``<project>/derivatives/``."""
        return os.path.join(self._root(), "derivatives")

    def sourcedata(self) -> str:
        """Path to ``<project>/sourcedata/``."""
        return os.path.join(self._root(), "sourcedata")

    def simnibs(self) -> str:
        """Path to ``<project>/derivatives/SimNIBS/``."""
        return os.path.join(self._root(), "derivatives", "SimNIBS")

    def fastsurfer(self) -> str:
        """Path to ``<project>/derivatives/fastsurfer/``."""
        return os.path.join(self._root(), "derivatives", "fastsurfer")

    def freesurfer(self) -> str:
        """Path to ``<project>/derivatives/freesurfer/`` (legacy, read-only).

        TI-Toolbox no longer writes here -- FastSurfer ``--seg_only``
        replaced ``recon-all`` -- but every atlas reader still discovers
        existing ``recon-all`` output so projects processed with older
        releases keep working.
        """
        return os.path.join(self._root(), "derivatives", "freesurfer")

    def ti_toolbox(self) -> str:
        """Path to ``<project>/derivatives/ti-toolbox/``."""
        return os.path.join(self._root(), "derivatives", "ti-toolbox")

    def config_dir(self) -> str:
        """Path to ``<project>/code/ti-toolbox/config/``."""
        return os.path.join(self._root(), "code", "ti-toolbox", "config")

    def custom_eeg_caps(self) -> str:
        """Path to ``<project>/code/ti-toolbox/eeg_caps/`` (the project's own MNI caps)."""
        return os.path.join(self._root(), "code", "ti-toolbox", "eeg_caps")

    def jobs_dir(self) -> str:
        """Path to ``<project>/code/ti-toolbox/jobs/`` (job server state)."""
        return os.path.join(self._root(), "code", "ti-toolbox", "jobs")

    # ------------------------------------------------------------------
    # The dot-directory: regenerable caches, one place, hidden
    # ------------------------------------------------------------------

    def dot_dir(self) -> str:
        """Path to ``<project>/.ti-toolbox/`` (not created)."""
        return dot_dir(self._root())

    def cache(self, *parts: str) -> str:
        """Path to ``<project>/.ti-toolbox/cache/<parts...>`` (not created)."""
        return cache_dir(self._root(), *parts)

    def ensure_cache(self, *parts: str) -> str:
        """Create and return a cache directory, migrating legacy locations once."""
        return ensure_cache_dir(self._root(), *parts)

    def viewer_stats_cache(self) -> str:
        """Path to the viewer's per-volume statistics sidecars (``cache/stats/``)."""
        return self.cache("stats")

    def storage_cache(self) -> str:
        """Path to the project disk-usage scan (``cache/storage/storage.json``)."""
        return os.path.join(self.cache("storage"), "storage.json")

    def montage_config(self) -> str:
        """Path to the ``montage_list.json`` configuration file."""
        return os.path.join(self.config_dir(), "montage_list.json")

    def project_status(self) -> str:
        """Path to the ``project_status.json`` file."""
        return os.path.join(self.config_dir(), "project_status.json")

    @staticmethod
    def user_config_dir() -> str:
        """Path to the user-level config directory.

        Returns the directory that persists across projects and container
        restarts.  Inside Docker this is ``/root/.config/ti-toolbox``
        (mounted from the host by the Electron launcher).  Outside Docker
        the platform-native config directory is used:

        - **macOS**: ``~/.config/ti-toolbox``
        - **Linux**: ``$XDG_CONFIG_HOME/ti-toolbox`` (default ``~/.config``)
        - **Windows**: ``%APPDATA%/ti-toolbox``

        The directory is created if it does not exist.

        Returns
        -------
        str
            Absolute path to the user config directory.
        """
        import platform as _platform

        def _usable_dir(path: str | None) -> str | None:
            if not path:
                return None
            try:
                os.makedirs(path, exist_ok=True)
            except OSError:
                return None
            return path if os.path.isdir(path) else None

        # Inside Docker the Electron launcher mounts the host config here.
        # Prefer the in-container mount when present; TIT_USER_CONFIG is a
        # host-side path used by docker-compose and may not exist in-container.
        docker_path = _usable_dir(const.USER_CONFIG_CONTAINER_PATH)
        if docker_path:
            return docker_path

        # Explicit override for non-standard/container-less launches.
        env_path = _usable_dir(os.environ.get("TIT_USER_CONFIG"))
        if env_path:
            return env_path

        # Outside Docker: platform-native paths
        system = _platform.system()
        if system == "Darwin":
            # Use ~/.config (NOT ~/Library/Application Support which is
            # Electron's userData dir).  Matches env.js getUserConfigDir().
            base = os.path.join(os.path.expanduser("~"), ".config")
        elif system == "Windows":
            base = os.environ.get(
                "APPDATA", os.path.join(os.path.expanduser("~"), "AppData", "Roaming")
            )
        else:  # Linux / other
            base = os.environ.get(
                "XDG_CONFIG_HOME", os.path.join(os.path.expanduser("~"), ".config")
            )

        config_dir = os.path.join(base, "ti-toolbox")
        os.makedirs(config_dir, exist_ok=True)
        return config_dir

    def reports(self) -> str:
        """Path to ``<project>/derivatives/ti-toolbox/reports/``."""
        return os.path.join(self.ti_toolbox(), "reports")

    def stats_output(self, analysis_type: str, analysis_name: str) -> str:
        """Path to a specific statistics output directory.

        Parameters
        ----------
        analysis_type : str
            Type of statistical analysis (e.g., ``"permutation"``).
        analysis_name : str
            Name of the analysis run.

        Returns
        -------
        str
            Absolute path to the output directory.
        """
        return self._under(
            self.ti_toolbox(),
            "stats",
            validate_name(analysis_type, "analysis type"),
            validate_name(analysis_name, "analysis name"),
        )

    def group_analysis(self, name: str) -> str:
        """Path to ``<project>/derivatives/ti-toolbox/group_analysis/<name>/``.

        One directory per group analyzer run (summary CSV, comparison plot, log); the
        Results page lists this folder's subdirectories as group analyses.
        """
        return self._under(
            self.ti_toolbox(),
            "group_analysis",
            validate_name(name, "group analysis name"),
        )

    def qsiprep(self) -> str:
        """Path to ``<project>/derivatives/qsiprep/``."""
        return os.path.join(self._root(), "derivatives", "qsiprep")

    def qsirecon(self) -> str:
        """Path to ``<project>/derivatives/qsirecon/``."""
        return os.path.join(self._root(), "derivatives", "qsirecon")

    # ------------------------------------------------------------------
    # Subject-level paths (sid: str)
    # ------------------------------------------------------------------

    def sub(self, sid: str) -> str:
        """Path to ``derivatives/SimNIBS/sub-{sid}/``.

        Parameters
        ----------
        sid : str
            Subject identifier (without ``sub-`` prefix).

        Returns
        -------
        str
            Absolute path to the subject's SimNIBS directory.
        """
        return self._under(self.simnibs(), f"sub-{validate_subject_id(sid)}")

    def m2m(self, sid: str) -> str:
        """Path to the ``m2m_{sid}`` head-model directory for *sid*."""
        return self._under(self.sub(sid), f"m2m_{sid}")

    def eeg_positions(self, sid: str) -> str:
        """Path to the EEG electrode-position directory for *sid*."""
        return os.path.join(self.m2m(sid), "eeg_positions")

    def rois(self, sid: str) -> str:
        """Path to the ROI directory for *sid*."""
        return os.path.join(self.m2m(sid), "ROIs")

    def masks(self, sid: str) -> str:
        """Path to the user-supplied custom mask directory for *sid*.

        Any integer label volume placed here (``*.nii.gz``/``*.nii``/``*.mgz``,
        in the subject space ``m2m_{sid}`` was built from) is auto-discovered as
        a targetable volume atlas by the optimiser ROI pickers.
        """
        return os.path.join(self.m2m(sid), "masks")

    def t1(self, sid: str) -> str:
        """Path to the T1-weighted NIfTI image for *sid*."""
        return os.path.join(self.m2m(sid), "T1.nii.gz")

    def segmentation(self, sid: str) -> str:
        """Path to the segmentation directory for *sid*."""
        return os.path.join(self.m2m(sid), "segmentation")

    def tissue_labeling(self, sid: str) -> str:
        """Path to the tissue labeling NIfTI for *sid*."""
        return os.path.join(self.segmentation(sid), "labeling.nii.gz")

    def leadfields(self, sid: str) -> str:
        """Path to the leadfields directory for *sid*."""
        return os.path.join(self.sub(sid), "leadfields")

    def forward(self, sid: str) -> str:
        """Path to the EEG source-forward directory for *sid*.

        Holds the MNE forward solution, source space, head<->MRI transform,
        fsaverage morph, and the point-electrode leadfield they derive from
        (``derivatives/SimNIBS/sub-{sid}/forward/``).  Distinct from
        :meth:`leadfields`, which the optimizer uses for modeled-electrode
        stimulation leadfields.
        """
        return os.path.join(self.sub(sid), "forward")

    def tractography(self, sid: str) -> str:
        """Path to ``derivatives/SimNIBS/sub-{sid}/tractography/``.

        Holds the whole-brain tractogram (``tractogram.trx``, m2m T1 world RAS mm),
        its ``qc.json`` and the network files :mod:`tit.tract` writes.
        """
        return os.path.join(self.sub(sid), "tractography")

    def simulations(self, sid: str) -> str:
        """Path to ``Simulations/`` for *sid*."""
        return os.path.join(self.sub(sid), "Simulations")

    def logs(self, sid: str) -> str:
        """Path to per-subject log directory for *sid*."""
        return self._under(self.ti_toolbox(), "logs", f"sub-{validate_subject_id(sid)}")

    def tissue_analysis_output(self, sid: str) -> str:
        """Path to tissue-analysis output directory for *sid*."""
        return self._under(
            self.ti_toolbox(), "tissue_analysis", f"sub-{validate_subject_id(sid)}"
        )

    def bids_subject(self, sid: str) -> str:
        """Path to ``<project>/sub-{sid}/`` (raw BIDS subject root)."""
        return self._under(self._root(), f"sub-{validate_subject_id(sid)}")

    def bids_datatype(self, sid: str, datatype: str) -> str:
        """Path to ``<project>/sub-{sid}/{datatype}/`` for any BIDS datatype."""
        return self._under(self.bids_subject(sid), validate_name(datatype, "datatype"))

    def bids_anat(self, sid: str) -> str:
        """Path to ``<project>/sub-{sid}/anat/``."""
        return self.bids_datatype(sid, "anat")

    def bids_dwi(self, sid: str) -> str:
        """Path to ``<project>/sub-{sid}/dwi/``."""
        return self.bids_datatype(sid, "dwi")

    def sourcedata_subject(self, sid: str) -> str:
        """Path to ``sourcedata/sub-{sid}/``."""
        return self._under(self.sourcedata(), f"sub-{validate_subject_id(sid)}")

    def fastsurfer_subject(self, sid: str) -> str:
        """Path to ``derivatives/fastsurfer/sub-{sid}/``."""
        return self._under(self.fastsurfer(), f"sub-{validate_subject_id(sid)}")

    def fastsurfer_mri(self, sid: str) -> str:
        """Path to ``derivatives/fastsurfer/sub-{sid}/mri/``.

        Holds ``aparc.DKTatlas+aseg.deep.mgz`` (plus the ``.nii.gz`` copy and
        the ``*_labels.txt`` sidecar :mod:`tit.pre.fastsurfer` writes).
        """
        return os.path.join(self.fastsurfer_subject(sid), "mri")

    def freesurfer_subject(self, sid: str) -> str:
        """Path to ``derivatives/freesurfer/sub-{sid}/`` (legacy, read-only)."""
        return self._under(self.freesurfer(), f"sub-{validate_subject_id(sid)}")

    def freesurfer_mri(self, sid: str) -> str:
        """Path to ``derivatives/freesurfer/sub-{sid}/mri/`` (legacy, read-only)."""
        return os.path.join(self.freesurfer_subject(sid), "mri")

    def qsiprep_subject(self, sid: str) -> str:
        """Path to ``derivatives/qsiprep/sub-{sid}/``."""
        return self._under(self.qsiprep(), f"sub-{validate_subject_id(sid)}")

    def qsirecon_subject(self, sid: str) -> str:
        """Path to ``derivatives/qsirecon/sub-{sid}/``."""
        return self._under(self.qsirecon(), f"sub-{validate_subject_id(sid)}")

    def ex_search(self, sid: str) -> str:
        """Path to exhaustive-search results for *sid*."""
        return os.path.join(self.sub(sid), "ex-search")

    def m_ex_search(self, sid: str) -> str:
        """Path to multipolar exhaustive-search results for *sid*."""
        return os.path.join(self.sub(sid), "m-ex-search")

    def flex_search(self, sid: str) -> str:
        """Path to flex-search results for *sid*."""
        return os.path.join(self.sub(sid), "flex-search")

    # ------------------------------------------------------------------
    # Subject + simulation paths
    # ------------------------------------------------------------------

    def simulation(self, sid: str, sim: str) -> str:
        """Path to a named simulation directory for *sid*."""
        return self._under(self.simulations(sid), validate_name(sim, "simulation"))

    def sim_fsaverage(self, sid: str, sim: str) -> str:
        """Path to the fsaverage field projection of a simulation.

        ``derivatives/SimNIBS/sub-{sid}/Simulations/{sim}/fsaverage/`` -- holds
        the ``.msh`` field projection (plus its ``.opt`` and ``.json``) produced by
        :func:`tit.source.project_fields_to_fsaverage`.  Co-located with the
        simulation it derives from (and mirroring SimNIBS's native
        ``map_to_fsavg`` layout), a sibling of ``TI/`` and ``high_Frequency/`` --
        distinct from :meth:`forward`, which is EEG source reconstruction.
        """
        return os.path.join(self.simulation(sid, sim), "fsaverage")

    def sim_fsaverage_fields(self, sid: str, sim: str, spacing: int) -> str:
        """Path to a simulation's fsaverage field projection ``.msh``.

        ``{sim_fsaverage}/sub-{sid}_sim-{sim}_space-fsaverage{spacing}_fields.msh``
        -- written by :func:`tit.source.fsaverage.write_fsaverage_msh`, read by
        :func:`tit.stats.surface.load_group_surface_data`.
        """
        return os.path.join(
            self.sim_fsaverage(sid, sim),
            f"sub-{sid}_sim-{sim}_space-fsaverage{spacing}_fields.msh",
        )

    def sim_tract(self, sid: str, sim: str) -> str:
        """Path to a simulation's tract assessment, ``Simulations/{sim}/tract/``."""
        return os.path.join(self.simulation(sid, sim), "tract")

    def ti_mesh(self, sid: str, sim: str) -> str:
        """Path to the TI mesh file (``{sim}_TI.msh``)."""
        return self._under(self.simulation(sid, sim), "TI", "mesh", f"{sim}_TI.msh")

    def ti_mesh_dir(self, sid: str, sim: str) -> str:
        """Path to the TI mesh directory."""
        return os.path.join(self.simulation(sid, sim), "TI", "mesh")

    def ti_central_surface(self, sid: str, sim: str) -> str:
        """Path to the TI central cortical surface mesh."""
        return self._under(
            self.simulation(sid, sim), "TI", "mesh", "surfaces", f"{sim}_TI_central.msh"
        )

    def mti_central_surface(self, sid: str, sim: str) -> str:
        """Path to the mTI central cortical surface mesh.

        mTI runs write their own central surface under ``mTI/mesh/surfaces/``;
        the ``TI/mesh/surfaces/`` copy is written only by 2-pair TI runs.
        """
        return self._under(
            self.simulation(sid, sim),
            "mTI",
            "mesh",
            "surfaces",
            f"{sim}_mTI_central.msh",
        )

    def mti_mesh_dir(self, sid: str, sim: str) -> str:
        """Path to the mTI mesh directory."""
        return os.path.join(self.simulation(sid, sim), "mTI", "mesh")

    def analysis_dir(self, sid: str, sim: str, space: str) -> str:
        """Path to the analysis directory for a given analysis space.

        Parameters
        ----------
        sid : str
            Subject identifier.
        sim : str
            Simulation name.
        space : str
            Analysis space — ``"mesh"`` or ``"voxel"``.

        Returns
        -------
        str
            Absolute path to ``Analyses/Mesh/`` or ``Analyses/Voxel/``.
        """
        folder = "Mesh" if space.lower() == "mesh" else "Voxel"
        return os.path.join(self.simulation(sid, sim), "Analyses", folder)

    # ------------------------------------------------------------------
    # Subject + run/name paths
    # ------------------------------------------------------------------

    def sourcedata_dicom(self, sid: str, modality: str) -> str:
        """Path to DICOM source data for *sid* and *modality*."""
        return self._under(
            self.sourcedata_subject(sid), validate_name(modality, "modality"), "dicom"
        )

    def ex_search_run(self, sid: str, run: str) -> str:
        """Path to a specific exhaustive-search run directory."""
        return self._under(self.ex_search(sid), validate_name(run, "run"))

    def m_ex_search_run(self, sid: str, run: str) -> str:
        """Path to a specific multipolar exhaustive-search run directory."""
        return self._under(self.m_ex_search(sid), validate_name(run, "run"))

    def flex_search_run(self, sid: str, name: str) -> str:
        """Path to a specific flex-search run directory."""
        return self._under(self.flex_search(sid), validate_name(name, "run"))

    def flex_electrode_positions(self, sid: str, name: str) -> str:
        """Path to ``electrode_positions.json`` for a flex-search run."""
        return os.path.join(self.flex_search_run(sid, name), "electrode_positions.json")

    def flex_manifest(self, sid: str, name: str) -> str:
        """Path to ``flex_meta.json`` for a flex-search run."""
        return os.path.join(self.flex_search_run(sid, name), "flex_meta.json")

    # ------------------------------------------------------------------
    # Utility
    # ------------------------------------------------------------------

    def ensure(self, path: str) -> str:
        """Create a directory (with parents) if it does not exist.

        Parameters
        ----------
        path : str
            Directory path to create.

        Returns
        -------
        str
            The same *path*, for convenient chaining.
        """
        os.makedirs(path, exist_ok=True)
        return path

    # ------------------------------------------------------------------
    # Listing helpers
    # ------------------------------------------------------------------

    def _list_sub_dirs(self, directory: str) -> list[str]:
        """Naturally sorted ids of ``sub-*`` directories directly under *directory*."""
        try:
            entries = os.listdir(directory)
        except OSError:
            return []
        ids = [
            name[len(const.PREFIX_SUBJECT) :]
            for name in entries
            if name.startswith(const.PREFIX_SUBJECT)
            and is_valid_subject_id(name[len(const.PREFIX_SUBJECT) :])
            and os.path.isdir(os.path.join(directory, name))
        ]
        return sorted(ids, key=natural_key)

    def list_bids_subjects(self) -> list[str]:
        """Subject ids with a raw BIDS folder (``<project>/sub-*``), naturally sorted."""
        if not self.project_dir:
            return []
        return self._list_sub_dirs(self.project_dir)

    def list_simnibs_subjects(self) -> list[str]:
        """List subject IDs that have a SimNIBS head-model (m2m) folder.

        Returns
        -------
        list of str
            Naturally sorted subject identifiers (without the ``sub-`` prefix).
            Returns an empty list if the SimNIBS directory does not exist.
        """
        if not self.project_dir:
            return []
        return [
            sid
            for sid in self._list_sub_dirs(self.simnibs())
            if os.path.isdir(self.m2m(sid))
        ]

    def list_simulations(self, sid: str) -> list[str]:
        """List simulation folder names for a subject.

        Parameters
        ----------
        sid : str
            Subject identifier.

        Returns
        -------
        list of str
            Alphabetically sorted names of simulation directories that hold real
            content (empty or junk-only folders are not simulations).  Returns an
            empty list if the ``Simulations/`` directory does not exist.
        """
        sim_root = self.simulations(sid)

        try:
            simulations: list[str] = []
            with os.scandir(sim_root) as it:
                for entry in it:
                    if (
                        entry.is_dir()
                        and not is_junk(entry.name)
                        and has_real_entries(entry.path)
                    ):
                        simulations.append(entry.name)
            simulations.sort()
            return simulations
        except OSError:
            return []

    def list_eeg_caps(self, sid: str) -> list[str]:
        """List EEG cap CSV filenames for a subject.

        Parameters
        ----------
        sid : str
            Subject identifier.

        Returns
        -------
        list of str
            Sorted CSV filenames found in the ``eeg_positions/`` directory.
        """
        eeg_pos_dir = self.eeg_positions(sid) if self.project_dir else None
        if not eeg_pos_dir or not os.path.isdir(eeg_pos_dir):
            return []

        caps = [
            f
            for f in os.listdir(eeg_pos_dir)
            if f.endswith(const.EXT_CSV) and not is_junk(f)
        ]
        caps.sort()
        return caps

    def list_flex_search_runs(self, sid: str) -> list[str]:
        """List flex-search run directories containing result metadata.

        Only directories that contain ``flex_meta.json`` or
        ``electrode_positions.json`` are included, and only those whose name
        passes :func:`is_valid_name`: every reader of a run validates its name,
        so one folder outside the rule (``Thalamus (L)``, which v3.1 let the
        Optimizer create) would otherwise fail the whole listing. Skipped
        names are logged.

        Parameters
        ----------
        sid : str
            Subject identifier.

        Returns
        -------
        list of str
            Sorted run directory names.
        """
        root = self.flex_search(sid) if self.project_dir else None
        if not root or not os.path.isdir(root):
            return []

        try:
            out: list[str] = []
            with os.scandir(root) as it:
                for entry in it:
                    if not entry.is_dir() or is_junk(entry.name):
                        continue
                    if not (
                        os.path.isfile(os.path.join(entry.path, "flex_meta.json"))
                        or os.path.isfile(
                            os.path.join(entry.path, "electrode_positions.json")
                        )
                    ):
                        continue
                    if not is_valid_name(entry.name):
                        _log.warning(
                            "Skipping flex-search run %r of subject %s: the name "
                            "breaks the run-name rule; rename the folder to list it",
                            entry.name,
                            sid,
                        )
                        continue
                    out.append(entry.name)
            out.sort()
            return out
        except OSError:
            return []

    # ------------------------------------------------------------------
    # Analysis naming helpers
    # ------------------------------------------------------------------

    @staticmethod
    def spherical_analysis_name(
        x: float, y: float, z: float, radius: float, coordinate_space: str
    ) -> str:
        """Build a canonical folder name for a spherical ROI analysis.

        Parameters
        ----------
        x, y, z : float
            Centre coordinates of the sphere (mm).
        radius : float
            Sphere radius (mm).
        coordinate_space : str
            ``"MNI"`` or ``"subject"``.

        Returns
        -------
        str
            Folder name, e.g. ``"sphere_x0.00_y0.00_z0.00_r5.0_MNI"``.
        """
        coord_space_suffix = (
            "_MNI" if str(coordinate_space).upper() == "MNI" else "_subject"
        )
        return f"sphere_x{x:.2f}_y{y:.2f}_z{z:.2f}_r{float(radius)}{coord_space_suffix}"

    @classmethod
    def spherical_union_analysis_name(cls, spheres, coordinate_space: str) -> str:
        """Build a folder name for a union of several spherical ROIs.

        Parameters
        ----------
        spheres : sequence of tuple of float
            One ``(x, y, z, r)`` per sphere.
        coordinate_space : str
            ``"MNI"`` or ``"subject"``.

        Returns
        -------
        str
            Folder name, e.g. ``"spheres2_x-40.00_y-20.00_z5.00_r5.0+
            x40.00_y-20.00_z5.00_r5.0_subject"``.  Long unions are shortened
            to the first sphere plus a hash of the rest so the name stays
            within filesystem limits.
        """
        parts = [
            f"x{float(x):.2f}_y{float(y):.2f}_z{float(z):.2f}_r{float(r)}"
            for x, y, z, r in spheres
        ]
        suffix = "_MNI" if str(coordinate_space).upper() == "MNI" else "_subject"
        body = "+".join(parts)
        name = f"spheres{len(parts)}_{body}{suffix}"
        if len(name) > 150:
            digest = hashlib.sha1(body.encode()).hexdigest()[:8]
            name = f"spheres{len(parts)}_{parts[0]}_and{len(parts) - 1}more_{digest}{suffix}"
        return name

    @staticmethod
    def _atlas_name_clean(atlas_name_or_path: str) -> str:
        """Sanitise an atlas name or path into a filesystem-safe string."""
        s = str(atlas_name_or_path or "unknown_atlas")
        s = os.path.basename(s)
        for ext in (".nii.gz", ".nii", ".mgz"):
            if s.endswith(ext):
                s = s[: -len(ext)]
                break
        return s.replace("+", "_").replace(".", "_")

    @classmethod
    def cortical_analysis_name(
        cls,
        *,
        whole_head: bool,
        region: str | None,
        atlas_name: str | None = None,
        atlas_path: str | None = None,
    ) -> str:
        """Build a canonical folder name for a cortical/atlas analysis.

        Parameters
        ----------
        whole_head : bool
            If *True*, the analysis covers the whole head (no region filter).
        region : str or None
            Atlas region label(s).  Multiple regions are ``+``-separated.
        atlas_name : str or None, optional
            Human-readable atlas name.
        atlas_path : str or None, optional
            Filesystem path to the atlas file (used as fallback for naming).

        Returns
        -------
        str
            Folder name, e.g. ``"cortical_precentral_DK40"`` or
            ``"whole_head_DK40"``. A label with characters a folder name may not
            carry (``Left-MV(Re)``, ``...Gyrus,-pars-triangularis``) has them
            replaced by ``_`` and the label's hash appended, so the Results page
            can open it and two such labels never share a folder.

        Raises
        ------
        ValueError
            If *whole_head* is *False* and *region* is empty or *None*.
        """
        atlas_clean = cls._atlas_name_clean(atlas_name or atlas_path or "unknown_atlas")
        if whole_head:
            return f"whole_head_{atlas_clean}"
        region_val = str(region or "").strip()
        if not region_val:
            raise ValueError(
                "region is required for cortical analysis unless whole_head=True"
            )
        h = hashlib.md5(region_val.encode()).hexdigest()[:8]
        if "+" in region_val:
            n = len(region_val.split("+"))
            return f"cortical_{n}regions_{atlas_clean}_{h}"
        safe = _NAME_UNSAFE.sub("_", region_val)
        if safe != region_val:
            return f"cortical_{safe}_{atlas_clean}_{h}"
        return f"cortical_{region_val}_{atlas_clean}"

    @staticmethod
    def analysis_variant_suffix(
        space: str, field: str | None = None, tissue: str | None = None
    ) -> str:
        """The part of an analysis folder name that tells its field and tissue apart.

        ``""`` for the default analysis -- the envelope (``TI_max``/``mTI_max``, or no
        field given) on grey matter -- so every folder written before field and tissue
        were part of the name keeps its name. Otherwise ``_<field>`` for another field
        and, in voxel space, ``_WM`` or ``_both`` for another tissue (mesh analyses are
        always grey-matter surface).

        Parameters
        ----------
        space : str
            ``"mesh"`` or ``"voxel"``.
        field : str or None, optional
            The analysed field (``constants.FIELD_REGISTRY`` name); ``None`` is the
            envelope.
        tissue : str or None, optional
            ``"GM"``, ``"WM"`` or ``"both"`` (any case); ``None`` is ``"GM"``.

        Returns
        -------
        str
            ``""``, ``"_hf_peak"``, ``"_WM"``, ``"_hf_peak_both"``, ...
        """
        parts = []
        if field and field not in (const.FIELD_TI_MAX, const.FIELD_MTI_MAX):
            parts.append(str(field))
        tissue_up = str(tissue or "GM").strip().upper()
        if str(space).lower() == "voxel" and tissue_up != "GM":
            parts.append("both" if tissue_up == "BOTH" else tissue_up)
        return "".join(f"_{part}" for part in parts)

    def analysis_output_dir(
        self,
        *,
        sid: str,
        sim: str,
        space: str,
        analysis_type: str,
        coordinates=None,
        radius=None,
        coordinate_space: str = "subject",
        spheres=None,
        whole_head: bool = False,
        region: str | None = None,
        atlas_name: str | None = None,
        atlas_path: str | None = None,
        field: str | None = None,
        tissue: str | None = None,
    ) -> str:
        """Return the analysis output directory path (does not create it).

        Delegates to :meth:`spherical_analysis_name` or
        :meth:`cortical_analysis_name` depending on *analysis_type*, then
        appends :meth:`analysis_variant_suffix`: the same ROI analysed for
        another field or tissue is another folder, never a replacement.

        Parameters
        ----------
        sid : str
            Subject identifier.
        sim : str
            Simulation name.
        space : str
            Analysis space (``"mesh"`` or ``"voxel"``).
        analysis_type : str
            ``"spherical"``, ``"cortical"`` or ``"subcortical"`` (named like
            cortical, with a ``subcortical_`` prefix) or ``"mask"`` (named by
            *region* alone: a mask belongs to no atlas).
        coordinates : sequence of float or None, optional
            ``(x, y, z)`` centre for spherical analysis.
        radius : float or None, optional
            Sphere radius in mm (required when *analysis_type* is
            ``"spherical"``).
        coordinate_space : str, optional
            ``"MNI"`` or ``"subject"``.  Default is ``"subject"``.
        spheres : sequence of tuple of float or None, optional
            One ``(x, y, z, r)`` per sphere when several spheres are unioned
            into a single ROI.  Takes precedence over *coordinates*/*radius*.
        whole_head : bool, optional
            Whether cortical analysis covers the whole head.
        region : str or None, optional
            Atlas region label(s) for cortical analysis.
        atlas_name : str or None, optional
            Atlas name for cortical analysis.
        atlas_path : str or None, optional
            Atlas file path for cortical analysis.
        field : str or None, optional
            The analysed field; ``None`` or the envelope adds nothing.
        tissue : str or None, optional
            The voxel tissue selection; ``None`` or ``"GM"`` adds nothing.

        Returns
        -------
        str
            Absolute path to the analysis output directory.

        Raises
        ------
        ValueError
            If required parameters for the chosen *analysis_type* are
            missing or invalid.

        See Also
        --------
        spherical_analysis_name : Naming convention for spherical ROIs.
        cortical_analysis_name : Naming convention for cortical/atlas ROIs.
        """
        base = self.analysis_dir(sid, sim, space)
        variant = self.analysis_variant_suffix(space, field, tissue)
        at = str(analysis_type).lower()
        if at == "spherical":
            if spheres:
                name = self.spherical_union_analysis_name(spheres, coordinate_space)
                return os.path.join(base, name + variant)
            if not coordinates or len(coordinates) != 3 or radius is None:
                raise ValueError(
                    "coordinates(3) and radius required for spherical analysis"
                )
            name = self.spherical_analysis_name(
                float(coordinates[0]),
                float(coordinates[1]),
                float(coordinates[2]),
                float(radius),
                coordinate_space,
            )
        elif at == "mask":
            # tit.analyzer.masks.mask_region_name: "mask_<file>_<space>_<digest>"
            name = _NAME_UNSAFE.sub("_", str(region))
        else:
            name = self.cortical_analysis_name(
                whole_head=bool(whole_head),
                region=region,
                atlas_name=atlas_name,
                atlas_path=atlas_path,
            )
            if at == "subcortical":
                name = "sub" + name  # "subcortical_<region>_<atlas>"
        return os.path.join(base, name + variant)


# ============================================================================
# SINGLETON
# ============================================================================

_path_manager_instance: PathManager | None = None


def get_path_manager(project_dir: str | None = None) -> PathManager:
    """Return the global :class:`PathManager` singleton.

    Creates a new instance on the first call.  If *project_dir* is provided,
    the singleton's :attr:`~PathManager.project_dir` is (re)set.

    Parameters
    ----------
    project_dir : str or None, optional
        Project root directory (the BIDS root holding ``sub-*`` and
        ``derivatives/``).  Must exist.  When ``None`` (default), the
        existing value is kept; if none was set, it is auto-detected from
        the ``PROJECT_DIR`` environment variable or, inside the container,
        ``/mnt/<PROJECT_DIR_NAME>`` -- which is why scripts and notebooks
        run in the app need no argument.

    Returns
    -------
    PathManager
        The shared singleton instance.  Every path accessor
        (``pm.m2m(sid)``, ``pm.simulations(sid)``, ...) raises
        ``RuntimeError("Project directory not set")`` if no project root
        could be resolved.

    Raises
    ------
    ValueError
        If *project_dir* is given but is not an existing directory.

    Examples
    --------
    >>> from tit import get_path_manager
    >>> pm = get_path_manager("/data/project")  # doctest: +SKIP
    >>> pm.list_simnibs_subjects()  # doctest: +SKIP
    ['ernie', '101']
    >>> pm.m2m("ernie")  # doctest: +SKIP
    '/data/project/derivatives/SimNIBS/sub-ernie/m2m_ernie'
    >>> get_path_manager() is pm  # the same singleton on later calls  # doctest: +SKIP
    True

    See Also
    --------
    reset_path_manager : Destroy the singleton for testing or re-init.
    """
    global _path_manager_instance
    if _path_manager_instance is None:
        _path_manager_instance = PathManager()
    if project_dir is not None:
        _path_manager_instance.project_dir = project_dir
    return _path_manager_instance


def reset_path_manager() -> None:
    """Destroy the singleton so the next call creates a fresh instance.

    Primarily used in test fixtures to prevent cross-test contamination.

    See Also
    --------
    get_path_manager : Obtain the singleton instance.
    """
    global _path_manager_instance
    _path_manager_instance = None
