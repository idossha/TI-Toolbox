"""``POST /api/plan/pre`` says what Replace would permanently delete, and what conversion keeps.

What this pins (2026-12-15): each pre stage's ``PlanJob.removes`` lists the project-relative
POSIX paths Replace deletes, whatever policy is chosen (the desktop asks before the policy
is), with the user content inside a folder in ``contains``: for the head model its ``ROIs/``
and ``masks/`` file counts, the DTI tensor and an EEG cap charm did not write. The
conversion stage's ``keeps`` lists raw scans whose modality has no source files.

Where the expectations come from: the files each test writes; the counts are those files.
That ``removes`` equals what a Replace run deletes is
``tests/test_pre_existing_output_contract.py`` property 5.

Reproduce: ``pytest tests/test_plan_pre_removes.py -q``.
"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from tit.paths import get_path_manager

SID = "101"


def _write(path: Path, data: bytes = b"x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


@pytest.fixture
def project(tmp_path: Path) -> Path:
    get_path_manager(str(tmp_path))
    (tmp_path / "dataset_description.json").write_text("{}")
    return tmp_path


@pytest.fixture
def plan(project: Path):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    for mod in ("scipy.ndimage", "scipy.stats"):
        sys.modules.setdefault(mod, MagicMock())
    from fastapi.testclient import TestClient

    from tit.server.app import create_app
    from tit.server.settings import ServerSettings

    client = TestClient(
        create_app(ServerSettings(project_dir=str(project), token="t")),
        base_url="http://127.0.0.1:8765",
    )

    def _plan(**config) -> dict[str, dict]:
        resp = client.post(
            "/api/plan/pre",
            json={"config": {"subject_ids": [SID], **config}, "subject_ids": [SID]},
            headers={"Authorization": "Bearer t"},
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        return {
            stage["tags"][0]: job
            for stage, job in zip(body["resolved"]["stages"], body["jobs"])
        }

    return _plan


def test_head_model_removal_names_the_user_content_inside(project, plan):
    m2m = project / "derivatives" / "SimNIBS" / f"sub-{SID}" / f"m2m_{SID}"
    _write(project / f"sub-{SID}" / "anat" / f"sub-{SID}_T1w.nii.gz")
    _write(m2m / f"{SID}.msh")
    for name in ("a.nii.gz", "b.nii.gz", "nested/c.nii.gz"):
        _write(m2m / "ROIs" / name)
    _write(m2m / "masks" / "mask.nii.gz")
    _write(m2m / "masks" / ".prepared" / "cache")  # a cache, not the user's
    _write(m2m / "DTI_coregT1_tensor.nii.gz")
    _write(
        m2m / "eeg_positions" / "EEG10-10_UI_Jurak_2007.csv", b"Electrode,1,2,3,Fp1\n"
    )
    _write(m2m / "eeg_positions" / "MyCap.csv", b"Electrode,1,2,3,Fp1\n")
    charm_caps = project / "simnibs_caps"
    _write(charm_caps / "EEG10-10_UI_Jurak_2007.csv")

    with patch("tit.caps.simnibs_caps_dir", return_value=charm_caps):
        job = plan(create_m2m=True)["G2a"]

    assert job["removes"] == [
        {
            "path": f"derivatives/SimNIBS/sub-{SID}/m2m_{SID}",
            "contains": [
                "ROIs/ (3 files)",
                "masks/ (1 file)",
                "DTI_coregT1_tensor.nii.gz",
                "eeg_positions/MyCap.csv",
            ],
        }
    ]


@pytest.mark.parametrize("policy", ["skip", "replace", None])
def test_conversion_removes_scans_with_a_source_and_keeps_the_others(
    project, plan, policy
):
    anat = project / f"sub-{SID}" / "anat"
    for name in ("T1w.nii.gz", "T1w.json", "T2w.nii.gz", "T2w.json"):
        _write(anat / f"sub-{SID}_{name}")
    _write(project / f"sub-{SID}" / "dwi" / f"sub-{SID}_dwi.nii.gz")
    _write(project / "sourcedata" / f"sub-{SID}" / "T1w" / "dicom" / "IM0001")
    flags = {f"{policy}_existing_outputs": True} if policy else {}

    job = plan(convert_dicom=True, **flags)["G1"]

    assert job["removes"] == [
        {"path": f"sub-{SID}/anat/sub-{SID}_T1w.nii.gz", "contains": []},
        {"path": f"sub-{SID}/anat/sub-{SID}_T1w.json", "contains": []},
    ]
    assert job["keeps"] == [
        f"sub-{SID}/anat/sub-{SID}_T2w.nii.gz",
        f"sub-{SID}/dwi/sub-{SID}_dwi.nii.gz",
    ]


def test_s1_layout_plans_no_removal_for_conversion(project, plan):
    """BIDS NIfTIs placed by hand, empty sourcedata: conversion deletes nothing."""
    _write(project / f"sub-{SID}" / "anat" / f"sub-{SID}_T1w.nii.gz")
    (project / "sourcedata" / f"sub-{SID}" / "T1w" / "dicom").mkdir(parents=True)

    job = plan(convert_dicom=True, replace_existing_outputs=True)["G1"]

    assert job["exists"] is False and job["will_overwrite"] is False
    assert job["removes"] == []
    assert job["keeps"] == [f"sub-{SID}/anat/sub-{SID}_T1w.nii.gz"]


def test_nothing_to_remove_is_an_empty_list(project, plan):
    _write(project / f"sub-{SID}" / "anat" / f"sub-{SID}_T1w.nii.gz")

    jobs = plan(create_m2m=True, run_fastsurfer=True)

    assert {tag: (job["removes"], job["keeps"]) for tag, job in jobs.items()} == {
        tag: ([], []) for tag in jobs
    }
    assert {"G2a", "G2b"} <= set(jobs)
