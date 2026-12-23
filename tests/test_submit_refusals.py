"""Submission refuses, with a sentence, what the runner could only fail on or get wrong.

Each case was accepted (or answered HTTP 500) at ``POST /api/jobs`` before 2026-12-23 and
then failed inside the job, or measured something other than what was asked. The configs are
the desktop corpus's own accepted cases (``tests/test_submit_strict.py``) with one value made
wrong, so a refusal here is about that value and not about the rest of the form.
"""

from __future__ import annotations

import copy
import re
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from tests.test_submit_strict import (  # noqa: E402, F401
    BEARER,
    _corpus_configs,
    client,
    manager,
    project,
)
from tit.analyzer.analyzer import Analyzer  # noqa: E402
from tit.analyzer.config import AnalyzerConfig  # noqa: E402
from tit.jobs.preflight import _analyzer_atlas, preflight  # noqa: E402
from tit.opt.config import FlexConfig  # noqa: E402
from tit.opt.flex.flex import _validate_flex_inputs  # noqa: E402
from tit.paths import get_path_manager  # noqa: E402
from tit.sim.config import Montage, MontageMode, SimulationConfig  # noqa: E402
from tit.sim.utils import _validate_simulation_inputs  # noqa: E402


def submit(client, kind: str, config: dict, subject_ids: list[str]):
    return client.post(
        "/api/jobs",
        json={"kind": kind, "config": config, "subject_ids": subject_ids},
        headers=BEARER,
    )


def head_models(project: Path, *subject_ids: str) -> None:
    """Enough of a head model that a missing one is not what a submission is refused for."""
    pm = get_path_manager(str(project))
    for sid in subject_ids:
        path = Path(pm.m2m(sid)) / f"{sid}.msh"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("")


def _set_sim(config: dict, name: str) -> None:
    config["montages"][0]["name"] = name


def _set_key(key: str):
    return lambda config, name: config.__setitem__(key, name)


def _set_row(rows: str, key: str):
    return lambda config, name: config[rows][0].__setitem__(key, name)


def _tract(config: dict, name: str) -> None:
    config.update(stages=["assess"], assess={"simulations": [name]})


def _source(config: dict, name: str) -> None:
    config.update(mode="fsavg_map", pairs=[{"subject_id": "001", "simulation": name}])


SIMULATION_NAME = {
    "sim": _set_sim,
    "analyzer": _set_key("simulation"),
    "blender": _set_key("simulation_name"),
    "tract": _tract,
    "source": _source,
    "stats": _set_row("subjects", "simulation_name"),
    "nifti_average": _set_row("subjects", "simulation_name"),
    "nilearn": _set_row("subject_simulation_pairs", "simulation_name"),
}


@pytest.mark.parametrize("name", ["../x", "a/b", "", "s" * 129, "prä"])
@pytest.mark.parametrize("kind", sorted(SIMULATION_NAME))
def test_a_simulation_name_no_folder_can_have_is_a_422(
    kind: str, name: str, client, project: Path
) -> None:
    config, subject_ids = _corpus_configs(project)[kind]
    config = copy.deepcopy(config)
    head_models(project, "001", "002", "003", *subject_ids)
    SIMULATION_NAME[kind](config, name)

    submitted = submit(client, kind, config, subject_ids)
    assert submitted.status_code == 422, submitted.text
    assert client.get("/api/jobs", headers=BEARER).json() == []
    preflight = client.post(
        "/api/jobs/preflight",
        json={"kind": kind, "config": config, "subject_ids": subject_ids},
        headers=BEARER,
    )
    assert preflight.status_code in (200, 422), preflight.text
    if (kind, name) == ("analyzer", ""):
        return  # AnalyzerConfig's default: an unfinished form is planned, never submitted
    plan = client.post(f"/api/plan/{kind}", json={"config": config}, headers=BEARER)
    assert plan.status_code == 422, plan.text
    assert "simulation" in plan.json()["detail"]


# -- anisotropic conductivity ------------------------------------------------------------------


@pytest.mark.parametrize("model", ["vn", "dir", "mc"])
@pytest.mark.parametrize(
    "kind, key", [("sim", "conductivity"), ("flex", "anisotropy_type")]
)
def test_an_anisotropic_model_needs_the_subjects_tensor(
    kind: str, key: str, model: str, project: Path
) -> None:
    """SimNIBS 4.6 (``cond2elmdata`` -> ``_get_vol_info``) stops a started job without it."""
    head_models(project, "101")
    pm = get_path_manager()
    config = {"subject_id": "101", key: model, "avoid_landmark_regions": False}
    tensor = Path(pm.m2m("101")) / "DTI_coregT1_tensor.nii.gz"

    [found] = preflight(kind, config, str(project))
    assert found.expected_path == str(tensor)
    assert "Extract DTI tensor" in found.how_to_fix and "scalar" in found.how_to_fix
    assert preflight(kind, {**config, key: "scalar"}, str(project)) == []
    tensor.write_text("")
    assert preflight(kind, config, str(project)) == []


def flex_config(**overrides) -> FlexConfig:
    return FlexConfig(
        **{
            "subject_id": "101",
            "goal": "mean",
            "postproc": "max_TI",
            "current_mA": 1.0,
            "electrode": FlexConfig.ElectrodeConfig(),
            "roi": FlexConfig.SphericalROI(x=0, y=0, z=0, radius=5),
            "avoid_landmark_regions": False,
            **overrides,
        }
    )


def test_a_script_is_refused_an_anisotropic_model_without_a_tensor(
    project: Path,
) -> None:
    head_models(project, "101")
    cap = Path(get_path_manager().eeg_positions("101")) / "cap.csv"
    cap.parent.mkdir()
    cap.write_text("")
    montage = Montage("m", MontageMode.NET, [["a", "b"], ["c", "d"]], eeg_net="cap")
    with pytest.raises(ValueError, match="DTI_coregT1_tensor.nii.gz"):
        _validate_simulation_inputs(
            SimulationConfig("101", [montage], conductivity="dir")
        )
    with pytest.raises(ValueError, match="DTI_coregT1_tensor.nii.gz"):
        _validate_flex_inputs(flex_config(anisotropy_type="vn"))


def test_a_misspelled_anisotropy_type_is_refused() -> None:
    with pytest.raises(ValueError, match="anisotropy_type 'nv'"):
        flex_config(anisotropy_type="nv")


# -- analyzer: what a space can measure ------------------------------------------------------


def analyzer_config(**overrides) -> dict:
    return {
        "mode": "single",
        "subject_id": "101",
        "simulation": "sim",
        "analysis_type": "spherical",
        "center": [0.0, 0.0, 0.0],
        "radius": 5.0,
        **overrides,
    }


@pytest.mark.parametrize(
    "asked, sentence",
    [
        # Before: grey matter was measured and recorded for both.
        ({"space": "mesh", "tissue_type": "WM"}, "tissue_type 'WM'.*voxel"),
        ({"space": "mesh", "tissue_type": "both"}, "tissue_type 'both'.*voxel"),
        ({"space": "voxel", "tissue_type": "CSF"}, "tissue_type 'CSF'"),
        ({"space": "voxel", "field": "TI_normal"}, "TI_normal.*mesh"),
        ({"space": "voxel", "field": "TI_mix_normal"}, "TI_mix_normal.*mesh"),
    ],
)
def test_an_analysis_its_space_cannot_measure_is_refused(
    asked: dict, sentence: str, client, project: Path
) -> None:
    head_models(project, "101")
    submitted = submit(client, "analyzer", analyzer_config(**asked), ["101"])
    assert submitted.status_code == 422, submitted.text
    plan = client.post(
        "/api/plan/analyzer", json={"config": analyzer_config(**asked)}, headers=BEARER
    )
    assert plan.status_code == 422 and re.search(sentence, plan.json()["detail"])
    with pytest.raises(ValueError, match=sentence):
        Analyzer("101", "sim", **asked)


def test_the_analyses_a_space_can_measure_are_accepted() -> None:
    for asked in (
        {"space": "mesh"},
        {"space": "mesh", "tissue_type": "gm", "field": "TI_normal"},
        *({"space": "voxel", "tissue_type": t} for t in ("GM", "WM", "both")),
    ):
        AnalyzerConfig(**analyzer_config(**asked))


# -- flex-search -------------------------------------------------------------------------------

VOLUME_SPHERE = FlexConfig.SphericalROI(x=0, y=0, z=0, radius=5, volumetric=True)


def test_a_mapped_flex_search_needs_a_net() -> None:
    with pytest.raises(ValueError, match="enable_mapping.*eeg_net"):
        flex_config(enable_mapping=True)


@pytest.mark.parametrize("postproc", ["dir_TI_normal", "dir_TI_tangential"])
def test_a_direction_relative_to_the_cortex_needs_surface_regions(
    postproc: str, tmp_path: Path
) -> None:
    """A volume region has no surface normals: SimNIBS 4.6 ``postprocess_e`` raises on it."""
    atlas = tmp_path / "aseg.nii.gz"
    atlas.write_text("")
    for volume in (VOLUME_SPHERE, FlexConfig.SubcorticalROI(str(atlas), 10)):
        with pytest.raises(ValueError, match=f"{postproc}.*ROI is a volume"):
            flex_config(postproc=postproc, roi=volume)
        with pytest.raises(ValueError, match=f"{postproc}.*non-ROI is a volume"):
            flex_config(
                postproc=postproc,
                goal="focality_tf",
                non_roi_method="specific",
                non_roi=volume,
            )
    flex_config(postproc=postproc)  # a cortical ROI
    # A stored non-ROI the goal does not read is not a reason to refuse.
    flex_config(postproc=postproc, non_roi=VOLUME_SPHERE)
    flex_config(postproc="max_TI", roi=VOLUME_SPHERE)


def annot(monkeypatch, names: list[str], carried: set[int]) -> None:
    """Every ``.annot`` holds *names*; vertices carry only the label indices in *carried*."""
    import nibabel.freesurfer.io as fsio
    import numpy as np

    answer = (np.array([-1, *carried]), None, [n.encode() for n in names])
    monkeypatch.setattr(fsio, "read_annot", lambda path: answer)


def test_an_annot_label_no_vertex_carries_is_refused(
    project: Path, monkeypatch
) -> None:
    """SimNIBS selects ``labels == label``: a label outside the file is an empty ROI."""
    head_models(project, "101")
    path = Path(get_path_manager().segmentation("101")) / "lh.101_DK40.annot"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("")
    annot(monkeypatch, ["unknown", "bankssts", "corpuscallosum", "cuneus"], {0, 1, 3})
    roi = {"_type": "AtlasROI", "atlas_path": str(path), "hemisphere": "lh"}
    config = {"subject_id": "101", "avoid_landmark_regions": False}

    found = preflight(
        "flex", {**config, "roi": {**roi, "label": [1, 2, 99]}}, str(project)
    )
    assert [m.what for m in found] == [
        "label 2 (corpuscallosum) of the ROI in lh.101_DK40.annot",
        "label 99 of the ROI in lh.101_DK40.annot",
    ]
    assert {m.expected_path for m in found} == {str(path)}
    assert preflight("flex", {**config, "roi": {**roi, "label": 3}}, str(project)) == []


def test_a_bare_flex_run_name_is_a_folder_under_flex_search(
    client, project: Path
) -> None:
    config, _ = _corpus_configs(project)["flex"]
    sid = config["subject_id"]
    run = Path(get_path_manager(str(project)).flex_search_run(sid, "my_run"))

    def plan(folder: str) -> dict:
        body = {"config": {**config, "output_folder": folder}}
        answer = client.post("/api/plan/flex", json=body, headers=BEARER)
        assert answer.status_code == 200, answer.text
        return answer.json()["jobs"][0]

    assert (plan("my_run")["output_dir"], plan("my_run")["exists"]) == (str(run), False)
    run.mkdir(parents=True)
    assert plan("my_run")["exists"] and plan(str(run)) == plan("my_run")


# -- other kinds -------------------------------------------------------------------------------


def test_a_simulation_job_without_a_montage_is_refused(client, project: Path) -> None:
    config, subject_ids = _corpus_configs(project)["sim"]
    head_models(project, *subject_ids)
    submitted = submit(client, "sim", {**config, "montages": []}, subject_ids)
    assert submitted.status_code == 422, submitted.text
    assert "at least one montage" in submitted.json()["detail"]


@pytest.mark.parametrize(
    "atlas, region, unknown",
    [
        ("DK40", ["lh.cuneus", "cuneus", "lh.cuneos"], ["lh.cuneos"]),
        ("DK40", "cuneus", []),
        ("DK40", None, []),  # the whole surface
    ],
)
def test_a_cortical_region_the_surface_atlas_lacks_is_refused(
    project: Path, monkeypatch, atlas, region, unknown
) -> None:
    head_models(project, "101")
    pm = get_path_manager()
    for hemi in ("lh", "rh"):
        path = Path(pm.segmentation("101")) / f"{hemi}.101_DK40.annot"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("")
    annot(monkeypatch, ["unknown", "cuneus"], {0, 1})
    found = _analyzer_atlas(pm, "101", "mesh", {"atlas": atlas, "region": region})
    assert [m.what for m in found] == [
        f"region {name!r} in atlas {atlas!r}" for name in unknown
    ]


def test_a_cortical_region_the_volume_atlas_lacks_is_refused(project: Path) -> None:
    pm = get_path_manager(str(project))
    volume = Path(pm.fastsurfer_mri("101")) / "aparc.DKTatlas+aseg.deep.mgz"
    volume.parent.mkdir(parents=True)
    volume.write_text("")
    config = {"atlas": "DK40", "region": ["lh.cuneus", "lh.cuneos"]}
    found = _analyzer_atlas(pm, "101", "voxel", config)
    assert [m.what for m in found] == ["region 'lh.cuneos' in atlas 'DK40'"]


def test_an_unknown_glass_brain_colour_map_is_refused(
    client, project: Path, monkeypatch
) -> None:
    import matplotlib

    monkeypatch.setattr(matplotlib, "colormaps", {"hot": None, "viridis": None})
    config, subject_ids = _corpus_configs(project)["nilearn"]
    config = {**config, "create_glass_brain": True}

    def asked(cmap: str, **more) -> int:
        body = {**config, "glass_brain_cmap": cmap, **more}
        answer = client.post(
            "/api/jobs/preflight",
            json={"kind": "nilearn", "config": body, "subject_ids": subject_ids},
            headers=BEARER,
        )
        assert answer.status_code == 200 or cmap in answer.json()["detail"]
        return answer.status_code

    assert asked("viridis") == asked("hot") == 200
    assert asked("viridus") == 422
    assert asked("viridus", create_glass_brain=False) == 200  # not drawn, not read


# -- subject ids -------------------------------------------------------------------------------


@pytest.mark.parametrize("kind", ["sim", "flex", "analyzer", "pre", "leadfield"])
def test_a_subject_id_with_the_sub_prefix_is_refused(
    client, project: Path, kind: str
) -> None:
    """It used to be prefixed again, and the refusal then named ``sub-sub-101``."""
    config, _ = _corpus_configs(project)[kind]
    answer = submit(client, kind, {**config, "subject_id": "sub-101"}, ["sub-101"])
    assert answer.status_code == 422, answer.text
    detail = answer.json()["detail"]
    assert "leave out the 'sub-' prefix" in detail and "'101'" in detail
    assert "sub-sub" not in detail


def test_the_scripting_api_refuses_a_subject_id_with_the_sub_prefix(
    project: Path,
) -> None:
    pm = get_path_manager(str(project))
    with pytest.raises(ValueError, match="leave out the 'sub-' prefix"):
        pm.m2m("sub-101")


def test_a_folder_named_sub_sub_does_not_break_the_subject_list(project: Path) -> None:
    pm = get_path_manager(str(project))
    head_models(project, "101")
    (Path(pm.simnibs()) / "sub-sub-101").mkdir()
    assert pm.list_simnibs_subjects() == ["101"]
