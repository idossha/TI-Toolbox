"""An EEG net may be named with or without ``.csv`` wherever a config takes one.

Before 2026-12-23 each kind took one form: a simulation refused ``GSN-HydroCel-185``, a
leadfield and a forward solution looked for ``GSN-HydroCel-185.csv.csv``, and a flex-search
mapping saved under the bare name was refused by the simulation it was made for.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tit import catalog
from tit.jobs.preflight import preflight
from tit.opt.config import FlexConfig
from tit.opt.leadfield import LeadfieldGenerator
from tit.opt.leadfield_config import LeadfieldConfig
from tit.paths import eeg_net_file, eeg_net_stem, get_path_manager
from tit.sim.config import Montage, MontageMode
from tit.sim.montage_sources import resolve_flex_montage
from tit.sim.utils import list_montage_names, load_montages, upsert_montage
from tit.source.config import ForwardConfig
from tit.tools.montage_visualizer import is_skipped_net

SID = "101"
STEM = "GSN-HydroCel-185"
FILE = f"{STEM}.csv"
PAIRS = [["E1", "E2"], ["E3", "E4"]]
FORMS = pytest.mark.parametrize("net", [STEM, FILE])


@pytest.fixture()
def pm(tmp_path: Path):
    pm = get_path_manager(str(tmp_path))
    cap = Path(pm.eeg_positions(SID)) / FILE
    cap.parent.mkdir(parents=True)
    cap.write_text(
        "".join(f"Electrode,{10 * i},0,0,E{i}\n" for i in range(1, 5)),
    )
    (Path(pm.m2m(SID)) / f"{SID}.msh").touch()
    return pm


@pytest.mark.parametrize(
    "given, file, stem",
    [
        (STEM, FILE, STEM),
        (FILE, FILE, STEM),
        ("cap.CSV", "cap.CSV", "cap"),
        ("easycap.v2", "easycap.v2.csv", "easycap.v2"),
    ],
)
def test_the_two_forms(given: str, file: str, stem: str) -> None:
    assert (eeg_net_file(given), eeg_net_stem(given)) == (file, stem)


@FORMS
def test_every_config_holds_the_one_form_its_outputs_are_named_by(net: str) -> None:
    for mode in (MontageMode.NET, MontageMode.FLEX_MAPPED):
        assert Montage("m", mode, PAIRS, eeg_net=net).eeg_net == FILE
    assert LeadfieldConfig(SID, eeg_net=net).eeg_net == STEM
    assert ForwardConfig(eeg_net=net).eeg_net == STEM
    assert LeadfieldGenerator(SID, electrode_cap=net).electrode_cap == STEM


@FORMS
@pytest.mark.parametrize(
    "kind, config",
    [
        (
            "sim",
            lambda net: {
                "montages": [
                    {
                        "name": "m",
                        "mode": "net",
                        "eeg_net": net,
                        "electrode_pairs": PAIRS,
                    }
                ]
            },
        ),
        (
            "flex",
            lambda net: {
                "enable_mapping": True,
                "eeg_net": net,
                "avoid_landmark_regions": False,
            },
        ),
        ("leadfield", lambda net: {"eeg_net": net}),
        (
            "source",
            lambda net: {
                "mode": "forward",
                "subject_ids": [SID],
                "forward": {"eeg_net": net},
            },
        ),
    ],
)
def test_preflight_finds_the_net_under_either_form(pm, kind, config, net) -> None:
    body = {"subject_id": SID, **config(net)}
    assert preflight(kind, body, pm.project_dir) == []


@FORMS
@pytest.mark.parametrize("recorded", [STEM, FILE])
def test_a_flex_mapping_is_simulated_whichever_form_it_was_saved_under(
    pm, net: str, recorded: str
) -> None:
    run = Path(pm.flex_search_run(SID, "run"))
    run.mkdir(parents=True)
    (run / f"electrode_mapping_{STEM}.json").write_text(
        json.dumps(
            {
                "mapped_labels": ["E1", "E2", "E3", "E4"],
                "channel_array_indices": [[0, 0], [0, 1], [1, 0], [1, 1]],
                "eeg_net": recorded,
            }
        )
    )
    assert [m["eeg_net"] for m in catalog._flex_mappings(str(run))] == [FILE]
    montage = resolve_flex_montage(pm, SID, "run", "mapped", eeg_net=net)
    assert montage.eeg_net == FILE
    assert [list(pair) for pair in montage.electrode_pairs] == PAIRS
    assert [p.name for p in run.iterdir()] == [f"electrode_mapping_{STEM}.json"]


@FORMS
def test_saved_montages_are_found_under_either_form(pm, net: str) -> None:
    upsert_montage(eeg_net=net, montage_name="m", electrode_pairs=PAIRS, mode="U")
    for form in (STEM, FILE):
        upsert_montage(eeg_net=form, montage_name="m", electrode_pairs=PAIRS, mode="U")
        assert list_montage_names(form, mode="U") == ["m"]
        assert [m.eeg_net for m in load_montages(["m"], form)] == [FILE]


def test_a_flex_config_records_the_net_file_name() -> None:
    roi = FlexConfig.SphericalROI(x=0, y=0, z=0, radius=5)
    electrode = FlexConfig.ElectrodeConfig()
    config = FlexConfig(
        subject_id=SID,
        goal="mean",
        postproc="max_TI",
        current_mA=1.0,
        electrode=electrode,
        roi=roi,
        enable_mapping=True,
        eeg_net=STEM,
        skin_visualization_net=STEM,
    )
    assert (config.eeg_net, config.skin_visualization_net) == (FILE, FILE)


@pytest.mark.parametrize("net", ["EEG10-20_extended_SPM12", "easycap_BC_TMS64_X21"])
def test_a_net_with_no_drawing_is_skipped_under_either_form(net: str) -> None:
    assert is_skipped_net(net) and is_skipped_net(f"{net}.csv")
