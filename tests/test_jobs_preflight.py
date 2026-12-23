"""``tit.jobs.preflight``: a job's required inputs are checked on disk before it is queued.

The regression: an analyzer job in voxel space with a cortical DK40 target on a subject with no
FastSurfer/recon-all parcellation was accepted and only failed minutes later inside the runner
(``FileNotFoundError: Atlas 'DK40' not found in .../fastsurfer/sub-101/mri, ...``). Every test
here builds a project tree from the PathManager's own paths, proves "all present" is ``[]``,
then removes one input and expects the one :class:`MissingInput` naming its path.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.field_mesh import write_central_surface, write_field_mesh
from tit.jobs.preflight import MissingInput, preflight
from tit.paths import get_path_manager

SID = "101"
SIM = "L_Insula"
NET = "GSN-HydroCel-185.csv"


def touch(path: str | Path, text: str = "") -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


@pytest.fixture()
def project(tmp_path: Path) -> Path:
    """A subject with a head model, an EEG net and a finished 2-pair TI simulation."""
    pm = get_path_manager(str(tmp_path))
    touch(Path(pm.m2m(SID)) / f"{SID}.msh")
    touch(
        Path(pm.eeg_positions(SID)) / NET,
        "Electrode,10,0,0,E1\nElectrode,20,0,0,E2\nElectrode,30,0,0,E3\nElectrode,40,0,0,E4\n",
    )
    write_field_mesh(pm.ti_mesh(SID, SIM))
    write_central_surface(pm.ti_central_surface(SID, SIM))
    # The names v3.1.1 writes (Dataset 000, sub-LA/Simulations/L_Insula/TI/niftis/).
    niftis = Path(pm.simulation(SID, SIM)) / "TI" / "niftis"
    touch(niftis / f"grey_{SIM}_TI_subject_TI_max.nii.gz")
    touch(niftis / f"grey_{SIM}_TI_MNI_MNI_TI_max.nii.gz")
    return tmp_path


def saved_run(
    sim_dir: Path, mode: str, channels: int, fields=("TI_max",)
) -> list[Path]:
    """What a finished run keeps for on-demand fields: its record, a field mesh carrying
    *fields* (a Gmsh 2.2 ASCII mesh of no elements), and its channel meshes (returned).
    """
    import json

    sim = sim_dir.name
    touch(
        sim_dir / "documentation" / "config.json",
        json.dumps(
            {
                "subject_id": SID,
                "conductivity": "scalar",
                "electrode_pairs": [["a", "b"]] * channels,
            }
        ),
    )
    lines = [
        "$MeshFormat",
        "2.2 0 8",
        "$EndMeshFormat",
        "$Nodes",
        "1",
        "1 0 0 0",
        "$EndNodes",
        "$Elements",
        "0",
        "$EndElements",
    ]
    for field in fields:
        lines += [
            "$ElementData",
            "1",
            f'"{field}"',
            "1",
            "0.0",
            "3",
            "0",
            "1",
            "0",
            "$EndElementData",
        ]
    touch(sim_dir / mode / "mesh" / f"{sim}_{mode}.msh", "\n".join(lines) + "\n")
    labels = "ABCDEFGH"[:channels] if mode == "mTI" else "12"
    return [
        touch(sim_dir / "high_Frequency" / "mesh" / f"{SID}_TDCS_{label}_scalar.msh")
        for label in labels
    ]


def missing_paths(found: list[MissingInput]) -> list[str]:
    return [m.expected_path for m in found]


# -- analyzer ---------------------------------------------------------------------------------


def analyzer_config(space: str, **overrides) -> dict:
    return {
        "mode": "single",
        "subject_id": SID,
        "simulation": SIM,
        "space": space,
        "analysis_type": "cortical",
        "atlas": "DK40",
        "region": "lh.insula",
        **overrides,
    }


def test_analyzer_voxel_cortical_dk40_needs_a_volume_parcellation(
    project: Path,
) -> None:
    """The real case: the surface atlas id resolves to FastSurfer's DKT volume in voxel space."""
    found = preflight("analyzer", analyzer_config("voxel"), str(project))
    assert len(found) == 1
    item = found[0]
    pm = get_path_manager()
    assert item.expected_path == str(
        Path(pm.fastsurfer_mri(SID)) / "aparc.DKTatlas+aseg.deep.mgz"
    )
    assert "DK40" in item.what and SID in item.what
    assert "FastSurfer" in item.how_to_fix and "mesh space" in item.how_to_fix


def test_analyzer_voxel_cortical_passes_once_fastsurfer_or_recon_all_exists(
    project: Path,
) -> None:
    pm = get_path_manager()
    touch(Path(pm.freesurfer_mri(SID)) / "aparc.DKTatlas+aseg.mgz")
    assert preflight("analyzer", analyzer_config("voxel"), str(project)) == []


def test_analyzer_mesh_cortical_dk40_needs_no_parcellation(project: Path) -> None:
    """Same target in mesh space: the SimNIBS built-in atlas comes from the m2m itself."""
    assert preflight("analyzer", analyzer_config("mesh"), str(project)) == []


def test_analyzer_missing_simulation_names_the_folder_and_the_simulation(
    project: Path,
) -> None:
    found = preflight(
        "analyzer", analyzer_config("mesh", simulation="R_Insula"), str(project)
    )
    pm = get_path_manager()
    assert missing_paths(found) == [pm.simulation(SID, "R_Insula")]
    assert "R_Insula" in found[0].how_to_fix


def test_analyzer_mesh_needs_the_field_mesh_and_the_central_surface(
    project: Path,
) -> None:
    pm = get_path_manager()
    Path(pm.ti_central_surface(SID, SIM)).unlink()
    found = preflight("analyzer", analyzer_config("mesh"), str(project))
    assert missing_paths(found) == [pm.ti_central_surface(SID, SIM)]
    Path(pm.ti_mesh(SID, SIM)).unlink()
    found = preflight("analyzer", analyzer_config("mesh"), str(project))
    assert missing_paths(found) == [pm.ti_mesh(SID, SIM)]


def test_analyzer_voxel_needs_its_niftis_or_what_produces_them(project: Path) -> None:
    pm = get_path_manager()
    niftis = Path(pm.simulation(SID, SIM)) / "TI" / "niftis"
    for nifti in niftis.iterdir():
        nifti.unlink()  # NIfTIs are opt-in: the job writes the ones it reads
    channels = saved_run(Path(pm.simulation(SID, SIM)), "TI", 2, fields=())
    cfg = analyzer_config("voxel", analysis_type="spherical", atlas=None)
    assert preflight("analyzer", cfg, str(project)) == []
    channels[1].unlink()  # TI_max was not saved, and now it cannot be computed
    found = preflight("analyzer", cfg, str(project))
    assert missing_paths(found) == [pm.ti_mesh(SID, SIM)]
    assert found[0].what == f"field TI_max for sub-{SID} / {SIM}"
    assert str(channels[1]) in found[0].how_to_fix


def test_analyzer_voxel_reads_a_nifti_only_archive_and_an_older_name(
    project: Path,
) -> None:
    # The selector first: the field mesh is gone, the NIfTI it needs is there.
    pm = get_path_manager()
    Path(pm.ti_mesh(SID, SIM)).unlink()
    cfg = analyzer_config("voxel", analysis_type="spherical", atlas=None)
    assert preflight("analyzer", cfg, str(project)) == []
    # A renamed, unsuffixed NIfTI from an older release, found by the selector's scan.
    niftis = Path(pm.simulation(SID, SIM)) / "TI" / "niftis"
    (niftis / f"grey_{SIM}_TI_subject_TI_max.nii.gz").rename(
        niftis / "grey_old_field.nii.gz"
    )
    assert preflight("analyzer", cfg, str(project)) == []


def test_analyzer_mask_and_head_model(project: Path) -> None:
    cfg = analyzer_config(
        "mesh", analysis_type="mask", atlas=None, mask_path="/nope/mask.nii.gz"
    )
    found = preflight("analyzer", cfg, str(project))
    assert missing_paths(found) == ["/nope/mask.nii.gz"]
    pm = get_path_manager()
    Path(pm.m2m(SID), f"{SID}.msh").unlink()
    found = preflight("analyzer", analyzer_config("mesh"), str(project))
    assert str(Path(pm.m2m(SID)) / f"{SID}.msh") in missing_paths(found)


def test_analyzer_group_checks_every_subject(project: Path) -> None:
    cfg = analyzer_config(
        "mesh", mode="group", subject_id=None, subject_ids=[SID, "102"]
    )
    found = preflight("analyzer", cfg, str(project))
    pm = get_path_manager()
    assert missing_paths(found) == [pm.m2m("102")]


# -- sim --------------------------------------------------------------------------------------


def sim_config(**montage) -> dict:
    return {
        "subject_id": SID,
        "montages": [
            {
                "_type": "Montage",
                "name": "m1",
                "mode": "net",
                "electrode_pairs": [["E1", "E2"], ["E3", "E4"]],
                "eeg_net": NET,
                **montage,
            }
        ],
    }


def test_sim_all_present(project: Path) -> None:
    assert preflight("sim", sim_config(), str(project)) == []


def test_sim_missing_head_model(project: Path) -> None:
    pm = get_path_manager()
    Path(pm.m2m(SID), f"{SID}.msh").unlink()
    cfg = sim_config()
    assert missing_paths(preflight("sim", cfg, str(project))) == [
        str(Path(pm.m2m(SID)) / f"{SID}.msh")
    ]


def test_sim_missing_eeg_net_and_unknown_electrode(project: Path) -> None:
    pm = get_path_manager()
    found = preflight("sim", sim_config(eeg_net="EEG10-10.csv"), str(project))
    assert missing_paths(found) == [str(Path(pm.eeg_positions(SID)) / "EEG10-10.csv")]
    found = preflight(
        "sim", sim_config(electrode_pairs=[["E1", "E99"], ["E3", "E4"]]), str(project)
    )
    assert len(found) == 1 and "E99" in found[0].what


def test_sim_xyz_montages_need_no_net(project: Path) -> None:
    cfg = sim_config(
        mode="freehand", eeg_net=None, electrode_pairs=[[[0, 0, 0], [1, 1, 1]]]
    )
    assert preflight("sim", cfg, str(project)) == []


# -- flex / ex / mex / leadfield ----------------------------------------------------------------


def test_flex_mapping_net_and_atlas_paths(project: Path) -> None:
    pm = get_path_manager()
    cfg = {
        "subject_id": SID,
        "enable_mapping": True,
        "eeg_net": "GSN-HydroCel-185",
        "roi": {"_type": "SphericalROI", "center": [0, 0, 0], "radius": 5},
    }
    for kind in ("flex", "flex_adaptive", "flex_multi_threshold"):
        assert preflight(kind, cfg, str(project)) == []
    cfg["eeg_net"] = "EGI256"
    found = preflight("flex", cfg, str(project))
    assert missing_paths(found) == [str(Path(pm.eeg_positions(SID)) / "EGI256.csv")]
    cfg["eeg_net"] = "GSN-HydroCel-185"
    cfg["roi"] = {
        "_type": "SubcorticalROI",
        "atlas_path": ["/a.mgz", "/a.mgz", "/b.mgz"],
        "label": [1, 2, 3],
    }
    found = preflight("flex", cfg, str(project))
    assert missing_paths(found) == ["/a.mgz", "/b.mgz"]


def test_flex_skin_visualization_net_is_a_name_in_eeg_positions(project: Path) -> None:
    """The Optimizer's "Visualization EEG net" dropdown sends the catalog's bare CSV name.

    Regression (v3.1.0 user report): ``Path(name).is_file()`` resolved that name against
    the server's working directory, so every net picked from the list was refused with
    "Pick an existing net CSV", on every host OS.
    """
    pm = get_path_manager()
    cfg = {"subject_id": SID, "skin_visualization_net": NET}
    assert preflight("flex", cfg, str(project)) == []
    cfg["skin_visualization_net"] = "EGI256.csv"
    found = preflight("flex", cfg, str(project))
    assert missing_paths(found) == [str(Path(pm.eeg_positions(SID)) / "EGI256.csv")]


def test_ex_and_mex_leadfield_and_roi_csvs(project: Path) -> None:
    pm = get_path_manager()
    touch(Path(pm.leadfields(SID)) / "lf.hdf5")
    touch(Path(pm.rois(SID)) / "target.csv")
    cfg = {"subject_id": SID, "leadfield_hdf": "lf.hdf5", "roi_name": "target"}
    for kind in ("ex", "mex"):
        assert preflight(kind, cfg, str(project)) == []
    cfg = {
        "subject_id": SID,
        "leadfield_hdf": "other.hdf5",
        "roi_names": ["target", "second.csv"],
    }
    found = preflight("ex", cfg, str(project))
    assert missing_paths(found) == [
        str(Path(pm.leadfields(SID)) / "other.hdf5"),
        str(Path(pm.rois(SID)) / "second.csv"),
    ]
    assert "leadfield" in found[0].how_to_fix.lower()


def test_a_subjects_leadfield_and_atlas_must_be_its_own(project: Path) -> None:
    """A per-subject path that lies in another subject's derivatives is refused.

    Regression: a multi-subject Optimizer plan step carried sub-101's absolute leadfield and
    atlas paths to every subject; ``Path(leadfields(sid)) / hdf`` lets an absolute path win,
    so sub-102 ran on sub-101's leadfield (and target) with no error.
    """
    pm = get_path_manager()
    other = "102"
    touch(Path(pm.m2m(other)) / f"{other}.msh")
    hdf = touch(Path(pm.leadfields(SID)) / f"{SID}_leadfield_GSN.hdf5")
    aseg = touch(Path(pm.freesurfer_mri(SID)) / "aseg.mgz")
    annot = touch(Path(pm.segmentation(SID)) / "lh.DK40.annot")
    sub_roi = {"_type": "SubcorticalROI", "atlas_path": [str(aseg)], "label": [10]}
    cortical = {"_type": "AtlasROI", "atlas_path": str(annot), "label": 17}
    ex_atlas = {"roi_names": [], "roi_atlas": [{"atlas_path": str(aseg), "label": 10}]}
    # Each file is sub-101's own: nothing missing.
    assert (
        preflight("ex", {"subject_id": SID, "leadfield_hdf": str(hdf)}, str(project))
        == []
    )
    assert preflight("ex", {"subject_id": SID, **ex_atlas}, str(project)) == []
    for roi in (sub_roi, cortical):
        assert preflight("flex", {"subject_id": SID, "roi": roi}, str(project)) == []
    # The same files for sub-102 -- absolute, or climbing out of its leadfields folder.
    climbing = f"../../sub-{SID}/leadfields/{hdf.name}"
    for leadfield in (str(hdf), climbing):
        found = preflight(
            "mex", {"subject_id": other, "leadfield_hdf": leadfield}, str(project)
        )
        assert missing_paths(found) == [leadfield]
        assert (
            f"sub-{other}" in found[0].what
            and pm.leadfields(other) in found[0].how_to_fix
        )
    for roi in (sub_roi, cortical, {**sub_roi, "atlas_space": "subject"}):
        found = preflight("flex", {"subject_id": other, "non_roi": roi}, str(project))
        assert len(found) == 1 and f"sub-{other}" in found[0].what
    found = preflight("ex", {"subject_id": other, **ex_atlas}, str(project))
    assert missing_paths(found) == [str(aseg)]
    # An MNI-space atlas is not a subject's file.
    mni = {**sub_roi, "atlas_space": "mni"}
    assert preflight("flex", {"subject_id": other, "roi": mni}, str(project)) == []
    mni_ex = {
        "roi_names": [],
        "roi_atlas": [{"atlas_path": str(aseg), "atlas_space": "mni"}],
    }
    assert preflight("ex", {"subject_id": other, **mni_ex}, str(project)) == []


def test_a_file_symlinked_into_a_subjects_folder_is_its_own(
    project: Path, tmp_path: Path
) -> None:
    """A leadfield or mask linked in from shared storage belongs to the subject whose folder
    holds the link; only the folder is resolved, not the file."""
    pm = get_path_manager()
    shared = touch(tmp_path / "shared_storage" / "big.hdf5")
    link = Path(pm.leadfields(SID)) / f"{SID}_leadfield_GSN.hdf5"
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(shared)
    found = preflight(
        "ex", {"subject_id": SID, "leadfield_hdf": str(link)}, str(project)
    )
    assert found == []
    assert (
        preflight("ex", {"subject_id": SID, "leadfield_hdf": link.name}, str(project))
        == []
    )


def test_leadfield_needs_the_cap(project: Path) -> None:
    pm = get_path_manager()
    assert (
        preflight(
            "leadfield",
            {"subject_id": SID, "eeg_net": "GSN-HydroCel-185"},
            str(project),
        )
        == []
    )
    found = preflight(
        "leadfield", {"subject_id": SID, "eeg_net": "EEG10-10"}, str(project)
    )
    assert missing_paths(found) == [str(Path(pm.eeg_positions(SID)) / "EEG10-10.csv")]


# -- source / stats / nifti_average / nilearn / blender / pre -------------------------------------


def test_source_forward_and_fsavg_map(project: Path) -> None:
    pm = get_path_manager()
    cfg = {
        "mode": "forward",
        "subject_ids": [SID],
        "forward": {"eeg_net": "GSN-HydroCel-185"},
    }
    assert preflight("source", cfg, str(project)) == []
    cfg["forward"]["eeg_net"] = "EEG10-10"
    assert missing_paths(preflight("source", cfg, str(project))) == [
        str(Path(pm.eeg_positions(SID)) / "EEG10-10.csv")
    ]
    cfg = {"mode": "fsavg_map", "pairs": [{"subject_id": SID, "simulation": SIM}]}
    assert preflight("source", cfg, str(project)) == []
    Path(pm.ti_central_surface(SID, SIM)).unlink()
    assert missing_paths(preflight("source", cfg, str(project))) == [
        pm.ti_central_surface(SID, SIM)
    ]


def test_group_tools_need_the_mni_nifti(project: Path) -> None:
    pm = get_path_manager()
    subjects = [{"subject_id": SID, "simulation_name": SIM, "response": 1}]
    assert preflight("stats", {"subjects": subjects}, str(project)) == []
    assert preflight("nifti_average", {"subjects": subjects}, str(project)) == []
    pairs = [{"subject_id": SID, "simulation_name": SIM}]
    assert preflight("nilearn", {"subject_simulation_pairs": pairs}, str(project)) == []
    mni = (
        Path(pm.simulation(SID, SIM))
        / "TI"
        / "niftis"
        / f"grey_{SIM}_TI_MNI_MNI_TI_max.nii.gz"
    )
    mni.unlink()
    channels = saved_run(Path(pm.simulation(SID, SIM)), "TI", 2)
    cases = (
        ("stats", {"subjects": subjects}),
        ("nifti_average", {"subjects": subjects}),
        ("nilearn", {"subject_simulation_pairs": pairs}),
    )
    for kind, cfg in cases:  # the job writes the MNI NIfTI from the saved field mesh
        assert preflight(kind, cfg, str(project)) == [], kind
    channels[0].unlink()  # TI_max is saved, so no channel mesh is needed
    assert preflight("stats", {"subjects": subjects}, str(project)) == []
    saved_run(Path(pm.simulation(SID, SIM)), "TI", 2, fields=())[0].unlink()
    for kind, cfg in cases:  # not saved, and not producible: name what is missing
        found = preflight(kind, cfg, str(project))
        assert missing_paths(found) == [str(mni)], kind
        assert str(channels[0]) in found[0].how_to_fix
    # white matter is a different file, resolved through the stats config's own default.
    found = preflight(
        "stats", {"subjects": subjects, "tissue_type": "white"}, str(project)
    )
    assert missing_paths(found) == [
        str(mni.with_name(f"white_{SIM}_TI_MNI_MNI_TI_max.nii.gz"))
    ]
    # A name the simulator does not write is reported as such, whatever is producible.
    found = preflight(
        "nifti_average",
        {"subjects": subjects, "nifti_file_pattern": "{simulation_name}_mine.nii.gz"},
        str(project),
    )
    assert "is not a NIfTI the L_Insula simulation" in found[0].how_to_fix


def test_group_tools_read_an_mti_simulation_from_mti_niftis(project: Path) -> None:
    """The group tools only looked in TI/niftis/, so an mTI simulation was refused with
    "re-run with map_to_mni", which no re-run could satisfy. mTI writes mTI/niftis/ with
    mTI names (grey_<sim>_mTI.msh's mTI_max field, mesh2nii's _MNI_MNI spelling), and a
    missing one is produced from its field mesh and lettered channel meshes."""
    pm = get_path_manager()
    mti = "Thalamus_mTI"
    sim_dir = Path(pm.simulation(SID, mti))
    channels = saved_run(sim_dir, "mTI", 4, fields=())
    mni = touch(sim_dir / "mTI" / "niftis" / f"grey_{mti}_mTI_MNI_MNI_mTI_max.nii.gz")
    subjects = [{"subject_id": SID, "simulation_name": mti, "response": 1}]
    pairs = [{"subject_id": SID, "simulation_name": mti}]
    cases = (
        ("stats", {"subjects": subjects}),
        ("nifti_average", {"subjects": subjects}),
        ("nilearn", {"subject_simulation_pairs": pairs}),
    )
    for kind, cfg in cases:
        assert preflight(kind, cfg, str(project)) == [], kind
    mni.unlink()
    for kind, cfg in cases:
        assert preflight(kind, cfg, str(project)) == [], kind
    channels[3].unlink()
    for kind, cfg in cases:
        found = preflight(kind, cfg, str(project))
        assert missing_paths(found) == [str(mni)], kind
        assert f"{SID}_TDCS_D_scalar.msh" in found[0].how_to_fix


def test_nifti_average_subject_space_reads_the_subject_file(project: Path) -> None:
    """The subject-space default named grey_<sim>_TI_max.nii.gz, a file no simulation
    writes, so a Subject-space average never found its input."""
    subjects = [{"subject_id": SID, "simulation_name": SIM}]
    assert (
        preflight(
            "nifti_average", {"subjects": subjects, "space": "subject"}, str(project)
        )
        == []
    )


def test_stats_fsaverage_space_needs_the_projection(project: Path) -> None:
    pm = get_path_manager()
    subjects = [{"subject_id": SID, "simulation_name": SIM, "response": 1}]
    cfg = {"subjects": subjects, "space": "fsaverage", "fsaverage_spacing": 5}
    msh = (
        Path(pm.sim_fsaverage(SID, SIM))
        / f"sub-{SID}_sim-{SIM}_space-fsaverage5_fields.msh"
    )
    # A projection from before the .msh format is not read, so it does not count.
    touch(msh.with_suffix(".npz"))
    found = preflight("stats", cfg, str(project))
    assert missing_paths(found) == [str(msh)]
    assert "Re-run the fsaverage projection" in found[0].how_to_fix
    touch(msh)
    assert preflight("stats", cfg, str(project)) == []


def test_blender_needs_the_simulation(project: Path) -> None:
    pm = get_path_manager()
    assert (
        preflight("blender", {"subject_id": SID, "simulation_name": SIM}, str(project))
        == []
    )
    found = preflight(
        "blender", {"subject_id": SID, "simulation_name": "nope"}, str(project)
    )
    assert missing_paths(found) == [pm.simulation(SID, "nope")]


def test_pre_charm_needs_a_bids_t1(project: Path) -> None:
    pm = get_path_manager()
    cfg = {"subject_ids": ["102"], "create_m2m": True}
    found = preflight("pre", cfg, str(project))
    assert missing_paths(found) == [pm.bids_anat("102")]
    assert "T1w" in found[0].how_to_fix
    # Conversion with no T1w source files cannot supply it: still missing.
    assert missing_paths(preflight("pre", {**cfg, "convert_dicom": True}, str(project)))
    # T1w DICOMs waiting in sourcedata: this run's conversion supplies it, nothing missing yet.
    touch(Path(pm.sourcedata_subject("102")) / "T1w" / "dicom" / "IM0001")
    assert preflight("pre", {**cfg, "convert_dicom": True}, str(project)) == []


def test_electrode_overlay_tool_needs_its_config_reference_and_net(
    project: Path,
) -> None:
    """The smoke row's own shape: it was accepted with a config.json that did not exist and
    then died with ``FileNotFoundError`` (job 6f516be8f8194e40, 2026-11-03)."""
    pm = get_path_manager()
    record = touch(Path(pm.simulation(SID, SIM)) / "documentation" / "config.json")
    reference = Path(pm.simulation(SID, SIM)) / "TI" / "niftis"
    reference = reference / f"grey_{SIM}_TI_subject_TI_max.nii.gz"
    out = Path(pm.project_dir) / "derivatives" / "ti-toolbox" / "overlay.nii"

    def tools(*args: str) -> list[MissingInput]:
        config = {"module": "tit.tools.electrode_overlay", "args": list(args)}
        return preflight("tools", config, str(project))

    net = ["--eeg-positions-dir", pm.eeg_positions(SID)]
    assert tools(str(record), str(reference), str(out), *net) == []
    gone = Path(pm.simulation(SID, "gone")) / "documentation" / "config.json"
    found = tools(str(gone), str(reference), str(out), *net)
    assert missing_paths(found) == [str(gone)]
    assert found[0].what == "simulation config for tit.tools.electrode_overlay"
    found = tools(
        str(record), str(reference) + ".missing", str(out), "--eeg-positions-dir=/x"
    )
    assert missing_paths(found) == [str(reference) + ".missing", "/x"]
    # A relative path is the project's, as the argument jail reads it; the output is never checked.
    relative = str(record.relative_to(project))
    assert tools(relative, str(reference), "no/such/dir/out.nii") == []
    assert missing_paths(tools("nope.json", str(reference), str(out))) == [
        str(project / "nope.json")
    ]
    # An argument list the tool's parser refuses is the tool's own error, not a missing file.
    assert tools(str(gone)) == []
    assert tools("-h") == []


def test_unknown_or_uncheckable_kinds_and_configs_are_silent(project: Path) -> None:
    assert preflight("project_init", {}, str(project)) == []
    assert preflight("tools", {"module": "tit.tools.x"}, str(project)) == []
    assert preflight("analyzer", {"simulation": SIM}, str(project)) == []
    assert preflight("sim", {"montages": "not-a-list"}, str(project)) == []
