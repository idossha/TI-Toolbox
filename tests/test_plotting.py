#!/usr/bin/env python3
"""
Tests for the tit.plotting package.

Covers:
- tit/plotting/_common.py: SaveFigOptions, ensure_headless_matplotlib_backend, savefig_close
- tit/plotting/stats.py: plot_permutation_null_distribution, plot_cluster_size_mass_correlation
- tit/plotting/ti_metrics.py: pareto_front, plot_intensity_vs_focality
"""

import os
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, patch, call

import numpy as np
import pytest

# Ensure seaborn is mocked before any tit.plotting imports (not in conftest)
for _mod in ("seaborn", "scipy.ndimage", "scipy.stats"):
    sys.modules.setdefault(_mod, MagicMock())


# ============================================================================
# _common.py tests
# ============================================================================


@pytest.mark.unit
class TestSaveFigOptions:
    """Tests for SaveFigOptions dataclass."""

    def test_default_values(self):
        from tit.plotting._common import SaveFigOptions

        opts = SaveFigOptions()
        assert opts.dpi == 600
        assert opts.bbox_inches == "tight"
        assert opts.facecolor == "white"
        assert opts.edgecolor == "none"

    def test_custom_values(self):
        from tit.plotting._common import SaveFigOptions

        opts = SaveFigOptions(
            dpi=300, bbox_inches="standard", facecolor="black", edgecolor="red"
        )
        assert opts.dpi == 300
        assert opts.bbox_inches == "standard"
        assert opts.facecolor == "black"
        assert opts.edgecolor == "red"

    def test_frozen(self):
        from tit.plotting._common import SaveFigOptions

        opts = SaveFigOptions()
        with pytest.raises(AttributeError):
            opts.dpi = 100


@pytest.mark.unit
class TestEnsureHeadlessMatplotlibBackend:
    """Tests for ensure_headless_matplotlib_backend."""

    def test_sets_mplbackend_env_variable(self):
        from tit.plotting._common import ensure_headless_matplotlib_backend

        # Remove MPLBACKEND if set, so setdefault can set it
        old = os.environ.pop("MPLBACKEND", None)
        try:
            ensure_headless_matplotlib_backend()
            # Should have set (or tried to set) MPLBACKEND
            # Since matplotlib is mocked, the env var should be set
            assert "MPLBACKEND" in os.environ
        finally:
            if old is not None:
                os.environ["MPLBACKEND"] = old
            else:
                os.environ.pop("MPLBACKEND", None)

    def test_custom_backend(self):
        from tit.plotting._common import ensure_headless_matplotlib_backend

        old = os.environ.pop("MPLBACKEND", None)
        try:
            ensure_headless_matplotlib_backend(backend="TkAgg")
            # setdefault only sets if not already set
            assert os.environ.get("MPLBACKEND") is not None
        finally:
            if old is not None:
                os.environ["MPLBACKEND"] = old
            else:
                os.environ.pop("MPLBACKEND", None)

    def test_does_not_override_existing_backend(self):
        """When the current backend differs from the requested one, it should not override."""
        import matplotlib

        from tit.plotting._common import ensure_headless_matplotlib_backend

        # Make get_backend return a different backend
        matplotlib.get_backend.return_value = "TkAgg"
        matplotlib.use.reset_mock()
        ensure_headless_matplotlib_backend(backend="Agg")
        # An already-selected backend is left alone: matplotlib.use is never called.
        matplotlib.use.assert_not_called()

    def test_calls_matplotlib_use_when_no_backend(self):
        """When current backend is empty or matches, it should call matplotlib.use."""
        import matplotlib

        from tit.plotting._common import ensure_headless_matplotlib_backend

        matplotlib.get_backend.return_value = ""
        ensure_headless_matplotlib_backend(backend="Agg")
        matplotlib.use.assert_called_with("Agg")


@pytest.mark.unit
class TestSavefigClose:
    """Tests for savefig_close."""

    def test_calls_savefig_and_close(self):
        import matplotlib.pyplot as plt

        from tit.plotting._common import SaveFigOptions, savefig_close

        fig = MagicMock()
        result = savefig_close(fig, "/tmp/test_plot.pdf")

        # Should call fig.savefig with default opts
        fig.savefig.assert_called_once_with(
            "/tmp/test_plot.pdf",
            dpi=600,
            bbox_inches="tight",
            facecolor="white",
            edgecolor="none",
            format=None,
        )
        # Should close the figure
        plt.close.assert_called_with(fig)
        # Should return the output file path
        assert result == "/tmp/test_plot.pdf"

    def test_custom_format_and_opts(self):
        from tit.plotting._common import SaveFigOptions, savefig_close

        fig = MagicMock()
        opts = SaveFigOptions(
            dpi=300, bbox_inches="standard", facecolor="black", edgecolor="red"
        )
        result = savefig_close(fig, "/tmp/test.png", fmt="png", opts=opts)

        fig.savefig.assert_called_once_with(
            "/tmp/test.png",
            dpi=300,
            bbox_inches="standard",
            facecolor="black",
            edgecolor="red",
            format="png",
        )
        assert result == "/tmp/test.png"

    def test_returns_output_file(self):
        from tit.plotting._common import savefig_close

        fig = MagicMock()
        result = savefig_close(fig, "my_output.pdf", fmt="pdf")
        assert result == "my_output.pdf"


# ============================================================================
# stats.py tests
# ============================================================================


@pytest.mark.unit
class TestPlotPermutationNullDistribution:
    """Tests for plot_permutation_null_distribution."""

    def test_basic_size_stat(self, tmp_path):
        import matplotlib.pyplot as plt

        from tit.plotting.stats import plot_permutation_null_distribution

        mock_fig = MagicMock()
        mock_ax = MagicMock()
        mock_ax.hist.return_value = (np.array([1.0, 2.0]), None, None)
        plt.subplots.return_value = (mock_fig, mock_ax)
        mock_ax.get_legend_handles_labels.return_value = (["h1"], ["l1"])

        null_dist = np.random.rand(1000) * 100
        observed = [
            {"stat_value": 150.0, "p_value": 0.01},
            {"stat_value": 50.0, "p_value": 0.10},
        ]
        output_file = str(tmp_path / "null_dist.pdf")

        result = plot_permutation_null_distribution(
            null_distribution=null_dist,
            threshold=120.0,
            observed_clusters=observed,
            output_file=output_file,
            cluster_stat="size",
        )

        assert result == output_file
        mock_fig.savefig.assert_called_once()
        assert mock_ax.axvline.call_count == 1  # the threshold
        assert mock_ax.scatter.call_count == 2  # one group of triangles each

    def test_mass_stat_labels(self, tmp_path):
        import matplotlib.pyplot as plt

        from tit.plotting.stats import plot_permutation_null_distribution

        mock_fig = MagicMock()
        mock_ax = MagicMock()
        mock_ax.hist.return_value = (np.array([1.0, 2.0]), None, None)
        plt.subplots.return_value = (mock_fig, mock_ax)

        null_dist = np.random.rand(500) * 50
        observed = [{"stat_value": 30.0, "p_value": 0.03}]
        output_file = str(tmp_path / "null_mass.pdf")

        result = plot_permutation_null_distribution(
            null_distribution=null_dist,
            threshold=25.0,
            observed_clusters=observed,
            output_file=output_file,
            cluster_stat="mass",
            alpha=0.01,
        )

        assert result == output_file

    def test_no_observed_clusters(self, tmp_path):
        import matplotlib.pyplot as plt

        from tit.plotting.stats import plot_permutation_null_distribution

        mock_fig = MagicMock()
        mock_ax = MagicMock()
        mock_ax.hist.return_value = (np.array([1.0, 2.0]), None, None)
        plt.subplots.return_value = (mock_fig, mock_ax)

        null_dist = np.random.rand(200) * 10
        output_file = str(tmp_path / "null_empty.pdf")

        result = plot_permutation_null_distribution(
            null_distribution=null_dist,
            threshold=8.0,
            observed_clusters=[],
            output_file=output_file,
        )

        assert result == output_file
        assert mock_ax.axvline.call_count == 1
        mock_ax.scatter.assert_not_called()

    def test_cluster_without_p_value(self, tmp_path):
        """When p_value is missing, significance is determined by stat_value > threshold."""
        import matplotlib.pyplot as plt

        from tit.plotting.stats import plot_permutation_null_distribution

        mock_fig = MagicMock()
        mock_ax = MagicMock()
        mock_ax.hist.return_value = (np.array([1.0, 2.0]), None, None)
        plt.subplots.return_value = (mock_fig, mock_ax)

        null_dist = np.random.rand(200) * 10
        observed = [
            {"stat_value": 15.0},  # No p_value, > threshold => significant
            {"stat_value": 3.0},  # No p_value, < threshold => non-significant
        ]
        output_file = str(tmp_path / "null_no_p.pdf")

        result = plot_permutation_null_distribution(
            null_distribution=null_dist,
            threshold=8.0,
            observed_clusters=observed,
            output_file=output_file,
        )

        assert result == output_file
        assert [c.args[0] for c in mock_ax.scatter.call_args_list] == [[3.0], [15.0]]

    def test_multiple_significant_clusters_label_once(self, tmp_path):
        """Each group of clusters is labelled once."""
        import matplotlib.pyplot as plt

        from tit.plotting.stats import plot_permutation_null_distribution

        mock_fig = MagicMock()
        mock_ax = MagicMock()
        mock_ax.hist.return_value = (np.array([1.0, 2.0]), None, None)
        plt.subplots.return_value = (mock_fig, mock_ax)

        null_dist = np.random.rand(200) * 10
        observed = [
            {"stat_value": 15.0, "p_value": 0.01},  # sig #1 - gets label
            {"stat_value": 12.0, "p_value": 0.02},  # sig #2 - no label
            {"stat_value": 3.0, "p_value": 0.10},  # non-sig #1 - gets label
            {"stat_value": 2.0, "p_value": 0.50},  # non-sig #2 - no label
        ]
        output_file = str(tmp_path / "multi.pdf")

        result = plot_permutation_null_distribution(
            null_distribution=null_dist,
            threshold=8.0,
            observed_clusters=observed,
            output_file=output_file,
        )

        assert result == output_file
        drawn = [c.args[0] for c in mock_ax.scatter.call_args_list]
        assert drawn == [[3.0, 2.0], [15.0, 12.0]]


@pytest.mark.unit
class TestPlotClusterSizeMassCorrelation:
    """Tests for plot_cluster_size_mass_correlation."""

    def test_returns_none_when_insufficient_data(self, tmp_path):
        from tit.plotting.stats import plot_cluster_size_mass_correlation

        # All zeros => mask removes everything
        sizes = np.array([0, 0, 0])
        masses = np.array([0, 0, 0])
        output_file = str(tmp_path / "corr.pdf")

        result = plot_cluster_size_mass_correlation(sizes, masses, output_file)
        assert result is None

    def test_returns_none_single_nonzero_point(self, tmp_path):
        from tit.plotting.stats import plot_cluster_size_mass_correlation

        sizes = np.array([5, 0, 0])
        masses = np.array([10, 0, 0])
        output_file = str(tmp_path / "corr.pdf")

        result = plot_cluster_size_mass_correlation(sizes, masses, output_file)
        assert result is None

    def test_basic_correlation_plot(self, tmp_path):
        import matplotlib.pyplot as plt
        import seaborn as sns

        from tit.plotting.stats import plot_cluster_size_mass_correlation

        mock_fig = MagicMock()
        mock_ax = MagicMock()
        plt.subplots.return_value = (mock_fig, mock_ax)

        sizes = np.array([10, 20, 30, 40, 50], dtype=float)
        masses = np.array([15, 25, 35, 45, 55], dtype=float)
        output_file = str(tmp_path / "corr.pdf")

        with patch("scipy.stats.pearsonr", return_value=(0.95, 0.001)):
            result = plot_cluster_size_mass_correlation(
                sizes, masses, output_file, dpi=150
            )

        assert result == output_file
        mock_fig.savefig.assert_called_once()

    def test_zeros_filtered_out(self, tmp_path):
        import matplotlib.pyplot as plt
        import seaborn as sns

        from tit.plotting.stats import plot_cluster_size_mass_correlation

        mock_fig = MagicMock()
        mock_ax = MagicMock()
        plt.subplots.return_value = (mock_fig, mock_ax)

        # Includes zeros that should be filtered
        sizes = np.array([0, 10, 0, 20, 30], dtype=float)
        masses = np.array([0, 15, 0, 25, 35], dtype=float)
        output_file = str(tmp_path / "corr_filtered.pdf")

        with patch("scipy.stats.pearsonr", return_value=(0.8, 0.05)):
            result = plot_cluster_size_mass_correlation(sizes, masses, output_file)

        assert result == output_file


# ============================================================================
# ti_metrics.py tests
# ============================================================================


@pytest.mark.unit
class TestParetoFront:
    """tit.plotting.ti_metrics.pareto_front, against points placed by hand."""

    def test_keeps_only_points_nothing_beats_on_both(self):
        from tit.plotting.ti_metrics import pareto_front

        #      front  beaten  front  beaten (equal x)  front
        x = [1.0, 1.0, 2.0, 2.0, 3.0]
        y = [9.0, 4.0, 6.0, 5.0, 1.0]
        assert pareto_front(x, y) == [4, 2, 0]

    def test_equal_points_are_listed_once(self):
        from tit.plotting.ti_metrics import pareto_front

        assert pareto_front([2.0, 2.0], [3.0, 3.0]) == [0]


@pytest.mark.unit
class TestPlotIntensityVsFocality:
    """Tests for plot_intensity_vs_focality."""

    @pytest.mark.parametrize(
        "intensity, focality",
        [([], [0.1]), ([1.0], []), ([float("nan")], [1.0])],
    )
    def test_returns_none_without_a_finite_point(self, tmp_path, intensity, focality):
        from tit.plotting.ti_metrics import plot_intensity_vs_focality

        out = str(tmp_path / "scatter.png")
        assert (
            plot_intensity_vs_focality(
                intensity=intensity, focality=focality, output_file=out
            )
            is None
        )

    def test_marks_the_front_and_the_largest_product(self, tmp_path):
        import matplotlib.pyplot as plt

        from tit.plotting.ti_metrics import plot_intensity_vs_focality

        fig, ax = MagicMock(), MagicMock()
        plt.subplots.return_value = (fig, ax)
        out = str(tmp_path / "scatter.png")
        # Products 3, 8, 6; the NaN montage is left out and does not shift the names.
        result = plot_intensity_vs_focality(
            intensity=[1.0, float("nan"), 2.0, 3.0],
            focality=[3.0, 9.0, 4.0, 2.0],
            labels=["a", "nan", "b", "c"],
            output_file=out,
        )

        assert result == out
        _, ring = ax.scatter.call_args_list
        assert ring.args == ([2.0], [4.0])
        assert ring.kwargs["label"] == "max strength × focality"
        (front,) = ax.plot.call_args_list
        assert front.args == ([3.0, 2.0], [2.0, 4.0])
        assert front.kwargs["label"] == "Pareto front"
        texts = [c.args[0] for c in ax.annotate.call_args_list]
        assert texts == ["b", "3 montages"]


# ============================================================================
# __init__.py tests
# ============================================================================


@pytest.mark.unit
class TestPlottingPackageExports:
    """Tests for tit.plotting __init__.py exports."""

    def test_all_exports_accessible(self):
        import tit.plotting

        for name in tit.plotting.__all__:
            assert hasattr(tit.plotting, name), f"{name} not exported from tit.plotting"

    def test_savefig_options_exported(self):
        from tit.plotting import SaveFigOptions

        opts = SaveFigOptions()
        assert opts.dpi == 600

    def test_function_exports_are_the_implementing_modules_functions(self):
        import tit.plotting
        from tit.plotting import _common, stats, ti_metrics

        for module, names in (
            (_common, ("ensure_headless_matplotlib_backend", "savefig_close")),
            (
                stats,
                (
                    "plot_permutation_null_distribution",
                    "plot_cluster_size_mass_correlation",
                ),
            ),
            (ti_metrics, ("plot_intensity_vs_focality",)),
        ):
            for name in names:
                assert getattr(tit.plotting, name) is getattr(module, name), name


# ============================================================================
# nilearn/surface.py — fsaverage surface rendering
# ============================================================================


@pytest.mark.unit
class TestRenderFsaverageMap:
    """tit.plotting.nilearn.surface.render_fsaverage_map / render_surface_stats_result."""

    def _mock_subplots(self):
        # 2x2 object array of axes mocks + a figure mock, matching plt.subplots.
        axes = np.empty((2, 2), dtype=object)
        for i in range(2):
            for j in range(2):
                axes[i, j] = MagicMock()
        fig = MagicMock()
        sys.modules["matplotlib.pyplot"].subplots = MagicMock(return_value=(fig, axes))
        return fig

    def test_wrong_length_raises(self):
        from tit.plotting.nilearn.surface import render_fsaverage_map

        with pytest.raises(ValueError):
            render_fsaverage_map(np.zeros(100), spacing=5)

    def test_paints_four_panels(self):
        from tit.plotting.nilearn import surface
        from tit.source.fsaverage import _FSAVG_NODES

        self._mock_subplots()
        plotting = sys.modules["nilearn.plotting"]
        plotting.plot_surf_stat_map = MagicMock()

        fig = surface.render_fsaverage_map(np.zeros(_FSAVG_NODES[5]), spacing=5)
        # 2 hemispheres x 2 views = 4 surface panels.
        assert plotting.plot_surf_stat_map.call_count == 4
        assert fig is not None

    def test_stats_result_renders_effect_and_clusters(self, tmp_path, monkeypatch):
        from tit.plotting.nilearn import surface
        from tit.source.fsaverage import _FSAVG_NODES

        n = _FSAVG_NODES[5]
        msh = tmp_path / "surface_stats.msh"
        msh.write_bytes(b"$MeshFormat")
        fields = {
            "r": np.zeros(n),
            "t": np.zeros(n),
            "p": np.ones(n),
            "sig_mask": np.concatenate([np.ones(10), np.zeros(n - 10)]),
        }
        # SimNIBS's reader is faked at the mesh_io boundary; the real .msh round trip is
        # tests/numerical/test_fsaverage_msh.py.
        monkeypatch.setattr(
            sys.modules["simnibs.mesh_tools.mesh_io"],
            "read_msh",
            lambda path: SimpleNamespace(
                field={k: SimpleNamespace(value=v) for k, v in fields.items()}
            ),
            raising=False,
        )
        calls = []
        monkeypatch.setattr(
            surface,
            "render_fsaverage_map",
            lambda values, spacing=5, **kw: calls.append(kw.get("title"))
            or kw.get("out_path"),
        )
        written = surface.render_surface_stats_result(str(msh), str(tmp_path / "out"))
        # effect (r) map + significant-cluster map.
        assert len(written) == 2
        assert "r map" in calls and "significant clusters" in calls
