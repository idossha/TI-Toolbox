"""HTTP + WebSocket tests for ``/api/jobs*`` and ``/ws/jobs``.

Uses a real :class:`~tit.jobs.manager.JobManager` (fake-runner-backed, per
``tests/test_jobs_manager.py``) wired into the app via ``tit.jobs.bootstrap`` — these are true
end-to-end tests of the route <-> manager wiring, not mocks.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402
from starlette.websockets import WebSocketDisconnect  # noqa: E402

from tit.jobs import bootstrap  # noqa: E402
from tit.jobs.manager import JobManager  # noqa: E402
from tit.jobs.spec import Cost  # noqa: E402
from tit.paths import get_path_manager  # noqa: E402
from tit.server.app import create_app  # noqa: E402
from tit.server.settings import ServerSettings  # noqa: E402

TOKEN = "test-token-jobs"
BASE = "http://127.0.0.1:8765"
BEARER = {"Authorization": f"Bearer {TOKEN}"}
WS = "ws://127.0.0.1:8765/ws/jobs"
FAKE_RUNNER = os.path.join(os.path.dirname(__file__), "fake_runner.py")


def _fake_command_for(kind, config, spec_path):
    return [sys.executable, FAKE_RUNNER, spec_path]


def wait_until(predicate, timeout=10.0, interval=0.02):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        last = predicate()
        if last:
            return last
        time.sleep(interval)
    raise AssertionError(f"condition not met within {timeout}s (last: {last!r})")


@pytest.fixture(autouse=True)
def _reset_job_manager():
    yield
    bootstrap.reset_manager()


def seed_head_model(
    project: Path, subject_id: str, electrodes=("E1", "E2", "E3", "E4")
) -> None:
    """The inputs `tit.jobs.preflight` requires of a `sim` job: m2m folder, head mesh, EEG net.

    Submission now refuses a job whose inputs are not on disk (422 "Missing inputs"), so the
    subjects these tests submit for need a head model, even though the fake runner never reads it.
    """
    pm = get_path_manager(str(project))
    m2m = Path(pm.m2m(subject_id))
    m2m.mkdir(parents=True, exist_ok=True)
    (m2m / f"{subject_id}.msh").write_bytes(b"")
    eeg = Path(pm.eeg_positions(subject_id))
    eeg.mkdir(parents=True, exist_ok=True)
    # 10 mm apart: closer than 2 mm is a collapsed net, which preflight refuses.
    rows = "".join(
        f"Electrode,{10 * i},0,0,{name}\n" for i, name in enumerate(electrodes)
    )
    (eeg / "GSN-HydroCel-185.csv").write_text(rows)


def seed_t1w_source(project: Path, subject_id: str) -> None:
    """T1w DICOMs waiting in sourcedata: what a pre job's conversion turns into the T1w charm
    reads. Without a source, conversion produces nothing and submission refuses charm.
    """
    folder = project / "sourcedata" / f"sub-{subject_id}" / "T1w" / "dicom"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "IM0001.dcm").write_bytes(b"\0" * 128 + b"DICM")


@pytest.fixture()
def project(tmp_path: Path) -> Path:
    for subject_id in ("001", "002", "003", "ernie"):
        seed_head_model(tmp_path, subject_id)
    return tmp_path


@pytest.fixture()
def settings(project: Path) -> ServerSettings:
    return ServerSettings(project_dir=str(project), token=TOKEN)


@pytest.fixture()
def client(project: Path, settings: ServerSettings, monkeypatch) -> TestClient:
    # Match the fixed test budget, independently of this machine or saved user preferences.
    monkeypatch.setattr("tit.surfer_settings.available_threads", lambda: 8)
    monkeypatch.setattr(
        "tit.surfer_settings.settings_path", lambda: project / "preferences.json"
    )
    get_path_manager(str(project))
    manager = JobManager(
        str(project),
        runner_cwd=str(project),
        poll_interval=0.05,
        budget=Cost(cpus=8, mem_gb=64),
        command_for=_fake_command_for,
    )
    manager.start()
    bootstrap.set_manager_for_testing(manager)
    return TestClient(create_app(settings), base_url=BASE)


# ---------------------------------------------------------------------------------------------
# submit / list / get / events / log
# ---------------------------------------------------------------------------------------------


def test_job_detail_top_level_shape_is_exactly_the_contract(
    client: TestClient, project: Path
) -> None:
    """FX2 / s2-notes item 3: ``GET /api/jobs/{id}`` is the one job route whose body is *not* a
    bare ``JobStatus`` -- it wraps it (``{spec, status, artifacts}``, ``JobDetail`` in
    ``contracts/openapi.yaml``), while the list route and every submit/cancel/force
    response are flat. A client that reads ``state`` off the top level here gets ``undefined``
    and a 200, i.e. a poll that never resolves (the exact bug in Level B's own helper). Pinned
    against the contract itself, so flattening the route would fail here rather than in a UI
    timeout."""
    yaml = pytest.importorskip("yaml")

    contract = yaml.safe_load(
        (Path(__file__).resolve().parents[1] / "contracts" / "openapi.yaml").read_text()
    )
    detail_schema = contract["components"]["schemas"]["JobDetail"]
    required = detail_schema["required"]
    assert set(required) == {
        "spec",
        "status",
        "artifacts",
    }  # the contract itself, unchanged
    # ...plus the one optional property, the output folder (tests/test_job_output_dir.py).
    assert set(detail_schema["properties"]) - set(required) == {"output_dir"}

    job_id = client.post(
        "/api/jobs",
        headers=BEARER,
        json={
            "kind": "tools",
            "config": {"__fake": {"duration_s": 0.05}},
            "subject_ids": ["001"],
        },
    ).json()["id"]
    detail = client.get(f"/api/jobs/{job_id}", headers=BEARER).json()

    assert set(detail) == set(detail_schema["properties"])
    assert "state" not in detail and detail["status"]["state"] in (
        "queued",
        "running",
        "succeeded",
    )
    assert detail["status"]["id"] == job_id
    assert detail["spec"]["kind"] == "tools"
    # ...and each half carries its own contract-required properties.
    for key in ("spec", "status"):
        schema = contract["components"]["schemas"][
            "JobSpec" if key == "spec" else "JobStatus"
        ]
        assert not set(schema["required"]) - set(detail[key]), key


def test_submit_list_get(client: TestClient, project: Path) -> None:
    r = client.post(
        "/api/jobs",
        headers=BEARER,
        json={
            "kind": "tools",
            "config": {"__fake": {"duration_s": 0.1}},
            "subject_ids": ["001"],
        },
    )
    assert r.status_code == 201
    body = r.json()
    assert body["state"] == "queued"
    job_id = body["id"]

    listed = client.get("/api/jobs", headers=BEARER).json()
    assert any(j["id"] == job_id for j in listed)

    filtered = client.get("/api/jobs", params={"subject": "001"}, headers=BEARER).json()
    assert any(j["id"] == job_id for j in filtered)
    empty = client.get("/api/jobs", params={"subject": "999"}, headers=BEARER).json()
    assert not any(j["id"] == job_id for j in empty)

    def _succeeded():
        detail = client.get(f"/api/jobs/{job_id}", headers=BEARER).json()
        return detail if detail["status"]["state"] == "succeeded" else None

    detail = wait_until(_succeeded)
    assert detail["spec"]["kind"] == "tools"
    assert detail["artifacts"] == []
    # ra_13 finding #6: the route serves a real log_path end to end, not a client-reconstructed
    # one -- and GET /api/jobs (list) carries it too, not just the per-job detail route.
    from tit.jobs.registry import stdout_path

    assert detail["status"]["log_path"] == stdout_path(str(project), job_id)
    assert any(j["log_path"] == detail["status"]["log_path"] for j in listed)

    events = client.get(f"/api/jobs/{job_id}/events", headers=BEARER).json()
    assert any(e["type"] == "exit" for e in events)
    since = client.get(
        f"/api/jobs/{job_id}/events", params={"since": len(events)}, headers=BEARER
    ).json()
    assert since == []

    log = client.get(f"/api/jobs/{job_id}/log", headers=BEARER)
    assert log.status_code == 200
    assert "fake_runner" in log.text


def test_submit_validation_errors(client: TestClient) -> None:
    assert (
        client.post("/api/jobs", headers=BEARER, json={"kind": "nope"}).status_code
        == 422
    )
    assert (
        client.post(
            "/api/jobs", headers=BEARER, json={"kind": "tools", "config": "not-a-dict"}
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/jobs",
            headers=BEARER,
            json={"kind": "tools", "config": {}, "subject_ids": "not-a-list"},
        ).status_code
        == 422
    )


def _recorded_creator(project: Path, job_id: str) -> str:
    from tit.jobs.registry import spec_path

    return json.loads(Path(spec_path(str(project), job_id)).read_text())["created_by"]


def allow_agent_submissions(client: TestClient, on: bool = True) -> None:
    """Settings > Project > AI assistant: "Agent may submit without approval"."""
    r = client.put(
        "/api/settings",
        headers=BEARER,
        json={"panels": [], "theme": "system", "agent_auto_submit": on},
    )
    assert r.status_code == 200 and r.json()["agent_auto_submit"] is on, r.text


@pytest.mark.parametrize("route", ["/api/jobs", "/api/jobs/groups"])
def test_an_agent_cannot_submit_until_the_user_allows_it(
    client: TestClient, route: str
) -> None:
    """ARCHITECTURE §6: the setting is off by default, an agent's direct submission is a 403
    naming propose_pipeline, and the app's own submission (no created_by) is unaffected.
    """
    assert (
        client.get("/api/settings", headers=BEARER).json()["agent_auto_submit"] is False
    )
    body = {"kind": "sim", "config": _sim_config("001"), "subject_ids": ["001"]}
    refused = client.post(route, headers=BEARER, json={**body, "created_by": "agent"})
    assert refused.status_code == 403
    assert "propose_pipeline" in refused.json()["detail"]
    assert client.get("/api/jobs", headers=BEARER).json() == []
    assert client.post(route, headers=BEARER, json=body).status_code == 201

    allow_agent_submissions(client)
    # Another montage: the first job may still be queued, and its folder is taken.
    second = _sim_config("001")
    second["montages"] = [{**second["montages"][0], "name": "m2"}]
    allowed = client.post(
        route,
        headers=BEARER,
        json={**body, "config": second, "created_by": "agent", "overwrite": True},
    )
    assert allowed.status_code == 201, allowed.text
    allow_agent_submissions(client, on=False)
    again = client.post(route, headers=BEARER, json={**body, "created_by": "agent"})
    assert again.status_code == 403


def test_submit_records_who_submitted_defaulting_to_gui(
    client: TestClient, project: Path
) -> None:
    """The agent plugin names itself; the app sends nothing and stays "gui" (contract JobSpec)."""
    allow_agent_submissions(client)
    job = {"kind": "tools", "config": {"__fake": {"duration_s": 0.01}}}
    plain = client.post(
        "/api/jobs", headers=BEARER, json={**job, "subject_ids": ["001"]}
    )
    agent = client.post(
        "/api/jobs",
        headers=BEARER,
        json={**job, "subject_ids": ["002"], "created_by": "agent"},
    )
    assert plain.status_code == agent.status_code == 201, (plain.text, agent.text)
    assert _recorded_creator(project, plain.json()["id"]) == "gui"
    assert _recorded_creator(project, agent.json()["id"]) == "agent"
    # The job row carries it too, so the app can badge agent jobs.
    assert agent.json()["created_by"] == "agent" and plain.json()["created_by"] == "gui"


def test_group_records_the_agent_on_every_member(
    client: TestClient, project: Path
) -> None:
    allow_agent_submissions(client)
    seed_t1w_source(project, "001")
    r = client.post(
        "/api/jobs/groups",
        headers=BEARER,
        json={
            "kind": "pre",
            # The page's default would add FastSurfer; the agent's own value wins.
            "config": {"subject_ids": ["001"], "run_fastsurfer": False},
            "subject_ids": ["001"],
            "created_by": "agent",
        },
    )
    assert r.status_code == 201, r.text
    jobs = r.json()["jobs"]
    assert (
        len(jobs) == 2
    )  # DICOM conversion + charm: the Pre-processing page's defaults
    assert {_recorded_creator(project, j["id"]) for j in jobs} == {"agent"}


def _recorded_config(project: Path, job_id: str) -> dict:
    from tit.jobs.registry import spec_path

    return json.loads(Path(spec_path(str(project), job_id)).read_text())["config"]


@pytest.mark.parametrize("route", ["/api/jobs", "/api/jobs/groups"])
def test_an_agents_config_gets_the_run_pages_defaults(
    client: TestClient, project: Path, route: str
) -> None:
    """tit.server.app_defaults: an agent sends only what it chose and runs what the Simulator
    page would (map_to_fsavg off, where SimulationConfig's own default is on); the app's own
    submission, which sends whole configs, is left as sent."""
    allow_agent_submissions(client)
    body = {"kind": "sim", "subject_ids": ["001"], "overwrite": True}
    config = {**_sim_config("001"), "conductivity": "vn"}
    (Path(get_path_manager().m2m("001")) / "DTI_coregT1_tensor.nii.gz").touch()
    agent = client.post(
        route, headers=BEARER, json={**body, "config": config, "created_by": "agent"}
    )
    # Another montage: the agent's job may still be queued, and its folder is taken.
    other = {**config, "montages": [{**config["montages"][0], "name": "m2"}]}
    plain = client.post(route, headers=BEARER, json={**body, "config": other})
    assert agent.status_code == plain.status_code == 201, (agent.text, plain.text)
    agent_id, plain_id = (
        r.json().get("jobs", [r.json()])[0]["id"] for r in (agent, plain)
    )
    filled = _recorded_config(project, agent_id)
    assert filled["map_to_fsavg"] is False and filled["conductivity"] == "vn"
    assert _recorded_config(project, plain_id).get("map_to_fsavg") is not False


@pytest.mark.parametrize("route", ["/api/jobs", "/api/jobs/groups"])
def test_submit_rejects_an_unknown_created_by(client: TestClient, route: str) -> None:
    r = client.post(
        route,
        headers=BEARER,
        json={
            "kind": "sim",
            "config": _sim_config("001"),
            "subject_ids": ["001"],
            "created_by": "root",
        },
    )
    assert r.status_code == 422
    assert "created_by" in r.text


def test_submit_rejects_a_subject_id_that_is_not_one(
    client: TestClient, project: Path
) -> None:
    """RUN-05: a subject id becomes a `sub-<id>` path component in every runner downstream.

    Rejected before persistence — no job record, no spec.json, no scaffolded directory.
    """
    before = client.get("/api/jobs", headers=BEARER).json()
    for bad in ("../../../outside", "001/../../x", "a/b", "..", "", "sub 001", 7, None):
        r = client.post(
            "/api/jobs",
            headers=BEARER,
            json={
                "kind": "tools",
                "config": {"__fake": {"duration_s": 0.01}},
                "subject_ids": [bad],
            },
        )
        assert r.status_code == 422, (bad, r.status_code)
        assert "subject id" in str(r.json()["detail"])
    assert client.get("/api/jobs", headers=BEARER).json() == before
    assert not list(project.glob("sub-*"))
    assert not list(project.glob("../outside"))


def test_submit_group_rejects_a_subject_id_that_is_not_one(client: TestClient) -> None:
    r = client.post(
        "/api/jobs/groups",
        headers=BEARER,
        json={
            "kind": "sim",
            "config": {},
            "subject_ids": ["../../evil"],
        },
    )
    assert r.status_code == 422
    assert "subject id" in str(r.json()["detail"])


def test_submit_keeps_valid_subject_ids_exactly_as_given(client: TestClient) -> None:
    for good in ("001", "ernie", "sub_01", "P_01", "01a"):
        r = client.post(
            "/api/jobs",
            headers=BEARER,
            json={
                "kind": "tools",
                "config": {"__fake": {"duration_s": 0.01}},
                "subject_ids": [good],
            },
        )
        assert r.status_code == 201, (good, r.text)
        assert r.json()["subject_ids"] == [good]


def test_submit_rejects_an_after_naming_an_unknown_job(client: TestClient) -> None:
    """RUN-04 through the route: 422, not a job that ignores its own precondition."""
    r = client.post(
        "/api/jobs",
        headers=BEARER,
        json={
            "kind": "tools",
            "config": {"__fake": {"duration_s": 0.01}},
            "subject_ids": ["001"],
            "after": ["no-such-job"],
        },
    )
    assert r.status_code == 422
    assert "after" in str(r.json()["detail"])


def test_submit_rejects_a_sim_config_the_runner_could_not_deserialise(
    client: TestClient,
) -> None:
    """Regression: this body was accepted, and only died later inside tit/sim/__main__.py with
    `TypeError: SimulationConfig.__init__() missing 2 required positional arguments`."""
    r = client.post(
        "/api/jobs",
        headers=BEARER,
        json={
            "kind": "sim",
            "config": {"__mock_fail": False, "__mock_fast": True},
            "subject_ids": ["ernie"],
        },
    )
    assert r.status_code == 422
    assert "SimulationConfig" in r.json()["detail"]
    # A complete config from the same route still submits.
    ok = client.post(
        "/api/jobs",
        headers=BEARER,
        json={"kind": "sim", "config": _sim_config("001"), "subject_ids": ["001"]},
    )
    assert ok.status_code == 201


def test_submit_rejects_legacy_viewer_kind(client: TestClient) -> None:
    """D3: the "viewer" job kind and its freeview/gmsh launch routes are gone (the embedded
    Tetravox viewer needs no server-side job at all). A client still sending the old
    kind="viewer" shape gets the same generic "unknown kind" 422 as any other invalid kind,
    not a stale 403 pointing at a route that no longer exists."""
    r = client.post(
        "/api/jobs",
        headers=BEARER,
        json={
            "kind": "viewer",
            "config": {"program": "freeview", "args": ["-v", "/x/T1.nii.gz"]},
            "subject_ids": [],
        },
    )
    assert r.status_code == 422
    # And no job was actually created.
    assert client.get("/api/jobs", headers=BEARER).json() == []


def test_get_events_log_unknown_job_404(client: TestClient) -> None:
    assert client.get("/api/jobs/nope", headers=BEARER).status_code == 404
    assert client.get("/api/jobs/nope/events", headers=BEARER).status_code == 404
    assert client.get("/api/jobs/nope/log", headers=BEARER).status_code == 404
    assert client.get("/api/jobs/nope/artifacts", headers=BEARER).status_code == 404


def test_artifacts_route_lists_the_output_folder_from_disk(
    client: TestClient, project: Path
) -> None:
    """The Artifacts tab's source is the folder on disk, not the runner's registered list: a
    runner that registers one file in a folder of four gets all four back, with sizes; a job
    that registered nothing has no folder and no files."""
    out = project / "derivatives" / "SimNIBS" / "sub-001" / "flex-search" / "run_1"
    out.mkdir(parents=True)
    (out / "final_output.csv").write_text("a,b\n1,2\n")
    (out / "roi.tetravox.json").write_text("{}")
    (out / "mesh.msh").write_bytes(b"x" * 300)
    (out / "detailed").mkdir()
    (out / "detailed" / "iter_1.png").write_bytes(b"p")
    r = client.post(
        "/api/jobs",
        headers=BEARER,
        json={
            "kind": "tools",
            "config": {
                "__fake": {"duration_s": 0.05, "artifact": str(out / "mesh.msh")}
            },
            "subject_ids": ["001"],
        },
    )
    job_id = r.json()["id"]
    wait_until(
        lambda: client.get(f"/api/jobs/{job_id}", headers=BEARER).json()["status"][
            "state"
        ]
        == "succeeded"
    )
    body = client.get(f"/api/jobs/{job_id}/artifacts", headers=BEARER).json()
    assert body["folder"] == str(out)
    assert [f["label"] for f in body["files"]] == [
        "detailed/iter_1.png",
        "final_output.csv",
        "mesh.msh",
        "roi.tetravox.json",
    ]
    by_label = {f["label"]: f for f in body["files"]}
    assert (
        by_label["mesh.msh"]["bytes"] == 300 and by_label["mesh.msh"]["kind"] == "mesh"
    )
    assert by_label["roi.tetravox.json"]["kind"] == "scene"
    assert by_label["detailed/iter_1.png"]["kind"] == "image"
    assert all(f["path"].startswith(str(out)) for f in body["files"])

    r = client.post(
        "/api/jobs",
        headers=BEARER,
        json={
            "kind": "tools",
            "config": {"__fake": {"duration_s": 0.05}},
            "subject_ids": ["001"],
        },
    )
    bare = r.json()["id"]
    wait_until(
        lambda: client.get(f"/api/jobs/{bare}", headers=BEARER).json()["status"][
            "state"
        ]
        == "succeeded"
    )
    assert client.get(f"/api/jobs/{bare}/artifacts", headers=BEARER).json() == {
        "folder": None,
        "files": [],
    }


def test_list_filters_by_state_and_kind_validate_enum(client: TestClient) -> None:
    assert (
        client.get("/api/jobs", params={"state": "bogus"}, headers=BEARER).status_code
        == 422
    )
    assert (
        client.get("/api/jobs", params={"kind": "bogus"}, headers=BEARER).status_code
        == 422
    )
    assert (
        client.get("/api/jobs", params={"state": "queued"}, headers=BEARER).status_code
        == 200
    )


# ---------------------------------------------------------------------------------------------
# cancel / force / delete
# ---------------------------------------------------------------------------------------------


def test_delete_flow(client: TestClient) -> None:
    submitted = client.post(
        "/api/jobs",
        headers=BEARER,
        json={
            "kind": "tools",
            "config": {"__fake": {"duration_s": 0.05}},
            "subject_ids": [],
        },
    ).json()
    job_id = submitted["id"]

    def _succeeded():
        s = client.get(f"/api/jobs/{job_id}", headers=BEARER).json()["status"]
        return s if s["state"] == "succeeded" else None

    wait_until(_succeeded)

    assert client.delete(f"/api/jobs/{job_id}", headers=BEARER).status_code == 204
    assert client.get(f"/api/jobs/{job_id}", headers=BEARER).status_code == 404
    assert client.delete(f"/api/jobs/{job_id}", headers=BEARER).status_code == 404


def test_delete_running_job_conflicts(client: TestClient) -> None:
    submitted = client.post(
        "/api/jobs",
        headers=BEARER,
        json={
            "kind": "tools",
            "config": {"__fake": {"duration_s": 2.0}},
            "subject_ids": [],
        },
    ).json()
    job_id = submitted["id"]

    def _running():
        s = client.get(f"/api/jobs/{job_id}", headers=BEARER).json()["status"]
        return s if s["state"] == "running" else None

    wait_until(_running)
    assert client.delete(f"/api/jobs/{job_id}", headers=BEARER).status_code == 409
    r = client.post(f"/api/jobs/{job_id}/cancel", headers=BEARER)
    assert r.status_code == 200 and r.json()["state"] == "cancelled"
    assert client.delete(f"/api/jobs/{job_id}", headers=BEARER).status_code == 204


def test_force(client: TestClient) -> None:
    assert client.post("/api/jobs/nope/force", headers=BEARER).status_code == 404

    long_job = client.post(
        "/api/jobs",
        headers=BEARER,
        json={
            "kind": "tools",
            "config": {"__fake": {"duration_s": 5.0}},
            "subject_ids": [],
        },
    ).json()

    def _running():
        s = client.get(f"/api/jobs/{long_job['id']}", headers=BEARER).json()["status"]
        return s if s["state"] == "running" else None

    wait_until(_running)
    forced = client.post(f"/api/jobs/{long_job['id']}/force", headers=BEARER)
    assert forced.status_code == 200
    assert forced.json()["state"] == "lost"


def test_cancel_unknown_job_404(client: TestClient) -> None:
    assert client.post("/api/jobs/nope/cancel", headers=BEARER).status_code == 404


# ---------------------------------------------------------------------------------------------
# groups (501 until B3's plans.py exists)
# ---------------------------------------------------------------------------------------------


def test_groups_submits_a_preprocessing_dag(client: TestClient, project: Path) -> None:
    # tit.jobs.plans.plan_preprocessing (B3) landed during Stage 1; PreprocessConfig requires a
    # non-empty subject_ids of its own even though plan_preprocessing takes the batch separately.
    seed_t1w_source(project, "001")
    r = client.post(
        "/api/jobs/groups",
        headers=BEARER,
        json={
            "kind": "pre",
            "config": {
                "subject_ids": ["001"],
                "convert_dicom": True,
                "create_m2m": True,
            },
            "subject_ids": ["001"],
        },
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["group_id"]
    kinds = {j["kind"] for j in body["jobs"]}
    # A report is an attachment of the job that produced it, never a job of its own.
    assert kinds == {"pre"}
    assert len(body["jobs"]) == 2  # G1 (dicom) + G2a (charm)

    def _all_done():
        listed = client.get(
            "/api/jobs", params={"subject": "001"}, headers=BEARER
        ).json()
        ours = [j for j in listed if j["group_id"] == body["group_id"]]
        return (
            ours
            if len(ours) == 2 and all(j["state"] != "queued" for j in ours)
            else None
        )

    # Both stage jobs run through this fixture's fake-runner command builder (like every other
    # test here) -- this only checks the DAG shape (G1 before G2a, one shared group id) and that
    # the group really was handed to the job manager, not real `tit.pre` behaviour.
    wait_until(_all_done)


def test_groups_invalid_config_422(client: TestClient) -> None:
    r = client.post(
        "/api/jobs/groups",
        headers=BEARER,
        json={
            "kind": "pre",
            "config": {},
            "subject_ids": ["001"],
        },
    )
    assert r.status_code == 422
    assert "PreprocessConfig" in r.json()["detail"]


def test_groups_rejects_a_kind_that_is_not_per_subject(client: TestClient) -> None:
    """R3 generalized groups to sim/flex/ex/mex, but not to cohort kinds: a group Analyzer run is
    one job over the whole cohort and has no per-subject cap, so ``analyzer`` is still a 422.
    """
    r = client.post(
        "/api/jobs/groups",
        headers=BEARER,
        json={
            "kind": "analyzer",
            "config": {},
            "subject_ids": ["001"],
        },
    )
    assert r.status_code == 422
    assert "job group" in r.json()["detail"]


# ---------------------------------------------------------------------------------------------
# generic per-subject groups (R3): sim / flex / ex / mex
# ---------------------------------------------------------------------------------------------


def _sim_config(subject_id: str) -> dict:
    return {
        "subject_id": subject_id,
        "montages": [
            {
                "_type": "Montage",
                "name": "m1",
                "mode": "net",
                "electrode_pairs": [["E1", "E2"], ["E3", "E4"]],
                "eeg_net": "GSN-HydroCel-185.csv",
            }
        ],
    }


@pytest.mark.parametrize(
    "route,kind,config",
    [
        ("/api/jobs", "sim", _sim_config("002")),
        ("/api/jobs", "pre", {"subject_ids": ["002"], "create_m2m": True}),
        ("/api/jobs/groups", "pre", {"subject_ids": ["002"], "create_m2m": True}),
    ],
)
def test_the_body_and_the_config_name_the_same_subjects(
    client: TestClient, route: str, kind: str, config: dict
) -> None:
    """The job record and its locks name the body's subjects; the runner reads the config's.
    Before, a body naming 001 with a config naming 002 was queued: locks and record said 001
    while the runner processed 002."""
    r = client.post(
        route,
        headers=BEARER,
        json={"kind": kind, "config": config, "subject_ids": ["001"]},
    )
    assert r.status_code == 422, r.text
    assert "do not match" in r.json()["detail"] and "002" in r.json()["detail"]
    assert client.get("/api/jobs", headers=BEARER).json() == []


def test_sim_group_is_one_job_per_subject_with_isolated_configs(
    client: TestClient,
) -> None:
    """R3 gate: two subjects -> two group members, each carrying exactly its own subject id --
    even though the request sent one template config naming only the first subject."""
    r = client.post(
        "/api/jobs/groups",
        headers=BEARER,
        json={
            "kind": "sim",
            "config": _sim_config("001"),
            "subject_ids": ["001", "002"],
            "tags": ["sim-batch"],
        },
    )
    assert r.status_code == 201, r.text
    body = r.json()
    jobs = body["jobs"]
    assert [j["kind"] for j in jobs] == ["sim", "sim"]
    assert {j["group_id"] for j in jobs} == {body["group_id"]}
    assert [j["subject_ids"] for j in jobs] == [["001"], ["002"]]

    for job, subject in zip(jobs, ["001", "002"]):
        detail = client.get(f"/api/jobs/{job['id']}", headers=BEARER).json()
        config = detail["spec"]["config"]
        assert config["subject_id"] == subject
        # No other subject's id may appear anywhere in the generated config.
        other = "002" if subject == "001" else "001"
        assert other not in json.dumps(config)


def test_sim_group_takes_per_subject_configs(client: TestClient) -> None:
    """A page whose config depends on the subject (ROI resolved per subject, a leadfield path)
    sends one `subject_configs` entry per job instead of one template."""
    a = _sim_config("ignored")
    a["montages"][0]["name"] = "left"
    b = _sim_config("ignored")
    b["montages"][0]["name"] = "right"
    r = client.post(
        "/api/jobs/groups",
        headers=BEARER,
        json={
            "kind": "sim",
            "config": _sim_config("001"),
            "subject_ids": ["001", "002"],
            "subject_configs": [
                {"subject_id": "001", "config": a},
                {"subject_id": "002", "config": b},
                # One subject may take several jobs (Simulator: one per (subject, montage)).
                {"subject_id": "002", "config": a},
            ],
        },
    )
    assert r.status_code == 201, r.text
    jobs = r.json()["jobs"]
    assert [j["subject_ids"][0] for j in jobs] == ["001", "002", "002"]
    names = []
    for job in jobs:
        detail = client.get(f"/api/jobs/{job['id']}", headers=BEARER).json()
        assert detail["spec"]["config"]["subject_id"] == job["subject_ids"][0]
        names.append(detail["spec"]["config"]["montages"][0]["name"])
    assert names == ["left", "right", "left"]


def test_sim_group_rejects_unknown_subject_in_subject_configs(
    client: TestClient,
) -> None:
    r = client.post(
        "/api/jobs/groups",
        headers=BEARER,
        json={
            "kind": "sim",
            "config": _sim_config("001"),
            "subject_ids": ["001"],
            "subject_configs": [{"subject_id": "999", "config": _sim_config("999")}],
        },
    )
    assert r.status_code == 422
    assert "999" in r.json()["detail"]


def test_sim_group_invalid_config_is_422(client: TestClient) -> None:
    r = client.post(
        "/api/jobs/groups",
        headers=BEARER,
        json={
            "kind": "sim",
            "config": {"subject_id": "001", "montages": [], "conductivity": "nope"},
            "subject_ids": ["001"],
        },
    )
    assert r.status_code == 422


@pytest.mark.parametrize("stale_field", [{}, {"parallel_subjects": 2}])
def test_a_group_runs_one_member_at_a_time(
    client: TestClient, stale_field: dict
) -> None:
    """One job per product (DECISIONS 2026-09-22): the whole group is created queued in one
    request and the scheduler never has two Simulator members `running`. A `parallel_subjects`
    from an older client is ignored, not a 422 and not a cap."""
    r = client.post(
        "/api/jobs/groups",
        headers=BEARER,
        json={
            "kind": "sim",
            # No "__fake" pacing: a group config is a SimulationConfig, and an unknown key is
            # refused (plan_per_subject dropped it before the fake runner ever saw it anyway).
            "config": _sim_config("001"),
            "subject_ids": ["001", "002", "003"],
            **stale_field,
        },
    )
    assert r.status_code == 201, r.text
    group_id = r.json()["group_id"]
    assert len(r.json()["jobs"]) == 3
    assert {j["state"] for j in r.json()["jobs"]} == {"queued"}

    peak = 0
    deadline = time.monotonic() + 20.0
    while time.monotonic() < deadline:
        listed = client.get("/api/jobs", headers=BEARER).json()
        ours = [j for j in listed if j["group_id"] == group_id]
        running = [j for j in ours if j["state"] == "running"]
        peak = max(peak, len(running))
        assert len(running) <= 1, [j["state"] for j in ours]
        if all(j["state"] not in ("queued", "running") for j in ours):
            break
        time.sleep(0.02)
    else:  # pragma: no cover - timing safety net
        raise AssertionError("group did not finish")
    assert peak == 1


# ---------------------------------------------------------------------------------------------
# auth
# ---------------------------------------------------------------------------------------------


def test_jobs_routes_require_auth(client: TestClient) -> None:
    assert client.get("/api/jobs").status_code == 401
    assert client.post("/api/jobs", json={"kind": "tools"}).status_code == 401


# ---------------------------------------------------------------------------------------------
# /ws/jobs
# ---------------------------------------------------------------------------------------------


def test_ws_jobs_receives_status_transitions(client: TestClient) -> None:
    with client.websocket_connect(f"{WS}?token={TOKEN}") as ws:
        submitted = client.post(
            "/api/jobs",
            headers=BEARER,
            json={
                "kind": "tools",
                "config": {"__fake": {"duration_s": 0.1}},
                "subject_ids": [],
            },
        ).json()
        job_id = submitted["id"]

        seen_states = []
        for _ in range(200):
            if "succeeded" in seen_states:
                break
            raw = ws.receive_text()
            msg = json.loads(raw)
            if msg["type"] == "job" and msg["job"]["id"] == job_id:
                seen_states.append(msg["job"]["state"])
        assert "succeeded" in seen_states


def test_ws_jobs_subscribe_streams_events(client: TestClient) -> None:
    submitted = client.post(
        "/api/jobs",
        headers=BEARER,
        json={
            "kind": "tools",
            "config": {"__fake": {"duration_s": 0.2}},
            "subject_ids": [],
        },
    ).json()
    job_id = submitted["id"]

    with client.websocket_connect(f"{WS}?token={TOKEN}") as ws:
        # Unknown ids are ignored without disconnecting or preventing a later valid
        # subscription in the same frame (2026-09-09 traversal regression).
        ws.send_text(json.dumps({"subscribe": {"../outside": 0, job_id: 0}}))
        seen_types = []
        for _ in range(200):
            if "exit" in seen_types:
                break
            raw = ws.receive_text()
            msg = json.loads(raw)
            if msg["type"] == "event" and msg["job_id"] == job_id:
                seen_types.append(msg["event"]["type"])
        assert "exit" in seen_types
        assert "stage" in seen_types

        ws.send_text(json.dumps({"unsubscribe": [job_id]}))


def test_ws_jobs_closes_when_its_sender_fails(client: TestClient, monkeypatch) -> None:
    """A sender that dies (here: serialising a frame raises) closes the socket with 1011.

    Before, the exception was swallowed and the socket stayed open, silent: the client saw no
    more frames and no close, so it never reconnected (G3-7).
    """
    import threading

    def boom(message):
        raise RuntimeError("cannot serialise this frame")

    monkeypatch.setattr("tit.server.routes.ws_jobs.json_finite", boom)
    outcome: dict[str, object] = {}
    with client.websocket_connect(f"{WS}?token={TOKEN}") as ws:

        def read() -> None:
            try:
                outcome["frame"] = ws.receive_text()
            except WebSocketDisconnect as exc:
                outcome["code"] = exc.code

        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        client.post(
            "/api/jobs",
            headers=BEARER,
            json={
                "kind": "tools",
                "config": {"__fake": {"duration_s": 0.1}},
                "subject_ids": [],
            },
        )
        reader.join(timeout=10)
        assert not reader.is_alive(), "the socket stayed open after its sender died"
    assert outcome == {"code": 1011}


def test_ws_jobs_rejects_missing_token(client: TestClient) -> None:
    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect(WS):
            pass
    assert exc.value.code == 4401


def test_ws_jobs_rejects_foreign_origin(client: TestClient) -> None:
    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect(
            f"{WS}?token={TOKEN}", headers={"Origin": "http://evil.example"}
        ):
            pass
    assert exc.value.code == 4403


@pytest.mark.parametrize("group", [False, True])
def test_existing_sim_output_with_explicit_overwrite_is_accepted(
    client, project, group
):
    output = Path(get_path_manager().simulation("002", "m1"))
    output.mkdir(parents=True)
    (output / "previous.txt").write_text("keep")
    body = {
        "kind": "sim",
        "config": _sim_config("002"),
        "subject_ids": ["002"],
        "overwrite": True,
    }
    if group:
        body.update(subject_ids=["001", "002"])
    response = client.post(
        "/api/jobs/groups" if group else "/api/jobs", headers=BEARER, json=body
    )
    assert response.status_code == 201, response.text
    assert (output / "previous.txt").read_text() == "keep"


def test_new_sim_output_with_overwrite_flag_needs_no_unsafe_permission(client):
    response = client.post(
        "/api/jobs",
        headers=BEARER,
        json={
            "kind": "sim",
            "config": _sim_config("001"),
            "subject_ids": ["001"],
            "overwrite": True,
        },
    )
    assert response.status_code == 201, response.text


def test_existing_sim_without_explicit_overwrite_is_rejected(client):
    output = Path(get_path_manager().simulation("001", "m1"))
    output.mkdir(parents=True)
    (output / "previous.txt").write_text("keep")
    response = client.post(
        "/api/jobs",
        headers=BEARER,
        json={"kind": "sim", "config": _sim_config("001"), "subject_ids": ["001"]},
    )
    assert response.status_code == 409
    assert client.get("/api/jobs", headers=BEARER).json() == []


def _leadfield_body(overwrite_flag: bool, config_overwrite: bool = True) -> dict:
    # What the Optimizer's leadfield step sends: the config always asks to compute (`overwrite`
    # true); the request's own `overwrite` is the user's answer to the existing-outputs question.
    return {
        "kind": "leadfield",
        "config": {
            "subject_id": "001",
            "eeg_net": "GSN-HydroCel-185",
            "overwrite": config_overwrite,
        },
        "subject_ids": ["001"],
        "overwrite": overwrite_flag,
    }


def test_a_new_leadfield_is_accepted_without_the_overwrite_answer(client):
    response = client.post("/api/jobs", headers=BEARER, json=_leadfield_body(False))
    assert response.status_code == 201, response.text


def test_an_existing_leadfield_is_never_replaced_without_the_overwrite_answer(
    client, project
):
    from tit.opt.leadfield import leadfield_filename

    existing = Path(get_path_manager().leadfields("001")) / leadfield_filename(
        "001", "GSN-HydroCel-185"
    )
    existing.parent.mkdir(parents=True)
    existing.write_bytes(b"hdf5")

    refused = client.post("/api/jobs", headers=BEARER, json=_leadfield_body(False))
    assert refused.status_code == 409, refused.text
    assert str(existing) in refused.json()["detail"]
    assert client.get("/api/jobs", headers=BEARER).json() == []

    accepted = client.post("/api/jobs", headers=BEARER, json=_leadfield_body(True))
    assert accepted.status_code == 201, accepted.text


def test_an_existing_leadfield_whose_config_keeps_it_needs_no_answer(client, project):
    """A config with `overwrite` false makes the runner skip an existing file: nothing is replaced,
    so nothing is asked (the agent plugin's default submission)."""
    from tit.opt.leadfield import leadfield_filename

    existing = Path(get_path_manager().leadfields("001")) / leadfield_filename(
        "001", "GSN-HydroCel-185"
    )
    existing.parent.mkdir(parents=True)
    existing.write_bytes(b"hdf5")
    response = client.post(
        "/api/jobs", headers=BEARER, json=_leadfield_body(False, config_overwrite=False)
    )
    assert response.status_code == 201, response.text


@pytest.mark.parametrize("route", ["/api/jobs", "/api/jobs/groups"])
def test_a_queued_jobs_output_folder_is_taken(client: TestClient, route: str) -> None:
    """The overwrite check reads the disk, where a queued job has written nothing yet: a second
    job into the same folder (a double-pressed Run) used to be queued and replaced the first's
    results. A queued or running job's folder is taken -- refused whatever `overwrite` says.
    """
    blocker = client.post(
        "/api/jobs",
        headers=BEARER,
        json={
            "kind": "tools",
            "config": {"__fake": {"duration_s": 5.0}},
            "subject_ids": [],
        },
    ).json()
    first = client.post(
        "/api/jobs",
        headers=BEARER,
        json={
            "kind": "sim",
            "config": _sim_config("001"),
            "subject_ids": ["001"],
            "after": [blocker["id"]],
        },
    )
    assert first.status_code == 201, first.text
    body = {"kind": "sim", "subject_ids": ["001"], "overwrite": True}
    again = client.post(
        route, headers=BEARER, json={**body, "config": _sim_config("001")}
    )
    assert again.status_code == 422, again.text
    folder = get_path_manager().simulation("001", "m1")
    assert (
        first.json()["id"] in again.json()["detail"]
        and folder in again.json()["detail"]
    )
    other = _sim_config("001")
    other["montages"] = [{**other["montages"][0], "name": "m2"}]
    assert (
        client.post(route, headers=BEARER, json={**body, "config": other}).status_code
        == 201
    )
    client.post(f"/api/jobs/{blocker['id']}/cancel", headers=BEARER)


def test_a_cancelled_jobs_folder_is_free_again(client: TestClient) -> None:
    """Only a queued or running job takes its folder: once it is cancelled, the same run can be
    queued again (the retry and the replace-and-rerun flows)."""
    blocker = client.post(
        "/api/jobs",
        headers=BEARER,
        json={
            "kind": "tools",
            "config": {"__fake": {"duration_s": 5.0}},
            "subject_ids": [],
        },
    ).json()
    body = {
        "kind": "sim",
        "config": _sim_config("001"),
        "subject_ids": ["001"],
        "after": [blocker["id"]],
    }
    first = client.post("/api/jobs", headers=BEARER, json=body)
    assert first.status_code == 201, first.text
    assert client.post("/api/jobs", headers=BEARER, json=body).status_code == 422
    client.post(f"/api/jobs/{first.json()['id']}/cancel", headers=BEARER)
    again = client.post("/api/jobs", headers=BEARER, json=body)
    assert again.status_code == 201, again.text
    client.post(f"/api/jobs/{blocker['id']}/cancel", headers=BEARER)


def test_overwrite_refusal_names_the_kind_not_simulation(monkeypatch):
    """An analyzer conflict used to read "Simulation outputs already exist" (2026-09-23)."""
    from types import SimpleNamespace

    from fastapi import HTTPException

    from tit.server import overwrite_policy
    from tit.server.routes import plan as plan_route

    receipt = SimpleNamespace(
        jobs=[SimpleNamespace(output_dir="/proj/analysis/roi", will_overwrite=True)]
    )
    monkeypatch.setattr(plan_route, "plan", lambda kind, request: receipt)
    with pytest.raises(HTTPException) as refused:
        overwrite_policy.check_overwrite_permission("analyzer", {}, ["001"])
    assert refused.value.status_code == 409
    assert "Simulation" not in refused.value.detail
    assert "analyzer job" in refused.value.detail
    assert "/proj/analysis/roi" in refused.value.detail


def test_pre_dti_replacement_does_not_confuse_existing_head_with_tensor(client):
    head = Path(get_path_manager().m2m("001"))
    head.mkdir(parents=True, exist_ok=True)
    (head / "001.msh").write_text("keep")
    (head / "T1.nii.gz").write_text("keep")
    # DTI preflight needs QSIPrep output (the tensor is fitted from it).
    qsiprep_dwi = Path(get_path_manager().qsiprep_subject("001")) / "dwi"
    qsiprep_dwi.mkdir(parents=True, exist_ok=True)
    (qsiprep_dwi / "sub-001_space-ACPC_desc-preproc_dwi.nii.gz").write_text("x")
    response = client.post(
        "/api/jobs/groups",
        headers=BEARER,
        json={
            "kind": "pre",
            "config": {
                "subject_ids": ["001"],
                "extract_dti": True,
                "replace_existing_outputs": True,
            },
            "subject_ids": ["001"],
        },
    )
    assert response.status_code == 201, response.text


def test_delete_reports_disk_failure(client, monkeypatch):
    def fail(*args):
        raise PermissionError("read only")

    monkeypatch.setattr(JobManager, "delete", fail)
    response = client.delete("/api/jobs/example", headers=BEARER)
    assert response.status_code == 500
    assert "Could not remove the job from disk" in response.json()["detail"]


def test_ws_backfill_drains_in_order_without_per_event_thread_hops(monkeypatch):
    """A completed job's 1,024 authored lines drain promptly and retain the final line."""
    import asyncio
    import contextlib
    import queue
    from tit.server.routes import ws_jobs as module

    source = queue.Queue()
    for seq in range(1024):
        source.put({"seq": seq, "msg": "final" if seq == 1023 else "evaluation"})
    calls = 0
    original = module.run_in_threadpool

    async def counted(*args, **kwargs):
        nonlocal calls
        calls += 1
        return await original(*args, **kwargs)

    monkeypatch.setattr(module, "run_in_threadpool", counted)

    async def receive():
        output = asyncio.Queue()
        task = asyncio.create_task(module._pump(source, lambda item: item, output))
        try:
            received = [
                await asyncio.wait_for(output.get(), timeout=2) for _ in range(1024)
            ]
            assert [item["seq"] for item in received] == list(range(1024))
            assert received[-1]["msg"] == "final"
            assert (
                calls < 10
            )  # Backlog delivery must not incur 1,024 threadpool handoffs.
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    asyncio.run(receive())


# ---------------------------------------------------------------------------------------------
# missing inputs are refused at submission (tit.jobs.preflight)
# ---------------------------------------------------------------------------------------------


def _voxel_dk40_analysis(subject_id: str = "001") -> dict:
    return {
        "mode": "single",
        "subject_id": subject_id,
        "simulation": "L_Insula",
        "space": "voxel",
        "analysis_type": "cortical",
        "atlas": "DK40",
        "region": "lh.insula",
    }


def test_submit_refuses_a_job_whose_inputs_are_missing_and_creates_no_record(
    client: TestClient, project: Path
) -> None:
    """The real case: analyzer, voxel, cortical DK40, on a subject with no simulation output and
    no FastSurfer parcellation. Every missing input is named with its path and a fix, and no
    job record exists afterwards."""
    pm = get_path_manager()
    r = client.post(
        "/api/jobs",
        headers=BEARER,
        json={
            "kind": "analyzer",
            "config": _voxel_dk40_analysis(),
            "subject_ids": ["001"],
        },
    )
    assert r.status_code == 422, r.text
    body = r.json()
    assert body["detail"] == "Missing inputs"
    paths = [m["expected_path"] for m in body["missing"]]
    assert pm.simulation("001", "L_Insula") in paths
    assert str(Path(pm.fastsurfer_mri("001")) / "aparc.DKTatlas+aseg.deep.mgz") in paths
    assert all(
        {"what", "expected_path", "how_to_fix"} <= set(m) for m in body["missing"]
    )
    assert any("FastSurfer" in m["how_to_fix"] for m in body["missing"])
    assert client.get("/api/jobs", headers=BEARER).json() == []


def test_an_electrode_overlay_tool_job_with_a_missing_config_is_refused_not_queued(
    client: TestClient, project: Path
) -> None:
    """It was accepted and then failed with a FileNotFoundError traceback (smoke row
    tools_electrode_overlay, job 6f516be8f8194e40); it is now the same 422 as every kind.
    """
    record = project / "derivatives" / "SimNIBS" / "sub-001" / "Simulations"
    record = record / "gone" / "documentation" / "config.json"
    reference = (
        project / "derivatives" / "SimNIBS" / "sub-001" / "m2m_001" / "T1.nii.gz"
    )
    reference.parent.mkdir(parents=True, exist_ok=True)
    reference.write_bytes(b"nii")
    body = {
        "kind": "tools",
        "config": {
            "module": "tit.tools.electrode_overlay",
            "args": [str(record), str(reference), str(project / "overlay.nii")],
        },
        "subject_ids": [],
    }
    r = client.post("/api/jobs", headers=BEARER, json=body)
    assert r.status_code == 422, r.text
    assert r.json()["detail"] == "Missing inputs"
    assert [m["expected_path"] for m in r.json()["missing"]] == [str(record)]
    assert client.get("/api/jobs", headers=BEARER).json() == []

    record.parent.mkdir(parents=True)
    record.write_text("{}")
    assert client.post("/api/jobs", headers=BEARER, json=body).status_code == 201


def test_group_submission_is_refused_when_one_subject_lacks_an_input(
    client: TestClient,
) -> None:
    pm = get_path_manager()
    r = client.post(
        "/api/jobs/groups",
        headers=BEARER,
        json={
            "kind": "sim",
            "config": _sim_config("001"),
            "subject_ids": ["001", "no-head"],
        },
    )
    assert r.status_code == 422, r.text
    assert r.json()["detail"] == "Missing inputs"
    assert [m["expected_path"] for m in r.json()["missing"]] == [pm.m2m("no-head")]
    assert client.get("/api/jobs", headers=BEARER).json() == []


def test_preflight_route_reports_without_submitting(
    client: TestClient, project: Path
) -> None:
    pm = get_path_manager()
    body = {
        "kind": "analyzer",
        "config": _voxel_dk40_analysis(),
        "subject_ids": ["001"],
    }
    r = client.post("/api/jobs/preflight", headers=BEARER, json=body)
    assert r.status_code == 200
    assert pm.simulation("001", "L_Insula") in [
        m["expected_path"] for m in r.json()["missing"]
    ]
    assert client.get("/api/jobs", headers=BEARER).json() == []
    ok = client.post(
        "/api/jobs/preflight",
        headers=BEARER,
        json={"kind": "sim", "config": _sim_config("001"), "subject_ids": ["001"]},
    )
    assert ok.json() == {"missing": []}
    bad = client.post(
        "/api/jobs/preflight", headers=BEARER, json={"kind": "nope", "config": {}}
    )
    assert bad.status_code == 422
