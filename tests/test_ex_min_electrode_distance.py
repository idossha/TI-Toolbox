"""Ex-search's minimum electrode distance skips montages with two electrodes too close.

What this pins (2026-12-17, ``ExConfig.min_electrode_distance``):

* ``count_combinations`` and the generator the engine iterates (``_electrode_combinations``)
  keep exactly the montages whose four electrodes are pairwise at least the threshold apart
  -- within a channel and across the two -- in pool mode, bucket mode and both symmetric
  pairings; a pair exactly the threshold apart is kept; 0 (off) is the unfiltered count.
* ``explain_zero_combinations`` names the threshold when it removes every montage, and still
  gives the old reason when the montages are missing without it.
* ``electrodes_too_close`` refuses an electrode with no position, naming it.
* ``ExConfig`` refuses a negative, NaN or infinite threshold; ``config_io`` round-trips it and
  an older config without it reads as 0.
* ``run_ex_search`` reads the positions only when the filter is on, fails before the engine
  (missing leadfield, missing electrode, nothing left), hands the lookup to the engine, logs
  what it skipped and records the threshold in ``run_config.json``.
* ``leadfield_electrode_positions`` reads SimNIBS's ``electrode_pos`` / ``electrode_names``
  attributes (layout: SimNIBS 4.6 ``sim_struct.py`` ``TDCSLEADFIELD.run``, lines 2900-2902).
* ``POST /api/plan/ex`` reports the filtered count, and a 422 for a distance that leaves
  nothing or a leadfield with no positions.

Where the numbers come from: every expected count is a brute force in this file that imports
nothing from ``tit`` -- ``itertools.product`` over the buckets (or the pool four times), four
distinct electrodes, every pair ``math.dist``-checked against the threshold, reduced to distinct
physical stimulations ``{(pair1 as a set, I1), (pair2 as a set, I2)}`` as
``dev/gen_ex_counts.py`` does. Positions are hand-written (a 30 mm grid, so 30, 42.4, 60, 67.1
and 84.9 mm are the only distances) or seeded random integers. The real-file reading of the
positions is ``tests/numerical/test_leadfield_electrode_positions_real.py``.

Reproduce: ``.venv/bin/python -m pytest tests/test_ex_min_electrode_distance.py -q -p no:cacheprovider``
"""

from __future__ import annotations

import importlib.util
import json
import logging
import math
import os
import random
import sys
from itertools import combinations, product
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from tit.opt.config import ExConfig
from tit.opt.ex.logic import (
    _electrode_combinations,
    count_combinations,
    electrodes_too_close,
    explain_zero_combinations,
    generate_current_ratios,
    ratios_mirror_symmetric,
)

#: Nine electrodes on a 3 x 3 grid 30 mm apart at z = 80 mm.
GRID = {f"G{r}{c}": (30.0 * c, 30.0 * r, 80.0) for r in range(3) for c in range(3)}
CORNERS = ["G00", "G02", "G20", "G22"]  # pairwise 60 or 84.9 mm apart
#: Left/right pairs about x = 0 plus a midline electrode (test_ex_symmetry.py's layout).
SYMMETRIC = {
    "L1": (-50, 60, 0),
    "R1": (50, 60, 0),
    "L2": (-50, -60, 0),
    "R2": (50, -60, 0),
    "L3": (-70, 0, 0),
    "R3": (70, 0, 0),
    "CZ": (0, 0, 80),
}
MIRROR = {
    "L1": "R1",
    "R1": "L1",
    "L2": "R2",
    "R2": "L2",
    "L3": "R3",
    "R3": "L3",
    "CZ": "CZ",
}
BALANCED = [(1.0, 1.0)]  # its own mirror: one channel order per montage
#: 2 mA in 0.4 mA steps, at most 1.5 mA (dev/gen_ex_counts.py "2_0.4_1.5"): not its own
#: mirror, so both channel orders run. A real sweep holding the 1:1 split is always its own mirror.
SWEEP = [(1.5, 0.5), (1.1, 0.9), (0.7, 1.3)]


def _random_layout(n: int, seed: int) -> dict[str, tuple[int, int, int]]:
    rng = random.Random(seed)
    return {
        f"E{i:02d}": (rng.randint(-80, 80), rng.randint(-80, 80), rng.randint(0, 90))
        for i in range(n)
    }


def _brute(lists, ratios, positions, distance, keep=lambda quad: True) -> int:
    """Distinct physical stimulations with every electrode pair >= *distance* apart."""
    unique = [list(dict.fromkeys(bucket)) for bucket in lists]
    return len(
        {
            frozenset({(frozenset(q[:2]), i1), (frozenset(q[2:]), i2)})
            for q in product(*unique)
            if len(set(q)) == 4
            and keep(q)
            and all(
                math.dist(positions[a], positions[b]) >= distance
                for a, b in combinations(q, 2)
            )
            for i1, i2 in ratios
        }
    )


def _both_ways(lists, ratios, pool, positions, distance, **symmetry) -> tuple[int, int]:
    """``(count_combinations, generator rows x splits)`` with the filter at *distance*."""
    close = electrodes_too_close([e for b in lists for e in b], positions, distance)
    counted = count_combinations(*lists, ratios, pool, **symmetry, too_close=close)
    quads = _electrode_combinations(
        *lists,
        pool,
        **symmetry,
        both_channel_orders=not ratios_mirror_symmetric(ratios),
        too_close=close,
    )
    return counted, sum(1 for _ in quads) * len(ratios)


# ── the lookup ──────────────────────────────────────────────────────────────────────


def test_a_pair_exactly_the_distance_apart_is_not_too_close():
    close = electrodes_too_close(list(GRID), GRID, 30.0)
    assert all(not near for near in close.values())
    close = electrodes_too_close(list(GRID), GRID, 30.0 + 1e-9)
    assert close["G11"] == {"G01", "G10", "G12", "G21"}
    assert all(a in close[b] for a in close for b in close[a])  # symmetric


def test_an_electrode_without_a_position_is_named():
    with pytest.raises(ValueError, match="records none for: X1, X2$"):
        electrodes_too_close(["G00", "X1", "G01", "X2", "X1"], GRID, 30.0)


# ── pool mode ───────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("ratios", [BALANCED, SWEEP], ids=["one-order", "both-orders"])
@pytest.mark.parametrize("distance", [30.0, 30.0 + 1e-9, 45.0, 60.0, 61.0])
def test_pool_count_on_the_grid_equals_the_brute_force(distance, ratios):
    pool = list(GRID)
    expected = _brute([pool] * 4, ratios, GRID, distance)
    assert _both_ways([pool] * 4, ratios, True, GRID, distance) == (expected, expected)


def test_the_grid_thresholds_mean_what_the_layout_says():
    """Hand arithmetic on the grid, beside the brute force."""
    pool = list(GRID)
    every = count_combinations(*[pool] * 4, BALANCED, True)
    assert every == math.comb(9, 4) * 3  # no filter: every set, three pairings
    # Equality is kept: at 30 mm (the smallest gap) nothing goes.
    assert _both_ways([pool] * 4, BALANCED, True, GRID, 30.0)[0] == every
    # Above 42.4 mm only pairs 60 mm or more apart remain: the four corners, three pairings.
    assert _both_ways([pool] * 4, BALANCED, True, GRID, 45.0)[0] == 3
    corners = list(
        _electrode_combinations(
            *[pool] * 4, True, too_close=electrodes_too_close(pool, GRID, 45.0)
        )
    )
    assert {frozenset(q) for q in corners} == {frozenset(CORNERS)}
    assert _both_ways([pool] * 4, BALANCED, True, GRID, 61.0)[0] == 0


@pytest.mark.parametrize("distance", [20, 50, 70, 90, 120])
def test_pool_count_on_a_random_cap_equals_the_brute_force(distance):
    positions = _random_layout(13, seed=7)
    pool = list(positions)
    expected = _brute([pool] * 4, SWEEP, positions, distance)
    assert _both_ways([pool] * 4, SWEEP, True, positions, distance) == (
        expected,
        expected,
    )


def test_the_random_cases_are_not_vacuous():
    positions = _random_layout(13, seed=7)
    pool = list(positions)
    every = _brute([pool] * 4, SWEEP, positions, 0)
    counts = [_brute([pool] * 4, SWEEP, positions, d) for d in (20, 50, 70, 90, 120)]
    assert counts[0] < every and 0 < counts[2] < counts[0] and counts[-1] == 0


# ── bucket mode ─────────────────────────────────────────────────────────────────────

BUCKETS = [
    ["G00", "G01", "G11"],
    ["G02", "G12", "G22", "G11"],
    ["G20", "G21", "G10"],
    ["G22", "G12", "G00", "G21"],
]


@pytest.mark.parametrize("ratios", [BALANCED, SWEEP], ids=["one-order", "both-orders"])
@pytest.mark.parametrize("distance", [30.0, 31.0, 45.0, 61.0])
def test_bucket_count_equals_the_brute_force(distance, ratios):
    expected = _brute(BUCKETS, ratios, GRID, distance)
    assert _both_ways(BUCKETS, ratios, False, GRID, distance) == (expected, expected)
    if distance == 30.0:  # equality kept: the same as no filter
        assert expected == count_combinations(*BUCKETS, ratios, False)
    if distance == 45.0:
        assert 0 < expected < count_combinations(*BUCKETS, ratios, False)


# ── symmetric bucket mode ───────────────────────────────────────────────────────────


@pytest.mark.parametrize("distance", [0.0, 64.0, 100.0, 101.0, 121.0])
@pytest.mark.parametrize("pairing", ["within_pairs", "cross_pairs"])
def test_symmetric_counts_equal_the_brute_force(pairing, distance):
    left, right = ["L1", "L2", "L3", "CZ"], ["R1", "R2", "R3", "CZ"]
    if pairing == "within_pairs":
        lists = [left, right, left, right]

        def keep(q):
            return MIRROR[q[0]] == q[1] and MIRROR[q[2]] == q[3]

    else:
        lists = [left, left, right, right]

        def keep(q):
            return MIRROR[q[0]] == q[2] and MIRROR[q[1]] == q[3]

    symmetry = {"symmetry_mirror_map": MIRROR, "symmetry_pairing": pairing}
    expected = _brute(lists, BALANCED, SYMMETRIC, distance, keep)
    got = _both_ways(lists, BALANCED, False, SYMMETRIC, distance, **symmetry)
    assert got == (expected, expected)
    if distance == 0.0:  # the brute force models the unfiltered symmetric enumeration
        assert expected == count_combinations(*lists, BALANCED, False, **symmetry) > 0


def test_symmetric_filter_is_not_vacuous():
    left, right = ["L1", "L2", "L3"], ["R1", "R2", "R3"]
    lists = [left, right, left, right]

    def keep(q):
        return MIRROR[q[0]] == q[1] and MIRROR[q[2]] == q[3]

    # L3 is 63.2 mm from L1 and L2; L1-R1 and L2-R2 are exactly 100 mm.
    assert _brute(lists, BALANCED, SYMMETRIC, 0.0, keep) == 3
    assert _brute(lists, BALANCED, SYMMETRIC, 64.0, keep) == 1
    assert _brute(lists, BALANCED, SYMMETRIC, 100.0, keep) == 1
    assert _brute(lists, BALANCED, SYMMETRIC, 101.0, keep) == 0


# ── zero-candidate reasons ──────────────────────────────────────────────────────────


def test_the_reason_names_the_threshold_when_it_removes_every_pool_montage():
    pool = list(GRID)
    assert _both_ways([pool] * 4, BALANCED, True, GRID, 61.0)[0] == 0
    reason = explain_zero_combinations(
        *[pool] * 4, BALANCED, True, min_electrode_distance=61.0
    )
    assert reason.startswith("min_electrode_distance=61 mm removes every montage")


def test_the_reason_names_the_threshold_when_it_removes_every_bucket_montage():
    assert _both_ways(BUCKETS, BALANCED, False, GRID, 61.0)[0] == 0
    reason = explain_zero_combinations(
        *BUCKETS, BALANCED, False, min_electrode_distance=61.0
    )
    assert "min_electrode_distance=61 mm" in reason


def test_a_search_empty_without_the_filter_keeps_its_own_reason():
    reused = [["G00"], ["G01"], ["G00"], ["G02"]]  # the channels share G00
    reason = explain_zero_combinations(
        *reused, BALANCED, False, min_electrode_distance=10.0
    )
    assert reason.startswith("every bucket combination reuses an electrode")
    reason = explain_zero_combinations(
        *[list(GRID)] * 4, [], True, min_electrode_distance=10.0
    )
    assert reason.startswith("no valid current ratios")


# ── ExConfig and config_io ──────────────────────────────────────────────────────────


def _config(**over) -> ExConfig:
    return ExConfig(
        subject_id="001",
        leadfield_hdf="001_leadfield_GRID.hdf5",
        roi_name="target",
        electrodes=ExConfig.PoolElectrodes(electrodes=list(GRID)),
        **over,
    )


def test_the_default_is_off():
    assert _config().min_electrode_distance == 0.0


@pytest.mark.parametrize("bad", [-0.5, math.nan, math.inf, "far"])
def test_a_negative_or_non_finite_distance_is_refused(bad):
    with pytest.raises(ValueError, match="min_electrode_distance"):
        _config(min_electrode_distance=bad)


def test_config_io_round_trips_the_distance_and_reads_old_configs_as_off():
    from tit.config_io import deserialize_config, serialize_config

    data = serialize_config(_config(min_electrode_distance=30))
    data.pop("project_dir")  # injected for the runner, which pops it the same way
    assert data["min_electrode_distance"] == 30.0
    assert deserialize_config(ExConfig, data).min_electrode_distance == 30.0
    del data["min_electrode_distance"]
    assert deserialize_config(ExConfig, data, strict=True).min_electrode_distance == 0.0


# ── run_ex_search ───────────────────────────────────────────────────────────────────


def _pm(tmp_path: Path) -> MagicMock:
    pm = MagicMock()
    pm.logs.return_value = str(tmp_path / "logs")
    pm.ex_search_run.return_value = str(tmp_path / "output")
    pm.rois.return_value = str(tmp_path / "rois")
    pm.m2m.return_value = str(tmp_path / "m2m_001")
    pm.leadfields.return_value = str(tmp_path / "leadfields")
    return pm


@pytest.fixture
def runner(tmp_path):
    """``run_ex_search`` with the path manager, log file, engine and writer replaced."""
    with (
        patch("tit.opt.ex.ex.get_path_manager", return_value=_pm(tmp_path)),
        patch("tit.opt.ex.ex.add_file_handler"),
        patch("tit.opt.ex.ex.ExSearchEngine") as engine_cls,
        patch(
            "tit.opt.ex.ex.process_and_save",
            return_value={"config_json_path": "c", "csv_path": "d"},
        ) as save,
    ):
        engine_cls.return_value.run.return_value = {"m": {"v": 1}}
        from tit.opt.ex.ex import run_ex_search

        yield SimpleNamespace(run=run_ex_search, engine_cls=engine_cls, save=save)


def test_the_runner_hands_the_engine_the_lookup_and_logs_what_it_skipped(
    runner, tmp_path, caplog
):
    pool = list(GRID)
    with patch(
        "tit.opt.ex.ex.leadfield_electrode_positions", return_value=GRID
    ) as read:
        with caplog.at_level(logging.INFO, logger="tit.opt.ex_search.001"):
            assert runner.run(_config(min_electrode_distance=45.0)).success
    read.assert_called_once_with(
        str(tmp_path / "leadfields" / "001_leadfield_GRID.hdf5")
    )
    close = runner.engine_cls.return_value.run.call_args.kwargs["too_close"]
    assert close == electrodes_too_close(pool, GRID, 45.0)
    every = _brute([pool] * 4, BALANCED, GRID, 0.0)
    kept = _brute([pool] * 4, BALANCED, GRID, 45.0)
    assert (
        f"Minimum electrode distance 45 mm: skipped {every - kept} of {every} montages, "
        f"{kept} remain" in caplog.text
    )


def test_off_reads_no_positions_and_passes_no_lookup(runner):
    with patch("tit.opt.ex.ex.leadfield_electrode_positions") as read:
        assert runner.run(_config()).success
    read.assert_not_called()
    assert runner.engine_cls.return_value.run.call_args.kwargs["too_close"] is None


def test_a_distance_that_leaves_nothing_fails_before_the_engine(runner, tmp_path):
    with patch("tit.opt.ex.ex.leadfield_electrode_positions", return_value=GRID):
        with pytest.raises(ValueError) as exc:
            runner.run(_config(min_electrode_distance=61.0))
    assert str(exc.value).startswith(
        "ex-search has no candidate montages to evaluate: "
        "min_electrode_distance=61 mm removes every montage"
    )
    runner.engine_cls.assert_not_called()
    assert not (tmp_path / "output").exists()


def test_a_missing_leadfield_fails_before_the_engine_when_the_filter_is_on(
    runner, tmp_path
):
    with pytest.raises(
        ValueError, match="reads the electrode positions from the leadfield"
    ):
        runner.run(_config(min_electrode_distance=30.0))
    runner.engine_cls.assert_not_called()
    assert not (tmp_path / "output").exists()


def test_an_electrode_missing_from_the_leadfield_positions_is_named(runner):
    without = {k: v for k, v in GRID.items() if k != "G11"}
    with patch("tit.opt.ex.ex.leadfield_electrode_positions", return_value=without):
        with pytest.raises(ValueError, match="records none for: G11$"):
            runner.run(_config(min_electrode_distance=30.0))
    runner.engine_cls.assert_not_called()


def test_run_config_records_the_threshold_only_when_on(tmp_path):
    from tit.opt.ex.results import save_run_config

    on = save_run_config(
        _config(min_electrode_distance=30.0), 3, str(tmp_path), MagicMock()
    )
    assert json.loads(Path(on).read_text())["min_electrode_distance_mm"] == 30.0
    # Off writes the run_config.json of a run from before the filter, key for key.
    off = save_run_config(_config(), 3, str(tmp_path), MagicMock())
    assert "min_electrode_distance_mm" not in json.loads(Path(off).read_text())


# ── reading the leadfield's positions ───────────────────────────────────────────────


class _Attrs(dict):
    pass


def _fake_h5py(attrs: dict) -> SimpleNamespace:
    """``h5py.File`` stand-in holding one ``mesh_leadfield/leadfields/tdcs_leadfield``."""
    dataset = SimpleNamespace(attrs=_Attrs(attrs))
    tree = {"mesh_leadfield": {"leadfields": {"tdcs_leadfield": dataset}}}

    class File(dict):
        def __init__(self, path, mode):
            assert mode == "r"
            super().__init__(tree)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    return SimpleNamespace(File=File)


def test_positions_are_read_from_simnibs_attributes(tmp_path, monkeypatch):
    from tit.opt.leadfield import leadfield_electrode_positions

    hdf = tmp_path / "001_leadfield_GRID.hdf5"
    hdf.write_bytes(b"")
    attrs = {
        "electrode_names": [b"Cz", "Fp1"],  # h5py hands back bytes or str
        "electrode_pos": [[0.0, -8.0, 97.0], [-26.5, 113.1, 19.3]],
    }
    monkeypatch.setitem(sys.modules, "h5py", _fake_h5py(attrs))
    assert leadfield_electrode_positions(hdf) == {
        "Cz": [0.0, -8.0, 97.0],
        "Fp1": [-26.5, 113.1, 19.3],
    }


def test_a_leadfield_without_positions_is_refused(tmp_path, monkeypatch):
    from tit.opt.leadfield import leadfield_electrode_positions

    hdf = tmp_path / "001_leadfield_GRID.hdf5"
    hdf.write_bytes(b"")
    monkeypatch.setitem(sys.modules, "h5py", _fake_h5py({"electrode_names": [b"Cz"]}))
    with pytest.raises(ValueError, match="records no electrode positions"):
        leadfield_electrode_positions(hdf)


# ── the server plan ─────────────────────────────────────────────────────────────────

_needs_server = pytest.mark.skipif(
    not all(importlib.util.find_spec(m) for m in ("fastapi", "httpx")),
    reason="skipping: fastapi/httpx not installed, so the plan route cannot be served",
)

TOKEN = "test-token-min-distance"
BEARER = {"Authorization": f"Bearer {TOKEN}"}
HDF = "001_leadfield_GRID.hdf5"


@pytest.fixture()
def client(tmp_path: Path):
    from fastapi.testclient import TestClient

    from tit.paths import get_path_manager
    from tit.server.app import create_app
    from tit.server.settings import ServerSettings

    pm = get_path_manager(str(tmp_path))
    os.makedirs(pm.m2m("001"))
    os.makedirs(pm.leadfields("001"))
    Path(pm.leadfields("001"), HDF).write_bytes(b"")
    (tmp_path / "dataset_description.json").write_text("{}")
    settings = ServerSettings(project_dir=str(tmp_path), token=TOKEN)
    return TestClient(create_app(settings), base_url="http://127.0.0.1:8765")


def _plan(client, electrodes: dict, distance: float, leadfield: str = HDF):
    config = {
        "subject_id": "001",
        "leadfield_hdf": leadfield,
        "roi_name": "target.csv",
        "run_name": "planned",
        "electrodes": electrodes,
        "total_current": 2.0,
        "current_step": 0.5,
        "channel_limit": 1.5,
        "min_electrode_distance": distance,
    }
    return client.post(
        "/api/plan/ex", json={"config": config, "subject_ids": ["001"]}, headers=BEARER
    )


POOL = {"_type": "PoolElectrodes", "electrodes": list(GRID)}
BUCKET = {
    "_type": "BucketElectrodes",
    **dict(zip(("e1_plus", "e1_minus", "e2_plus", "e2_minus"), BUCKETS)),
}
PLAN_SPLITS = [(1.5, 0.5), (1.0, 1.0), (0.5, 1.5)]  # 2 mA, 0.5 mA steps, at most 1.5 mA


@_needs_server
@pytest.mark.parametrize(
    "electrodes, lists",
    [(POOL, [list(GRID)] * 4), (BUCKET, BUCKETS)],
    ids=["pool", "bucket"],
)
def test_the_plan_counts_what_the_filter_keeps(client, electrodes, lists):
    with patch("tit.opt.leadfield.leadfield_electrode_positions", return_value=GRID):
        r = _plan(client, electrodes, 45.0)
    assert r.status_code == 200, r.text
    expected = _brute(lists, PLAN_SPLITS, GRID, 45.0)
    assert 0 < expected < _brute(lists, PLAN_SPLITS, GRID, 0.0)
    assert r.json()["resolved"]["search_space"]["n_combinations"] == expected


@_needs_server
def test_the_plan_off_reads_no_positions(client):
    with patch("tit.opt.leadfield.leadfield_electrode_positions") as read:
        r = _plan(client, POOL, 0.0)
    assert r.status_code == 200, r.text
    read.assert_not_called()
    expected = _brute([list(GRID)] * 4, PLAN_SPLITS, GRID, 0.0)
    assert r.json()["resolved"]["search_space"]["n_combinations"] == expected


@_needs_server
def test_the_plan_refuses_a_distance_that_leaves_nothing(client):
    with patch("tit.opt.leadfield.leadfield_electrode_positions", return_value=GRID):
        r = _plan(client, POOL, 61.0)
    assert r.status_code == 422
    assert "min_electrode_distance=61 mm removes every montage" in r.json()["detail"]


@_needs_server
def test_the_plan_refuses_a_leadfield_it_cannot_read_positions_from(client):
    r = _plan(client, POOL, 30.0, leadfield="001_leadfield_ABSENT.hdf5")
    assert r.status_code == 422
    assert "reads the electrode positions from the leadfield" in r.json()["detail"]
