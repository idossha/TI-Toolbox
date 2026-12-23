"""One paired relabelling is the pairs it flips with their two subjects exchanged (2026-12-23).

The expected statistic comes from exchanging the columns by hand and running scipy's own
``ttest_rel`` and ``ndimage.label`` on them, so it does not repeat the engine's arithmetic.
Run: ``simnibs_python -m pytest tests/numerical/test_paired_permutation.py -q`` (or a host with
real scipy).
"""

import numpy as np
import pytest

pytestmark = pytest.mark.host_numerical

SHAPE, N = (14, 15, 16), 6


@pytest.mark.parametrize("seed", range(4))
def test_a_flip_exchanges_the_two_subjects_of_a_pair(seed):
    from scipy import ndimage, stats

    from tit.stats.engine import _run_single_permutation

    noise = np.random.default_rng(100 + seed).normal(size=(2 * N, *SHAPE))
    images = ndimage.gaussian_filter(noise, (0, 1.2, 1.2, 1.2)) + 0.3
    mask = np.zeros(SHAPE, bool)
    mask[2:12, 2:13, 2:14] = True

    got, flips, size, _ = _run_single_permutation(
        images[:, mask].T.astype(float),
        np.argwhere(mask),
        N,
        2 * N,
        0.05,
        mask,
        SHAPE,
        test_type="paired",
        alternative="greater",
        cluster_stat="size",
        seed=seed,
        return_indices=True,
    )

    first, second = images[:N].copy(), images[N:].copy()
    for pair in np.flatnonzero(flips < 0):
        first[pair], second[pair] = images[N + pair], images[pair]
    p = stats.ttest_rel(first, second, alternative="greater").pvalue
    labels, n = ndimage.label((p < 0.05) & mask)
    largest = max((np.sum(labels == k) for k in range(1, n + 1)), default=0)
    assert 0 < np.sum(flips < 0) < N, "a seed that flips none or all shows nothing"
    assert largest > 1 and got == size == largest
