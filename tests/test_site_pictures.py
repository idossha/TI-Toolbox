"""The site's picture builder takes TetraVox's RAD/NEU badge out of a 3D capture only where the badge
is alone in its corner (``dev/build_site_pictures.unbadge``); anything else there stops the build
with the file untouched, so nothing drawn is ever painted over.
"""

import importlib.util
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "dev" / "build_site_pictures.py"
WINDOW, K = 400, 3  # a capture three times its window's width, as the site's films are drawn


@pytest.fixture(scope="module")
def pictures():
    spec = importlib.util.spec_from_file_location("build_site_pictures", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def capture(pictures, folder: Path, word: str | None = "NEU", stray=None) -> Path:
    """A transparent capture with a head in the middle and the badge where TetraVox draws it: its
    halo's box 3k below the top edge and 4k from the right one."""
    im = np.zeros((300 * K, WINDOW * K, 4), np.uint8)
    im[100 * K:200 * K, 100 * K:300 * K] = (120, 120, 120, 255)
    if word:
        im[3 * K:12 * K, -23 * K:-4 * K] = pictures.badge(word, K)
    if stray:
        im[stray] = (200, 200, 200, 255)
    path = folder / "shot.png"
    Image.fromarray(im).save(path)
    return path


def pixels(path: Path) -> np.ndarray:
    return np.asarray(Image.open(path).convert("RGBA"))


@pytest.mark.parametrize("word", ["NEU", "RAD"])
def test_a_badge_alone_in_its_corner_is_cleared(pictures, tmp_path, word):
    path = capture(pictures, tmp_path, word)
    before = pixels(path)
    pictures.unbadge(path, WINDOW)
    after = pixels(path)
    assert not after[: 16 * K, -27 * K :].any()
    outside = np.ones(after.shape[:2], bool)
    outside[: 16 * K, -27 * K :] = False
    assert np.array_equal(after[outside], before[outside])


@pytest.mark.parametrize(
    "stray",
    [
        (14 * K, -2 * K),  # glass in the margin below the badge
        (6 * K, -15 * K),  # something between the letters
    ],
)
def test_anything_else_in_the_corner_stops_the_build(pictures, tmp_path, stray):
    path = capture(pictures, tmp_path, stray=stray)
    before = path.read_bytes()
    with pytest.raises(SystemExit):
        pictures.unbadge(path, WINDOW)
    assert path.read_bytes() == before


def test_a_capture_at_another_scale_stops_the_build(pictures, tmp_path):
    path = capture(pictures, tmp_path)
    before = path.read_bytes()
    with pytest.raises(SystemExit):
        pictures.unbadge(path, WINDOW * 3 // 2)  # the badge it expects is drawn at k = 2
    assert path.read_bytes() == before


def test_an_empty_corner_is_left_alone(pictures, tmp_path):
    path = capture(pictures, tmp_path, word=None)
    before = path.read_bytes()
    pictures.unbadge(path, WINDOW)
    assert path.read_bytes() == before
