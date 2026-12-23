"""A region's exported surface is the region's own vertices, each with the field's own value.

SimNIBS keeps four node columns for every element and pads a triangle's fourth with -1. The mesh
here is a strip of 14 triangles; the expected vertices are the corners of the triangles with at
least two nodes in the region, read off the list below.
"""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from tit.blender import region_exporter
from tit.blender.utils import extract_roi_region_no_zeros

pytestmark = pytest.mark.unit

N = 16
STRIP = [[i, i + 1, i + 2] for i in range(1, N - 1)]  # 1-based, as in a .msh
FIELD = np.arange(1, N + 1) / 10


def strip_mesh() -> SimpleNamespace:
    nodes = np.array([[*tri, -1] for tri in STRIP])
    coords = np.array([[i, i % 2, 0.0] for i in range(N)])
    return SimpleNamespace(
        elm=SimpleNamespace(elm_type=np.full(len(STRIP), 2), node_number_list=nodes),
        nodes=SimpleNamespace(node_coord=coords),
        field={"TI_max": SimpleNamespace(value=FIELD)},
    )


def test_every_vertex_is_a_corner_and_keeps_the_field() -> None:
    roi = np.where(np.arange(N) < 12, FIELD, 0.0)  # nodes 0..11
    vertices, faces, values = extract_roi_region_no_zeros(strip_mesh(), roi, FIELD)
    # The last kept triangle is (10, 11, 12): node 12 lies one step outside the region.
    assert vertices[:, 0].tolist() == list(range(13))
    assert sorted(set(faces.ravel().tolist())) == list(range(13))
    np.testing.assert_array_equal(values, FIELD[:13])


def test_the_region_ply_carries_the_field_on_its_border(monkeypatch, tmp_path) -> None:
    roi_mesh = strip_mesh()
    mask = np.arange(N) < 12
    roi_mesh.field["TI_max"] = SimpleNamespace(value=np.where(mask, FIELD, 0.0))
    temp = tmp_path / "roi.msh"
    temp.write_text("")
    monkeypatch.setattr(region_exporter, "create_roi_mesh", lambda *a: str(temp))
    monkeypatch.setattr(region_exporter, "read_msh", lambda path: roi_mesh)
    written = {}
    monkeypatch.setattr(
        region_exporter,
        "write_ply_with_scalars",
        lambda path, vertices, faces, scalars, **kw: written.update(scalars=scalars),
    )
    ok = region_exporter._export_region_ply(
        strip_mesh(), {"lh.a": mask}, "lh.a", "TI_max", str(tmp_path), str(tmp_path),
        False, "viridis", None, False, None,
    )  # fmt: skip
    assert ok
    np.testing.assert_array_equal(written["scalars"], FIELD[:13])


def test_the_whole_cortex_stl_has_no_node_from_the_padding(
    monkeypatch, tmp_path
) -> None:
    mesh = strip_mesh()
    mesh.elm.node_number_list = mesh.elm.node_number_list[:5]
    mesh.elm.elm_type = mesh.elm.elm_type[:5]
    written = {}
    monkeypatch.setattr(
        region_exporter,
        "write_binary_stl",
        lambda path, vertices, faces, **kw: written.update(v=vertices, f=faces),
    )
    region_exporter._export_whole_gm_stl(mesh, str(tmp_path))
    assert written["f"].shape == (5, 3)
    assert written["v"][:, 0].tolist() == list(range(7))
