"""A simulation folder that is empty or holds only OS junk is not a simulation."""

from __future__ import annotations

import os

import pytest

from tit import catalog
from tit.paths import get_path_manager, reset_path_manager


@pytest.fixture()
def pm(tmp_path):
    reset_path_manager()
    (tmp_path / "dataset_description.json").write_text("{}")
    pm = get_path_manager(str(tmp_path))
    os.makedirs(pm.m2m("ernie"), exist_ok=True)
    os.makedirs(pm.simulation("ernie", "real") + "/TI")
    junk = pm.simulation("ernie", "junk")
    os.makedirs(junk)
    for name in (".DS_Store", "Thumbs.db", "._x"):
        open(os.path.join(junk, name), "w").close()
    os.makedirs(pm.simulation("ernie", "empty"))
    yield pm
    reset_path_manager()


def test_junk_and_empty_sim_folders_are_not_listed(pm):
    assert pm.list_simulations("ernie") == ["real"]
    assert catalog._simulation_names(pm, "ernie") == ["real"]
    assert [s["name"] for s in catalog.list_simulations(pm, "ernie")] == ["real"]
    assert catalog.subject_detail(pm, "ernie")["n_simulations"] == 1


def test_an_unreadable_sim_folder_stays_listed_and_hides_no_other(pm, monkeypatch):
    locked = pm.simulation("ernie", "locked")
    os.makedirs(locked)
    scandir = os.scandir

    def deny(path="."):
        if os.fspath(path) == locked:
            raise PermissionError(13, "Permission denied", locked)
        return scandir(path)

    monkeypatch.setattr(os, "scandir", deny)
    assert pm.list_simulations("ernie") == ["locked", "real"]
    assert catalog._simulation_names(pm, "ernie") == ["locked", "real"]
