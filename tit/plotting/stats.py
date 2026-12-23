"""
Matplotlib-based statistical plots.

These were previously implemented in `tit.stats.visualization` and are kept here to
encourage reuse across modules.
"""

from typing import Mapping, Sequence

import numpy as np

from ._common import (
    FIGURE_RC,
    SaveFigOptions,
    ensure_headless_matplotlib_backend,
    savefig_close,
    set_titles,
)


def null_plot_series(
    null_distribution: np.ndarray,
    observed_clusters: Sequence[Mapping[str, float]],
    *,
    threshold: float,
    alpha: float,
    cluster_stat: str,
    alternative: str = "two-sided",
) -> dict:
    """What the null-distribution figure draws, as plain numbers.

    The null holds each permutation's maximum *oriented* cluster statistic
    (:func:`tit.stats.engine.tail_statistic`: ``|mass|`` two-sided, ``mass``
    for ``"greater"``, ``-mass`` for ``"less"``; size as is), so an observed
    cluster is placed on the same scale: a significant negative cluster sits to
    the right of the null, not at ``x < 0``. A cluster is significant when its
    permutation p-value is below the configured *alpha* (when it has no
    p-value, when its oriented statistic exceeds *threshold*).

    Returns
    -------
    dict
        ``null`` (float array), ``observed_x`` (float array, one per observed
        cluster), ``significant`` (bool array) and ``x_label``.
    """
    from tit.stats.engine import tail_from_alternative, tail_statistic

    tail = tail_from_alternative(alternative)
    stat = np.array([float(c["stat_value"]) for c in observed_clusters])
    sizes = np.array([float(c.get("size", c["stat_value"])) for c in observed_clusters])
    observed_x = tail_statistic(sizes, stat, cluster_stat, tail)
    significant = np.array(
        [
            (
                float(c["p_value"]) < alpha
                if c.get("p_value") is not None
                else bool(x > threshold)
            )
            for c, x in zip(observed_clusters, observed_x)
        ],
        dtype=bool,
    )
    if cluster_stat == "size":
        x_label = "Maximum Cluster Size (voxels)"
    else:
        x_label = {
            1: "Maximum Cluster Mass (sum of t)",
            -1: "Maximum Negated Cluster Mass (-(sum of t))",
        }.get(tail, "Maximum |Cluster Mass| (|sum of t|)")
    return {
        "null": np.asarray(null_distribution, dtype=float),
        "observed_x": np.asarray(observed_x, dtype=float),
        "significant": significant,
        "x_label": x_label,
    }


def plot_permutation_null_distribution(
    null_distribution: np.ndarray,
    threshold: float,
    observed_clusters: Sequence[Mapping[str, float]],
    output_file: str,
    *,
    alpha: float = 0.05,
    cluster_stat: str = "size",
    alternative: str = "two-sided",
    dpi: int = 300,
) -> str:
    """
    Plot permutation null distribution with threshold and observed clusters.

    Observed clusters are drawn at their oriented statistic and coloured by
    ``p < alpha`` (see :func:`null_plot_series`).
    """
    series = null_plot_series(
        null_distribution,
        observed_clusters,
        threshold=threshold,
        alpha=alpha,
        cluster_stat=cluster_stat,
        alternative=alternative,
    )
    ensure_headless_matplotlib_backend()
    import matplotlib.pyplot as plt

    null = series["null"]
    # Bins follow the data (Freedman-Diaconis), within limits that keep a picture.
    n_bins = min(60, max(10, len(np.histogram_bin_edges(null, "fd")) - 1))
    observed = list(zip(map(float, series["observed_x"]), series["significant"]))

    with plt.rc_context(FIGURE_RC):
        fig, ax = plt.subplots(figsize=(7.2, 4.0))
        counts, _, _ = ax.hist(
            null, bins=n_bins, color="#aeb6c2", edgecolor="white", linewidth=0.8
        )
        height = float(np.max(counts)) * 1.2
        ax.set_ylim(0, height)
        ax.axvline(threshold, color="#15181d", linewidth=1.2, linestyle=(0, (4, 3)))
        value = (
            f"{threshold:,.0f} voxels" if cluster_stat == "size" else f"{threshold:.2f}"
        )
        ax.annotate(
            f"{alpha * 100:g} % threshold\n{value}",
            (threshold, height),
            xytext=(4, 0),
            textcoords="offset points",
            fontsize=9,
            va="top",
        )

        for significant, color, label in (
            (False, "#5a6473", "observed cluster, not significant"),
            (True, "#3b5ba9", "observed cluster, significant"),
        ):
            group = [x for x, flag in observed if flag == significant]
            if group:
                ax.scatter(
                    group,
                    [height * 0.03] * len(group),
                    marker="v",
                    s=70,
                    color=color,
                    edgecolors="white",
                    linewidths=0.6,
                    zorder=5,
                    label=label,
                )
        if observed:
            ax.legend(
                loc="upper center", bbox_to_anchor=(0.5, -0.15), ncols=2, fontsize=9
            )
        ax.set_xlabel(series["x_label"])
        ax.set_ylabel("Permutations")
        set_titles(
            ax,
            "Observed clusters against chance",
            f"{len(null):,} permutations"
            + ("" if observed else "; no observed cluster"),
        )
        return savefig_close(fig, output_file, fmt="pdf", opts=SaveFigOptions(dpi=dpi))


def plot_cluster_size_mass_correlation(
    cluster_sizes: np.ndarray,
    cluster_masses: np.ndarray,
    output_file: str,
    *,
    dpi: int = 300,
) -> str | None:
    """
    Plot the size of each permutation's largest cluster against its mass.

    Masses are signed, so their magnitude is drawn: a two-sided or ``"less"`` test
    has negative clusters too. A permutation that formed no cluster (size 0) is left
    out. Returns ``None`` when fewer than two permutations formed one.
    """
    formed = np.asarray(cluster_sizes) > 0
    sizes = np.asarray(cluster_sizes, dtype=float)[formed]
    masses = np.abs(np.asarray(cluster_masses, dtype=float)[formed])
    if len(sizes) < 2:
        return None

    ensure_headless_matplotlib_backend()
    import matplotlib.pyplot as plt

    subtitle = f"Largest cluster in each of {len(sizes):,} permutations"
    with plt.rc_context(FIGURE_RC):
        fig, ax = plt.subplots(figsize=(6.2, 4.4))
        ax.scatter(sizes, masses, s=12, color="#3b5ba9", alpha=0.35, linewidths=0)
        # A line and r need sizes and masses that vary.
        if np.ptp(sizes) > 0 and np.ptp(masses) > 0:
            ends = np.array([sizes.min(), sizes.max()])
            fit = np.polyval(np.polyfit(sizes, masses, 1), ends)
            ax.plot(ends, fit, color="#15181d", linewidth=1)
            subtitle += f", Pearson r = {np.corrcoef(sizes, masses)[0, 1]:.3f}"
        ax.set_xlabel("Cluster size (voxels)")
        ax.set_ylabel("Cluster mass (|sum of t|)")
        set_titles(ax, "Cluster size against cluster mass", subtitle)
        return savefig_close(fig, output_file, fmt="pdf", opts=SaveFigOptions(dpi=dpi))
