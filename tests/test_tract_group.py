"""One network compared across subjects: ``tit.tract.group`` and its ``analyzer`` job (2026-12-24).

What this pins
    1. The subject is the unit. Two synthetic subjects with 3 and 9 streamlines of authored
       per-streamline values: the group row is the mean of the two medians, which the pooled
       median and the streamline-weighted mean both miss.
    2. A preset or a from/to definition is resolved on each subject's own network, and a
       connection one subject lacks has empty cells (never 0) and ``n_subjects`` 1.
    3. A subject that cannot be measured is refused by name before anything runs, on the plan,
       the preflight and the function alike.
    4. An up-to-date network is read as it is; one of the same name with other connections, or
       older than its inputs, is measured again and the plan says it is replaced.
    5. Locks: the job write-locks the simulation an ``assess`` job of the same subject locks.

Where the numbers come from
    Authored here and averaged with ``statistics``; the tables are written by the real
    ``write_connections_csv`` (``run_assess`` needs SimNIBS, so a stand-in calls it on the
    authored per-streamline values). ``comparison_plot``, which draws the figure, is held to real
    matplotlib in ``tests/numerical/test_group_analysis_real.py``.

Run: .venv/bin/python -m pytest tests/test_tract_group.py -q -p no:cacheprovider
"""

from __future__ import annotations

import csv
import json
import os
import statistics
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from tit.jobs import locks  # noqa: E402
from tit.jobs.preflight import preflight  # noqa: E402
from tit.paths import get_path_manager  # noqa: E402
from tit.server.app import create_app  # noqa: E402
from tit.server.settings import ServerSettings  # noqa: E402
from tit.tract import (
    NetworkDefinition,
    geometry,
    group,
    run_group_network,
)  # noqa: E402
from tit.tract.fields import CONNECTION_METRICS, write_connections_csv  # noqa: E402
from tests.tract_files import write_measured

SIM = "M1"
THAL, LING, CUN, STEM = "Left-Thalamus-Proper", "lh.lingual", "lh.cuneus", "Brain-Stem"
NAMES = [LING, CUN, THAL, STEM]
#: Each subject's connections and the value of each of their streamlines (all four quantities:
#: the same numbers scaled by 1, 2, 3, 4, so a swapped column shows).
STREAMLINES = {
    "A": {(LING, THAL): [0.10, 0.20, 0.30]},
    "B": {
        (LING, THAL): [0.50, 0.60, 0.70, 0.80, 0.90, 1.00, 1.10],
        (CUN, THAL): [0.40, 0.45],
    },
}
PRESET = NetworkDefinition(name="post", preset="posterior_thalamocortical")


def _write_subject(root: Path, sid: str, atlas: str = "DK40") -> None:
    pm = get_path_manager(str(root))
    m2m = Path(pm.m2m(sid))
    m2m.mkdir(parents=True)
    (m2m / f"{sid}.msh").write_bytes(b"mesh")
    mesh = Path(pm.simulation(sid, SIM)) / "high_Frequency" / "mesh"
    mesh.mkdir(parents=True)
    for k in (1, 2):
        (mesh / f"{sid}_TDCS_{k}_scalar.msh").write_bytes(b"mesh")
    tract = Path(pm.tractography(sid))
    tract.mkdir()
    (tract / "tractogram.trx").write_bytes(b"trx")
    edges = STREAMLINES[sid]
    np.savez(
        tract / "network.npz",
        names=np.array(NAMES),
        pairs=np.array([[NAMES.index(a), NAMES.index(b)] for a, b in edges]),
        counts=np.array([len(v) for v in edges.values()]),
    )
    (tract / "network.json").write_text(json.dumps({"atlas": atlas}))


@pytest.fixture
def project(tmp_path: Path) -> Path:
    for sid in STREAMLINES:
        _write_subject(tmp_path, sid)
    return tmp_path


@pytest.fixture
def client(project: Path) -> TestClient:
    c = TestClient(
        create_app(ServerSettings(project_dir=str(project), token="t")),
        base_url="http://127.0.0.1:8765",
    )
    c.headers.update({"Authorization": "Bearer t"})
    return c


@pytest.fixture
def assessed(monkeypatch) -> list[str]:
    """``run_assess`` on the authored streamlines; the subjects it was called for."""
    calls: list[str] = []

    def summary(values: list[float]) -> dict:
        table = {
            key: np.array(values) * (i + 1) for i, key in enumerate(CONNECTION_METRICS)
        }
        return geometry.bundle_summary(table, ())

    def run(sid: str, cfg) -> None:
        calls.append(sid)
        (selection,) = cfg.selections
        out = Path(get_path_manager().sim_tract(sid, SIM))
        out.mkdir(exist_ok=True)
        edges = {
            str(i): {"region_a": a, "region_b": b, **summary(values)}
            for i, ((a, b), values) in enumerate(STREAMLINES[sid].items())
        }
        chosen = {frozenset(p) for p in selection.pairs}
        whole = [
            v
            for pair, values in STREAMLINES[sid].items()
            if frozenset(pair) in chosen
            for v in values
        ]
        record = write_measured(
            out / f"{selection.name}.trx",
            [0] * len(whole),
            pairs=selection.pairs,
            step_mm=0.5,
        )
        write_connections_csv(
            str(out / f"{selection.name}.csv"), summary(whole), edges, selection.pairs
        )
        # A whole-tractogram run at another step may have been made in the same folder.
        held = {"step_mm": 1.0, "bundles": {selection.name: record}}
        (out / "summary.json").write_text(json.dumps(held))
        (out / "edges.json").write_text("{}")

    def plot(subjects, panels, title, output_dir) -> Path:  # matplotlib is a mock here
        out = Path(output_dir) / "group_comparison.pdf"
        out.write_bytes(b"%PDF")
        return out

    monkeypatch.setattr(group, "run_assess", run)
    monkeypatch.setattr("tit.analyzer.group.comparison_plot", plot)
    return calls


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def test_the_group_mean_is_the_mean_of_the_subjects_medians(
    project: Path, assessed: list[str]
) -> None:
    result = run_group_network(["A", "B"], SIM, PRESET)

    a, b, average = _rows(result.summary_csv_path)
    assert [a["Subject"], b["Subject"], average["Subject"]] == ["A", "B", "AVERAGE"]
    of_a = [v for values in STREAMLINES["A"].values() for v in values]
    of_b = [v for values in STREAMLINES["B"].values() for v in values]
    want = statistics.fmean([statistics.median(of_a), statistics.median(of_b)])
    for scale, key in enumerate(group.VALUES, start=1):
        assert float(a[key]) == pytest.approx(scale * statistics.median(of_a))
        assert float(average[key]) == pytest.approx(scale * want)
    # What weighing by streamlines would have said, so the assertion above can tell them apart.
    pooled = statistics.median(of_a + of_b)
    weighted = (3 * statistics.median(of_a) + 9 * statistics.median(of_b)) / 12
    assert min(abs(want - pooled), abs(want - weighted)) > 0.05
    # Coverage is stated, and not averaged.
    assert [r["n_connections"] for r in (a, b, average)] == ["1", "2", ""]
    assert [r["n_streamlines"] for r in (a, b, average)] == ["3", "9", ""]


def test_a_connection_a_subject_lacks_is_empty_never_zero(
    project: Path, assessed: list[str]
) -> None:
    result = run_group_network(["A", "B"], SIM, PRESET)
    rows = {
        (r["region_a"], r["Subject"]): r for r in _rows(result.connections_csv_path)
    }
    assert len(rows) == 4  # one row per connection and subject
    assert {rows[LING, s]["n_subjects"] for s in "AB"} == {"2"}
    assert {rows[CUN, s]["n_subjects"] for s in "AB"} == {"1"}
    assert [rows[CUN, "A"][k] for k in ("n_streamlines", *group.VALUES)] == [""] * 5
    assert float(rows[CUN, "B"]["ti_along_mean_median"]) == pytest.approx(0.425)


def test_a_definition_is_resolved_on_each_subjects_own_network(project: Path) -> None:
    def pairs(**definition) -> dict[str, list]:
        cohort = group.resolve_cohort(
            ["A", "B"], SIM, NetworkDefinition(name="n", **definition)
        )
        return {sid: selection.pairs for sid, selection in cohort.items()}

    both = {"A": [[LING, THAL]], "B": [[LING, THAL], [CUN, THAL]]}
    assert pairs(preset="posterior_thalamocortical") == both
    assert pairs(regions_from=[THAL]) == both
    assert pairs(regions_from=[CUN, LING], regions_to=[THAL]) == both
    assert pairs(regions_from=[THAL], min_streamlines=3)["B"] == [[LING, THAL]]
    # Hand-picked pairs are the same in everyone, whichever way round they are written.
    assert pairs(pairs=[[THAL, LING], [THAL, CUN]]) == both


def test_a_picked_connection_nobody_has_is_still_listed(
    project: Path, assessed: list[str]
) -> None:
    picked = NetworkDefinition(name="picked", pairs=[[LING, THAL], [STEM, CUN]])
    rows = _rows(run_group_network(["A", "B"], SIM, picked).connections_csv_path)
    nobody = [r for r in rows if r["region_a"] == STEM]
    assert [(r["n_subjects"], r["n_streamlines"]) for r in nobody] == [("0", "")] * 2


def _break(project: Path, how: str) -> None:
    pm = get_path_manager()
    if how == "network":
        os.remove(Path(pm.tractography("B")) / "network.npz")
    elif how == "atlas":
        record = Path(pm.tractography("B")) / "network.json"
        record.write_text(json.dumps({"atlas": "a2009s"}))
    elif how == "simulation":
        os.rename(pm.simulation("B", SIM), pm.simulation("B", "other"))


def _config(network: dict, subjects=("A", "B")) -> dict:
    return {
        "mode": "group",
        "subject_ids": list(subjects),
        "simulation": SIM,
        "analysis_type": "network",
        "network": network,
    }


@pytest.mark.parametrize(
    ("how", "network", "why"),
    [
        (
            "network",
            {"preset": "posterior_thalamocortical"},
            "sub-B: it has no network",
        ),
        ("atlas", {"preset": "posterior_thalamocortical"}, "sub-B: .*a2009s.*DK40"),
        ("simulation", {"preset": "posterior_thalamocortical"}, "sub-B: .*simulation"),
        ("", {"pairs": [[CUN, THAL]]}, "sub-A: no connection of n has a streamline"),
        ("", {"regions_from": ["lh.nope"]}, "sub-A: .*no region lh.nope"),
        ("", {"preset": "precentral_brainstem"}, "sub-A: "),
    ],
)
def test_a_subject_that_cannot_be_measured_is_named_before_anything_runs(
    project: Path, client: TestClient, assessed: list[str], how, network, why
) -> None:
    _break(project, how)
    network = {"name": "n", **network}
    with pytest.raises(ValueError, match=f"^{why}"):
        run_group_network(["A", "B"], SIM, NetworkDefinition(**network))
    config = _config(network)
    with pytest.raises(ValueError, match=f"^{why}"):
        preflight("analyzer", config, str(project))
    answer = client.post("/api/plan/analyzer", json={"config": config})
    assert answer.status_code == 422
    assert answer.json()["detail"].startswith("sub-")
    assert assessed == []
    assert not (Path(get_path_manager().ti_toolbox()) / "group_analysis").exists()


@pytest.mark.parametrize(
    "network",
    [
        {},
        {"preset": "posterior_thalamocortical", "pairs": [[LING, THAL]]},
        {"preset": "nope"},
        {"pairs": [[LING]]},
        {"regions_from": [THAL], "min_streamlines": 0},
        {"name": "a b", "regions_from": [THAL]},
    ],
)
def test_a_definition_says_one_thing(client: TestClient, network: dict) -> None:
    config = _config({"name": "n", **network})
    answer = client.post("/api/validate/analyzer", json={"config": config})
    assert not answer.json()["ok"]


def test_one_subjects_network_is_not_an_analyzer_job(client: TestClient) -> None:
    config = {
        **_config({"name": "n", "regions_from": [THAL]}),
        "mode": "single",
        "subject_id": "A",
    }
    answer = client.post("/api/validate/analyzer", json={"config": config}).json()
    assert not answer["ok"] and "assess stage" in json.dumps(answer)


def test_an_up_to_date_network_is_read_and_any_other_is_measured_again(
    project: Path, client: TestClient, assessed: list[str]
) -> None:
    pm = get_path_manager()
    definition = {"name": "n", "regions_from": [THAL]}

    def replaced() -> list[bool]:
        jobs = client.post(
            "/api/plan/analyzer", json={"config": _config(definition)}
        ).json()["jobs"]
        assert [j["subject"] for j in jobs] == ["A", "B", ""]
        assert jobs[-1]["output_dir"].startswith(
            f"{pm.ti_toolbox()}/group_analysis/{SIM}_network_n_"
        )
        return [j["will_overwrite"] for j in jobs[:2]]

    def run(**network) -> list[str]:
        assessed.clear()
        run_group_network(["A", "B"], SIM, NetworkDefinition(**network))
        return list(assessed)

    assert replaced() == [False, False]
    assert run(**definition) == ["A", "B"]
    assert replaced() == [False, False]
    assert run(**definition) == []

    # A network measured before it had a table gives the group nothing to read.
    (Path(pm.sim_tract("A", SIM)) / "n.csv").unlink()
    assert replaced() == [True, False]
    assert run(**definition) == ["A"]

    # B's tractography is rebuilt: its analysis is out of date, A's is not.
    trx = Path(pm.tractography("B")) / "tractogram.trx"
    later = trx.stat().st_mtime + 60
    os.utime(trx, (later, later))
    assert replaced() == [False, True]
    assert run(**definition) == ["B"]

    os.utime(trx, (later - 120, later - 120))
    # A record of another step, whatever step the whole tractogram was last measured at.
    record = Path(pm.sim_tract("A", SIM)) / "summary.json"
    held = json.loads(record.read_text())
    held["step_mm"], held["bundles"]["n"]["step_mm"] = 0.5, 1.0
    record.write_text(json.dumps(held))
    assert replaced() == [True, False]
    del held["bundles"]["n"]["step_mm"]
    record.write_text(json.dumps(held))
    assert replaced() == [True, False]
    assert run(**definition) == ["A"]

    # The same name for other connections.
    definition["min_streamlines"] = 3
    assert replaced() == [False, True]
    submitted = client.post(
        "/api/jobs",
        json={
            "kind": "analyzer",
            "config": _config(definition),
            "subject_ids": ["A", "B"],
        },
    )
    assert submitted.status_code == 409
    assert pm.sim_tract("B", SIM) in submitted.text


def test_a_measured_network_is_compared_after_its_inputs_are_deleted(
    project: Path, client: TestClient, assessed: list[str]
) -> None:
    run_group_network(["A", "B"], SIM, PRESET)
    assessed.clear()
    pm = get_path_manager()
    meshes = sorted(Path(pm.simulation("B", SIM)).glob("high_Frequency/mesh/*.msh"))
    (Path(pm.tractography("A")) / "tractogram.trx").unlink()
    for mesh in meshes:
        mesh.unlink()
    config = _config({"name": "post", "preset": "posterior_thalamocortical"})
    preflight("analyzer", config, str(project))
    jobs = client.post("/api/plan/analyzer", json={"config": config}).json()["jobs"]
    assert [j["will_overwrite"] for j in jobs[:2]] == [False, False]
    run_group_network(["A", "B"], SIM, PRESET)
    assert assessed == []

    # One that has to be measured needs them, and is named before anything runs.
    other = NetworkDefinition(name="other", regions_from=[THAL])
    with pytest.raises(ValueError, match="^sub-A: it has no network"):
        run_group_network(["A", "B"], SIM, other)
    with pytest.raises(ValueError, match="^sub-B: .*carrier meshes"):
        run_group_network(["B"], SIM, other)
    assert assessed == []


def test_a_simulation_replaced_after_the_measurement_is_a_change(
    project: Path, assessed: list[str]
) -> None:
    run_group_network(["A", "B"], SIM, PRESET)
    pm = get_path_manager()
    changed = "the simulation or the tractography changed since it was measured"
    first, second = sorted(
        Path(pm.simulation("A", SIM)).glob("high_Frequency/mesh/*.msh")
    )
    first.unlink()
    assert group.bundle_problem(pm, "A", SIM, "post") == ""
    later = second.stat().st_mtime + 60
    os.utime(second, (later, later))  # one mesh is gone and the other is another run's
    assert group.bundle_problem(pm, "A", SIM, "post") == changed

    # A carrier-only run has no envelope, whatever its meshes' dates and number.
    record = Path(pm.simulation("B", SIM)) / "documentation" / "config.json"
    record.parent.mkdir()
    record.write_text(json.dumps({"carrier_only": True}))
    assert group.bundle_problem(pm, "B", SIM, "post") == changed
    for mesh in Path(pm.simulation("B", SIM)).glob("high_Frequency/mesh/*.msh"):
        mesh.unlink()
    assert group.bundle_problem(pm, "B", SIM, "post") == changed
    missing = "it has not been measured in this simulation"
    assert group.bundle_problem(pm, "B", SIM, "never") == missing


def test_the_job_locks_what_an_assess_of_the_same_simulation_locks() -> None:
    def modes(requests) -> dict[str, str]:
        return {r.resource: r.mode for r in requests}

    network = {"name": "n", "regions_from": [THAL]}
    ours = modes(locks.keys_for("analyzer", ["A", "B"], _config(network)))
    assess = {"stages": ["assess"], "assess": {"simulations": [SIM]}}
    for sid in ("A", "B"):
        theirs = modes(locks.keys_for("tract", [sid], assess))
        assert theirs.items() <= ours.items()
    assert ours[f"subject:A:sim:{SIM}"] == "write"


def test_a_group_run_and_a_single_run_claim_the_same_network() -> None:
    from tit.server.overwrite_policy import _network_claims

    folder = {f"/p/{SIM}/tract", "/p/group_analysis/x"}
    config = _config({"name": "n", "regions_from": [THAL]})
    single = {"assess": {"selections": [{"name": "n"}]}}
    assert _network_claims("analyzer", config, folder) == {
        f"/p/{SIM}/tract/n.trx",
        "/p/group_analysis/x",
    }
    assert _network_claims("tract", single, {f"/p/{SIM}/tract"}) <= _network_claims(
        "analyzer", config, folder
    )


def test_results_lists_the_runs_tables_and_figure(
    project: Path, client: TestClient, assessed: list[str]
) -> None:
    result = run_group_network(["A", "B"], SIM, PRESET)
    (row,) = client.get("/api/catalog/group").json()["group_analyses"]
    assert row["path"] == str(result.summary_csv_path.parent)
    files = {a["path"] for a in row["artifacts"]}
    assert {str(result.summary_csv_path), str(result.connections_csv_path)} <= files
