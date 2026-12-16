"""Which raw BIDS file is this subject's T1w, T2w, DWI, fieldmap or CT.

One resolver, on pybids, answers that question for every caller: charm, FastSurfer,
FreeSurfer, the pre-processing input check, the plan, QSIPrep and the DTI grid check.
Session folders (``sub-X/ses-Y/anat``), ``acq-``/``run-`` variants and inherited
sidecars are found the way the BIDS specification and QSIPrep read them.

Selection rule: several candidates and no filter is an error that lists them, never a
silent pick. The one exception keeps existing projects working: the plain
``sub-X/anat/sub-X_T1w.nii[.gz]`` (or ``_T2w``) wins over its variants when no filter is
set. Where one image exists as both ``.nii.gz`` and ``.nii``, the ``.nii.gz`` is used.

*bids_filters* has the shape of fMRIPrep's and QSIPrep's ``--bids-filter-file``:
``{"t1w": {"session": "01", "acquisition": "mprage"}, "t2w": {...}, "dwi": {...},
"fmap": {...}}``; pybids entity names; a value is a label, an integer, a list of them,
or ``None`` for "this entity must be absent".

pybids is imported lazily: :func:`datatype_dirs` and :func:`validate_filters` are
stdlib-only, so the catalog and ``tit launch`` never import it.
"""

from __future__ import annotations

import glob
import json
import os
import re
from pathlib import Path
from typing import Any, Mapping

from tit.paths import resolve_under

#: Scan name -> (datatype, suffix).
SCANS: dict[str, tuple[str, str]] = {
    "T1w": ("anat", "T1w"),
    "T2w": ("anat", "T2w"),
    "dwi": ("dwi", "dwi"),
    "epi": ("fmap", "epi"),
    "ct": ("anat", "ct"),
}

#: ``bids_filters`` key -> the scan it selects (QSIPrep's query names).
FILTER_KEYS: dict[str, str] = {"t1w": "T1w", "t2w": "T2w", "dwi": "dwi", "fmap": "epi"}

#: Entities a filter may name: pybids' BIDS config minus the ones the resolver sets
#: itself (subject, datatype, suffix, extension) and two that are not entities of an
#: image. ``tests/test_bids.py`` checks this against the installed pybids config.
FILTER_ENTITIES: tuple[str, ...] = (
    "session",
    "sample",
    "task",
    "tracksys",
    "acquisition",
    "nucleus",
    "volume",
    "ceagent",
    "staining",
    "tracer",
    "reconstruction",
    "direction",
    "run",
    "proc",
    "modality",
    "echo",
    "flip",
    "inv",
    "mt",
    "part",
    "recording",
    "space",
    "chunk",
)

_LABEL = re.compile(r"^[A-Za-z0-9+]+$")
_IMAGE_EXTENSIONS = [".nii.gz", ".nii"]
#: Entities that describe what a file is, not which variant: never shown or pinned.
_FIXED = {"subject", "datatype", "suffix", "extension", "fmap"}


class BidsInputError(ValueError):
    """The subject's input cannot be chosen: several candidates, or the filter matches none."""


# -- filters -----------------------------------------------------------------------------


def validate_filters(filters: object) -> dict[str, dict[str, Any]] | None:
    """Return *filters* unchanged if it has the documented shape, else raise ``ValueError``."""
    if filters is None:
        return None
    if not isinstance(filters, Mapping):
        raise ValueError("bids_filters must be an object keyed by t1w, t2w, dwi, fmap")
    for key, entities in filters.items():
        if key not in FILTER_KEYS:
            raise ValueError(
                f"bids_filters key {key!r} is not one of {', '.join(FILTER_KEYS)}"
            )
        if not isinstance(entities, Mapping):
            raise ValueError(f"bids_filters.{key} must be an object of BIDS entities")
        for entity, value in entities.items():
            if entity not in FILTER_ENTITIES:
                raise ValueError(
                    f"bids_filters.{key}: {entity!r} is not a BIDS entity a filter may "
                    f"name (one of {', '.join(FILTER_ENTITIES)})"
                )
            values = value if isinstance(value, list) else [value]
            if isinstance(value, list) and not value:
                raise ValueError(f"bids_filters.{key}.{entity} is an empty list")
            for item in values:
                if item is None and not isinstance(value, list):
                    continue
                ok = (isinstance(item, int) and not isinstance(item, bool)) or (
                    isinstance(item, str) and _LABEL.match(item)
                )
                if not ok:
                    raise ValueError(
                        f"bids_filters.{key}.{entity}: {item!r} is not a BIDS label "
                        "(letters and digits), an integer, or null"
                    )
    return dict(filters)


def _scan_filter(filters: Mapping | None, scan: str) -> dict[str, Any]:
    key = {s: k for k, s in FILTER_KEYS.items()}.get(scan)
    return dict((filters or {}).get(key) or {})


# -- the layout --------------------------------------------------------------------------


def _config(root: str, subject_id: str) -> dict:
    """pybids' BIDS config, made to read only the path below *root* and not the id.

    pybids matches each entity's regex against the *absolute* path, so a project at
    ``/data/study_acq-x`` gave every file ``acquisition="x"``, and an id like
    ``a_ses-1`` gave its files ``session="1"``. Each pattern is made to start its
    search after the root, and refused where the text before it is ``sub-`` plus a
    prefix of the id. The subject pattern accepts the ``_`` and ``-`` our ids allow.
    """
    import bids

    path = Path(bids.__file__).parent / "layout" / "config" / "bids.json"
    config = json.loads(path.read_text(encoding="utf-8"))
    after_root = "(?s)^.{%d}.*?" % len(root)
    not_in_id = "".join(
        f"(?<!sub-{re.escape(subject_id[:i])})"
        for i, char in enumerate(subject_id)
        if char == "_"
    )
    for entity in config["entities"]:
        pattern = entity.get("pattern")
        if not pattern or pattern.endswith("$"):
            continue  # suffix, extension: anchored at the end, nothing to leak
        if entity["name"] == "subject":
            pattern = r"[/\\]+sub-([a-zA-Z0-9_-]+?)[/\\]"
        entity["pattern"] = after_root + not_in_id + pattern
    return config


def _layout(project_dir: str | os.PathLike, subject_id: str, *, metadata: bool = False):
    """A pybids layout of one subject: other subjects, ``derivatives/``,
    ``sourcedata/`` and hidden files are never read, so their broken JSON cannot stop
    this one. Raises :class:`BidsInputError` naming a sidecar that is not valid JSON."""
    from bids import BIDSLayout, BIDSLayoutIndexer

    root = str(Path(project_dir).absolute())
    ignore = [
        re.compile(r"^/(?!sub-|[^/]+$)"),
        re.compile(rf"^/sub-(?!{re.escape(subject_id)}(/|$))[^/]*(/|$)"),
        re.compile(r"/\."),
    ]
    indexer = BIDSLayoutIndexer(validate=False, index_metadata=metadata, ignore=ignore)
    try:
        return BIDSLayout(
            root,
            validate=False,
            config=[_config(root, subject_id)],
            indexer=indexer,
        )
    except (OSError, ValueError) as exc:
        raise BidsInputError(
            f"sub-{subject_id}: cannot read the BIDS files: {exc}"
        ) from exc


def _subject_dir(project_dir: str | os.PathLike, subject_id: str) -> str:
    """``<project>/sub-<id>``; ``ValueError`` if the id would lead out of the project."""
    return resolve_under(os.path.abspath(project_dir), f"sub-{subject_id}")


def _files(
    project_dir, subject_id: str, scan: str, entities: Mapping[str, Any]
) -> list:
    """The subject's *scan* images matching *entities*, one per image (no ``.nii`` twin)."""
    from bids.layout import Query

    if not os.path.isdir(_subject_dir(project_dir, subject_id)):
        return []
    layout = _layout(project_dir, subject_id)

    datatype, suffix = SCANS[scan]
    query = {k: (Query.NONE if v is None else v) for k, v in entities.items()}
    files = layout.get(
        subject=subject_id,
        datatype=datatype,
        suffix=suffix,
        extension=_IMAGE_EXTENSIONS,
        **query,
    )
    # A link whose target is missing (a datalad/git-annex file never fetched) is no
    # image: returning it would let a replace delete what its rerun cannot rebuild.
    broken = [f.path for f in files if not os.path.isfile(f.path)]
    files = [f for f in files if f.path not in broken]
    if broken and not files:
        raise BidsInputError(
            f"sub-{subject_id}: {_describe(project_dir, broken)} "
            f"{'is a link' if len(broken) == 1 else 'are links'} whose content is "
            "not downloaded (with DataLad: datalad get <path>)."
        )
    gz = {f.path[: -len(".nii.gz")] for f in files if f.path.endswith(".nii.gz")}
    return [f for f in files if not (f.path.endswith(".nii") and f.path[:-4] in gz)]


def _entities(bids_file) -> dict[str, Any]:
    return {
        k: v for k, v in sorted(bids_file.get_entities().items()) if k not in _FIXED
    }


# -- public API --------------------------------------------------------------------------


def find_images(
    project_dir: str | os.PathLike,
    subject_id: str,
    scan: str,
    filters: Mapping | None = None,
) -> list[Path]:
    """Every *scan* image of the subject that *filters* allows, sorted."""
    files = _files(project_dir, subject_id, scan, _scan_filter(filters, scan))
    return sorted(Path(f.path) for f in files)


def candidates(
    project_dir: str | os.PathLike, subject_id: str, scan: str
) -> list[dict[str, Any]]:
    """Every *scan* image of the subject, unfiltered, as ``{path, entities}``.

    ``path`` is the absolute path; ``entities`` are the ones that tell variants apart
    (session, acquisition, run, ...), as pybids names them.
    """
    files = _files(project_dir, subject_id, scan, {})
    return [
        {"path": Path(f.path), "entities": _entities(f)}
        for f in sorted(files, key=lambda f: f.path)
    ]


def _plain(project_dir: str | os.PathLike, subject_id: str, scan: str) -> list[Path]:
    anat = Path(project_dir).absolute() / f"sub-{subject_id}" / "anat"
    return [anat / f"sub-{subject_id}_{scan}{ext}" for ext in _IMAGE_EXTENSIONS]


def _describe(project_dir, paths) -> str:
    root = Path(project_dir).absolute()
    return ", ".join(Path(p).relative_to(root).as_posix() for p in paths)


def select_anat(
    project_dir: str | os.PathLike,
    subject_id: str,
    scan: str,
    filters: Mapping | None = None,
) -> Path | None:
    """The subject's one *scan* (``"T1w"`` or ``"T2w"``) image, or ``None`` if it has none.

    Raises
    ------
    BidsInputError
        Several images remain and the plain ``sub-X/anat/sub-X_<scan>`` is not one
        of them (or a filter is set), or a filter is set and matches none.
    """
    if scan not in ("T1w", "T2w"):
        raise ValueError(f"select_anat reads T1w or T2w, not {scan!r}")
    wanted = _scan_filter(filters, scan)
    found = find_images(project_dir, subject_id, scan, filters)
    if len(found) == 1:
        return found[0]
    key = scan.lower()
    if not found:
        if not wanted:
            return None
        every = find_images(project_dir, subject_id, scan)
        raise BidsInputError(
            f"sub-{subject_id}: no {scan} image matches bids_filters.{key} "
            f"{json.dumps(wanted)}; the subject has "
            f"{_describe(project_dir, every) if every else 'none'}."
        )
    if not wanted:
        plain = next(
            (p for p in _plain(project_dir, subject_id, scan) if p in found), None
        )
        if plain is not None:
            return plain
    raise BidsInputError(
        f"sub-{subject_id} has {len(found)} {scan} images and none is selected: "
        f"{_describe(project_dir, found)}. Choose one with bids_filters.{key} "
        '(for example {"session": "01"}).'
    )


def pin_filter(chosen: Path, others: list[dict[str, Any]]) -> dict[str, Any]:
    """The filter that selects *chosen* and none of *others* (``candidates`` rows).

    *chosen*'s own entities, plus ``None`` for every entity another candidate has and
    it lacks. Images that differ only by extension cannot be told apart by a filter.
    """
    mine = next(c["entities"] for c in others if Path(c["path"]) == Path(chosen))
    absent = {k for c in others for k in c["entities"]} - set(mine)
    return {**mine, **dict.fromkeys(sorted(absent))}


def qsiprep_filter(
    project_dir: str | os.PathLike,
    subject_id: str,
    filters: Mapping | None = None,
) -> dict[str, dict[str, Any]] | None:
    """QSIPrep's ``--bids-filter-file`` content for the subject, or ``None`` if unneeded.

    QSIPrep queries pybids itself, so with several T1w it would read them all; the
    filter pins exactly the T1w :func:`select_anat` chose, so the DTI grid check
    compares against the image QSIPrep registered to. The run's ``t2w``, ``dwi`` and
    ``fmap`` filters pass through unchanged. Raises :class:`BidsInputError` as
    :func:`select_anat` does.
    """
    out = {
        key: dict(value)
        for key, value in (filters or {}).items()
        if key in ("t2w", "dwi", "fmap") and value
    }
    t1w = select_anat(project_dir, subject_id, "T1w", filters)
    every = candidates(project_dir, subject_id, "T1w")
    if t1w is not None and len(every) > 1:
        out["t1w"] = pin_filter(t1w, every)
    return out or None


def sidecar_metadata(path: str | os.PathLike) -> dict[str, Any]:
    """The JSON metadata of a BIDS image with inheritance applied: nearest file wins.

    Raises :class:`BidsInputError` naming a sidecar of this subject (or the dataset
    root) that is not valid JSON.
    """
    root, subject_id = _root_and_subject(path)
    layout = _layout(root, subject_id, metadata=True)
    return dict(layout.get_metadata(str(Path(path).absolute())))


def gradient_file(path: str | os.PathLike, kind: str) -> Path | None:
    """The ``.bval`` or ``.bvec`` (*kind* ``"bval"``/``"bvec"``) that applies to a DWI
    image under BIDS inheritance, or ``None``."""
    if kind not in ("bval", "bvec"):
        raise ValueError(f"kind must be bval or bvec, not {kind!r}")
    root, subject_id = _root_and_subject(path)
    layout = _layout(root, subject_id)
    found = layout.get_nearest(
        str(Path(path).absolute()),
        extension=f".{kind}",
        suffix="dwi",
        all_=False,
        full_search=True,
    )
    return Path(found) if found else None


def _root_and_subject(path: str | os.PathLike) -> tuple[Path, str]:
    """Dataset root and subject id of a file inside ``<root>/sub-<id>/...``."""
    parts = Path(path).absolute().parts
    for i in range(len(parts) - 2, 0, -1):  # the nearest sub-* folder, not the file
        if parts[i].startswith("sub-"):
            return Path(*parts[:i]), parts[i][4:]
    raise ValueError(f"{path} is not inside a sub-<id> folder")


def datatype_dirs(
    project_dir: str | os.PathLike, subject_id: str, datatype: str
) -> list[Path]:
    """``sub-X/<datatype>`` and every ``sub-X/ses-*/<datatype>`` that is a folder.

    Stdlib only, for callers that look at many subjects (the catalog) or at a
    derivatives tree laid out like the raw one (QSIPrep output).
    """
    base = _subject_dir(project_dir, subject_id)
    found = [os.path.join(base, datatype)]
    found += glob.glob(os.path.join(glob.escape(base), "ses-*", glob.escape(datatype)))
    return sorted(Path(p) for p in found if os.path.isdir(p))
