"""A tract assess measures what it was asked for (2026-12-27).

What this pins
    1. A network's run looks up only its own streamlines' points, writes only that network's files
       and ``summary.json``, and leaves another run's whole-tractogram files byte for byte.
    2. What it writes for the network equals what a whole-tractogram run writes for it.
    3. A run with no selection, or one of kind ``all``, still writes every whole-tractogram file.
    4. An empty selection is refused, whatever it is asked with.
    5. A run killed part way leaves files that say so: whole ones, and no date or record that
       vouches for another run's.
    6. A copy that keeps no file dates stays complete and current. An older version's record is
       believed for the file whose values it gives, and goes by dates for its inputs until the first
       new run writes down what they say. No file is ever dropped, or replaced without asking.
    7. ``summary.json`` never gives a network's run the whole tractogram's counts, and keeps those
       a whole run recorded.

Where the numbers come from
    Straight and bent streamlines authored below in two fields that vary with position. ``ti_along``
    of the straight one is worked out by hand from the TI definition for one direction,
    2 min(|E1.t|, |E2.t|). SimNIBS's point search and DIPY's TRX writer are stand-ins here: they are
    real in ``tests/numerical/test_tract_fields.py`` and ``test_tract_viz_real.py``. The folders of
    older versions have the keys and files of those writers (``git show v3.2.0:tit/tract/fields.py``
    and ``71a3573c``); the states they are read in are what those versions' readers said of them.

Run: .venv/bin/python -m pytest tests/test_tract_assess.py -q
"""

from __future__ import annotations

import csv
import json
import lzma
import os
import shutil
import zipfile
import zlib
from pathlib import Path

import numpy as np
import pytest

from tit.paths import get_path_manager, is_junk
from tit import catalog
from tit.blender.tract_data import bundle_edges, load_trx, read_dps
from tit.server.routes import plan
from tit.tract import fields, group, io, own
from tit.tract.config import AssessConfig, NetworkDefinition, Selection, TractConfig
from tit.tract.group import (
    bundle_problem,
    edges_json_explains,
    is_current,
    needs_replacing,
    record_of,
    whole_tractogram_problem,
)
from tests.tract_files import older_record, synthetic, write_measured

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


def _long_ago(folder: Path) -> None:
    for path in folder.iterdir():
        os.utime(path, (1_000, 1_000))


def _write_simulation(pm, name: str) -> None:
    mesh = Path(pm.simulation("S1", name), "high_Frequency", "mesh")
    mesh.mkdir(parents=True)
    for k in (1, 2):
        (mesh / f"S1_TDCS_{k}_scalar.msh").write_bytes(b"field %d" % k)
    _long_ago(mesh)


@pytest.fixture
def looked_up(tmp_path: Path, monkeypatch) -> list[int]:
    """run_assess on the authored streamlines; how many points each run looked up."""
    (tmp_path / "project").mkdir()
    pm = get_path_manager(str(tmp_path / "project"))
    _write_simulation(pm, "M1")
    tracts = Path(pm.tractography("S1"))
    tracts.mkdir(parents=True)
    (tracts / "tractogram.trx").write_bytes(b"tractogram")
    (tracts / "network.npz").write_bytes(b"network")
    _long_ago(tracts)
    asked: list[int] = []

    def sample(paths, points, cache=None):
        asked.append(len(points))
        return _field(points), np.zeros(len(points), dtype=bool)

    def save(path, streamlines, ref, data_per_vertex=None, data_per_streamline=None):
        points = np.concatenate(streamlines)
        offsets = np.r_[0, np.cumsum([len(s) for s in streamlines])]
        write = synthetic().write_trx
        write(path, points, offsets, data_per_vertex, data_per_streamline)

    network = {
        "labels": LABELS,
        "edge_id": EDGE_ID,
        "pairs": PAIRS,
        "names": np.array(NAMES),
        "counts": np.array([3, 2]),
    }
    monkeypatch.setattr(fields, "load_streamlines", lambda path: _streamlines())
    monkeypatch.setattr(fields, "load_network", lambda path: dict(network))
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
    if name.endswith(".trx"):
        tracts = load_trx(str(_folder() / name))
        return {"points": tracts.points, **tracts.dpv, **tracts.dps}
    with np.load(_folder() / name) as data:
        return {k: data[k] for k in data.files}


def test_a_network_of_another_tractogram_is_refused(looked_up, monkeypatch):
    """Tracking alone was run again, so the labels are not of these streamlines."""
    from tit.tract import target

    longer = [*_streamlines(), _streamlines()[0]]
    monkeypatch.setattr(fields, "load_streamlines", lambda path: longer)
    pm = get_path_manager()
    for use in (lambda: _run(A_B), lambda: target._bundle(pm, "S1", A_B)):
        with pytest.raises(ValueError, match="network.npz does not match"):
            use()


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
    index = _arrays("streamline_metrics.npz")["tractogram_index"]
    assert index.tolist() == [0, 1, 2, 3, 4, 5]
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
    inputs = {p.name for p in _inputs()}
    assert set(after["bundles"]["old"].pop("input_fingerprints")) == inputs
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
    assert summary["bundles"]["own_mine"]["edges"] == {
        "0": ["lh.a", "rh.c"],
        "1": ["lh.a", "lh.b"],
    }
    assert summary["n_streamlines"] == summary["bundles"]["own_mine"]["n_selected"] == 6


def test_two_simulations_of_one_job_share_the_lookup_and_not_the_values(
    looked_up: list[int], monkeypatch
) -> None:
    pm = get_path_manager()
    _write_simulation(pm, "M2")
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
    other = load_trx(str(Path(pm.sim_tract("S1", "M2")) / "ab.trx"))
    np.testing.assert_allclose(other.dpv["ti_max"], 3 * _arrays("ab.trx")["ti_max"])


def test_a_record_states_the_settings_asked_for_and_the_points_outside_the_brain(
    looked_up: list[int], monkeypatch
) -> None:
    monkeypatch.setattr(
        fields,
        "sample_carriers",
        lambda paths, points, cache: (_field(points), points[:, 0] > 8),
    )
    cfg = AssessConfig(
        simulations=["M1"], selections=[A_B, A_C], step_mm=1.0, thresholds=[0.2, 0.45]
    )
    (summary,) = fields.run_assess("S1", cfg)
    for name in ("ab", "ac"):
        record = summary["bundles"][name]
        assert (record["step_mm"], record["af_scale_mm"]) == (1.0, 2.0)
        assert record["thresholds_v_per_m"] == [0.2, 0.45]
        outside = _arrays(f"{name}.trx")["points"][:, 0] > 8
        assert 0 < outside.sum() < len(outside)
        assert record["points_outside_brain_mesh"] == outside.sum()
    # The straight streamline is 10 mm from the origin: 11 points a millimetre apart, 2 past 8.
    straight = _arrays("ab.trx")["points"][:, 1] == 0
    assert straight.sum() == 11


def test_a_real_run_beside_synthetic_tracts_is_not_called_synthetic(looked_up) -> None:
    folder = _folder()
    folder.mkdir()
    (folder / "summary.json").write_text('{"synthetic": true, "seed": 0, "step_mm": 2}')
    after = _run(A_B)
    assert "synthetic" not in after and "seed" not in after
    assert after["step_mm"] == 2


def test_edges_json_is_written_last_and_goes_before_the_files_it_vouches_for(
    looked_up: list[int], monkeypatch
) -> None:
    replaced, seen = [], []
    real_replace, real_save = os.replace, np.savez_compressed

    def replace(source, target):
        replaced.append(Path(target).name)
        real_replace(source, target)

    def save(path, **arrays):
        seen.append((_folder() / "edges.json").exists())
        real_save(path, **arrays)

    monkeypatch.setattr("tit.tract.io.os.replace", replace)
    _run(A_B, Selection())
    assert replaced == ["ab.csv", "summary.json", "edges.json"]
    monkeypatch.setattr(fields.np, "savez_compressed", save)
    _run()
    assert seen and not any(seen)
    assert not list(_folder().glob("*.tmp"))


def _killed_at(monkeypatch, name: str, *selections: Selection) -> None:
    """The run of *selections*, killed as it renames *name* into place."""

    class Killed(BaseException):
        pass

    real = os.replace

    def replace(source, target):
        if Path(target).name == name:
            raise Killed
        real(source, target)

    with monkeypatch.context() as patch:
        patch.setattr("tit.tract.io.os.replace", replace)
        with pytest.raises(Killed):
            _run(*selections)


@pytest.mark.parametrize("killed_at", ["ab.csv", "summary.json", "edges.json"])
def test_a_killed_run_leaves_whole_files_and_no_edges_json(
    looked_up: list[int], monkeypatch, killed_at: str
) -> None:
    _run(A_B, Selection())
    before = _files()
    _killed_at(monkeypatch, killed_at, A_B, Selection())
    now = _files()
    if killed_at != "edges.json":  # which goes before the files it vouches for
        assert now[killed_at] == before[killed_at]
    for name in ("summary.json", "ab.csv"):
        assert now[name]  # one run's or the other's, whole
    json.loads(now["summary.json"])
    # Killed before the whole tractogram's files were touched, the last ones still stand.
    assert ("edges.json" in now) == (killed_at == "ab.csv")
    # What it did not rename is not shown as an output.
    left = now.keys() - before.keys()
    assert left and all(is_junk(name) for name in left)
    _run(A_B, Selection())
    assert _files().keys() == before.keys()


@pytest.mark.parametrize("broken", ["", '{"bundles": {"ab": {"pai'])
def test_a_cut_off_summary_does_not_stop_the_next_run(
    looked_up: list[int], broken: str
) -> None:
    _run(A_C)
    (_folder() / "summary.json").write_text(broken)
    # What a-c is was in the part cut off: its file is kept, and replacing it is asked about.
    assert set(_run(A_B)["bundles"]) == {"ab"}
    _unusable("ac", "interrupted")


def _problem(name: str) -> str:
    return bundle_problem(get_path_manager(), "S1", "M1", name)


def _rebuilt(monkeypatch) -> None:
    """The next run reads other fields along the same streamlines."""

    def sample(paths, points, cache=None):
        return [2 * e for e in _field(points)], np.zeros(len(points), dtype=bool)

    monkeypatch.setattr(fields, "sample_carriers", sample)


def _age(seconds: int, *names: str) -> None:
    """The files *names* (all without any) as if written *seconds* earlier."""
    for path in _folder().iterdir():
        if not names or path.name in names:
            when = path.stat().st_mtime - seconds
            os.utime(path, (when, when))


def test_a_bundle_replaced_by_a_killed_run_is_refused_until_it_is_measured_again(
    looked_up: list[int], monkeypatch
) -> None:
    """The network was rebuilt, and the run that measured a-b again died after its .trx."""
    _run(A_B, A_C)
    _age(60)
    assert (_problem("ab"), _problem("ac")) == ("", "")
    _rebuilt(monkeypatch)
    _killed_at(monkeypatch, "summary.json", A_B)
    trx = _folder() / "ab.trx"
    assert bundle_edges(str(trx)) == {}
    assert _problem("ab") == "its measurement was interrupted"
    # Another network's run makes summary.json the newest file again.
    _run(A_C)
    assert bundle_edges(str(trx)) == {}
    assert _problem("ab") == "its measurement was interrupted"
    assert _problem("ac") == ""
    _run(A_B)
    assert (_problem("ab"), _problem("ac")) == ("", "")


THAL = Selection(name="thal", kind="edges", pairs=[["lh.a", "lh.b"]])  # after "summary"


def _inputs() -> list[Path]:
    pm = get_path_manager()
    tracts = Path(pm.tractography("S1"))
    mesh = Path(pm.simulation("S1", "M1"), "high_Frequency", "mesh")
    return [tracts / "tractogram.trx", tracts / "network.npz", *sorted(mesh.iterdir())]


def _dates_reset(files: list[Path]) -> None:
    for path in files:
        os.utime(path, (5_000, 5_000))


def _dates_as_copied(files: list[Path]) -> None:
    """``cp -r``: one file after another, a simulation before the tractography."""
    for when, path in enumerate(files, start=5_000):
        os.utime(path, (when, when))


def _dates_reversed(files: list[Path]) -> None:
    """The oldest is now the newest: every input after what was measured from it."""
    for when, path in enumerate(sorted(files, key=lambda p: -p.stat().st_mtime_ns)):
        os.utime(path, (5_000 + when, 5_000 + when))


def _state() -> dict:
    """What each reader of the rule says of simulation M1."""
    pm = get_path_manager()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(catalog, "_simulation_names", lambda pm, sid: ["M1"])
        patch.setattr(catalog, "subject_ids", lambda pm: ["S1"])
        listed = catalog.simulation_networks(pm, "S1", "M1")
    results = [e["roi"] for e in catalog._network_analyses(pm, "S1", "M1")]
    return {
        "networks": listed["networks"],
        "current": [a["name"] for a in listed["assessed"] if a["current"]],
        "results": results,
        "ranked": listed["has_edges"] and not whole_tractogram_problem(pm, "S1", "M1"),
        "drawn": [n for n in listed["networks"] if not _problem(n)],
        "labelled": [
            p.stem for p in sorted(_folder().glob("*.trx")) if bundle_edges(str(p))
        ],
        "reused": [s.name for s in (A_B, THAL) if is_current("S1", "M1", s)],
        "asked": [p.stem for p in sorted(_folder().glob("*.trx")) if _asked(p.stem)],
    }


def _asked(name: str) -> bool:
    """The Plan of measuring *name* says that it replaces something."""
    by_name = {s.name: s for s in (A_B, A_C, THAL)}
    assess = AssessConfig(
        simulations=["M1"], selections=[by_name.get(name, Selection())]
    )
    config = TractConfig(subject_id="S1", stages=["assess"], assess=assess)
    (job,), _ = plan._plan_tract("tract", get_path_manager(), config)
    return job.will_overwrite


COMPLETE = {
    "networks": ["ab", "all", "thal"],
    "current": ["ab", "thal"],
    "results": ["ab", "thal"],
    "ranked": True,
    "drawn": ["ab", "all", "thal"],
    "labelled": ["ab", "all", "thal"],
    "reused": ["ab", "thal"],
    "asked": ["ab", "all", "thal"],
}


def _copied(tmp_path: Path, redate) -> None:
    """The project copied elsewhere by a tool that keeps no dates, and opened there."""
    source, copy = tmp_path / "project", tmp_path / "copy"
    shutil.copytree(source, copy)
    files = sorted(p for p in copy.rglob("*") if p.is_file())
    # Simulations/ is before tractography/, and summary.json before thal.trx.
    names = [p.name for p in files]
    assert (
        names.index("summary.json")
        < names.index("thal.trx")
        < names.index("network.npz")
    )
    redate(files)
    get_path_manager(str(copy))


@pytest.mark.parametrize("redate", [_dates_reset, _dates_as_copied, _dates_reversed])
def test_a_copy_that_keeps_no_dates_is_as_complete_as_the_original(
    looked_up: list[int], tmp_path: Path, redate
) -> None:
    _run(A_B, THAL, Selection())
    assert _state() == COMPLETE
    _copied(tmp_path, redate)
    assert _state() == COMPLETE


#: What holds of a complete measurement whose inputs are other files now.
OUTDATED = COMPLETE | {
    "networks": ["ab", "thal"],
    "current": [],
    "ranked": False,
    "drawn": [],
    "reused": [],
}


@pytest.mark.parametrize("which", range(4))
def test_an_input_rewritten_in_the_same_size_and_dated_back_is_a_change(
    looked_up: list[int], which: int
) -> None:
    _run(A_B, THAL, Selection())
    path = _inputs()[which]
    path.write_bytes(path.read_bytes()[::-1])
    os.utime(path, (10, 10))
    assert _state() == OUTDATED


def test_a_deleted_input_leaves_a_dateless_copy_current(
    looked_up: list[int], tmp_path: Path
) -> None:
    _run(A_B, THAL, Selection())
    _copied(tmp_path, _dates_as_copied)
    tractogram, network, first, second = _inputs()
    tractogram.unlink()
    assert _state() == COMPLETE
    network.unlink()
    assert _state() == COMPLETE
    first.unlink()  # half a pair is no simulation anybody measured
    assert _state() == OUTDATED
    second.unlink()
    assert _state() == COMPLETE


def _carriers(number: int) -> None:
    """The simulation run again under its name: SimNIBS writes the same bytes for the same pair."""
    mesh = Path(get_path_manager().simulation("S1", "M1"), "high_Frequency", "mesh")
    for path in mesh.iterdir():
        path.unlink()
    for k in range(1, number + 1):
        (mesh / f"S1_TDCS_{k}_scalar.msh").write_bytes(b"field %d" % k)
    _long_ago(mesh)


@pytest.mark.parametrize("before, after", [(4, 2), (2, 4), (4, 3), (4, 0)])
def test_a_simulation_with_other_carriers_is_a_change(
    looked_up: list[int], before: int, after: int
) -> None:
    _carriers(before)
    _run(A_B, THAL, Selection())
    assert _state() == COMPLETE
    _carriers(after)
    assert _state() == (OUTDATED if after else COMPLETE)


def test_an_input_the_record_does_not_name_is_a_change(looked_up: list[int]) -> None:
    _run(A_B)
    path = _folder() / "summary.json"
    held = json.loads(path.read_text())
    del held["bundles"]["ab"]["input_fingerprints"]["network.npz"]
    path.write_text(json.dumps(held))
    assert _problem("ab").endswith("changed since it was measured")


@pytest.mark.parametrize(
    "which, reader",
    [(0, "load_streamlines"), (1, "load_network"), (2, "sample_carriers")],
)
def test_an_input_replaced_while_it_was_measured_is_a_change(
    looked_up: list[int], monkeypatch, which: int, reader: str
) -> None:
    path, read = _inputs()[which], getattr(fields, reader)

    def replaced(*args, **kwargs):
        path.write_bytes(b"another file")
        os.utime(path, (10, 10))
        return read(*args, **kwargs)

    monkeypatch.setattr(fields, reader, replaced)
    _run(A_B)
    assert _problem("ab").endswith("changed since it was measured")


@pytest.mark.parametrize("redate", [_dates_reset, _dates_as_copied, _dates_reversed])
def test_a_killed_runs_file_is_still_told_apart_after_a_dateless_copy(
    looked_up: list[int], monkeypatch, tmp_path: Path, redate
) -> None:
    """It is listed and never used, and measuring the network again asks first."""
    _run(A_B, THAL, Selection())
    _rebuilt(monkeypatch)
    _killed_at(monkeypatch, "summary.json", A_B)
    _copied(tmp_path, redate)
    left = COMPLETE | {
        "current": ["thal"],
        "results": ["thal"],
        "drawn": ["all", "thal"],
        "reused": ["thal"],
    }
    for again in (lambda: None, lambda: _run(THAL)):
        again()
        assert _state() == left | {"labelled": _state()["labelled"]}
        assert needs_replacing("S1", "M1", A_B)
    before = (_folder() / "thal.trx").read_bytes()
    _run(A_B)
    assert _state() == COMPLETE
    assert (_folder() / "thal.trx").read_bytes() == before


def _unusable(name: str, says: str) -> None:
    """*name* is there and listed, nothing uses it, and replacing it is asked about."""
    state = _state()
    assert name in state["networks"] and name in state["asked"]
    for use in ("current", "results", "drawn", "reused"):
        assert name not in state[use], use
    assert says in _problem(name)


def test_whatever_a_killed_run_left_is_listed_and_asked_about(
    looked_up: list[int], monkeypatch
) -> None:
    """Without a record, whichever file of the folder is there beside it."""
    _killed_at(monkeypatch, "summary.json", A_B)
    _unusable("ab", "interrupted")
    _run()
    _unusable("ab", "interrupted")
    (_folder() / "summary.json").write_text('{"bundles": {"thal": {}}}')
    _unusable("ab", "interrupted")
    (_folder() / "ab.trx").unlink()  # its table alone is there
    assert _asked("ab") and needs_replacing("S1", "M1", A_B)
    (_folder() / "ab.csv").unlink()
    assert not (_asked("ab") or needs_replacing("S1", "M1", A_B))


def test_an_older_summary_json_that_comes_back_hides_no_network(
    looked_up: list[int], monkeypatch
) -> None:
    """A sync or a restored backup: two complete networks, and a record of neither."""
    _run(A_B)
    before = (_folder() / "summary.json").read_bytes()
    _rebuilt(monkeypatch)
    _run(A_B, THAL)
    (_folder() / "summary.json").write_bytes(before)
    _unusable("ab", "interrupted")
    _unusable("thal", "interrupted")


#: What v3.2.0 (tag v3.2.0, tit/tract/fields.py) wrote of a network, and at the top level.
V320_RECORD = (
    "selection regions pairs n_selected n_streamlines length_mm ti_along_mean ti_along_max "
    "ti_max_mean ti_avg_mean align_mean avg_ratio_mean align_index f_am_max f_am_mean "
    "profile_median"
).split()
V320_TOP = (
    "subject_id simulation space carriers n_pairs method step_mm af_scale_mm orientation "
    "thresholds_v_per_m n_streamlines n_points points_outside_brain_mesh seconds units "
    "min_streamlines top_edges"
).split()
#: What commit 71a3573c, the last one before fingerprints, added to a record.
LATER_RECORD = (
    "step_mm af_scale_mm thresholds_v_per_m n_points points_outside_brain_mesh edges"
)


def _written(names: list[str], record: list[str], order: list[str]) -> None:
    """The folder with *names* measured, records of the keys *record*, files dated in *order*."""
    _run(*[{"ab": A_B, "thal": THAL, "all": Selection()}[n] for n in names])
    _run()
    held = json.loads((_folder() / "summary.json").read_text())
    summary = {k: held[k] for k in V320_TOP}
    summary["bundles"] = {n: {k: held["bundles"][n][k] for k in record} for n in names}
    (_folder() / "summary.json").write_text(json.dumps(summary))
    for path in _folder().iterdir():
        if path.name not in order:
            path.unlink()
    for when, name in enumerate(order, start=2_000):
        os.utime(_folder() / name, (when, when))


WHOLE_ARRAYS = sorted(WHOLE_FILES - {"edges.json"})


def _by_v320() -> dict:
    """a-b measured, then thal: every run wrote the whole tractogram's files, and no table."""
    order = ["ab.trx", "thal.trx", "edges.json", *WHOLE_ARRAYS, "summary.json"]
    _written(["ab", "thal"], V320_RECORD, order)
    both = ["ab", "thal"]
    return COMPLETE | {
        "networks": both,
        "drawn": both,
        "labelled": both,
        "reused": [],
        "asked": both,
    }


def _by_71a3573c() -> dict:
    """a-b measured, then thal, then the whole tractogram."""
    order = ["ab.trx", "ab.csv", "thal.trx", "thal.csv", "all.trx"]
    order += [*WHOLE_ARRAYS, "summary.json", "edges.json"]
    _written(["ab", "thal", "all"], V320_RECORD + LATER_RECORD.split(), order)
    return COMPLETE


OLDER = pytest.mark.parametrize("older", [_by_v320, _by_71a3573c])


def _plus(state: dict, **more: list[str]) -> dict:
    return state | {k: sorted({*state[k], *names}) for k, names in more.items()}


@OLDER
def test_an_older_versions_folder_goes_by_its_dates(
    looked_up: list[int], older
) -> None:
    whole = older()
    assert _state() == whole
    mesh = _inputs()[2]
    mesh.write_bytes(mesh.read_bytes()[::-1])
    os.utime(mesh, (10, 10))
    assert _state() == whole  # nothing but the date to go by
    os.utime(mesh, (9_000, 9_000))
    outdated = {"networks": ["ab", "thal"], "current": [], "ranked": False, "drawn": []}
    assert _state() == whole | outdated | {"reused": []}
    mesh.unlink()
    assert _state() == whole


EVERY = ["networks", "current", "results", "drawn", "labelled", "asked"]
BESIDE = dict.fromkeys(EVERY, ["ac"])  # a-c measured now, beside what is there


@OLDER
@pytest.mark.parametrize("redate", [_dates_reset, _dates_reversed, _dates_as_copied])
def test_a_new_run_beside_an_older_versions_records_that_it_is_current(
    looked_up: list[int], tmp_path: Path, older, redate
) -> None:
    """From then on a copy needs no dates, but for v3.2.0's edge ids: those are in edges.json."""
    whole = _plus(older(), **BESIDE)
    inputs = {p.name: io.fingerprint(p) for p in _inputs()}
    _run(A_C)
    assert _state() == whole
    held = json.loads((_folder() / "summary.json").read_text())
    assert [k for k, r in held["bundles"].items() if "trx_fingerprint" in r] == ["ac"]
    for record in (held, *held["bundles"].values()):
        assert record["input_fingerprints"] == inputs
    _copied(tmp_path, redate)
    if older is _by_71a3573c or redate is _dates_reset:
        assert _state() == whole
    else:
        explained = [n for n in ("ab", "thal") if edges_json_explains(_trx(n))]
        assert len(explained) < 2
        assert _state()["current"] == sorted(["ac", *explained])
    # The simulation is replaced, whatever its date.
    mesh = _inputs()[2]
    mesh.write_bytes(mesh.read_bytes()[::-1])
    os.utime(mesh, (10, 10))
    state = _state()
    assert (state["current"], state["ranked"], state["drawn"]) == ([], False, [])


@OLDER
@pytest.mark.parametrize("redate", [_dates_reset, _dates_as_copied, _dates_reversed])
def test_an_older_versions_outdated_network_stays_so_in_a_copy(
    looked_up: list[int], tmp_path: Path, older, redate
) -> None:
    """The simulation was replaced, and then a-c was measured: its run is the last to see that."""
    older()
    os.utime(_inputs()[2], (9_000, 9_000))
    _run(A_C)

    def outdated() -> None:
        state = _state()
        assert (state["current"], state["ranked"]) == (["ac"], False)
        assert (state["drawn"], state["reused"]) == (["ac"], [])
        assert state["results"] == ["ab", "ac", "thal"]

    outdated()
    _copied(tmp_path, redate)
    outdated()
    _run(A_C)
    outdated()
    for path in _inputs():  # nothing left to compare with: it was out of date before
        path.unlink()
    outdated()


@OLDER
def test_an_older_versions_folder_copied_without_dates_loses_no_network(
    looked_up: list[int], tmp_path: Path, older
) -> None:
    """Its dates say that the tractography is newer, and nothing can say otherwise."""
    whole = older()
    _copied(tmp_path, _dates_as_copied)
    kept = whole | {
        "networks": ["ab", "thal"],
        "current": [],
        "ranked": False,
        "drawn": [],
        "reused": [],
    }
    if older is _by_v320:  # thal.trx is now later than the edges.json that explains it
        kept["labelled"] = ["ab"]
    assert _state() == kept
    _run(A_C)
    beside = _plus(kept, **BESIDE)
    assert _state() == beside
    for name, selection in (("ab", A_B), ("thal", THAL)):
        _run(selection)
        measured = ["current", "drawn", "labelled", "reused"]
        beside = _plus(beside, **dict.fromkeys(measured, [name]))
        assert _state() == beside


@OLDER
def test_an_older_record_of_a_file_that_was_replaced_is_not_of_it(
    looked_up: list[int], monkeypatch, tmp_path: Path, older
) -> None:
    """The simulation was replaced, a-b's run was killed after its .trx, and another network's run
    of the older version then wrote summary.json: every date is in order."""
    older()
    _rebuilt(monkeypatch)
    before = (_folder() / "summary.json").read_bytes()
    _killed_at(monkeypatch, "ab.csv", A_B)
    (_folder() / "summary.json").write_bytes(before)
    _unusable("ab", "interrupted")
    _run(A_C)
    _unusable("ab", "interrupted")
    _copied(tmp_path, _dates_reset)
    _unusable("ab", "interrupted")


def _trx(name: str) -> Path:
    return _folder() / f"{name}.trx"


RECORD = {"edges": {"0": ["a", "b"], "4": ["a", "c"]}}


@pytest.mark.parametrize(
    "written, recorded, of_it",
    [
        ([0, 4, -1], RECORD, True),
        ([0, 4, -1], {}, True),  # v3.2.0's, without edges
        ([0, 4, 4, -1], RECORD, False),
        ([1, 4, -1], RECORD, False),  # the network's edges were numbered anew
        ([0, 4, -1], {"length_mm": {"median": 20.001}}, False),
        ([0, 4, -1], {"ti_along_mean": {"median": 0.10001}}, False),
        ([0, 4, -1], {"ti_along_max": {"median": 0.20001}}, False),
        ([0, 4, -1], {"ti_along_max": {"median": None}}, False),
        ([0, 4, -1], {"ti_along_max": {"median": 0.2 + 1e-9}}, True),
    ],
)
def test_an_older_record_is_of_the_file_whose_values_it_gives(
    tmp_path: Path, written: list[int], recorded: dict, of_it: bool
) -> None:
    trx = tmp_path / "net.trx"
    write_measured(trx, written)
    record = older_record(3, **recorded)
    (tmp_path / "summary.json").write_text(json.dumps({"bundles": {"net": record}}))
    os.utime(tmp_path / "summary.json", (10, 10))  # its date says nothing
    assert record_of(trx) == (record if of_it else None)


def test_an_older_record_needs_a_file_that_can_be_read(
    tmp_path: Path, monkeypatch
) -> None:
    trx = tmp_path / "net.trx"
    record = write_measured(trx, [0, 1])
    (tmp_path / "summary.json").write_text(json.dumps({"bundles": {"net": record}}))
    assert record_of(trx) == record
    with monkeypatch.context() as patch:  # and it is not opened again until it changes
        patch.setattr(group, "read_dps", None)
        patch.setattr(io, "open", None, raising=False)
        assert record_of(trx) == record
    whole = trx.read_bytes()
    trx.write_bytes(whole[:-40])
    assert record_of(trx) is None
    with zipfile.ZipFile(trx, "w") as archive:
        archive.writestr("dps/edge_id.int32", bytes(8))
    assert record_of(trx) is None
    trx.write_bytes(whole)
    assert record_of(trx) == record


def _damage(trx: Path, at: int, value: int) -> None:
    """One other byte in the first entry of the zip's directory."""
    held = bytearray(trx.read_bytes())
    held[held.index(b"PK\1\2") + at] = value
    trx.write_bytes(held)


@OLDER
def test_a_damaged_file_under_an_older_record_is_listed_as_one_that_cannot_be_read(
    looked_up: list[int], older
) -> None:
    older()
    _damage(_trx("ab"), 6, 255)  # NotImplementedError: zip file version 25.5
    _unusable("ab", "its file cannot be read (damaged or incomplete)")
    assert _state()["current"] == ["thal"]
    _run(A_C)
    _unusable("ab", "its file cannot be read (damaged or incomplete)")


@pytest.mark.parametrize(
    "at, value, raised",
    [
        (0, 0, zipfile.BadZipFile),
        (6, 255, NotImplementedError),
        (8, 1, RuntimeError),  # said to be encrypted
        (10, 8, zlib.error),  # said to be compressed, in each way there is
        (10, 12, OSError),
        (10, 14, lzma.LZMAError),
    ],
)
def test_whatever_the_zip_reader_raises_is_a_file_that_is_no_records(
    tmp_path: Path, at: int, value: int, raised
) -> None:
    trx = tmp_path / "net.trx"
    record = write_measured(trx, [0, 1])
    (tmp_path / "summary.json").write_text(json.dumps({"bundles": {"net": record}}))
    _damage(trx, at, value)
    with pytest.raises(raised):
        read_dps(str(trx), "edge_id")
    assert record_of(trx) is None


@pytest.mark.parametrize("broken", [None, [], ["ab"], "ab", 1])
def test_a_record_that_is_not_an_object_is_no_record(
    looked_up: list[int], broken
) -> None:
    _run(A_B, THAL, Selection())
    path = _folder() / "summary.json"
    held = json.loads(path.read_text())
    held["bundles"]["ab"] = broken
    path.write_text(json.dumps(held))
    _unusable("ab", "interrupted")
    assert _state()["current"] == ["thal"]
    assert set(_run(A_C)["bundles"]) == {"ac", "all", "thal"}
    path.write_text(json.dumps(held | {"bundles": broken}))
    assert _state()["networks"] == ["ab", "ac", "thal"]
    assert _state()["current"] == []


def test_v320s_networks_are_measured_again_once_edges_json_is_gone(
    looked_up: list[int], monkeypatch
) -> None:
    """A cancelled run of the whole tractogram took it: nothing says what their edge ids mean."""
    _by_v320()
    _killed_at(monkeypatch, "summary.json", Selection())
    state = _state()
    assert (state["current"], state["drawn"], state["labelled"]) == ([], [], [])
    assert (
        state["networks"] == state["results"] == ["ab", "thal"]
    )  # their numbers stand
    assert "recorded of its connections is gone" in _problem("ab")
    assert _asked("ab")


def test_a_summary_that_cannot_be_read_stops_the_run(looked_up: list[int]) -> None:
    """Without what it holds, every network measured before would lose its record."""
    _run(A_B)
    before = _files()
    summary = _folder() / "summary.json"
    summary.unlink()
    summary.mkdir()  # an OSError for everyone, root included
    with pytest.raises(OSError, match="summary.json cannot be read .*make it readable"):
        _run(A_C)
    assert len(looked_up) == 1  # before the work
    summary.rmdir()
    assert _files() == {k: v for k, v in before.items() if k != "summary.json"}


def test_a_folder_whose_summary_is_not_there_keeps_its_names(
    looked_up: list[int],
) -> None:
    """A copy still under way: the .trx are there, what says of them is not."""
    _run(A_B, THAL, Selection())
    (_folder() / "summary.json").unlink()
    state = _state()
    assert (state["networks"], state["current"]) == (["ab", "thal"], [])
    assert state["asked"] == ["ab", "all", "thal"]
    _run(A_C)
    state = _state()
    assert (state["networks"], state["current"]) == (["ab", "ac", "thal"], ["ac"])
    assert state["asked"] == ["ab", "ac", "all", "thal"]


def test_a_file_that_cannot_be_read_is_listed_and_not_current(
    looked_up: list[int], monkeypatch
) -> None:
    """One kept online only by a cloud folder: nobody can tell what is in it."""
    _run(A_B, THAL, Selection())

    def unreadable(path):
        if Path(path).name == "ab.trx":
            raise PermissionError(13, "Permission denied", str(path))
        return io.fingerprint(path)

    with monkeypatch.context() as patch:
        patch.setattr(group, "fingerprint", unreadable)
        patch.setitem(globals(), "bundle_edges", lambda path: {})
        now = COMPLETE | {
            "current": ["thal"],
            "results": ["thal"],
            "drawn": ["all", "thal"],
            "reused": ["thal"],
        }
        assert _state() == now | {"labelled": []}
        assert _problem("ab") == "its file cannot be read (Permission denied)"
        _run(THAL)  # which keeps its record
    assert _state() == COMPLETE


def test_the_labels_of_a_file_given_by_its_path_come_from_edges_json(
    looked_up: list[int], tmp_path: Path
) -> None:
    _run(Selection())
    mine = tmp_path / "mine"
    mine.mkdir()
    for name in ("all.trx", "edges.json"):
        shutil.copy2(_folder() / name, mine)
    assert set(bundle_edges(str(mine / "all.trx"))) == {0, 1}


@pytest.mark.parametrize(
    "which, says",
    [
        (0, "tractogram.trx not found; run the track stage first"),
        (1, "network.npz not found; run the network stage first"),
        (
            2,
            "even number .* of carrier meshes in .*, found 1; run the simulation again",
        ),
    ],
)
def test_a_missing_input_is_named_with_what_to_do(
    looked_up: list[int], which: int, says: str
) -> None:
    _inputs()[which].unlink()
    with pytest.raises(FileNotFoundError, match=says):
        _run(A_B)


def test_a_simulation_without_carrier_meshes_says_what_to_do(looked_up) -> None:
    _carriers(0)
    with pytest.raises(FileNotFoundError, match="found 0; run the simulation again"):
        _run(A_B)


def test_a_file_that_was_not_loaded_is_named_with_what_to_do(looked_up) -> None:
    cfg = AssessConfig(simulations=["M1"], own_network="mine")
    with pytest.raises(FileNotFoundError, match="mine.json not found; load the file"):
        fields.run_assess("S1", cfg)


def test_a_loaded_file_and_its_labels_must_match(looked_up, monkeypatch) -> None:
    pm = get_path_manager()
    folder = own.own_dir(pm, "S1")
    folder.mkdir()
    (folder / "mine.json").write_text('{"name": "mine", "file": "mine.trk"}')
    np.savez(folder / "mine.npz", labels=LABELS[:-1], edge_id=EDGE_ID[:-1])
    monkeypatch.setattr(own, "load_streamlines", lambda path: _streamlines())
    cfg = AssessConfig(simulations=["M1"], own_network="mine")
    with pytest.raises(ValueError, match="mine.npz does not match mine.trk"):
        fields.run_assess("S1", cfg)


def test_the_fingerprint_is_of_the_file_this_run_wrote(looked_up, monkeypatch) -> None:
    """Not of one that another program put there while the pictures were drawn."""

    def drawn(out_dir, name, *_):
        write_measured(Path(out_dir, f"{name}.trx"), [1])

    monkeypatch.setattr(fields.visuals, "write_all", drawn)
    _run(A_B)
    assert _problem("ab") == "its measurement was interrupted"


def test_a_fingerprint_tells_content_and_reads_a_file_once(
    tmp_path: Path, monkeypatch
) -> None:
    path = tmp_path / "big.npz"
    values = np.arange(1_000_000, dtype=np.float64)

    def written() -> str:
        np.savez(path, before=np.zeros(1000), e=values)
        os.utime(path, (1_000, len(seen)))  # its own date: see the cache below
        return io.fingerprint(path)

    seen = {}
    seen["first"] = written()
    size = path.stat().st_size
    # One value, wherever it is: the zip's directory at the end holds each array's checksum.
    for at in (0, 40_000, 500_001, 999_999):
        values[at] += 1
        seen[at] = written()
        assert path.stat().st_size == size
    assert len(set(seen.values())) == len(seen)
    held = bytearray(path.read_bytes())
    held[held.rindex(b"PK\1\2") + 16] ^= 1  # that checksum alone, of the last array
    path.write_bytes(held)
    assert io.fingerprint(path) not in seen.values()

    # A mesh has no checksum, but a new simulation changes all of its field, here the last half.
    mesh = tmp_path / "carrier.msh"
    head, field = b"\1" * 5_000_000, b"\2" * 5_000_000
    mesh.write_bytes(head + field)
    first = io.fingerprint(mesh)
    mesh.write_bytes(head + b"\3" * 5_000_000)
    os.utime(mesh, (10, 10))
    assert io.fingerprint(mesh) != first

    # Another file in its place, of its size and date.
    seen = io.fingerprint(mesh)
    when, other = mesh.stat().st_mtime_ns, tmp_path / "other.msh"
    other.write_bytes(head + b"\4" * 5_000_000)
    os.utime(other, ns=(when, when))
    os.replace(other, mesh)
    assert io.fingerprint(mesh) != seen

    monkeypatch.setattr("builtins.open", None)  # not read again until it changes
    assert io.fingerprint(mesh) != seen


def test_every_file_explains_its_own_edge_ids(looked_up: list[int]) -> None:
    _run(A_B, Selection())
    (_folder() / "edges.json").unlink()
    for name, edges in {"ab": {1}, "all": {0, 1}}.items():
        found = bundle_edges(str(_folder() / f"{name}.trx"))
        assert set(found) == edges
        assert found[1] == {"region_a": "lh.a", "region_b": "lh.b"}


@pytest.mark.parametrize("name", ["all", "All"])
def test_the_whole_tractograms_name_is_not_a_networks(name: str) -> None:
    assert Selection(name=name).kind == "all"
    with pytest.raises(ValueError, match="whole tractogram's: choose another"):
        Selection(name=name, kind="edges", pairs=[["lh.a", "lh.b"]])
    with pytest.raises(ValueError, match="whole tractogram's: choose another"):
        NetworkDefinition(name=name, regions_from=["lh.a"])
