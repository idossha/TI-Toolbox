"""The data of the page that teaches TI (/learn/) is scored with the toolbox's own formula.

``dev/build_site_learn.py`` computes every montage's beat from dot products and ranks montages by
Ex-search's score; ``docs/tests/check_learn.py`` holds the page to ``learn-expected.json``. These
tests hold the script to ``tit.calc``, the expected values to the shipped data, and the page's best
montage of the example head to the home page's.
"""

import importlib.util
import json
import shutil
import subprocess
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

    def test_inside_rings_is_a_union(self, learn):
        """Each ring is one region (the left and the right thalamus), as flat.js's within() reads them."""
        rings = [[[0, 0], [10, 0], [10, 10], [0, 10]], [[20, 0], [30, 0], [25, 10]]]
        got = learn.inside_rings(rings, np.array([1.0, 25.0, 15.0, 29.0]), np.array([1.0, 2.0, 5.0, 9.0]))
        assert got.tolist() == [True, True, False, False]


@pytest.mark.unit
class TestShipped:
    def test_the_heads_beat(self, learn, expected):
        """Each head's beat fills its brain on the cut, and its two numbers are the page's."""
        head, data = learn.read_bin(DEMO / "learn-heads.bin")
        assert [tuple(p) for p in head["montage"]] == list(learn.HOME)
        for key in ("first", "second"):
            assert len(data[f"{key}Beat"]) == data[f"{key}Inside"].sum()
            assert {k: head["heads"][key][k] for k in ("strength", "focality")} == expected["heads"][key]

    def test_the_strongest_montage(self, learn, expected):
        """The fields of "What is known": of every montage, scored again with the toolbox's formula."""
        search, s = learn.read_bin(DEMO / "search.bin")
        at = s["thalamusAt"].astype(float) * search["unit"]
        of = lambda m: envelope_max([at[m[0]] - at[m[1]], at[m[2]] - at[m[3]]])  # noqa: E731
        table = learn.montages(len(at))
        top = max((k + int(b.mean(1).argmax()) for k, b in learn.beats(at)), key=lambda j: of(table[j]).mean())
        want = expected["depth"]
        assert of(table[top]).mean() == pytest.approx(want["strongest"]["strength"], abs=1e-4)
        assert of(table[top]).max() == pytest.approx(want["strongest"]["peak"], abs=1e-4)
        assert of([learn.POOL.index(x) for p in learn.HOME for x in p]).mean() == pytest.approx(want["home"], abs=1e-4)

    def test_both_pages_name_one_best_montage(self, learn, expected):
        """The home page's best montage for the thalamus is the one /learn/ scores for that head."""
        home = json.loads((DEMO / "expected.json").read_text())["targets"]["thalamus"]
        assert expected["depth"]["best"]["strength"] == pytest.approx(home["strength"], abs=1e-4)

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


@pytest.mark.unit
class TestConceptsAndReferences:
    """A citation that names no reference would vanish from the page without a word."""

    @pytest.fixture(scope="class")
    def data(self):
        yaml = pytest.importorskip("yaml")
        read = lambda name: yaml.safe_load(
            (ROOT / "docs" / "_data" / name).read_text(encoding="utf-8")
        )
        return read("concepts.yml"), [
            r for field in read("references.yml") for r in field["items"]
        ]

    def test_every_citation_names_a_reference(self, data):
        concepts, references = data
        keys = {r["key"] for r in references}
        for group in concepts:
            for c in group["items"]:
                assert c["refs"], c["term"]
                assert set(c["refs"]) <= keys, c["term"]

    def test_every_reference_has_one_address(self, data):
        for r in data[1]:
            assert ("doi" in r) != ("url" in r), r["key"]

    def test_no_reference_stands_twice(self, data):
        for what in ("key", "by", "doi", "url"):
            values = [r[what].lower() for r in data[1] if what in r]
            assert len(values) == len(set(values)), what


@pytest.mark.unit
def test_lesson_shows_the_default_in_the_reported_range():
    tissues = json.loads((ROOT / "docs/_data/tissue_conductivity.json").read_text())
    page = (ROOT / "docs/_includes/tissue/ranges.html").read_text()
    for t in tissues["tissues"]:
        assert f"{t['name']} <span>{t['simnibs']:g}, reported " in page
    assert "IT'IS" not in page


@pytest.mark.unit
@pytest.mark.skipif(shutil.which("node") is None, reason="node runs the page's code")
@pytest.mark.parametrize("d", [0, 1, 10, 40])
@pytest.mark.parametrize("b", [1, 0.6, 0.15])
def test_the_beats_spectra(d, b):
    """The lines the beat lesson draws are those of a Fourier transform of the two fields' sum, equal or not, plain
    and rectified; where it draws none below 1,990 Hz there is no power, the constant part aside."""
    code = (
        "const { lines } = await import('data:text/javascript;base64,' + Buffer.from("
        "(await import('node:fs')).readFileSync(process.argv[1])).toString('base64'));"
        "console.log(JSON.stringify(lines(2000, +process.argv[2], 1, +process.argv[3])));"
    )
    file = ROOT / "docs/assets/js/learn/spectrum.js"
    out = subprocess.run(["node", "--input-type=module", "-e", code, str(file), str(d), str(b)], capture_output=True, text=True, check=True)
    drawn = json.loads(out.stdout)
    t = np.arange(2**20) / 2**20  # 1 s, so that bin k is k Hz
    both = np.cos(2 * np.pi * 2000 * t) + b * np.cos(2 * np.pi * (2000 + d) * t)
    for name, wave in (("sum", both), ("rectified", np.maximum(both, 0))):
        size = 2 * np.abs(np.fft.rfft(wave)) / len(t)
        for hertz, amplitude in drawn[name]:
            assert size[hertz] == pytest.approx(amplitude, abs=1e-4), (name, hertz)
        size[0] = size[[hertz for hertz, _ in drawn[name]]] = 0
        assert 20 * np.log10(size[:1990].max() + 1e-12) < -40, name
