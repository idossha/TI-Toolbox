"""The square-law mixing fields: ``tit.calc.mix`` (``TI_mix_normal``) and ``mix_max`` (``TI_mix``).

Pins (2026-12-01):

* ``mix_max`` equals the maximum over unit directions of ``2 sqrt(|(E1.n)(E2.n)|)``, checked
  against a brute-force search -- a dense Fibonacci sphere grid refined by shrinking caps around
  its best point -- on seeded random fields (independent of the closed form under test);
* balanced parallel fields give ``TI_mix == TI_max`` (``tit.calc.envelope_max``), and ``TI_mix``
  is never below ``TI_max`` (min <= geometric mean);
* two equal orthogonal fields of magnitude ``a`` give ``a * sqrt(2)`` (hand value: ``|E1||E2| = a^2``,
  ``E1.E2 = 0``, so ``sqrt(2 a^2)``);
* a zero field gives 0, never NaN;
* ``mix`` along given normals equals the hand product ``2 sqrt(|a b|)`` of the projections typed
  below, and only two channels are accepted (mTI has no mixing field).

Where the numbers come from: the brute-force search and the hand values above; nothing is read
back from ``mix_max`` itself. Needs numpy only, so it also runs on the host (``host_numerical``).

Reproduce: ``.venv/bin/python -m pytest tests/numerical/test_calc_mix.py -q``.

Deliberately elsewhere: the volume/surface wiring (``tests/test_sim_volume_fields.py``,
``tests/test_sim_config.py``).
"""

from __future__ import annotations

import numpy as np
import pytest

from tit.calc import envelope_max, mix, mix_max

pytestmark = pytest.mark.host_numerical


def _random_fields(seed: int, n: int) -> list[np.ndarray]:
    rng = np.random.default_rng(seed)
    e = rng.standard_normal((2, n, 3)) * np.exp(rng.normal(0.0, 0.7, (2, n, 1)))
    return list(e)


def _sphere(m: int) -> np.ndarray:
    i = np.arange(m) + 0.5
    z = 1.0 - 2.0 * i / m
    r = np.sqrt(1.0 - z * z)
    t = np.pi * (3.0 - np.sqrt(5.0)) * i
    return np.stack([r * np.cos(t), r * np.sin(t), z], axis=-1)


def _brute_force_max(E1: np.ndarray, E2: np.ndarray) -> np.ndarray:
    """``max_n 2 sqrt(|(E1.n)(E2.n)|)`` by search: a 20k-point sphere grid, then shrinking caps."""
    dirs = _sphere(20_000)
    out = np.empty(len(E1))
    rng = np.random.default_rng(0)
    for i, (e1, e2) in enumerate(zip(E1, E2)):
        val = 2.0 * np.sqrt(np.abs((dirs @ e1) * (dirs @ e2)))
        best, best_val = dirs[val.argmax()], val.max()
        radius = 0.05
        for _ in range(40):
            cand = best + radius * rng.standard_normal((64, 3))
            cand /= np.linalg.norm(cand, axis=1, keepdims=True)
            v = 2.0 * np.sqrt(np.abs((cand @ e1) * (cand @ e2)))
            if v.max() > best_val:
                best, best_val = cand[v.argmax()], v.max()
            radius *= 0.7
        out[i] = best_val
    return out


def test_closed_form_matches_brute_force_search():
    E1, E2 = _random_fields(7, 200)
    got = mix_max([E1, E2])
    ref = _brute_force_max(E1, E2)
    # The search is a lower bound that converges to ~1e-9 relative; never above the closed form.
    assert np.all(ref <= got * (1 + 1e-12))
    np.testing.assert_allclose(got, ref, rtol=1e-6)


def test_balanced_parallel_fields_equal_ti_max_and_mix_never_below():
    rng = np.random.default_rng(3)
    E1 = rng.standard_normal((50, 3))
    signs = rng.choice([-1.0, 1.0], size=(50, 1))  # antiparallel is parallel up to sign
    np.testing.assert_allclose(
        mix_max([E1, signs * E1]), envelope_max([E1, signs * E1])
    )
    np.testing.assert_allclose(
        mix_max([E1, signs * E1]), 2 * np.linalg.norm(E1, axis=1)
    )
    E1, E2 = _random_fields(11, 500)
    assert np.all(mix_max([E1, E2]) >= envelope_max([E1, E2]) * (1 - 1e-12))


def test_equal_orthogonal_fields_give_a_sqrt2():
    a = 0.37
    E1 = np.array([[a, 0.0, 0.0]])
    E2 = np.array([[0.0, a, 0.0]])
    np.testing.assert_allclose(mix_max([E1, E2]), [a * np.sqrt(2.0)])


def test_zero_field_gives_zero_not_nan():
    zero = np.zeros((3, 3))
    other = np.array([[1.0, 2.0, 3.0], [0.0, 0.0, 0.0], [-1.0, 0.5, 0.0]])
    for pair in ([zero, other], [other, zero], [zero, zero]):
        assert np.array_equal(mix_max(pair), np.zeros(3))
        assert np.array_equal(mix(pair, [0.0, 0.0, 1.0]), np.zeros(3))
    # A zero direction row is defined input too.
    assert mix([other, other], np.zeros((3, 3))).tolist() == [0.0, 0.0, 0.0]


def test_normal_version_matches_hand_computation():
    E1 = np.array([[1.0, 2.0, 0.0], [0.0, 3.0, 4.0]])
    E2 = np.array([[2.0, -1.0, 2.0], [1.0, 0.0, 0.0]])
    normals = np.array(
        [[0.0, 0.0, 2.0], [0.6, 0.8, 0.0]]
    )  # first is normalised internally
    # Row 1: n = z, a = 0, b = 2 -> 0.  Row 2: a = 2.4, b = 0.6 -> 2 sqrt(1.44) = 2.4.
    np.testing.assert_allclose(mix([E1, E2], normals), [0.0, 2.4])
    # Equal projections (|a| = |b| = 1 along x): equals 2 min(|a|, |b|) = TI_normal's value.
    np.testing.assert_allclose(
        mix(
            [np.array([[1.0, 5.0, 0.0]]), np.array([[-1.0, 0.0, 2.0]])], [1.0, 0.0, 0.0]
        ),
        [2.0],
    )


def test_only_two_channels_are_accepted():
    E = _random_fields(1, 4) + _random_fields(2, 4)
    with pytest.raises(ValueError, match="two channels"):
        mix_max(E)
    with pytest.raises(ValueError, match="two channels"):
        mix(E, [0.0, 0.0, 1.0])
    with pytest.raises(ValueError, match="non-finite"):
        mix_max([np.full((1, 3), np.nan), np.ones((1, 3))])
