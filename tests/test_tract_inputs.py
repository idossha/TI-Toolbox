"""tit.tract's QSIPrep input resolution on synthetic QSIPrep-shaped trees (host, 2026-12-20).

What this pins
    :func:`tit.tract.tracking.csd_inputs` finds the preprocessed DWI, its ``.b`` table, both
    masks, the ACPC-to-anat transform and the ACPC T1w in ``derivatives/qsiprep/sub-<id>/``
    with and without a ``ses-<s>`` level. QSIPrep (default ``--subject-anatomical-reference``,
    which ``tit.pre.qsi.docker_builder`` does not override) writes the DWI under
    ``ses-<s>/dwi/`` and the anatomicals once under ``anat/``. AppleDouble ``._`` copies are
    ignored, two sessions of DWI are refused as tracking errors, and a subject with no QSIPrep
    output names the step to run.

Where the expectations come from
    The trees are written here with QSIPrep's file names (BIDS derivatives, QSIPrep 26.x
    outputs); each expected path is the one the test itself wrote.

Deliberately elsewhere
    The file-name rules of ``qsiprep_inputs`` without sessions: ``tests/test_pre_qsi_dti.py``.
    The ACPC-to-T1 algebra: ``tests/numerical/test_tract_frames.py`` (image leg). nibabel and
    scipy are mocked on the host, so the T1 header and the resolved chain are stubbed; the
    resolver itself runs in ``tests/numerical/test_dti_roundtrip.py``.

Run: .venv/bin/python -m pytest tests/test_tract_inputs.py -q
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from tit.paths import PathManager
from tit.tract.tracking import TrackingError, csd_inputs


def _qsiprep_tree(
    project: Path, sid: str, sessions: tuple[str, ...] = ()
) -> dict[str, Path]:
    sub = project / "derivatives" / "qsiprep" / f"sub-{sid}"
    anat = sub / "anat"
    files = {
        "xfm": anat / f"sub-{sid}_from-ACPC_to-anat_mode-image_xfm.mat",
        "acpc_t1": anat / f"sub-{sid}_space-ACPC_desc-preproc_T1w.nii.gz",
        "acpc_mask": anat / f"sub-{sid}_space-ACPC_desc-brain_mask.nii.gz",
    }
    for ses in sessions or (None,):
        dwi_dir = sub / ses / "dwi" if ses else sub / "dwi"
        stem = f"sub-{sid}_{ses}_space-ACPC" if ses else f"sub-{sid}_space-ACPC"
        files["dwi"] = dwi_dir / f"{stem}_desc-preproc_dwi.nii.gz"
        files["grad"] = dwi_dir / f"{stem}_desc-preproc_dwi.b"
        files["dwi_mask"] = dwi_dir / f"{stem}_desc-brain_mask.nii.gz"
        for key in ("dwi", "grad", "dwi_mask"):
            files[key].parent.mkdir(parents=True, exist_ok=True)
            files[key].touch()
    for key in ("xfm", "acpc_t1", "acpc_mask"):
        files[key].parent.mkdir(parents=True, exist_ok=True)
        files[key].touch()
    return files


@pytest.fixture
def stubbed(monkeypatch):
    import nibabel

    from tit.pre.qsi import dti_extractor

    t1 = SimpleNamespace(affine=np.eye(4), shape=(8, 8, 8))
    monkeypatch.setattr(nibabel, "load", lambda path: t1, raising=False)
    fit = {"ncc_chain": 0.98, "chain_vs_ncc_mm": 0.04}
    monkeypatch.setattr(
        dti_extractor,
        "resolve_chain",
        lambda sub, inputs, t1: (np.eye(4), *fit.values()),
    )
    return fit


@pytest.mark.parametrize(
    "sessions", [(), ("ses-01",)], ids=["no-session", "one-session"]
)
def test_csd_inputs_finds_every_qsiprep_file(tmp_path, stubbed, sessions):
    written = _qsiprep_tree(tmp_path, "001", sessions)
    found = csd_inputs(PathManager(str(tmp_path)), "001")
    for key, path in written.items():
        assert Path(found[key]) == path, key
    assert np.asarray(found["chain"]).shape == (4, 4)


def test_appledouble_copies_beside_the_dwi_are_ignored(tmp_path, stubbed):
    written = _qsiprep_tree(tmp_path, "001", ("ses-01",))
    (written["dwi"].parent / f"._{written['dwi'].name}").touch()
    (written["xfm"].parent / f"._{written['xfm'].name}").touch()
    found = csd_inputs(PathManager(str(tmp_path)), "001")
    assert Path(found["dwi"]) == written["dwi"]
    assert Path(found["xfm"]) == written["xfm"]


def test_two_sessions_of_dwi_are_refused(tmp_path, stubbed):
    _qsiprep_tree(tmp_path, "001", ("ses-01", "ses-02"))
    with pytest.raises(TrackingError, match="one DWI series"):
        csd_inputs(PathManager(str(tmp_path)), "001")


def test_no_qsiprep_output_names_the_step(tmp_path, stubbed):
    (tmp_path / "derivatives").mkdir()
    with pytest.raises(TrackingError, match="run_qsiprep=True"):
        csd_inputs(PathManager(str(tmp_path)), "001")


def test_a_qsiprep_folder_of_only_os_junk_names_the_step(tmp_path, stubbed):
    written = _qsiprep_tree(tmp_path, "001")
    for path in written.values():
        path.rename(path.with_name(f"._{path.name}"))
    (written["dwi"].parent.parent / ".DS_Store").write_bytes(b"\x00")
    with pytest.raises(TrackingError, match="run_qsiprep=True"):
        csd_inputs(PathManager(str(tmp_path)), "001")


def test_the_registration_numbers_travel_with_the_inputs(tmp_path, stubbed):
    _qsiprep_tree(tmp_path, "001")
    found = csd_inputs(PathManager(str(tmp_path)), "001")
    assert {k: found[k] for k in stubbed} == stubbed


@pytest.mark.parametrize("bad", [{"ncc_chain": 0.5}, {"chain_vs_ncc_mm": 1.7}])
def test_a_misplaced_acpc_space_is_refused_before_tracking(tmp_path, stubbed, bad):
    """(2026-12-22) The streamlines of a wrong chain look plausible, so the DTI step's thresholds
    hold here too, with the same advice."""
    _qsiprep_tree(tmp_path, "001")
    stubbed.update(bad)
    with pytest.raises(
        TrackingError, match="does not line up.*QSIPrep version: not recorded"
    ):
        csd_inputs(PathManager(str(tmp_path)), "001")
