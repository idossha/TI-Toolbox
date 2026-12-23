"""The along-fibre quantities on streamline geometry: known answers, and the null that gives
``align_index`` its meaning.

Pins (2026-12-21), through ``tit.tract.geometry.point_metrics`` and
``tit.tract.fields.streamline_table`` (the functions ``assess`` runs), real numpy/scipy:

* **Known answers, uniform fields on resampled streamlines.** Every expected value is derived
  here from the definitions in ``docs/wiki/tractography-analysis.md``, not read from ``tit.calc``:
  ``2 min(|x|, |y|) = 2|x| + 2|y| - |x + y| - |x - y|`` and the sphere mean of ``|v . n|`` is
  ``|v| / 2``, so ``ti_avg = |E1| + |E2| - (|E1 + E2| + |E1 - E2|) / 2``; for two fields of equal
  amplitude ``A`` at angle ``alpha`` (folded into ``[0, 90]`` degrees) ``ti_max = 2 A cos(alpha / 2)``
  (Grossman 2017's second case, ``2 |E2 x (E1 - E2)| / |E1 - E2|``), reached along their bisector.
  Cases: a fibre parallel to both fields (``ti_along = ti_max = 2 min(A, B)``,
  ``ti_avg = min(A, B)``, ``align_index = 2``), perpendicular to both (0), one channel zero (all 0),
  the crossing angle swept 0-180 degrees, and a helix in a uniform axial field
  (``ti_along = 2 B c / sqrt(R^2 + c^2)`` at every point).
* **The random-direction null.** ``ti_avg`` is by definition the expected ``ti_along`` over a
  uniformly random direction, so with every tangent replaced by an isotropic random unit vector
  the pooled ratio ``sum ti_along / sum ti_avg`` is 1 within its own sampling error (4 standard
  errors estimated from the sample), and the per-streamline ``align_index`` (ratio of arc-length
  means) centres on 1. Shuffling tangents across points of an isotropic tractogram also gives 1,
  while the same streamlines in fields aligned with their own tangents give well above 1.

The tolerances say what they absorb at each use. Reproduce (image)::

    docker run --rm --platform linux/amd64 --entrypoint simnibs_python -v "$PWD":/ti-toolbox \\
      -w /ti-toolbox idossha/ti-toolbox:pre-test -m pytest tests/numerical/test_tract_metric_nulls.py -q

Deliberately elsewhere: the closed forms of ``tit.calc`` against dense quadrature and SimNIBS
(``tests/test_calc.py``, ``tests/numerical/test_calc_vs_simnibs.py``), mesh sampling
(``test_tract_fields.py``), the Monte Carlo ``ti_avg`` on one point and tangent/curvature
geometry (``tests/test_tract_geometry.py``). The same checks on one participant's real
tractogram were run once outside the repository (no participant data is committed).
"""

from __future__ import annotations

import numpy as np
import pytest

from tit.tract import geometry
from tit.tract.fields import streamline_table


def _metrics(streamlines, E1, E2, tangents=None, step=0.5):
    """Resample, sample uniform (or per-point callable) fields, return point and streamline tables."""
    pts, off, h = geometry.resample(streamlines, step)
    t = geometry.tangents(pts, off, h) if tangents is None else tangents(pts, off, h)
    f1 = E1(pts) if callable(E1) else np.tile(E1, (len(pts), 1))
    f2 = E2(pts) if callable(E2) else np.tile(E2, (len(pts), 1))
    m = geometry.point_metrics([f1, f2], t, off, h)
    table = streamline_table(m, off, h, geometry.curvature(t, off, h), ())
    return m, table


def _line(direction, length=60.0, origin=(3.0, -7.0, 11.0)):
    d = np.asarray(direction, float) / np.linalg.norm(direction)
    return np.outer(np.linspace(0.0, length, 13), d) + origin


def _unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


# --- known answers --------------------------------------------------------------------------


@pytest.mark.parametrize("A, B", [(0.3, 0.3), (0.3, 0.12), (0.05, 0.4)])
def test_fibre_parallel_to_both_fields(A, B):
    e = _unit([1.0, -2.0, 0.5])
    m, table = _metrics([_line(e)], A * e, -B * e)  # opposite polarity: same envelope
    lo = min(A, B)
    np.testing.assert_allclose(m["ti_along"], 2 * lo, rtol=1e-12)
    np.testing.assert_allclose(m["ti_max"], 2 * lo, rtol=1e-12)
    np.testing.assert_allclose(m["ti_avg"], lo, rtol=1e-12)
    np.testing.assert_allclose(table["align_index"], 2.0, rtol=1e-12)


def test_fibre_perpendicular_to_both_fields():
    e = _unit([0.0, 1.0, 1.0])
    m, table = _metrics([_line([1.0, 0.0, 0.0])], 0.3 * e, 0.2 * e)
    np.testing.assert_allclose(m["ti_along"], 0.0, atol=1e-15)
    np.testing.assert_allclose(m["ti_avg"], 0.2, rtol=1e-12)
    np.testing.assert_allclose(table["align_index"], 0.0, atol=1e-15)


def test_one_channel_zero_gives_no_envelope():
    m, table = _metrics(
        [_line([1.0, 1.0, 0.0])], np.array([0.4, 0.1, 0.0]), np.zeros(3)
    )
    for q in ("ti_along", "ti_max", "ti_avg"):
        np.testing.assert_array_equal(m[q], 0.0)
    np.testing.assert_array_equal(table["align_index"], 0.0)  # 0 / 0 is reported as 0


@pytest.mark.parametrize("alpha_deg", [0, 15, 30, 45, 60, 75, 90, 105, 120, 150, 180])
def test_crossing_angle_sweep(alpha_deg):
    A = 0.25
    a = np.radians(alpha_deg)
    E1 = A * np.array([1.0, 0.0, 0.0])
    E2 = A * np.array([np.cos(a), np.sin(a), 0.0])
    # folded into the acute angle: flipping one field's polarity leaves the envelope unchanged
    fold = min(a, np.pi - a)
    ti_max = 2 * A * np.cos(fold / 2)
    ti_avg = 2 * A - A * (abs(np.cos(a / 2)) + abs(np.sin(a / 2)))
    bisector = _unit(E1 + E2) if alpha_deg <= 90 else _unit(E1 - E2)
    m, table = _metrics([_line(bisector)], E1, E2)
    np.testing.assert_allclose(m["ti_max"], ti_max, rtol=1e-9, atol=1e-15)
    np.testing.assert_allclose(m["ti_avg"], ti_avg, rtol=1e-9, atol=1e-15)
    # along the bisector of the acute pair the envelope reaches its maximum
    np.testing.assert_allclose(m["ti_along"], ti_max, rtol=1e-9, atol=1e-15)
    np.testing.assert_allclose(table["align_index"], ti_max / ti_avg, rtol=1e-9)
    # derived ratio ti_avg / ti_max: 1/2 at 0 degrees, sqrt(2) - 1 at 90 degrees
    if alpha_deg == 0:
        np.testing.assert_allclose(m["ti_avg"] / m["ti_max"], 0.5, rtol=1e-12)
    if alpha_deg == 90:
        np.testing.assert_allclose(
            m["ti_avg"] / m["ti_max"], np.sqrt(2) - 1, rtol=1e-12
        )


def test_helix_in_a_uniform_axial_field():
    R, c, turns = 10.0, 4.0, 3.0  # radius, pitch / (2 pi), mm
    phi = np.linspace(0.0, 2 * np.pi * turns, 4000)
    helix = np.c_[R * np.cos(phi), R * np.sin(phi), c * phi]
    A, B = 0.3, 0.1
    z = np.array([0.0, 0.0, 1.0])
    m, table = _metrics([helix], A * z, B * z)
    cos = c / np.hypot(
        R, c
    )  # t . z of the analytic tangent (-R sin, R cos, c) / sqrt(R^2 + c^2)
    # tolerance: a chord over a 0.5 mm step tilts from the tangent by ~(step / R)^2 / 24 ~ 1e-4
    np.testing.assert_allclose(m["ti_along"], 2 * B * cos, rtol=1e-3)
    np.testing.assert_allclose(m["ti_avg"], B, rtol=1e-12)
    np.testing.assert_allclose(table["align_index"], 2 * cos, rtol=1e-3)


# --- the null -------------------------------------------------------------------------------


def _random_tractogram(rng, n_streamlines=2000, n_steps=200):
    """Smooth random walks (0.5 mm steps): curved streamlines whose tangents are isotropic overall."""
    out = []
    for _ in range(n_streamlines):
        d = rng.normal(size=3)
        steps = []
        for _ in range(n_steps):
            d = d / np.linalg.norm(d) + 0.15 * rng.normal(size=3)
            steps.append(0.5 * d / np.linalg.norm(d))
        out.append(np.cumsum(np.vstack([rng.uniform(-50, 50, 3), steps]), axis=0))
    return out


def _random_fields(rng):
    """Per-point fields: smooth in space, unequal amplitudes, arbitrary crossing angles."""
    k1, k2 = rng.normal(size=(2, 3, 3)) * 0.05
    b1, b2 = rng.normal(size=(2, 3)) * 0.2

    def E1(p):
        return b1 + np.sin(p @ k1)

    def E2(p):
        return 0.6 * (b2 + np.cos(p @ k2))

    return E1, E2


def _isotropic(rng):
    def tangents(pts, off, h):
        v = rng.normal(size=pts.shape)
        return v / np.linalg.norm(v, axis=1, keepdims=True)

    return tangents


def test_random_tangents_centre_align_index_on_one():
    rng = np.random.default_rng(20261221)
    sls = _random_tractogram(rng)
    E1, E2 = _random_fields(rng)
    m, table = _metrics(sls, E1, E2, tangents=_isotropic(rng))
    along, avg = m["ti_along"], m["ti_avg"]
    assert avg.min() > 0, "the planted fields leave no point without an envelope"
    # E[ti_along | fields] = ti_avg exactly, so the pooled ratio is 1 within sampling error;
    # the standard error is estimated from the per-point deviations themselves
    ratio = along.sum() / avg.sum()
    se = np.sqrt(np.sum((along - avg) ** 2)) / avg.sum()
    assert abs(ratio - 1) < 4 * se, (ratio, se)
    ai = table["align_index"]
    # tolerance: one streamline's ratio of means over ~200 points has a spread of ~0.06;
    # the median of 2000 of them moves by ~0.002, plus a ratio-estimator bias of O(1/200)
    assert abs(np.median(ai) - 1) < 0.02, np.median(ai)
    assert abs(np.mean(ai) - 1) < 0.02, np.mean(ai)
    # and the spread is what the per-streamline sampling predicts, not zero
    assert 0.01 < np.std(ai) < 0.2, np.std(ai)


def test_shuffled_tangents_lose_the_alignment_aligned_fields_have():
    rng = np.random.default_rng(7)
    sls = _random_tractogram(rng, n_streamlines=1000)
    pts, off, h = geometry.resample(sls, 0.5)
    t = geometry.tangents(pts, off, h)
    # fields mostly along each point's own fibre: the case align_index is meant to reveal
    noise = rng.normal(size=(2,) + pts.shape) * 0.1
    E1 = 0.3 * t + noise[0]
    E2 = 0.2 * t + noise[1]
    m = geometry.point_metrics([E1, E2], t, off, h)
    aligned = streamline_table(m, off, h, geometry.curvature(t, off, h), ())[
        "align_index"
    ]
    shuffled_t = t[rng.permutation(len(t))]
    ms = geometry.point_metrics([E1, E2], shuffled_t, off, h)
    shuffled = streamline_table(ms, off, h, geometry.curvature(t, off, h), ())[
        "align_index"
    ]
    # parallel fields would give exactly 2; the planted noise lowers it, but far above 1
    assert np.median(aligned) > 1.5, np.median(aligned)
    # the walks' tangents are isotropic overall, so a shuffled tangent is a random direction
    assert abs(np.median(shuffled) - 1) < 0.03, np.median(shuffled)
