"""No number moved in the 2026-12 rewrite, and the one figure says what the record says.

What it pins, on the authored head of ``test_tissue_geometry.py`` (concentric shells of
CSF, bone and skin around a two-hemisphere brain):

* every number the analyzer wrote before the rewrite -- voxel counts, volume, and thickness
  mean, SD, min and max, plus the median and IQR its figure printed -- equals the record's;
* ``tissue_thickness.png`` is 11 in wide at 180 dpi (read from the PNG's own IHDR and pHYs
  chunks with the standard library), with one row per tissue whose title and summary line
  carry the record's values;
* each histogram draws the record's ``histogram`` bar for bar (heights in % of the medial
  voxels, x limits the first and last edge), coloured on its row's colour bar, with an IQR
  strip at least one bin wide and the clipped tail stated when ``beyond`` is not zero;
* drawing raises no warning.

The regression compares with ``tests/fixtures/tissue_head_outputs.json``, captured on
2026-10-22 from the analyzer at commit b82a774a by the ``capture`` helper of this file as it
was then (``git show 0655f0c9:tests/numerical/test_tissue_figure.py``): ``result`` is the old
``TissueAnalyzer.analyze()`` dict, ``figure.stats`` the old statistics box. The method has not
changed since (``git log -- tit/pre/tissue_analyzer.py``); on Dataset 000 sub-LA and sub-101
the record also equals the ``.txt`` reports the analyzer at fdb7edcb wrote.

The regression needs only numpy, scipy and nibabel (``host_numerical``); the figure checks
need real matplotlib, so they run in the image (``idossha/ti-toolbox``)::

    docker run --rm --platform linux/amd64 -v "$PWD":/ti-toolbox:ro -w /ti-toolbox \\
        -e PYTEST_ADDOPTS="-p no:cacheprovider -o log_file=/tmp/pytest.log" \\
        --entrypoint /root/SimNIBS-4.6/bin/simnibs_python idossha/ti-toolbox:pre-test \\
        -m pytest tests/numerical/test_tissue_figure.py tests/numerical/test_tissue_geometry.py -q
"""

from __future__ import annotations

import json
import logging
import re
import struct
import warnings
from pathlib import Path

import pytest

from tests.numerical.test_tissue_geometry import (  # noqa: F401 -- ta is a fixture
    CENTRE,
    SHAPE,
    SID,
    ZOOMS,
    _head,
    _out,
    _project,
    _run,
    _tissue,
    ta,
)

GOLDEN = Path(__file__).resolve().parents[1] / "fixtures" / "tissue_head_outputs.json"
TISSUES = ("bone", "csf", "skin")


@pytest.fixture(scope="module")
def head():
    return _head(SHAPE, ZOOMS, CENTRE)


@pytest.mark.host_numerical
def test_every_number_is_the_one_the_analyzer_wrote_before(ta, head, tmp_path):
    expected = json.loads(GOLDEN.read_text(encoding="utf-8"))["tissues"]
    labels, affine, _ = head
    project = _project(tmp_path, labels, affine)

    with pytest.MonkeyPatch.context() as mp:
        record = _run(ta, project, mp)

    for tissue in TISSUES:
        want, got = expected[tissue], _tissue(record, tissue)
        old = want["result"]
        assert got["voxels_total"] == old["voxels"]["total"], tissue
        assert got["voxels_kept"] == old["voxels"]["filtered"], tissue
        # Same arithmetic on the same arrays; the tolerance absorbs only a last-bit
        # difference between the host's and the image's numpy summation.
        assert got["volume_cm3"] == pytest.approx(old["volume_cm3"], rel=1e-12)
        th = got["thickness_mm"]
        for new, was in (
            ("mean", "mean"),
            ("sd", "std"),
            ("min", "min"),
            ("max", "max"),
        ):
            assert th[new] == pytest.approx(old["thickness"][was], rel=1e-12), (
                tissue,
                new,
            )
        # The old statistics box printed the median and IQR to two decimals.
        (box,) = want["figure"]["stats"]
        median = re.search(r"Median: ([\d.]+) mm", box).group(1)
        q1, q3 = re.search(r"IQR: ([\d.]+) - ([\d.]+) mm", box).groups()
        assert (f"{th['median']:.2f}", f"{th['q1']:.2f}", f"{th['q3']:.2f}") == (
            median,
            q1,
            q3,
        ), tissue


def _drawn(ta, project, monkeypatch):
    """Run the analysis with real matplotlib, keeping the figure it saves open."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.figure import Figure

    kept, save = [], Figure.savefig

    def keep(fig, *args, **kwargs):
        kept.append(fig)
        return save(fig, *args, **kwargs)

    monkeypatch.setattr(Figure, "savefig", keep)
    monkeypatch.setattr(plt, "close", lambda *a, **k: None)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        ta.run_tissue_analysis(str(project), SID, logger=logging.getLogger("t"))
    (fig,) = kept
    record = json.loads((_out(project) / "tissue_analysis.json").read_text("utf-8"))
    return fig, record


@pytest.fixture()
def drawn(ta, head, tmp_path, monkeypatch):
    """Function scope: the conftest skips this module on a host without matplotlib in a
    function-scoped fixture, which a module-scoped one would run before."""
    labels, affine, _ = head
    project = _project(tmp_path, labels, affine)
    fig, record = _drawn(ta, project, monkeypatch)
    yield project, fig, record
    import matplotlib.pyplot as plt

    plt.close(fig)


def test_the_png_is_11_inches_wide_at_180_dpi(drawn):
    project, _, record = drawn
    png = (_out(project) / record["files"]["figure"]).read_bytes()

    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    width, _height = struct.unpack(">II", png[16:24])
    at = png.find(b"pHYs")
    x_per_m, y_per_m, unit = struct.unpack(">IIB", png[at + 4 : at + 13])
    assert width == 11 * 180
    assert unit == 1 and x_per_m == y_per_m == round(180 / 0.0254)


def test_one_row_per_tissue_states_the_record(drawn):
    _, fig, record = drawn
    texts = [t.get_text() for t in fig.texts]

    for res in record["tissues"]:
        th = res["thickness_mm"]
        assert res["name"] in texts, res["name"]
        (summary,) = [t for t in texts if t.startswith(f"{res['volume_cm3']:.1f} cm³")]
        assert f"median {th['median']:.2f} mm" in summary
        assert f"(IQR {th['q1']:.2f}–{th['q3']:.2f})" in summary
        assert f"mean {th['mean']:.2f} ± {th['sd']:.2f} mm" in summary
    # Per row: the slice strip, its colour bar and the histogram.
    assert len(fig.axes) == 3 * len(record["tissues"])


def test_each_histogram_draws_the_record_bar_for_bar(drawn):
    import numpy as np
    from matplotlib.patches import Rectangle

    _, fig, record = drawn
    for i, res in enumerate(record["tissues"]):
        cax, hax = fig.axes[3 * i + 1], fig.axes[3 * i + 2]
        hist, th = res["histogram"], res["thickness_mm"]
        edges = np.asarray(hist["edges_mm"])
        (bars,) = hax.containers
        x = np.array([b.get_x() + b.get_width() / 2 for b in bars])
        np.testing.assert_allclose(x, (edges[:-1] + edges[1:]) / 2)
        np.testing.assert_allclose(
            [b.get_height() for b in bars], 100 * np.asarray(hist["counts"]) / th["n"]
        )
        assert hax.get_xlim()[1] == pytest.approx(edges[-1])
        # Coloured on the same scale as the slices: the row's colour bar.
        cbar = cax._colorbar
        for b, centre in zip(bars, x):
            np.testing.assert_allclose(b.get_facecolor(), cbar.cmap(cbar.norm(centre)))
        # The IQR strip: the one patch that is not a bar, never narrower than a bin.
        (strip,) = [p for p in hax.patches if p not in bars.patches]
        assert isinstance(strip, Rectangle)
        assert strip.get_width() >= edges[1] - edges[0] - 1e-9
        assert (
            strip.get_x() <= th["q1"] and strip.get_x() + strip.get_width() >= th["q3"]
        )
        tail = [t.get_text() for t in hax.texts if "beyond" in t.get_text()]
        if hist["beyond"]:
            assert tail == [
                f"max {th['max']:.1f} mm\n"
                f"{100 * hist['beyond'] / th['n']:.1f} % beyond"
            ]
        else:
            assert tail == []
