"""Volume slices reach a picture only through tit.plotting.slices, which draws them to scale.

Pins (2026-12-17): no function in ``tit/`` calls ``rot90``, ``imshow`` or ``fromarray`` unless it is
on :data:`ALLOWED`, each entry with the reason it cannot stretch a voxel grid. Before,
``slices.oriented`` drew one pixel per voxel and sub-101's 0.8 x 0.5 x 0.5 mm T1 came out squashed in
the simulation report; a new figure that slices a volume with ``np.rot90`` and hands it to
``imshow`` would bring that back. The rule reads the source (AST), so it cannot be switched off
inline; the self-tests below drive it red on planted violations and on a stale allowlist entry.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CALLS = {"rot90", "imshow", "fromarray"}

#: (file under the repository root, function) -> why it may draw pixels itself.
ALLOWED = {
    (
        "tit/plotting/slices.py",
        "oriented",
    ): "the one slicer: resamples to square mm pixels",
    (
        "tit/plotting/slices.py",
        "render",
    ): "draws panels oriented() already put to scale",
    (
        "tit/plotting/dti_qc.py",
        "orientation_sphere",
    ): "a synthetic sphere, not a volume",
    (
        "tit/plotting/dti_qc.py",
        "stick_panel",
    ): "draws direction lines over a slice oriented() already put to scale",
    ("tit/plotting/ti_metrics.py", "_draw_layout_background"): "a 2-D cap template PNG",
    (
        "tit/pre/tissue_analyzer.py",
        "_draw_figure",
    ): "draws mosaics of panels oriented() already put to scale",
    (
        "tit/plotting/nilearn/img_slices.py",
        "_draw",
    ): "lays out panels oriented() already put to scale",
    (
        "tit/plotting/tract_connectome.py",
        "plot_connectome",
    ): "a region-by-region connectome matrix, not a volume",
}


def drawing_calls(source: str, path: str) -> list[tuple[str, str, int, str]]:
    """Every ``x.rot90(...)``, ``x.imshow(...)``, ``x.fromarray(...)`` (or bare ``rot90(...)``) in
    *source*, as ``(path, enclosing function or "<module>", line, call)``."""
    found: list[tuple[str, str, int, str]] = []

    def visit(node: ast.AST, func: str) -> None:
        for child in ast.iter_child_nodes(node):
            name = func
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                name = child.name
            if isinstance(child, ast.Call):
                f = child.func
                call = (
                    f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", None)
                )
                if call in CALLS:
                    found.append((path, func, child.lineno, call))
            visit(child, name)

    visit(ast.parse(source), "<module>")
    return found


def violations(calls, allowed=ALLOWED) -> list[tuple[str, str, int, str]]:
    return [c for c in calls if (c[0], c[1]) not in allowed]


def _repo_calls() -> list[tuple[str, str, int, str]]:
    calls = []
    for f in sorted((ROOT / "tit").rglob("*.py")):
        calls += drawing_calls(
            f.read_text(encoding="utf-8"), f.relative_to(ROOT).as_posix()
        )
    return calls


def test_tit_draws_slices_only_through_the_allowlist():
    calls = _repo_calls()
    assert calls, "found no drawing calls at all: the walk is not reading tit/"
    assert violations(calls) == []


def test_every_allowlist_entry_still_draws():
    used = {(c[0], c[1]) for c in _repo_calls()}
    assert set(ALLOWED) <= used, sorted(set(ALLOWED) - used)


@pytest.mark.parametrize(
    "snippet,call",
    [
        (
            "import numpy as np\ndef panel(v):\n    return np.rot90(v[:, :, 3])\n",
            "rot90",
        ),
        ("from numpy import rot90\ndef panel(v):\n    return rot90(v[3])\n", "rot90"),
        ("def draw(ax, v):\n    ax.imshow(v[:, 4, :].T)\n", "imshow"),
        ("from PIL import Image\nIMG = Image.fromarray(x)\n", "fromarray"),
        ("class F:\n    def draw(self, plt, v):\n        plt.imshow(v[5])\n", "imshow"),
    ],
)
def test_a_planted_violation_is_caught(snippet, call):
    found = violations(drawing_calls(snippet, "tit/reporting/new_figure.py"))
    assert [c[3] for c in found] == [call]


def test_an_allowed_function_name_in_another_file_is_still_a_violation():
    src = "def render(ax, v):\n    ax.imshow(v)\n"
    assert drawing_calls(src, "tit/plotting/slices.py") == [
        ("tit/plotting/slices.py", "render", 2, "imshow")
    ]
    assert violations(drawing_calls(src, "tit/plotting/slices.py")) == []
    assert len(violations(drawing_calls(src, "tit/plotting/other.py"))) == 1
