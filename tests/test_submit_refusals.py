"""Submission refuses, with a sentence, what the runner could only fail on or get wrong.

Each case was accepted (or answered HTTP 500) at ``POST /api/jobs`` before 2026-12-23 and
then failed inside the job, or measured something other than what was asked. The configs are
the desktop corpus's own accepted cases (``tests/test_submit_strict.py``) with one value made
wrong, so a refusal here is about that value and not about the rest of the form.
"""

from __future__ import annotations

import copy
from pathlib import Path

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from tests.test_submit_strict import (  # noqa: E402, F401
    BEARER,
    _corpus_configs,
    client,
    manager,
    project,
)
from tit.paths import get_path_manager  # noqa: E402


def submit(client, kind: str, config: dict, subject_ids: list[str]):
    return client.post(
        "/api/jobs",
        json={"kind": kind, "config": config, "subject_ids": subject_ids},
        headers=BEARER,
    )


def head_models(project: Path, *subject_ids: str) -> None:
    """Enough of a head model that a missing one is not what a submission is refused for."""
    pm = get_path_manager(str(project))
    for sid in subject_ids:
        path = Path(pm.m2m(sid)) / f"{sid}.msh"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("")


def _set_sim(config: dict, name: str) -> None:
    config["montages"][0]["name"] = name


def _set_key(key: str):
    return lambda config, name: config.__setitem__(key, name)


def _set_row(rows: str, key: str):
    return lambda config, name: config[rows][0].__setitem__(key, name)


def _tract(config: dict, name: str) -> None:
    config.update(stages=["assess"], assess={"simulations": [name]})


def _source(config: dict, name: str) -> None:
    config.update(mode="fsavg_map", pairs=[{"subject_id": "001", "simulation": name}])


SIMULATION_NAME = {
    "sim": _set_sim,
    "analyzer": _set_key("simulation"),
    "blender": _set_key("simulation_name"),
    "tract": _tract,
    "source": _source,
    "stats": _set_row("subjects", "simulation_name"),
    "nifti_average": _set_row("subjects", "simulation_name"),
    "nilearn": _set_row("subject_simulation_pairs", "simulation_name"),
}


@pytest.mark.parametrize("name", ["../x", "a/b", "", "s" * 129, "prä"])
@pytest.mark.parametrize("kind", sorted(SIMULATION_NAME))
def test_a_simulation_name_no_folder_can_have_is_a_422(
    kind: str, name: str, client, project: Path
) -> None:
    config, subject_ids = _corpus_configs(project)[kind]
    config = copy.deepcopy(config)
    head_models(project, "001", "002", "003", *subject_ids)
    SIMULATION_NAME[kind](config, name)

    submitted = submit(client, kind, config, subject_ids)
    assert submitted.status_code == 422, submitted.text
    assert client.get("/api/jobs", headers=BEARER).json() == []
    preflight = client.post(
        "/api/jobs/preflight",
        json={"kind": kind, "config": config, "subject_ids": subject_ids},
        headers=BEARER,
    )
    assert preflight.status_code in (200, 422), preflight.text
    if (kind, name) == ("analyzer", ""):
        return  # AnalyzerConfig's default: an unfinished form is planned, never submitted
    plan = client.post(f"/api/plan/{kind}", json={"config": config}, headers=BEARER)
    assert plan.status_code == 422, plan.text
    assert "simulation" in plan.json()["detail"]
