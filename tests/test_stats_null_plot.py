"""The null-distribution figure draws the test that ran (p16, 2026-10-22).

Pins:

* observed clusters sit at their *oriented* statistic -- the scale the null is built on
  (``|mass|`` two-sided, ``-mass`` for ``"less"``, ``mass`` for ``"greater"``, size as is) -- so a
  significant negative cluster lands to the right of the null, not at ``x < 0``;
* a cluster is drawn significant when ``p < alpha`` for the configured alpha, and the
  threshold label says that alpha (v3.1.x hard-coded 0.05: alpha 0.01 with p 0.03 was drawn green);
* with no candidate cluster (empty null) no figure is written, and the summary says why --
  for the group comparison and the correlation runner alike, and ``result.cluster_threshold``
  is NaN rather than a 0.0 nobody computed;
* each runner hands the figure the configured alpha and cluster statistic and the alternative
  its engine ran with (the correlation runner: always two-sided).

Expected x positions are the hand-oriented masses of the fixtures below (the orientation rule
as stated in Maris & Oostenveld 2007 / MNE ``tail``), not values read from the code under test.

Run: ``.venv/bin/python -m pytest tests/test_stats_null_plot.py -q -p no:cacheprovider``.
"""

import math
from types import SimpleNamespace
from unittest.mock import MagicMock

import numpy as np
import pytest

from tests.stats_real_scipy import (  # noqa: F401  (fixtures)
    real_scipy,
    seeded_permutations,
)

# One negative and one positive cluster: (size, signed mass, p).
OBSERVED = [
    {"id": 1, "size": 50, "stat_value": -120.0, "p_value": 0.004},
    {"id": 2, "size": 30, "stat_value": 80.0, "p_value": 0.03},
]


def _series(**kw):
    from tit.plotting.stats import null_plot_series

    args = {"threshold": 100.0, "alpha": 0.05, "cluster_stat": "mass"}
    args.update(kw)
    return null_plot_series(np.array([5.0, 40.0, 100.0]), OBSERVED, **args)


@pytest.mark.parametrize(
    "alternative, expected_x",
    [
        ("two-sided", [120.0, 80.0]),  # |mass|
        ("less", [120.0, -80.0]),  # -mass
        ("greater", [-120.0, 80.0]),  # mass
    ],
)
def test_observed_mass_is_drawn_on_the_null_scale(alternative, expected_x):
    series = _series(alternative=alternative)
    np.testing.assert_array_equal(series["observed_x"], expected_x)


def test_negative_significant_cluster_sits_right_of_the_null():
    series = _series(alternative="two-sided")
    assert series["significant"][0]
    assert series["observed_x"][0] > series["null"].max()


def test_size_statistic_is_drawn_at_the_cluster_size():
    series = _series(cluster_stat="size")
    np.testing.assert_array_equal(series["observed_x"], [50.0, 30.0])
    assert series["x_label"] == "Maximum Cluster Size (voxels)"


@pytest.mark.parametrize(
    "alpha, expected",
    [(0.05, [True, True]), (0.01, [True, False]), (0.001, [False, False])],
)
def test_significance_uses_the_configured_alpha(alpha, expected):
    np.testing.assert_array_equal(_series(alpha=alpha)["significant"], expected)


def test_without_p_values_significance_is_oriented_stat_above_threshold():
    from tit.plotting.stats import null_plot_series

    observed = [{"stat_value": -150.0}, {"stat_value": 90.0}]
    series = null_plot_series(
        np.zeros(3), observed, threshold=100.0, alpha=0.05, cluster_stat="mass"
    )
    np.testing.assert_array_equal(series["significant"], [True, False])


def test_figure_marks_and_threshold_label_follow_alpha(monkeypatch, tmp_path):
    """What ``plot_permutation_null_distribution`` hands to matplotlib."""
    import matplotlib.pyplot as plt

    from tit.plotting.stats import plot_permutation_null_distribution

    fig, ax = MagicMock(), MagicMock()
    ax.hist.return_value = (np.array([1.0, 2.0]), None, None)
    monkeypatch.setattr(plt, "subplots", MagicMock(return_value=(fig, ax)))

    plot_permutation_null_distribution(
        np.array([5.0, 40.0, 100.0]),
        100.0,
        OBSERVED,
        str(tmp_path / "null.pdf"),
        alpha=0.01,
        cluster_stat="mass",
        alternative="two-sided",
    )

    (threshold_call,) = ax.axvline.call_args_list
    assert threshold_call.args[0] == 100.0
    texts = [c.args[0] for c in ax.annotate.call_args_list]
    assert "1 % threshold\n100.00" in texts
    drawn = [(c.args[0], c.kwargs["label"]) for c in ax.scatter.call_args_list]
    assert drawn == [
        ([80.0], "observed cluster, not significant"),
        ([120.0], "observed cluster, significant"),
    ]


def _group_run(
    monkeypatch, groups, threshold, plots, alpha=0.05, alternative="two-sided"
):
    import tit.stats.permutation as perm
    from tit.stats.config import GroupComparisonConfig

    template = SimpleNamespace(affine=np.eye(4), header=None)
    resp, non = groups
    monkeypatch.setattr(
        perm,
        "load_group_data_ti_toolbox",
        lambda dicts, **_: (
            resp if dicts[0]["subject_id"].startswith("r") else non,
            template,
            [d["subject_id"] for d in dicts],
        ),
    )
    monkeypatch.setattr(perm, "_save_nifti", lambda *a, **k: None)
    monkeypatch.setattr(
        perm, "plot_permutation_null_distribution", lambda *a, **k: plots.append((a, k))
    )
    monkeypatch.setattr(
        perm, "plot_cluster_size_mass_correlation", lambda *a, **k: None
    )
    subjects = [GroupComparisonConfig.Subject(f"r{i}", "T", 1) for i in range(3)] + [
        GroupComparisonConfig.Subject(f"n{i}", "T", 0) for i in range(3)
    ]
    cfg = GroupComparisonConfig(
        analysis_name="nullplot",
        subjects=subjects,
        n_permutations=100,
        n_jobs=1,
        cluster_threshold=threshold,
        alpha=alpha,
        alternative=alternative,
    )
    return perm.run_group_comparison(cfg)


def _groups(effect):
    rng = np.random.default_rng(4)
    resp = (rng.random((6, 6, 6, 3)) + 1.0).astype(np.float32)
    non = (rng.random((6, 6, 6, 3)) + 1.0).astype(np.float32)
    if effect:
        non[1:4, 1:4, 1:4] += 5.0  # responders < non-responders: a negative cluster
    return resp, non


def test_empty_null_writes_no_figure_and_says_why(real_scipy, init_pm, monkeypatch):
    plots = []
    result = _group_run(monkeypatch, _groups(effect=False), 1e-12, plots)

    assert plots == []
    with open(f"{result.output_dir}/analysis_summary.txt") as fh:
        summary = fh.read()
    assert "no candidate clusters; threshold not computed" in summary
    assert "Null-distribution figure: not drawn" in summary
    with open(result.log_file) as fh:
        assert "No null-distribution figure: no candidate clusters" in fh.read()


def test_runner_passes_alpha_and_alternative_to_the_figure(
    real_scipy, init_pm, monkeypatch
):
    plots = []
    _group_run(
        monkeypatch, _groups(effect=True), 0.01, plots, alpha=0.01, alternative="less"
    )

    ((args, kwargs),) = plots
    null, _, observed, path = args
    assert len(null) == 100
    assert path.endswith("permutation_null_distribution.pdf")
    assert kwargs["alpha"] == 0.01
    assert kwargs["alternative"] == "less"
    # The planted cluster is negative; under "less" the figure orients it to a positive x.
    from tit.plotting.stats import null_plot_series

    negative = [o for o in observed if o["stat_value"] < 0]
    assert negative
    series = null_plot_series(
        null,
        negative,
        threshold=0.0,
        alpha=0.01,
        cluster_stat="mass",
        alternative="less",
    )
    np.testing.assert_array_equal(
        series["observed_x"], [-o["stat_value"] for o in negative]
    )


# ── correlation runner (two-sided, its own call sites) ───────────────────────

EFFECTS = np.arange(1.0, 7.0)


def _corr_run(monkeypatch, data, plots, size_plots, **cfg_kw):
    import tit.stats.permutation as perm
    from tit.stats.config import CorrelationConfig

    template = SimpleNamespace(affine=np.eye(4), header=None)
    monkeypatch.setattr(
        perm,
        "load_group_data_ti_toolbox",
        lambda dicts, **_: (data, template, [d["subject_id"] for d in dicts]),
    )
    monkeypatch.setattr(perm, "_save_nifti", lambda *a, **k: None)
    monkeypatch.setattr(
        perm, "plot_permutation_null_distribution", lambda *a, **k: plots.append((a, k))
    )
    monkeypatch.setattr(
        perm, "plot_cluster_size_mass_correlation", lambda *a, **k: size_plots.append(a)
    )
    subjects = [
        CorrelationConfig.Subject(f"s{i}", "N", float(e))
        for i, e in enumerate(EFFECTS, 1)
    ]
    cfg = CorrelationConfig(
        analysis_name=cfg_kw.pop("analysis_name", "corr_nullplot"),
        subjects=subjects,
        n_jobs=1,
        use_weights=False,
        **cfg_kw,
    )
    return perm.run_correlation(cfg)


def _noise_only():
    """Per-subject uniform noise: no voxel's r reaches p < 1e-12 with 6 subjects."""
    rng = np.random.default_rng(8)
    return (rng.random((6, 6, 6, EFFECTS.size)) + 1.0).astype(np.float32)


def _planted_negative_block():
    """A 3x3x3 block whose field falls with the effect (r near -1) on a constant background."""
    rng = np.random.default_rng(12)
    data = np.ones((6, 6, 6, EFFECTS.size), dtype=np.float32)
    for k, e in enumerate(EFFECTS):
        data[1:4, 1:4, 1:4, k] = 10.0 - e + rng.random((3, 3, 3))
    return data


@pytest.mark.parametrize(
    "cluster_stat, label",
    [("mass", "Cluster mass threshold"), ("size", "Cluster size threshold")],
)
def test_correlation_without_candidate_cluster_draws_no_null_and_says_why(
    real_scipy, init_pm, monkeypatch, cluster_stat, label
):
    plots, size_plots = [], []
    result = _corr_run(
        monkeypatch,
        _noise_only(),
        plots,
        size_plots,
        analysis_name=f"corr_none_{cluster_stat}",
        cluster_threshold=1e-12,
        cluster_stat=cluster_stat,
        n_permutations=20,
    )
    with open(f"{result.output_dir}/analysis_summary.txt") as fh:
        lines = fh.read().splitlines()

    assert result.n_significant_clusters == 0
    assert plots == [] and size_plots == []
    assert f"{label}: no candidate clusters; threshold not computed" in lines
    assert not any(line.startswith(f"{label}: 0") for line in lines)
    assert (
        "Null-distribution figure: not drawn (no cluster formed at the "
        "cluster-forming threshold, so no permutations ran)"
    ) in lines
    assert math.isnan(result.cluster_threshold)
    with open(result.log_file) as fh:
        assert (
            "No null-distribution figure: no candidate clusters, so no permutations ran"
            in fh.read()
        )


@pytest.mark.parametrize("alpha, cluster_stat", [(0.01, "mass"), (0.02, "size")])
def test_correlation_runner_hands_the_figure_its_alpha_statistic_and_two_sided_test(
    real_scipy, seeded_permutations, init_pm, monkeypatch, alpha, cluster_stat
):
    plots, size_plots = [], []
    result = _corr_run(
        monkeypatch,
        _planted_negative_block(),
        plots,
        size_plots,
        analysis_name=f"corr_fig_{cluster_stat}",
        alpha=alpha,
        cluster_stat=cluster_stat,
        n_permutations=100,
    )

    ((args, kwargs),) = plots
    null, threshold, observed, path = args
    # Exactly the configured alpha and statistic, and the test the engine ran (two-sided).
    assert kwargs == {
        "alpha": alpha,
        "cluster_stat": cluster_stat,
        "alternative": "two-sided",
    }
    assert len(null) == 100
    assert path.endswith("permutation_null_distribution.pdf")
    assert threshold == result.cluster_threshold
    assert math.isfinite(result.cluster_threshold)
    # The planted block (27 voxels, r < 0) is among the clusters handed to the figure.
    assert any(o["size"] == 27 for o in observed)
