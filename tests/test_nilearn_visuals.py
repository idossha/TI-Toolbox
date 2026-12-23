"""Nilearn Visuals reads each run's own field file.

Pins, 2026-10-21: :func:`field_nifti` picks the folder and file per mode. The expected names are the ones
   the simulators write: ``TI/niftis/grey_<sim>_TI_MNI_MNI_TI_max.nii.gz`` (the real file
   in Dataset 000, e.g. ``sub-LA/Simulations/L_Insula``), and for an mTI run, which
   :func:`tit.analyzer.field_selector.is_mti_simulation` recognises by ``mTI/mesh/``,
   ``mTI/niftis/grey_<sim>_mTI_MNI_MNI_mTI_max.nii.gz`` (``tit/sim/mTI.py`` names the mesh
   ``<sim>_mTI.msh`` and its field ``mTI_max``; ``tit/tools/mesh2nii.py`` adds ``_MNI``).
   The runner used to read ``TI/niftis`` only, so an mTI run could not be visualised.

The real averaging over those files runs in ``tests/numerical/test_nilearn_group_average.py``.
Reproduce: ``.venv/bin/python -m pytest tests/test_nilearn_visuals.py -q``
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest


@pytest.mark.unit
class TestFieldNifti:
    def test_a_two_pair_run_reads_TI_max_from_TI_niftis(self, init_pm, tmp_project):
        from tit.plotting.nilearn.visualizer import field_nifti

        sim = Path(init_pm.simulation("001", "L_Insula"))
        (sim / "TI" / "mesh").mkdir(parents=True)
        assert field_nifti("001", "L_Insula") == os.path.join(
            sim, "TI", "niftis", "grey_L_Insula_TI_MNI_MNI_TI_max.nii.gz"
        )

    def test_an_mti_run_reads_mTI_max_from_mTI_niftis(self, init_pm, tmp_project):
        from tit.plotting.nilearn.visualizer import field_nifti

        sim = Path(init_pm.simulation("001", "Deep"))
        (sim / "mTI" / "mesh").mkdir(parents=True)
        assert field_nifti("001", "Deep") == os.path.join(
            sim, "mTI", "niftis", "grey_Deep_mTI_MNI_MNI_mTI_max.nii.gz"
        )
