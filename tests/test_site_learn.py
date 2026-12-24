"""The data of the page that teaches TI (/learn/) is scored with the toolbox's own formula.

``dev/build_site_learn.py`` computes every montage's beat from dot products and ranks montages by
Ex-search's score; ``docs/tests/check_learn.py`` holds the page to ``learn-expected.json``. These
tests hold the script to ``tit.calc``, the expected values to the shipped data, and the page's best
montage of the example head to the home page's.
"""

import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from tit.calc import envelope, envelope_max, hf_peak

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
class TestFieldVectors:
    """The numbers of the direction lesson and of the Field vectors page: the lesson's point read again from
    opening-thalamus.bin, every example by tit.calc (the script uses Grossman's two cases and a grid)."""

    def test_the_lesson_point(self, learn, expected):
        head, s = learn.read_bin(DEMO / "opening-thalamus.bin")
        f = head["field"]
        axes = np.array(head["axes"])
        columns = s["inside"].shape[1]
        want = expected["vectors"]["lesson"]
        x, y = want["mm"]
        i = round((f["y"] - y) / f["step"]) * columns + round((x - f["x"]) / f["step"])
        a, b = ((s[k].reshape(3, -1).T[i] * f["unit"]) @ axes.T for k in ("blue", "yellow"))
        assert want["blue"] == pytest.approx(np.linalg.norm(a), abs=1e-4)
        assert want["yellow"] == pytest.approx(np.linalg.norm(b), abs=1e-4)
        assert want["tiMax"] == pytest.approx(envelope_max([a[None], b[None]])[0], abs=1e-4)
        assert want["head"]["tiMax"] == want["tiMax"]
        assert want["head"]["hfPeak"] == pytest.approx(hf_peak([a[None], b[None]])[0], abs=1e-4)
        assert want["head"]["sum"] == pytest.approx(np.linalg.norm(a) + np.linalg.norm(b), abs=1e-4)
        assert want["angle"] == pytest.approx(np.degrees(np.arctan2(np.linalg.norm(np.cross(a, b)), abs(a @ b))), abs=0.05)
        for k, v in (("blue", a), ("yellow", b)):
            assert want["outOfPlane"][k] == pytest.approx(np.degrees(np.arctan2(abs(v[2]), np.hypot(v[0], v[1]))), abs=0.05)
        assert want["place"] == "left thalamus"

    def test_every_example(self, learn, expected):
        presets = expected["vectors"]["presets"]
        assert set(presets) == set(learn.LAB_PRESETS)
        for name, (e1, e2, th) in learn.LAB_PRESETS.items():
            want = presets[name]
            E = [np.array([[*e1, 0.0]]), np.array([[*e2, 0.0]])]
            n = np.array([np.cos(np.radians(th)), np.sin(np.radians(th)), 0.0])
            ti, best = envelope_max(E, return_direction=True)
            assert want["tiMax"] == pytest.approx(ti[0], abs=1e-4), name
            assert want["tiNormal"] == pytest.approx(envelope(E, n)[0], abs=1e-4), name
            assert want["hfPeak"] == pytest.approx(hf_peak(E)[0], abs=1e-4), name
            assert want["hfPeakCarrierOnly"] == pytest.approx(hf_peak(E, coherent=True)[0], abs=1e-4), name
            assert want["sum"] == pytest.approx(np.linalg.norm(e1) + np.linalg.norm(e2), abs=1e-4), name
            if want["toBest"] is not None:
                assert want["toBest"] == pytest.approx(np.degrees(np.arccos(min(1.0, abs(best[0] @ n)))), abs=0.1), name

    def test_the_examples_show_what_their_names_say(self, expected):
        p = expected["vectors"]["presets"]
        assert p["eqpar"]["tiMax"] == pytest.approx(p["eqpar"]["sum"])  # equal and parallel: all of both
        assert p["uneqpar"]["tiMax"] == pytest.approx(2 * 0.12)  # parallel: twice the weaker
        assert p["opp"]["hfPeakCarrierOnly"] < p["opp"]["hfPeak"]  # opposed: in phase they cancel in part
        assert p["miss"]["tiNormal"] < 0.01 < p["miss"]["toBest"] - 45  # n misses n*

    def test_the_limits_keep_the_drawing_in_its_pictures(self, learn, expected):
        """lab.js lets |E1| + |E2| reach MOST rings and no field go under LEAST. Nothing drawn reaches farther
        from the middle than |E1| + |E2| (the lobe 2 min(|a|, |b|), |a| + |b|, E(t)), so at the limit a tip and
        its label, 10 units beyond it and a word of 30 at most, stay in the 440-unit picture; every trace curve,
        at most |E1| + |E2| from zero on the fixed axis, stays between the moment's line's ends (14 to 222); and
        every example lies inside the limits as it is. check_learn.py checks the page against the same limits."""
        js = (ROOT / "docs" / "assets" / "js" / "learn" / "lab.js").read_text()
        num = lambda pattern: [float(x) for x in re.search(pattern, js).groups()]  # noqa: E731
        (most,), (least,), (c,), (r0,) = (num(rf"const {k} = ([\d.]+);") for k in ("MOST", "LEAST", "C", "R0"))
        (mid,), (height, at) = num(r"const MID = (\d+);"), num(r"const Y = .*\* (\d+)\) / ([\d.]+);")
        assert 0 < least < most / 2
        assert most * r0 + 10 + 30 <= c
        assert 14 <= mid - most * height / at and mid + most * height / at <= 222
        check = (ROOT / "docs" / "tests" / "check_learn.py").read_text()
        assert [float(x) for x in re.search(r"LAB_MOST, LAB_LEAST = ([\d.]+), ([\d.]+)", check).groups()] == [most, least]
        head_unit = float(re.search(r"HEAD_UNIT = ([\d.]+);", (ROOT / "docs" / "assets" / "js" / "learn" / "vectors.js").read_text()).group(1))
        lesson = expected["vectors"]["lesson"]
        examples = {k: (np.hypot(*e1), np.hypot(*e2), 1.0) for k, (e1, e2, _) in learn.LAB_PRESETS.items()}
        examples["head"] = (lesson["blue"], lesson["yellow"], head_unit)
        for name, (a, b, unit) in examples.items():
            assert a + b <= most * unit and min(a, b) >= least * unit, name


@pytest.mark.unit
class TestBeatLesson:
    """The beat lesson at its three named points (learn-expected.json "beat", which check_learn.py holds the
    page to): read again from opening-thalamus.bin, the map's own field, and scored by tit.calc. The traces
    are the fields along n*: their envelope swings by TI_max, the map's value at the point."""

    def test_the_three_points(self, learn, expected):
        head, s = learn.read_bin(DEMO / "opening-thalamus.bin")
        f = head["field"]
        inside = s["inside"].astype(bool).ravel()
        columns = s["inside"].shape[1]
        blue, yellow = (s[k].reshape(3, -1).T * f["unit"] for k in ("blue", "yellow"))
        beat = envelope_max([blue[inside], yellow[inside]])
        phase = np.linspace(0, 2 * np.pi, 20001)
        assert set(expected["beat"]) == {"blue", "strongest", "yellow"}
        for go, want in expected["beat"].items():
            x, y = want["mm"]
            i = round((f["y"] - y) / f["step"]) * columns + round((x - f["x"]) / f["step"])
            assert inside[i], go
            e1, e2 = blue[i], yellow[i]
            ti, best = envelope_max([e1[None], e2[None]], return_direction=True)
            n = best[0] * np.sign(e1 @ best[0])  # turned so that the blue field along n* is positive
            a, b = e1 @ n, e2 @ n
            assert want["tiMax"] == pytest.approx(ti[0], abs=2e-6), go
            assert want["blue"] == pytest.approx(np.linalg.norm(e1), abs=2e-6), go
            assert want["yellow"] == pytest.approx(np.linalg.norm(e2), abs=2e-6), go
            assert want["angle"] == pytest.approx(np.degrees(np.arctan2(np.linalg.norm(np.cross(e1, e2)), e1 @ e2)), abs=0.01), go
            assert (want["a"], want["b"]) == pytest.approx((a, b), abs=2e-6), go
            assert want["hfPeak"] == pytest.approx(hf_peak([e1[None], e2[None]])[0], abs=2e-6), go
            # The envelope of a cos(w t) + b cos((w + dw) t), over a beat: its top, its bottom, its swing.
            size = np.abs(a + b * np.exp(1j * phase))
            assert want["peak"] == pytest.approx(size.max(), abs=2e-6), go
            assert want["trough"] == pytest.approx(size.min(), abs=2e-6), go
            assert size.max() - size.min() == pytest.approx(envelope([e1[None], e2[None]], n[None])[0], abs=2e-6), go
            assert want["peak"] - want["trough"] == pytest.approx(want["tiMax"], abs=4e-6), go
        assert expected["beat"]["strongest"]["tiMax"] == pytest.approx(beat.max(), abs=2e-6)
        assert expected["beat"]["strongest"]["place"] == "right thalamus"
        assert f"{beat.max():.2f}" == f"{head['top']:.2f}"  # the map's color scale tops at the strongest beat
        near_blue, near_yellow = expected["beat"]["blue"], expected["beat"]["yellow"]
        assert near_blue["blue"] > 3 * near_blue["yellow"] and near_yellow["yellow"] > 3 * near_yellow["blue"]

    @pytest.mark.skipif(shutil.which("node") is None, reason="node runs the page's code")
    def test_the_pages_maths(self):
        """The lab's TI_max and n* (lab.js) and the lessons' TI_max and fields along n* (home/field.js
        envelope, alongBeat with the sign beat.js gives it), run by node on 2000 random pairs of fields and on
        right angles, against tit.calc to 1e-9."""
        rng = np.random.default_rng(3)
        pairs = [(rng.normal(size=2) * rng.uniform(0.05, 1), rng.normal(size=2) * rng.uniform(0.05, 1)) for _ in range(2000)]
        pairs += [(np.array([0.3, 0.0]), np.array([0.0, 0.2])), (np.array([0.3, 0.1]), np.array([-0.1, 0.3]))]
        code = (
            "const [lab, field] = await Promise.all(process.argv.slice(1, 3).map((f) => import('file://' + f)));"
            "const pairs = JSON.parse((await import('node:fs')).readFileSync(0));"
            "console.log(JSON.stringify(pairs.map(([e1, e2]) => { const w = lab.nvec(lab.bestDir(e1, e2));"
            " const [aa, bb, ab] = [lab.dot(e1, e1), lab.dot(e2, e2), lab.dot(e1, e2)]; const [a, b] = field.alongBeat(aa, bb, ab);"
            " return [lab.tiMax(e1, e2), lab.eam(lab.dot(e1, w), lab.dot(e2, w)), field.envelope(aa, bb, ab), a, ab < 0 ? -b : b]; })));"
        )
        files = [str(ROOT / "docs/assets/js/learn/lab.js"), str(ROOT / "docs/assets/js/home/field.js")]
        run = subprocess.run(["node", "--input-type=module", "-e", code, *files],
                             input=json.dumps([[p.tolist(), q.tolist()] for p, q in pairs]),  # Linux caps one argument at 128 KiB
                             capture_output=True, text=True, check=True)
        for (p, q), (ti, at_best, env, a, b) in zip(pairs, json.loads(run.stdout)):
            E = [np.array([[*p, 0.0]]), np.array([[*q, 0.0]])]
            want, best = envelope_max(E, return_direction=True)
            assert ti == pytest.approx(want[0], abs=1e-9)
            assert at_best == pytest.approx(want[0], abs=1e-9)  # n* is a direction of TI_max
            assert env == pytest.approx(want[0], abs=1e-9)
            n = best[0] * np.sign(E[0][0] @ best[0])
            if abs(p @ q) > 1e-12:  # at right angles there are two n*, with fields equal in size along both
                assert (a, b) == pytest.approx((E[0][0] @ n, E[1][0] @ n), abs=1e-9)
            assert abs(a) + abs(b) - abs(abs(a) - abs(b)) == pytest.approx(want[0], abs=1e-9)

    @pytest.mark.skipif(shutil.which("node") is None, reason="node runs the page's code")
    def test_equal_and_opposed_fields(self):
        """The lab's TI_max and n* (lab.js) for equal and opposed fields on the keys' 0.01 V/m grid, and for fields a few ulp
        to 1e-3 off them: finite, TI_max the largest beat of a direction search (to 1e-9), n* a direction that has it and
        TI_max at most hf_peak. Rounding puts such fields on either side of the line between the formula's two cases,
        and the second is 0 / 0 for equal ones."""
        ij = np.stack(np.meshgrid(np.arange(-90, 91), np.arange(-90, 91)), -1).reshape(-1, 2) / 100
        e = ij[(np.hypot(*ij.T) >= 0.05) & (np.hypot(*ij.T) <= 0.95)]
        rng = np.random.default_rng(5)
        some = e[rng.choice(len(e), 400)]
        near = [some * (1 + k * np.finfo(float).eps * rng.choice([-1, 1], some.shape)) for k in (1, 2, 4)]
        near += [some + off * rng.normal(size=some.shape) for off in (1e-15, 1e-13, 1e-12, 1e-10, 1e-8, 1e-6, 1e-5, 1e-4, 1e-3)]
        e1 = np.concatenate([e, *[some] * len(near)])
        e2 = np.concatenate([e, *near])
        e1, e2 = np.concatenate([e1, e1]), np.concatenate([e2, -e2])
        assert len(e1) > 55_200
        code = (
            "const lab = await import('file://' + process.argv[1]); const pairs = JSON.parse((await import('node:fs')).readFileSync(0));"
            "console.log(JSON.stringify(pairs.map(([e1, e2]) => [lab.tiMax(e1, e2), lab.bestDir(e1, e2)])));"
        )
        run = subprocess.run(["node", "--input-type=module", "-e", code, str(ROOT / "docs/assets/js/learn/lab.js")],
                             input=json.dumps(np.stack([e1, e2], 1).tolist()), capture_output=True, text=True, check=True)
        got, best = np.array(json.loads(run.stdout), float).T
        assert np.isfinite(got).all() and np.isfinite(best).all(), f"{(~np.isfinite(got)).sum()} of {len(got)} are not finite"

        def beat(angle):
            n = np.stack([np.cos(angle), np.sin(angle)], -1)
            return 2 * np.minimum(abs((e1[:, None] * n).sum(-1)), abs((e2[:, None] * n).sum(-1)))

        at, step = np.zeros(len(e1)), np.pi / 2  # the best of 181 directions, then again round it, ever closer
        while step > 1e-9:
            angles = at[:, None] + np.linspace(-step, step, 181)
            at = angles[np.arange(len(at)), beat(angles).argmax(1)]
            step /= 60
        want = beat(at[:, None])[:, 0]
        np.testing.assert_allclose(got, want, rtol=0, atol=1e-9)
        np.testing.assert_allclose(beat(np.radians(best)[:, None])[:, 0], want, rtol=0, atol=1e-9)
        assert np.all(got <= np.maximum(np.linalg.norm(e1 + e2, axis=1), np.linalg.norm(e1 - e2, axis=1)) + 1e-9)
        off = np.degrees(np.arctan2(e1[:, 1], e1[:, 0])) - best
        assert np.abs((off + 90) % 180 - 90)[np.minimum(np.linalg.norm(e1 - e2, axis=1), np.linalg.norm(e1 + e2, axis=1)) < 1e-9].max() < 1e-3  # along them, degrees


@pytest.mark.unit
class TestEquations:
    """The equations the Field vectors page shows, on random fields, against tit.calc: the forms the page
    writes agree with each other, with the time domain and with the toolbox (verify_equations.py of the
    page's first, standalone version)."""

    @pytest.fixture(scope="class")
    def fields(self):
        rng = np.random.default_rng(0)
        E1 = rng.normal(size=(4000, 3))
        E2 = rng.normal(size=(4000, 3)) * rng.uniform(0.05, 1.5, size=(4000, 1))  # unequal carriers
        n = rng.normal(size=(4000, 3))
        return E1, E2, n / np.linalg.norm(n, axis=1, keepdims=True)

    def test_beat_along_a_direction(self, fields):
        """|(|a+b| - |a-b|)| = 2 min(|a|, |b|) = the swing of the envelope over a beat = tit.calc.envelope."""
        E1, E2, n = fields
        a, b = np.einsum("ij,ij->i", E1, n), np.einsum("ij,ij->i", E2, n)
        two_min = 2 * np.minimum(abs(a), abs(b))
        np.testing.assert_allclose(abs(abs(a + b) - abs(a - b)), two_min, atol=1e-12)
        phase = np.linspace(0, 2 * np.pi, 4001)[None, :]
        env = np.sqrt(a[:, None] ** 2 + b[:, None] ** 2 + 2 * a[:, None] * b[:, None] * np.cos(phase))
        np.testing.assert_allclose(env.max(1) - env.min(1), two_min, atol=1e-6)
        np.testing.assert_allclose(envelope([E1, E2], n), two_min, atol=1e-12)

    def test_ti_max_is_the_largest_beat(self, fields):
        """The page's closed form = tit.calc.envelope_max, never below the beat along any of 20000 directions."""
        E1, E2, _ = fields
        m = np.minimum(np.linalg.norm(E1, axis=1), np.linalg.norm(E2, axis=1))
        cross = np.linalg.norm(np.cross(E1, E2), axis=1)
        low = np.minimum(np.linalg.norm(E1 - E2, axis=1), np.linalg.norm(E1 + E2, axis=1))
        closed = np.where(m <= np.sqrt(abs(np.einsum("ij,ij->i", E1, E2))), 2 * m, 2 * cross / low)
        np.testing.assert_allclose(envelope_max([E1, E2]), closed, rtol=1e-9)
        dirs = np.random.default_rng(1).normal(size=(20000, 3))
        dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
        brute = np.array([np.max(2 * np.minimum(abs(dirs @ E1[i]), abs(dirs @ E2[i]))) for i in range(300)])
        assert np.all(brute <= closed[:300] * (1 + 1e-9))
        assert np.all(brute >= closed[:300] * 0.98)  # 20000 directions come within 2 %

    def test_hf_peak_and_the_ordering(self, fields):
        """hf_peak = max(|E1+E2|, |E1-E2|) = sqrt(|E1|^2 + |E2|^2 + 2|E1.E2|); coherent, |E1+E2|; and
        TI_normal <= TI_max <= hf_peak <= |E1| + |E2|."""
        E1, E2, n = fields
        hf = hf_peak([E1, E2])
        dot = np.einsum("ij,ij->i", E1, E2)
        np.testing.assert_allclose(hf, np.maximum(np.linalg.norm(E1 + E2, axis=1), np.linalg.norm(E1 - E2, axis=1)), atol=1e-12)
        np.testing.assert_allclose(hf, np.sqrt((E1**2).sum(1) + (E2**2).sum(1) + 2 * abs(dot)), atol=1e-12)
        np.testing.assert_allclose(hf_peak([E1, E2], coherent=True), np.linalg.norm(E1 + E2, axis=1), atol=1e-12)
        ti, normal = envelope_max([E1, E2]), envelope([E1, E2], n)
        assert np.all(normal <= ti + 1e-12)
        assert np.all(ti <= hf + 1e-12)
        assert np.all(hf <= np.linalg.norm(E1, axis=1) + np.linalg.norm(E2, axis=1) + 1e-12)

    def test_hf_peak_is_the_largest_magnitude(self, fields, learn):
        """hf_peak = max_t |E(t)| = max over n of the peak of E(t).n, |a| + |b| = max(|E1+E2|, |E1-E2|); the
        largest |E(t)| in a carrier cycle is the half long axis of the ellipse that the page draws, E1 cos w +
        E2 cos(w + phase), and reaches hf_peak; the envelope along n*
        peaks lower in general, as in the first example, so the dashed hf_peak line stands above it there."""
        E1, E2, _ = (f[:200] for f in fields)
        hf = hf_peak([E1, E2])
        w = np.linspace(0, 2 * np.pi, 181)
        for e1, e2, want in zip(E1, E2, hf):
            phase = np.linspace(0, 2 * np.pi, 181)[:, None, None]
            r = e1 * np.cos(w)[None, :, None] + e2 * np.cos(w[None, :, None] + phase)  # (phase, w, 3)
            mags = np.linalg.norm(r, axis=2)
            p_, q_ = e1 + e2 * np.cos(phase[:, 0]), -e2 * np.sin(phase[:, 0])
            pp, qq, pq = (p_**2).sum(1), (q_**2).sum(1), (p_ * q_).sum(1)
            axis = np.sqrt((pp + qq) / 2 + np.hypot((pp - qq) / 2, pq))
            assert np.all(mags.max(1) <= axis + 1e-12) and np.all(mags.max(1) >= axis * np.cos(np.pi / 180) - 1e-12)  # w on a 2-degree grid
            assert axis.max() == pytest.approx(want, rel=1e-12)  # phase 0 and pi are on the grid
            n = np.random.default_rng(2).normal(size=(4000, 3))
            n /= np.linalg.norm(n, axis=1, keepdims=True)
            peaks = abs(n @ e1) + abs(n @ e2)
            assert peaks.max() <= want * (1 + 1e-12) and peaks.max() >= want * 0.98
        e1, e2, _ = learn.LAB_PRESETS["study"]
        E = [np.array([[*e1, 0.0]]), np.array([[*e2, 0.0]])]
        _, best = envelope_max(E, return_direction=True)
        along_best = abs(np.array([*e1, 0.0]) @ best[0]) + abs(np.array([*e2, 0.0]) @ best[0])
        assert along_best < hf_peak(E)[0] - 0.05  # 0.610 against 0.672 V/m: the reader's question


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

    def test_every_list_on_a_page_names_references(self, data):
        keys = {r["key"] for r in data[1]}
        lists = {
            p.name: re.findall(r'include ref-list\.html keys="([^"]*)"', p.read_text())
            for p in (ROOT / "docs").glob("[lw]*/*.md")
        }
        used = [k for found in lists.values() for one in found for k in one.split(",")]
        assert used and set(used) <= keys, set(used) - keys

    def test_every_reference_has_one_address(self, data):
        for r in data[1]:
            assert ("doi" in r) + ("url" in r) == (not r.get("unlinked")), r["key"]

    def test_no_reference_stands_twice(self, data):
        for what in ("key", "by", "doi", "url"):
            values = [r[what].lower() for r in data[1] if what in r]
            assert len(values) == len(set(values)), what


@pytest.mark.unit
def test_lesson_shows_the_default_in_the_reported_range():
    tissues = json.loads((ROOT / "docs/_data/tissue_conductivity.json").read_text())
    page = (ROOT / "docs/_includes/tissue/ranges.html").read_text()
    for t in tissues["tissues"]:
        shown = f"{t['name']} <span>{t['simnibs']:g}, reported " in page
        assert shown == (t["reported"] is not None)  # McCann 2019 lists no eye
    assert "IT'IS" not in page


@pytest.mark.unit
@pytest.mark.skipif(shutil.which("node") is None, reason="node runs the page's code")
@pytest.mark.parametrize("d", [0, 1, 10, 40])
@pytest.mark.parametrize("b", [1, 0.6, 0.15, -0.6])  # negative: the fields point more than 90 degrees apart along n*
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
