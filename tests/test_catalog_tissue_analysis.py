"""The Results page reads a subject's tissue analysis in either layout, or finds none.

What this pins (2026-12-17): ``tit.catalog.tissue_analysis`` and ``GET
/api/catalog/tissue-analysis``. The analyzer now writes ``tissue_analysis.json``,
``tissue_thickness.png`` and ``tissue_thickness.nii.gz`` in
``PathManager.tissue_analysis_output(sid)``; releases before it wrote one
``<tissue>_analysis/`` folder per tissue (a ``.txt`` report, PNG and PDF figures), and a new
run leaves those in place. The reader must return:

* the record as written and both files when the new layout is there;
* the old PNGs (never the PDFs or reports) when only the old layout is there;
* ``record: None``, no files and no old figures for an analysed-never subject;
* ``None`` (the route: 404) for a subject the project does not have;
* ``record: None`` for a record that is not JSON, and nothing outside the project;
* from the route, ``record: null`` (not a 500) for JSON that is not a record of this shape,
  so the subject's Results stay readable.

Expected values are the files each test writes; the record's content is the one the analyzer
wrote for Dataset 000 sub-LA (``desktop/tests/fixtures/tissue_analysis.json``), read back
with the standard library.

Reproduce: ``.venv/bin/python -m pytest tests/test_catalog_tissue_analysis.py -q``.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from tests.contract_project import TISSUE_RECORD
from tit import catalog
from tit.paths import get_path_manager

SID = "LA"
OLD_FILES = ("analysis.txt", "thickness.png", "thickness.pdf", "methodology.png")


@pytest.fixture()
def project(tmp_path: Path):
    """A project with sub-LA's head model, and the PathManager on it."""
    (tmp_path / "project").mkdir()
    pm = get_path_manager(str(tmp_path / "project"))
    os.makedirs(pm.m2m(SID))
    Path(pm.m2m(SID), "T1.nii.gz").write_bytes(b"t1")
    return pm


def _root(pm) -> Path:
    return Path(pm.tissue_analysis_output(SID))


def _new_layout(pm) -> None:
    root = _root(pm)
    root.mkdir(parents=True, exist_ok=True)
    (root / "tissue_analysis.json").write_bytes(TISSUE_RECORD.read_bytes())
    (root / "tissue_thickness.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (root / "tissue_thickness.nii.gz").write_bytes(b"\x1f\x8b")
    (root / "tissue_analysis.csv").write_bytes(b"subject_id,tissue\n")


def _old_layout(pm) -> None:
    for tissue in ("bone", "csf", "skin"):
        folder = _root(pm) / f"{tissue}_analysis"
        folder.mkdir(parents=True)
        for suffix in OLD_FILES:
            (folder / f"{tissue}_{suffix}").write_bytes(b"old")


def test_new_layout_gives_the_record_and_its_files(project):
    _new_layout(project)

    found = catalog.tissue_analysis(project, SID)

    root = _root(project)
    assert found["path"] == str(root)
    assert found["record"] == json.loads(TISSUE_RECORD.read_text(encoding="utf-8"))
    assert Path(found["figure"]) == (root / "tissue_thickness.png").resolve()
    assert Path(found["thickness_map"]) == (root / "tissue_thickness.nii.gz").resolve()
    assert Path(found["table"]) == (root / "tissue_analysis.csv").resolve()
    assert found["legacy_figures"] == []


def test_old_layout_alone_gives_its_pngs_and_no_record(project):
    _old_layout(project)

    found = catalog.tissue_analysis(project, SID)

    assert found["record"] is None
    assert found["figure"] is None and found["thickness_map"] is None
    assert found["table"] is None
    names = sorted(Path(a["path"]).name for a in found["legacy_figures"])
    assert names == sorted(
        f"{tissue}_{suffix}"
        for tissue in ("bone", "csf", "skin")
        for suffix in ("thickness.png", "methodology.png")
    )
    assert {a["kind"] for a in found["legacy_figures"]} == {"image"}


def test_both_layouts_give_the_record_and_keep_listing_the_old_figures(project):
    _old_layout(project)
    _new_layout(project)

    found = catalog.tissue_analysis(project, SID)

    assert found["record"]["tissues"][0]["tissue"] == "bone"
    assert found["figure"] is not None
    assert len(found["legacy_figures"]) == 6


def test_a_subject_never_analysed_has_nothing(project):
    found = catalog.tissue_analysis(project, SID)

    assert found == {
        "path": str(_root(project)),
        "record": None,
        "figure": None,
        "thickness_map": None,
        "table": None,
        "legacy_figures": [],
    }


def test_an_unknown_subject_is_none(project):
    assert catalog.tissue_analysis(project, "nobody") is None


@pytest.mark.parametrize("content", [b"{not json", b"[1, 2]", b""])
def test_a_record_that_is_not_a_json_object_reads_as_none(project, content):
    _new_layout(project)
    (_root(project) / "tissue_analysis.json").write_bytes(content)

    found = catalog.tissue_analysis(project, SID)

    assert found["record"] is None
    assert found["figure"] is not None


def test_a_link_out_of_the_project_is_not_followed(project, tmp_path):
    outside = tmp_path / "outside.json"
    outside.write_bytes(TISSUE_RECORD.read_bytes())
    root = _root(project)
    root.mkdir(parents=True)
    (root / "tissue_analysis.json").symlink_to(outside)

    assert catalog.tissue_analysis(project, SID)["record"] is None


# ── the route ────────────────────────────────────────────────────────────────────────────

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from tit.server.app import create_app  # noqa: E402
from tit.server.settings import ServerSettings  # noqa: E402

TOKEN = "test-token"


@pytest.fixture()
def client(project) -> TestClient:
    app = create_app(ServerSettings(project_dir=project.project_dir, token=TOKEN))
    return TestClient(
        app,
        base_url="http://127.0.0.1:8765",
        headers={"Authorization": f"Bearer {TOKEN}"},
    )


def test_route_answers_the_reader(client, project):
    _new_layout(project)

    response = client.get(f"/api/catalog/tissue-analysis?subject={SID}")

    assert response.status_code == 200
    body = response.json()
    assert body["record"]["voxel_size_mm"] == [1.0, 1.0, 1.0]
    assert [t["tissue"] for t in body["record"]["tissues"]] == ["bone", "csf", "skin"]


def test_route_is_404_for_an_unknown_subject(client):
    response = client.get("/api/catalog/tissue-analysis?subject=nobody")

    assert response.status_code == 404
    assert "nobody" in response.text


@pytest.mark.parametrize(
    "broken",
    [
        {"format_version": 1},  # not a record
        "drop-thickness",  # a tissue without its thickness_mm key
    ],
)
def test_route_reads_a_record_of_another_shape_as_none(client, project, broken):
    _new_layout(project)
    path = _root(project) / "tissue_analysis.json"
    if broken == "drop-thickness":
        broken = json.loads(path.read_text(encoding="utf-8"))
        del broken["tissues"][0]["thickness_mm"]
    path.write_text(json.dumps(broken), encoding="utf-8")

    response = client.get(f"/api/catalog/tissue-analysis?subject={SID}")

    assert response.status_code == 200
    body = response.json()
    assert body["record"] is None
    assert body["figure"] is not None and body["thickness_map"] is not None


def test_route_passes_keys_a_later_record_adds(client, project):
    _new_layout(project)
    path = _root(project) / "tissue_analysis.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    record["notes"] = "added later"
    record["tissues"][0]["extra"] = 1
    path.write_text(json.dumps(record), encoding="utf-8")

    body = client.get(f"/api/catalog/tissue-analysis?subject={SID}").json()

    assert body["record"]["notes"] == "added later"
    assert body["record"]["tissues"][0]["extra"] == 1
