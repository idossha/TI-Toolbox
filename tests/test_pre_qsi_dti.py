"""tit.pre.qsi.dti_extractor: input discovery, preconditions and the QC gate.

The numerical route (fit, chain, resampling, SimNIBS frame) runs against the real
libraries in tests/numerical/test_dti_roundtrip.py; this file covers what the host
suite can check with nibabel/scipy mocked. QC-gate values are the thresholds of
tit.reporting.qc_rules, not measurements.
"""

from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from tit.pre.qsi import dti_extractor as dx
from tit.pre.qsi.dti_advisories import qsiprep_run
from tit.pre.qsi.utils import qsiprep_release
from tit.pre.qsi.dti_extractor import (
    DtiQc,
    extract_dti_tensor,
    fit_tensor,
    qsiprep_inputs,
)
from tit.pre.utils import PreprocessError
from tit.reporting.qc_rules import value

MODULE = "tit.pre.qsi.dti_extractor"


def _qsiprep_tree(root: Path, sid: str = "001", *, drop: str | None = None) -> Path:
    sub = root / f"sub-{sid}"
    names = {
        "dwi": f"dwi/sub-{sid}_space-ACPC_desc-preproc_dwi.nii.gz",
        "grad": f"dwi/sub-{sid}_space-ACPC_desc-preproc_dwi.b",
        "dwi_mask": f"dwi/sub-{sid}_space-ACPC_desc-brain_mask.nii.gz",
        "xfm": f"anat/sub-{sid}_from-ACPC_to-anat_mode-image_xfm.mat",
        "acpc_t1": f"anat/sub-{sid}_space-ACPC_desc-preproc_T1w.nii.gz",
        "acpc_mask": f"anat/sub-{sid}_space-ACPC_desc-brain_mask.nii.gz",
    }
    for key, rel in names.items():
        if key == drop:
            continue
        (sub / rel).parent.mkdir(parents=True, exist_ok=True)
        (sub / rel).touch()
    return sub


class TestQsiprepInputs:
    def test_finds_every_file(self, tmp_path):
        sub = _qsiprep_tree(tmp_path)
        found = qsiprep_inputs(sub)
        assert found["grad"].name == "sub-001_space-ACPC_desc-preproc_dwi.b"
        assert found["dwi_mask"].parent.name == "dwi"
        assert found["acpc_mask"].parent.name == "anat"
        assert all(p.is_file() for p in found.values())

    @pytest.mark.parametrize("missing", ["grad", "dwi_mask"])
    def test_missing_sibling_raises(self, tmp_path, missing):
        with pytest.raises(PreprocessError, match=missing):
            qsiprep_inputs(_qsiprep_tree(tmp_path, drop=missing))

    @pytest.mark.parametrize("missing", ["dwi", "xfm", "acpc_t1"])
    def test_missing_primary_raises(self, tmp_path, missing):
        with pytest.raises(PreprocessError, match="Expected exactly one"):
            qsiprep_inputs(_qsiprep_tree(tmp_path, drop=missing))

    def test_two_dwi_series_rejected(self, tmp_path):
        sub = _qsiprep_tree(tmp_path)
        (sub / "dwi" / "sub-001_run-2_space-ACPC_desc-preproc_dwi.nii.gz").touch()
        with pytest.raises(PreprocessError, match="one DWI series"):
            qsiprep_inputs(sub)


class TestQsiprep262Names:
    """(2026-12-22) QSIPrep 26.2 adds ``res-<n>mm`` to every DWI name; the anatomicals keep theirs."""

    @staticmethod
    def _tree(root: Path, *resolutions: str) -> Path:
        sub = _qsiprep_tree(root)
        for old in (sub / "dwi").iterdir():
            for res in resolutions:
                new = old.name.replace("_space-ACPC_", f"_space-ACPC_{res}")
                old.with_name(new).touch()
            if "" not in resolutions:
                old.unlink()
        return sub

    @pytest.mark.parametrize("res", ["res-2mm_", "res-1p7mm_"])
    def test_table_and_mask_come_from_the_dwi_stem(self, tmp_path, res):
        found = qsiprep_inputs(self._tree(tmp_path, res))
        stem = f"sub-001_space-ACPC_{res}desc-"
        assert found["dwi"].name == f"{stem}preproc_dwi.nii.gz"
        assert found["grad"].name == f"{stem}preproc_dwi.b"
        assert found["dwi_mask"].name == f"{stem}brain_mask.nii.gz"

    @pytest.mark.parametrize("both", [("", "res-2mm_"), ("res-2mm_", "res-1p7mm_")])
    def test_two_outputs_are_refused_by_name(self, tmp_path, both):
        sub = self._tree(tmp_path, *both)
        with pytest.raises(PreprocessError) as err:
            qsiprep_inputs(sub)
        for res in both:
            assert f"sub-001_space-ACPC_{res}desc-preproc_dwi.nii.gz" in str(err.value)

    def test_a_mask_of_another_resolution_is_not_borrowed(self, tmp_path):
        sub = self._tree(tmp_path, "res-2mm_")
        mask = sub / "dwi" / "sub-001_space-ACPC_res-2mm_desc-brain_mask.nii.gz"
        mask.rename(mask.with_name(mask.name.replace("res-2mm", "res-1mm")))
        with pytest.raises(PreprocessError, match="dwi_mask"):
            qsiprep_inputs(sub)

    @pytest.mark.parametrize(
        "workflow,mm",
        [
            ({"output_spaces": ["acpc:res-2mm"]}, 2.0),
            ({"output_spaces": ["acpc:res-1p7mm"]}, 1.7),
            ({"output_spaces": "acpc:res-1p5mm"}, 1.5),
            ({"output_resolution": 1.25}, 1.25),
            ({"output_spaces": ["acpc:res-native"]}, None),
            ({}, None),
        ],
    )
    def test_output_resolution(self, workflow, mm):
        from tit.pre.qsi.dti_advisories import _output_resolution

        assert _output_resolution(workflow) == mm


class TestQsiprepVersion:
    """One parser for the ACPC map, the version advisory and the command line."""

    @pytest.mark.parametrize(
        "version,release",
        [
            ("1.1.1", (1, 1)),
            ("26.0.0", (26, 0)),
            ("26.2.0rc1", (26, 2)),
            ("27.0", (27, 0)),
            ("latest", None),
            ("", None),
            (None, None),
        ],
    )
    def test_release(self, version, release):
        assert qsiprep_release(version) == release

    def test_the_latest_run_decides(self, tmp_path):
        for run, version in (("20260101-1", "26.0.0"), ("20261201-1", "26.2.0")):
            log = tmp_path / "log" / run / "qsiprep.toml"
            log.parent.mkdir(parents=True)
            log.write_text(f'[environment]\nversion = "{version}"\n')
        assert qsiprep_run(tmp_path) == ("26.2.0", {})

    @pytest.mark.parametrize("text", [None, "not = = toml", "[environment]\na = 1\n"])
    def test_no_usable_version(self, tmp_path, text):
        if text is not None:
            (tmp_path / "log" / "r").mkdir(parents=True)
            (tmp_path / "log" / "r" / "qsiprep.toml").write_text(text)
        assert qsiprep_run(tmp_path) == (None, {})
        advice = dx.registration_advice(tmp_path)
        assert "charm ran on the same T1w" in advice and "not recorded" in advice
        assert "orientation may have changed" in advice

    @pytest.mark.parametrize("version,checked", [("26.2.9", True), ("26.3.0", False)])
    def test_a_failure_suspects_only_an_unchecked_version(
        self, tmp_path, version, checked
    ):
        (tmp_path / "log" / "r").mkdir(parents=True)
        (tmp_path / "log" / "r" / "qsiprep.toml").write_text(
            f'[environment]\nversion = "{version}"\n'
        )
        advice = dx.registration_advice(tmp_path)
        assert version in advice
        assert ("orientation may have changed" in advice) is not checked


def _passing_qc(**overrides) -> DtiQc:
    # CHN's measured record (dti_eval chn/DTI_coregT1_qc.json), then the override.
    values = dict(
        ncc_chain=0.984,
        chain_vs_ncc_mm=0.038,
        pct_pd=100.0,
        pct_wm_covered=98.9,
        pct_gm_covered=99.5,
        pct_wmgm_zero=0.81,
        wm_md_median=0.677e-3,
        wm_fa_median=0.323,
        n_out_of_brain=0,
    )
    values.update(overrides)
    qc = DtiQc(**values)
    qc.gate()
    return qc


class TestQcGate:
    def test_chn_record_passes(self):
        qc = _passing_qc()
        assert qc.passed and qc.failures == []

    @pytest.mark.parametrize(
        "field,value",
        [
            ("ncc_chain", value("dti", "ncc_chain") - 0.01),
            ("chain_vs_ncc_mm", value("dti", "chain_vs_ncc_mm") + 0.1),
            ("pct_pd", value("dti", "pct_pd") - 0.5),
            ("pct_wmgm_zero", value("dti", "pct_wmgm_zero") + 0.1),
            ("wm_md_median", value("dti", "wm_md_median")[0] * 0.9),
            ("wm_md_median", value("dti", "wm_md_median")[1] * 1.1),
            ("n_out_of_brain", 1),
        ],
    )
    def test_each_threshold_fails_alone(self, field, value):
        qc = _passing_qc(**{field: value})
        assert not qc.passed
        assert qc.failures == [field]

    def test_thresholds_recorded_from_the_rules(self):
        recorded = _passing_qc().thresholds
        assert set(recorded) == set(dx.GATE_RULES)
        assert all(recorded[k] == value("dti", rule) for k, rule in dx.GATE_RULES.items())


class TestFitTensorPreconditions:
    def test_too_few_directions_below_bmax(self, tmp_path):
        grad = tmp_path / "x.b"
        rows = ["0 0 0 0"] + [f"1 0 0 {b}" for b in (1000,) * 5 + (3000,) * 30]
        grad.write_text("\n".join(rows) + "\n")
        with pytest.raises(PreprocessError, match="5 diffusion-weighted"):
            fit_tensor(tmp_path / "dwi.nii.gz", grad, tmp_path / "mask.nii.gz")

    def test_not_an_mrtrix_table(self, tmp_path):
        grad = tmp_path / "x.b"
        grad.write_text("0 0 0\n1 0 0\n")
        with pytest.raises(PreprocessError, match="MRtrix"):
            fit_tensor(tmp_path / "dwi.nii.gz", grad, tmp_path / "mask.nii.gz")


@pytest.fixture
def project(tmp_path):
    """A project with an m2m folder (T1 + labels), raw T1w and a QSIPrep tree."""
    m2m = tmp_path / "derivatives" / "SimNIBS" / "sub-001" / "m2m_001"
    m2m.mkdir(parents=True)
    (m2m / "T1.nii.gz").touch()
    (m2m / "final_tissues.nii.gz").touch()
    anat = tmp_path / "sub-001" / "anat"
    anat.mkdir(parents=True)
    (anat / "sub-001_T1w.nii.gz").touch()
    _qsiprep_tree(tmp_path / "derivatives" / "qsiprep")
    return tmp_path, m2m


class TestExtractPreconditions:
    def test_no_m2m_t1(self, project):
        root, m2m = project
        (m2m / "T1.nii.gz").unlink()
        with pytest.raises(PreprocessError, match="Run charm first"):
            extract_dti_tensor(str(root), "001", logger=MagicMock())

    def test_existing_tensor(self, project):
        root, m2m = project
        (m2m / "DTI_coregT1_tensor.nii.gz").touch()
        with pytest.raises(PreprocessError, match="already exists"):
            extract_dti_tensor(str(root), "001", logger=MagicMock())

    def test_no_raw_t1w(self, project):
        root, _ = project
        (root / "sub-001" / "anat" / "sub-001_T1w.nii.gz").unlink()
        with pytest.raises(PreprocessError, match="sub-001_T1w not found"):
            extract_dti_tensor(str(root), "001", logger=MagicMock())

    def test_no_qsiprep_output(self, project):
        root, _ = project
        for path in (root / "derivatives" / "qsiprep").rglob("*_dwi.nii.gz"):
            path.unlink()
        with pytest.raises(PreprocessError, match="preprocessed DWI"):
            extract_dti_tensor(str(root), "001", logger=MagicMock())

    def test_m2m_t1_not_the_raw_t1w(self, project):
        root, _ = project

        def fake_load(path):
            img = MagicMock()
            img.shape = (176, 256, 256)
            img.affine = np.eye(4)
            if path.endswith("sub-001_T1w.nii.gz"):
                img.affine = np.diag([1.0, 1.0, 1.0, 1.0])
                img.affine[0, 3] = 5.0  # charm ran on a different T1w
            return img

        with patch("nibabel.load", side_effect=fake_load):
            with pytest.raises(PreprocessError, match="same T1w"):
                extract_dti_tensor(str(root), "001", logger=MagicMock())
