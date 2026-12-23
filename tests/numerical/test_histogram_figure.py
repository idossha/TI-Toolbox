"""The analyzer histogram: two shapes, their means, an axis that keeps the target whole.

What this pins
    1. The target and the tissue are each drawn as a share of their own area, and the axis
       ends at 1.02 times the **area-weighted** 99.9th percentile (the one ``results.csv``
       reports), or at the target's maximum when that is higher.
    2. The legend names the tissue and gives both means in the field's own unit; the means
       are the two vertical lines.
    3. The x axis and the analysis scene's colour bar carry the unit
       ``tit.constants.FIELD_REGISTRY`` gives the field: ``hf_power_density`` is W/m^3,
       ``TI_max`` is V/m.

Where the numbers come from
    A hand calculation. Values ``0.5`` (area 1000) and ``1, 2, ..., 10`` (area 1 each), total
    area 1010: the cumulative area first reaches 99.9 % of 1010 (1008.99) at value 9
    (1000 + 9 = 1009), so the weighted 99.9th percentile is 9; ``np.percentile`` of the same
    eleven values gives 9.99. The weighted mean is (500 + 55) / 1010 = 0.5495. The same 9
    must come out of :meth:`Analyzer._compute_focality_metrics` (the results.csv path).
    Units: the registry's ``units`` strings, ``^3`` shown as a superscript.

Run (in the image; matplotlib is real there)::

    simnibs_python -m pytest tests/numerical/test_histogram_figure.py -q -p no:cacheprovider

Deliberately elsewhere
    The desktop's labels for the same numbers: desktop/tests/unit/results-analysis-view-p33.test.ts.
"""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

VALUES = np.array([0.5, *range(1, 11)], dtype=float)
AREAS = np.array([1000.0, *([1.0] * 10)])
HAND_P999 = 9.0  # see the module docstring


@pytest.fixture
def drawn(monkeypatch):
    """Run ``save_histogram`` and hand back the figure it saved (still open)."""
    import tit.plotting._common as common

    figures = []

    def keep(fig, output_file, **kw):
        figures.append(fig)
        fig.savefig(output_file, format=kw.get("fmt"))
        return output_file

    monkeypatch.setattr(common, "savefig_close", keep)

    def run(tmp_path, roi=slice(6, None), **kwargs):
        from tit.analyzer.visualizer import save_histogram

        out = save_histogram(
            whole_head_values=VALUES,
            roi_values=VALUES[roi],
            output_dir=tmp_path,
            whole_head_weights=AREAS,
            roi_weights=AREAS[roi],
            **kwargs,
        )
        assert out is not None and out.is_file() and out.stat().st_size > 0
        return figures[-1]

    yield run
    import matplotlib.pyplot as plt

    for fig in figures:
        plt.close(fig)


def _legend(fig) -> list[str]:
    return [t.get_text() for t in fig.axes[0].get_legend().get_texts()]


def test_the_axis_ends_above_the_weighted_999th_percentile_results_csv_reports(
    drawn, tmp_path
) -> None:
    from tit.analyzer.analyzer import Analyzer

    assert np.percentile(VALUES, 99.9) > HAND_P999 + 0.5  # the case tells them apart
    reported = Analyzer._compute_focality_metrics(None, VALUES, AREAS)
    assert reported["percentile_99_9"] == pytest.approx(HAND_P999)
    fig = drawn(tmp_path, roi=slice(1, 4))  # a target of 1, 2, 3
    assert fig.axes[0].get_xlim() == pytest.approx((0.0, 1.02 * HAND_P999))


def test_a_target_past_that_percentile_is_not_cut(drawn, tmp_path) -> None:
    fig = drawn(tmp_path)  # a target of 6 ... 10
    ax = fig.axes[0]
    assert ax.get_xlim() == pytest.approx((0.0, 10.0))
    shares = [patch.get_data().values.sum() for patch in ax.patches]
    assert shares == pytest.approx([1.0, 1.0])


def test_the_lines_and_the_legend_give_both_means(drawn, tmp_path) -> None:
    fig = drawn(tmp_path, roi_mean=8.0, tissue="GM+WM")
    ax = fig.axes[0]
    assert (
        ax.get_title(loc="left") == "Field in the target and in grey and white matter"
    )
    assert [line.get_xdata()[0] for line in ax.lines] == pytest.approx(
        [555 / 1010, 8.0]
    )
    assert _legend(fig) == [
        "grey and white matter, mean 0.55 V/m",
        "target, mean 8.00 V/m",
    ]


def test_hf_power_density_is_labelled_in_watts_per_cubic_metre(drawn, tmp_path) -> None:
    fig = drawn(tmp_path, field_name="hf_power_density", roi_mean=8.0)
    assert fig.axes[0].get_xlabel() == "hf_power_density (W/m³)"
    assert all(label.endswith("W/m³") for label in _legend(fig))


def test_ti_max_stays_in_volts_per_metre(drawn, tmp_path) -> None:
    fig = drawn(tmp_path, field_name="TI_max")
    assert fig.axes[0].get_xlabel() == "TI_max (V/m)"


@pytest.mark.parametrize(
    "field, unit",
    [
        ("hf_power_density", "W/m³"),
        ("hf_rms", "V/m"),
        ("TI_max", "V/m"),
        ("hf_peak", "V/m"),
    ],
)
def test_scene_colour_bar_unit_is_the_fields(field, unit) -> None:
    from tit import constants as const
    from tit.analyzer.scene import _meta

    # The registry is the spec: its "^3" is what the superscript shows.
    assert const.get_field_spec(field).units.replace("^3", "³") == unit
    plan = SimpleNamespace(cursor_ras=(1.0, 2.0, 3.0), rule="test", as_dict=dict)
    meta = _meta({}, plan, field, np.array([0.0, 0.2, 0.4]), 0.08, 0.4, "voxels")
    assert meta["field"]["unit"] == unit
    assert meta["field"]["name"] == field
