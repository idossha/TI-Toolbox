"""Authored candidate fixtures pin pagination, project confinement and exact replay.

2026-09-13: run pytest tests/test_candidate_catalog.py. The records below are
independent of CandidateRecorder; real FEM accuracy belongs to numerical tests.
"""

import csv
import math
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from tit.opt import candidate_catalog as catalog


@pytest.fixture
def history(tmp_path, monkeypatch):
    directory = tmp_path / "flex" / "run"
    directory.mkdir(parents=True)
    monkeypatch.setattr("tit.catalog.subject_ids", lambda pm: ["ernie"])
    pm = SimpleNamespace(
        project_dir=str(tmp_path),
        flex_search_run=lambda subject, run: tmp_path / "flex" / run,
        ex_search_run=lambda subject, run: tmp_path / "ex" / run,
        m_ex_search_run=lambda subject, run: tmp_path / "mex" / run,
    )
    manifest = {
        "schema_version": 1,
        "config": {"anisotropy_type": "scalar"},
        "comparability_key": "same",
        "objective": "focality_tf",
    }
    (directory / "candidate_manifest.json").write_text(json.dumps(manifest))
    rows = [
        {
            "candidate_id": name,
            "objective": -score,
            "roi_mean": score,
            "non_roi_p95": "",
            "current_ch1_mA": 1,
            "current_ch2_mA": 2,
        }
        for name, score in [("trial-a", 2), ("trial-b", 4), ("trial-c", 3)]
    ]
    with (directory / "candidates.csv").open("w") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    records = []
    for row in rows:
        channels = []
        for carrier in (1, 2):
            cells = []
            for polarity in (1, -1):
                x = carrier * 10 * polarity
                cells.append(
                    {
                        "posmat": [
                            [0, -1, 0, x],
                            [1, 0, 0, 23],
                            [0, 0, 1, 37],
                            [0, 0, 0, 1],
                        ],
                        "current_A": carrier * polarity / 1000,
                        "shape": "rect",
                        "dimensions": [12, 8],
                        "thickness": [5, 2],
                    }
                )
            channels.append(cells)
        records.append(
            {
                "candidate_id": row["candidate_id"],
                "objective": row["objective"],
                "electrodes": channels,
            }
        )
    (directory / "candidate_geometry.jsonl").write_text(
        "\n".join(json.dumps(record) for record in records) + '\n{"partial":'
    )
    return pm, directory


def test_sort_page_and_missing_metrics(history):
    pm, _ = history
    result = catalog.list_candidates(pm, "ernie", "flex", "run", limit=2)
    assert result["total"] == 3
    assert [row["id"] for row in result["candidates"]] == ["trial-b", "trial-c"]
    assert result["candidates"][0]["positions"] == [
        [10, 23, 37],
        [-10, 23, 37],
        [20, 23, 37],
        [-20, 23, 37],
    ]
    assert result["candidates"][0]["metrics"]["background_p95"] is None
    assert not any(key.startswith("_") for key in result["candidates"][0])
    assert (
        catalog.list_candidates(pm, "ernie", "flex", "run", offset=2)["candidates"][0][
            "id"
        ]
        == "trial-a"
    )


def test_one_geometry_scan_per_page(history, monkeypatch):
    pm, directory = history
    from pathlib import Path

    original = Path.open
    reads = []

    def observed(path, *args, **kwargs):
        if path.name == "candidate_geometry.jsonl":
            reads.append(path)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", observed)
    catalog.list_candidates(pm, "ernie", "flex", "run")
    assert reads == [directory / "candidate_geometry.jsonl"]


def test_selected_simulation_preserves_geometry_currents(history):
    pm, _ = history
    detail = catalog.candidate_detail(pm, "ernie", "flex", "run", "trial-b")
    config = detail["simulation_config"]
    assert config["intensities"] == [1, 2]
    assert config["electrode_dimensions"] == [12, 8]
    assert (config["gel_thickness"], config["rubber_thickness"]) == (5, 2)
    montage = config["montages"][0]
    assert montage["electrode_pairs"] == [
        [[10, 23, 37], [-10, 23, 37]],
        [[20, 23, 37], [-20, 23, 37]],
    ]
    assert montage["electrode_poses"][0][:3] == [
        [0, -1, 0, 10],
        [1, 0, 0, 23],
        [0, 0, 1, 37],
    ]
    assert montage["provenance"]["candidate_id"] == "trial-b"


@pytest.mark.parametrize("run", ["..", "../outside", "a/b", "a\\b"])
def test_run_traversal_rejected(history, run):
    pm, _ = history
    with pytest.raises(ValueError):
        catalog.list_candidates(pm, "ernie", "flex", run)


def test_geometry_symlink_escape_rejected(history, tmp_path_factory):
    pm, directory = history
    path = directory / "candidate_geometry.jsonl"
    external = tmp_path_factory.mktemp("outside") / "geometry.jsonl"
    external.write_text(path.read_text())
    path.unlink()
    path.symlink_to(external)
    with pytest.raises(ValueError, match="escapes"):
        catalog.list_candidates(pm, "ernie", "flex", "run")


def test_incomplete_geometry_not_replayable(history):
    pm, directory = history
    (directory / "candidate_geometry.jsonl").write_text('{"partial":')
    with pytest.raises(ValueError, match="incomplete"):
        catalog.candidate_detail(pm, "ernie", "flex", "run", "trial-a")


def _write_ex_fixture(history, kind="ex"):
    from tit.opt.ex.results import build_csv_rows

    pm, _ = history
    from pathlib import Path

    directory = Path(pm.project_dir) / kind / "run"
    directory.mkdir(parents=True)
    labels = ["E1", "E2", "E3", "E4"] + (
        ["E5", "E6", "E7", "E8"] if kind == "mex" else []
    )
    name = "_and_".join("_".join(labels[i : i + 2]) for i in range(0, len(labels), 2))
    data = {
        "target_TImax_ROI": 1.2,
        "target_TImean_ROI": 0.4,
        "target_TImean_GM": 0.2,
        "target_Focality": 2,
        "current_ch1_mA": 1.2,
        "current_ch2_mA": 2.8,
    }
    if kind == "mex":
        data.update(
            current_ch1_mA=2, current_ch2_mA=2, current_ch3_mA=2, current_ch4_mA=2
        )
    rows, *_ = build_csv_rows({f"TI_field_{name}.msh": data}, "target")
    with (directory / "final_output.csv").open("w", newline="") as stream:
        csv.writer(stream).writerows(rows)
    config = {
        "subject_id": "ernie",
        "leadfield_hdf": "/old/project/ernie_leadfield_GSN-256.hdf5",
    }
    if kind == "mex":
        config["current_mA"] = 2
    (directory / "run_config.json").write_text(json.dumps(config))
    return pm, directory


@pytest.mark.parametrize("kind,expected", [("ex", [1.2, 2.8]), ("mex", [2, 2, 2, 2])])
def test_actual_ex_csv_writer_roundtrips_currents_and_labels(history, kind, expected):
    pm, _ = _write_ex_fixture(history, kind)
    page = catalog.list_candidates(pm, "ernie", kind, "run")
    assert page["candidates"][0]["metrics"]["contrast"] == 2
    assert page["candidates"][0]["metrics"]["background_mean"] == 0.2
    detail = catalog.candidate_detail(pm, "ernie", kind, "run", "ex-0")
    config = detail["simulation_config"]
    assert config["intensities"] == expected
    assert config["montages"][0]["electrode_pairs"][0] == ["E1", "E2"]
    assert config["montages"][0]["eeg_net"] == "GSN-256.csv"
    assert "not recorded" in config["montages"][0]["provenance"]["geometry"]
    assert "Simulator defaults" in detail["candidate"]["replay_note"]


def test_ex_rows_carry_their_csv_row_verbatim_and_sort_by_any_column(history):
    """2026-11-01: the Ex review table is ``final_output.csv``. The file comes from the real
    writer and is read back with ``csv.reader`` (not the catalog's DictReader); the sort orders
    are hand-derived from the authored values below."""
    from pathlib import Path

    from tit.opt.ex.results import build_csv_rows

    pm, _ = history
    directory = Path(pm.project_dir) / "ex" / "run"
    directory.mkdir(parents=True)
    # (TImax_ROI, Focality, HFpeak_Focality); ex-1 has no carrier metric (empty cells).
    authored = [(1.2, 2.0, 1.5), (0.9, 3.0, None), (1.5, 1.0, 0.8)]
    results = {}
    for index, (peak, focality, carrier) in enumerate(authored):
        data = {
            "t_TImax_ROI": peak,
            "t_TImean_ROI": 0.4,
            "t_TImean_GM": 0.2,
            "t_Focality": focality,
            "current_ch1_mA": 1.0,
            "current_ch2_mA": 1.0,
        }
        if carrier is not None:
            data |= {
                "t_HFpeak_Focality": carrier,
                "t_TI_Selectivity": focality / carrier,
            }
        results[f"TI_field_E{index}_E9_and_E7_E8_I1-1.0mA_I2-1.0mA.msh"] = data
    rows, *_ = build_csv_rows(results, "t")
    with (directory / "final_output.csv").open("w", newline="") as stream:
        csv.writer(stream).writerows(rows)
    (directory / "run_config.json").write_text(
        json.dumps(
            {"subject_id": "ernie", "leadfield_hdf": "/x/ernie_leadfield_N.hdf5"}
        )
    )
    with (directory / "final_output.csv").open(newline="") as stream:
        header, *body = list(csv.reader(stream))

    page = catalog.list_candidates(pm, "ernie", "ex", "run", limit=500)
    by_id = {row["id"]: row["csv"] for row in page["candidates"]}
    assert by_id == {
        f"ex-{i}": dict(zip(header, cells)) for i, cells in enumerate(body)
    }
    assert all(list(cells) == header for cells in by_id.values())
    assert by_id["ex-1"]["HFpeak_Focality"] == ""

    def order(sort, descending):
        # One row per page, so the order is the server's sort over all rows, not one page's.
        return [
            catalog.list_candidates(
                pm, "ernie", "ex", "run", offset, 1, sort, descending
            )["candidates"][0]["id"]
            for offset in range(3)
        ]

    assert order("TImax_ROI", False) == ["ex-1", "ex-0", "ex-2"]
    assert order("Focality", True) == ["ex-1", "ex-0", "ex-2"]
    assert order("HFpeak_Focality", True) == ["ex-0", "ex-2", "ex-1"]
    assert order("HFpeak_Focality", False) == ["ex-2", "ex-0", "ex-1"]  # empty last
    assert order("Montage", True) == ["ex-2", "ex-1", "ex-0"]
    with pytest.raises(ValueError, match="Unknown sort"):
        catalog.list_candidates(pm, "ernie", "ex", "run", sort="Not_A_Column")


def test_new_zero_candidate_history_is_not_legacy(history):
    pm, directory = history
    (directory / "candidates.csv").write_text("candidate_id,objective\n")
    page = catalog.list_candidates(pm, "ernie", "flex", "run")
    assert page["candidates"] == []
    assert page["legacy"] is False


def test_old_winner_only_run_remains_legacy(history):
    pm, directory = history
    for path in directory.iterdir():
        path.unlink()
    (directory / "electrode_positions.json").write_text('{"optimized_positions": []}')
    assert catalog.list_candidates(pm, "ernie", "flex", "run")["legacy"] is True


@pytest.mark.parametrize(
    "malformation", ["pose", "shape", "dimensions", "thickness", "reflection"]
)
def test_incomplete_geometry_is_a_validation_error(history, malformation):
    pm, directory = history
    path = directory / "candidate_geometry.jsonl"
    records = [
        json.loads(line) for line in path.read_text().splitlines() if line.endswith("}")
    ]
    cell = records[0]["electrodes"][0][0]
    if malformation == "pose":
        cell["posmat"] = [[1]]
    elif malformation == "reflection":
        for row in cell["posmat"][:3]:
            row[0] *= -1
    elif malformation == "shape":
        cell["shape"] = "triangle"
    else:
        cell[malformation] = [0, float("nan")]
    path.write_text("\n".join(json.dumps(record) for record in records))
    with pytest.raises(ValueError):
        catalog.candidate_detail(pm, "ernie", "flex", "run", "trial-a")


def test_metadata_for_another_subject_is_not_replayed(history):
    pm, directory = history
    path = directory / "candidate_manifest.json"
    manifest = json.loads(path.read_text())
    manifest["config"]["subject_id"] = "other"
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="subject"):
        catalog.list_candidates(pm, "ernie", "flex", "run")


def test_finite_candidates_retain_nonconverged_termination_status(history):
    pm, directory = history
    path = directory / "candidate_manifest.json"
    manifest = json.loads(path.read_text())
    status = {
        "global": {
            "success": False,
            "message": "Maximum iterations exceeded",
            "iterations": 2,
            "evaluations": 30,
        },
        "accepted_stage": "global",
    }
    manifest["optimizer_termination"] = status
    path.write_text(json.dumps(manifest))
    row = catalog.list_candidates(pm, "ernie", "flex", "run")["candidates"][0]
    assert row["optimizer_termination"] == status


@pytest.mark.parametrize(
    "status", [[], {"accepted_stage": "global"}, {"accepted_stage": "invalid"}]
)
def test_malformed_termination_status_is_rejected(history, status):
    pm, directory = history
    path = directory / "candidate_manifest.json"
    manifest = json.loads(path.read_text())
    manifest["optimizer_termination"] = status
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="termination"):
        catalog.list_candidates(pm, "ernie", "flex", "run")


def test_ex_without_leadfield_does_not_invent_eeg_net(history):
    pm, directory = _write_ex_fixture(history)
    (directory / "run_config.json").write_text("{}")
    with pytest.raises(ValueError, match="EEG net"):
        catalog.candidate_detail(pm, "ernie", "ex", "run", "ex-0")


@pytest.mark.parametrize("field,value", [("objective", 999.0), ("current_A", 0.005)])
def test_csv_and_geometry_must_identify_same_evaluation(history, field, value):
    pm, directory = history
    path = directory / "candidate_geometry.jsonl"
    records = [
        json.loads(line) for line in path.read_text().splitlines() if line.endswith("}")
    ]
    target = records[0] if field == "objective" else records[0]["electrodes"][0][0]
    target[field] = value
    path.write_text("\n".join(json.dumps(record) for record in records))
    with pytest.raises(ValueError, match="does not match|do not match"):
        catalog.candidate_detail(pm, "ernie", "flex", "run", "trial-a")


def test_invalid_ex_objective_is_an_error_not_a_replayable_row(history):
    pm, directory = _write_ex_fixture(history)
    path = directory / "final_output.csv"
    with path.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    rows[0]["Composite_Index"] = "nan"
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(ValueError, match="objective"):
        catalog.list_candidates(pm, "ernie", "ex", "run")


def test_nonregular_geometry_is_rejected_without_opening(history):
    pm, directory = history
    path = directory / "candidate_geometry.jsonl"
    path.unlink()
    path.mkdir()
    with pytest.raises(ValueError, match="regular file"):
        catalog.list_candidates(pm, "ernie", "flex", "run")


def test_oversized_csv_field_returns_validation_error(history):
    pm, directory = history
    (directory / "candidates.csv").write_text(
        "candidate_id,objective\n" + "x" * (csv.field_size_limit() + 1) + ",-1\n"
    )
    with pytest.raises(ValueError, match="field limits"):
        catalog.list_candidates(pm, "ernie", "flex", "run")


def _record_mesh_identity(history):
    import hashlib

    pm, directory = history
    mesh_dir = directory.parent.parent / "m2m_ernie"
    mesh_dir.mkdir()
    mesh = mesh_dir / "ernie.msh"
    mesh.write_bytes(b"authored candidate head mesh")
    pm.m2m = lambda subject: mesh_dir
    path = directory / "candidate_manifest.json"
    manifest = json.loads(path.read_text())
    # Source path is provenance, not an instruction to read outside this project.
    manifest["head_mesh_identity"] = {
        "path": "/old/location/ernie.msh",
        "sha256": hashlib.sha256(mesh.read_bytes()).hexdigest(),
    }
    path.write_text(json.dumps(manifest))
    return pm, mesh


def test_mesh_identity_is_carried_to_execution_and_source_path_is_not_opened(
    history, monkeypatch
):
    from tit.config_io import deserialize_config
    from tit.sim.config import SimulationConfig
    from tit.sim import utils

    pm, mesh = _record_mesh_identity(history)
    detail = catalog.candidate_detail(pm, "ernie", "flex", "run", "trial-a")
    config = deserialize_config(SimulationConfig, detail["simulation_config"])
    assert len(config.montages[0].provenance["head_mesh_sha256"]) == 64
    monkeypatch.setattr(utils, "get_path_manager", lambda: pm)
    utils._validate_simulation_inputs(config)
    mesh.write_bytes(b"modified after the simulation form was opened")
    with pytest.raises(ValueError, match="mesh has changed"):
        utils._validate_simulation_inputs(config)


@pytest.mark.parametrize("change", ["modify", "remove"])
def test_replay_refuses_changed_or_missing_recorded_mesh(history, change):
    pm, mesh = _record_mesh_identity(history)
    if change == "modify":
        mesh.write_bytes(b"different mesh")
    else:
        mesh.unlink()
    with pytest.raises(ValueError, match="mesh has changed|mesh is missing"):
        catalog.candidate_detail(pm, "ernie", "flex", "run", "trial-a")


def test_old_history_without_mesh_identity_has_explicit_replay_note(history):
    pm, _ = history
    detail = catalog.candidate_detail(pm, "ernie", "flex", "run", "trial-a")
    assert "cannot be verified" in detail["candidate"]["replay_note"]
    assert (
        detail["simulation_config"]["montages"][0]["provenance"]["head_mesh_identity"]
        == "unavailable in legacy history"
    )


def test_historical_focality_labels_are_not_reinterpreted(history):
    pm, directory = history
    path = directory / "candidate_manifest.json"
    manifest = json.loads(path.read_text())
    manifest["metric_definitions"] = {
        "target_background_ratio": "roi_mean / non_roi_p95"
    }
    path.write_text(json.dumps(manifest))
    candidate = catalog.list_candidates(pm, "ernie", "flex", "run")["candidates"][0]
    assert candidate["metric_labels"]["contrast"] == "roi_mean / non_roi_p95"
    assert candidate["comparison_key"] == "same"


# ── Real runs (2026-12-17): copied from the maintainer's Dataset 000, sub-101 ─────────────────
# tests/data/flex_intensity_only/ = the first 20 rows of flex-search/20261217_093835_784_1
# (goal "mean", observe_background off) with its manifest and those rows' geometry lines;
# tests/data/ex_final_output/ = the first 20 rows of ex-search/20261101_163314 and its
# run_config.json. Expectations are read from those files with csv/json here, never from the
# catalog: the panel was empty because the server's answer for exactly these files was never
# rendered. Reproduce: .venv/bin/python -m pytest tests/test_candidate_catalog.py -q -k real
DATA = Path(__file__).parent / "data"


@pytest.fixture
def real_runs(tmp_path, monkeypatch):
    import shutil

    monkeypatch.setattr("tit.catalog.subject_ids", lambda pm: ["101"])
    shutil.copytree(DATA / "flex_intensity_only", tmp_path / "flex" / "mean-run")
    shutil.copytree(DATA / "ex_final_output", tmp_path / "ex" / "ex-run")
    (tmp_path / "ex" / "empty-run").mkdir()
    return SimpleNamespace(
        project_dir=str(tmp_path),
        flex_search_run=lambda subject, run: tmp_path / "flex" / run,
        ex_search_run=lambda subject, run: tmp_path / "ex" / run,
        m_ex_search_run=lambda subject, run: tmp_path / "mex" / run,
    )


def test_real_intensity_only_flex_run_records_roi_metrics_and_no_non_roi(real_runs):
    history = DATA / "flex_intensity_only" / "candidate_history" / "00"
    with (history / "candidates.csv").open(newline="") as stream:
        recorded = {row["candidate_id"]: row for row in csv.DictReader(stream)}
    page = catalog.list_candidates(real_runs, "101", "flex", "mean-run", limit=500)
    assert page["total"] == len(recorded) == 20
    for row in page["candidates"]:
        metrics, source = row["metrics"], recorded[row["id"]]
        assert metrics["roi_mean"] == float(source["roi_mean"]) > 0
        assert metrics["roi_p99_9"] == float(source["roi_p99_9"]) > 0
        assert metrics["background_mean"] is None
        assert metrics["background_p95"] is None
        assert metrics["contrast"] is None
        # SimNIBS minimizes; for goal "mean" its objective is the negated ROI mean.
        assert row["objective"] == -metrics["roi_mean"]
        assert row["goal"] == "mean"
        # Neutral: names the goal and who minimizes, never the bare goal as if it were the value.
        assert row["objective_label"] == (
            "Optimizer objective (goal: mean; SimNIBS minimizes it)"
        )


def test_positions_put_each_channels_positive_electrode_first(history):
    """The preview names positions E1+/E1-/E2+/E2- by index, so the list orders them as replay
    does (by current sign), whatever order the recorder wrote the two cells in."""
    pm, directory = history
    path = directory / "candidate_geometry.jsonl"
    lines = path.read_text().splitlines()
    record = json.loads(lines[1])
    assert record["candidate_id"] == "trial-b"
    record["electrodes"][
        1
    ].reverse()  # channel 2 now lists its negative electrode first
    lines[1] = json.dumps(record)
    path.write_text("\n".join(lines))
    row = catalog.list_candidates(pm, "ernie", "flex", "run", limit=1)["candidates"][0]
    assert row["id"] == "trial-b"
    # Authored poses: x = 10 * carrier * polarity.
    assert [p[0] for p in row["positions"]] == [10, -10, 20, -20]


def test_real_ex_run_metrics_are_its_csv_numbers(real_runs):
    with (DATA / "ex_final_output" / "final_output.csv").open(newline="") as stream:
        header, *body = list(csv.reader(stream))
    page = catalog.list_candidates(
        real_runs, "101", "ex", "ex-run", sort="Composite_Index", limit=500
    )
    assert page["total"] == len(body) == 20
    metric_columns = [
        c for c in header if c != "Montage" and not c.startswith("Current_")
    ]
    assert metric_columns == [
        "TImax_ROI",
        "TImean_ROI",
        "TImean_GM",
        "Focality",
        "Composite_Index",
        "HFpeak_Focality",
        "TI_Selectivity",
    ]
    for row in page["candidates"]:
        assert row["objective_label"] == "Composite index"
        for column in metric_columns:
            assert math.isfinite(float(row["csv"][column]))
        assert row["metrics"]["contrast"] == float(row["csv"]["Focality"])


def test_an_ex_run_folder_without_results_lists_no_candidates(real_runs):
    page = catalog.list_candidates(real_runs, "101", "ex", "empty-run")
    assert page == {"candidates": [], "total": 0, "legacy": False}
