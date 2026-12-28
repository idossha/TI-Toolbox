"""Project catalog: subject and simulation discovery for the UI.

Built only on :class:`tit.paths.PathManager` (plus the existing per-domain
helpers it composes: :mod:`tit.sim.utils` montage I/O, :mod:`tit.atlas`
discovery, :mod:`tit.opt.ex.roi`/:mod:`tit.opt.leadfield` ROI and leadfield
helpers, :mod:`tit.opt.flex.manifest`); the server routes
(``tit.server.routes.catalog``, ``tit.server.routes.catalog_v1``) serialise
these dicts as-is, so the BIDS / derivative layout rules are never
re-implemented outside ``tit``.

v1 additions (this module is extended, not replaced, for Stage 1 / lane B2 —
see ``docs/dev/DECISIONS.md § 2026-08-27 (Electron and the job server)`` §3 "Catalog"): subject/simulation detail,
montage CRUD, EEG nets, atlases + regions, ROI CRUD, leadfields, flex/ex/mex
runs, analyses, reports, freehand configs, the project-level group catalog
and Quick Notes. A run/analysis directory
without the manifest file that marks it complete (``flex_meta.json``,
``run_config.json``, or the ``analysis.json``+``results.csv`` pair) is
ignored, so a cancelled or in-progress run never appears as a result.
"""

from __future__ import annotations

import csv
import functools
import glob
import html
import json
import logging
import math
import os
import re
import stat
import time
from collections.abc import Iterator
from datetime import datetime, timezone
from typing import Any

from tit.atlas.constants import VOXEL_ATLASES, mni_resources_dir
from tit.atlas.mesh import MeshAtlasManager
from tit.atlas.voxel import VoxelAtlasManager, parse_region_label
from tit.bids import datatype_dirs
from tit.constants import (
    FILE_TISSUE_FIGURE,
    FILE_TISSUE_MAP,
    FILE_TISSUE_RECORD,
    FILE_TISSUE_TABLE,
    get_field_names,
)
from tit.tools.msh_fields import msh_field_names
from tit.paths import (
    PathManager,
    eeg_net_file,
    has_real_entries,
    is_junk,
    is_valid_subject_id,
    is_within,
    natural_key,
    resolve_within,
)

# NOTE: tit.catalog is imported at server startup by every route module, so
# nothing it imports may load SimNIBS, or the server would not boot outside a
# SimNIBS environment (host dev tooling, --dump-openapi, CI without the
# container). tit.opt and its ex, flex and mex packages load their
# SimNIBS-backed runners lazily (PEP 562), so tit.opt.ex.roi (used by
# list_rois, imported inside it) does not; tests/test_lazy_package_imports.py
# pins that.

logger = logging.getLogger(__name__)


def _metadata_names(root: str, project_root: str | None) -> list[str]:
    """List only jailed, visible children; outward links must not disclose metadata."""
    if project_root and not is_within(project_root, root):
        return []
    try:
        return sorted(
            name
            for name in os.listdir(root)
            if not is_junk(name)
            and (not project_root or is_within(project_root, os.path.join(root, name)))
        )
    except OSError:
        return []


def _project_isdir(pm: PathManager, path: str) -> bool:
    return _project_paths_safe(pm, path) and os.path.isdir(path)


def _simulation_names(pm: PathManager, sid: str) -> list[str]:
    root = pm.simulations(sid)
    return [
        name
        for name in _metadata_names(root, pm.project_dir)
        if os.path.isdir(os.path.join(root, name))
        and has_real_entries(os.path.join(root, name))
    ]


def _metadata_glob(root: str, pattern: str, project_root: str | None) -> list[str]:
    if project_root and not is_within(project_root, root):
        return []
    return [
        path
        for path in sorted(glob.glob(os.path.join(root, pattern)))
        if not is_junk(os.path.basename(path))
        and (not project_root or is_within(project_root, path))
    ]


def subject_ids(pm: PathManager) -> list[str]:
    """Union of raw-BIDS, FastSurfer, legacy-FreeSurfer and m2m subjects.

    Naturally sorted. ``derivatives/freesurfer`` is still unioned in so a
    project processed before FastSurfer replaced ``recon-all`` keeps listing
    its subjects.

    Deliberately excludes subjects known only from ``sourcedata/`` (DICOMs
    staged, nothing converted yet) -- this is the *onboarded* set every other
    catalog function gates on (montages, ROIs, EEG nets, ...), where a
    subject with no derivative of any kind would be meaningless. See
    :func:`sourcedata_only_subject_ids` and, for the two routes that do need
    to see a not-yet-onboarded subject, :func:`list_subjects` /
    :func:`subject_detail`.
    """
    if not pm.project_dir:
        return []
    ids = set()
    for root, needs_m2m in (
        (pm.project_dir, False),
        (pm.fastsurfer(), False),
        (pm.freesurfer(), False),
        (pm.simnibs(), True),
    ):
        if not root:
            continue
        for name in _metadata_names(root, pm.project_dir):
            sid = name.removeprefix("sub-")
            if not name.startswith("sub-") or not is_valid_subject_id(sid):
                continue
            if os.path.isdir(os.path.join(root, name)) and (
                not needs_m2m or _project_isdir(pm, pm.m2m(sid))
            ):
                ids.add(sid)
    return sorted(ids, key=natural_key)


# A DICOM-or-equivalent series directory, per the sourcedata half of
# :func:`tit.pre.utils.discover_subjects` (duplicated here, not imported:
# ``tit.pre``'s ``__init__`` eagerly imports ``.structural``/``.charm``,
# which are not safe to import at ``tit.server`` module-load time -- see the
# ``tit.opt`` note above ``list_rois``. Keep the two rules in sync by hand;
# they are small and unlikely to drift, and a difference here can only ever
# make a subject *visible sooner or later*, never silently misconvert one --
# the actual conversion still runs ``tit.pre.dicom2nifti`` on the real files).
_DICOM_LIKE_EXTS = (
    ".dcm",
    ".dicom",
    ".zip",
    ".tar",
    ".tar.gz",
    ".tgz",
    ".json",
    ".nii",
    ".nii.gz",
)


def _has_sourcedata_raw(pm: PathManager, sid: str) -> bool:
    """``sourcedata/sub-<sid>/`` has a T1w or T2w series staged (any format)."""
    subj_dir = pm.sourcedata_subject(sid)
    if not _project_isdir(pm, subj_dir):
        return False
    for modality_dir in (
        os.path.join(subj_dir, "T1w"),
        os.path.join(subj_dir, "T2w"),
    ):
        if not _project_isdir(pm, modality_dir):
            continue
        try:
            entries = _metadata_names(modality_dir, pm.project_dir)
        except OSError:
            continue
        if any(os.path.isdir(os.path.join(modality_dir, e)) for e in entries):
            return True
        if any(e.lower().endswith(_DICOM_LIKE_EXTS) for e in entries):
            return True
    try:
        return any(
            f.endswith(".tgz") for f in _metadata_names(subj_dir, pm.project_dir)
        )
    except OSError:
        return False


def _has_fastsurfer(pm: PathManager, sid: str) -> bool:
    """FastSurfer finished for *sid*: its folder is in the project and holds the segmentation."""
    return _project_isdir(pm, pm.fastsurfer_subject(sid)) and _stage_done(
        pm, sid, "fastsurfer"
    )


def _has_m2m(pm: PathManager, sid: str) -> bool:
    """charm finished for *sid*: ``m2m_<sid>`` is in the project and holds mesh and labels."""
    return _project_isdir(pm, pm.m2m(sid)) and _stage_done(pm, sid, "charm")


def _stage_done(pm: PathManager, sid: str, step: str) -> bool:
    """Pre-processing's own completion rule for *step*, so an interrupted run's folder
    (FastSurfer cut off before its segmentation, charm before its mesh) is not shown as done
    while the pipeline refuses to skip it (:func:`tit.pre.preflight.step_output_complete`).
    """
    from tit.pre.preflight import step_output_complete

    return step_output_complete(pm.project_dir, sid, step)


def sourcedata_only_subject_ids(pm: PathManager) -> list[str]:
    """Subject ids with raw data staged under ``sourcedata/`` and nowhere else.

    :func:`subject_ids` would never mention these -- no BIDS directory, no
    m2m, no FastSurfer/FreeSurfer -- so a project's own newly-arrived DICOMs
    (Dataset 000's ``sub-102``, before its DICOM-conversion stage has ever
    run) were invisible to every page built on the catalog (lane FX5,
    ``docs/dev/DECISIONS.md § 2026-09-03 (One Docker image and a real development loop)``). Naturally sorted; a subject that
    already appears in :func:`subject_ids` is never repeated here even if
    ``sourcedata/`` also holds a copy of its DICOMs.
    """
    if not pm.project_dir:
        return []
    try:
        entries = _metadata_names(pm.sourcedata(), pm.project_dir)
    except OSError:
        return []
    known = set(subject_ids(pm))
    ids = []
    for name in entries:
        if not name.startswith("sub-"):
            continue
        sid = name[len("sub-") :]
        if not is_valid_subject_id(sid) or sid in known:
            continue
        if _has_sourcedata_raw(pm, sid):
            ids.append(sid)
    return sorted(ids, key=natural_key)


def list_subjects(pm: PathManager) -> list[dict]:
    """One entry per subject: presence flags and the simulation count.

    Also lists subjects known only from ``sourcedata/`` (DICOMs staged, no
    BIDS directory yet -- see :func:`sourcedata_only_subject_ids`): the
    Subjects page and Pre-processing's own subjects table are exactly where
    a project's newest subject needs to be plannable, before anything else
    about them exists. An entry carries ``has_sourcedata: True`` when staged
    raw data is present (so a client can tell "staged, not yet converted"
    from ``has_raw`` False); the key is left out entirely otherwise -- the
    overwhelming common case (a subject with no sourcedata copy at all), and
    the shape every existing caller/test built before this field existed
    stays byte-identical (``/api/catalog/subjects`` is served with
    ``response_model_exclude_unset``, ``tit/server/routes/catalog.py``).
    """
    ids = sorted(
        set(subject_ids(pm)) | set(sourcedata_only_subject_ids(pm)), key=natural_key
    )
    rows = []
    for sid in ids:
        row = {
            "id": sid,
            "has_raw": _project_isdir(pm, pm.bids_subject(sid)),
            "has_fastsurfer": _has_fastsurfer(pm, sid),
            "has_freesurfer": _project_isdir(pm, pm.freesurfer_subject(sid)),
            "has_m2m": _has_m2m(pm, sid),
            "n_simulations": len(_simulation_names(pm, sid)),
        }
        if _has_sourcedata_raw(pm, sid):
            row["has_sourcedata"] = True
        rows.append(row)
    return rows


def list_simulations(pm: PathManager, sid: str) -> list[dict] | None:
    """Simulations of *sid* (``TI/`` and ``mTI/`` presence), ``None`` if unknown."""
    if sid not in subject_ids(pm):
        return None
    items: list[dict] = []
    for name in _simulation_names(pm, sid):
        item = {
            "name": name,
            "path": pm.simulation(sid, name),
            "has_ti": _project_isdir(pm, os.path.dirname(pm.ti_mesh_dir(sid, name))),
            "has_mti": _project_isdir(pm, os.path.dirname(pm.mti_mesh_dir(sid, name))),
        }
        # The v1 contract enriches every list item with the SimulationDetail keys (fields,
        # montages, niftis, meshes, ...); the v0 keys above always win. Found on real data:
        # the Results page crashed on ``fields`` missing from the list shape.
        try:
            detail = simulation_detail(pm, sid, name) or {}
        except (
            Exception
        ):  # pragma: no cover - a broken run dir must not hide the others
            detail = {}
        for key, value in detail.items():
            item.setdefault(key, value)
        items.append(item)
    return items


# ── small shared helpers ─────────────────────────────────────────────────────


def _mtime_iso(path: str) -> str:
    """*path*'s mtime as an ISO-8601 UTC timestamp (``created`` fallback)."""
    try:
        ts = os.path.getmtime(path)
    except OSError:
        ts = time.time()
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


def _read_csv_table(path: str) -> dict[str, Any]:
    """A CSV file as ``{"columns": [...], "rows": [[...], ...]}``."""
    with open(path, newline="") as f:
        rows = list(csv.reader(f))
    if not rows:
        return {"columns": [], "rows": []}
    columns, *data = rows
    return {"columns": columns, "rows": data}


_ARTIFACT_KIND_BY_EXT = {".png": "image", ".csv": "csv", ".json": "json", ".pdf": "pdf"}
_MANIFEST_FILENAMES = {"flex_meta.json", "run_config.json"}


def _walk_files(
    root: str, *, max_depth: int = 3, project_root: str | None = None
) -> list[str]:
    """Every regular file under *root*, shallow-recursive, sorted by path.

    Recursion is bounded because flex-search's ``detailed_results/`` and per-electrode-array
    PNGs can nest a few levels deep (see ``tit/opt/flex/builder.py``'s candidate paths);
    anything deeper is not worth surfacing as an output. With *project_root* every path is
    jailed to the project. Hidden files and folders (``.DS_Store``, ``._*`` AppleDouble files
    a macOS share leaves) are no run's output and are skipped."""
    out: list[str] = []
    if (project_root and not is_within(project_root, root)) or not os.path.isdir(root):
        return out
    root_depth = root.rstrip(os.sep).count(os.sep)
    for dirpath, dirnames, filenames in os.walk(root):
        if dirpath.rstrip(os.sep).count(os.sep) - root_depth >= max_depth:
            dirnames[:] = []
            continue
        dirnames[:] = [d for d in dirnames if not is_junk(d)]
        for name in filenames:
            if is_junk(name):
                continue
            path = os.path.join(dirpath, name)
            if project_root and not is_within(project_root, path):
                continue
            out.append(path)
    return sorted(out)


def _dir_artifacts(
    root: str, *, max_depth: int = 3, project_root: str | None = None
) -> list[dict]:
    """PNG/CSV/JSON/PDF files under *root* (shallow-recursive) as ``Artifact`` dicts.

    Shared by :func:`flex_runs` and :func:`ex_runs` for the v1 ``artifacts``
    array (figure PNGs,
    ``final_output.csv``, the ``flex_meta.json``/``run_config.json``
    manifest) -- run outputs the Results/Optimizer pages list directly
    instead of only a "reveal in folder" link.
    """
    out: list[dict] = []
    for path in _walk_files(root, max_depth=max_depth, project_root=project_root):
        name = os.path.basename(path)
        ext = os.path.splitext(name)[1].lower()
        kind = _ARTIFACT_KIND_BY_EXT.get(ext)
        if kind is None:
            continue
        if name in _MANIFEST_FILENAMES:
            kind = "manifest"
        label = os.path.splitext(name)[0].replace("_", " ")
        out.append({"path": path, "kind": kind, "label": label})
    return out


_OUTPUT_KIND_BY_EXT = {
    **_ARTIFACT_KIND_BY_EXT,
    ".msh": "mesh",
    ".opt": "txt",
    ".nii": "nifti",
    ".gz": "nifti",
    ".mgz": "nifti",
    ".gii": "surface",
    ".txt": "txt",
    ".log": "log",
    ".html": "report",
    ".hdf5": "hdf5",
    ".h5": "hdf5",
    ".npy": "file",
    ".mat": "file",
}


def output_files(root: str, *, project_root: str | None = None) -> list[dict]:
    """Every file under a run's output folder as ``{path, kind, label, bytes}`` rows.

    The one filesystem read behind a finished job's Artifacts tab
    (``GET /api/jobs/{id}/artifacts``): what is on disk, not what a runner remembered to
    register. ``label`` is the path relative to *root*; ``bytes`` is the file size (``None``
    if it cannot be stat'ed). Same bounded walk and project jail as :func:`_dir_artifacts`.
    """
    out: list[dict] = []
    for path in _walk_files(root, project_root=project_root):
        name = os.path.basename(path)
        lowered = name.lower()
        if lowered.endswith(".tetravox.json"):
            kind = "scene"
        elif lowered.endswith(".nii.gz"):
            kind = "nifti"
        else:
            kind = _OUTPUT_KIND_BY_EXT.get(os.path.splitext(lowered)[1], "file")
        try:
            size: int | None = os.path.getsize(path)
        except OSError:
            size = None
        out.append(
            {
                "path": path,
                "kind": kind,
                "label": os.path.relpath(path, root),
                "bytes": size,
            }
        )
    return out


def _has_image(pm: PathManager, sid: str, datatype: str, suffix: str) -> bool:
    """Whether ``[ses-*/]<datatype>/`` holds a ``*_<suffix>.nii(.gz)``; an empty folder does not.

    ``ct`` in ``anat/`` is a local BIDS extension.
    """
    return any(
        name.endswith((f"_{suffix}.nii.gz", f"_{suffix}.nii"))
        for folder in _datatype_dirs(pm, sid, datatype)
        for name in _metadata_names(str(folder), pm.project_dir)
    )


def _datatype_dirs(pm: PathManager, sid: str, datatype: str) -> list:
    """``sub-<id>/<datatype>`` and ``sub-<id>/ses-*/<datatype>`` inside the project."""
    return [
        d
        for d in datatype_dirs(pm.project_dir, sid, datatype)
        if _project_isdir(pm, str(d))
    ]


# ── what a file *is*, for every menu that offers one ─────────────────────────
#
# Maintainer, 2026-09-07, on the Menu's Anatomy branch tagging `lh.central`, `lh.pial` and
# `lh.white` as MESH next to the true `Head mesh (ernie)`:
#
#   *"Please distinguish between NIfTI, mesh, and a surface — a mesh is a tetrahedral FEM,
#   a surface is just a triangular 2-D surface."*
#
# That is not a labelling nicety. The two are different objects with different things you can do
# to them:
#
#   * a **mesh** (`.msh`) is SimNIBS's tetrahedral volume mesh — the FEM domain itself, 24-420 MB,
#     carrying the solved field on its elements. You cut it, you colour it by a field, you read a
#     value at a point inside the head.
#   * a **surface** (`lh.central.gii`, `rh.pial`) is a two-dimensional triangulated sheet — the
#     cortical ribbon, ~150 k vertices, ~8 MB, carrying *nothing* on its own. What makes it worth
#     looking at is what you hang on it: a `.annot` parcellation, a morphometry curve
#     (`lh.thickness`), or a data GIfTI of per-vertex numbers.
#
# Calling both "mesh" told a reader that ticking `lh.pial` would give them the same kind of thing
# as ticking `ernie.msh`, which is wrong about the size, the load time, the colouring and the
# question it answers. It also had a concrete cost: with one word for two objects there was
# nowhere to put a surface's attachments, so the `.annot` files SimNIBS writes right next to the
# surfaces were simply never offered.
#
# This function is the one place that decides, and every menu that offers a file — the composition
# tree, the Results and Analyzer "Open in viewer" links, the "+ Add…" picker — reads its answer
# rather than re-deriving one from the extension. Seven kinds, and `None` for "not something a
# scene can use", which is a real and common answer (`.mat`, `.txt`, `.geo`, `.sigma`, a log).

#: A volume: a regular 3-D lattice of numbers.
_VOLUME_EXTS = (".nii.gz", ".nii", ".mgz", ".mgh")

#: A surface handed over as a general triangle-soup format rather than as FreeSurfer/GIfTI.
_TRIANGLE_EXTS = (".stl", ".ply", ".obj")

#: FreeSurfer's extensionless binary **geometry** files, matched exactly after the `?h.` prefix.
#:
#: Exactly, not by prefix, and that matters: `surf/` also holds `lh.pial.T1`, `lh.orig.nofix`,
#: `lh.qsphere.nofix`, `lh.white.preaparc` and `lh.inflated.H` — intermediate and derived files
#: from recon-all's own bookkeeping, not things to offer someone. A prefix match would sweep all
#: of them in. A name this function does not recognise is `None`, which is the honest answer for a
#: file whose format we would be guessing at.
_FS_SURFACE_STEMS = frozenset(
    {"pial", "white", "central", "inflated", "sphere", "smoothwm", "orig"}
)

#: FreeSurfer's extensionless per-vertex **morphometry** curves — one scalar per vertex of the
#: same hemisphere's surface. Exactly, for the same reason: `lh.curv.pial` and `lh.area.mid` are
#: computed against a different surface than the one `lh.curv` goes with.
_FS_MORPH_STEMS = frozenset({"thickness", "curv", "sulc", "area"})

#: Basename shapes that are a **label** volume — an integer parcellation, drawn through a lookup
#: table at partial opacity, never windowed like a continuous field.
#:
#: Checked in addition to (not instead of) the `<stem>_LUT.txt` sidecar test below, because the
#: FreeSurfer/FastSurfer outputs carry no sidecar of their own: `aparc+aseg.mgz` is a label volume
#: whether or not anybody wrote a table next to it.
_LABEL_VOLUME_PATTERNS = (
    re.compile(r"^labeling$"),
    # Every `aparc*` is a cortical parcellation, `+aseg` merged or not, resampled or not
    # (`aparc_resampled_256x256x208.nii.gz` is the analyzer's own resampled copy of one).
    re.compile(r"^aparc.*$"),
    re.compile(r"^wmparc.*$"),
    re.compile(r"^(?:[lr]h\.)?ribbon$"),
    re.compile(r"^.*labels.*$", re.IGNORECASE),
    re.compile(r"^ThalamicNuclei.*$"),
    re.compile(r"^final_tissues.*$"),
    re.compile(r"^tissue_labeling.*$"),
    re.compile(r"^aseg(\..*)?$"),
    re.compile(r"^.*_seg$"),
)


def _hemi_split(basename: str) -> tuple[str, str] | None:
    """``("lh", "central.gii")`` for a hemisphere-prefixed name, else ``None``."""
    if basename[:3] in ("lh.", "rh."):
        return basename[:2], basename[3:]
    return None


def _strip_view_ext(basename: str) -> str:
    for ext in (".nii.gz", ".nii", ".mgz", ".mgh", ".msh", ".gii", ".annot"):
        if basename.lower().endswith(ext):
            return basename[: -len(ext)]
    return basename


def _has_lut_sidecar(path: str) -> bool:
    """``<stem>_LUT.txt`` beside the file — how SimNIBS marks its own label volumes."""
    directory = os.path.dirname(path)
    stem = _strip_view_ext(os.path.basename(path))
    return os.path.isfile(os.path.join(directory, f"{stem}_LUT.txt"))


def classify_view_file(path: str) -> str | None:
    """What *path* is, as one of the seven kinds a scene understands — or ``None``.

    ``volume`` · ``label-volume`` · ``surface`` · ``mesh`` · ``annotation`` · ``morph`` ·
    ``surface-data``.

    Decided from the **name and its neighbours only**. No file is opened: this runs once per row
    of a menu that is redrawn on every keystroke, and a menu that reads its way through a
    FreeSurfer `surf/` directory is a menu that stutters. The one filesystem touch is
    :func:`_has_lut_sidecar`, a single `os.path.isfile` on a sibling.

    ``None`` means "not something a scene can use" and is returned for everything unrecognised —
    `.mat`, `.txt`, `.geo`, `.sigma`, `.label`, `.ctab`, a log, and the derived FreeSurfer files
    (`lh.pial.T1`, `lh.smoothwm.K.crv`) that are recon-all's bookkeeping rather than anyone's
    input. Refusing to guess is the point: a file offered under the wrong kind fails at Open,
    which is a much worse moment to find out than not being offered at all.
    """
    basename = os.path.basename(path)
    lowered = basename.lower()

    # A tetrahedral FEM mesh. The only extension that earns the word.
    if lowered.endswith(".msh"):
        return "mesh"

    if lowered.endswith(".annot"):
        return "annotation"

    if lowered.endswith(".gii"):
        # GIfTI says what it carries in its own second-to-last suffix. `.func`/`.shape`/`.time`
        # are per-vertex numbers *for* a surface; `.surf` and a bare `.gii` are the geometry.
        # SimNIBS writes the geometry bare (`lh.central.gii`), which is why the bare case is
        # geometry and not the other way round.
        if re.search(r"\.(func|shape|time)\.gii$", lowered):
            return "surface-data"
        return "surface"

    if lowered.endswith(_TRIANGLE_EXTS):
        return "surface"

    if lowered.endswith(_VOLUME_EXTS):
        stem = _strip_view_ext(basename)
        if _has_lut_sidecar(path) or any(
            pattern.match(stem) for pattern in _LABEL_VOLUME_PATTERNS
        ):
            return "label-volume"
        return "volume"

    # FreeSurfer's extensionless binaries, which is where the distinction is easiest to get wrong:
    # `lh.pial` and `lh.thickness` look identical to a filename matcher that only splits on dots.
    hemi = _hemi_split(basename)
    if hemi is not None:
        _, rest = hemi
        if rest in _FS_SURFACE_STEMS:
            return "surface"
        if rest in _FS_MORPH_STEMS:
            return "morph"

    return None


#: The kinds that attach to a surface rather than standing alone. Matched to their surface by
#: hemisphere (`lh.`/`rh.`), which is the only pairing FreeSurfer guarantees.
VIEW_ATTACHMENT_KINDS = frozenset({"annotation", "morph", "surface-data"})


def surface_attachments(
    surface_path: str,
    *,
    extra_dirs: tuple[str, ...] = (),
    project_root: str | None = None,
) -> list[str]:
    """Every annotation / morph / data-GIfTI file that belongs on *surface_path*.

    Matched by hemisphere and nothing else, because that is the only correspondence FreeSurfer
    actually promises: `lh.thickness` has one value per vertex of *every* `lh.*` surface, since
    they all share a vertex numbering. Which `lh.` surface you hang it on is the viewer's choice,
    not a fact about the file. (Tetravox's own worker checks the vertex count when the file is
    attached, so a genuine mismatch is refused there with both counts named — this side does not
    need to read a byte to be safe, only to be plausible.)

    Searched in the surface's own directory plus *extra_dirs* — SimNIBS keeps the geometry in
    `m2m_<sid>/surfaces/` but writes the parcellations it made into `m2m_<sid>/segmentation/`,
    two directories apart, which is exactly why nothing offered them before.
    """
    if project_root and not is_within(project_root, surface_path):
        return []
    hemi = _hemi_split(os.path.basename(surface_path))
    if hemi is None:
        return []
    prefix = f"{hemi[0]}."
    found: list[str] = []
    for directory in (os.path.dirname(surface_path), *extra_dirs):
        for name in _metadata_names(directory, project_root):
            if not name.startswith(prefix):
                continue
            candidate = os.path.join(directory, name)
            if not os.path.isfile(candidate):
                continue
            if classify_view_file(candidate) in VIEW_ATTACHMENT_KINDS:
                found.append(candidate)
    return found


# ── subject / simulation detail ──────────────────────────────────────────────


def subject_detail(pm: PathManager, sid: str) -> dict | None:
    """Full detail for one subject, ``None`` if unknown.

    "Unknown" also admits a sourcedata-only subject (see
    :func:`sourcedata_only_subject_ids`) -- the Subjects page fetches this
    for every row :func:`list_subjects` returns, sourcedata-only rows
    included, and a 404 there would just blank the detail pane rather than
    error, but there is real information to return (``has_sourcedata``) so
    it is returned rather than dropped.
    """
    if sid not in subject_ids(pm) and sid not in sourcedata_only_subject_ids(pm):
        return None
    has_m2m = _has_m2m(pm, sid)
    # Only caps that carry electrodes: see :func:`_eeg_caps_with_electrodes`.
    eeg_nets_list = (
        [n for n, _ in _eeg_caps_with_electrodes(pm, sid)] if has_m2m else []
    )
    has_leadfields = (
        sorted({f"{item['net']}.csv" for item in (list_leadfields(pm, sid) or [])})
        if has_m2m
        else []
    )
    return {
        "id": sid,
        "has_raw": _project_isdir(pm, pm.bids_subject(sid)),
        "has_fastsurfer": _has_fastsurfer(pm, sid),
        "has_freesurfer": _project_isdir(pm, pm.freesurfer_subject(sid)),
        "has_m2m": has_m2m,
        "n_simulations": len(_simulation_names(pm, sid)),
        "m2m_path": pm.m2m(sid) if has_m2m else None,
        "eeg_nets": eeg_nets_list,
        "has_leadfields": has_leadfields,
        "has_dwi": _has_image(pm, sid, "dwi", "dwi"),
        "has_ct": _has_image(pm, sid, "anat", "ct"),
        "has_sourcedata": _has_sourcedata_raw(pm, sid),
    }


_MODE_DIRS = ("mTI", "TI")
_TISSUE_PREFIXES = ("grey_", "white_", "csf_", "bone_", "skin_", "eyes_")

#: The field names a simulation NIfTI ends in: every ``FIELD_REGISTRY`` name plus
#: ``magnE``, the carrier magnitude SimNIBS writes. Longest first, so a name is never
#: read as a shorter field it ends with (``mTI_max`` against ``TI_max``).
SIM_NIFTI_FIELDS: tuple[str, ...] = tuple(
    sorted({*get_field_names(), "magnE"}, key=lambda f: (-len(f), f))
)
# mesh2nii hands SimNIBS the prefixes ``<base>_subject`` and ``<base>_MNI``, and SimNIBS
# appends ``_<field>`` and ``_MNI_<field>``. The space and field are therefore the last
# tokens of the name, whatever the simulation is called.
_SIM_NIFTI_RE = re.compile(
    r"(?P<base>.+)_(?P<space>subject|MNI_MNI)_(?P<field>"
    + "|".join(re.escape(f) for f in SIM_NIFTI_FIELDS)
    + r")\.nii(?:\.gz)?"
)
# ``<sid>_TDCS_<i>_<cond>``: one carrier's SimNIBS mesh (``i`` is renamed A..Z for mTI).
_CARRIER_BASE_RE = re.compile(r".+_TDCS_(?:[0-9]+|[A-Z])_(?:scalar|vn|dir|mc)")
# ``<tissue_>?<sim>_<TI|mTI>``: the envelope mesh and its grey/white copies.
_ENVELOPE_BASE_RE = re.compile(r"(?P<rest>.+)_(?P<mode>mTI|TI)")


def _strip_tissue_prefix(basename: str) -> tuple[str, str | None]:
    for prefix in _TISSUE_PREFIXES:
        if basename.startswith(prefix):
            return basename[len(prefix) :], prefix.rstrip("_")
    return basename, None


def classify_sim_nifti(basename: str, simulation: str | None = None) -> dict | None:
    """What a simulation NIfTI holds, read from the name the simulator gives it.

    The simulator names every volume ``<base>_subject_<field>.nii.gz`` or
    ``<base>_MNI_MNI_<field>.nii.gz`` (``tit.tools.mesh2nii``), where ``<base>`` is
    the mesh it came from: ``<tissue_><sim>_<TI|mTI>`` for the envelope fields
    (``grey_``/``white_`` for the volume mesh's tissue crops, ``tit.tools.mesh2nii``) and ``<sid>_TDCS_<i>_<cond>`` for a
    carrier's ``magnE``. Space and field are read from the tokens at the end and the
    tissue from the prefix before the simulation's own name, so a simulation called
    ``MNI_target``, ``grey_matter`` or ``TDCS_vs_TI`` is classified like any other.

    Parameters
    ----------
    basename : str
        File name, without directory.
    simulation : str or None, optional
        The simulation the file belongs to. With it the tissue prefix is read exactly
        (``grey_matter_TI`` is the whole-head file of ``grey_matter``); without it a
        known tissue prefix is stripped.

    Returns
    -------
    dict or None
        ``{"kind": "envelope" | "carrier", "field", "space": "subject" | "mni",
        "tissue": "grey" | "white" | None}``, or ``None`` for a name the simulator
        does not write.
    """
    match = _SIM_NIFTI_RE.fullmatch(basename)
    if match is None:
        return None
    base, field = match["base"], match["field"]
    space = "mni" if match["space"] == "MNI_MNI" else "subject"
    if _CARRIER_BASE_RE.fullmatch(base):
        return {"kind": "carrier", "field": field, "space": space, "tissue": None}
    envelope = _ENVELOPE_BASE_RE.fullmatch(base)
    if envelope is None:
        return None
    rest = envelope["rest"]
    tissue = None
    if simulation is not None and rest in (
        simulation,
        f"grey_{simulation}",
        f"white_{simulation}",
    ):
        if rest != simulation:
            tissue = rest.split("_", 1)[0]
    else:
        tissue = _strip_tissue_prefix(rest)[1]
    return {"kind": "envelope", "field": field, "space": space, "tissue": tissue}


def _sim_niftis(
    niftis_dir: str, kind: str, simulation: str | None, project_root: str | None
) -> list[dict]:
    """The *kind* NIfTIs in *niftis_dir*; files the simulator did not name are left out.

    Left out silently would hide them for good (a v2.0-2.2 project's
    ``${BASE}_MNI_...`` volumes, a user's own file), so their names are logged
    at debug level.
    """
    out = []
    unnamed = []
    for path in _metadata_glob(niftis_dir, "*.nii*", project_root):
        info = classify_sim_nifti(os.path.basename(path), simulation)
        if info is None:
            unnamed.append(os.path.basename(path))
            continue
        if info["kind"] != kind:
            continue
        out.append(
            {
                "path": path,
                "field": info["field"],
                "space": info["space"],
                "tissue": info["tissue"],
            }
        )
    if unnamed:
        logger.debug(
            "Not listed in %s (not a name the simulator writes): %s",
            niftis_dir,
            ", ".join(unnamed),
        )
    return out


def _mode_niftis(
    mode_dir: str, *, simulation: str | None = None, project_root: str | None = None
) -> list[dict]:
    return _sim_niftis(
        os.path.join(mode_dir, "niftis"), "envelope", simulation, project_root
    )


def _hf_niftis(hf_dir: str, *, project_root: str | None = None) -> list[dict]:
    """Every carrier's ``magnE`` volume, for any conductivity (scalar, vn, dir, mc)."""
    return _sim_niftis(hf_dir, "carrier", None, project_root)


def _dir_meshes(
    mesh_dir: str, kind: str, *, project_root: str | None = None
) -> list[dict]:
    return [
        {"path": path, "kind": kind}
        for path in _metadata_glob(mesh_dir, "*.msh", project_root)
    ]


_TITLE_RE = re.compile(r"<title>(.*?)</title>", re.IGNORECASE | re.DOTALL)


@functools.lru_cache(maxsize=512)
def _report_title(path: str, mtime_ns: int, size: int) -> str | None:
    """A report's ``<title>``, read from the head of the file (cached by path and stat)."""
    try:
        with open(path, "rb") as handle:
            head = handle.read(16384).decode("utf-8", errors="replace")
    except OSError:
        return None
    match = _TITLE_RE.search(head)
    return html.unescape(match.group(1)).strip() if match else None


def _report_ids_for_simulation(all_reports: list[dict], sim: str) -> list[str]:
    """The simulation reports written for *sim*, newest first.

    Report file names (``simulation_report_<timestamp>.html``) do not carry the
    simulation, but the generator titles the page ``"<simulation> simulation"``
    (``tit.reporting.generators.simulation.build_html``), so that title is the
    link. Reports of other kinds, and simulation reports written before the
    title named the run, are never linked.
    """
    wanted = f"{sim} simulation"
    linked = []
    for report in all_reports:
        if report["kind"] != "simulation_report":
            continue
        try:
            stat = os.stat(report["path"])
        except OSError:
            continue
        if _report_title(report["path"], stat.st_mtime_ns, stat.st_size) == wanted:
            linked.append(report["id"])
    # Ids end in <YYYYMMDD>_<HHMMSS>, so the newest report -- the one Results opens -- sorts last.
    return sorted(linked, reverse=True)


def simulation_detail(pm: PathManager, sid: str, sim: str) -> dict | None:
    """Full detail for one simulation, ``None`` if unknown."""
    if sid not in subject_ids(pm) or sim not in _simulation_names(pm, sid):
        return None
    sim_dir = pm.simulation(sid, sim)
    if not _project_paths_safe(pm, sim_dir):
        return None
    has_ti = _project_isdir(pm, os.path.dirname(pm.ti_mesh_dir(sid, sim)))
    has_mti = _project_isdir(pm, os.path.dirname(pm.mti_mesh_dir(sid, sim)))
    config_path = os.path.join(sim_dir, "documentation", "config.json")
    config = (
        _read_json(config_path) if _project_paths_safe(pm, config_path) else None
    ) or {}
    montage_name = config.get("montage_name") or sim

    niftis: list[dict] = []
    meshes: list[dict] = []
    saved: set[str] = set()
    for mode in _MODE_DIRS:
        mode_dir = os.path.join(sim_dir, mode)
        if not _project_isdir(pm, mode_dir):
            continue
        # The field mesh's own fields: NIfTIs are opt-in, the mesh always holds what was saved.
        volume = os.path.join(mode_dir, "mesh", f"{sim}_{mode}.msh")
        if _project_paths_safe(pm, volume) and os.path.isfile(volume):
            saved |= msh_field_names(volume) or set()
        niftis.extend(
            _mode_niftis(mode_dir, simulation=sim, project_root=pm.project_dir)
        )
        meshes.extend(
            _dir_meshes(
                os.path.join(mode_dir, "mesh"), "field", project_root=pm.project_dir
            )
        )
        meshes.extend(
            _dir_meshes(
                os.path.join(mode_dir, "mesh", "surfaces"),
                "surface",
                project_root=pm.project_dir,
            )
        )
    hf_dir = os.path.join(sim_dir, "high_Frequency")
    if _project_isdir(pm, os.path.join(hf_dir, "niftis")):
        niftis.extend(
            _hf_niftis(os.path.join(hf_dir, "niftis"), project_root=pm.project_dir)
        )
    if _project_isdir(pm, os.path.join(hf_dir, "mesh")):
        meshes.extend(
            _dir_meshes(
                os.path.join(hf_dir, "mesh"),
                "high_frequency",
                project_root=pm.project_dir,
            )
        )

    # The fsaverage projection (tit.source.fsaverage): template-space surfaces, one per spacing.
    meshes.extend(
        _dir_meshes(
            pm.sim_fsaverage(sid, sim), "fsaverage", project_root=pm.project_dir
        )
    )

    fields = sorted(saved | {n["field"] for n in niftis if n["field"]})
    spaces = sorted({n["space"] for n in niftis})
    all_reports = reports(pm, sid) or []
    return {
        "name": sim,
        "path": sim_dir,
        "has_ti": has_ti,
        "has_mti": has_mti,
        "montages": [montage_name],
        "fields": fields,
        # A carrier-only control (ΔF = 0) has no envelope to analyse or compute.
        "carrier_only": config.get("carrier_only") is True,
        "space": spaces,
        "report_ids": _report_ids_for_simulation(all_reports, sim),
        "niftis": niftis,
        "meshes": meshes,
    }


def simulation_networks(pm: PathManager, sid: str, sim: str) -> dict | None:
    """A simulation's white-matter network outputs and the renders made of them.

    ``networks`` are the stems of ``Simulations/<sim>/tract/*.trx`` (written by the tract job's
    ``assess`` stage), whatever is known of them, but not an ``all`` that cannot be used, which
    would stand in for any network;
    ``assessed`` what ``summary.json`` recorded of those made from region pairs, for telling a
    network from one that only shares its name, each ``current`` while its ``.trx`` is known to be
    the file recorded and neither the simulation nor the tractography has changed since. Any other,
    and one in ``networks`` alone, has to be measured again before it is drawn;
    ``has_edges`` whether the whole tractogram was measured here, which is what gives ``edges.json``
    (a network's own run does not), and nothing it was measured from has changed since;
    ``own_assessed`` the files the user loaded that this simulation has assessed;
    ``renders`` the PNG, MP4 and ``.blend`` files in
    ``visual_exports/sub-<id>/<sim>/networks/<datetime>/``, each with its folder as ``network``,
    :func:`_network_label`'s ``label``, its colour and its view, newest first; a colour's figure has no view, and a ``.blend`` neither.
    ``None`` if subject or simulation is unknown. A separate read for the reason :func:`simulation_figures` is: every list item of
    ``GET /api/catalog/simulations`` is a :func:`simulation_detail`.
    """
    from pathlib import Path

    from tit.tract.group import bundle_problem, whole_tractogram_problem

    if sid not in subject_ids(pm) or sim not in _simulation_names(pm, sid):
        return None
    tract_dir = _jailed(pm, os.path.join(pm.simulation(sid, sim), "tract"))
    networks_dir = _jailed(
        pm,
        os.path.join(pm.ti_toolbox(), "visual_exports", f"sub-{sid}", sim, "networks"),
    )
    networks = (
        sorted(
            name[: -len(".trx")]
            for name in os.listdir(tract_dir)
            if name.endswith(".trx") and not is_junk(name)
        )
        if tract_dir and os.path.isdir(tract_dir)
        else []
    )
    if "all" in networks and bundle_problem(pm, sid, sim, "all"):
        networks.remove("all")
    renders = []
    if networks_dir and os.path.isdir(networks_dir):
        from tit.blender.config import TractVisualConfig

        colours = {str(metric) for metric in TractVisualConfig.Metric}
        for network in sorted(os.listdir(networks_dir)):
            folder = _jailed(pm, os.path.join(networks_dir, network))
            if is_junk(network) or not folder or not os.path.isdir(folder):
                continue
            label = _network_label(folder, network)
            for name in sorted(os.listdir(folder)):
                stem, extension = os.path.splitext(name)
                kind = {".png": "image", ".mp4": "video", ".blend": "scene"}.get(
                    extension
                )
                if is_junk(name):
                    continue
                path = _jailed(pm, os.path.join(folder, name))
                if kind and path and os.path.isfile(path):
                    # <colour>.png, or <colour>_<view>: a colour may hold an underscore, a view does
                    # not. A folder rendered before the one-figure form has a view on every still.
                    colour, view = stem, ""
                    if kind == "scene":
                        colour = ""
                    elif stem not in colours and "_" in stem:
                        colour, _, view = stem.rpartition("_")
                    renders.append(
                        {
                            "path": path,
                            "name": name,
                            "kind": kind,
                            "modified_at": _mtime_iso(path),
                            "network": network,
                            "label": label,
                            "colour": colour,
                            "view": view,
                        }
                    )
    renders.sort(key=lambda r: (r["modified_at"], r["name"]), reverse=True)
    own_assessed = (
        sorted(
            name[len("own_") :]
            for name in os.listdir(tract_dir)
            if name.startswith("own_")
            and not is_junk(name)
            and os.path.isfile(os.path.join(tract_dir, name, f"{name}.trx"))
        )
        if tract_dir and os.path.isdir(tract_dir)
        else []
    )
    assessed = [
        {**network, "current": not bundle_problem(pm, sid, sim, network["name"])}
        for network, _record in _recorded_networks(tract_dir)
        if network["name"] in networks
    ]
    return {
        "networks": networks,
        "assessed": assessed,
        "own_assessed": own_assessed,
        "has_edges": bool(tract_dir) and not whole_tractogram_problem(pm, sid, sim),
        "renders": renders,
    }


def _network_label(folder: str, network: str) -> str:
    """What a dated network folder shows and when, from its ``network.json``.

    A folder named before networks were dated says what it is by its name, which is the label.
    """
    stamp = re.fullmatch(r"(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})", network)
    if not stamp:
        return network
    y, mo, d, h, mi, s = stamp.groups()
    when = f"{y}-{mo}-{d} {h}:{mi}:{s}"
    try:
        with open(os.path.join(folder, "network.json"), encoding="utf-8") as stream:
            record = json.load(stream)
    except (OSError, ValueError):
        return when
    from tit.tract.presets import PRESETS

    source = (record.get("metrics") or {}).get("source") or {}
    selection = record.get("selection") or {}
    regions = list(selection.get("regions") or [])
    regions = regions or sorted({r for p in selection.get("pairs") or [] for r in p})
    preset = next((p.label for p in PRESETS if p.id == record.get("preset")), "")
    if source.get("source_filename"):
        what = source["source_filename"]
    elif preset:
        what = preset
    elif regions:
        rest = f" and {len(regions) - 2} more" if len(regions) > 2 else ""
        what = ", ".join(regions[:2]) + rest
    else:
        what = "All streamlines"
    return f"{what} · {when}"


def simulation_figures(pm: PathManager, sid: str, sim: str) -> list[dict] | None:
    """Pictures a simulation run saved of itself; ``None`` if subject/simulation is unknown.

    Today that is the montage visualisation ``tit.tools.montage_visualizer`` writes as
    ``<sim>/<TI|mTI>/montage_imgs/<name>_highlighted_visualization.png`` -- the EEG net with
    this run's electrodes highlighted. The Results pane shows it beside the channel chips,
    which name the same montage in text, and in the run's Figures grid.

    Not folded into ``SimulationDetail``: that response has a Pydantic ``response_model``
    generated from the frozen v1 contract, so a new field there is a contract change. This is
    a small presence query beside the main read.
    """
    if sid not in subject_ids(pm) or sim not in _simulation_names(pm, sid):
        return None
    sim_dir = pm.simulation(sid, sim)
    out: list[dict] = []
    for mode in _MODE_DIRS:
        path = _jailed(
            pm,
            os.path.join(
                sim_dir, mode, "montage_imgs", f"{sim}_highlighted_visualization.png"
            ),
        )
        if path and os.path.isfile(path):
            out.append(
                {
                    "path": path,
                    "kind": "image",
                    "label": f"{mode} montage",
                }
            )
    return out


# ── montages ─────────────────────────────────────────────────────────────────


def get_montages(pm: PathManager) -> dict:
    """``montage_list.json``, reshaped to the v1 ``Montages`` schema.

    Reads the explicitly selected project's montage file through the shared writer API.
    """
    from tit.sim.utils import load_montage_data

    if not _project_paths_safe(pm, pm.montage_config()):
        return {"nets": {}}
    data = load_montage_data(pm=pm)
    nets = {
        net: {
            "uni_polar": entry.get("uni_polar_montages", {}),
            "multi_polar": entry.get("multi_polar_montages", {}),
        }
        for net, entry in data.get("nets", {}).items()
    }
    return {"nets": nets}


def put_montage(
    pm: PathManager, net: str, kind: str, name: str, pairs: list[list[str]]
) -> list[list[str]]:
    """Create or overwrite one montage; returns *pairs* back.

    *pairs* must be a montage the simulator can run
    (:func:`tit.sim.config.check_electrode_pairs`: pairs of two distinct
    labels, an even count from 2 to 26) and fit *kind*: ``uni_polar`` is 2
    pairs (TI), ``multi_polar`` 4 or more (mTI).  Anything else raises
    ``ValueError`` before the file is touched.
    """
    if not is_safe_name(name):
        raise ValueError(
            "name must match ^[A-Za-z0-9_-]{1,64}$ (no path separators or '..')"
        )
    from tit import constants as const
    from tit.sim.config import check_electrode_pairs
    from tit.sim.utils import upsert_montage

    if kind not in ("uni_polar", "multi_polar"):
        raise ValueError("kind must be uni_polar or multi_polar")
    if not isinstance(pairs, list):
        raise ValueError("pairs must be a list of electrode pairs")
    check_electrode_pairs(pairs, xyz=False)
    if (kind == "uni_polar") != (len(pairs) == const.TI_ELECTRODE_PAIRS):
        raise ValueError(
            f"{len(pairs)} pairs cannot be saved as {kind}: uni_polar is "
            f"{const.TI_ELECTRODE_PAIRS} pairs (TI), multi_polar 4 or more (mTI)."
        )
    if not _project_paths_safe(pm, pm.montage_config()):
        raise ValueError("Montage path must remain inside the project")
    mode = "U" if kind == "uni_polar" else "M"
    upsert_montage(
        eeg_net=net,
        montage_name=name,
        electrode_pairs=[list(pair) for pair in pairs],
        mode=mode,
        pm=pm,
    )
    return pairs


def delete_montage(pm: PathManager, net: str, kind: str, name: str) -> bool:
    """Delete one montage; ``False`` if it did not exist."""
    from tit.sim.utils import load_montage_data, save_montage_data

    if not _project_paths_safe(pm, pm.montage_config()):
        return False
    data = load_montage_data(pm=pm)
    key = "uni_polar_montages" if kind == "uni_polar" else "multi_polar_montages"
    montages = data.get("nets", {}).get(net, {}).get(key, {})
    if name not in montages:
        return False
    del montages[name]
    save_montage_data(data, pm=pm)
    return True


# ── EEG nets ─────────────────────────────────────────────────────────────────


def _read_cap_electrode_labels(path: str) -> list[str]:
    """Electrode labels from an EEG cap CSV (``Electrode,x,y,z,label`` rows)."""
    labels: list[str] = []
    try:
        with open(path, newline="") as f:
            for row in csv.reader(f):
                if len(row) >= 5 and row[0].strip().lower() == "electrode":
                    labels.append(row[4].strip())
    except OSError:
        return []
    return labels


def _eeg_caps_with_electrodes(pm: PathManager, sid: str) -> list[tuple[str, list[str]]]:
    """Cap files under the subject's ``eeg_positions`` that carry at least one electrode.

    ``m2m_<sid>/eeg_positions`` also holds ``Fiducials.csv``, whose rows are all
    ``Fiducial`` (Nz/Iz/LPA/RPA) and never ``Electrode``. It is a registration
    landmark file, not an EEG net: nothing can be placed from it, no leadfield
    can be built on it, and a flex run mapped onto it resolves to no labels. It
    was nevertheless offered everywhere a net is chosen, where picking it left
    the row permanently unrunnable with nothing said. A cap with no electrodes
    is not a net, so it is not listed as one.
    """
    out: list[tuple[str, list[str]]] = []
    if not _project_paths_safe(pm, pm.eeg_positions(sid)):
        return out
    for cap_name in pm.list_eeg_caps(sid):
        if not _project_paths_safe(pm, os.path.join(pm.eeg_positions(sid), cap_name)):
            continue
        electrodes = _read_cap_electrode_labels(
            os.path.join(pm.eeg_positions(sid), cap_name)
        )
        if electrodes:
            out.append((cap_name, electrodes))
    return out


def eeg_nets(pm: PathManager, sid: str) -> list[dict] | None:
    """EEG nets available to *sid*, with electrode labels; ``None`` if unknown."""
    if sid not in subject_ids(pm):
        return None
    return [
        {"name": name, "electrodes": electrodes, "n": len(electrodes)}
        for name, electrodes in _eeg_caps_with_electrodes(pm, sid)
    ]


# ── atlases / regions ────────────────────────────────────────────────────────


def atlases(
    pm: PathManager, sid: str, space: str | None = None, kind: str | None = None
) -> list[dict] | None:
    """Atlases available to *sid*; ``None`` if the subject is unknown.

    Every entry carries ``kind``: ``"surface"`` for a FreeSurfer ``.annot``
    parcellation, ``"volume"`` for a label volume. For MNI space the list, its
    order and each entry's kind, template and licence come from
    ``resources/atlas/manifest.json`` (:mod:`tit.atlas.manifest`) rather than
    from a filename list, so an atlas is only ever offered to the targeting mode
    that can read it: the cortical mode asks for ``kind="cortical"`` and gets
    surfaces, the subcortical mode asks for ``kind="subcortical"`` and gets
    volumes. Before the manifest existed nothing recorded the kind of an MNI
    atlas and the subcortical mode was handed every shipped MNI file whatever it
    was.
    """
    from tit.atlas.manifest import KIND_FOR_MODE, kind_for_path, mni_atlas_entries

    if sid not in subject_ids(pm):
        return None
    space = (space or "subject").lower()
    wanted = KIND_FOR_MODE.get(kind) if kind else None
    out: list[dict] = []

    if kind in (None, "cortical") and space == "subject":
        seg_dir = os.path.join(pm.m2m(sid), "segmentation")
        mesh_mgr = MeshAtlasManager(seg_dir if _project_paths_safe(pm, seg_dir) else "")
        for name in mesh_mgr.list_atlases():
            files = {
                h: p for h in ("lh", "rh") if (p := mesh_mgr.find_atlas_file(name, h))
            }
            # list_atlases() names the SimNIBS built-ins even before subject_atlas has
            # written them; without an .annot there is no region to pick or resolve.
            if not files or not _project_paths_safe(pm, *files.values()):
                continue
            out.append(
                {
                    "id": name,
                    "name": name,
                    "path": files.get("lh") or files["rh"],
                    "kind": "surface",
                    "hemispheres": sorted(files),
                }
            )

    if space == "mni":
        # The manifest decides, not the mode: a volume atlas is offered to the
        # subcortical/volumetric flow and a surface one to the cortical flow,
        # and neither mode is ever handed an atlas it cannot read.
        for entry in mni_atlas_entries(mni_resources_dir()):
            if wanted is not None and entry["kind"] != wanted:
                continue
            out.append(
                {
                    "id": entry["id"],
                    "name": entry.get("name") or entry["id"],
                    "path": entry["path"],
                    "kind": entry["kind"],
                    "template": entry.get("template", ""),
                    "license": entry.get("license", ""),
                    "citation": entry.get("citation", ""),
                }
            )
    elif kind in (None, "subcortical"):
        seg_dir = os.path.join(pm.m2m(sid), "segmentation")
        voxel_mgr = VoxelAtlasManager(
            fastsurfer_mri_dir=(
                pm.fastsurfer_mri(sid)
                if _project_paths_safe(pm, pm.fastsurfer_mri(sid))
                else ""
            ),
            freesurfer_mri_dir=(
                pm.freesurfer_mri(sid)
                if _project_paths_safe(pm, pm.freesurfer_mri(sid))
                else ""
            ),
            seg_dir=seg_dir if _project_paths_safe(pm, seg_dir) else "",
            masks_dir=(pm.masks(sid) if _project_paths_safe(pm, pm.masks(sid)) else ""),
        )
        for display_name, path in voxel_mgr.list_atlases():
            if not _project_paths_safe(pm, path):
                continue
            entry: dict = {
                "id": display_name,
                "name": display_name,
                "path": path,
                "kind": kind_for_path(path),
            }
            hemi = VOXEL_ATLASES.get(display_name)
            if hemi in ("lh", "rh"):
                entry["hemispheres"] = [hemi]
            out.append(entry)

    return out


def atlas_regions(
    pm: PathManager, sid: str, atlas_id: str, hemi: str | None = None
) -> list[dict] | None:
    """Regions of *atlas_id* for *sid*; ``None`` if the subject/atlas is unknown.

    Per the reconciled v1 ``Region`` schema: for a cortical (surface/annotation)
    atlas, ``id`` is the FreeSurfer ``.annot`` label index *within that
    region's own hemisphere file* -- exactly the integer
    ``FlexConfig.AtlasROI.label`` / ``ExConfig``'s equivalent needs, resolved
    the same way :func:`tit.opt.roi_spec.resolve_cortical_region_index_map`
    does -- and ``hemi`` is that region's hemisphere. For a subcortical
    (volumetric) atlas, ``id`` is the voxel label value and ``hemi`` is
    ``None`` (a region whose label cannot be parsed as an integer is dropped
    rather than returned with a non-conforming id).
    """
    if hemi not in (None, "both", "lh", "rh") or sid not in subject_ids(pm):
        return None
    seg_dir = os.path.join(pm.m2m(sid), "segmentation")

    mesh_mgr = MeshAtlasManager(seg_dir if _project_paths_safe(pm, seg_dir) else "")
    if atlas_id in mesh_mgr.list_atlases():
        import nibabel.freesurfer.io as fsio

        hemis = ("lh", "rh") if hemi in (None, "both") else (hemi,)
        out: list[dict] = []
        for h in hemis:
            annot_path = mesh_mgr.find_atlas_file(atlas_id, h)
            if not annot_path:
                continue
            if not is_within(pm.project_dir, annot_path):
                return None
            vertex_labels, _ctab, names = fsio.read_annot(annot_path)
            # A colour-table row no vertex carries (DK40's corpuscallosum, a2009s's
            # Medial_wall) would resolve to an empty ROI; the placeholder rows
            # ("unknown", HCP_MMP1's "???") are the unlabelled medial wall, not a region.
            present = set(vertex_labels.tolist())
            for index, raw in enumerate(names):
                name = raw.decode("utf-8") if isinstance(raw, bytes) else str(raw)
                if index in present and name.lower() not in ("unknown", "???"):
                    out.append({"id": index, "name": name, "hemi": h})
        return out

    voxel_mgr = VoxelAtlasManager(
        fastsurfer_mri_dir=(
            pm.fastsurfer_mri(sid)
            if _project_paths_safe(pm, pm.fastsurfer_mri(sid))
            else ""
        ),
        freesurfer_mri_dir=(
            pm.freesurfer_mri(sid)
            if _project_paths_safe(pm, pm.freesurfer_mri(sid))
            else ""
        ),
        seg_dir=seg_dir if _project_paths_safe(pm, seg_dir) else "",
        masks_dir=pm.masks(sid) if _project_paths_safe(pm, pm.masks(sid)) else "",
    )
    atlas_path = dict(voxel_mgr.list_atlases()).get(atlas_id)
    atlas_root = pm.project_dir
    if atlas_path is None:
        atlas_root = mni_resources_dir()
        atlas_path = {
            os.path.basename(path): path
            for path in VoxelAtlasManager.detect_mni_atlases(atlas_root)
        }.get(atlas_id)
    if atlas_path is None:
        return None
    atlas_path = _jailed_atlas_path(atlas_root, atlas_path)
    if atlas_path is None:
        return None

    entries = voxel_mgr.list_regions(atlas_path)
    out = []
    for entry in entries:
        try:
            region_id = parse_region_label(entry)
        except ValueError:
            continue  # non-integer label: cannot satisfy Region.id: integer
        name = re.sub(r"\s*\(ID:\s*-?\d+\)\s*$", "", entry)
        out.append({"id": region_id, "name": name, "hemi": None})
    return out


def region_roi(
    atlas: dict, regions: list[dict], tissues: str = "GM", space: str = "subject"
) -> dict:
    """The ``FlexConfig`` ROI targeting *regions* (``atlas_regions`` rows) of *atlas* (an
    :func:`atlases` entry): an ``AtlasROI`` for a surface atlas, each region read from its own
    hemisphere's file (the ``lh.`` of the atlas path swapped for the region's ``hemi``), a
    ``SubcorticalROI`` for a volume, the atlas path once per region.

    The desktop's picker builds the same object from its selection (``roiToConfig`` in
    ``desktop/src/renderer/pages/_shared/roi/types.ts``); ``tests/fixtures/region_rois.json``
    pins both to one table.
    """
    labels = [r["id"] for r in regions]
    if atlas.get("kind") == "surface":
        hemis = [r.get("hemi") or "lh" for r in regions]
        return {
            "_type": "AtlasROI",
            "atlas_path": [
                re.sub(r"(^|/)lh\.", rf"\g<1>{h}.", atlas["path"], count=1)
                for h in hemis
            ],
            "label": labels,
            "hemisphere": hemis,
        }
    return {
        "_type": "SubcorticalROI",
        "atlas_path": [atlas["path"]] * len(regions),
        "label": labels,
        "tissues": tissues,
        "atlas_space": space,
    }


#: Words of a region query that pick a side rather than name a structure.
_SIDE_WORDS = {"left", "right", "bilateral", "both", "lh", "rh"}
#: Words of a region *name* that say its side ("Left-Thalamus", "ctx-lh-precuneus", "NAC_L").
_NAME_SIDE_WORDS = {"left", "right", "lh", "rh", "l", "r"}


def _name_matches(name: str, words: list[str]) -> bool:
    """Whether every query word is a whole word of *name* (case-insensitive, split on
    non-alphanumerics, side words dropped), or the words joined are one ("superior frontal" for
    DK's "superiorfrontal"). "thalamus" is not "Hypothalamus"."""
    tokens = set(re.findall(r"[a-z0-9]+", name.lower())) - _NAME_SIDE_WORDS
    return all(w in tokens for w in words) or "".join(words) in tokens


def _region_side(region: dict) -> str | None:
    if region.get("hemi") in ("lh", "rh"):
        return "left" if region["hemi"] == "lh" else "right"
    name = region["name"].lower()
    for side, words in (("left", "left|lh|l"), ("right", "right|rh|r")):
        if re.search(rf"(^|[^a-z])({words})([^a-z]|$)", name):
            return side
    return None


def find_regions(pm: PathManager, sid: str, query: str) -> list[dict] | None:
    """Every region of *sid*'s atlases whose name has each word of *query* as a whole word
    (:func:`_name_matches`), per atlas, with
    ready ROIs: ``rois.all`` (every match, i.e. both sides) and ``rois.left`` /
    ``rois.right`` when a side matched. Side words ("left", "bilateral", ...) are ignored;
    ``None`` for an unknown subject, :class:`ValueError` when *query* names no structure.

    The atlases searched are the ones the Optimizer's ROI picker offers: the subject's own
    (``space: "subject"``) and then the shipped MNI volume atlases (``space: "mni"``,
    ``atlases(..., space="mni", kind="subcortical")``), whose ROI is a ``SubcorticalROI`` with
    ``atlas_space: "mni"`` -- the object the picker builds for an MNI selection.
    """
    found = atlases(pm, sid)
    if found is None:
        return None
    words = [w for w in re.findall(r"[a-z0-9]+", query.lower()) if w not in _SIDE_WORDS]
    if not words:
        raise ValueError("query must name a structure, e.g. 'thalamus' or 'precentral'")
    searched = [(atlas, "subject") for atlas in found] + [
        (atlas, "mni") for atlas in atlases(pm, sid, "mni", "subcortical") or []
    ]
    out = []
    for atlas, space in searched:
        matches = [
            {**r, "side": _region_side(r)}
            for r in atlas_regions(pm, sid, atlas["id"]) or []
            if _name_matches(r["name"], words)
        ]
        if not matches:
            continue
        rois = {"all": region_roi(atlas, matches, space=space)}
        for side in ("left", "right"):
            picked = [r for r in matches if r["side"] == side]
            if picked:
                rois[side] = region_roi(atlas, picked, space=space)
        out.append(
            {
                "atlas": atlas["id"],
                "kind": atlas["kind"],
                "space": space,
                "matches": matches,
                "rois": rois,
            }
        )
    return out


def _jailed_atlas_path(root: str, path: str) -> str | None:
    """Contain the volume and its derived cache/LUT paths, including dangling symlinks."""
    resolved = os.path.realpath(path)
    if not is_within(root, resolved):
        return None
    labels = _segstats_sidecar(resolved)
    lut = labels.removesuffix("_labels.txt") + "_LUT.txt"
    if not all(is_within(root, sibling) for sibling in (labels, lut)):
        return None
    return resolved


def nifti_labels(
    pm: PathManager, sid: str, path: str | None = None
) -> list[dict] | None:
    """Unique integer labels present in one label volume, named where a LUT applies.

    The 3D Visual Exporter's sub-cortical mode asks the user for label *numbers*
    (``10,49``); 2.5.0 answered that with a Qt dialog that parsed a FreeSurfer LUT
    itself. This is that browser's data, from the toolbox's own segstats path
    (:func:`tit.atlas.segstats.compute_segstats` +
    :func:`~tit.atlas.segstats.resolve_lut_for_atlas`), which also writes the
    ``<name>_labels.txt`` sidecar cache beside the volume -- so the first call on a
    subject pays for the scan and every later one reads the cache, same as
    :meth:`VoxelAtlasManager.list_regions`.

    Parameters
    ----------
    pm : PathManager
    sid : str
        Subject whose ``m2m`` holds the default volume.
    path : str or None
        A specific label volume. ``None``/empty means the subject's own
        ``<m2m>/segmentation/labeling.nii.gz`` -- the sub-cortical mode's default,
        and the only path the panel ever sends for an untouched form.

    Returns
    -------
    list of dict or None
        ``[{"id": int, "name": str, "n_voxels": int}]`` sorted by ``id``; ``None``
        for an unknown subject, a path outside the project jail, or a file that is
        not there. The caller (``routes/catalog_v1``) turns ``None`` into a 404 --
        deliberately one status for all three, so probing this route cannot tell a
        file that exists outside the jail from one that does not exist at all.
    """
    if sid not in subject_ids(pm):
        return None

    raw = (path or "").strip()
    if not raw:
        m2m = pm.m2m(sid)
        if not m2m:
            return None
        raw = os.path.join(m2m, "segmentation", "labeling.nii.gz")

    from tit.viewspec import jail_roots, resolve_jailed

    resolved = resolve_jailed(raw)
    if resolved is None:
        return None
    if not any(
        _jailed_atlas_path(str(root), str(resolved)) is not None
        for root in jail_roots()
    ):
        return None

    cached = _read_segstats_sum(_segstats_sidecar(str(resolved)))
    if cached is not None:
        return cached

    from tit.atlas.segstats import (
        compute_segstats,
        resolve_lut_for_atlas,
        write_segstats_sum,
    )

    try:
        lut = resolve_lut_for_atlas(str(resolved))
        stats = compute_segstats(str(resolved), lut)
    except (OSError, ValueError):
        # An unreadable or non-label volume is "nothing to browse", not a 500: the
        # path came from a text field the user can type anything into.
        return None
    try:
        write_segstats_sum(stats, _segstats_sidecar(str(resolved)))
    except OSError:
        # A read-only project still gets its answer -- it just pays for the scan again.
        pass
    return [
        {"id": int(s.seg_id), "name": s.name, "n_voxels": int(s.n_voxels)}
        for s in stats
    ]


def _segstats_sidecar(volume_path: str) -> str:
    """``<dir>/<name>_labels.txt`` -- the cache filename ``VoxelAtlasManager`` already uses."""
    bname = os.path.splitext(os.path.basename(volume_path))[0]
    if bname.endswith(".nii"):
        bname = os.path.splitext(bname)[0]
    return os.path.join(os.path.dirname(volume_path), f"{bname}_labels.txt")


def _read_segstats_sum(labels_file: str) -> list[dict] | None:
    """Parse an ``mri_segstats --sum`` sidecar; ``None`` if it is not there or is unusable.

    Same file and columns (``Index SegId NVoxels Volume_mm3 StructName``) as
    :meth:`VoxelAtlasManager._parse_labels_file`, which throws the voxel count away --
    kept here because the size of a label is exactly what tells a real structure from a
    stray voxel when you are picking one out of a hundred.
    """
    if not os.path.isfile(labels_file):
        return None
    out: list[dict] = []
    try:
        with open(labels_file) as fh:
            for line in fh:
                if line.startswith("#") or not line.strip():
                    continue
                parts = line.split()
                if len(parts) < 5:
                    continue
                try:
                    seg_id = int(parts[1])
                    n_voxels = int(parts[2])
                except ValueError:
                    continue
                out.append(
                    {"id": seg_id, "name": " ".join(parts[4:]), "n_voxels": n_voxels}
                )
    except OSError:
        return None
    if not out:
        return None
    return sorted(out, key=lambda r: r["id"])


# ── ROIs ─────────────────────────────────────────────────────────────────────

# User-supplied identifiers that become filename components (ROI names,
# free-hand config names, montage names) -- traversal segments (``..``),
# path separators, and NUL are the concrete attack this blocks (a name of
# ``../../../../outside/escaped`` previously escaped the project entirely;
# see ``contracts/CHANGES.md``). Deliberately conservative: callers
# needing a friendlier display name should map it to one of these first.
_SAFE_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def is_safe_name(name: Any) -> bool:
    """``True`` if *name* is safe to use as a filename component.

    Used for ROI names, free-hand config names, and montage names on every
    write path -- never trust a client-supplied string used to build a path.
    """
    # fullmatch, not match: ``$`` also matches before a trailing newline, so ``"x\n"`` passed.
    return isinstance(name, str) and bool(_SAFE_NAME_RE.fullmatch(name))


def _project_paths_safe(pm: PathManager, *paths: str) -> bool:
    """Reject outward parent/leaf symlinks before any part of a catalog mutation."""
    return bool(pm.project_dir) and all(
        is_within(pm.project_dir, path) for path in paths
    )


def _jailed(pm: PathManager, path: str) -> str | None:
    """*path* resolved inside the project, or ``None`` (outward link, or no project).

    The returning form of :func:`_project_paths_safe`: what comes back is the
    resolved path that was checked, and that is what gets opened.
    """
    if not pm.project_dir:
        return None
    try:
        return resolve_within(pm.project_dir, path)
    except ValueError:
        return None


def as_float(value: Any, field_name: str) -> float:
    """Coerce *value* to ``float``; raises ``ValueError`` naming the field on failure.

    ``bool`` is rejected even though ``isinstance(True, int)`` is ``True`` in
    Python -- a checkbox value has no business landing in a coordinate.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValueError(f"{field_name} must be a number")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} must be a number") from exc
    # "nan", "inf" and 1e309 all parse; none is a coordinate, and JSON cannot carry them back.
    if not math.isfinite(number):
        raise ValueError(f"{field_name} must be a finite number")
    return number


def list_rois(pm: PathManager, sid: str) -> list[dict] | None:
    """Saved ROIs for *sid*; ``None`` if the subject is unknown."""
    if sid not in subject_ids(pm):
        return None
    from tit.opt.ex.roi import read_roi_center

    roi_dir = pm.rois(sid)
    if not _project_paths_safe(pm, roi_dir) or not os.path.isdir(roi_dir):
        return []
    out = []
    for name in sorted(os.listdir(roi_dir)):
        if (
            is_junk(name)
            or not name.endswith(".csv")
            or not _project_paths_safe(pm, os.path.join(roi_dir, name))
        ):
            continue
        try:
            x, y, z = read_roi_center(os.path.join(roi_dir, name))[:3]
        except (OSError, ValueError):
            continue
        if not all(math.isfinite(v) for v in (x, y, z)):
            continue  # a "nan" saved before the writer refused it is no centre
        roi_name = name[: -len(".csv")]
        item = {"name": roi_name, "x": x, "y": y, "z": z}
        item["space"] = "mni" if roi_name.upper().endswith("_MNI") else "subject"
        # create_roi's sidecar holds what the CSV cannot (space, radius). It counts only
        # while it describes this centre: another writer (the Ex-search engine) rewrites the
        # CSV without one, and a stale space must not stick to a new centre.
        sidecar = os.path.join(roi_dir, f"{roi_name}.json")
        meta = _read_json(sidecar) if _project_paths_safe(pm, sidecar) else None
        if (
            isinstance(meta, dict)
            and [meta.get(k) for k in ("x", "y", "z")] == [x, y, z]
            and meta.get("space") in ("subject", "mni")
        ):
            item["space"] = meta["space"]
            radius = meta.get("radius")
            if (
                isinstance(radius, (int, float))
                and math.isfinite(radius)
                and radius > 0
            ):
                item["radius"] = float(radius)
        out.append(item)
    return out


def create_roi(pm: PathManager, sid: str, roi: dict) -> dict:
    """Save a new spherical ROI centre for *sid*.

    Writes a plain ``x,y,z`` row (what :func:`tit.opt.ex.roi.read_roi_center`
    reads) plus a ``roi_list.txt`` entry; this module is the single writer of
    the CRUD shape the v1 contract expects. The CSV format has never carried the space or the radius, so they
    go in a ``<name>.json`` sidecar beside it, which :func:`list_rois` reads
    back: the listing returns what this function answered. Without a
    ``space`` the ``_MNI`` name suffix decides, as it always has.

    Raises
    ------
    ValueError
        If the name is unsafe, a coordinate or the radius is not a finite
        number, the radius is not positive, or the space is not ``subject``
        or ``mni``. Nothing is written then.
    """
    name = str(roi["name"])
    if not is_safe_name(name):
        raise ValueError(
            "name must match ^[A-Za-z0-9_-]{1,64}$ (no path separators or '..')"
        )
    x = as_float(roi["x"], "x")
    y = as_float(roi["y"], "y")
    z = as_float(roi["z"], "z")
    radius = roi.get("radius")
    if radius is not None:
        radius = as_float(radius, "radius")
        if radius <= 0:
            raise ValueError("radius must be greater than 0 mm")
    if "space" in roi:
        space = roi["space"]
        if space not in ("subject", "mni"):
            raise ValueError("space must be subject or mni")
    else:
        space = "mni" if name.upper().endswith("_MNI") else "subject"

    roi_dir = pm.rois(sid)
    filename = f"{name}.csv"
    base_name = name
    roi_path = _jailed(pm, os.path.join(roi_dir, filename))
    roi_list = _jailed(pm, os.path.join(roi_dir, "roi_list.txt"))
    sidecar = _jailed(pm, os.path.join(roi_dir, f"{name}.json"))
    if roi_path is None or roi_list is None or sidecar is None:
        raise ValueError("ROI paths must remain inside the project")
    os.makedirs(roi_dir, exist_ok=True)

    saved = {"name": base_name, "x": x, "y": y, "z": z, "space": space}
    if radius is not None:
        saved["radius"] = radius
    with open(sidecar, "w") as f:
        json.dump(saved, f, indent=2)
    with open(roi_path, "w", newline="") as f:
        csv.writer(f).writerow([x, y, z])

    existing = []
    if os.path.isfile(roi_list):
        existing = [line.strip() for line in open(roi_list) if line.strip()]
    if filename not in existing:
        with open(roi_list, "a") as f:
            f.write(f"{filename}\n")

    # No "radius": null -- the contract's Roi.radius is a number when present.
    return saved


def delete_roi(pm: PathManager, sid: str, name: str) -> bool:
    """Delete one saved ROI; ``False`` if it did not exist (also if *name* is unsafe)."""
    if not is_safe_name(name):
        return False
    roi_dir = pm.rois(sid)
    filename = name if name.endswith(".csv") else f"{name}.csv"
    roi_path = _jailed(pm, os.path.join(roi_dir, filename))
    roi_list = _jailed(pm, os.path.join(roi_dir, "roi_list.txt"))
    if roi_path is None or roi_list is None:
        return False
    existed = os.path.isfile(roi_path)
    if existed:
        os.remove(roi_path)

    if os.path.isfile(roi_list):
        lines = [line.strip() for line in open(roi_list) if line.strip()]
        if filename in lines:
            lines.remove(filename)
            with open(roi_list, "w") as f:
                f.write("\n".join(lines) + ("\n" if lines else ""))
    return existed


# ── leadfields ───────────────────────────────────────────────────────────────


def list_leadfields(pm: PathManager, sid: str) -> list[dict] | None:
    """Precomputed leadfields for *sid*; ``None`` if the subject is unknown."""
    if sid not in subject_ids(pm):
        return None
    from tit.opt.leadfield import leadfield_net, read_leadfield_electrode

    root = pm.leadfields(sid)
    out = []
    names = _metadata_names(root, pm.project_dir)
    for name in names:
        if not name.endswith(".hdf5"):
            continue
        # The electrode it was computed with, from its jailed sidecar; ``None`` = not recorded.
        sidecar = name.removesuffix(".hdf5") + ".json"
        electrode = (
            read_leadfield_electrode(os.path.join(root, sidecar))
            if sidecar in names
            else None
        )
        path = os.path.join(root, name)
        # LeadfieldGenerator's net naming, without its unjailed stat.
        net = leadfield_net(name, sid)
        try:
            size = os.path.getsize(path)
        except OSError:
            size = 0
        out.append(
            {
                "net": net,
                "path": path,
                "exists": os.path.isfile(path),
                "size_bytes": size,
                "electrode": electrode,
            }
        )
    return sorted(out, key=lambda item: (item["net"], item["path"]))


# ── flex-search runs ─────────────────────────────────────────────────────────


def pair_by_channel(electrodes: list, channel_array_indices: list | None) -> list[list]:
    """Group *electrodes* into ``[a, b]`` pairs, one pair per stimulation channel.

    The one electrode-pairing rule for a flex-search result: the Simulator's flex rows (via
    :func:`flex_runs`), ``POST /api/plan``'s flex montage sources, the run-mapping route and
    agent ``sim_from_flex`` steps (all via
    :func:`tit.sim.montage_sources.resolve_flex_montage`) pair through it.
    ``channel_array_indices`` is the optimiser's own ``[[channel, array], ...]`` bookkeeping
    (``_save_optimized_positions`` in ``resources/map-electrodes/tes_flex_optimization.py``
    writes one entry per electrode, carried through ``electrode_mapping_*.json`` by the
    Hungarian mapping): entry *i* says which channel and which of that channel's two arrays
    electrode *i* belongs to, so the pairs follow the channels whatever order the electrodes
    are listed in. When it is missing or unusable the electrodes are paired consecutively.
    """
    if isinstance(channel_array_indices, list) and len(channel_array_indices) == len(
        electrodes
    ):
        by_channel: dict = {}
        ok = True
        for electrode, idx in zip(electrodes, channel_array_indices):
            if not isinstance(idx, (list, tuple)) or len(idx) != 2:
                ok = False
                break
            by_channel.setdefault(idx[0], []).append((idx[1], electrode))
        if ok:
            pairs = []
            for channel in sorted(by_channel):
                members = [
                    e for _, e in sorted(by_channel[channel], key=lambda t: t[0])
                ]
                if len(members) != 2:
                    pairs = []
                    break
                pairs.append(list(members))
            if pairs:
                return pairs
    return [
        [electrodes[i], electrodes[i + 1]] for i in range(0, len(electrodes) - 1, 2)
    ]


def _read_json(path: str) -> dict | None:
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


#: What a flex search run with mapping wrote before 2026-10-21 (SimNIBS's own name); since then
#: ``run_flex_search`` renames it ``electrode_mapping_<net>.json``.
LEGACY_FLEX_MAPPING = "electrode_mapping.json"


def read_flex_mapping(path: str) -> dict | None:
    """One ``electrode_mapping_<net>.json`` as ``{eeg_net, pairs[, max_snap_mm]}``, or
    ``None`` when unusable (unreadable, fewer than four labels, or a label used twice --
    two optimised electrodes on one site is not a montage).

    ``max_snap_mm`` is the largest distance (mm, Euclidean) an optimised electrode moved
    to its net site, from the file's ``distances``; it is left out when those are missing,
    not one finite number per label, so an unknown snap is never shown as a small one.
    """
    data = _read_json(path)
    if data is None:
        return None
    labels = [
        label for label in data.get("mapped_labels") or [] if isinstance(label, str)
    ]
    if len(labels) < 4 or len(set(labels)) != len(labels):
        return None
    net = data.get("eeg_net")
    if not isinstance(net, str) or not net:
        stem = os.path.basename(path).removeprefix("electrode_mapping_")
        if stem == os.path.basename(path):  # no net in the name or the file: unusable
            return None
        net = stem.removesuffix(".json")
    mapping = {
        "eeg_net": eeg_net_file(net),
        "pairs": pair_by_channel(labels, data.get("channel_array_indices")),
    }
    distances = data.get("distances")
    if (
        isinstance(distances, list)
        and len(distances) == len(labels)
        and all(
            isinstance(d, (int, float)) and not isinstance(d, bool) and math.isfinite(d)
            for d in distances
        )
    ):
        mapping["max_snap_mm"] = float(max(distances))
    return mapping


def _flex_mappings(run_dir: str, *, project_root: str | None = None) -> list[dict]:
    """EEG-label pairs already mapped for this run, one entry per net.

    Reads the ``electrode_mapping_<net>.json`` files that
    :func:`tit.sim.montage_sources.resolve_flex_montage` and a flex search run with mapping
    write, plus ``electrode_mapping.json`` (named by its ``eeg_net``) that runs before
    2026-10-21 left unrenamed, unless the same net has its own file; purely read-only, so a run
    that has never been mapped simply reports none.
    """
    out: list[dict] = []
    if project_root and not is_within(project_root, run_dir):
        return out
    try:
        # The legacy name last, so a net's own file wins over it.
        # junk-ok: only electrode_mapping*.json names are read
        names = sorted(os.listdir(run_dir), key=lambda n: (n == LEGACY_FLEX_MAPPING, n))
    except OSError:
        return out
    for name in names:
        if name != LEGACY_FLEX_MAPPING and not (
            name.startswith("electrode_mapping_") and name.endswith(".json")
        ):
            continue
        path = os.path.join(run_dir, name)
        if project_root and not is_within(project_root, path):
            continue
        mapping = read_flex_mapping(path)
        if mapping is not None and not any(
            m["eeg_net"] == mapping["eeg_net"] for m in out
        ):
            out.append(mapping)
    return out


def flex_optimized_pairs(
    run_dir: str, *, project_root: str | None = None
) -> list[list] | None:
    """The run's free (un-mapped) XYZ electrode pairs, or ``None``.

    ``electrode_positions.json`` is written by every flex-search run, which is
    what makes a run selectable in the Simulator even when it has never been
    mapped onto an EEG net (``Montage.Mode.FLEX_FREE``).
    """
    path = os.path.join(run_dir, "electrode_positions.json")
    if project_root and not is_within(project_root, path):
        return None
    data = _read_json(path)
    if data is None:
        return None
    positions = [
        p
        for p in data.get("optimized_positions") or []
        if isinstance(p, (list, tuple)) and len(p) == 3
    ]
    if len(positions) < 4:
        return None
    return pair_by_channel(
        [list(p) for p in positions], data.get("channel_array_indices")
    )


def flex_runs(pm: PathManager, sid: str) -> list[dict] | None:
    """Flex-search runs for *sid*; ``None`` if the subject is unknown."""
    if sid not in subject_ids(pm):
        return None
    from tit.opt.flex.manifest import read_manifest

    out = []
    if not _project_paths_safe(pm, pm.flex_search(sid)):
        return out
    for name in pm.list_flex_search_runs(sid):
        run_dir = pm.flex_search_run(sid, name)
        if not _project_paths_safe(pm, run_dir, pm.flex_manifest(sid, name)):
            continue
        manifest = read_manifest(run_dir)
        if manifest is None:  # no flex_meta.json: ignore, per the plan
            continue
        out.append(
            {
                "name": name,
                "path": run_dir,
                "goal": manifest.get("goal", ""),
                "roi": manifest.get("roi") or {},
                "created": manifest.get("created") or _mtime_iso(run_dir),
                "manifest": manifest,
                # The electrodes the run actually produced. `flex_meta.json` records
                # none of them, so a client that reads only `manifest` has no way to
                # turn a run into a `Montage` for submission (simulator PARITY.md #4).
                "mappings": _flex_mappings(run_dir, project_root=pm.project_dir),
                "optimized": flex_optimized_pairs(run_dir, project_root=pm.project_dir),
                "artifacts": _dir_artifacts(run_dir, project_root=pm.project_dir),
            }
        )
    return out


# ── ex / mex-search runs ─────────────────────────────────────────────────────


def _net_from_leadfield_hdf(leadfield_hdf: str) -> str:
    """``<net>.csv`` from a leadfield hdf5 path (``<net>_leadfield.hdf5`` etc.)."""
    stem = os.path.splitext(os.path.basename(leadfield_hdf))[0]
    if "_leadfield_" in stem:
        net = stem.split("_leadfield_", 1)[-1]
    elif stem.endswith("_leadfield"):
        net = stem[: -len("_leadfield")]
    else:
        net = stem
    return net if net.endswith(".csv") else f"{net}.csv"


def _ex_best(run_dir: str, *, project_root: str | None = None) -> dict | None:
    """Highest-``Composite_Index`` row of ``final_output.csv``, or ``None``."""
    csv_path = os.path.join(run_dir, "final_output.csv")
    if project_root and not is_within(project_root, csv_path):
        return None
    try:
        st = os.stat(csv_path)
    except OSError:
        return None
    if not stat.S_ISREG(st.st_mode):
        return None
    try:
        best = _ex_best_of(csv_path, st.st_mtime_ns, st.st_size)
    except OSError:  # raised, not returned, so a failed read is not cached
        return None
    return dict(best) if best else None


@functools.lru_cache(maxsize=256)
def _ex_best_of(csv_path: str, mtime_ns: int, size: int) -> dict | None:
    """``_ex_best`` of one file version: a CSV is rescanned only when its stat changes."""
    best_montage, best_score = None, None
    with open(csv_path, newline="") as f:
        for row in csv.DictReader(f):
            try:
                score = float(row["Composite_Index"])
            except (KeyError, ValueError, TypeError):
                continue
            if best_score is None or score > best_score:
                best_score, best_montage = score, row.get("Montage")
    if best_montage is None or best_score is None:
        return None
    return {"montage": best_montage, "score": best_score}


def ex_runs(pm: PathManager, sid: str, kind: str = "ex") -> list[dict] | None:
    """Ex/mEx-search runs for *sid*; ``None`` if the subject is unknown."""
    if sid not in subject_ids(pm):
        return None
    root = pm.ex_search(sid) if kind == "ex" else pm.m_ex_search(sid)
    if not _project_paths_safe(pm, root) or not os.path.isdir(root):
        return []
    out = []
    for entry in sorted(os.scandir(root), key=lambda e: e.name):
        if not _project_paths_safe(
            pm, entry.path, os.path.join(entry.path, "run_config.json")
        ):
            continue
        if not entry.is_dir() or is_junk(entry.name):
            continue
        run_config = _read_json(os.path.join(entry.path, "run_config.json"))
        if run_config is None:  # no run_config.json: ignore, per the plan
            continue
        out.append(
            {
                "run_name": entry.name,
                "path": entry.path,
                "eeg_net": _net_from_leadfield_hdf(run_config.get("leadfield_hdf", "")),
                "created": _mtime_iso(entry.path),
                "best": _ex_best(entry.path, project_root=pm.project_dir),
                "artifacts": _dir_artifacts(entry.path, project_root=pm.project_dir),
            }
        )
    return out


# ── analyses ─────────────────────────────────────────────────────────────────


#: The one scene an analysis leaves behind (``tit.analyzer.scene.SCENE_NAME``; not imported:
#: ``tit.analyzer``'s package import pulls in the analyzer itself, which a server route must
#: not load at import time). ``tests/test_catalog_analysis_figures.py`` pins the two equal.
_ANALYSIS_SCENE_NAME = "scene.tetravox.json"

#: Picture files an analysis folder can hold, by extension, as ``Artifact.kind``: the analyzer's
#: ``histogram.png`` (``tit.analyzer.visualizer.save_histogram``), the desktop's
#: ``scene.png`` rendered beside ``scene.tetravox.json`` (``desktop/src/main/roiPlates.ts``),
#: and the PDFs older releases wrote. The catalog lists whatever is there, so a picture a
#: future writer adds needs no change here.
_ANALYSIS_FIGURE_KINDS = {".png": "image", ".pdf": "pdf"}


def _analysis_figures(path: str, project_root: str | None) -> list[dict]:
    """Every PNG/PDF directly in the analysis folder, as ``Artifact`` dicts, by file name."""
    out = []
    for figure in _metadata_glob(path, "*", project_root):
        kind = _ANALYSIS_FIGURE_KINDS.get(os.path.splitext(figure)[1].lower())
        if kind and os.path.isfile(figure):
            label = os.path.splitext(os.path.basename(figure))[0].replace("_", " ")
            out.append({"path": figure, "kind": kind, "label": label})
    return out


def _analysis_entry(
    path: str,
    name: str,
    *,
    analysis_space: str | None = None,
    project_root: str | None = None,
) -> dict | None:
    json_path = os.path.join(path, "analysis.json")
    csv_path = os.path.join(path, "results.csv")
    if not (os.path.isfile(json_path) and os.path.isfile(csv_path)):
        return None
    meta = _read_json(json_path) or {}
    field = meta.get("field_name") or ""
    regions = meta.get("regions") or []
    roi = "+".join(regions) if regions else (meta.get("atlas") or "")
    space = (
        "mni" if str(meta.get("coordinate_space") or "").lower() == "mni" else "subject"
    )
    if analysis_space is None and str(meta.get("space") or "").lower() in (
        "mesh",
        "voxel",
    ):
        analysis_space = str(meta["space"]).lower()
    msh = next(iter(_metadata_glob(path, "*.msh", project_root)), None)
    nifti = os.path.join(path, "roi_overlay.nii.gz")
    if (project_root and not is_within(project_root, nifti)) or not os.path.isfile(
        nifti
    ):
        matches = _metadata_glob(path, "*.nii*", project_root)
        nifti = matches[0] if matches else None
    pdf = next(iter(_metadata_glob(path, "*.pdf", project_root)), None)
    scene = os.path.join(path, _ANALYSIS_SCENE_NAME)
    if (project_root and not is_within(project_root, scene)) or not os.path.isfile(
        scene
    ):
        scene = None
    return {
        "name": name,
        "space": space,
        "analysis_space": analysis_space,
        "field": field,
        "roi": roi,
        "csv": csv_path,
        "json": json_path,
        "msh": msh,
        "nifti": nifti,
        "pdf": pdf,
        "figures": _analysis_figures(path, project_root),
        "scene": scene,
    }


#: The two directories :meth:`PathManager.analysis_dir` writes into. An analysis found
#: directly under one of them keeps its bare directory name (what every existing client
#: and URL already uses); one found anywhere else under the simulation is named by its
#: path relative to the simulation directory.
_ANALYSIS_SPACE_DIRS = ("Mesh", "Voxel")

#: What a path separator becomes in a non-standard analysis's name. A name is a URL path
#: segment -- ``GET /api/catalog/analyses/{name}/summary`` -- and a ``/`` inside it cannot
#: survive that trip: percent-encoded by the client, the ASGI server decodes ``%2F`` back
#: to ``/`` before routing, so the request misses the route entirely and the server answers
#: the router's ``{"detail":"Not found"}`` rather than the handler's own message (measured
#: against the dev container, 2026-09-03). Two segments joined by this can only be confused
#: with a directory whose own name contains it, which no analyzer run produces.
_ANALYSIS_NAME_SEP = "__"


def _find_analysis_dirs(
    sim_dir: str, *, project_root: str | None = None
) -> list[tuple[str, str, bool]]:
    """Every analysis directory under *sim_dir*, as ``(path, name, is_standard)``.

    An analysis is a directory holding both ``analysis.json`` and ``results.csv`` -- the
    pair :mod:`tit.analyzer` writes wherever it was told to write, which is the only
    thing that identifies a run on disk. Scanning ``Analyses/Mesh`` and ``Analyses/Voxel``
    alone (what this did before) made every run with a custom ``output_dir`` invisible to
    the app even though the runner had honoured it: ``Analyzer(output_dir=...)`` is a
    documented public argument, so reading what the runner wrote beats forbidding it.

    A found directory is not descended into (an analysis holds no analyses), which also
    keeps the walk to the ~100 entries a real simulation directory has.

    Names: bare directory name under ``Analyses/{Mesh,Voxel}`` (unchanged -- every client
    and every existing ``/summary`` URL keeps working), and elsewhere the path relative to
    the simulation with each separator replaced by :data:`_ANALYSIS_NAME_SEP`, because a
    name has to survive being a URL path segment (see that constant). A name is an
    analysis's identity within its simulation, so it is unique: when two analyses would
    share one -- the same ROI run in both ``Analyses/Mesh`` and ``Analyses/Voxel`` -- each
    is named by its relative path instead, and the shared bare name names neither.
    """
    if project_root and not is_within(project_root, sim_dir):
        return []
    standard_parents = {
        os.path.join(sim_dir, "Analyses", space) for space in _ANALYSIS_SPACE_DIRS
    }
    found: list[tuple[str, str, bool]] = []
    for dirpath, dirnames, filenames in os.walk(sim_dir):
        dirnames[:] = sorted(d for d in dirnames if not is_junk(d))
        if "analysis.json" in filenames and "results.csv" in filenames:
            dirnames.clear()  # an analysis contains no analyses
            if project_root and not all(
                is_within(project_root, os.path.join(dirpath, filename))
                for filename in ("analysis.json", "results.csv")
            ):
                continue
            if dirpath == sim_dir:
                continue  # the simulation itself is not one of its own analyses
            is_standard = os.path.dirname(dirpath) in standard_parents
            name = (
                os.path.basename(dirpath)
                if is_standard
                else os.path.relpath(dirpath, sim_dir).replace(
                    os.sep, _ANALYSIS_NAME_SEP
                )
            )
            found.append((dirpath, name, is_standard))
    counts: dict[str, int] = {}
    for _path, name, _standard in found:
        counts[name] = counts.get(name, 0) + 1
    found = [
        (
            path,
            (
                name
                if counts[name] == 1
                else os.path.relpath(path, sim_dir).replace(os.sep, _ANALYSIS_NAME_SEP)
            ),
            standard,
        )
        for path, name, standard in found
    ]
    # Standard locations first, in their existing Mesh-then-Voxel-then-name order;
    # anything else after, by name -- so an added custom run never reorders the list a
    # client already knows.
    found.sort(key=lambda item: (not item[2], item[0] if item[2] else item[1]))
    return found


def analyses(pm: PathManager, sid: str, sim: str) -> list[dict] | None:
    """Analyzer runs for *sid*/*sim*; ``None`` if either is unknown."""
    if sid not in subject_ids(pm) or sim not in _simulation_names(pm, sid):
        return None
    out = []
    for path, name, standard in _find_analysis_dirs(
        pm.simulation(sid, sim), project_root=pm.project_dir
    ):
        # A standard run's space is the folder PathManager.analysis_output_dir wrote it into.
        space = os.path.basename(os.path.dirname(path)).lower() if standard else None
        item = _analysis_entry(
            path, name, analysis_space=space, project_root=pm.project_dir
        )
        if item:
            out.append(item)
    return out + _network_analyses(pm, sid, sim)


def _recorded_networks(tract_dir: str | None) -> Iterator[tuple[dict, dict]]:
    """What ``summary.json`` recorded of each network made from region pairs, by name."""
    from tit.blender.tract_data import read_summary

    bundles = read_summary(tract_dir).get("bundles") if tract_dir else None
    for name, record in sorted((bundles or {}).items()):
        if record.get("pairs"):
            n = record.get("n_selected", 0)
            yield {"name": name, "pairs": record["pairs"], "n_streamlines": n}, record


def _network_analyses(pm: PathManager, sid: str, sim: str) -> list[dict]:
    """The white-matter networks measured in this simulation, one entry each.

    They come from ``tract/summary.json`` (the tract job's ``assess`` stage) rather than an
    ``analysis.json``, so ``network`` carries what a ``results.csv`` does for a region.
    """
    from pathlib import Path

    from tit.tract.fields import CONNECTION_METRICS
    from tit.tract.group import record_of
    from tit.tract.visuals import histogram_name, picture_name, scene_name

    tract_dir = _jailed(pm, os.path.join(pm.simulation(sid, sim), "tract"))
    path = os.path.join(tract_dir, "summary.json") if tract_dir else ""
    out = []
    for network, record in _recorded_networks(tract_dir):
        name = network["name"]
        trx = Path(tract_dir, f"{name}.trx")
        # A record that is not known to be of this file has the numbers of another.
        if trx.is_file() and record_of(trx) is None:
            continue
        table = os.path.join(tract_dir, f"{name}.csv")
        scene = os.path.join(tract_dir, scene_name(name))
        pictures = (
            ("fibers", os.path.join(tract_dir, picture_name(name))),
            ("histogram", os.path.join(tract_dir, histogram_name(name))),
        )
        out.append(
            {
                "name": f"tract{_ANALYSIS_NAME_SEP}{name}",
                "space": "subject",
                "analysis_space": None,
                "field": "",
                "roi": name,
                # An assessment made before the table existed has none.
                "csv": table if os.path.isfile(table) else "",
                "json": path,
                "msh": None,
                "nifti": None,
                "pdf": None,
                "figures": [
                    {"path": picture, "kind": "image", "label": label}
                    for label, picture in pictures
                    if os.path.isfile(picture)
                ],
                "scene": scene if os.path.isfile(scene) else None,
                "network": {
                    **network,
                    "metrics": {
                        metric: {k: record[metric][k] for k in ("median", "p25", "p75")}
                        for metric in CONNECTION_METRICS
                        if record.get(metric)
                    },
                },
            }
        )
    return out


def analysis_summary(pm: PathManager, sid: str, sim: str, name: str) -> dict | None:
    """``results.csv`` of one analysis, as ``TableData``.

    *name* is what :func:`analyses` listed; a caller holding the run's own path relative
    to the simulation (``Analyses/Custom/run1``) resolves too, so the one string a script
    already has does not have to be translated into the listed form.
    """
    if sid not in subject_ids(pm) or sim not in _simulation_names(pm, sid):
        return None
    sim_dir = pm.simulation(sid, sim)
    for path, found_name, _standard in _find_analysis_dirs(
        sim_dir, project_root=pm.project_dir
    ):
        relative = os.path.relpath(path, sim_dir).replace(os.sep, "/")
        if name in (found_name, relative):
            return _read_csv_table(os.path.join(path, "results.csv"))
    return None


# ── reports ──────────────────────────────────────────────────────────────────

#: The report kinds TI-Toolbox keeps (docs/dev/DECISIONS.md, 2026-09-28): SimNIBS's own charm
#: report (copied in as ``charm_report.html``), DTI, flex-search, ex-search and simulator.
#: Any other ``<kind>_<timestamp>.html`` is still listed, titled from its kind.
_REPORT_KIND_TITLES = {
    "simulation_report": "Simulation report",
    "flex_search_report": "Flex-search report",
    "charm_report": "Head model (charm) report",
    "ex_search_report": "Ex-search report",
    "dti_qc": "DTI QC report",  # files are dti_qc_<YYYYMMDD>_<HHMMSS>.html
}


def _report_kind_from_stem(stem: str) -> str:
    """``"<kind>_<YYYYMMDD>_<HHMMSS>"`` -> ``"<kind>"``."""
    parts = stem.split("_")
    return "_".join(parts[:-2]) if len(parts) > 2 else stem


#: Report kinds whose page ``<title>`` names the run it reports on, and the words the generator
#: puts after the run: ``"<simulation> simulation"`` (``generators/simulation.py``),
#: ``"<run folder> flex-search"`` and ``"<run folder> ex-search"`` (``flex_search.py``,
#: ``ex_search.py``).
_RUN_TITLE_SUFFIX = {
    "simulation_report": " simulation",
    "flex_search_report": " flex-search",
    "ex_search_report": " ex-search",
}


def _report_stamp(stem: str) -> str | None:
    """``"<kind>_<YYYYMMDD>_<HHMMSS>"`` -> ``"YYYY-MM-DD HH:MM:SS"``, or ``None``."""
    try:
        when = datetime.strptime("_".join(stem.split("_")[-2:]), "%Y%m%d_%H%M%S")
    except ValueError:
        return None
    return when.strftime("%Y-%m-%d %H:%M:%S")


def _report_entry_title(path: str, sid: str, kind: str, stem: str) -> str:
    """The title Results lists a report under: its page's own when that names the run.

    A subject's reports of one kind used to share one title ("Flex-search report" seventeen
    times for Dataset 000's sub-101). A page whose ``<title>`` (read from the head of the
    file only, :func:`_report_title`) names the run is listed by it; a legacy page that names
    only the subject (``"sub-101 flex-search"``, ``"Flex-Search Optimization Report - Subject
    101"``), a page with no title, and every other kind are listed by kind plus the time in
    the file name (``"Flex-search report, 2026-07-30 00:24:24"``).
    """
    suffix = _RUN_TITLE_SUFFIX.get(kind)
    if suffix:
        try:
            stat = os.stat(path)
            page = _report_title(path, stat.st_mtime_ns, stat.st_size)
        except OSError:
            page = None
        page = " ".join((page or "").split())
        if (
            page.endswith(suffix)
            and len(page) > len(suffix)
            and page != f"sub-{sid}{suffix}"
        ):
            return page
    title = _REPORT_KIND_TITLES.get(kind, kind.replace("_", " ").capitalize())
    stamp = _report_stamp(stem)
    return f"{title}, {stamp}" if stamp else title


def _report_entry(path: str, sid: str) -> dict:
    stem = os.path.splitext(os.path.basename(path))[0]
    kind = _report_kind_from_stem(stem)
    return {
        "id": f"{sid}/{stem}",
        "kind": kind,
        "title": _report_entry_title(path, sid, kind, stem),
        "path": path,
        "created": _mtime_iso(path),
    }


def reports(pm: PathManager, sid: str) -> list[dict] | None:
    """Generated HTML reports for *sid*; ``None`` if the subject is unknown.

    A subject known only from staged DICOMs (:func:`sourcedata_only_subject_ids`) is known:
    :func:`list_subjects` shows it, and its pre-processing report (Dataset 000's sub-102)
    was unreachable while this answered "unknown subject" for it.
    """
    if sid not in subject_ids(pm) and sid not in sourcedata_only_subject_ids(pm):
        return None
    root = _jailed(pm, os.path.join(pm.reports(), f"sub-{sid}"))
    if root is None or not os.path.isdir(root):
        return []
    entries = []
    for name in sorted(os.listdir(root)):
        visible = name.endswith(".html") and not is_junk(name)
        path = _jailed(pm, os.path.join(root, name)) if visible else None
        if path:
            entries.append(_report_entry(path, sid))
    return entries


def find_report_path(pm: PathManager, report_id: str) -> str | None:
    """Resolve a ``reports()`` ``id`` back to its file path (used by ``/api/files/report``)."""
    if "/" not in report_id:
        return None
    sid, stem = report_id.split("/", 1)
    if any(c in stem for c in ("/", "\\", "..")):
        return None
    path = _jailed(pm, os.path.join(pm.reports(), f"sub-{sid}", f"{stem}.html"))
    return path if path and os.path.isfile(path) else None


# ── tissue analysis ──────────────────────────────────────────────────────────

#: The folders a tissue analysis wrote before ``tissue_analysis.json`` (one per tissue).
LEGACY_TISSUE_DIRS = ("bone_analysis", "csf_analysis", "skin_analysis")


def tissue_analysis(pm: PathManager, sid: str) -> dict | None:
    """*sid*'s tissue analysis for the Results page; ``None`` if the subject is unknown.

    ``record`` is ``tissue_analysis.json`` as written (``None`` when absent or unreadable),
    ``figure``, ``thickness_map`` and ``table`` the files beside it, and ``legacy_figures`` the PNGs of
    the older one-folder-per-tissue layout, which a newer run leaves in place. A subject
    with neither layout gets ``record: None`` and no files.
    """
    if sid not in subject_ids(pm):
        return None
    root = pm.tissue_analysis_output(sid)

    def file(name: str) -> str | None:
        path = _jailed(pm, os.path.join(root, name))
        return path if path and os.path.isfile(path) else None

    record_path = file(FILE_TISSUE_RECORD)
    legacy = [
        art
        for folder in LEGACY_TISSUE_DIRS
        for art in _dir_artifacts(
            os.path.join(root, folder), max_depth=1, project_root=pm.project_dir
        )
        if art["kind"] == "image"
    ]
    return {
        "path": root,
        "record": _read_json(record_path) if record_path else None,
        "figure": file(FILE_TISSUE_FIGURE),
        "thickness_map": file(FILE_TISSUE_MAP),
        "table": file(FILE_TISSUE_TABLE),
        "legacy_figures": legacy,
    }


# ── freehand (stim_configs) ──────────────────────────────────────────────────


def _read_freehand_file(path: str) -> dict | None:
    data = _read_json(path)
    if data is None:
        return None
    positions = data.get("electrode_positions") or {}
    # Skipped like an unreadable file: a hand-edited coordinate must not take the whole list down.
    if not isinstance(positions, dict) or not all(
        isinstance(xyz, list)
        and len(xyz) == 3
        and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in xyz)
        for xyz in positions.values()
    ):
        logger.warning(
            "Skipping free-hand config %s: electrode_positions must map each label "
            "to [x, y, z]",
            path,
        )
        return None
    return {
        "name": data.get("name") or os.path.splitext(os.path.basename(path))[0],
        "type": data.get("type") or "U",
        "electrode_positions": [
            {"label": label, "x": xyz[0], "y": xyz[1], "z": xyz[2]}
            for label, xyz in positions.items()
        ],
    }


def freehand_configs(pm: PathManager, sid: str) -> list[dict] | None:
    """Saved free-hand electrode configs for *sid*; ``None`` if unknown.

    Reads ``m2m_<id>/stim_configs/*.json``. The on-disk format, written by the
    free-hand electrode placement UI, is
    ``{"name", "type": "U"|"M", "electrode_positions": {label: [x, y, z]}}``.
    The contract's ``FreehandConfig.type`` enum is ``[U, M]`` (unipolar/
    multipolar), matching this on-disk value exactly (fixed from an earlier
    ``xyz``/``label`` enum that matched nothing real -- see
    ``contracts/CHANGES.md``); ``type`` is passed through verbatim.
    """
    if sid not in subject_ids(pm):
        return None
    stim_dir = os.path.join(pm.m2m(sid), "stim_configs")
    if not _project_paths_safe(pm, stim_dir) or not os.path.isdir(stim_dir):
        return []
    out = []
    for name in sorted(os.listdir(stim_dir)):
        if (
            is_junk(name)
            or not name.endswith(".json")
            or not _project_paths_safe(pm, os.path.join(stim_dir, name))
        ):
            continue
        cfg = _read_freehand_file(os.path.join(stim_dir, name))
        if cfg:
            out.append(cfg)
    return out


def put_freehand_config(pm: PathManager, sid: str, name: str, config: dict) -> dict:
    """Create or overwrite one free-hand electrode configuration.

    Positions are paired consecutively, as the simulator reads them
    (:func:`tit.sim.montage_sources.resolve_freehand_montage`), so the
    placement must be one it can run: ``type`` ``"U"`` with 4 positions (TI)
    or ``"M"`` with 8, 12, ... (mTI), every coordinate finite and every
    electrode at least 1 mm from the others
    (:func:`tit.sim.config.check_electrode_pairs`).  Anything else raises
    ``ValueError`` before the file is touched.
    """
    from tit import constants as const
    from tit.sim.config import check_electrode_pairs

    if not is_safe_name(name):
        raise ValueError(
            "name must match ^[A-Za-z0-9_-]{1,64}$ (no path separators or '..')"
        )
    stim_dir = os.path.join(pm.m2m(sid), "stim_configs")
    path = _jailed(pm, os.path.join(stim_dir, f"{name}.json"))
    if path is None:
        raise ValueError("Free-hand config path must remain inside the project")
    kind = config.get("type", "U")
    if kind not in ("U", "M"):
        raise ValueError(f"type must be U or M; got {kind!r}")
    entries = config.get("electrode_positions", [])
    if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
        raise ValueError("electrode_positions must be a list of {label, x, y, z}")
    if not all(isinstance(e.get("label") or "", str) for e in entries):
        raise ValueError("electrode_positions[].label must be a string")
    # The file keys positions by label, so a repeated label would silently drop a position.
    labels = [entry.get("label") or f"E{i + 1}" for i, entry in enumerate(entries)]
    repeated = sorted({label for label in labels if labels.count(label) > 1})
    if repeated:
        raise ValueError(
            f"electrode labels must be unique; repeated: {', '.join(repeated)}"
        )
    positions = {
        label: [
            as_float(entry["x"], "electrode_positions[].x"),
            as_float(entry["y"], "electrode_positions[].y"),
            as_float(entry["z"], "electrode_positions[].z"),
        ]
        for label, entry in zip(labels, entries)
    }
    n = len(entries)
    if n % 2 or not const.is_valid_pair_count(n // 2):
        raise ValueError(
            f"{n} electrode positions; a placement needs 4 (TI) or a multiple of 4 "
            "from 8 (mTI)."
        )
    if (kind == "U") != (n == 2 * const.TI_ELECTRODE_PAIRS):
        raise ValueError(
            f"type {kind} does not fit {n} positions: U is 4 positions (TI), "
            "M is 8 or more (mTI)."
        )
    points = list(positions.values())
    check_electrode_pairs(list(zip(points[0::2], points[1::2])), xyz=True)
    os.makedirs(stim_dir, exist_ok=True)
    data = {
        "name": name,
        "type": kind,
        "electrode_positions": positions,
    }
    with open(path, "w") as f:
        json.dump(data, f, indent=2)
    return {
        "name": name,
        "type": data["type"],
        "electrode_positions": [
            {"label": label, "x": xyz[0], "y": xyz[1], "z": xyz[2]}
            for label, xyz in positions.items()
        ],
    }


def delete_freehand_config(pm: PathManager, sid: str, name: str) -> bool:
    """Remove a saved placement definition, leaving simulation outputs intact."""
    if not is_safe_name(name):
        raise ValueError("name must match ^[A-Za-z0-9_-]{1,64}$")
    if sid not in subject_ids(pm):
        return False
    path = _jailed(pm, os.path.join(pm.m2m(sid), "stim_configs", f"{name}.json"))
    if path is None or not os.path.isfile(path):
        return False
    try:
        os.unlink(path)
    except FileNotFoundError:
        return False
    return True


# ── project-level: group catalog, notes ─────────────────────────────────────


def group_catalog(pm: PathManager) -> dict:
    """Project-level group catalog: one row per run of every project-level writer.

    ``stats`` (``derivatives/ti-toolbox/stats/<type>/<name>/``, :meth:`PathManager.stats_output`),
    ``nilearn`` (``derivatives/ti-toolbox/nilearn_visuals/<subdir_name>/``, the
    ``tit.plotting.nilearn`` runner), ``group_analyses`` (one folder per group analyzer run under
    ``derivatives/ti-toolbox/group_analysis/``, :meth:`PathManager.group_analysis`) and
    ``nifti_average`` (``derivatives/ti-toolbox/nifti_average/<output_name>/``, the
    ``tit.stats.nifti_average`` runner); the last two list the files they wrote as ``artifacts``.
    ``tests/test_group_catalog_writers.py`` pins each reader against its writer.
    """

    def _subdirs(root: str) -> list[str]:
        if not _project_paths_safe(pm, root):
            return []
        try:
            return sorted(
                n
                for n in os.listdir(root)
                if not is_junk(n)
                and _project_paths_safe(pm, os.path.join(root, n))
                and os.path.isdir(os.path.join(root, n))
            )
        except OSError:
            return []

    stats = []
    stats_root = os.path.join(pm.ti_toolbox(), "stats")
    for analysis_type in _subdirs(stats_root):
        if analysis_type == "data":
            continue
        type_dir = os.path.join(stats_root, analysis_type)
        for name in _subdirs(type_dir):
            run_dir = os.path.join(type_dir, name)
            stats.append(
                {
                    "type": analysis_type,
                    "name": name,
                    "path": run_dir,
                    "created": _mtime_iso(run_dir),
                }
            )

    nilearn = []
    nilearn_root = os.path.join(pm.ti_toolbox(), "nilearn_visuals")
    for name in _subdirs(nilearn_root):
        path = os.path.join(nilearn_root, name)
        nilearn.append({"name": name, "path": path, "created": _mtime_iso(path)})

    def _artifacts(path: str) -> list[dict]:
        return [
            {
                "path": f["path"],
                "kind": f["kind"],
                "label": f["label"]
                .removesuffix(".nii.gz")
                .removesuffix(".json")
                .replace("_", " "),
            }
            for f in output_files(path, project_root=pm.project_dir)
        ]

    group_analyses = []
    group_root = os.path.join(pm.ti_toolbox(), "group_analysis")
    for name in _subdirs(group_root):
        path = os.path.join(group_root, name)
        group_analyses.append(
            {
                "name": name,
                "path": path,
                "created": _mtime_iso(path),
                "artifacts": _artifacts(path),
            }
        )

    nifti_average = []
    average_root = os.path.join(pm.ti_toolbox(), "nifti_average")
    for name in _subdirs(average_root):
        path = os.path.join(average_root, name)
        nifti_average.append(
            {
                "name": name,
                "path": path,
                "created": _mtime_iso(path),
                "artifacts": _artifacts(path),
            }
        )

    return {
        "stats": stats,
        "nilearn": nilearn,
        "group_analyses": group_analyses,
        "nifti_average": nifti_average,
    }


# ── group statistics detail ──────────────────────────────────────────────────

#: Files a ``tit.stats`` run writes, in the order the Results pane shows them, with the
#: label it shows them under. ``tit/stats/permutation.py`` names every one of these
#: literally; there is no manifest, so this table IS the contract between the two.
_STATS_FILE_LABELS = {
    "average_responders.nii.gz": "Group 1 average field",
    "average_non_responders.nii.gz": "Group 2 average field",
    "difference_map.nii.gz": "Difference map (group 1 − group 2)",
    "pvalues_map.nii.gz": "p-value map (−log10 p)",
    "t_statistics_map.nii.gz": "t-statistic map",
    "correlation_map.nii.gz": "Correlation map",
    "correlation_map_thresholded.nii.gz": "Correlation map (thresholded)",
    "average_efield.nii.gz": "Average field",
    "significant_voxels_mask.nii.gz": "Significant-voxel mask",
    "permutation_null_distribution.pdf": "Permutation null distribution",
    "cluster_size_mass_correlation.pdf": "Cluster size vs mass",
    "analysis_summary.txt": "Analysis summary",
    "permutation_details.txt": "Permutation details",
    "significant_clusters.csv": "Significant clusters",
    "surface_stats.msh": "Surface statistics map (fsaverage)",
    "surface_stats.json": "Surface statistics settings",
    "null_distribution.csv": "Permutation null distribution (table)",
    "cluster_subject_values.csv": "Cluster values per subject",
}

_STATS_KIND_BY_EXT = {
    ".pdf": "pdf",
    ".png": "image",
    ".csv": "csv",
    ".txt": "text",
    ".log": "log",
    ".msh": "mesh",
    ".json": "json",
}

#: ``Config:   test=unpaired  alt=two-sided  stat=mass  threshold=0.050  perms=1000 ...``
_STATS_CONFIG_LINE = re.compile(r"Config:\s+(.*)$")
_STATS_CONFIG_FIELD = re.compile(r"(\w+)=(\S+)")
#: ``Loaded 2 Responders: ['101', 'MNI152']``
_STATS_LOADED_LINE = re.compile(r"Loaded (\d+) (.+?): \[(.*)\]$")
_STATS_SHAPE_LINE = re.compile(r"Image shape: (\(.*?\))")
#: ``  Cluster 3: mass=41.20, size=118, p=0.0230 (SIGNIFICANT)``
_STATS_CLUSTER_LINE = re.compile(
    r"Cluster (\d+): (\w+)=([-\d.eE+]+), size=(\d+), p=([\d.eE+-]+)\s*\((\w+)\)"
)

#: The outcome lines the engine logs, as (regex, [labels]) -- the run writes no machine-readable
#: result file, so these are where the pane's "Key numbers" come from.
_STATS_RESULT_LINES = [
    (
        re.compile(r"Min p=([\d.eE+-]+) over (\d+) testable voxel"),
        ["Smallest uncorrected p", "Testable voxels"],
    ),
    (
        re.compile(r"p<0\.05: (\d+)\s*\("),
        ["Voxels at p < 0.05"],
    ),
    (
        re.compile(r"Clusters at p<[\d.]+ \(uncorrected, sign-separated\): (\d+)"),
        ["Candidate clusters"],
    ),
    (
        # ``... 812.40 mass units  (null ...`` for mass, ``... 12.00 voxels  (null ...`` for size
        # (``tit/stats/engine.py``): the number is read, whatever unit follows it.
        re.compile(r"Threshold \(p<[\d.]+\): ([\d.eE+-]+) "),
        ["Cluster threshold"],
    ),
    (
        re.compile(r"Significant: (\d+) clusters?, (\d+) voxels?"),
        ["Significant clusters", "Significant voxels"],
    ),
]

_STATS_CONFIG_LABELS = {
    "test": "Test",
    "alt": "Alternative",
    "corr": "Correlation",
    "stat": "Cluster statistic",
    "threshold": "Cluster-forming p",
    "perms": "Permutations",
    "alpha": "Cluster alpha",
    "jobs": "Parallel jobs",
}

#: The machine-readable record a surface (fsaverage) run writes beside ``surface_stats.msh``
#: (``tit.stats.surface._run_metadata`` through ``tit.source.fsaverage.write_fsaverage_msh``).
#: A surface run logs none of the lines :func:`_parse_stats_log` reads, so this sidecar and
#: ``significant_clusters.csv`` are where its pane's settings, groups and outcome come from.
_SURFACE_STATS_JSON = "surface_stats.json"


def _surface_stats_summary(run_dir: str, pm: PathManager) -> dict | None:
    """Config, groups and outcome of a surface run, read from the files it wrote.

    ``None`` when *run_dir* holds no surface record (every volume run). Values are formatted
    as the volume log formats them (``threshold=%.3f``), so both kinds of run read alike.
    """
    meta_path = _jailed(pm, os.path.join(run_dir, _SURFACE_STATS_JSON))
    meta = _read_json(meta_path) if meta_path else None
    if not isinstance(meta, dict):
        return None
    config: list[dict] = []

    def add(label: str, value: Any, fmt: str = "{}") -> None:
        if value is not None:
            try:
                config.append({"label": label, "value": fmt.format(value)})
            except (TypeError, ValueError):
                config.append({"label": label, "value": str(value)})

    add("Test", meta.get("test_type"))
    add("Alternative", meta.get("alternative"))
    add("Correlation", meta.get("correlation_type"))
    add("Cluster statistic", meta.get("cluster_stat"))
    add("Cluster-forming p", meta.get("cluster_threshold"), "{:.3f}")
    add("Permutations", meta.get("n_permutations"))
    add("Cluster alpha", meta.get("alpha"), "{:.3f}")
    add("Field", meta.get("field"))
    add("Surface", meta.get("fsaverage_spacing"), "fsaverage{}")

    groups: list[dict] = []
    if isinstance(meta.get("groups"), dict):
        for name, ids in meta["groups"].items():
            ids = [str(i) for i in ids or []]
            groups.append({"name": str(name), "n": len(ids), "subjects": ids})
    elif isinstance(meta.get("subjects"), list):
        ids = [str(i) for i in meta["subjects"]]
        groups.append({"name": "Subjects", "n": len(ids), "subjects": ids})

    results: list[dict] = []
    csv_path = _jailed(pm, os.path.join(run_dir, "significant_clusters.csv"))
    if csv_path and os.path.isfile(csv_path):
        try:
            with open(csv_path, newline="") as f:
                rows = list(csv.DictReader(f))
            vertices = sum(int(float(row.get("size") or 0)) for row in rows)
        except (OSError, ValueError):
            pass  # an unreadable table reports no outcome rather than a wrong one
        else:
            results.append({"label": "Significant clusters", "value": str(len(rows))})
            results.append({"label": "Significant vertices", "value": str(vertices)})
    return {"config": config, "groups": groups, "results": results}


def _stats_log_path(run_dir: str) -> str | None:
    """The newest ``*_analysis_<ts>.log`` in *run_dir*."""
    try:
        logs = sorted(
            n for n in os.listdir(run_dir) if n.endswith(".log") and not is_junk(n)
        )
    except OSError:
        return None
    return os.path.join(run_dir, logs[-1]) if logs else None


def _parse_stats_log(text: str) -> dict:
    """The run's inputs and its outcome, read from its own log.

    ``tit.stats`` writes no machine-readable config into the output directory -- the job's
    ``config.json`` lives under ``jobs/<job_id>/`` and is not reachable from the run
    directory. The run log's own header lines carry every input the pane shows (the config
    line, one ``Loaded N <group>: [ids]`` line per group, the image shape), and the cluster
    lines carry the outcome, so they are the source here. Every field is optional: a log
    truncated by a crash yields fewer rows, never a wrong one.
    """
    config: list[dict] = []
    results: list[dict] = []
    groups: list[dict] = []
    clusters: list[list] = []
    shape: str | None = None
    error: str | None = None
    for raw in text.splitlines():
        line = raw.split(" | ")[-1].strip() if " | " in raw else raw.strip()
        m = _STATS_CONFIG_LINE.search(line)
        if m and not config:
            for key, value in _STATS_CONFIG_FIELD.findall(m.group(1)):
                config.append(
                    {"label": _STATS_CONFIG_LABELS.get(key, key), "value": value}
                )
            continue
        m = _STATS_LOADED_LINE.search(line)
        if m:
            ids = [s.strip().strip("'\"") for s in m.group(3).split(",") if s.strip()]
            groups.append({"name": m.group(2), "n": int(m.group(1)), "subjects": ids})
            continue
        m = _STATS_SHAPE_LINE.search(line)
        if m:
            shape = m.group(1)
            continue
        m = _STATS_CLUSTER_LINE.search(line)
        if m:
            clusters.append(
                [
                    int(m.group(1)),
                    float(m.group(3)),
                    int(m.group(4)),
                    float(m.group(5)),
                    m.group(6),
                ]
            )
            continue
        for pattern, labels in _STATS_RESULT_LINES:
            m = pattern.search(line)
            if not m:
                continue
            for label, value in zip(labels, m.groups()):
                if label and not any(r["label"] == label for r in results):
                    results.append({"label": label, "value": value})
        if "| ERROR |" in raw or raw.startswith("ERROR"):
            error = line
    stat_name = next(
        (c["value"] for c in config if c["label"] == "Cluster statistic"), "mass"
    )
    return {
        "config": config,
        "results": results,
        "groups": groups,
        "image_shape": shape,
        "clusters": (
            {
                "columns": ["Cluster", stat_name, "Size (voxels)", "p", "Verdict"],
                "rows": clusters,
            }
            if clusters
            else None
        ),
        "error": error,
    }


def group_stats_detail(pm: PathManager, analysis_type: str, name: str) -> dict | None:
    """One ``derivatives/ti-toolbox/stats/<type>/<name>/`` run, read for the Results pane.

    ``None`` when the run directory does not exist. ``status`` is ``"ok"`` once the run has
    written something besides its log, and ``"empty"`` when it has not -- the state the
    maintainer hit, where a failed 2-vs-1 group comparison left a bare ``.log`` and the pane
    could say nothing about it. ``reason`` is then the log's own ERROR line, so the UI
    reports why instead of showing an empty file list.
    """
    if "/" in analysis_type or "/" in name or ".." in (analysis_type, name):
        return None
    run_dir = _jailed(pm, os.path.join(pm.ti_toolbox(), "stats", analysis_type, name))
    if run_dir is None or not os.path.isdir(run_dir):
        return None

    try:
        names = sorted(n for n in os.listdir(run_dir) if not is_junk(n))
    except OSError:
        names = []

    artifacts: list[dict] = []
    for filename in names:
        path = _jailed(pm, os.path.join(run_dir, filename))
        # A Gmsh options file rides beside its .msh; there is nothing in it to read.
        if path is None or not os.path.isfile(path) or filename.endswith(".opt"):
            continue
        if filename.endswith(".nii.gz") or filename.endswith(".nii"):
            kind = "nifti"
        else:
            kind = _STATS_KIND_BY_EXT.get(os.path.splitext(filename)[1], "file")
        artifacts.append(
            {
                "path": path,
                "kind": kind,
                "label": _STATS_FILE_LABELS.get(
                    filename, os.path.splitext(filename)[0].replace("_", " ")
                ),
            }
        )
    # The run's own files first, in the order the labels table lists them; anything else after.
    order = list(_STATS_FILE_LABELS)
    artifacts.sort(
        key=lambda a: (
            (
                order.index(os.path.basename(a["path"]))
                if os.path.basename(a["path"]) in order
                else len(order)
            ),
            a["path"],
        )
    )

    log_path = _stats_log_path(run_dir)
    log_path = _jailed(pm, log_path) if log_path else None
    parsed = {
        "config": [],
        "results": [],
        "groups": [],
        "image_shape": None,
        "clusters": None,
        "error": None,
    }
    if log_path:
        try:
            with open(log_path, encoding="utf-8", errors="replace") as f:
                parsed = _parse_stats_log(f.read())
        except OSError:
            pass
    surface = _surface_stats_summary(run_dir, pm)
    if surface:
        # The run's own machine-readable record wins over whatever its log happened to say.
        parsed.update({key: value for key, value in surface.items() if value})

    clusters = parsed["clusters"]
    csv_path = _jailed(pm, os.path.join(run_dir, "significant_clusters.csv"))
    if clusters is None and csv_path and os.path.isfile(csv_path):
        try:
            clusters = _read_csv_table(csv_path)
        except OSError:
            clusters = None

    produced = [a for a in artifacts if a["kind"] != "log"]
    status = "ok" if produced else "empty"
    reason = parsed["error"]
    if status == "empty" and not reason:
        reason = (
            "This run wrote no output files. Its log is the only record; open it for the "
            "last step it reached."
        )

    return {
        "type": analysis_type,
        "name": name,
        "path": run_dir,
        "created": _mtime_iso(run_dir),
        "status": status,
        "reason": reason,
        "config": parsed["config"],
        "results": parsed["results"],
        "groups": parsed["groups"],
        "image_shape": parsed["image_shape"],
        "clusters": clusters,
        "log": log_path,
        "artifacts": artifacts,
    }


def read_notes(pm: PathManager) -> dict:
    """Quick Notes content (``derivatives/ti-toolbox/notes.txt``)."""
    path = os.path.join(pm.ti_toolbox(), "notes.txt")
    if not _project_paths_safe(pm, path) or not os.path.isfile(path):
        return {"text": "", "updated_at": None}
    with open(path, encoding="utf-8") as f:
        text = f.read()
    return {"text": text, "updated_at": _mtime_iso(path)}


def write_notes(pm: PathManager, text: str) -> dict:
    """Replace Quick Notes content, atomically."""
    path = os.path.join(pm.ti_toolbox(), "notes.txt")
    tmp = f"{path}.tmp"
    if not _project_paths_safe(pm, path, tmp):
        raise ValueError("Notes paths must remain inside the project")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)
    return {"text": text, "updated_at": _mtime_iso(path)}
