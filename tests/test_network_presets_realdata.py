"""The thalamocortical presets on sub-001's real network (Dataset 000).

What this pins: same-side filtering on real labels, against counts tallied independently of this
code, and the automatic setup those counts give. The tally (2026-12-23) reads neither the edge
list (``pairs``, ``counts``) the presets read nor ``tit``: it walks ``network.npz``'s ``labels``,
the two end regions of each of the 117,779 streamlines, and counts one by one those joining a
thalamus to a parcel of the hand-listed DK40 lobe::

    d = np.load("network.npz"); names = d["names"]; n = Counter()
    for a, b in d["labels"]:
        if a >= 0 and b >= 0: n[frozenset((names[a], names[b]))] += 1

Posterior lobe: left thalamus 832 left (9 edges) + 36 right (4), right thalamus 93 left (5) + 531
right (9), 1,492 in 27 edges. Frontal: left 950 + 104, right 92 + 1,207, so 196 crossed of 2,353.
(sub-CHN's network, pinned here before, is gone from Dataset 000. A re-tracked sub-001 changes
these numbers: tally again.)

Why the synthetic half (``tests/test_network_setup.py``) is not enough: only real labels show that
the preset names match what the network stage writes.

Reads the dataset read-only.
    export TIT_DATASET_000=/path/to/000
    .venv/bin/python -m pytest tests/test_network_presets_realdata.py -q
"""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pytest

from tit.blender.network_setup import resolve_network_setup
from tit.tract.config import Selection
from tit.tract.presets import PRESETS, resolve_preset

ROOT = os.environ.get("TIT_DATASET_000")


@pytest.fixture(scope="module")
def network():
    if not ROOT:
        pytest.skip("skipping: TIT_DATASET_000 is unset")
    path = Path(ROOT, "derivatives/SimNIBS/sub-001/tractography/network.npz")
    if not path.is_file():
        pytest.skip(f"skipping: {path} is missing (TIT_DATASET_000)")
    with np.load(path, allow_pickle=False) as data:
        return [str(n) for n in data["names"]], data["pairs"], data["counts"]


def resolved(network, preset_id: str) -> dict:
    return resolve_preset(next(p for p in PRESETS if p.id == preset_id), *network)


def test_posterior_keeps_the_same_side_and_counts_the_rest_by_direction(
    network,
) -> None:
    out = resolved(network, "posterior_thalamocortical")
    assert out["n_streamlines"] == 832 + 531
    assert out["right_thalamus_to_left_cortex"] == 93
    assert out["left_thalamus_to_right_cortex"] == 36
    assert out["n_streamlines"] + out["n_opposite"] == 1492
    assert out["n_edges"] + len(out["opposite_pairs"]) == 27


def test_frontal_has_the_crossed_count_of_the_tally(network) -> None:
    out = resolved(network, "frontal_thalamocortical")
    assert out["n_opposite"] == 104 + 92
    assert out["n_streamlines"] + out["n_opposite"] == 2353


def test_every_preset_is_choosable_on_this_network(network) -> None:
    assert [p.id for p in PRESETS if resolved(network, p.id)["reason"]] == []


def test_the_reference_network_is_set_up_as_it_was_approved(network) -> None:
    # Left holds more ends: 832 x 2 + 36 + 93 = 1,793 against 531 x 2 + 36 + 93 = 1,191.
    names, pairs, counts = network
    out = resolved(network, "posterior_thalamocortical")
    every = out["pairs"] + out["opposite_pairs"]
    selection = Selection(
        name="posterior_thalamocortical_with_opposite",
        kind="edges",
        regions=out["seeds"],
        pairs=every,
    )
    setup = resolve_network_setup(
        selection,
        {
            (names[a], names[b]): int(n)
            for (a, b), n in zip(pairs.tolist(), counts.tolist())
        },
    )
    values = setup["values"]
    assert setup["n_drawn"] == 1492
    assert values["lateral_side"] == -1
    assert values["highlight_regions"] == out["seeds"]
    assert values["iso_shell_percentile"] == 95.0
