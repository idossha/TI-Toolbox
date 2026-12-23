"""The cluster size against mass figure, drawn with real matplotlib.

Points are placed by hand: five permutations, one of which formed no cluster, with the
signed masses the engine keeps for each permutation's largest cluster.

Run (in the image)::

    simnibs_python -m pytest tests/numerical/test_size_mass_figure.py -q -p no:cacheprovider
"""

from __future__ import annotations

import numpy as np
import pytest


@pytest.fixture
def draw(monkeypatch, tmp_path):
    """Run the plot and hand back its axes."""
    import tit.plotting.stats as stats

    figures = []

    def keep(fig, output_file, **kw):
        fig.savefig(output_file, format=kw["fmt"])
        figures.append(fig)
        return output_file

    monkeypatch.setattr(stats, "savefig_close", keep)

    def run(sizes, masses):
        out = tmp_path / "size_mass.pdf"
        stats.plot_cluster_size_mass_correlation(
            np.array(sizes), np.array(masses), str(out)
        )
        assert out.read_bytes().startswith(b"%PDF")
        return figures[-1].axes[0]

    yield run
    import matplotlib.pyplot as plt

    for fig in figures:
        plt.close(fig)


def test_negative_clusters_are_drawn_and_empty_permutations_are_not(draw) -> None:
    ax = draw([10, 20, 0, 30, 40], [-20.0, 40.0, 0.0, -60.0, 80.0])
    assert ax.collections[0].get_offsets().tolist() == [
        [10, 20],
        [20, 40],
        [30, 60],
        [40, 80],
    ]
    (subtitle,) = (t.get_text() for t in ax.texts)
    assert subtitle == "Largest cluster in each of 4 permutations, Pearson r = 1.000"
    assert ax.lines[0].get_ydata() == pytest.approx([20, 80])  # mass = 2 x size


def test_equal_sizes_get_neither_a_line_nor_r(draw) -> None:
    ax = draw([5, 5, 5], [9.0, -10.0, 11.0])
    assert not ax.lines
    assert "r =" not in ax.texts[0].get_text()
