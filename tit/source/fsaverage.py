#!/usr/bin/env simnibs_python
"""Project existing simulation field outputs onto an fsaverage template.

Complementary to :mod:`tit.source.forward`: where the forward pipeline lets a
researcher reconstruct EEG sources *onto* fsaverage, this pipeline puts the
*stimulation* fields on the same grid, so source activity and TI exposure can be
compared vertexwise.

For an already-completed TI simulation it reads the run's own central surface
(``<TI|mTI>/mesh/surfaces/<sim>_<TI|mTI>_central.msh``) and channel meshes and
morphs the requested scalar fields to fsaverage:

* ``TI_max``    -- orientation-maximized TI envelope |E| (central surface)
* ``TI_normal`` -- directional TI envelope along the cortical normal (central surface)
* ``hf_peak``   -- peak carrier field, max over channel sign combinations (Cassarà 2025, safety)
* ``hf_rms``    -- RMS carrier field over time, ``sqrt(tit.calc.hf_power)`` (V/m)

This path covers **both** standard TI and mTI. The two differ only in what the
finished run is called on disk, and each resolver here takes either:
:func:`_ti_max_overlay` reads ``TI_max`` from ``TI/mesh/surfaces`` or the same
quantity spelled ``mTI_max`` under ``mTI/mesh/surfaces``, :func:`_ti_normal_surface`
reads ``TI_normal`` from the same surface, and :func:`_carrier_volume_meshes` collects every
carrier volume mesh under ``high_Frequency/`` -- ``TDCS_1``/``TDCS_2`` for TI, and
``TDCS_A``..``TDCS_Z`` for mTI's N channels. ``hf_peak``/``hf_rms`` are then computed
over all N channel fields, not a hardcoded two.

``TI_max`` / ``TI_normal`` are read from the run's central surface;
``hf_peak`` / ``hf_rms`` are interpolated from the carrier **volume** meshes
using the same formulas as the volume output (:func:`tit.calc.hf_peak`,
:func:`tit.calc.hf_power`).

Unlike SimNIBS's native ``map_to_fsavg`` (which only runs at simulation time and
only emits ``TI_max``), this works *post-hoc* on any finished simulation and on
the derived ``TI_normal`` / ``hf_peak`` / ``hf_rms`` quantities.

Output, in ``<sim>/fsaverage/``: ``sub-<id>_sim-<sim>_space-fsaverage<N>_fields.msh``
-- the fsaverage central surfaces (lh nodes, then rh) with each field as a node
field, openable in Gmsh or the Viewer -- plus its ``.msh.opt`` Gmsh view and a
same-stem ``.json`` provenance sidecar (``subject_id``, ``simulation``,
``carrier_only``, ``fields``).

Runs under ``simnibs_python`` (reads SimNIBS meshes)::

    simnibs_python -m tit.source fsavg_config.json

See Also
--------
tit.source.config.FsavgMapConfig : Parameter object.
tit.source.forward.prepare_forward : The companion forward pipeline.
"""

from __future__ import annotations

import json
import logging
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np

from tit import constants as const
from tit.telemetry import track_operation
from tit.constants import FSAVG_NODES as _FSAVG_NODES
from tit.calc import hf_peak, hf_power
from tit.paths import get_path_manager, is_junk
from tit.source.config import FsavgMapConfig

logger = logging.getLogger(__name__)


def _read_surface_scalar(path: Path, field_name: str) -> np.ndarray:
    """Read a node scalar field from a central-surface overlay mesh."""
    from simnibs.mesh_tools import mesh_io

    mesh = mesh_io.read_msh(str(path))
    if field_name not in mesh.field:
        raise ValueError(f"{path} has no field {field_name!r}")
    return np.asarray(mesh.field[field_name].value, dtype=float).reshape(-1)


def _carrier_volume_meshes(pm, subject_id: str, sim: str) -> tuple[Path, ...]:
    """Locate the per-channel carrier VOLUME meshes for a simulation (N >= 2).

    The high-frequency volume meshes carry the full vector ``E``, so ``hf_peak`` /
    ``hf_rms`` are derived from them.
    """
    sim_dir = Path(pm.simulation(subject_id, sim))

    # The carrier volume meshes always live under high_Frequency/ (directly
    # before file organization, in mesh/ after); restrict to that subtree so
    # no surface elsewhere under the sim dir can be picked instead.
    # TI runs name them TDCS_1/TDCS_2; mTI renames to TDCS_A..Z on organize.
    matches = sorted(
        p
        for p in sim_dir.glob("high_Frequency/**/*_TDCS_*.msh")
        if not is_junk(p.name) and not p.name.endswith("_central.msh")
    )
    if len(matches) < 2:
        raise FileNotFoundError(
            f"Expected at least two carrier volume meshes under {sim_dir}, "
            f"found {len(matches)}"
        )
    return tuple(matches)


def _recorded_carrier_only(pm, subject_id: str, sim: str) -> bool:
    """Did the run record itself as a ΔF = 0 carrier-only control?

    Read from the run's own ``documentation/config.json`` (written by
    :func:`tit.sim.utils.create_simulation_config_file`), so a post-hoc
    projection adds the carriers the way the simulation did.  A run without
    the key predates carrier-only mode and is an ordinary TI run.

    Raises:
        OSError: the config cannot be read (every tit simulation writes one).
        ValueError: it is not JSON, or ``carrier_only`` is not a boolean --
            guessing would add a carrier-only run's carriers the wrong way.
    """
    path = Path(pm.simulation(subject_id, sim)) / "documentation" / "config.json"
    value = json.loads(path.read_text()).get("carrier_only", False)
    if not isinstance(value, bool):
        raise ValueError(f"{path}: carrier_only must be true or false, got {value!r}")
    return value


def _load_carrier_mesh(vol_path: Path):
    """Read a carrier volume mesh cropped to brain tissue, with its GM elements."""
    from simnibs.mesh_tools import mesh_io
    from simnibs.mesh_tools.mesh_io import ElementTags

    mesh = mesh_io.read_msh(str(vol_path)).crop_mesh(
        tags=[ElementTags.WM, ElementTags.GM, ElementTags.CSF]
    )
    gm_th = mesh.elm.get_tags(ElementTags.GM, return_element_numbers=True)
    return mesh, gm_th


def _interp_to_central(mesh, gm_th, field_name, central, hemispheres) -> np.ndarray:
    """Interpolate a named GM field onto the ``[lh; rh]`` central surface.

    Mirrors the pipeline's (and sleepTI's) volume->central interpolation for
    ``TI_max``.  Returns ``(n_lh + n_rh,)`` for a scalar field (e.g. ``magnE``)
    or ``(n_lh + n_rh, 3)`` for a vector field (e.g. ``E``).
    """
    field = mesh.field[field_name]
    return np.concatenate(
        [
            np.asarray(
                field.interpolate_to_surface(central[hemi], th_indices=gm_th).value,
                dtype=float,
            )
            for hemi in hemispheres
        ]
    )


def _ti_max_overlay(pm, subject_id: str, sim: str) -> tuple[Path, str]:
    """Central-surface overlay path and the field name it carries.

    TI runs write ``TI_max`` under ``TI/mesh/surfaces``; mTI runs write the
    same quantity as ``mTI_max`` under ``mTI/mesh/surfaces``.
    """
    ti_path = Path(pm.ti_central_surface(subject_id, sim))
    if ti_path.exists():
        return ti_path, "TI_max"
    mti_path = Path(pm.mti_central_surface(subject_id, sim))
    if mti_path.exists():
        return mti_path, "mTI_max"
    raise FileNotFoundError(
        f"TI central-surface overlay not found: {ti_path} (nor {mti_path})"
    )


def _ti_normal_surface(pm, subject_id: str, sim: str) -> Path:
    """The run's central surface, which carries ``TI_normal``.

    A run made before the surface carried it gains it first
    (:func:`tit.volume_fields.ensure_mesh_fields`, which logs what it writes).
    """
    from tit.tools.msh_fields import msh_field_names
    from tit.volume_fields import ensure_mesh_fields

    path = _ti_max_overlay(pm, subject_id, sim)[0]
    if "TI_normal" not in (msh_field_names(path) or ()):
        ensure_mesh_fields(subject_id, sim, [], say=logger.info)
    return path


def _morph_split(
    values: np.ndarray, n_lh: int, n_rh: int, morph, hemispheres
) -> np.ndarray:
    """Split a per-hemisphere central-surface scalar and morph each to fsaverage.

    The values are concatenated in ``hemispheres`` order, so we split in that
    same order (rather than assuming lh first) -- keeping the split aligned with
    however :func:`_interp_to_central` / the central overlay were concatenated.
    """
    if values.shape[0] != n_lh + n_rh:
        raise ValueError(
            f"overlay has {values.shape[0]} nodes, expected {n_lh + n_rh} (lh+rh)"
        )
    counts = {"lh": n_lh, "rh": n_rh}
    out: list[np.ndarray] = []
    offset = 0
    for hemi in hemispheres:
        n = counts[hemi]
        out.append(np.asarray(morph[hemi].resample(values[offset : offset + n]), float))
        offset += n
    return np.concatenate(out)


def _compute_fields(
    pm, subject_id: str, sim: str, cfg: FsavgMapConfig, carrier_only: bool
) -> dict[str, np.ndarray]:
    """Project the requested fields for one (subject, simulation) to fsaverage.

    *carrier_only* is the run's recorded mode (:func:`_recorded_carrier_only`): the
    channel fields add coherently in ``hf_peak``/``hf_rms``.
    """
    from simnibs.mesh_tools import mesh_io
    from simnibs.utils.file_finder import SubjectFiles
    from simnibs.utils.transformations import cross_subject_map

    m2m = Path(pm.m2m(subject_id))
    subject_files = SubjectFiles(subpath=str(m2m))
    morph = cross_subject_map(
        subject_files, "fsaverage", subsampling_to=cfg.fsaverage_spacing
    )
    central = mesh_io.load_subject_surfaces(subject_files, "central")
    hemispheres = subject_files.hemispheres
    n_lh, n_rh = central["lh"].nodes.nr, central["rh"].nodes.nr

    # Each field is projected independently so one bad input (e.g. a missing
    # carrier overlay) drops only that field, not the others.
    out: dict[str, np.ndarray] = {}
    errors: list[str] = []
    expected = _FSAVG_NODES[cfg.fsaverage_spacing]

    def _project(name: str, compute) -> None:
        if name not in cfg.fields:
            return
        try:
            arr = _morph_split(compute(), n_lh, n_rh, morph, hemispheres)
            if arr.shape[0] != expected:
                raise ValueError(
                    f"expected {expected} fsaverage{cfg.fsaverage_spacing} nodes, "
                    f"got {arr.shape[0]}"
                )
            out[name] = arr
        except Exception as exc:  # noqa: BLE001 - per-field, keep the rest
            errors.append(f"{name}: {exc!r}")

    def _ti_max_scalar() -> np.ndarray:
        path, field_name = _ti_max_overlay(pm, subject_id, sim)
        return _read_surface_scalar(path, field_name)

    _project("TI_max", _ti_max_scalar)
    _project(
        "TI_normal",
        lambda: _read_surface_scalar(
            _ti_normal_surface(pm, subject_id, sim), "TI_normal"
        ),
    )
    if "hf_peak" in cfg.fields or "hf_rms" in cfg.fields:
        try:
            vols = _carrier_volume_meshes(pm, subject_id, sim)
            # Every channel field derives from the full vector E of its FEM volume
            # mesh -- interpolate once per channel.
            e_fields = []
            for vol in vols:
                m, gm = _load_carrier_mesh(vol)
                e_fields.append(
                    _interp_to_central(m, gm, "E", central, hemispheres).reshape(-1, 3)
                )
        except Exception as exc:  # noqa: BLE001 - shared carrier read; skip both
            errors.append(f"carriers: {exc!r}")
        else:
            # Cassarà 2025 carrier fields (same formulas as the volume output).
            _project("hf_peak", lambda: hf_peak(e_fields, coherent=carrier_only))
            _project(
                "hf_rms", lambda: np.sqrt(hf_power(e_fields, coherent=carrier_only))
            )

    if not out:
        raise ValueError(
            f"no fields projected for {subject_id}/{sim}: " + "; ".join(errors)
        )
    if errors:
        logger.warning(
            "partial fsaverage projection for %s/%s: %s",
            subject_id,
            sim,
            "; ".join(errors),
        )
    return out


def write_fsaverage_msh(
    path: Path, maps: dict[str, np.ndarray], spacing: int, provenance: dict
) -> None:
    """Write ``[lh; rh]`` fsaverage values as a viewable SimNIBS surface mesh.

    Follows SimNIBS's own ``fsavg_overlays/<name>_fsavg.msh`` (``join_and_write`` in
    :func:`simnibs.utils.transformations.middle_gm_interpolation`): the template
    central surfaces joined lh then rh, one node field per quantity, and the Gmsh
    ``.opt`` view beside it.  The template shares its vertex numbering with the
    sphere :func:`cross_subject_map` resamples onto, so value ``i`` lands on node
    ``i`` (``tests/numerical/test_fsaverage_msh.py``).  ``.msh`` carries no free
    metadata, so *provenance* goes to a same-stem ``.json`` sidecar (BIDS style).
    """
    from simnibs.mesh_tools import mesh_io

    surfs = mesh_io.load_fsaverage_template("central", spacing)
    mesh = surfs["lh"].join_mesh(surfs["rh"])
    for name, values in maps.items():
        mesh.add_node_field(np.asarray(values, dtype=float), name)
    path.parent.mkdir(parents=True, exist_ok=True)
    mesh_io.write_msh(mesh, str(path))
    mesh.view(visible_fields=next(iter(maps))).write_opt(str(path))
    path.with_suffix(".json").write_text(
        json.dumps({**provenance, "fields": list(maps)}, indent=2) + "\n"
    )


def read_fsaverage_fields(path: Path) -> dict[str, np.ndarray]:
    """Every node field of a mesh written by :func:`write_fsaverage_msh`.

    Uses SimNIBS's reader: every caller (``tit.stats``, ``tit.plotting``,
    scripts) runs under ``simnibs_python``, like the writer.
    """
    from simnibs.mesh_tools import mesh_io

    mesh = mesh_io.read_msh(str(path))
    return {
        name: np.asarray(data.value, dtype=np.float64).reshape(-1)
        for name, data in mesh.field.items()
    }


def read_fsaverage_field(path: Path, field: str) -> np.ndarray:
    """One node field of a mesh written by :func:`write_fsaverage_msh`."""
    fields = read_fsaverage_fields(path)
    if field not in fields:
        raise KeyError(
            f"{path.name} has no field {field!r}; available: {sorted(fields)}"
        )
    return fields[field]


def project_subject(
    subject_id: str,
    sim: str,
    cfg: FsavgMapConfig,
) -> tuple[str, str, str]:
    """Project one (subject, simulation) and write it as an fsaverage ``.msh``.

    Returns ``(subject_id, status, message)`` where status is one of
    ``{"ok", "partial", "cached", "failed"}`` so batch runs can record and
    continue; "partial" means some requested fields could not be projected.
    """
    from dataclasses import replace

    from tit.source.config import VALID_FSAVG_FIELDS
    from tit.tools.msh_fields import msh_field_names

    pm = get_path_manager()
    out_path = Path(pm.sim_fsaverage_fields(subject_id, sim, cfg.fsaverage_spacing))
    try:
        carrier_only = _recorded_carrier_only(pm, subject_id, sim)
        if carrier_only:
            # A carrier-only control has no TI envelope: TI_max / TI_normal cannot
            # exist. The default (all-fields) request means "what this run has";
            # an explicit selection naming a TI field is refused.
            ti = {"TI_max", "TI_normal"} & set(cfg.fields)
            if ti and tuple(cfg.fields) != VALID_FSAVG_FIELDS:
                raise ValueError(
                    f"{sorted(ti)} cannot be projected: {sim} is a carrier-only run "
                    "with no TI envelope; request hf_peak / hf_rms."
                )
            cfg = replace(cfg, fields=tuple(f for f in cfg.fields if f not in ti))
        if out_path.exists() and not cfg.overwrite:
            names = msh_field_names(out_path)  # None: could not tell, keep the file
            if names is None or set(cfg.fields) <= names:
                return subject_id, "cached", out_path.name
        maps = _compute_fields(pm, subject_id, sim, cfg, carrier_only)
    except Exception as exc:  # noqa: BLE001 - record per-subject and continue
        return subject_id, "failed", repr(exc)
    write_fsaverage_msh(
        out_path,
        maps,
        cfg.fsaverage_spacing,
        {"subject_id": subject_id, "simulation": sim, "carrier_only": carrier_only},
    )
    medians = ", ".join(f"{k} med={np.median(v):.3f}" for k, v in maps.items())
    missing = [f for f in cfg.fields if f not in maps]
    if missing:
        return subject_id, "partial", f"{medians} -> {out_path.name}; missing {missing}"
    return subject_id, "ok", f"{medians} -> {out_path.name}"


@track_operation(const.TELEMETRY_OP_SOURCE_FSAVERAGE)
def project_fields_to_fsaverage(
    subjects: list[tuple[str, str]],
    cfg: FsavgMapConfig,
) -> list[tuple[str, str, str]]:
    """Project field outputs to fsaverage for many (subject, simulation) pairs.

    Parameters
    ----------
    subjects : list of (str, str)
        ``(subject_id, simulation_name)`` pairs to project.
    cfg : FsavgMapConfig
        Field selection, fsaverage spacing, worker count, overwrite flag.

    Returns
    -------
    list of (str, str, str)
        Per-pair ``(subject_id, status, message)`` results.
    """
    workers = max(1, min(cfg.workers, len(subjects))) if subjects else 1
    logger.info("Projecting %d simulation(s) with %d worker(s)", len(subjects), workers)

    results: list[tuple[str, str, str]] = []
    if workers == 1:
        for subject_id, sim in subjects:
            res = project_subject(subject_id, sim, cfg)
            _log_result(res)
            results.append(res)
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futures = {
                pool.submit(project_subject, sid, sim, cfg): (sid, sim)
                for sid, sim in subjects
            }
            for future in as_completed(futures):
                res = future.result()
                _log_result(res)
                results.append(res)
    return results


def _log_result(result: tuple[str, str, str]) -> None:
    subject_id, status, msg = result
    tag = {"ok": "✓", "partial": "PARTIAL", "cached": "CACHED", "failed": "✗ FAILED"}
    tag = tag.get(status, status)
    print(f"[{tag}] {subject_id}: {msg}", flush=True)
