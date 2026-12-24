"""The website's demo data is scored with the toolbox's own formula.

``dev/build_site_demo.py`` computes the envelope from dot products, as the page does in the browser;
``docs/tests/check_home.py`` holds the page to what it writes. These tests hold it to ``tit``, and
the opening's cuts to the plane each names.
"""

import importlib.util
import json
import shutil
import subprocess
import zlib
from math import comb
from pathlib import Path

import numpy as np
import pytest

from tit.calc import envelope_max

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "dev" / "build_site_demo.py"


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
    @pytest.mark.parametrize("cut", [(18.0, 10.0, 0.10), (2.0, 7.0, -0.075), (14.0, 28.0, 0.20)])
    def test_frame_lies_on_the_cut(self, demo, cut):
        z0, y0, slope = cut
        origin, axes = demo.cut_frame((z0, y0, slope))
        np.testing.assert_allclose(axes @ axes.T, np.eye(3), atol=1e-12)
        for u, v in [(0, 0), (30, -40), (-50, 60)]:
            x, y, z = origin + u * axes[0] + v * axes[1]
            assert z == pytest.approx(z0 + slope * (y - y0))
            assert x == pytest.approx(u)


#: The page's own functions (docs/assets/js/home/field.js), run in node over [aa, bb, ab] rows.
PAGE = """
import { readFileSync } from 'node:fs';
const code = readFileSync(process.argv[1], 'utf8');
const { envelope, alongBeat } = await import('data:text/javascript;base64,' + Buffer.from(code).toString('base64'));
const rows = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(rows.map((r) => [envelope(...r), ...alongBeat(...r)])));
"""


def on_the_page(a, b):
    rows = np.stack([(a**2).sum(1), (b**2).sum(1), (a * b).sum(1)], 1).tolist()
    out = subprocess.run(
        ["node", "--input-type=module", "-e", PAGE, str(ROOT / "docs/assets/js/home/field.js")],
        input=json.dumps(rows), capture_output=True, text=True, check=True,
    )
    return np.array(json.loads(out.stdout)).T


def cut_fields(path):
    """Both pairs' fields (V/m, 1 mA each) at every brain point of an opening's cut."""
    raw = zlib.decompress(path.read_bytes(), -15)
    size = int.from_bytes(raw[:4], "little")
    head = json.loads(raw[4 : 4 + size])

    def array(name):
        spec = head["arrays"][name]
        return np.frombuffer(
            raw, "<" + spec["type"], int(np.prod(spec["shape"])), 4 + size + spec["at"]
        ).reshape(spec["shape"])

    inside = array("inside").ravel() > 0
    return [
        array(k).reshape(3, -1).T[inside] * head["field"]["unit"]
        for k in ("blue", "yellow")
    ]


@pytest.mark.unit
@pytest.mark.skipif(shutil.which("node") is None, reason="node runs the page's code")
class TestBeatPlot:
    """The home page's TI_max, and the wave its bracket stands on."""

    def check(self, a, b):
        ti, beat_a, beat_b = on_the_page(a, b)
        want_ti = envelope_max([a, b])
        np.testing.assert_allclose(ti, want_ti, atol=1e-9)
        # The envelope of the wave drawn swings by TI_max ...
        np.testing.assert_allclose(
            beat_a + beat_b - np.abs(beat_a - beat_b), want_ti, atol=1e-9
        )
        # ... and it is made of the two fields along tit's own direction for TI_max.
        _, n = envelope_max([a, b], return_direction=True)
        some = want_ti > 1e-9
        for got, field in ((beat_a, a), (beat_b, b)):
            np.testing.assert_allclose(
                got[some], np.abs((field * n).sum(1))[some], atol=1e-6
            )

    @pytest.mark.parametrize("split", [-0.8, -0.4, 0.0, 0.4, 0.8])
    def test_every_point_of_the_slice(self, split):
        files = sorted((ROOT / "docs/assets/demo").glob("opening-*.bin"))
        assert files
        for path in files:
            a, b = cut_fields(path)
            assert len(a) > 5000
            self.check(a * (1 + split), b * (1 - split))

    def test_random_fields(self):
        self.check(*np.random.default_rng(2).normal(size=(2, 5000, 3)))
