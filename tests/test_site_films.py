"""The home page's story film runs backward without the search (``dev/build_site_films.backward``),
and what the page reads of it, ``docs/_data/story.json``, holds together: the frames the knots join,
the Analyzer's numbers for both thalami, and the size of the two files.
"""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "dev" / "build_site_films.py"
STORY = json.loads((ROOT / "docs" / "_data" / "story.json").read_text())


@pytest.fixture(scope="module")
def films():
    sys.path.insert(0, str(ROOT / "dev"))
    spec = importlib.util.spec_from_file_location("build_site_films", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_backward_film_leaves_out_the_search(films, monkeypatch):
    # Five stops; the search runs from frame 15 to step 3 at frame 30, and a dissolve of 4 frames
    # takes its place on the way back. Counted by hand: 50..30 is 21 frames, 3 mixed ones, then 15..0.
    monkeypatch.setattr(films, "FADE", 4)
    shows, back, knots = films.backward([0, 10, 30, 40, 50], 15)
    assert shows == [*range(50, 29, -1), (30, 15, 0.25), (30, 15, 0.5), (30, 15, 0.75), *range(15, -1, -1)]
    assert back == [39, 29, 20, 10, 0]
    assert knots == [[0, 39], [10, 29], [15, 24], [30, 20], [40, 10], [50, 0]]


def along(x, knots):
    (a, p), (b, q) = next(pair for pair in zip(knots, knots[1:]) if pair[0][0] <= x <= pair[1][0])
    return p + (q - p) * (x - a) / (b - a)


def test_the_pages_knots_name_the_same_frame_in_both_files(films):
    film = STORY["film"]
    stops, back, knots = film["stops"], film["back"], film["knots"]
    skip = next(f for f, b in knots if b == back[2] + films.FADE)
    shows, *rest = films.backward(stops, skip)
    assert rest == [back, knots]
    # Outside the search every frame of the forward file is the backward file's frame the knots give.
    for f in [*range(0, skip + 1), *range(stops[2], stops[-1] + 1)]:
        assert shows[round(along(f, knots))] == f
    # Step 1 ends the backward file, step 5 begins it.
    assert stops == sorted(stops) and stops[0] == 0 and back[0] == len(shows) - 1 and back[-1] == 0
    assert film["fps"] == films.FPS and [film["width"], film["height"]] == list(films.FILM_SIZE)


def test_the_target_numbers_are_the_analyzers():
    t = STORY["target"]
    assert t["labels"] == [10, 49] and t["field"] == "TI_max" and t["tissue"] == "grey matter"
    assert 0 < t["gm_mean"] < t["mean"] < t["max"]
    # The Analyzer's focality ratio: the region's mean over grey matter's.
    assert t["focality"] == pytest.approx(t["mean"] / t["gm_mean"], rel=1e-6)


def test_both_films_fit_the_budget(films):
    files = sorted((ROOT / "docs" / "assets" / "demo").glob("story-film*"))
    assert [f.name for f in files] == ["story-film-back.mp4", "story-film.mp4"]
    assert sum(f.stat().st_size for f in files) <= films.FILM_BYTES
