"""The Nilearn Visuals slice PDF: where its panels sit, what they draw and what they say.

The field is authored: a 20 mm cube of 0.10 V/m left of the midline, a single 0.30 V/m voxel
in it, and 0.01 V/m in a larger cube round it, on the 182x218x182 1 mm MNI grid (x runs
right to left on disk, as FSL's and the simulator's do). Expected positions are the cube's
own edges.

Run (in the image; nilearn and matplotlib are real there)::

    simnibs_python -m pytest tests/numerical/test_nilearn_slices.py -q -p no:cacheprovider

It runs in a subprocess because ``tests/conftest.py`` mocks nilearn in this interpreter.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
#: MNI millimetres of the strong cube, half-open: x, y, z.
CUBE = ((-50, -30), (0, 20), (10, 30))

_SCRIPT = r"""
import json, sys
import matplotlib
matplotlib.use("Agg")
import nibabel as nib, numpy as np
from tit.plotting.nilearn import img_slices as m

cube, out, cutoffs, n = json.loads(sys.argv[1]), sys.argv[2], json.loads(sys.argv[3]), int(sys.argv[4])
affine = np.array([[-1, 0, 0, 90], [0, 1, 0, -126], [0, 0, 1, -72], [0, 0, 0, 1.0]])
i, j, k = np.indices((182, 218, 182))
mm = (90 - i, j - 126, k - 72)
inside = lambda pad: np.all([(c >= lo - pad) & (c < hi + pad) for c, (lo, hi) in zip(mm, cube)], axis=0)
data = np.where(inside(10), 0.01, 0.0)
data[inside(0)] = 0.10
data[90 + 40, 126 + 10, 72 + 20] = 0.30
figures = []
save = m.savefig_close
def keep(fig, path, **kw):
    fig.canvas.draw()
    figures.append(fig)
    fig.savefig(path, format="pdf")
    return path
m.savefig_close = keep
path = m.create_pdf_entry_point_group(
    nib.Nifti1Image(data[..., None], affine), "g", out, *cutoffs, n_fields=n)
fig = figures[0]
facts = {"path": path, "texts": [t.get_text() for t in fig.texts], "panels": []}
for ax in fig.axes:
    if len(ax.images) == 2:
        shown = np.ma.getmaskarray(ax.images[1].get_array())
        rows, cols = np.nonzero(~shown)
        box = ax.get_window_extent()
        facts["panels"].append({"drawn": int((~shown).sum()), "width": shown.shape[1],
            "mean_col": float(cols.mean()) if cols.size else None,
            "px_per_mm": [box.width / shown.shape[1], box.height / shown.shape[0]],
            "sides": [t.get_text() for t in ax.texts]})
    else:
        facts["ticks"] = [t.get_text() for t in ax.get_xticklabels()]
print("RESULT " + json.dumps(facts))
"""


def _draw(tmp_path: Path, cutoffs, n: int = 1) -> dict:
    done = subprocess.run(
        [sys.executable, "-c", _SCRIPT]
        + [json.dumps(CUBE), str(tmp_path), json.dumps(cutoffs), str(n)],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": str(ROOT)},
        capture_output=True,
        text=True,
        timeout=300,
    )
    text = done.stdout + done.stderr
    if "No module named 'nilearn'" in text or "No module named 'matplotlib'" in text:
        pytest.skip("skipping: needs real nilearn and matplotlib (run in the image)")
    assert done.returncode == 0, text[-3000:]
    line = next(l for l in done.stdout.splitlines() if l.startswith("RESULT "))
    return json.loads(line.removeprefix("RESULT "))


@pytest.fixture(scope="module")
def drawn(tmp_path_factory):
    return _draw(tmp_path_factory.mktemp("slices"), [0.05, 0.2], n=3)


def test_every_slice_cuts_the_field_and_is_labelled_in_mni_mm(drawn) -> None:
    labels = [t for t in drawn["texts"] if t.endswith(" mm")]
    assert [t[0] for t in labels] == list("zzzzyyxx")
    for label in labels:
        value = float(label[4:-3].replace("\u2212", "-"))
        low, high = CUBE["xyz".index(label[0])]
        assert low <= value < high, label
    assert len(set(labels)) == 8
    assert all(panel["drawn"] for panel in drawn["panels"])


def test_the_left_of_the_brain_is_on_the_left_and_nothing_below_the_minimum_shows(
    drawn,
) -> None:
    for panel in drawn["panels"][:6]:  # axial and coronal
        assert panel["sides"] == ["L", "R"]
        assert panel["mean_col"] < panel["width"] / 2
        assert panel["drawn"] == 20 * 20  # the cube only, not the 0.01 V/m round it
    assert [p["sides"] for p in drawn["panels"][6:]] == [[], []]


def test_all_panels_share_one_scale(drawn) -> None:
    scales = np.array([p["px_per_mm"] for p in drawn["panels"]])
    np.testing.assert_allclose(scales, scales[0, 0], rtol=1e-3)


def test_the_header_states_the_share_and_the_colour_bar_its_range(drawn) -> None:
    # 20^3 voxels of the 40^3 that have a field.
    assert (
        "Average of 3 simulations. Strongest 12.5 % of grey matter; "
        "slices placed where that field is"
    ) in drawn["texts"]
    assert drawn["ticks"] == ["0.05", "0.125", "\u2265 0.2"]
    assert Path(drawn["path"]).name == "g_multiple_views.pdf"


def test_a_weak_fields_range_reads_apart_and_one_above_the_peak_still_draws(
    tmp_path,
) -> None:
    out = _draw(tmp_path, [0.00637, 0.0114])
    assert [float(t.strip("\u2265 ")) for t in out["ticks"]] == pytest.approx(
        [0.00637, 0.00888, 0.0114], rel=0.005
    )
    blank = _draw(tmp_path, [0.5, 0.6])
    assert not any(panel["drawn"] for panel in blank["panels"])
