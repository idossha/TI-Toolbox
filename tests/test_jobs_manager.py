"""Integration tests: JobManager driving real (fake) subprocesses end to end.

Each test builds its own :class:`~tit.jobs.manager.JobManager` pointed at a fresh ``tmp_path``,
with the command builder swapped for one that always runs ``tests/fake_runner.py`` regardless of
kind — so these exercise the real scheduler tick, real subprocess spawn/wait/cancel, and the real
lock directory, without needing any of the nine science runners to exist.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import time

import psutil
import pytest

from tit.jobs import locks
from tit.jobs.kinds import may_spawn_docker_siblings
from tit.jobs.manager import JobManager
from tit.jobs.registry import events_path, stdout_path
from tit.jobs.spec import Cost

FAKE_RUNNER = os.path.join(os.path.dirname(__file__), "fake_runner.py")


def _fake_command_for(kind, config, spec_path):
    return [sys.executable, FAKE_RUNNER, spec_path]


def make_manager(
    tmp_path, *, budget: Cost | None = None, poll_interval: float = 0.05
) -> JobManager:
    manager = JobManager(
        str(tmp_path),
        runner_cwd=str(tmp_path),
        poll_interval=poll_interval,
        budget=budget or Cost(cpus=8, mem_gb=64),
        command_for=_fake_command_for,
    )
    manager.start()
    return manager


def wait_until(predicate, timeout=10.0, interval=0.02):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        last = predicate()
        if last:
            return last
        time.sleep(interval)
    raise AssertionError(f"condition not met within {timeout}s (last value: {last!r})")


@pytest.fixture(autouse=True)
def isolated_resource_preferences(tmp_path, monkeypatch):
    # These managers have an eight-CPU test budget; host/user settings must not
    # reserve more CPUs than that and leave fake preprocessing jobs queued forever.
    monkeypatch.setattr("tit.surfer_settings.available_threads", lambda: 8)
    monkeypatch.setattr(
        "tit.surfer_settings.settings_path", lambda: tmp_path / "preferences.json"
    )


@pytest.fixture()
def manager(tmp_path):
    m = make_manager(tmp_path)
    yield m
    m.shutdown()


# ---------------------------------------------------------------------------------------------
# happy path / failure
# ---------------------------------------------------------------------------------------------


def test_submit_runs_and_succeeds(manager):
    status = manager.submit(
        "tools",
        {"__fake": {"stages": ["a", "b"], "duration_s": 0.1, "artifact": "/x/out.txt"}},
        ["001"],
    )
    assert status["state"] == "queued"
    final = wait_until(
        lambda: (lambda s: s if s["state"] in ("succeeded", "failed") else None)(
            manager.get(status["id"])
        )
    )
    assert final["state"] == "succeeded"
    assert final["exit_code"] == 0
    assert final["started_at"] is not None and final["finished_at"] is not None
    assert final["artifacts"] == [{"path": "/x/out.txt", "kind": "txt"}]
    assert final["progress"]["stage"] == "b"
    # ra_13 finding #6: JobStatus.log_path, derived by the manager from its own registry rather
    # than reconstructed client-side (pages/jobs/JobDetailDrawer.tsx used to do exactly that).
    from tit.jobs.registry import stdout_path

    assert final["log_path"] == stdout_path(manager.project_dir, status["id"])
    assert os.path.isfile(final["log_path"])

    events = manager.get_events(status["id"])
    types = [e["type"] for e in events]
    assert types[:2] == ["stage", "log"]
    assert "result" in types and "exit" in types
    # seq is dense and starts at 0
    assert [e["seq"] for e in events] == list(range(len(events)))

    log = manager.get_log(status["id"])
    assert "fake_runner: starting kind=tools" in log


@pytest.mark.parametrize("job_id", ["unregistered", "../outside", "/outside"])
def test_event_subscription_rejects_unknown_ids_before_open(
    tmp_path, monkeypatch, job_id
):
    """2026-09-09: unknown WS keys must never open a file, even inside the store.

    Authored adversarial IDs cover missing jobs, relative traversal and absolute paths.
    Run: python3 -m pytest tests/test_jobs_manager.py -k event_subscription -q.
    Actual registered-job backfill is exercised separately below.
    """
    manager = JobManager(str(tmp_path), budget=Cost(cpus=1, mem_gb=1))
    opened = []

    def refuse_open(path, *args, **kwargs):
        opened.append(path)
        raise OSError("filesystem access must not precede registration checking")

    monkeypatch.setattr("builtins.open", refuse_open)
    with pytest.raises(ValueError, match="unknown job"):
        manager.subscribe_events(job_id)
    assert opened == []


@pytest.mark.parametrize("state", ["queued", "succeeded"])
def test_event_subscription_backfills_registered_jobs(tmp_path, state):
    """Authored JSONL makes sequence filtering observable without running a science job."""
    manager = JobManager(str(tmp_path), budget=Cost(cpus=1, mem_gb=1))
    submitted = manager.submit("tools", {}, [])
    job_id = submitted["id"]
    manager._status[job_id].state = state
    # Write literal input independently of the product's event writer/path helper.
    path = tmp_path / "code" / "ti-toolbox" / "jobs" / job_id / "events.jsonl"
    path.write_text(
        '{"type":"log","message":"first"}\n' '{"type":"log","message":"second"}\n',
        encoding="utf-8",
    )
    subscription = manager.subscribe_events(job_id, since=1)
    assert subscription.get_nowait() == {"type": "log", "message": "second", "seq": 1}
    assert subscription.empty()
    manager.unsubscribe_events(job_id, subscription)


def test_runner_config_rejects_outward_metadata_symlink(tmp_path):
    """An existing metadata link cannot choose where runner config is persisted."""
    project = tmp_path / "project"
    project.mkdir()
    manager = JobManager(str(project), budget=Cost(cpus=1, mem_gb=1))
    submitted = manager.submit("sim", {}, [])
    job_id = submitted["id"]
    outside = tmp_path / "config.json"
    outside.write_text("outside sentinel")
    target = project / "code" / "ti-toolbox" / "jobs" / job_id / "config.json"
    target.symlink_to(outside)
    with pytest.raises(PermissionError):
        manager._runner_config_path(manager._specs[job_id])
    assert outside.read_text() == "outside sentinel"


def test_runner_config_replaces_in_project_metadata_alias(tmp_path):
    """Atomic config replacement must preserve a final alias's existing target bytes."""
    manager = JobManager(str(tmp_path), budget=Cost(cpus=1, mem_gb=1))
    submitted = manager.submit("sim", {}, [])
    job_id = submitted["id"]
    target = tmp_path / "keep.json"
    target.write_text("keep me")
    alias = tmp_path / "code" / "ti-toolbox" / "jobs" / job_id / "config.json"
    alias.symlink_to(target)
    manager._runner_config_path(manager._specs[job_id])
    assert target.read_text() == "keep me"
    assert not alias.is_symlink()


def test_submit_failure_records_exit_code_and_error(manager):
    status = manager.submit(
        "tools", {"__fake": {"duration_s": 0.05, "fail": True, "exit_code": 3}}, []
    )
    final = wait_until(
        lambda: (lambda s: s if s["state"] == "failed" else None)(
            manager.get(status["id"])
        )
    )
    assert final["exit_code"] == 3
    assert final["error"]["type"] == "runner_failed"
    assert "3" in final["error"]["message"]


def test_unknown_kind_rejected_at_submit(manager):
    with pytest.raises(ValueError):
        manager.submit("not_a_real_kind", {}, [])


def test_disallowed_kind_fails_with_kind_error_at_admit_time(tmp_path):
    """ra_13 finding #14: a kind that passes JOB_KINDS at submit() (it's a real, known kind)
    but that the *real* ``tit.jobs.kinds.command_for`` refuses -- the ``tools`` allowlist
    (ra_14 finding #2) is exactly such a case -- surfaces as a "failed" job with
    ``error.type == "kind_error"``, not a raised exception or a wedged "queued" job. Uses the
    real ``kinds.command_for`` (not this file's fake-runner override) since the point is what
    the real admit path does when it raises.
    """
    manager = JobManager(
        str(tmp_path),
        runner_cwd=str(tmp_path),
        poll_interval=0.05,
        budget=Cost(cpus=8, mem_gb=64),
    )
    manager.start()
    try:
        status = manager.submit("tools", {"module": "os"}, [])
        final = wait_until(
            lambda: (lambda s: s if s["state"] == "failed" else None)(
                manager.get(status["id"])
            )
        )
        assert final["error"]["type"] == "kind_error"
        assert "not an allowed tit.tools module" in final["error"]["message"]
    finally:
        manager.shutdown()


def test_list_and_get_detail(manager):
    status = manager.submit(
        "tools", {"__fake": {"duration_s": 0.05}}, ["001"], tags=["t1"]
    )
    wait_until(
        lambda: (lambda s: s if s["state"] == "succeeded" else None)(
            manager.get(status["id"])
        )
    )
    listed = manager.list_jobs(subject="001")
    assert any(j["id"] == status["id"] for j in listed)
    detail = manager.get_detail(status["id"])
    assert detail["spec"]["tags"] == ["t1"]
    assert detail["status"]["id"] == status["id"]
    assert detail["artifacts"] == detail["status"]["artifacts"]
    assert manager.get_detail("nope") is None


def test_delete_requires_terminal_state(manager):
    # 0.2s is plenty to observe "not_terminal" below before the job finishes (ra_11 finding #10
    # -- this was 1.0s, dominating a large slice of the file's real wall-clock time for no
    # correctness benefit).
    status = manager.submit("tools", {"__fake": {"duration_s": 0.2}}, [])
    assert manager.delete(status["id"]) == "not_terminal"
    wait_until(
        lambda: (lambda s: s if s["state"] == "succeeded" else None)(
            manager.get(status["id"])
        )
    )
    assert manager.delete(status["id"]) == "deleted"
    assert manager.get(status["id"]) is None
    assert manager.delete(status["id"]) == "not_found"


# ---------------------------------------------------------------------------------------------
# dependencies
# ---------------------------------------------------------------------------------------------


def test_after_dependency_waits_then_runs(manager):
    first = manager.submit("tools", {"__fake": {"duration_s": 0.3}}, [])
    second = manager.submit(
        "tools", {"__fake": {"duration_s": 0.05}}, [], after=[first["id"]]
    )

    waiting = wait_until(
        lambda: (lambda s: s if s["waiting_on"] else None)(manager.get(second["id"]))
    )
    assert waiting["state"] == "queued"
    assert waiting["waiting_on"] == [{"key": "after", "job_id": first["id"]}]

    wait_until(
        lambda: (lambda s: s if s["state"] == "succeeded" else None)(
            manager.get(first["id"])
        )
    )
    wait_until(
        lambda: (lambda s: s if s["state"] == "succeeded" else None)(
            manager.get(second["id"])
        )
    )


def test_dependency_failure_skips_dependants_transitively(manager):
    first = manager.submit("tools", {"__fake": {"duration_s": 0.05, "fail": True}}, [])
    second = manager.submit("tools", {"__fake": {}}, [], after=[first["id"]])
    third = manager.submit("tools", {"__fake": {}}, [], after=[second["id"]])

    wait_until(
        lambda: (lambda s: s if s["state"] == "skipped" else None)(
            manager.get(third["id"])
        )
    )
    second_final = manager.get(second["id"])
    assert second_final["state"] == "skipped"
    assert "failed" in second_final["error"]["message"]


# ---------------------------------------------------------------------------------------------
# locks
# ---------------------------------------------------------------------------------------------


def test_lock_conflict_shows_waiting_on_then_admits(tmp_path):
    manager = make_manager(tmp_path)
    try:
        holder = manager.submit(
            "leadfield",
            {
                "__fake": {
                    "duration_s": 0.2,  # ra_11 finding #10: was 0.5s
                    "hold_locks": True,
                    "project_dir": str(tmp_path),
                }
            },
            ["001"],
        )
        wait_until(
            lambda: (lambda s: s if s["state"] == "running" else None)(
                manager.get(holder["id"])
            )
        )
        # The lock is acquired *inside* the fake_runner subprocess after it starts up, not the
        # instant the manager marks the job "running" -- wait for the actual on-disk hold.
        wait_until(
            lambda: [
                h for h in locks.holders(str(tmp_path)) if h["job_id"] == holder["id"]
            ]
            or None
        )

        waiter = manager.submit(
            "leadfield",
            {
                "__fake": {
                    "duration_s": 0.05,
                    "hold_locks": True,
                    "project_dir": str(tmp_path),
                }
            },
            ["001"],
        )
        waiting = wait_until(
            lambda: (lambda s: s if s["waiting_on"] else None)(
                manager.get(waiter["id"])
            )
        )
        assert waiting["waiting_on"][0]["job_id"] == holder["id"]
        assert "leadfields" in waiting["waiting_on"][0]["key"]

        wait_until(
            lambda: (lambda s: s if s["state"] == "succeeded" else None)(
                manager.get(holder["id"])
            )
        )
        wait_until(
            lambda: (lambda s: s if s["state"] == "succeeded" else None)(
                manager.get(waiter["id"])
            )
        )
    finally:
        manager.shutdown()


def test_two_jobs_needing_one_exclusive_lock_never_both_start(tmp_path):
    """RUN-03: admission reserves the exclusive resources, in the same tick too.

    Both jobs want ``subject:001:m2m:write``. The holder snapshot is taken once per tick and
    the runner writes its lock descriptors only after it has started, so before the fix both
    were admitted — two writers on one head model.
    """
    manager = make_manager(tmp_path)
    try:
        first = manager.submit(
            "leadfield",
            {
                "__fake": {
                    "duration_s": 0.6,
                    "hold_locks": True,
                    "project_dir": str(tmp_path),
                }
            },
            ["001"],
        )
        second = manager.submit(
            "leadfield",
            {
                "__fake": {
                    "duration_s": 0.05,
                    "hold_locks": True,
                    "project_dir": str(tmp_path),
                }
            },
            ["001"],
        )
        wait_until(
            lambda: (lambda s: s if s["state"] == "running" else None)(
                manager.get(first["id"])
            )
        )
        # For as long as the first job runs, the second may not be running.
        deadline = time.monotonic() + 0.5
        while time.monotonic() < deadline:
            if manager.get(first["id"])["state"] != "running":
                break
            assert manager.get(second["id"])["state"] == "queued"
            time.sleep(0.02)

        waiting = manager.get(second["id"])
        assert [w["job_id"] for w in waiting["waiting_on"]] == [first["id"]]

        for job in (first, second):
            wait_until(
                lambda job=job: (lambda s: s if s["state"] == "succeeded" else None)(
                    manager.get(job["id"])
                )
            )
    finally:
        manager.shutdown()


def test_shared_read_locks_still_run_in_parallel(tmp_path):
    """The reservation must not serialize readers: `flex` and `source` both take m2m:read (two
    products, so the one-job-per-product rule does not serialize them either)."""
    manager = make_manager(tmp_path)
    try:
        jobs = [
            manager.submit(
                kind,
                {
                    "__fake": {
                        "duration_s": 0.5,
                        "hold_locks": True,
                        "project_dir": str(tmp_path),
                    }
                },
                ["001"],
            )
            for kind in ("flex", "source")
        ]
        wait_until(
            lambda: all(manager.get(j["id"])["state"] == "running" for j in jobs)
            or None
        )
        for job in jobs:
            wait_until(
                lambda job=job: (lambda s: s if s["state"] == "succeeded" else None)(
                    manager.get(job["id"])
                )
            )
    finally:
        manager.shutdown()


def test_a_failed_spawn_releases_the_resource_it_reserved(tmp_path):
    """RUN-03: a reservation belongs to a job that is running — a spawn that never
    happened must not leave the subject locked for the rest of the server's life."""

    def _command_for(kind, config, spec_path):
        if config.get("__explode"):
            return [os.path.join(str(tmp_path), "nothing-here"), spec_path]
        return _fake_command_for(kind, config, spec_path)

    manager = JobManager(
        str(tmp_path),
        runner_cwd=str(tmp_path),
        poll_interval=0.05,
        budget=Cost(cpus=8, mem_gb=64),
        command_for=_command_for,
    )
    manager.start()
    try:
        doomed = manager.submit("leadfield", {"__explode": True}, ["001"])
        wait_until(
            lambda: (lambda s: s if s["state"] == "failed" else None)(
                manager.get(doomed["id"])
            )
        )
        ok = manager.submit(
            "leadfield",
            {
                "__fake": {
                    "duration_s": 0.05,
                    "hold_locks": True,
                    "project_dir": str(tmp_path),
                }
            },
            ["001"],
        )
        final = wait_until(
            lambda: (lambda s: s if s["state"] == "succeeded" else None)(
                manager.get(ok["id"])
            )
        )
        assert final["state"] == "succeeded"
    finally:
        manager.shutdown()


def test_submit_rejects_an_after_naming_a_job_that_does_not_exist(manager):
    """RUN-04: caught before anything is persisted, so the route answers 422."""
    with pytest.raises(ValueError, match="unknown job id in 'after'"):
        manager.submit(
            "tools", {"__fake": {"duration_s": 0.01}}, ["001"], after=["ghost"]
        )
    assert manager.list_jobs() == []


def test_lock_conflicts_query_for_plan_endpoint(tmp_path):
    manager = make_manager(tmp_path)
    try:
        holder = manager.submit(
            "leadfield",
            {
                "__fake": {
                    "duration_s": 0.2,  # ra_11 finding #10: was 0.5s
                    "hold_locks": True,
                    "project_dir": str(tmp_path),
                }
            },
            ["001"],
        )
        wait_until(
            lambda: (lambda s: s if s["state"] == "running" else None)(
                manager.get(holder["id"])
            )
        )
        wait_until(
            lambda: [
                h for h in locks.holders(str(tmp_path)) if h["job_id"] == holder["id"]
            ]
            or None
        )
        conflicts = wait_until(
            lambda: manager.lock_conflicts(["subject:001:leadfields:write"]) or None
        )
        assert conflicts[0]["held_by"] == holder["id"]
        assert conflicts[0]["subject"] == "001"
        assert conflicts[0]["kind"] == "leadfield"
    finally:
        manager.shutdown()


# ---------------------------------------------------------------------------------------------
# budget
# ---------------------------------------------------------------------------------------------


def test_budget_fanout_limits_concurrency(tmp_path):
    manager = make_manager(tmp_path, budget=Cost(cpus=8, mem_gb=64))
    try:
        ids = []
        for _ in range(4):
            # 0.2s (ra_11 finding #10: was 0.6s x 4) still leaves plenty of 0.02s-interval
            # samples per "wave" (floor(8/3)=2 concurrent) below to reliably catch an overshoot.
            # `tools`, not a product kind: this pins the budget alone, not one-job-per-product.
            status = manager.submit(
                "tools", {"cpus": 3, "__fake": {"duration_s": 0.2}}, []
            )
            ids.append(status["id"])

        # At least one job must be observed waiting on budget (3 cpu x 3 running = 9 > 8).
        def _some_budget_waiting():
            statuses = [manager.get(i) for i in ids]
            return any(
                s["budget_wait"] if "budget_wait" in s else None for s in statuses
            ) or any(s["state"] == "queued" for s in statuses)

        # observe peak concurrency never exceeds floor(8/3) = 2
        max_running = 0
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            statuses = [manager.get(i) for i in ids]
            running = sum(1 for s in statuses if s["state"] == "running")
            max_running = max(max_running, running)
            if all(s["state"] == "succeeded" for s in statuses):
                break
            time.sleep(0.02)
        else:
            pytest.fail("jobs did not all finish in time")

        assert max_running <= 2
        assert all(manager.get(i)["state"] == "succeeded" for i in ids)
    finally:
        manager.shutdown()


def test_the_global_cpu_limit_is_read_at_admission_and_shrinks_a_larger_claim(
    tmp_path, monkeypatch
):
    """No injected budget: the CPU half is the user's limit, read when a job is admitted. A job
    costed above it (9 CPUs, limit floor(0.7 x 10) = 7) runs on the limit instead of waiting
    forever; lowering the limit to 50 % applies to the next job (5 CPUs)."""
    import tit.cpu

    monkeypatch.setattr(tit.cpu, "effective_cpus", lambda root=None: 10)
    manager = JobManager(
        str(tmp_path),
        runner_cwd=str(tmp_path),
        poll_interval=0.05,
        command_for=_fake_command_for,
    )
    manager.start()
    try:
        first = manager.submit("flex", {"cpus": 9, "__fake": {"duration_s": 0.05}}, [])
        wait_until(lambda: manager.get(first["id"])["state"] == "succeeded", timeout=5)
        assert manager._specs[first["id"]].cost.cpus == 7

        tit.cpu.save_cpu_limit_percent(50)
        second = manager.submit("flex", {"cpus": 9, "__fake": {"duration_s": 0.05}}, [])
        wait_until(lambda: manager.get(second["id"])["state"] == "succeeded", timeout=5)
        assert manager._specs[second["id"]].cost.cpus == 5
    finally:
        manager.shutdown()


def test_a_job_needing_more_memory_than_the_container_runs_alone(tmp_path):
    """A job costed above the memory budget (16 GB on a 4 GB container: FreeSurfer, a Blender
    montage export) waited on the budget forever. It now claims the whole budget, so it starts
    once nothing else runs, nothing starts beside it, and its log says why."""
    manager = make_manager(tmp_path, budget=Cost(cpus=8, mem_gb=4))
    try:
        small = {"mem_gb": 1, "__fake": {"duration_s": 0.6}}
        first = manager.submit("tools", small, [])
        wait_until(lambda: manager.get(first["id"])["state"] == "running")
        big = manager.submit("tools", {"mem_gb": 16, "__fake": {"duration_s": 0.6}}, [])
        note = "needs about 16 GB of memory, more than the 4.0 GB this container has"
        wait_until(lambda: note in manager.get_log(big["id"]))
        assert manager.get(big["id"])["state"] == "queued"  # not beside the running job

        wait_until(lambda: manager.get(big["id"])["state"] == "running", timeout=5)
        assert manager._specs[big["id"]].cost.mem_gb == 4
        after = manager.submit("tools", small, [])
        time.sleep(0.2)  # several 0.05 s ticks
        assert manager.get(after["id"])["state"] == "queued"  # nothing beside it either

        for job in (big, after):
            wait_until(
                lambda j=job: manager.get(j["id"])["state"] == "succeeded", timeout=5
            )
        assert manager.get_log(big["id"]).count(note) == 1
    finally:
        manager.shutdown()


# ---------------------------------------------------------------------------------------------
# cancel
# ---------------------------------------------------------------------------------------------


def test_cancel_queued_job(manager):
    blocker = manager.submit("tools", {"__fake": {"duration_s": 2.0}}, [])
    wait_until(
        lambda: (lambda s: s if s["state"] == "running" else None)(
            manager.get(blocker["id"])
        )
    )
    dependant = manager.submit("tools", {"__fake": {}}, [], after=[blocker["id"]])
    wait_until(
        lambda: (lambda s: s if s["state"] == "queued" and s["waiting_on"] else None)(
            manager.get(dependant["id"])
        )
    )
    result = manager.cancel(dependant["id"])
    assert result["state"] == "cancelled"
    manager.cancel(blocker["id"])


def test_cancel_running_job_kills_process(manager):
    status = manager.submit("tools", {"__fake": {"duration_s": 5.0}}, [])
    running = wait_until(
        lambda: (lambda s: s if s["state"] == "running" else None)(
            manager.get(status["id"])
        )
    )
    assert running["liveness"] == "active"

    with manager._lock:  # test-only peek; production code never needs this
        pid_val = manager._status[status["id"]].pid
    assert pid_val is not None and psutil.pid_exists(pid_val)

    result = manager.cancel(status["id"])
    assert result["state"] == "cancelled"
    assert (
        not psutil.pid_exists(pid_val)
        or psutil.Process(pid_val).status() == psutil.STATUS_ZOMBIE
    )


def test_cancel_closes_the_log_with_one_readable_line(manager):
    """FX2: a cancelled job's log used to end in PETSc's ten-line "Caught signal number 15 /
    MPI_Abort" block -- even for kinds that run no solver -- so a cancel read as a crash
    (`docs/dev/DECISIONS.md § 2026-09-03 (One Docker image and a real development loop)` open issue 2). The runner cannot write this
    line itself (SIGTERM's default disposition runs no Python), so the manager writes it once,
    after the process tree is gone."""
    from tit.jobs.manager import CANCEL_NOTE
    from tit.jobs.registry import stdout_path

    status = manager.submit("tools", {"__fake": {"duration_s": 5.0}}, [])
    wait_until(
        lambda: (lambda s: s if s["state"] == "running" else None)(
            manager.get(status["id"])
        )
    )
    assert manager.cancel(status["id"])["state"] == "cancelled"

    log = stdout_path(manager.project_dir, status["id"])
    lines = [ln for ln in open(log, encoding="utf-8").read().splitlines() if ln.strip()]
    assert lines.count(CANCEL_NOTE) == 1
    assert lines[-1] == CANCEL_NOTE  # nothing can write after it: the tree is dead
    assert not any("PETSC ERROR" in ln or "MPI_Abort" in ln for ln in lines)


def test_cancel_note_survives_a_missing_log(tmp_path):
    """Best-effort: a job whose log directory is gone must still cancel cleanly."""
    manager = make_manager(tmp_path)
    try:
        manager._append_note("no-such-job", "cancelled by user")  # must not raise
    finally:
        manager.shutdown()


def test_cancel_unknown_job_returns_none(manager):
    assert manager.cancel("nope") is None


def test_force_marks_terminal_without_waiting(manager):
    status = manager.submit("tools", {"__fake": {"duration_s": 5.0}}, [])
    wait_until(
        lambda: (lambda s: s if s["state"] == "running" else None)(
            manager.get(status["id"])
        )
    )
    forced = manager.force(status["id"])
    assert forced["state"] == "lost"
    assert forced["error"]["type"] == "forced"
    # best-effort background termination should eventually actually kill it too
    with manager._lock:
        pid_val = manager._status[status["id"]].pid
    assert pid_val is None  # cleared by force()


def test_a_product_group_runs_one_job_at_a_time(tmp_path):
    """One job per product: a four-subject Simulator group with no ``after`` edges and a roomy
    budget still runs its jobs one after another, end to end through the real scheduler.
    """
    from tit.jobs.spec import PlannedJob

    manager = make_manager(tmp_path, budget=Cost(cpus=64, mem_gb=256))
    try:
        planned = [
            PlannedJob(
                label=f"j{i}",
                kind="sim",
                config={"__fake": {"duration_s": 0.2}},
                subject_ids=[f"{i:03d}"],
            )
            for i in range(4)
        ]
        result = manager.submit_plan(planned)
        ids = [j["id"] for j in result["jobs"]]
        assert len(ids) == 4

        max_running = 0
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            statuses = [manager.get(i) for i in ids]
            running = sum(1 for s in statuses if s["state"] == "running")
            max_running = max(max_running, running)
            if all(s["state"] == "succeeded" for s in statuses):
                break
            time.sleep(0.02)
        else:
            pytest.fail("group jobs did not all finish in time")

        assert max_running == 1
        assert all(manager.get(i)["state"] == "succeeded" for i in ids)
    finally:
        manager.shutdown()


# ---------------------------------------------------------------------------------------------
# restart reconciliation (maintainer, Sep 2026: a restart must not keep running jobs)
# ---------------------------------------------------------------------------------------------


def test_restart_terminates_a_still_running_job_and_fails_it(tmp_path):
    """The headline policy: a runner that outlived the previous server is killed, not adopted."""
    manager1 = make_manager(tmp_path)
    status = manager1.submit(
        "tools", {"__fake": {"duration_s": 30.0, "stages": ["a", "b", "c"]}}, []
    )
    # Wait for at least one progress event to have been tailed, not just "running" (which flips
    # the instant the process is spawned, before it's necessarily emitted anything yet).
    wait_until(
        lambda: (lambda s: s if s["state"] == "running" and s["progress"] else None)(
            manager1.get(status["id"])
        )
    )
    with manager1._lock:
        pid = manager1._status[status["id"]].pid
    assert psutil.pid_exists(pid)
    # Shut down the manager (its background loop/thread) without touching the child process --
    # this simulates the server process restarting while a job's real OS process survives.
    manager1.shutdown()
    assert psutil.pid_exists(pid)

    manager2 = make_manager(tmp_path)
    try:
        final = wait_until(
            lambda: (lambda s: s if s["state"] != "running" else None)(
                manager2.get(status["id"])
            )
        )
        assert final["state"] == "failed"
        assert final["error"]["message"] == "interrupted: server restarted"
        # ...and the surviving process was actually stopped, not left running unattended.
        wait_until(lambda: (not psutil.pid_exists(pid)) or None)
        # One line at the end of the log says why.
        log = open(stdout_path(str(tmp_path), status["id"]), encoding="utf-8").read()
        assert log.rstrip().endswith("interrupted: server restarted")
    finally:
        manager2.shutdown()


def test_restart_publishes_the_reconciled_job_to_subscribers(tmp_path):
    """Open clients (the jobs rail) must see the transition, not keep spinning on "running"."""
    manager1 = make_manager(tmp_path)
    status = manager1.submit("tools", {"__fake": {"duration_s": 0.05}}, [])
    wait_until(
        lambda: (lambda s: s if s["state"] == "succeeded" else None)(
            manager1.get(status["id"])
        )
    )
    _strand_as_running(manager1, status["id"], pid=999_999_999, create_time=0.0)
    manager1.shutdown()

    # Subscribe *before* start(), so the reconciliation publish cannot be missed.
    manager2 = JobManager(
        str(tmp_path),
        runner_cwd=str(tmp_path),
        poll_interval=0.05,
        budget=Cost(cpus=8, mem_gb=64),
        command_for=_fake_command_for,
    )
    q = manager2.subscribe_status()
    manager2.start()
    try:
        payload = q.get(timeout=10.0)
        assert payload["id"] == status["id"]
        assert payload["state"] == "failed"
    finally:
        manager2.shutdown()


def _strand_as_running(manager, job_id, *, pid, create_time):
    """Rewrite a finished job's status.json as if it were still "running" -- simulating a server
    restart finding a stranded job, without the real-OS-timing race of killing a process and
    hoping its pid isn't reused before the next manager starts."""
    with manager._lock:
        job_status = manager._status[job_id]
        job_status.state = "running"
        job_status.pid = pid
        job_status.create_time = create_time
        job_status.finished_at = None
        job_status.error = None
        job_status.exit_code = None
        manager.registry.write_status(job_status)
    open(events_path(str(manager.project_dir), job_id), "w", encoding="utf-8").close()


def test_restart_fails_a_stranded_running_job_whose_pid_is_dead(tmp_path):
    manager1 = make_manager(tmp_path)
    status = manager1.submit("tools", {"__fake": {"duration_s": 0.05}}, [])
    wait_until(
        lambda: (lambda s: s if s["state"] == "succeeded" else None)(
            manager1.get(status["id"])
        )
    )
    _strand_as_running(manager1, status["id"], pid=999_999_999, create_time=0.0)
    manager1.shutdown()

    manager2 = make_manager(tmp_path)
    try:
        # start() only guarantees the background loop *exists*, not that its first tick (which
        # runs _reconcile_all()) has executed yet -- poll rather than assume it already has.
        final = wait_until(
            lambda: (lambda s: s if s["state"] != "running" else None)(
                manager2.get(status["id"])
            )
        )
        assert final["state"] == "failed"
        assert final["error"]["type"] == "lost"
        assert final["error"]["message"] == "interrupted: server restarted"
    finally:
        manager2.shutdown()


def test_restart_fails_a_queued_job_and_never_resubmits_it(tmp_path):
    """ "a restart should not automatically keep running jobs" -- including starting one that
    had not started yet."""
    manager1 = make_manager(tmp_path)
    status = manager1.submit("tools", {"__fake": {"duration_s": 0.05}}, [])
    wait_until(
        lambda: (lambda s: s if s["state"] == "succeeded" else None)(
            manager1.get(status["id"])
        )
    )
    with manager1._lock:
        job_status = manager1._status[status["id"]]
        job_status.state = "queued"
        job_status.started_at = None
        job_status.finished_at = None
        job_status.pid = None
        job_status.create_time = None
        job_status.error = None
        job_status.exit_code = None
        manager1.registry.write_status(job_status)
    manager1.shutdown()

    manager2 = make_manager(tmp_path)
    try:
        final = wait_until(
            lambda: (lambda s: s if s["state"] != "queued" else None)(
                manager2.get(status["id"])
            )
        )
        assert final["state"] == "failed"
        assert final["error"]["message"] == "interrupted before start: server restarted"
        # Give the scheduler a few ticks: it must not admit the job after reconciliation.
        time.sleep(0.3)
        assert manager2.get(status["id"])["state"] == "failed"
    finally:
        manager2.shutdown()


def test_restart_leaves_terminal_jobs_untouched(tmp_path):
    manager1 = make_manager(tmp_path)
    status = manager1.submit("tools", {"__fake": {"duration_s": 0.05}}, [])
    done = wait_until(
        lambda: (lambda s: s if s["state"] == "succeeded" else None)(
            manager1.get(status["id"])
        )
    )
    manager1.shutdown()

    manager2 = make_manager(tmp_path)
    try:
        time.sleep(0.3)
        after = manager2.get(status["id"])
        assert after["state"] == "succeeded"
        assert after["error"] is None
        assert after["finished_at"] == done["finished_at"]
    finally:
        manager2.shutdown()


def test_restart_still_reports_a_job_that_really_finished_while_the_server_was_down(
    tmp_path,
):
    """Reconciliation is not a blanket "fail everything": a stranded "running" job whose
    events.jsonl records a real exit keeps its true outcome and exit code."""
    manager1 = make_manager(tmp_path)
    status = manager1.submit("tools", {"__fake": {"duration_s": 0.05}}, [])
    wait_until(
        lambda: (lambda s: s if s["state"] == "succeeded" else None)(
            manager1.get(status["id"])
        )
    )
    events_file = events_path(str(tmp_path), status["id"])
    kept = open(events_file, encoding="utf-8").read()
    _strand_as_running(manager1, status["id"], pid=999_999_999, create_time=0.0)
    open(events_file, "w", encoding="utf-8").write(kept)  # restore the real exit event
    manager1.shutdown()

    manager2 = make_manager(tmp_path)
    try:
        final = wait_until(
            lambda: (lambda s: s if s["state"] != "running" else None)(
                manager2.get(status["id"])
            )
        )
        assert final["state"] == "succeeded"
        assert final["exit_code"] == 0
    finally:
        manager2.shutdown()


def test_restart_never_signals_pid_1_or_the_servers_own_pid(tmp_path):
    """ra_14 finding #5, now on the reconciliation path: a crafted/corrupted status.json naming
    this process's own pid (standing in for "the server's own pid") must never be treated as a
    live runner and must never be signalled -- even with a create_time that matches it exactly.
    """
    import psutil as _psutil

    own_create_time = _psutil.Process(os.getpid()).create_time()
    manager1 = make_manager(tmp_path)
    status = manager1.submit("tools", {"__fake": {"duration_s": 0.05}}, [])
    wait_until(
        lambda: (lambda s: s if s["state"] == "succeeded" else None)(
            manager1.get(status["id"])
        )
    )
    _strand_as_running(
        manager1, status["id"], pid=os.getpid(), create_time=own_create_time
    )
    manager1.shutdown()

    manager2 = make_manager(tmp_path)
    try:
        final = wait_until(
            lambda: (lambda s: s if s["state"] != "running" else None)(
                manager2.get(status["id"])
            )
        )
        assert final["state"] == "failed"
    finally:
        manager2.shutdown()
    # The pid this test runs under is still alive and untouched.
    assert psutil.pid_exists(os.getpid())


def test_restart_pid_reuse_guard_leaves_the_unrelated_process_alone(tmp_path):
    """A live pid whose create_time does *not* match the record is a different process that
    merely inherited the number -- reconciliation must fail the job without signalling it.
    """
    victim = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    manager1 = make_manager(tmp_path)
    try:
        status = manager1.submit("tools", {"__fake": {"duration_s": 0.05}}, [])
        wait_until(
            lambda: (lambda s: s if s["state"] == "succeeded" else None)(
                manager1.get(status["id"])
            )
        )
        # Same pid, wrong create_time: pid reuse, as far as the record can tell.
        _strand_as_running(manager1, status["id"], pid=victim.pid, create_time=1.0)
        manager1.shutdown()

        manager2 = make_manager(tmp_path)
        try:
            final = wait_until(
                lambda: (lambda s: s if s["state"] != "running" else None)(
                    manager2.get(status["id"])
                )
            )
            assert final["state"] == "failed"
            assert victim.poll() is None  # untouched
        finally:
            manager2.shutdown()
    finally:
        victim.kill()
        victim.wait()


def test_restart_stops_sibling_containers_of_a_stranded_docker_job(
    tmp_path, monkeypatch
):
    """QSIPrep/QSIRecon siblings can outlive the runner; reconciliation stops them by label,
    through the bounded Engine-API client (never the docker CLI)."""
    import tit.jobs.manager as jobs_manager

    stopped: list[str] = []

    async def _fake_stop(job_id, timeout_s=3.0):
        stopped.append(job_id)
        return 1

    monkeypatch.setattr(jobs_manager, "stop_docker_siblings_via_engine", _fake_stop)
    monkeypatch.setattr(jobs_manager, "may_spawn_docker_siblings", lambda *a, **k: True)

    manager1 = make_manager(tmp_path)
    status = manager1.submit("tools", {"__fake": {"duration_s": 0.05}}, [])
    wait_until(
        lambda: (lambda s: s if s["state"] == "succeeded" else None)(
            manager1.get(status["id"])
        )
    )
    _strand_as_running(manager1, status["id"], pid=999_999_999, create_time=0.0)
    manager1.shutdown()

    manager2 = make_manager(tmp_path)
    try:
        wait_until(
            lambda: (lambda s: s if s["state"] != "running" else None)(
                manager2.get(status["id"])
            )
        )
        assert stopped == [status["id"]]
    finally:
        manager2.shutdown()


def test_cancel_of_a_running_status_pointing_at_pid_1_never_signals_it(manager):
    """ra_14 finding #5, the ``cancel`` path specifically: even if a job's in-memory status
    somehow carries pid 1 (a corrupted status.json read back, or -- the real-world case this
    guards -- a re-attach that predates this fix), ``cancel()`` must finalize the job without
    ever calling ``terminate_tree`` on pid 1 itself. Bypasses ``_reconcile_all`` entirely (already
    covered by the two tests above) to isolate the cancel-path guard in ``runner.terminate_tree``.
    """
    status = manager.submit("tools", {"__fake": {"duration_s": 0.05}}, [])
    wait_until(
        lambda: (lambda s: s if s["state"] == "succeeded" else None)(
            manager.get(status["id"])
        )
    )
    with manager._lock:
        job_status = manager._status[status["id"]]
        job_status.state = "running"
        job_status.pid = 1
        job_status.create_time = None
        job_status.finished_at = None
        job_status.error = None

    result = manager.cancel(status["id"])
    assert result["state"] == "cancelled"


def _rewrite_as_running_under_a_dead_pid(manager, job_id: str) -> None:
    """Shared setup for the two tests below: same "server restarted while a job's real process
    was already gone" scenario as test_restart_detects_lost_job, but the job's own events.jsonl
    is left intact (not blanked) so its ``exit`` event can be read back."""
    with manager._lock:
        job_status = manager._status[job_id]
        job_status.state = "running"
        job_status.pid = 999_999_999
        job_status.create_time = 0.0
        job_status.finished_at = None
        job_status.error = None
        manager.registry.write_status(job_status)


def test_restart_reads_exit_code_from_the_exit_event_succeeded(tmp_path):
    """A re-attached job whose process is gone is finalized from its own ``exit`` event's
    ``code`` (contracts/events.schema.json), not merely whether a ``result`` event exists.
    """
    manager1 = make_manager(tmp_path)
    status = manager1.submit(
        "tools", {"__fake": {"duration_s": 0.05, "artifact": "/x/out.txt"}}, []
    )
    wait_until(
        lambda: (lambda s: s if s["state"] == "succeeded" else None)(
            manager1.get(status["id"])
        )
    )
    _rewrite_as_running_under_a_dead_pid(manager1, status["id"])
    manager1.shutdown()

    manager2 = make_manager(tmp_path)
    try:
        # start() only guarantees the background loop *exists*, not that its first tick (which
        # runs _reattach_all()) has executed yet -- poll rather than assume it already has.
        final = wait_until(
            lambda: (lambda s: s if s["state"] != "running" else None)(
                manager2.get(status["id"])
            )
        )
        assert final["state"] == "succeeded"
        assert final["exit_code"] == 0
        assert final["error"] is None
        # Artifacts recorded before the (real, prior) exit are still recovered on reattach.
        assert final["artifacts"] == [{"path": "/x/out.txt", "kind": "txt"}]
    finally:
        manager2.shutdown()


def test_restart_reads_exit_code_from_the_exit_event_failed(tmp_path):
    manager1 = make_manager(tmp_path)
    status = manager1.submit(
        "tools", {"__fake": {"duration_s": 0.05, "fail": True, "exit_code": 7}}, []
    )
    wait_until(
        lambda: (lambda s: s if s["state"] == "failed" else None)(
            manager1.get(status["id"])
        )
    )
    _rewrite_as_running_under_a_dead_pid(manager1, status["id"])
    manager1.shutdown()

    manager2 = make_manager(tmp_path)
    try:
        final = wait_until(
            lambda: (lambda s: s if s["state"] != "running" else None)(
                manager2.get(status["id"])
            )
        )
        assert final["state"] == "failed"
        assert final["exit_code"] == 7
        assert final["error"]["type"] == "runner_failed"
    finally:
        manager2.shutdown()


def test_module_kinds_get_a_config_file_with_project_dir(tmp_path):
    """Pipeline runners read a *config* JSON (fields + project_dir), never the job record.

    Found by the first real analyzer job on Dataset 000: ``tit.analyzer`` crashed with
    ``KeyError: 'project_dir'`` because it was handed ``spec.json``.
    """
    import json
    import os

    from tit.jobs.registry import job_dir

    manager = make_manager(tmp_path)
    try:
        job = manager.submit(
            "analyzer",
            {"subject_id": "001", "simulation": "sim", "__fake": {"duration_s": 0.05}},
            ["001"],
        )
        wait_until(
            lambda: (lambda s: s if s["state"] in ("succeeded", "failed") else None)(
                manager.get(job["id"])
            )
        )
        cfg_path = os.path.join(job_dir(str(tmp_path), job["id"]), "config.json")
        assert os.path.exists(cfg_path)
        data = json.load(open(cfg_path))
        assert data["project_dir"] == str(tmp_path)
        assert data["subject_id"] == "001"
        assert "kind" not in data and "id" not in data  # config, not the job record
        spec = json.load(
            open(os.path.join(job_dir(str(tmp_path), job["id"]), "spec.json"))
        )
        assert spec["kind"] == "analyzer"
    finally:
        manager.shutdown()


# ---------------------------------------------------------------------------------------------
# Cancellation must never depend on Docker being reachable.
#
# Regression: with the Docker daemon wedged (a socket that accepts and never answers), every
# cancel -- including a ``tools`` job that cannot possibly have spawned a sibling container --
# blocked in ``stop_docker_siblings``'s `docker ps` until cancel()'s 20 s future timeout, so the
# job never reached "cancelled". Two independent fixes, one test each: the call is skipped for
# kinds that cannot spawn siblings, and it is time-bounded when it is made.
# ---------------------------------------------------------------------------------------------


def _hang_forever_stop(recorder):
    async def _stop(job_id):
        recorder.append(job_id)
        await asyncio.sleep(3600)

    return _stop


def test_cancel_of_a_tools_job_never_asks_docker(tmp_path, monkeypatch):
    called: list[str] = []
    monkeypatch.setattr(
        "tit.jobs.manager.stop_docker_siblings", _hang_forever_stop(called)
    )
    manager = make_manager(tmp_path)
    try:
        status = manager.submit("tools", {"__fake": {"duration_s": 30.0}}, [])
        wait_until(lambda: manager.get(status["id"])["state"] == "running" or None)
        started = time.monotonic()
        result = manager.cancel(status["id"])
        assert result["state"] == "cancelled"
        assert time.monotonic() - started < 5.0
        assert called == []  # a tools job cannot have spawned a sibling container
    finally:
        manager.shutdown()


def test_cancel_of_a_dwi_job_still_stops_siblings_but_is_bounded(tmp_path, monkeypatch):
    called: list[str] = []
    monkeypatch.setattr(
        "tit.jobs.manager.stop_docker_siblings", _hang_forever_stop(called)
    )
    manager = make_manager(tmp_path)
    try:
        status = manager.submit(
            "pre",
            {"run_qsiprep": True, "__fake": {"duration_s": 30.0}},
            ["001"],
        )
        wait_until(lambda: manager.get(status["id"])["state"] == "running" or None)
        started = time.monotonic()
        result = manager.cancel(status["id"])
        assert result["state"] == "cancelled"
        # It did ask Docker (this kind can spawn siblings) but did not wait on the hung call.
        assert called == [status["id"]]
        assert time.monotonic() - started < 10.0
    finally:
        manager.shutdown()


class TestMaySpawnDockerSiblings:
    def test_tools_and_science_kinds_never_do(self):
        for kind in ("tools", "sim", "flex", "ex", "analyzer", "stats", None):
            assert may_spawn_docker_siblings(kind, {}) is False

    def test_pre_dwi_stages_do(self):
        assert may_spawn_docker_siblings("pre", {"run_qsiprep": True}) is True
        assert may_spawn_docker_siblings("pre", {"run_qsirecon": True}) is True
        assert may_spawn_docker_siblings("pre", {"extract_dti": True}) is True

    def test_pre_structural_only_does_not(self):
        assert (
            may_spawn_docker_siblings(
                "pre", {"run_charm": True, "run_qsiprep": False, "extract_dti": False}
            )
            is False
        )

    def test_unrecognised_pre_config_is_treated_conservatively(self):
        assert may_spawn_docker_siblings("pre", {"something_new": True}) is True
        assert may_spawn_docker_siblings("pre", None) is True


# ---------------------------------------------------------------------------------------------
# the report is an attachment of its job, never a job of its own (maintainer, 2026-09-07)
# ---------------------------------------------------------------------------------------------


def _pre_group_plan(subject="001", **flags):
    """A submittable ``pre`` group plan, exactly as ``POST /api/jobs/groups`` builds one."""
    from tit.jobs.plans import plan_preprocessing
    from tit.pre.config import PreprocessConfig

    return plan_preprocessing(
        PreprocessConfig(subject_ids=[subject], **flags), [subject]
    )


def test_pre_group_submits_no_report_job(manager):
    """The DICOM-only case from the maintainer's screenshot: one job, not two."""
    result = manager.submit_plan(_pre_group_plan(convert_dicom=True))
    assert len(result["jobs"]) == 1
    assert [j["kind"] for j in result["jobs"]] == ["pre"]


def test_succeeded_pre_group_gets_no_report_from_the_manager(manager):
    """The combined preprocessing report is gone (docs/dev/DECISIONS.md, 2026-09-28): the
    manager attaches nothing; the charm and DTI reports come from their own stage jobs.
    """
    result = manager.submit_plan(_pre_group_plan(convert_dicom=True, create_m2m=True))
    ids = [j["id"] for j in result["jobs"]]
    wait_until(lambda: all(manager.get(i)["state"] == "succeeded" for i in ids))
    assert not [
        a for i in ids for a in manager.get(i)["artifacts"] if "report" in a["kind"]
    ]
    with pytest.raises(ValueError, match="unknown job kind"):
        manager.submit("report", {}, ["001"])


@pytest.mark.parametrize("overwrite", [False, True])
def test_runner_receives_persisted_overwrite_confirmation(tmp_path, overwrite):
    def command(kind, config, path):
        return [
            sys.executable,
            "-c",
            "import os; print('overwrite=' + os.environ['TIT_JOB_OVERWRITE'])",
        ]

    m = JobManager(
        str(tmp_path), runner_cwd=str(tmp_path), poll_interval=0.02, command_for=command
    )
    m.start()
    try:
        job = m.submit(
            "sim",
            {},
            ["fixture"],
            overwrite=overwrite,
            env={"TIT_JOB_OVERWRITE": "0" if overwrite else "1"},
        )
        wait_until(lambda: m.get(job["id"])["state"] == "succeeded")
        with open(stdout_path(str(tmp_path), job["id"])) as stream:
            assert "overwrite=" + ("1" if overwrite else "0") in stream.read()
    finally:
        m.shutdown()


def test_delete_disk_failure_keeps_job_for_retry(manager, monkeypatch):
    status = manager.submit("tools", {"__fake": {"duration_s": 0.01}}, [])
    job_id = status["id"]
    wait_until(lambda: manager.get(job_id)["state"] == "succeeded")
    original = manager.registry.delete

    def fail(_):
        raise PermissionError("read only")

    monkeypatch.setattr(manager.registry, "delete", fail)
    with pytest.raises(PermissionError):
        manager.delete(job_id)
    assert manager.get(job_id) is not None
    monkeypatch.setattr(manager.registry, "delete", original)
    assert manager.delete(job_id) == "deleted"
    assert manager.get(job_id) is None


def test_event_subscription_backfill_exceeding_live_queue_capacity(
    tmp_path, monkeypatch
):
    """Authored history larger than the queue must return, retain its tail and accept live logs."""
    import json
    import queue
    import tit.jobs.manager as manager_module

    manager = JobManager(str(tmp_path), budget=Cost(cpus=1, mem_gb=1))
    job_id = manager.submit("tools", {}, [])["id"]
    path = tmp_path / "code" / "ti-toolbox" / "jobs" / job_id / "events.jsonl"
    path.write_text(
        "".join(
            json.dumps({"seq": i, "type": "log", "msg": str(i)}) + "\n"
            for i in range(4)
        )
    )
    monkeypatch.setattr(manager_module, "SUBSCRIBER_QUEUE_MAXSIZE", 2)
    # Fail immediately on the old blocking put, rather than hanging the regression suite.
    original_put = queue.Queue.put
    monkeypatch.setattr(
        queue.Queue,
        "put",
        lambda self, item, block=True, timeout=None: original_put(
            self, item, block=False
        ),
    )
    subscription = manager.subscribe_events(job_id)
    manager._publish_event(job_id, {"seq": 4, "type": "log", "msg": "final"})
    assert [subscription.get_nowait()["seq"] for _ in range(5)] == list(range(5))
    assert subscription.empty()
    manager.unsubscribe_events(job_id, subscription)


# ---------------------------------------------------------------------------------------------
# CPU/RSS: sampled over the job's tree at RESOURCE_SAMPLE_INTERVAL_S, peak/avg persisted
# ---------------------------------------------------------------------------------------------


def test_running_job_samples_cpu_and_rss_peak_and_average_into_the_record(
    tmp_path, monkeypatch
):
    import tit.jobs.manager as manager_mod

    # Sample on every tick here so a 0.4 s fake job yields several readings.
    monkeypatch.setattr(manager_mod, "RESOURCE_SAMPLE_INTERVAL_S", 0.0)
    m = make_manager(tmp_path)
    try:
        status = m.submit("tools", {"__fake": {"duration_s": 0.4}}, ["001"])
        final = wait_until(
            lambda: (lambda s: s if s["state"] in ("succeeded", "failed") else None)(
                m.get(status["id"])
            )
        )
        assert final["state"] == "succeeded"
        # Sampled at all: RSS of a live python process is never 0; the average is over the
        # counted samples and the peak bounds it.
        assert final["rss_peak"] is not None and final["rss_peak"] > 0
        assert (
            final["rss_avg"] is not None and 0 < final["rss_avg"] <= final["rss_peak"]
        )
        assert final["cpu_percent_peak"] is not None
        assert final["cpu_percent_avg"] is not None
        assert 0.0 <= final["cpu_percent_avg"] <= final["cpu_percent_peak"]
        # ...and they are in the on-disk record, so a restart keeps them.
        from tit.jobs.registry import JobRegistry

        stored = JobRegistry(str(tmp_path)).read_status(status["id"])
        assert stored.rss_peak == final["rss_peak"]
        assert stored.cpu_percent_avg == final["cpu_percent_avg"]
        # The sampler is dropped at finalize.
        assert status["id"] not in m._samplers
    finally:
        m.shutdown()


# ---------------------------------------------------------------------------------------------
# telemetry: one `job` event per job that ended
# ---------------------------------------------------------------------------------------------


@pytest.fixture()
def job_events(monkeypatch):
    sent = []
    monkeypatch.setattr(
        "tit.jobs.manager.telemetry.track_event",
        lambda name, params: sent.append((name, params)),
    )
    return sent


def _ended(manager, job_id):
    done = ("succeeded", "failed", "cancelled", "lost")
    wait_until(lambda: manager.get(job_id)["state"] in done)


def test_finished_failed_and_killed_jobs_each_report_how_they_ended(
    job_events, manager
):
    """A runner killed for lack of memory sends nothing itself, so the server has to."""
    ok = manager.submit("tools", {"__fake": {"duration_s": 0.0}}, ["001"])["id"]
    _ended(manager, ok)
    bad = manager.submit("sim", {"__fake": {"duration_s": 0.0, "fail": True}}, ["001"])
    _ended(manager, bad["id"])
    killed = manager.submit("tools", {"__fake": {"duration_s": 30}}, ["001"])["id"]
    pid = wait_until(lambda: manager._status[killed].pid)
    psutil.Process(pid).kill()
    _ended(manager, killed)

    assert [name for name, _ in job_events] == ["job"] * 3
    ends = [
        (p["job_kind"], p["status"], p.get("error_type"), p["interface"])
        for _, p in job_events
    ]
    code = manager.get(bad["id"])["exit_code"]
    who = manager.get(ok)["created_by"]
    assert ends == [
        ("tools", "success", None, who),
        ("sim", "error", f"exit_{code}", who),
        ("tools", "error", "signal_9", who),
    ]
    assert all(isinstance(p["duration_s"], int) for _, p in job_events)
    # Never a subject, a path or a message.
    allowed = {"job_kind", "status", "run_id", "interface", "duration_s", "error_type"}
    assert all(set(p) <= allowed for _, p in job_events)


def test_a_cancelled_job_reports_cancelled(job_events, manager):
    job_id = manager.submit("tools", {"__fake": {"duration_s": 30}}, ["001"])["id"]
    wait_until(lambda: manager.get(job_id)["state"] == "running")
    manager.cancel(job_id)
    _ended(manager, job_id)
    assert [(p["status"], "error_type" in p) for _, p in job_events] == [
        ("cancelled", False)
    ]
