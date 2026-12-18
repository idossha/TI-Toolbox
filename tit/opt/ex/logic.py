"""Core combinatorial algorithms for TI exhaustive search.

This module enumerates the montages and current-ratio splits the
exhaustive-search optimizer evaluates: every montage of four different
electrodes, crossed with every split. Each physical montage is taken once,
since the TI envelope ignores channel polarity (and channel order, when the
split list is its own mirror): bucket mode keeps one tuple of the bucket
product per montage; pool mode takes three pairings per four-electrode set,
in both channel orders only when the split list is not its own mirror. A
minimum electrode distance skips every montage with two of its four electrodes
closer than it.

Public API
----------
generate_current_ratios
    Enumerate valid two-channel current splits.
electrodes_too_close
    The pairwise lookup the minimum-distance filter reads.
count_combinations
    Count total montage combinations without materializing them.
format_current_mA
    The text a current split is written as (result keys, ``final_output.csv``).

See Also
--------
tit.opt.ex.ex_search : Orchestrator that consumes these generators.
"""

from itertools import combinations, product
from math import comb

import numpy as np

from .symmetry import (
    SYMMETRY_PAIRING_CROSS_PAIRS,
    SYMMETRY_PAIRING_WITHIN_PAIRS,
    SYMMETRY_PAIRINGS,
    format_mirror_map,
    symmetric_pair_options,
)


def generate_current_ratios(total_current, current_step, channel_limit=None):
    """Generate valid two-channel current splits for TI stimulation.

    With no *channel_limit* the only split is the balanced one,
    ``(total_current / 2, total_current / 2)``: an exhaustive leadfield
    study found the best montage almost always best at 1:1, so a sweep
    rarely pays for its cost. With a limit, iterates from the maximum
    allowed channel-1 current down to the minimum in decrements of
    *current_step*, keeping both channels within
    ``[current_step, channel_limit]`` and summing to *total_current*.

    Parameters
    ----------
    total_current : float
        Total current budget in mA (split across two channels).
    current_step : float
        Step size in mA between successive ratio levels.
    channel_limit : float or None
        Maximum current allowed on a single channel in mA; ``None``
        (default) means the single balanced split.

    Returns
    -------
    list of tuple of (float, float)
        Each element is ``(ch1_mA, ch2_mA)`` with
        ``ch1_mA + ch2_mA == total_current``.
    """
    if channel_limit is None:
        return [(total_current / 2, total_current / 2)]

    ratios = []
    epsilon = current_step * 0.01

    max_ch1 = min(channel_limit, total_current - current_step)
    min_ch1 = max(total_current - channel_limit, current_step)

    current_ch1 = max_ch1
    while current_ch1 >= min_ch1 - epsilon:
        current_ch2 = total_current - current_ch1
        if (
            current_ch1 >= current_step - epsilon
            and current_ch2 >= current_step - epsilon
            and current_ch1 <= channel_limit + epsilon
            and current_ch2 <= channel_limit + epsilon
        ):
            ratios.append((current_ch1, current_ch2))
        current_ch1 -= current_step

    return ratios


_SPLIT_TOLERANCE_MA = 1e-9


def format_current_mA(value):
    """Current in mA as written in result keys and ``final_output.csv``.

    Enough decimals that two splits of one sweep never print alike (a ``.1f``
    key merged 1.95/0.05 with 1.9/0.1), without the floating-point tail of the
    sweep's repeated subtraction: ``1.0``, ``0.25``, ``1.95``.
    """
    text = f"{float(value):.10f}".rstrip("0")
    return text + "0" if text.endswith(".") else text


def ratios_mirror_symmetric(current_ratios):
    """True when the split list contains ``(b, a)`` for every ``(a, b)``.

    The TI envelope is symmetric in its two channels, so channel 1 on pair P at
    ``a`` with channel 2 on pair Q at ``b`` is the same stimulation as the swapped
    order at ``(b, a)``. The list from :func:`generate_current_ratios` is sorted by
    descending channel-1 current, so it is its own mirror exactly when entry ``i``
    channel 1 equals entry ``-1-i`` channel 2.
    """
    ratios = list(current_ratios)
    return all(
        abs(ratios[i][0] - ratios[-1 - i][1]) <= _SPLIT_TOLERANCE_MA
        for i in range(len(ratios))
    )


def _valid_quad(combo):
    return len(set(combo)) == 4


def electrodes_too_close(labels, positions, min_distance):
    """Map each electrode of *labels* to the others closer than *min_distance*.

    Built once per search and read by the minimum-distance filter
    (:func:`_electrode_combinations`). The distance is the straight line
    between electrode centres (*positions*: label -> ``(x, y, z)`` in mm); a
    pair exactly *min_distance* apart is not too close.

    Raises
    ------
    ValueError
        If *positions* is empty (the leadfield records none), or an electrode of
        *labels* has no position, naming every such label.
    """
    if not positions:
        raise ValueError(
            "the leadfield records no electrode positions, so min_electrode_distance "
            "cannot be applied; generate the leadfield again"
        )
    names = list(dict.fromkeys(labels))
    missing = [name for name in names if name not in positions]
    if missing:
        raise ValueError(
            "min_electrode_distance: electrodes not in the leadfield: "
            f"{', '.join(missing)}"
        )
    points = np.array([positions[name] for name in names], dtype=float).reshape(-1, 3)
    close = np.linalg.norm(points[:, None] - points[None], axis=-1) < min_distance
    np.fill_diagonal(close, False)
    return {
        name: {names[j] for j in np.flatnonzero(row)} for name, row in zip(names, close)
    }


def _far_sets_of_four(labels, too_close):
    """How many 4-electrode sets of *labels* have no pair in *too_close*.

    Counted, not enumerated (a 128-electrode pool has 10.7 million sets): the
    sets are the 4-cliques of the far-enough graph, i.e. for each electrode the
    triangles among its later far neighbours, ``sum((S @ S) * S)`` over their
    strictly upper-triangular adjacency ``S``.
    """
    n = len(labels)
    far = [[b not in too_close[a] for b in labels] for a in labels]
    far = np.triu(np.array(far, dtype=float).reshape(n, n), 1)
    total = 0
    for row in far:
        later = np.flatnonzero(row)
        sub = far[np.ix_(later, later)]
        total += int(((sub @ sub) * sub).sum())
    return total


def _far_apart(quads, too_close):
    """The *quads* with no two of their four electrodes in *too_close*."""
    for quad in quads:
        if not any(b in too_close[a] for a, b in combinations(quad, 2)):
            yield quad


def _distinct_product(buckets, too_close=None):
    """``itertools.product(*buckets)`` restricted to tuples of distinct electrodes.

    Same order as the filtered product; a label listed twice in one bucket is
    one electrode. Backtracking skips used electrodes instead of generating and
    discarding them, and with *too_close* (:func:`electrodes_too_close`) an
    electrode too close to one already chosen, so each pair is tested once per
    partial tuple rather than once per finished one.
    """
    lists = [list(dict.fromkeys(bucket)) for bucket in buckets]
    chosen = []

    def walk(level):
        if level == len(lists):
            yield tuple(chosen)
            return
        for electrode in lists[level]:
            if electrode in chosen or (
                too_close and not too_close[electrode].isdisjoint(chosen)
            ):
                continue
            chosen.append(electrode)
            yield from walk(level + 1)
            chosen.pop()

    yield from walk(0)


def _one_per_montage(quads, buckets, both_channel_orders, mirrored=None):
    """Keep one of *quads* per physical montage.

    A tuple is kept when it is the smallest of its equivalent tuples (either
    channel's polarity flipped; the channels swapped too when not
    *both_channel_orders*) that the enumeration also holds -- no seen-set. A
    twin is held when each electrode is in its bucket and, for a symmetric
    search, *mirrored(a, b, c, d)* accepts it.
    """
    sets = [set(bucket) for bucket in buckets]
    for quad in quads:
        a, b, c, d = quad
        twins = [(b, a, c, d), (a, b, d, c), (b, a, d, c)]
        if not both_channel_orders:
            twins += [(c, d, a, b), (d, c, a, b), (c, d, b, a), (d, c, b, a)]
        if not any(
            twin < quad
            and all(e in s for e, s in zip(twin, sets))
            and (mirrored is None or mirrored(*twin))
            for twin in twins
        ):
            yield quad


def _bucket_montages(buckets, both_channel_orders, too_close=None):
    """One tuple of the distinct bucket product per physical montage.

    A montage's twins hold its four electrodes, so pruning the product by
    *too_close* keeps or drops a montage and its twins together.
    """
    return _one_per_montage(
        _distinct_product(buckets, too_close), buckets, both_channel_orders
    )


def _pool_montages(pool, both_channel_orders, too_close=None):
    """One ``(e1+, e1-, e2+, e2-)`` per physical montage of a pool.

    TI_max is unchanged when either channel's polarity flips, so each pair is
    taken once (pool order: first-listed electrode is ``+``); four electrodes
    split into pairs three ways; the channel order matters only when the split
    list is not its own mirror (:func:`ratios_mirror_symmetric`). With
    *too_close* a set with two electrodes too close is skipped whole, its six
    pairs tested once for all its pairings.
    """
    labels = list(dict.fromkeys(pool))
    sets = combinations(labels, 4)
    for a, b, c, d in sets if too_close is None else _far_apart(sets, too_close):
        for (p1, p2), (q1, q2) in (
            ((a, b), (c, d)),
            ((a, c), (b, d)),
            ((a, d), (b, c)),
        ):
            yield (p1, p2, q1, q2)
            if both_channel_orders:
                yield (q1, q2, p1, p2)


def _within_pair_symmetric_combinations(
    e1_plus, e1_minus, e2_plus, e2_minus, mirror_map
):
    """Each pair's minus electrode is the mirror of its plus electrode."""
    pair1 = list(symmetric_pair_options(e1_plus, e1_minus, mirror_map))
    pair2 = list(symmetric_pair_options(e2_plus, e2_minus, mirror_map))
    for (e1p, e1m), (e2p, e2m) in product(pair1, pair2):
        combo = (e1p, e1m, e2p, e2m)
        if _valid_quad(combo):
            yield combo


def _cross_pair_symmetric_combinations(
    e1_plus, e1_minus, e2_plus, e2_minus, mirror_map
):
    """Pair 2 is the mirror image of pair 1 (``e2+ = mirror(e1+)``, ``e2- = mirror(e1-)``)."""
    plus_options = list(symmetric_pair_options(e1_plus, e2_plus, mirror_map))
    minus_options = list(symmetric_pair_options(e1_minus, e2_minus, mirror_map))
    for (e1p, e2p), (e1m, e2m) in product(plus_options, minus_options):
        combo = (e1p, e1m, e2p, e2m)
        if _valid_quad(combo):
            yield combo


def _electrode_combinations(
    e1_plus,
    e1_minus,
    e2_plus,
    e2_minus,
    all_combinations,
    symmetry_mirror_map=None,
    symmetry_pairing=SYMMETRY_PAIRING_WITHIN_PAIRS,
    both_channel_orders=True,
    too_close=None,
):
    """Yield valid electrode 4-tuples from the bucket or pool lists.

    Every tuple has four distinct electrodes: a channel whose plus and minus
    electrode coincide carries no current, and one electrode is never shared by
    the two channels (as in m-ex-search, which needs all eight distinct).

    Bucket and pool mode (*all_combinations*) yield one tuple per physical
    montage, in both channel orders only when *both_channel_orders* (see
    :func:`_bucket_montages`, :func:`_pool_montages`). With a
    *symmetry_mirror_map* (bucket mode only) the enumeration is restricted to
    left/right mirrored montages, following *symmetry_pairing*
    (``"within_pairs"`` or ``"cross_pairs"``), again one per physical montage.
    With *too_close* (:func:`electrodes_too_close`) a montage is skipped when
    any two of its four electrodes are too close, within a channel or across.
    """
    if all_combinations:
        yield from _pool_montages(e1_plus, both_channel_orders, too_close)
        return
    if symmetry_mirror_map is None:
        yield from _bucket_montages(
            (e1_plus, e1_minus, e2_plus, e2_minus), both_channel_orders, too_close
        )
        return
    if symmetry_pairing not in SYMMETRY_PAIRINGS:
        raise ValueError(f"Unsupported ex-search symmetry pairing: {symmetry_pairing}")
    mm = symmetry_mirror_map
    if symmetry_pairing == SYMMETRY_PAIRING_CROSS_PAIRS:
        quads = _cross_pair_symmetric_combinations(
            e1_plus, e1_minus, e2_plus, e2_minus, mm
        )

        def mirrored(a, b, c, d):
            return mm.get(a) == c and mm.get(b) == d

    else:
        quads = _within_pair_symmetric_combinations(
            e1_plus, e1_minus, e2_plus, e2_minus, mm
        )

        def mirrored(a, b, c, d):
            return mm.get(a) == b and mm.get(c) == d

    if too_close is not None:
        quads = _far_apart(quads, too_close)
    yield from _one_per_montage(
        quads,
        (e1_plus, e1_minus, e2_plus, e2_minus),
        both_channel_orders,
        mirrored,
    )


def explain_zero_combinations(
    e1_plus,
    e1_minus,
    e2_plus,
    e2_minus,
    current_ratios,
    all_combinations,
    symmetry_mirror_map=None,
    symmetry_pairing=SYMMETRY_PAIRING_WITHIN_PAIRS,
    min_electrode_distance=0.0,
):
    """Return a human-readable reason why the enumeration yields no candidate.

    Called only after :func:`count_combinations` returned zero; the message is
    meant to be shown to the user verbatim. A positive *min_electrode_distance*
    is named as the reason when the montages exist without it.
    """
    if not current_ratios:
        return (
            "no valid current ratios: check total_current, current_step and "
            "channel_limit (each channel needs at least one step and at most "
            "channel_limit, summing to total_current)"
        )
    if min_electrode_distance > 0 and any(
        True
        for _ in _electrode_combinations(
            e1_plus,
            e1_minus,
            e2_plus,
            e2_minus,
            all_combinations,
            symmetry_mirror_map,
            symmetry_pairing,
        )
    ):
        return (
            f"min_electrode_distance={min_electrode_distance:g} mm removes every "
            f"montage: each has two electrodes closer than {min_electrode_distance:g} "
            "mm (lower the distance, or choose electrodes farther apart)"
        )
    if all_combinations:
        n = len(set(e1_plus))
        return f"pool mode needs at least 4 distinct electrodes, got {n}"

    buckets = {
        "e1_plus": e1_plus,
        "e1_minus": e1_minus,
        "e2_plus": e2_plus,
        "e2_minus": e2_minus,
    }
    empty = [key for key, values in buckets.items() if not values]
    if empty:
        return f"empty electrode bucket(s): {', '.join(empty)}"

    if symmetry_mirror_map is not None:
        mm = symmetry_mirror_map
        if symmetry_pairing == SYMMETRY_PAIRING_CROSS_PAIRS:
            checks = [("e1_plus", "e2_plus"), ("e1_minus", "e2_minus")]
            what = "cross_pairs: pair 2 must mirror pair 1"
        else:
            checks = [("e1_plus", "e1_minus"), ("e2_plus", "e2_minus")]
            what = "within_pairs: each pair's minus electrode must mirror its plus"
        for src, dst in checks:
            if not list(symmetric_pair_options(buckets[src], buckets[dst], mm)):
                return (
                    f"symmetric_bucket={symmetry_pairing}: no electrode in {src} "
                    f"has its mirror in {dst} ({what}; mirror map: "
                    f"{format_mirror_map(buckets[src], mm)}; {dst}: "
                    f"{', '.join(buckets[dst])})"
                )
        return (
            f"symmetric_bucket={symmetry_pairing}: every mirrored montage "
            "reuses an electrode (the four electrodes must be distinct)"
        )
    return (
        "every bucket combination reuses an electrode (the four electrodes must "
        "be distinct: a channel cannot start and end on one electrode, and the "
        "two channels cannot share one)"
    )


def count_combinations(
    e1_plus,
    e1_minus,
    e2_plus,
    e2_minus,
    current_ratios,
    all_combinations,
    symmetry_mirror_map=None,
    symmetry_pairing=SYMMETRY_PAIRING_WITHIN_PAIRS,
    too_close=None,
):
    """Count total montage-x-ratio combinations without materializing them.

    Parameters
    ----------
    e1_plus, e1_minus, e2_plus, e2_minus : list of str
        Electrode name lists for each bucket position.
    current_ratios : list of tuple of (float, float)
        Valid current splits.
    all_combinations : bool
        Pool mode flag (see :func:`_pool_montages`).
    too_close : dict or None
        The minimum-distance lookup (:func:`electrodes_too_close`); ``None``
        counts every montage.

    Returns
    -------
    int
        Total number of ``(electrode_quad, ratio)`` combinations.
    """
    if all_combinations:
        orders = 1 if ratios_mirror_symmetric(current_ratios) else 2
        labels = list(dict.fromkeys(e1_plus))
        # The filter reads all six pairs, so it keeps or drops a set's three pairings together.
        sets = (
            comb(len(labels), 4)
            if too_close is None
            else _far_sets_of_four(labels, too_close)
        )
        return sets * 3 * orders * len(current_ratios)
    n_electrodes = sum(
        1
        for _ in _electrode_combinations(
            e1_plus,
            e1_minus,
            e2_plus,
            e2_minus,
            all_combinations,
            symmetry_mirror_map,
            symmetry_pairing,
            both_channel_orders=not ratios_mirror_symmetric(current_ratios),
            too_close=too_close,
        )
    )
    return n_electrodes * len(current_ratios)
