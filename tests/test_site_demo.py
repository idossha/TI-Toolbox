"""The website's demo data is scored with the toolbox's own formula.

``dev/build_site_demo.py`` computes the envelope from dot products, as the page does in the browser;
``docs/tests/check_home.py`` holds the page to what it writes. These tests hold it to ``tit``, and
the opening's cuts to the plane each names.
"""

import importlib.util
from math import comb
from pathlib import Path

import numpy as np
import pytest

from tit.calc import envelope_max

SCRIPT = Path(__file__).resolve().parents[1] / "dev" / "build_site_demo.py"


@pytest.fixture(scope="module")
def demo():
    spec = importlib.util.spec_from_file_location("build_site_demo", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.unit
class TestEnvelope:
    def test_random_fields(self, demo):
        a, b = np.random.default_rng(0).normal(size=(2, 5000, 3))
        got = demo.envelope((a**2).sum(1), (b**2).sum(1), (a * b).sum(1))
        np.testing.assert_allclose(got, envelope_max([a, b]), rtol=1e-9)

    @pytest.mark.parametrize(
        ("a", "b", "expected"),
        [
            ((1, 0, 0), (1, 0, 0), 2.0),  # equal and parallel: full modulation
            ((1, 0, 0), (-1, 0, 0), 2.0),  # the sign of a channel does not matter
            ((3, 0, 0), (0.5, 0, 0), 1.0),  # parallel: twice the weaker field
            ((1, 0, 0), (0, 1, 0), 2**0.5),  # equal and orthogonal: along the bisector
            ((1, 0, 0), (0, 0, 0), 0.0),  # one channel alone does not beat
        ],
    )
    def test_known_cases(self, demo, a, b, expected):
        a, b = np.array([a], float), np.array([b], float)
        got = demo.envelope((a**2).sum(1), (b**2).sum(1), (a * b).sum(1))
        assert got[0] == pytest.approx(expected)
        assert envelope_max([a, b])[0] == pytest.approx(expected)


@pytest.mark.unit
class TestSearch:
    def test_every_montage_once(self, demo):
        table = demo.montages(6)
        assert len(table) == comb(6, 4) * 3
        same = {frozenset({frozenset(m[:2]), frozenset(m[2:])}) for m in table.tolist()}
        assert len(same) == len(table)

    def test_scores_are_means_of_the_envelope(self, demo):
        target, gm = np.random.default_rng(1).normal(size=(2, 5, 40, 3))
        table = demo.montages(5)
        strength, focality = demo.score(target, gm, table)
        for (a, b, c, d), s, f in zip(table, strength, focality):
            want = envelope_max([target[a] - target[b], target[c] - target[d]]).mean()
            rest = envelope_max([gm[a] - gm[b], gm[c] - gm[d]]).mean()
            assert s == pytest.approx(want)
            assert f == pytest.approx(want / rest)


@pytest.mark.unit
class TestCut:
    @pytest.mark.parametrize("target", ["thalamus", "hippocampus", "insula"])
    def test_frame_lies_on_the_cut(self, demo, target):
        z0, y0, slope = demo.OPENING[target]["cut"]
        origin, axes = demo.cut_frame((z0, y0, slope))
        np.testing.assert_allclose(axes @ axes.T, np.eye(3), atol=1e-12)
        for u, v in [(0, 0), (30, -40), (-50, 60)]:
            x, y, z = origin + u * axes[0] + v * axes[1]
            assert z == pytest.approx(z0 + slope * (y - y0))
            assert x == pytest.approx(u)
