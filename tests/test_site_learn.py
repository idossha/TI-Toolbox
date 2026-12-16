"""The data of the page that teaches TI (/learn/) is scored with the toolbox's own formula.

``dev/build_site_learn.py`` computes every montage's beat from dot products and ranks montages by
Ex-search's score; ``docs/tests/check_learn.py`` holds the page to ``learn-expected.json``. These
tests hold the script to ``tit.calc``, the expected values to the shipped data, and the page's best
montage of the example head to the home page's.
"""

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pytest

from tit.calc import envelope_max

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "dev" / "build_site_learn.py"
DEMO = ROOT / "docs" / "assets" / "demo"


@pytest.fixture(scope="module")
def learn():
    sys.path.insert(0, str(SCRIPT.parent))  # it imports build_site_demo beside it
    spec = importlib.util.spec_from_file_location("build_site_learn", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def expected():
    return json.loads((DEMO / "learn-expected.json").read_text())


@pytest.mark.unit
class TestBeats:
    def test_every_montage_scored_by_tit(self, learn):
        """beats() pairs each montage of montages() with its own two pairs, and gives TI_max."""
        rng = np.random.default_rng(1)
        field = rng.normal(size=(7, 40, 3))
        table = learn.montages(7)
        got = np.concatenate([beat for _, beat in learn.beats(field)])
        for j in rng.choice(len(table), 60, replace=False):
            a, b, c, d = table[j]
            want = envelope_max([field[a] - field[b], field[c] - field[d]])
            np.testing.assert_allclose(got[j], want, rtol=1e-9)

    def test_leading_is_the_exact_order(self, learn):
        """The leaders' scores are Ex-search's, from every element weighted by its volume, best first."""
        rng = np.random.default_rng(2)
        roi, gm = rng.normal(size=(6, 1200, 3)), 0.8 * rng.normal(size=(6, 1500, 3))
        in_roi, in_gm = rng.uniform(1, 3, 1200), rng.uniform(1, 3, 1500)
        table = learn.montages(6)
        found, strength, focality = learn.leading(roi, in_roi, gm, in_gm, sizes=(1000, 1000), count=len(table))
        mean = lambda at, w, m: np.average(envelope_max([at[m[0]] - at[m[1]], at[m[2]] - at[m[3]]]), weights=w)  # noqa: E731
        want = np.array([mean(roi, in_roi, m) for m in table])
        ratio = want / np.array([mean(gm, in_gm, m) for m in table])
        assert found.tolist() == np.argsort(-want * ratio).tolist()
        np.testing.assert_allclose(strength, want[found])
        np.testing.assert_allclose(focality, ratio[found])

    def test_inside_rings_is_a_union(self, learn):
        """Each ring is one region (the left and the right thalamus), as flat.js's within() reads them."""
        rings = [[[0, 0], [10, 0], [10, 10], [0, 10]], [[20, 0], [30, 0], [25, 10]]]
        got = learn.inside_rings(rings, np.array([1.0, 25.0, 15.0, 29.0]), np.array([1.0, 2.0, 5.0, 9.0]))
        assert got.tolist() == [True, True, False, False]


@pytest.mark.unit
class TestShipped:
    def test_heads_beat_matches_expected(self, learn, expected):
        head, data = learn.read_bin(DEMO / "learn-heads.bin")
        unit = head["field"]["unit"]
        for key in ("ernie", "mni"):
            thalamus = data[f"{key}Thalamus"].astype(bool)
            beat = data[f"{key}Beat"].astype(float) * unit
            for m, want in enumerate(expected["heads"][key]):
                assert beat[m][thalamus].mean() == pytest.approx(want["thalamus"], abs=1e-4)
                assert (beat[m][thalamus] > 0.1).mean() == pytest.approx(want["above"], abs=1e-4)
            assert expected["heads"][key][head["best"][key]]["rank"] == 1
            assert head["ranks"][key] == [w["rank"] for w in expected["heads"][key]]

    def test_both_pages_name_one_best_montage(self, learn, expected):
        """The home page's best montage for the thalamus is the one /learn/ calls best for that head."""
        head, _ = learn.read_bin(DEMO / "learn-heads.bin")
        home = json.loads((DEMO / "expected.json").read_text())["targets"]["thalamus"]
        assert {frozenset(p) for p in head["montages"][head["best"]["ernie"]]} == {frozenset(p) for p in home["best"]}
        assert expected["depth"]["best"]["strength"] == pytest.approx(home["strength"], abs=1e-4)

    def test_one_pair_beside_two(self, learn, expected):
        """2 mA in one pair against 1 mA in each of two, over the thalami and the grey matter."""
        search, s = learn.read_bin(DEMO / "search.bin")
        roi, gm = (s[k].astype(float) * search["unit"] for k in ("thalamusAt", "gm"))
        size = lambda at, a, b: 2 * np.linalg.norm(at[a] - at[b], axis=1).mean()  # noqa: E731
        pairs = [(a, b) for a in range(len(roi)) for b in range(a)]
        strongest = max(pairs, key=lambda p: size(roi, *p))
        want = expected["depth"]["onePair"]
        assert size(roi, *strongest) == pytest.approx(want["strength"], abs=1e-4)
        assert size(roi, *strongest) / size(gm, *strongest) == pytest.approx(want["focality"], abs=0.006)

    def test_level_slice_counts(self, learn, expected):
        """On search.bin's level slice, recount what the page writes: 496 pairs, none strongest in the
        thalamus, 269 of 107,880 montages."""
        search, s = learn.read_bin(learn.DEMO / "search.bin")
        first = search["targets"]["thalamus"]
        g = search["slice"]
        inside = s["thalamusInside"].astype(bool).ravel()
        r, c = np.divmod(np.flatnonzero(inside), g["shape"][1])
        thalamus = learn.inside_rings(first["outline"], g["x"] + c * g["step"], g["y"] - r * g["step"])
        field = s["thalamusSlice"].astype(float) * search["unit"]
        got = learn.level_slice_counts(field, thalamus)
        want = expected["levelSlice"]
        for k in ("pairs", "pairsStrongestInThalamus", "pairsBestShare", "montages", "montagesStrongestInThalamus"):
            assert got[k] == want[k], k
