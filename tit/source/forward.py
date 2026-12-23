#!/usr/bin/env simnibs_python
"""Rebuild MNE-compatible EEG forward solutions from SimNIBS head models.

For a subject with an existing ``m2m_<id>`` head model, :func:`prepare_forward`
produces the three files an MNE source-reconstruction needs:

* ``sub-<id>_net-<net>-fwd.fif``   -- the forward solution (gain matrix)
* ``sub-<id>_net-<net>-src.fif``   -- the cortical source space
* ``sub-<id>_net-<net>-morph.h5``  -- a SourceMorph onto fsaverage

plus the point-electrode leadfield (``*_leadfield.hdf5``) and the head<->MRI
transform (``*-trans.fif``) they are derived from.  All outputs land under
``derivatives/SimNIBS/sub-<id>/forward/`` -- a namespace distinct from the
optimizer's ``leadfields/`` (which uses *modeled* electrodes for stimulation
dose; the EEG forward uses *point* electrodes per the SimNIBS EEG convention).

The expensive FEM leadfield is computed at most once per (subject, net, net CSV,
head mesh): ``sub-<id>_net-<net>-provenance.json`` records the sha256 of the net
CSV and head mesh (and the fsaverage spacing of the assembled files), and a
re-run reuses the leadfield / MNE files only when they match exactly.

Runs under ``simnibs_python`` (imports both ``mne`` and ``simnibs``)::

    simnibs_python -m tit.source forward_config.json

See Also
--------
tit.source.config.ForwardConfig : Parameter object.
tit.source.fsaverage.project_fields_to_fsaverage : The companion field-mapping
    pipeline that puts simulation fields on the same fsaverage grid.
"""

from __future__ import annotations

import csv
import itertools
import json
import logging
import multiprocessing as mp
import subprocess
import sys
from pathlib import Path

import mne
import numpy as np

from tit import constants as const
from tit.telemetry import track_operation
from tit.mesh_identity import sha256_file
from tit.paths import get_path_manager
from tit.source.config import ForwardConfig

logger = logging.getLogger(__name__)

# Leading bytes of a macOS AppleDouble (``._*``) placeholder left on some network
# / external volumes; such stand-ins masquerade as the real file and must be
# treated as missing.
_APPLEDOUBLE_MAGIC = b"\x00\x05\x16\x07"


def _is_numeric(value: str) -> bool:
    try:
        float(value)
        return True
    except ValueError:
        return False


def _read_simnibs_montage(
    m2m_dir: Path,
    montage_name: str,
) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
    """Read electrode + fiducial positions (metres) from a SimNIBS net CSV."""
    eeg_csv = m2m_dir / "eeg_positions" / f"{montage_name}.csv"
    if not eeg_csv.exists():
        raise FileNotFoundError(f"EEG net not found: {eeg_csv}")

    electrodes: dict[str, np.ndarray] = {}
    fiducials: dict[str, np.ndarray] = {}
    with open(eeg_csv) as handle:
        reader = csv.reader(handle)
        first_row = next(reader)
        is_header = not _is_numeric(first_row[1])
        rows = reader if is_header else itertools.chain([first_row], reader)
        for row in rows:
            pos = np.array([float(row[1]), float(row[2]), float(row[3])]) / 1000.0
            if row[0].startswith("Electrode") or row[0].startswith("Reference"):
                electrodes[row[4]] = pos
            elif row[0] == "Fiducial":
                fiducials[row[4]] = pos

    required_fids = {"LPA", "Nz", "RPA"}
    missing_fids = required_fids - set(fiducials)
    if missing_fids:
        raise ValueError(f"{eeg_csv} missing fiducials: {sorted(missing_fids)}")
    if not electrodes:
        raise ValueError(f"{eeg_csv} contains no electrodes")
    return electrodes, fiducials


def _check_recording_geometry(
    info: mne.Info | None, trans: mne.transforms.Transform | None
) -> None:
    """Refuse a recording geometry that would give a wrong or unclear transform.

    Run before any FEM work.  An ``info`` without the three cardinal points
    would fail deep inside MNE, and one whose cardinals MNE filled in itself
    would coregister silently to the wrong head frame.
    """
    if info is not None and trans is not None:
        raise ValueError("pass info or trans, not both")
    if trans is not None and (trans["from"] != 4 or trans["to"] != 5):
        raise ValueError("trans must map MNE head (4) to MRI (5) coordinates")
    if info is None:
        return
    fiff = mne.io.constants.FIFF
    dig = info["dig"] or ()
    axis = {
        fiff.FIFFV_POINT_LPA: (-1.0, 0.0, 0.0),
        fiff.FIFFV_POINT_NASION: (0.0, 1.0, 0.0),
        fiff.FIFFV_POINT_RPA: (1.0, 0.0, 0.0),
    }
    fids = {
        d["ident"]: np.asarray(d["r"], float)
        for d in dig
        if d["kind"] == fiff.FIFFV_POINT_CARDINAL and d["ident"] in axis
    }
    if len(fids) < 3:
        raise ValueError(
            "info must carry digitized LPA, Nasion and RPA cardinal points "
            "in info['dig']"
        )
    # set_montage on a montage without fiducials appends the missing ones at
    # axis * R, R the mean radius of the head-frame points already there; a
    # real digitization never lands exactly on that radius.
    radii = [
        float(np.linalg.norm(d["r"]))
        for d in dig
        if d["kind"] != fiff.FIFFV_POINT_CARDINAL
        and d["coord_frame"] == fiff.FIFFV_COORD_HEAD
        and not np.isnan(d["r"]).any()
    ]
    for n in (1, 2, 3):
        for filled in itertools.combinations(axis, n):
            kept = [float(np.linalg.norm(fids[i])) for i in axis if i not in filled]
            if not radii + kept:
                continue
            radius = np.mean(radii + kept)
            if all(
                np.allclose(fids[i], np.multiply(axis[i], radius), rtol=0, atol=1e-6)
                for i in filled
            ):
                raise ValueError(
                    "info's LPA, Nasion and RPA cardinal points were filled in by "
                    "MNE, not digitized: set a montage that carries the "
                    "recording's own fiducials"
                )


def _build_montage_info(
    electrodes: dict[str, np.ndarray],
    fiducials: dict[str, np.ndarray],
    *,
    info: mne.Info | None = None,
    trans: mne.transforms.Transform | None = None,
) -> tuple[mne.Info, mne.transforms.Transform]:
    """Build an MNE ``Info`` + head<->MRI ``trans`` from net positions.

    The net CSV positions already live in the subject's MRI/subject space, so we
    define the MNE *head* frame directly from the same fiducials.  The resulting
    head<->MRI transform is therefore (near-)identity: the forward is built with
    electrodes at their true subject-space locations, with no dependency on an
    actual EEG recording.  Supplying ``info`` instead coregisters from the
    recording's digitized fiducials, preserving its head frame; an explicit
    head->MRI ``trans`` is used as is.  Both are validated beforehand by
    :func:`_check_recording_geometry`.
    """
    # An Info whose montage carries the net's own fiducials, used only to derive
    # the head frame that coregister_fiducials aligns to the MRI fiducials.
    seed_montage = mne.channels.make_dig_montage(
        ch_pos=dict(electrodes),
        nasion=fiducials["Nz"],
        lpa=fiducials["LPA"],
        rpa=fiducials["RPA"],
        coord_frame="head",
    )
    seed_info = mne.create_info(list(electrodes), sfreq=1000.0, ch_types="eeg")
    seed_info.set_montage(seed_montage)

    fid_list = [
        {"ident": 1, "kind": 1, "r": fiducials["LPA"], "coord_frame": 5},
        {"ident": 2, "kind": 1, "r": fiducials["Nz"], "coord_frame": 5},
        {"ident": 3, "kind": 1, "r": fiducials["RPA"], "coord_frame": 5},
    ]
    if trans is None:
        trans = mne.coreg.coregister_fiducials(
            seed_info if info is None else info, fid_list, tol=1e-1
        )
    mri_to_head = mne.transforms.invert_transform(trans)

    ch_names = list(electrodes)
    head_pos = mne.transforms.apply_trans(
        mri_to_head, np.array(list(electrodes.values()))
    )
    fid_head = {
        name: mne.transforms.apply_trans(mri_to_head, pos)
        for name, pos in fiducials.items()
    }
    montage = mne.channels.make_dig_montage(
        ch_pos={name: pos for name, pos in zip(ch_names, head_pos)},
        nasion=fid_head["Nz"],
        lpa=fid_head["LPA"],
        rpa=fid_head["RPA"],
        coord_frame="head",
    )

    info = mne.create_info(ch_names=ch_names, sfreq=256.0, ch_types="eeg")
    info.set_montage(montage)
    info["dev_head_t"] = mne.transforms.Transform("meg", "head", np.eye(4))
    return info, trans


def _run(cmd: list[str], description: str, cwd: Path | None = None) -> None:
    logger.info("Running %s", description)
    logger.info("Command: %s", " ".join(cmd))
    result = subprocess.run(cmd, check=False, cwd=None if cwd is None else str(cwd))
    if result.returncode != 0:
        raise RuntimeError(f"{description} failed with exit code {result.returncode}")


def _is_appledouble_placeholder(path: Path) -> bool:
    if not path.exists() or path.stat().st_size > 4096:
        return False
    try:
        with path.open("rb") as handle:
            return handle.read(4) == _APPLEDOUBLE_MAGIC
    except OSError:
        return False


def _exists_real(path: Path) -> bool:
    return path.exists() and not _is_appledouble_placeholder(path)


def _forward_outputs_valid(fwd_path: Path, src_path: Path, morph_path: Path) -> bool:
    if not all(_exists_real(p) for p in (fwd_path, src_path, morph_path)):
        return False
    try:
        mne.read_forward_solution(str(fwd_path), verbose=False)
        mne.read_source_spaces(str(src_path), verbose=False)
        mne.read_source_morph(str(morph_path))
    except Exception as exc:  # noqa: BLE001 - any read failure means rebuild
        logger.warning("Existing forward outputs are not readable: %s", exc)
        return False
    return True


def _write_provenance(path: Path, provenance: dict) -> None:
    """Replace the sidecar whole: a crash leaves the old one or none, never half."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(provenance, indent=2) + "\n")
    tmp.replace(path)


def _read_provenance(path: Path) -> dict:
    """The recorded inputs of a net's cached outputs; ``{}`` (stale) if unreadable."""
    try:
        recorded = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return recorded if isinstance(recorded, dict) else {}


def _check_forward_dependencies() -> None:
    """Fail before the FEM leadfield, not after it, on a missing optional dep.

    ``mne.SourceMorph.save`` writes its ``.h5`` through ``h5io``, which
    ``pip install mne`` does **not** pull in. Without it the run dies in
    ``_write_src_fwd_morph``, the very last step -- costing the whole
    point-electrode leadfield (~13 min for a 75-channel net on the emulated
    container, measured 2026-09-04) before saying so.
    """
    import importlib.util

    if importlib.util.find_spec("h5io") is None:
        raise RuntimeError(
            "the EEG forward pipeline needs h5io (mne's HDF5 backend, used by "
            "SourceMorph.save to write the fsaverage morph) and it is not installed "
            "in this environment. Install it -- `simnibs_python -m pip install h5io` "
            "-- or rebuild the image from container/blueprint/Dockerfile.ti-toolbox, "
            "which lists it."
        )


def _leadfield_channel_order(leadfield_hdf5: Path) -> list[str]:
    """The channel order the assembled forward solution will have.

    Read off the leadfield rather than assumed: SimNIBS's ``TDCSLEADFIELD`` stores
    the net's **reference electrode first**, not in the net CSV's own order (for
    ``EEG10-10_UI_Jurak_2007`` on sub-101, measured 2026-09-04, ``Cz`` and the
    CSV's first electrode ``Fp1`` are swapped), and
    :func:`simnibs.eeg.forward.prepare_forward` re-inserts the reference *at its own
    index* -- so ``electrode_names`` is exactly the final ``forward["ch_names"]``.
    """
    import h5py

    with h5py.File(str(leadfield_hdf5), "r") as handle:
        attrs = handle["mesh_leadfield"]["leadfields"]["tdcs_leadfield"].attrs
        return [str(name) for name in attrs["electrode_names"].tolist()]


def _in_leadfield_order(
    electrodes: dict[str, np.ndarray], leadfield_hdf5: Path
) -> dict[str, np.ndarray]:
    """Re-key *electrodes* into the leadfield's channel order.

    The failure this prevents: ``simnibs.eeg.utils_mne.make_forward`` asserts
    ``info["ch_names"] == forward["ch_names"]`` -- an ordered, element-wise
    comparison. Built straight from the net CSV, the Info carries the same 76 names
    in a different order, and the assembly dies with *"Inconsistencies between
    channels in Info and leadfield"* ten minutes into a run, after the FEM
    (job ``c8ef9a4a2d454ff0``, 2026-09-04).
    """
    order = _leadfield_channel_order(leadfield_hdf5)
    missing = [name for name in order if name not in electrodes]
    extra = [name for name in electrodes if name not in order]
    if missing or extra:
        raise ValueError(
            f"the net CSV and {leadfield_hdf5.name} describe different electrode "
            f"sets: missing from the CSV {missing}, absent from the leadfield "
            f"{extra}. Delete the cached leadfield to rebuild it for this net."
        )
    return {name: electrodes[name] for name in order}


def _compute_leadfield(
    m2m_dir: Path, forward_dir: Path, eeg_csv: Path, cpus: int
) -> Path:
    """Compute the point-electrode EEG leadfield in-process via SimNIBS."""
    from simnibs.eeg.forward import compute_tdcs_leadfield

    logger.info("Computing point-electrode leadfield (cpus=%d)", cpus)
    leadfield = compute_tdcs_leadfield(
        m2m_dir=str(m2m_dir),
        fem_dir=str(forward_dir),
        fname_montage=str(eeg_csv),
        subsampling=None,
        point_electrodes=True,
        run_kwargs={"save_mat": False, "cpus": cpus},
    )
    if not _exists_real(Path(leadfield)):
        raise FileNotFoundError(f"No HDF5 leadfield generated at {leadfield}")
    return Path(leadfield)


def _rename_generated_outputs(
    forward_dir: Path, stem: str, generated: str
) -> tuple[Path, Path, Path]:
    """Rename this run's worker outputs (``<generated>-fwd.fif`` ..., named after
    its leadfield) to canonical MNE-suffixed names; other nets' files are left be.
    """
    expected_fwd = forward_dir / f"{stem}-fwd.fif"
    expected_src = forward_dir / f"{stem}-src.fif"
    expected_morph = forward_dir / f"{stem}-morph.h5"

    for suffix, target in (
        ("-fwd.fif", expected_fwd),
        ("-src.fif", expected_src),
        ("-morph.h5", expected_morph),
    ):
        candidate = forward_dir / f"{generated}{suffix}"
        if candidate != target and candidate.exists():
            candidate.replace(target)

    missing = [
        p for p in (expected_fwd, expected_src, expected_morph) if not _exists_real(p)
    ]
    if missing:
        raise FileNotFoundError(
            "Missing generated forward outputs: " + ", ".join(str(p) for p in missing)
        )
    return expected_fwd, expected_src, expected_morph


@track_operation(const.TELEMETRY_OP_SOURCE_FORWARD)
def prepare_forward(
    subject_id: str,
    cfg: ForwardConfig,
    *,
    output_dir: str | Path | None = None,
    info: mne.Info | None = None,
    trans: mne.transforms.Transform | None = None,
) -> tuple[Path, Path, Path]:
    """Rebuild one subject's forward, source-space, and fsaverage morph files.

    Parameters
    ----------
    subject_id : str
        Subject identifier without the ``sub-`` prefix (e.g. ``"101"``).
    cfg : ForwardConfig
        EEG net, fsaverage spacing, FEM worker count, and overwrite flag.
    output_dir : str or pathlib.Path or None
        Destination directory.  Defaults to ``pm.forward(subject_id)``
        (``derivatives/SimNIBS/sub-<id>/forward/``).
    info : mne.Info or None
        A recording's Info whose ``dig`` carries the LPA, Nasion and RPA
        cardinal points.  The head<->MRI transform is coregistered from them,
        so the forward is in the recording's head frame.  Default: the net's
        own template fiducials.
    trans : mne.transforms.Transform or None
        An explicit head->MRI transform (MNE head -> MRI frames); used as is,
        never re-estimated.  Pass ``info`` or ``trans``, not both.

    Returns
    -------
    tuple of pathlib.Path
        ``(fwd_path, src_path, morph_path)``.
    """
    _check_recording_geometry(info, trans)
    pm = get_path_manager()
    m2m_dir = Path(pm.m2m(subject_id))
    if not m2m_dir.is_dir():
        raise FileNotFoundError(f"m2m directory not found: {m2m_dir}")

    _check_forward_dependencies()

    forward_dir = (
        Path(output_dir) if output_dir is not None else Path(pm.forward(subject_id))
    )
    forward_dir.mkdir(parents=True, exist_ok=True)

    stem = f"sub-{subject_id}_net-{cfg.eeg_net}"
    expected = (
        forward_dir / f"{stem}-fwd.fif",
        forward_dir / f"{stem}-src.fif",
        forward_dir / f"{stem}-morph.h5",
    )
    electrodes, fiducials = _read_simnibs_montage(m2m_dir, cfg.eeg_net)

    # Cached files are reused only if built from these exact inputs: a net CSV
    # rewritten in place (the v3.1.1 cap re-apply) or a new head mesh rebuilds.
    eeg_csv = m2m_dir / "eeg_positions" / f"{cfg.eeg_net}.csv"
    provenance_path = forward_dir / f"{stem}-provenance.json"
    inputs = {
        "net_csv_sha256": sha256_file(eeg_csv),
        "head_mesh_sha256": sha256_file(m2m_dir / f"{subject_id}.msh"),
    }
    recorded = {} if cfg.overwrite else _read_provenance(provenance_path)
    same_inputs = all(recorded.get(k) == v for k, v in inputs.items())
    # Cached outputs may hold another recording's geometry, so a supplied
    # ``info``/``trans`` always rebuilds (the FEM leadfield is still reused).
    default_frame = info is None and trans is None
    if (
        same_inputs
        and default_frame
        and recorded.get("fsaverage_spacing") == cfg.fsaverage_spacing
        and _forward_outputs_valid(*expected)
    ):
        logger.info("Forward outputs already present for %s; skipping.", subject_id)
        return expected

    # SimNIBS names the leadfield <head mesh stem>_leadfield_<net>.hdf5.
    leadfield_hdf5 = forward_dir / f"{subject_id}_leadfield_{cfg.eeg_net}.hdf5"
    if same_inputs and _exists_real(leadfield_hdf5):
        logger.info("Reusing cached leadfield: %s", leadfield_hdf5.name)
    else:
        provenance_path.unlink(missing_ok=True)
        leadfield_hdf5.unlink(missing_ok=True)  # never append to a stale HDF5
        leadfield_hdf5 = _compute_leadfield(m2m_dir, forward_dir, eeg_csv, cfg.cpus)
        _write_provenance(provenance_path, inputs)

    # The Info is built *after* the leadfield, in the leadfield's channel order:
    # SimNIBS's assembly asserts `info["ch_names"] == forward["ch_names"]` element by
    # element, and the leadfield does not use the net CSV's order (below).
    electrodes = _in_leadfield_order(electrodes, leadfield_hdf5)
    montage_info, trans = _build_montage_info(
        electrodes, fiducials, info=info, trans=trans
    )

    info_path = forward_dir / f"{stem}-info.fif"
    trans_path = forward_dir / f"{stem}-trans.fif"
    mne.io.RawArray(
        np.zeros((len(montage_info.ch_names), 1)), montage_info, verbose=False
    ).save(str(info_path), overwrite=True, verbose=False)
    mne.write_trans(str(trans_path), trans, overwrite=True)

    # Not SimNIBS's own ``prepare_eeg_forward`` console script: that wrapper runs
    # ``python -E``, so no compatibility shim can reach it, and its MNE/cortech
    # bridge dies *after* the FEM leadfield above has been paid for. The worker
    # calls the same ``simnibs.eeg.forward.make_forward`` with the shims applied --
    # still a child process, so the ~0.9 GB gain matrix is reclaimed on exit.
    # See tit/source/_simnibs_compat.py.
    _run(
        [
            sys.executable,
            "-m",
            "tit.source._prepare_forward",
            str(m2m_dir),
            str(leadfield_hdf5),
            str(info_path),
            str(trans_path),
            "--fsaverage",
            str(cfg.fsaverage_spacing),
        ],
        f"MNE forward assembly for sub-{subject_id}",
        cwd=forward_dir,
    )
    outputs = _rename_generated_outputs(forward_dir, stem, leadfield_hdf5.stem)
    provenance = dict(inputs)
    if default_frame:  # a recording-frame forward is never reused as the default
        provenance["fsaverage_spacing"] = cfg.fsaverage_spacing
    _write_provenance(provenance_path, provenance)
    return outputs


def _ensure_fork_start_method() -> None:
    """Use ``fork`` for SimNIBS's leadfield worker pool (no-op on Linux)."""
    try:
        mp.set_start_method("fork", force=True)
    except (RuntimeError, ValueError):  # pragma: no cover - platform dependent
        pass
