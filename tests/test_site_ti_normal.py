"""The field definitions page's TI_normal figure is what ``dev/build_ti_normal_figure.py`` draws from
``tit.calc``: a stale SVG, or a change to the envelope that moves its lengths, fails here. The two
points also keep the figure's lesson: ``TI_normal`` is close to ``TI_max`` where both fields run along
the normal, and small where they run along the cortex.
"""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "dev" / "build_ti_normal_figure.py"


def _figure():
    spec = importlib.util.spec_from_file_location("build_ti_normal_figure", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_committed_svg_is_what_the_script_draws():
    figure = _figure()
    svg, _ = figure.draw()
    assert figure.OUT.read_text() == svg, "run dev/build_ti_normal_figure.py"


def test_the_two_points_keep_the_lesson():
    _, ((max_a, normal_a), (max_b, normal_b)) = _figure().draw()
    assert normal_a <= max_a and normal_b <= max_b
    assert normal_a > 0.9 * max_a
    assert normal_b < 0.2 * max_b
