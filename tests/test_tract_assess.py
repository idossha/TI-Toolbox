"""A tract assess measures what it was asked for (2026-12-27).

What this pins
    1. A network's run looks up only its own streamlines' points, writes only that network's files
       and ``summary.json``, and leaves another run's whole-tractogram files byte for byte.
    2. What it writes for the network equals what a whole-tractogram run writes for it.
    3. A run with no selection, or one of kind ``all``, still writes every whole-tractogram file.
    4. An empty selection is refused, whatever it is asked with.
    5. ``summary.json`` never gives a network's run the whole tractogram's counts, and keeps those
       a whole run recorded.

Where the numbers come from
    Straight and bent streamlines authored below in two fields that vary with position. ``ti_along``
    of the straight one is worked out by hand from the TI definition for one direction,
    2 min(|E1.t|, |E2.t|). SimNIBS's point search and DIPY's TRX writer are stand-ins here: they are
    real in ``tests/numerical/test_tract_fields.py`` and ``test_tract_viz_real.py``.

Run: .venv/bin/python -m pytest tests/test_tract_assess.py -q
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np
import pytest

from tit.paths import get_path_manager
from tit.tract import fields
from tit.tract.config import AssessConfig, Selection

NAMES = ["lh.a", "lh.b", "rh.c"]
#: End labels of the streamlines below: a-b twice, a-c three times (one reversed), one unassigned.
LABELS = np.array([[0, 2], [0, 1], [2, 0], [1, 0], [0, -1], [0, 2]])
PAIRS = np.array([[0, 2], [0, 1]])  # most streamlines first
EDGE_ID = np.array([0, 1, 0, 1, -1, 0])
A_B = Selection(name="ab", kind="edges", pairs=[["lh.b", "lh.a"]])
A_C = Selection(name="ac", kind="edges", pairs=[["lh.a", "rh.c"]])
WHOLE_FILES = {
    "edges.json",
    "connectome_count.npz",
    "connectome_ti_along_mean.npz",
    "connectome_ti_along_max.npz",
    "profiles.npz",
    "streamline_metrics.npz",
}
WHOLE_FACTS = {"n_streamlines", "n_points", "seconds", "top_edges", "step_mm"}


def _streamlines() -> list[np.ndarray]:
    bend = np.linspace(0, 1, 9)[:, None]
    lines = [bend * [20.0, 3.0 * i, 0] + [0, i, bend[4, 0] * i] for i in range(6)]
    for i in (0, 2, 3, 5):
        lines[i][4] += [0, 2.0, 1.0]  # not straight
    lines[1] = bend * [10.0, 0, 0]  # straight along x, from the origin
    return lines


def _field(points: np.ndarray) -> list[np.ndarray]:
    x = points[:, 0]
    one = np.stack([0.2 + 0.01 * x, 0.1 * np.ones_like(x), 0 * x], axis=1)
    two = np.stack([0.5 - 0.02 * x, 0 * x, 0.1 + 0.01 * x], axis=1)
    return [one, two]


@pytest.fixture
def looked_up(tmp_path: Path, monkeypatch) -> list[int]:
    """run_assess on the authored streamlines; how many points each run looked up."""
    pm = get_path_manager(str(tmp_path))
    Path(pm.simulation("S1", "M1")).mkdir(parents=True)
    asked: list[int] = []

    def sample(paths, points, cache=None):
        asked.append(len(points))
        return _field(points), np.zeros(len(points), dtype=bool)

    def save(path, streamlines, ref, data_per_vertex=None, data_per_streamline=None):
        with open(path, "wb") as stream:
            np.savez(
                stream,
                points=np.concatenate(streamlines),
                **data_per_vertex,
                **data_per_streamline,
            )

    network = {
        "labels": LABELS,
        "edge_id": EDGE_ID,
        "pairs": PAIRS,
        "names": np.array(NAMES),
        "counts": np.array([3, 2]),
    }
    monkeypatch.setattr(fields, "load_streamlines", lambda path: _streamlines())
    monkeypatch.setattr(fields, "load_network", lambda sid: dict(network))
    monkeypatch.setattr(
        fields, "carrier_meshes", lambda *a: [Path("one.msh"), Path("two.msh")]
    )
    monkeypatch.setattr(fields, "sample_carriers", sample)
    monkeypatch.setattr(fields, "save_tractogram", save)
    monkeypatch.setattr(fields.visuals, "write_all", lambda *a: None)
    return asked


def _run(*selections: Selection) -> dict:
    cfg = AssessConfig(simulations=["M1"], selections=list(selections))
    return fields.run_assess("S1", cfg)[0]


def _folder() -> Path:
    return Path(get_path_manager().sim_tract("S1", "M1"))


def _files() -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in _folder().iterdir()}


def _arrays(name: str) -> dict[str, np.ndarray]:
    with np.load(_folder() / name) as data:
        return {k: data[k] for k in data.files}


def test_a_network_run_looks_up_and_writes_that_network_alone(
    looked_up: list[int],
) -> None:
    summary = _run(A_B)
    assert set(_files()) == {"ab.trx", "ab.csv", "summary.json"}
    trx = _arrays("ab.trx")
    assert looked_up == [len(trx["points"])]
    assert len(trx["edge_id"]) == 2
    record = summary["bundles"]["ab"]
    assert record["n_points"] == len(trx["points"])
    assert record["edges"] == {"1": ["lh.a", "lh.b"]}
    assert not WHOLE_FACTS & set(summary)

    # The straight one: t = x, so ti_along = 2 min(0.2 + 0.01 x, 0.5 - 0.02 x), and x < 10
    # keeps the first the smaller. Its arc-length mean is the value at the middle, x = 5.
    straight = trx["length_mm"].argmin()
    assert trx["length_mm"][straight] == pytest.approx(10)
    assert trx["ti_along_mean"][straight] == pytest.approx(2 * (0.2 + 0.01 * 5))


def test_a_network_measures_the_same_alone_as_with_the_whole_tractogram(
    looked_up: list[int],
) -> None:
    _run(A_B)
    alone = _arrays("ab.trx"), _files()["ab.csv"]
    _run(A_B, Selection())
    together = _arrays("ab.trx"), _files()["ab.csv"]
    assert looked_up[0] < looked_up[1]
    assert alone[0].keys() == together[0].keys()
    for key, values in alone[0].items():
        np.testing.assert_array_equal(values, together[0][key], err_msg=key)
    assert alone[1] == together[1]


def test_two_networks_of_one_run_each_get_their_own_streamlines(looked_up) -> None:
    summary = _run(A_B, A_C)
    assert WHOLE_FILES.isdisjoint(_files())
    assert [summary["bundles"][n]["n_selected"] for n in ("ab", "ac")] == [2, 3]
    with (_folder() / "ac.csv").open(newline="") as stream:
        whole, row = csv.DictReader(stream)
    assert (row["region_a"], row["region_b"], row["n_streamlines"]) == (
        "lh.a",
        "rh.c",
        "3",
    )
    assert set(_arrays("ac.trx")["edge_id"]) == {0}


@pytest.mark.parametrize("selections", [(), (Selection(),)])
def test_a_whole_run_writes_every_edge_and_a_later_network_run_touches_none_of_it(
    looked_up: list[int], selections
) -> None:
    _run(A_B)
    whole = _run(*selections)
    written = _files()
    assert WHOLE_FILES <= set(written)
    edges = json.loads(written["edges.json"])
    assert {k: v["n_streamlines"] for k, v in edges.items()} == {"0": 3, "1": 2}
    assert len(_arrays("streamline_metrics.npz")["tractogram_index"]) == 6
    assert whole["n_streamlines"] == 6
    assert "ab" in whole["bundles"]  # its .trx is still there

    after = _run(A_C)
    now = _files()
    assert {k: now[k] for k in written if k != "summary.json"} == {
        k: v for k, v in written.items() if k != "summary.json"
    }
    assert {k: after[k] for k in WHOLE_FACTS} == {k: whole[k] for k in WHOLE_FACTS}
    assert {"ab", "ac"} <= set(after["bundles"])
    assert after["bundles"]["ac"]["n_points"] == looked_up[-1] < whole["n_points"]


@pytest.mark.parametrize("beside", [(), (A_B,), (Selection(),)])
def test_a_network_nobody_belongs_to_is_refused_before_any_lookup(
    looked_up: list[int], beside
) -> None:
    nobody = Selection(name="bc", kind="edges", pairs=[["lh.b", "rh.c"]])
    with pytest.raises(ValueError, match="no streamline of sub-S1 belongs to bc$"):
        _run(*beside, nobody)
    assert looked_up == []
    assert not _folder().exists()


def test_overlapping_selections_measure_a_shared_streamline_once(looked_up) -> None:
    every_a = Selection(name="a", kind="from", regions=["lh.a"])
    summary = _run(A_B, every_a)
    # All six start in lh.a, and the two of a-b are among them.
    assert [summary["bundles"][n]["n_selected"] for n in ("ab", "a")] == [2, 6]
    assert looked_up == [summary["bundles"]["a"]["n_points"]]
    assert WHOLE_FILES.isdisjoint(_files())
    together = _arrays("ab.trx")
    _run(A_B)
    for key, values in _arrays("ab.trx").items():
        np.testing.assert_array_equal(values, together[key], err_msg=key)


def test_a_selection_through_a_mask_measures_what_crosses_it(
    looked_up: list[int], monkeypatch
) -> None:
    # A NIfTI needs the real nibabel (tests/numerical/test_tract_fields.py). This mask is y > 15 mm,
    # which only the last two streamlines reach; the first of them has an end in no region.
    monkeypatch.setattr(
        "tit.tract.network.points_in_mask",
        lambda points, path, label: points[:, 1] > 15,
    )
    summary = _run(Selection(name="t", kind="through", mask_path="mask.nii.gz"))
    trx = _arrays("t.trx")
    assert trx["edge_id"].tolist() == [-1, 0]
    assert looked_up == [len(trx["points"])]
    assert summary["bundles"]["t"]["edges"] == {"0": ["lh.a", "rh.c"]}
    assert set(_files()) == {"t.trx", "summary.json"}


def test_a_network_run_keeps_what_v320_recorded(looked_up: list[int]) -> None:
    """v3.2.0 wrote the settings once, at the top level, and no ``edges`` in a record."""
    folder = _folder()
    folder.mkdir()
    (folder / "old.trx").write_bytes(b"trx")
    kept = {"n_streamlines": 6, "n_points": 9, "seconds": {"total": 1.0}}
    kept |= {"top_edges": [{"edge_id": 0}], "step_mm": 0.25}
    old = {"selection": "edges", "pairs": [["lh.a", "rh.c"]], "n_selected": 3}
    gone = {**old, "n_selected": 1}
    record = {**kept, "bundles": {"old": old, "gone": gone}}
    (folder / "summary.json").write_text(json.dumps(record))

    after = _run(A_B)
    assert {k: after[k] for k in WHOLE_FACTS} == kept
    assert set(after["bundles"]) == {"old", "ab"}  # gone.trx is not there
    assert after["bundles"]["old"] == old
    assert after["bundles"]["ab"]["step_mm"] == 0.5  # its own, not the folder's


def test_a_loaded_file_is_measured_whole_in_a_folder_of_its_own(
    looked_up: list[int], monkeypatch
) -> None:
    network = {"labels": LABELS, "edge_id": EDGE_ID, "pairs": PAIRS}
    network |= {"names": np.array(NAMES), "counts": np.array([3, 2])}
    monkeypatch.setattr(
        "tit.tract.own.load_own", lambda pm, sid, name: (_streamlines(), dict(network))
    )
    cfg = AssessConfig(simulations=["M1"], selections=[A_B], own_network="mine")
    (summary,) = fields.run_assess("S1", cfg)
    assert [p.name for p in _folder().iterdir()] == ["own_mine"]
    written = {p.name for p in (_folder() / "own_mine").iterdir()}
    assert written == WHOLE_FILES | {"own_mine.trx", "summary.json"}
    assert summary["n_streamlines"] == summary["bundles"]["own_mine"]["n_selected"] == 6


def test_two_simulations_of_one_job_share_the_lookup_and_not_the_values(
    looked_up: list[int], monkeypatch
) -> None:
    pm = get_path_manager()
    Path(pm.simulation("S1", "M2")).mkdir()
    caches = []

    def sample(paths, points, cache):
        caches.append(cache)
        scale = 1.0 if len(caches) == 1 else 3.0
        return [scale * e for e in _field(points)], np.zeros(len(points), dtype=bool)

    monkeypatch.setattr(fields, "sample_carriers", sample)
    cfg = AssessConfig(simulations=["M1", "M2"], selections=[A_B])
    first, second = fields.run_assess("S1", cfg)
    assert caches[0] is not None and caches[0] is caches[1]
    assert [first["simulation"], second["simulation"]] == ["M1", "M2"]
    with np.load(Path(pm.sim_tract("S1", "M2")) / "ab.trx") as data:
        np.testing.assert_allclose(data["ti_max"], 3 * _arrays("ab.trx")["ti_max"])
