"""No listing the app shows names a hidden file or folder.

What this pins (2026-12-17)
    macOS leaves ``.DS_Store`` in every folder Finder opens and ``._<name>`` AppleDouble files on
    every non-HFS volume it writes (network shares, exFAT drives, Docker bind mounts); dot-folders
    (``.git``, ``.ipynb_checkpoints``) arrive with copied data. The app listed them: a group
    statistics run showed ``.DS Store`` among its files, an AppleDouble ``._roi.csv`` became an ROI
    called ``._roi``, ``._x.hdf5`` a leadfield, ``._x.nii.gz`` a custom atlas and a Viewer layer, a
    ``.hidden/`` folder an analysis or a group run, and a ``sourcedata/sub-<id>/T1w/`` folder
    holding only ``.DS_Store`` made a subject appear with raw data staged. Every listing now skips
    names that start with ``.``, and (2026-12-18) Windows/macOS junk names too: ``Thumbs.db``,
    ``desktop.ini``, ``__MACOSX/`` and ``~$`` Office lock files (:func:`tit.paths.is_junk`).

How
    One project: subject ``ernie`` with one real entry in every listed folder, and beside it
    ``.DS_Store``, ``Thumbs.db``, ``desktop.ini``, ``._x<suffix>`` and ``~$x<suffix>`` (with the
    same content as the real entry, so only its name can keep it out) and ``.hidden<suffix>/``
    and ``__MACOSX/`` folders holding another copy (so walks and folder listings are covered). Each row of the table is one route the desktop draws a list from. The
    route must answer, must name the real entry, and must name no hidden one. The last rows
    (simulations, EEG nets, notebooks) already skipped hidden names and stay here as guards.

Run: .venv/bin/python -m pytest tests/test_hidden_files_not_listed.py -q -p no:cacheprovider
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from tit.paths import get_path_manager, reset_path_manager  # noqa: E402
from tit.server.app import create_app  # noqa: E402
from tit.server.settings import ServerSettings  # noqa: E402

TOKEN = "test-token-hidden"
BEARER = {"Authorization": f"Bearer {TOKEN}"}
HIDDEN = (".DS_Store", "._x", ".hidden", "Thumbs.db", "desktop.ini", "__MACOSX", "~$x")


def _plant(directory: str | Path, suffix: str, content: bytes | str) -> None:
    """OS junk beside the real entry: dot-files and Windows/macOS names (see :data:`HIDDEN`).

    ``.DS_Store``, ``Thumbs.db``, ``desktop.ini``, ``._x<suffix>`` and ``~$x<suffix>`` (an Office
    lock file), plus ``.hidden<suffix>/x<suffix>`` and ``__MACOSX/x<suffix>`` folders.
    """
    directory = Path(directory)
    data = content.encode() if isinstance(content, str) else content
    (directory / ".DS_Store").write_bytes(b"\x00\x00\x00\x01Bud1")
    (directory / "Thumbs.db").write_bytes(b"\xd0\xcf\x11\xe0")
    (directory / "desktop.ini").write_text("[.ShellClassInfo]\n")
    (directory / f"._x{suffix}").write_bytes(data)
    (directory / f"~$x{suffix}").write_bytes(data)
    for folder in (directory / f".hidden{suffix}", directory / "__MACOSX"):
        folder.mkdir()
        (folder / f"x{suffix}").write_bytes(data)


def _write(path: str | Path, content: bytes | str) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, str):
        path.write_text(content)
    else:
        path.write_bytes(content)
    return path


@pytest.fixture()
def project(tmp_path: Path):
    reset_path_manager()
    _write(tmp_path / "dataset_description.json", "{}")
    pm = get_path_manager(str(tmp_path))
    m2m = pm.m2m("ernie")

    # Head model files (Viewer candidates and the Viewer's anatomy tree).
    _write(Path(m2m, "T1.nii.gz"), b"t1")
    _write(Path(m2m, "ernie.msh"), b"")
    _write(Path(m2m, "final_tissues.nii.gz"), b"")  # with the mesh: charm finished
    _plant(m2m, ".nii.gz", b"t1")

    roi = "-30.0,10.0,5.0\n"
    _write(Path(pm.rois("ernie"), "L_Insula.csv"), roi)
    _plant(pm.rois("ernie"), ".csv", roi)

    leadfield = b"0" * 1024
    _write(
        Path(pm.leadfields("ernie"), "ernie_leadfield_GSN-HydroCel-185.hdf5"), leadfield
    )
    _plant(pm.leadfields("ernie"), ".hdf5", leadfield)

    cap = "Electrode,1.0,2.0,3.0,E001\nElectrode,4.0,5.0,6.0,E002\n"
    _write(Path(pm.eeg_positions("ernie"), "GSN-HydroCel-185.csv"), cap)
    _plant(pm.eeg_positions("ernie"), ".csv", cap)

    _write(Path(pm.masks("ernie"), "my_mask.nii.gz"), b"mask")
    _plant(pm.masks("ernie"), ".nii.gz", b"mask")

    report = "<html><body>report</body></html>"
    reports = Path(pm.reports(), "sub-ernie")
    _write(reports / "simulation_report_20260101_120000.html", report)
    _plant(reports, ".html", report)

    stim = Path(m2m, "stim_configs")
    freehand = {"type": "U", "electrode_positions": {"E001": [1, 2, 3]}}
    _write(stim / "my_freehand.json", json.dumps({"name": "my_freehand", **freehand}))
    _plant(stim, ".json", json.dumps({"name": "._x", **freehand}))

    flex_run = Path(pm.flex_search_run("ernie", "20260101_000000"))
    _write(flex_run / "flex_meta.json", json.dumps({"goal": "mean"}))
    _write(flex_run / "pareto_front.png", b"png")
    _plant(flex_run, ".png", b"png")

    sim = Path(pm.simulation("ernie", "L_Insula"))
    _write(sim / "documentation" / "config.json", "{}")
    analysis = {"field_name": "TI_max", "regions": ["Left-Thalamus"]}
    results = "Metric,Value\nfield_name,TI_max\n"
    voxel = sim / "Analyses" / "Voxel"
    _write(voxel / "cortical_thalamus_aparc" / "analysis.json", json.dumps(analysis))
    _write(voxel / "cortical_thalamus_aparc" / "results.csv", results)
    _write(voxel / ".hidden" / "analysis.json", json.dumps(analysis))
    _write(voxel / ".hidden" / "results.csv", results)
    os.makedirs(Path(pm.simulations("ernie"), ".hidden"))

    # The simulation's network outputs and a dated render folder (the Networks tab).
    _write(sim / "tract" / "cst_lh.trx", b"trx")
    _plant(sim / "tract", ".trx", b"trx")
    renders = Path(
        pm.ti_toolbox(), "visual_exports", "sub-ernie", "L_Insula", "networks"
    )
    _write(renders / "20260101_120000" / "ti_max.png", b"png")
    _plant(renders / "20260101_120000", ".png", b"png")
    _plant(renders, "", b"png")

    stats = Path(pm.ti_toolbox(), "stats")
    run = stats / "permutation" / "run1"
    _write(run / "difference_map.nii.gz", b"nii")
    _plant(run, ".nii.gz", b"nii")
    for root in (
        stats,
        stats / "permutation",
        Path(pm.ti_toolbox(), "nilearn_visuals"),
        Path(pm.ti_toolbox(), "group_analysis"),
        Path(pm.ti_toolbox(), "nifti_average"),
    ):
        _write(root / ".hidden" / "x.nii.gz", b"nii")

    # A subject whose staged raw data is only Finder's and AppleDouble's leftovers.
    ghost = Path(pm.sourcedata(), "sub-ghost")
    os.makedirs(ghost / "T1w")
    _plant(ghost / "T1w", ".dcm", b"DICM")
    _write(ghost / "._x.tgz", b"\x1f\x8b")

    notebooks = tmp_path / "code" / "ti-toolbox" / "notebooks"
    _write(notebooks / "analysis.ipynb", "{}")
    _plant(notebooks, ".ipynb", "{}")

    scenes = tmp_path / "code" / "ti-toolbox" / "viewer" / "scenes"
    _write(scenes / "my-scene.tetravox.json", "{}")
    _plant(scenes, ".tetravox.json", "{}")

    yield pm
    reset_path_manager()


@pytest.fixture()
def client(project, tmp_path_factory, monkeypatch) -> TestClient:
    telemetry_file = tmp_path_factory.mktemp("telemetry") / "telemetry.json"
    monkeypatch.setattr("tit.telemetry._config_path", lambda: telemetry_file)
    monkeypatch.setattr("tit.telemetry._cached_config", None)
    settings = ServerSettings(project_dir=project.project_dir, token=TOKEN)
    return TestClient(create_app(settings), base_url="http://127.0.0.1:8765")


# (route, a name the listing must show, names it must not show beyond HIDDEN)
LISTINGS = [
    ("/api/catalog/subjects", "ernie", ("ghost",)),
    ("/api/catalog/subjects/ernie", "GSN-HydroCel-185", ()),
    ("/api/catalog/rois?subject=ernie", "L_Insula", ()),
    ("/api/catalog/leadfields?subject=ernie", "GSN-HydroCel-185", ()),
    ("/api/catalog/reports?subject=ernie", "simulation_report", ()),
    ("/api/catalog/freehand?subject=ernie", "my_freehand", ()),
    ("/api/catalog/flex-runs?subject=ernie", "pareto_front.png", ()),
    (
        "/api/catalog/analyses?subject=ernie&simulation=L_Insula",
        "cortical_thalamus_aparc",
        (),
    ),
    ("/api/catalog/group", "run1", ()),
    ("/api/catalog/group/stats/run1?type=permutation", "difference_map", ()),
    ("/api/catalog/atlases?subject=ernie&space=subject", "my_mask", ()),
    ("/api/viewer/candidates?subject=ernie", "T1.nii.gz", ()),
    ("/api/viewer/tree?subject=ernie", "T1.nii.gz", ()),
    ("/api/viewer/scenes", "my-scene", ()),
    ("/api/catalog/simulations/L_Insula/networks?subject=ernie", "cst_lh", ()),
    ("/api/catalog/simulations?subject=ernie", "L_Insula", ()),
    ("/api/catalog/eeg-nets?subject=ernie", "GSN-HydroCel-185", ()),
    ("/api/notebooks", "analysis.ipynb", ()),
]


@pytest.mark.parametrize(
    ("route", "shown", "absent"), LISTINGS, ids=[row[0] for row in LISTINGS]
)
def test_a_listing_names_no_hidden_file_or_folder(
    client: TestClient, route: str, shown: str, absent: tuple[str, ...]
) -> None:
    response = client.get(route, headers=BEARER)
    assert response.status_code == 200, response.text
    assert shown in response.text
    leaked = [name for name in (*HIDDEN, *absent) if name in response.text]
    assert not leaked, f"{route} lists {leaked}: {response.text[:2000]}"
