"""Files written while the multi-threshold flex-search was named "Pareto" still open.

Up to v3.1.3 its job kind was ``flex_pareto`` and its config and ``flex_meta.json`` key
``pareto``. Each test plants a file in that shape, authored here from what v3.1.3 wrote, and
reads it through the door that opens it: job record, rerun, agent proposal, runner config, run
folder. A new request under the former names is refused, and nothing new carries them.

Reproduce: .venv/bin/python -m pytest tests/test_flex_former_names.py -q (2026-12-22)
Deliberately elsewhere: what the sweep computes (tests/test_opt_multi_threshold.py).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from tests.test_flex_report_restarts import _html, _multi_threshold_dir  # noqa: E402
from tests.test_jobs_routes import (  # noqa: E402,F401  (fixtures)
    BEARER,
    _reset_job_manager,
    client,
    project,
    settings,
)
from tests.test_proposals_routes import FLEX, finished, get, job_spec  # noqa: E402

from tit.jobs.spec import utcnow_iso  # noqa: E402

GRID = {"roi_pcts": [80.0], "nonroi_pcts": [20.0, 30.0]}
OLD_CONFIG = {**FLEX, "subject_id": "001", "goal": "focality", "pareto": GRID}
JOB_ID = "0123456789abcdef"


def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


@pytest.fixture()
def old_job(project: Path) -> str:  # noqa: F811
    folder = project / "code" / "ti-toolbox" / "jobs" / JOB_ID
    common = {
        "id": JOB_ID,
        "kind": "flex_pareto",
        "subject_ids": ["001"],
        "created_at": utcnow_iso(),  # an older record would be pruned
    }
    _write(folder / "spec.json", {**common, "config": OLD_CONFIG})
    _write(folder / "status.json", {**common, "state": "succeeded"})
    return JOB_ID


def test_an_old_job_record_lists_opens_and_reruns(
    old_job, client, project  # noqa: F811
):
    listed = client.get("/api/jobs", headers=BEARER).json()
    assert [(j["id"], j["kind"]) for j in listed] == [(old_job, "flex_multi_threshold")]
    spec = client.get(f"/api/jobs/{old_job}", headers=BEARER).json()["spec"]
    assert spec["kind"] == "flex_multi_threshold"
    assert spec["config"]["multi_threshold"] == GRID and "pareto" not in spec["config"]

    # Rerun posts the spec it was given (desktop jobs-rail/api.ts).
    rerun = client.post("/api/jobs", headers=BEARER, json=spec)
    assert rerun.status_code in (200, 201), rerun.text
    assert "pareto" not in json.dumps(job_spec(project, rerun.json()["id"]))


def test_a_new_job_under_the_former_kind_or_key_is_refused(client):  # noqa: F811
    for kind in ("flex_pareto", "flex_multi_threshold"):
        body = {"kind": kind, "config": OLD_CONFIG, "subject_ids": ["001"]}
        refused = client.post("/api/jobs", headers=BEARER, json=body)
        assert refused.status_code == 422 and "pareto" in refused.text


def test_a_pending_old_proposal_opens_and_runs_under_the_new_names(
    client, project  # noqa: F811
):
    step = {
        "id": "sweep",
        "kind": "flex_multi_threshold",
        "config": {**FLEX, "goal": "focality", "multi_threshold": GRID},
        "subject_ids": ["001"],
    }
    body = {"title": "Sweep", "steps": [step]}
    created = client.post("/api/proposals", headers=BEARER, json=body)
    assert created.status_code == 201, created.text
    pid = created.json()["id"]
    path = project / "code" / "ti-toolbox" / "proposals" / f"{pid}.json"
    # The two names are all that differs from the record v3.1.3 stored.
    old = path.read_text().replace("flex_multi_threshold", "flex_pareto")
    old = old.replace('"multi_threshold"', '"pareto"')
    assert "flex_pareto" in old and '"pareto"' in old
    path.write_text(old)

    seen = get(client, pid)
    for steps in (seen["steps"], seen["proposed_steps"]):
        assert steps[0]["kind"] == "flex_multi_threshold"
        assert steps[0]["config"]["multi_threshold"] == GRID
    assert not seen["edited"]
    approved = client.post(f"/api/proposals/{pid}/approve", headers=BEARER)
    assert approved.status_code == 200, approved.text
    [job_id] = finished(client, pid)["steps"][0]["job_ids"]
    assert job_spec(project, job_id)["kind"] == "flex_multi_threshold"
    assert "pareto" not in path.read_text()


def test_a_saved_runner_config_opens_and_is_written_back_under_the_new_names():
    from tit.config_io import deserialize_config, serialize_config
    from tit.opt.config import FlexConfig

    config = deserialize_config(FlexConfig, {**OLD_CONFIG, "mode": "flex_pareto"})
    assert config.mode is FlexConfig.Mode.FLEX_MULTI_THRESHOLD
    assert config.multi_threshold == FlexConfig.MultiThresholdConfig(**GRID)
    assert "pareto" not in json.dumps(serialize_config(config))


def test_an_old_sweep_folder_opens_and_reports_its_sweep(tmp_path):
    from tit.opt.flex.manifest import read_manifest

    run = _multi_threshold_dir(tmp_path)
    page = _html(run)
    meta = json.loads((run / "flex_meta.json").read_text())
    sweep = meta.pop("multi_threshold")
    (run / "flex_meta.json").write_text(json.dumps({**meta, "pareto": sweep}))

    assert read_manifest(str(run)) == {**meta, "multi_threshold": sweep}
    old_page = _html(run)
    assert "done (promoted)" in page and "done (promoted)" in old_page
    assert "pareto" not in old_page.lower()


def test_the_generated_contract_has_no_former_name():
    root = Path(__file__).resolve().parents[1] / "contracts" / "generated"
    for name in ("config.schema.json", "openapi.json"):
        assert "pareto" not in (root / name).read_text().lower(), name
