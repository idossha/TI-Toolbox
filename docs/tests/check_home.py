#!/usr/bin/env python3
"""Check the home page's live scenes against the numbers the toolbox gives for the same data.

``docs/assets/demo/expected.json`` is written by ``dev/build_site_demo.py`` from the page's own data
with the toolbox's formula (``tests/test_site_demo.py`` holds that formula to ``tit.calc``). The
faults this prevents:

* the page computes or labels the field wrongly: at three current splits the strongest value, its
  place and its position must be the expected ones, and the colour drawn there must be the colour
  the scale gives that value, whose top is the target's own strongest value;
* the target is shown strongest somewhere else: at an even split the place named must be the target;
* the opening's welcome does not swing to both sides, does not come to rest in the middle, keeps
  going after the visitor's first input, or runs with reduced motion;
* a turn of the wheel, a flick of a trackpad or a key does not land exactly on the next bay of the
  home page or of the lessons, skips one, or leaves a bay taller than the window before its end; or
  the pipeline takes a turn more for the empty lines under a step shorter than the longest; a
  page left between two bays stays there; the bays take the keys from a slider; or the rail at the
  side shows another bay than the page's, or goes to another than the mark says;
* the story shows another picture than the step the page stands at, or two at once, or a step's
  button does nothing;
* the story's film moves while the page still does, runs the wrong way, goes blank, shows other
  pixels than its files hold (decoded here apart from the page's player), plays the search again on
  the way back from step 3, plays more than the last crossing on a jump, does not turn round where it
  is, jumps as it comes to rest or does not rest on the crisp still, keeps playing at rest, loads
  before the section comes into view or where the stills should stand (a phone, reduced motion,
  Save-Data), or does not give way to the stills where it cannot load or its decoder stops; or a
  still does not match its step's frame in both files;
* the story's film does not give way to its stills for the rest of the visit where the browser
  refuses to play it, where its decoder stops a second time or where its WebGL context is lost; gives
  way where the tab was only hidden or a seek was slow; keeps a frozen frame where a seek never ends; or leaves a video playing or another step's picture after the
  tab is left mid-crossing or the window narrows to a phone's;
* up to 1920 x 1080, where the page is drawn at the reader's own text size, a bay, the opening scene,
  the story's pictures, the search's plot, the diagram or the strip under it has another size than
  when the maintainer approved the page (``APPROVED``, read from the build of f385c70e and, for the
  search at 1440 x 800, of the commit that fitted it to the window);
* in a larger window, where the page is drawn larger, the diagram is not the one of 1920 x 1080 drawn
  larger: a line misses its boxes;
* the opening or the search, landed on, is not whole in the window under the header, or the pipeline,
  which may go on below the window, does not start there; or the search's or the pipeline's heading
  stands less than 24 px under the header (the opening's centred words have no heading of a section) (``FIT_SIZES``, from the maintainer's 1288 x 626 Safari window to 4K, with the
  heights a browser's bars leave of common screens), in Chromium and in WebKit;
* the story's title stands at another place at one step than at the others, under the header, over
  the picture or the words, or does not come and go with the picture and the words, which reach the
  next section's heading: at the sizes of TITLE_SIZES, from 1280 x 720 to 3840 x 2160 and in low windows;
* step 5's readout or text says other numbers than the Analyzer gave (``docs/_data/story.json``,
  by ``dev/build_site_films.py story``), or the readout shows at another step or while the film plays;
* the search finds another best montage or other scores than the toolbox's formula does, loads or
  starts before its button is pressed, does not start when it is, starts twice, leaves the plot empty
  while it loads, or animates with reduced motion; where its file cannot load the still pictures of
  its result come back;
* before the press the plot does not explain itself: at 1288 x 678 and 390 x 844, with the section's
  top under the header, a readable line in the plot names the button, which is in view too, and the
  result shows what goes in with no numbers;
* a picture whose colors are a field (an entry of ``docs/_data/scales.json``) stands without its
  color scale, or the scale says other numbers than the file, stands over anything but its picture's
  ground (in any frame, with 8 px round it), outside the picture's place, shows while its picture does
  not, or, in the story, shows in another step than those that show colors; the opening scene's scale
  stands over the head it draws;
* the target's choices take two rows or lose their name: WebKit sets a fieldset's legend on a line of
  its own however it is styled, so the row is measured in WebKit too where it is installed;
* a word of the diagram reaches past its box, or a label or its mark past the diagram, into a box or
  onto the text above it, at any width from a 320 px phone to a wide screen, on the home page or in
  the guide (in WebKit too, where its text runs wider);
* a click reads another place than the one under the pointer, or there is no way back;
* text or a still picture goes stale after the data or the scene changes: the numbers written in
  ``index.md`` must be the ones the page computes, and the still must match the first live frame;
* a visitor without WebGL2 or without JavaScript gets an empty hole or a dead control;
* the page keeps drawing while nobody touches it, the story's film included.

Software rendering on the project's Linux runner is about ten times slower than a laptop: every
wait is for a state of the page, never for a time, except where the point is that nothing happens.

Run against a built site::

    python docs/tests/check_home.py _site

Exit status: 0 clean, 1 faults, 2 cannot check.
"""

from __future__ import annotations

import array
import functools
import io
import json
import math
import re
import sys
import zlib
from pathlib import Path

import check_pages

DEMO = Path(__file__).parents[1] / "assets" / "demo"
SCALES = json.loads((Path(__file__).parents[1] / "_data" / "scales.json").read_text())  # by the picture builders
STORY_DATA = json.loads((Path(__file__).parents[1] / "_data" / "story.json").read_text())  # by build_site_films.py
STOPS = STORY_DATA["film"]["stops"]  # the film's frame at each step
SOFTWARE = ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"]  # the same picture on every machine
NO_WEBGL2 = """
const real = HTMLCanvasElement.prototype.getContext;
HTMLCanvasElement.prototype.getContext = function (kind, ...rest) { return kind === 'webgl2' ? null : real.call(this, kind, ...rest); };
"""
COUNT_WORKERS = """
window.workers = 0;
const RealWorker = window.Worker;
window.Worker = function (...a) { window.workers++; return new RealWorker(...a); };
"""
SAVE_DATA = "Object.defineProperty(navigator, 'connection', { value: { saveData: true } });"
SAMPLE_SPLIT = """
window.splits = [];
const sample = () => { const s = document.getElementById('split-face'); if (s) splits.push(+s.value); requestAnimationFrame(sample); };
requestAnimationFrame(sample);
"""
COUNT_DRAWS = """
window.draws = 0;
for (const gl of [WebGLRenderingContext, WebGL2RenderingContext]) for (const name of ['drawElements', 'drawArrays']) {
  const real = gl.prototype[name];
  gl.prototype[name] = function (...a) { window.draws++; return real.apply(this, a); };
}
for (const name of ['putImageData', 'fillRect', 'drawImage']) {
  const real = CanvasRenderingContext2D.prototype[name];
  CanvasRenderingContext2D.prototype[name] = function (...a) { window.draws++; return real.apply(this, a); };
}
"""

# The story's film, open to the check: its canvas keeps what it drew (the same picture, kept after it is
# shown, to be read), and the videos that play are counted; `asked` holds when each was asked to, where it
# stood in its file (s), and the film's frame then drawn. `sent` is when each video was sent to another
# place in its file, and `setOff` when one was first sent or asked to play: before that first frame comes, a
# slow machine may take longer than the page to land.
FILM_OPEN = """
const real = HTMLCanvasElement.prototype.getContext;
HTMLCanvasElement.prototype.getContext = function (kind, options) {
  return real.call(this, kind, kind === 'webgl' ? { ...options, preserveDrawingBuffer: true } : options);
};
window.videos = new Set();
window.plays = 0;
window.asked = [];
window.sent = [];
const time = Object.getOwnPropertyDescriptor(HTMLMediaElement.prototype, 'currentTime');
Object.defineProperty(HTMLMediaElement.prototype, 'currentTime', { ...time, set(v) { sent.push(performance.now()); window.setOff ??= performance.now(); time.set.call(this, v); } });
const play = HTMLMediaElement.prototype.play;
HTMLMediaElement.prototype.play = function () {
  window.setOff ??= performance.now();
  asked.push({ at: performance.now(), stands: this.currentTime, drawn: Number(document.querySelector('.story__film')?.dataset.frame) });
  videos.add(this); plays++; return play.call(this); };
"""
# A decoder that stops: once `stallAt` is set, after that many more frames the video stands still and
# calls back no more.
STALLS = """
const real = HTMLVideoElement.prototype.requestVideoFrameCallback;
window.stallAt = Infinity;
HTMLVideoElement.prototype.requestVideoFrameCallback = function (f) { return --window.stallAt < 0 ? (this.pause(), 0) : real.call(this, f); };
"""
# A browser that refuses to play (Safari in Low Power Mode, an autoplay rule); each video asked to play
# is kept, with what it was asked as, and `stills` is when the story gave up its film.
REFUSES = """
window.asked = [];
HTMLMediaElement.prototype.play = function () {
  asked.push({ at: performance.now(), muted: this.muted, inline: this.playsInline, remote: this.disableRemotePlayback, preload: this.preload });
  return Promise.reject(new DOMException('The request is not allowed', 'NotAllowedError'));
};
addEventListener('DOMContentLoaded', () => { const story = document.getElementById('story');
  new MutationObserver(() => { if (story.classList.contains('has-film')) window.stills = undefined; else window.stills ??= performance.now(); })
    .observe(story, { attributes: true, attributeFilter: ['class'] }); });
"""
# A seek that never ends while `seekHangs` is set: the video takes no more `seeked` listeners.
SEEKS = """
window.seekHangs = false;
const listen = HTMLMediaElement.prototype.addEventListener;
HTMLMediaElement.prototype.addEventListener = function (type, ...rest) { return type === 'seeked' && seekHangs ? undefined : listen.call(this, type, ...rest); };
"""
# A tab the visitor leaves (`leave()`) and comes back to (`back()`): hidden meanwhile, and its videos
# call back no frames until it shows again, as a browser's that draws nothing in a hidden tab.
AWAY = """
window.away = false;
const held = [], frames = HTMLVideoElement.prototype.requestVideoFrameCallback;
Object.defineProperty(Document.prototype, 'hidden', { get: () => away, configurable: true });
Object.defineProperty(Document.prototype, 'visibilityState', { get: () => (away ? 'hidden' : 'visible'), configurable: true });
HTMLVideoElement.prototype.requestVideoFrameCallback = function (f) { if (!away) return frames.call(this, f); held.push([this, f]); return 0; };
window.leave = () => { away = true; document.dispatchEvent(new Event('visibilitychange')); };
window.back = () => { away = false; document.dispatchEvent(new Event('visibilitychange')); held.splice(0).forEach(([v, f]) => frames.call(v, f)); };
"""
# The story's films decoded here, apart from the page's player: frame n of file 0 (forward) or 1
# (backward), as the browser's own video draws it on a 2D canvas, scaled to w x h; the colour above,
# the alpha below as grey; returned premultiplied, colour no more than alpha, as RGBA bytes.
DECODER = """() => {
  const root = document.getElementById('story');
  const film = JSON.parse(root.dataset.film);
  const files = [root.dataset.ahead, root.dataset.back].map(async (url) => {
    const video = Object.assign(document.createElement('video'), { muted: true, preload: 'auto' });
    video.src = URL.createObjectURL(await (await fetch(url)).blob());
    await new Promise((done) => video.addEventListener('loadeddata', done, { once: true }));
    return video;
  });
  let queue = Promise.resolve();
  window.storyFrame = (file, n, w, h) => (queue = queue.then(async () => {
    const video = await files[file];
    video.currentTime = (n + 0.5) / film.fps;
    await new Promise((done) => video.addEventListener('seeked', done, { once: true }));
    const pen = new OffscreenCanvas(w, 2 * h).getContext('2d', { willReadFrequently: true });
    pen.drawImage(video, 0, 0, w, 2 * h);
    const both = pen.getImageData(0, 0, w, 2 * h).data, out = new Uint8ClampedArray(4 * w * h);
    for (let p = 0; p < out.length; p += 4) {
      const a = both[out.length + p + 1];
      for (let c = 0; c < 3; c++) out[p + c] = Math.min(both[p + c], a);
      out[p + 3] = a;
    }
    return out;
  }));
  window.storyFilm = film;
  return film;
}"""


def header(name: str) -> dict:
    """The JSON header of a demo file, with the cut's labels as `labels` when it has them."""
    raw = zlib.decompress((DEMO / name).read_bytes(), -15)
    size = int.from_bytes(raw[:4], "little")
    head = json.loads(raw[4 : 4 + size])
    if "labels" in head["arrays"]:
        at = 4 + size + head["arrays"]["labels"]["at"]
        rows, columns = head["arrays"]["labels"]["shape"]
        head["labels"] = array.array("H", raw[at : at + 2 * rows * columns])
    return head


class Home:
    def __init__(self, browser, server, faults: list[str], **context):
        self.faults = faults
        self.context = browser.new_context(
            viewport={"width": context.pop("width", 1440), "height": context.pop("height", 900)},
            reduced_motion=context.pop("reduced_motion", "reduce"),
            **{k: v for k, v in context.items() if k not in ("script", "abort", "local_only")},
        )
        self.page = self.context.new_page()
        for script in [context["script"]] if isinstance(context.get("script"), str) else context.get("script", []):
            self.page.add_init_script(script)
        if "abort" in context:  # a file that cannot load; ERR_ABORTED is not a fault of the page
            self.page.route(context["abort"], lambda route: route.abort("aborted"))
        if context.get("local_only"):  # an engine without Chromium's host rules (main) asks no other host
            # (WebKit routes the page's own blob: addresses too: the story's film, the pipeline's films)
            self.context.route(re.compile(r"^(?!(blob:)?http://127\.0\.0\.1[:/])"), lambda route: route.abort())
        self.asked: list[str] = []
        self.page.on("request", lambda r: self.asked.append(r.url))
        check_pages.watch(self.page, faults)
        self.page.goto(server.url, wait_until="load")

    def text(self, selector: str) -> str:
        return " ".join((self.page.text_content(selector) or "").split())

    def expect(self, what: str, got, wanted) -> None:
        if got != wanted:
            self.faults.append(f"{what}: the page says {got!r}, expected {wanted!r}")

    def loaded(self, name: str) -> int:
        """How many times the page has asked for a file of that name."""
        return sum(name in url.split("?")[0] for url in self.asked)

    def picture(self, selector: str):
        from PIL import Image

        return Image.open(io.BytesIO(self.page.locator(selector).first.screenshot())).convert("RGB")


def settle(page) -> None:
    """Wait until what was asked for is drawn: a scene draws in the next frame, however long that takes."""
    page.evaluate("new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))")


TARGETS = ("thalamus",)


def place_of(places: dict, label: int) -> str:
    """What the page calls a label, as home/opening.js writes it."""
    name = places.get(str(label))
    return ("the " + name if name.startswith(("left ", "right ")) else name) if name else "the brain"


def apart(head: dict, at: list[float]) -> float:
    """mm from a point of the head to the nearest point of the cut's grid that the atlas gives the
    target's name, worked out from the packed labels."""
    called = head["name"].lower()
    mine = {int(k) for k, v in head["places"].items() if v in (called, "left " + called, "right " + called)}
    d = [a - o for a, o in zip(at, head["origin"])]
    u, v = (sum(a * b for a, b in zip(axis, d)) for axis in head["axes"][:2])
    f = head["field"]
    columns = head["arrays"]["labels"]["shape"][1]
    r, c = round((f["y"] - v) / f["step"]), round((u - f["x"]) / f["step"])
    return min(
        math.hypot(i // columns - r, i % columns - c) * f["step"] for i, label in enumerate(head["labels"]) if label in mine
    )


def where(head: dict, label: int, at: list[float]) -> str:
    """What the page says of a point: in the target, beside it (within 3 mm), or the atlas's name."""
    far = apart(head, at)
    return f"beside the {head['name'].lower()}" if 0 < far <= 3 else "in " + place_of(head["places"], label)


def slide(page, slider: str, value: float) -> None:
    page.locator(slider).evaluate(
        "(e, v) => { e.value = v; e.dispatchEvent(new Event('input', { bubbles: true })); }", str(value)
    )


def check_opening(home: Home, expected: dict, opening: dict) -> None:
    page = home.page
    written = home.text("[data-value]"), home.text("[data-place]"), home.text("[data-top]")
    page.wait_for_selector("#opening.is-live")
    home.expect("the strongest value written in opening.html", written[0], home.text("[data-value]"))
    home.expect("its place written in opening.html", written[1], home.text("[data-place]"))
    home.expect("the scale's top written in opening.html", written[2], home.text("[data-top]"))
    page.add_style_tag(content=".scene__mark { visibility: hidden }")
    for case in expected["opening"]:
        target, split = case["target"], case["split"]
        head = opening[target]
        name = f"{target}, split {split}"
        slide(page, "#split-face", -split)
        settle(page)
        place = where(head, case["label"], case["at"])
        home.expect(f"{name}: strongest", home.text("[data-value]"), f"{case['strongest']:.2f} V/m")
        home.expect(f"{name}: place", home.text("[data-place]"), place)
        home.expect(f"{name}: the scale's top", home.text("[data-top]"), f"{head['top']:.2f}")
        if split == 0:
            home.expect(f"{target}: the scale's top is the strongest value", head["top"], round(case["strongest"], 2))
            far = apart(head, case["at"])
            if head["near"] == 0 and not (far == 0 and place.startswith("in ") and head["name"].lower() in place):
                home.faults.append(f"{target}: at an even split the strongest point is {place}, {far:.1f} mm from the target")
            if head["near"] and not (0 < far <= head["near"] and place == f"beside the {head['name'].lower()}"):
                home.faults.append(f"{target}: at an even split the strongest point is {far:.1f} mm from the target and reads {place!r}")
        for pair, current in (("blue", 1 + split), ("yellow", 1 - split)):
            home.expect(f"{name}: {pair} pair", home.text(f"#opening [data-names={pair}]"), "–".join(head["pairs"][pair]))
            home.expect(f"{name}: {pair} current", home.text(f"#opening [data-current={pair}]"), f"{current:.1f} mA")
        over = case["strongest"] > head["top"] + 0.005  # more than the scale's last number
        home.expect(f"{name}: the scale says ≥", page.locator("[data-above]").is_visible(), over)

        # The colour drawn at that point is the colour the scale has for that value.
        at = page.evaluate(
            """() => { const m = document.querySelector('.scene__mark').getBoundingClientRect(),
                 s = document.querySelector('#opening .scene').getBoundingClientRect();
                 return [m.x + m.width / 2 - s.x, m.y + m.height / 2 - s.y]; }"""
        )
        wanted = page.evaluate(
            """async ([url, v, top]) => { const f = await import(url);
                 const i = Math.round(255 * Math.min(1, Math.max(0, (v - f.LOW) / (top - f.LOW))));
                 return [...f.INFERNO.slice(i * 3, i * 3 + 3)]; }""",
            [re.sub(r"home\.js.*", "field.js", page.get_attribute("script[src*='home/home.js']", "src")), case["strongest"], head["top"]],
        )
        scene = home.picture("#opening .scene")
        around = [scene.getpixel((round(at[0]) + i, round(at[1]) + j)) for i in (-1, 0, 1) for j in (-1, 0, 1)]
        nearest = min(max(abs(a - b) for a, b in zip(p, wanted)) for p in around)
        if nearest > 40:  # the cover is 92 % over the scan, and a pixel spans about a third of a mm
            home.faults.append(f"{name}: the strongest point is drawn {around[4]}, the scale says {wanted}")


def check_welcome(home: Home, interrupt: str = "") -> None:
    """The opening swings once to both sides and rests in the middle. A scroll elsewhere brings it
    back to the middle; the slider stops it where the visitor puts it."""
    page = home.page
    if interrupt == "reduced motion":
        page.wait_for_selector("html[data-opening=rest]", timeout=60_000)
        settle(page)
        if set(page.evaluate("window.splits")) - {0}:
            home.faults.append("the opening's welcome runs with reduced motion")
        return
    if interrupt:
        page.wait_for_function("window.splits.some((v) => Math.abs(v) >= 0.2)", timeout=60_000)
        if interrupt == "a scroll":
            page.mouse.move(5, 300)  # beside the head
            page.mouse.wheel(0, 120)
            want = 0.0
        else:
            page.locator("#split-face").evaluate("e => { e.value = 0.4; e.dispatchEvent(new Event('input', { bubbles: true })); }")
            want = 0.4
        page.wait_for_selector("html[data-opening=rest]", timeout=30_000)
        settle(page)
        at = page.evaluate("window.splits.length")
        page.wait_for_timeout(300)  # the point is that nothing moves
        after = page.evaluate(f"window.splits.slice({at})")
        stands = float(page.locator("#split-face").input_value())
        if stands != want or len(set(after)) > 1:
            home.faults.append(f"after {interrupt} during the welcome the slider stands at {stands}, then move through {sorted(set(after))}; expected {want}")
        return
    page.wait_for_selector("html[data-opening=rest]", timeout=120_000)
    settle(page)
    seen = page.evaluate("window.splits")
    # 0.6 of the slider's 0.8: a slow runner draws few frames, but none skips more than a 20th of the way.
    if not seen or min(seen) > -0.6 or max(seen) < 0.6:
        home.faults.append(f"the opening's welcome does not reach both sides: {min(seen, default=None)} to {max(seen, default=None)}")
    first = next((i for i, v in enumerate(seen) if abs(v) >= 0.6), 0)
    if not any(abs(v) >= 0.6 and v * seen[first] < 0 for v in seen[first:]):
        home.faults.append("the opening's welcome does not cross from one side to the other")
    home.expect("the slider after the welcome", seen[-1] if seen else None, 0)
    home.expect("the currents after the welcome", (home.text("#opening [data-current=blue]"), home.text("#opening [data-current=yellow]")), ("1.0 mA", "1.0 mA"))
    if seen and seen[0] != 0:
        home.faults.append(f"the welcome starts at {seen[0]}, not in the middle where the still picture is")


def check_point(home: Home) -> None:
    """A click reads the place under it and the mark goes there; arrow keys turn the head."""
    page = home.page
    page.wait_for_selector("#opening.is-live")
    strongest = home.text("[data-value]"), home.text("[data-place]")
    scene = page.locator("#opening canvas").bounding_box()
    mark = lambda: page.locator(".scene__mark").bounding_box()  # noqa: E731
    middle = lambda box: (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)  # noqa: E731
    sides = {s: middle(page.locator(".scene__side", has_text=s).bounding_box()) for s in "LR"}
    for side, word in (("L", "left"), ("R", "right")):  # the thalamus, the first target
        # From the strongest point, near the midline, part of the way to the side's letter: in the
        # brain on both sides, not in a ventricle or a fold, where there is nothing to read.
        page.get_by_role("button", name="Return to the peak").click() if page.locator("[data-strongest]").is_visible() else None
        settle(page)
        x, y = middle(mark())
        x, y = x + (sides[side][0] - x) * 0.3, y + (sides[side][1] - y) * 0.3
        page.mouse.click(x, y)
        settle(page)
        place = home.text("[data-place]")
        if word not in place:
            home.faults.append(f"a click toward the {side} reads {place!r}")
        at = middle(mark())
        if max(abs(at[0] - x), abs(at[1] - y)) > 3:
            home.faults.append(f"a click at ({x:.0f}, {y:.0f}) puts the mark at ({at[0]:.0f}, {at[1]:.0f})")
    page.get_by_role("button", name="Return to the peak").click()
    settle(page)
    home.expect("back to the strongest point", (home.text("[data-value]"), home.text("[data-place]")), strongest)
    before = middle(mark())
    page.locator("#opening canvas").focus()
    for _ in range(3):
        page.keyboard.press("ArrowRight")
    settle(page)
    after = middle(page.locator(".scene__side", has_text="L").bounding_box())
    if abs(after[0] - sides["L"][0]) + abs(after[1] - sides["L"][1]) < 10:
        home.faults.append("the arrow keys do not turn the head")
    if not (scene["x"] < before[0] < scene["x"] + scene["width"] and scene["y"] < before[1] < scene["y"] + scene["height"]):
        home.faults.append("the mark is outside the scene")


def scores(home: Home, name: str, pairs: list, want: dict) -> None:
    """The result beside the plot: a montage, and its strength and focality."""
    home.expect(f"{name}: the montage", home.text("[data-says=pairs]"), " with ".join("–".join(p) for p in pairs))
    home.expect(f"{name}: strength", home.text("[data-says=strength]"), f"{want['strength']:.2f}")
    home.expect(f"{name}: focality", home.text("[data-says=focality]"), f"{want['focality']:.2f}")


SEARCH_WATCH = """() => { const root = document.getElementById('search'), s = root.querySelector('[data-status]'),
    empty = root.querySelector('.plot__empty'), cloud = root.querySelector('.plot__still'),
    stills = [cloud, root.querySelector('.slice__still--input')], slice = root.querySelector('.slice canvas');
  window.said = []; window.saidAt = []; window.blank = []; window.loading = []; window.early = 0; window.framesAt = [];
  const frame = (t) => { framesAt.push(t); requestAnimationFrame(frame); };
  requestAnimationFrame(frame);
  const look = () => {
    if (root.classList.contains('has-dots') && !root.dataset.done && matchMedia('(prefers-reduced-motion: reduce)').matches) early++;
    // The plot shows the still cloud, the dots, or a sentence saying what is coming.
    if (!(cloud.offsetHeight || root.classList.contains('has-dots') || (empty.offsetHeight && empty.textContent.trim()))) blank.push(s.textContent);
    // The result shows a still slice, or the scan in the middle of its canvas.
    if (slice.offsetHeight && !slice.getContext('2d').getImageData(slice.width / 2, slice.height / 2, 1, 1).data[3]) blank.push('the slice: ' + s.textContent);
  };
  new MutationObserver(() => {
    said.push(s.textContent);
    saidAt.push(performance.now());
    // While the data loads, the faint cloud and the slice of what goes in stay.
    if (s.textContent.startsWith('Loading')) loading.push(stills.every((e) => e.offsetHeight > 0));
  }).observe(s, { childList: true });
  new MutationObserver(look).observe(root, { attributes: true, subtree: true, childList: true, characterData: true }); }"""
# What the section shows before the first press.
WAITING = """() => { const root = document.getElementById('search'), seen = (s) => { const e = root.querySelector(s);
    return !!e && e.offsetHeight > 0 && getComputedStyle(e).visibility !== 'hidden'; };
  return { cloud: seen('.plot__still'), faint: +getComputedStyle(root.querySelector('.plot__still')).opacity,
    line: seen('.plot__empty') ? root.querySelector('.plot__empty').textContent.trim() : '',
    button: root.querySelector('[data-run]').textContent.trim(),
    input: seen('.slice__still--input'), result: seen('.slice__still:not(.slice__still--input)'),
    numbers: seen('dl') || seen('.search__result .scale'), ring: seen('.search__ring') }; }"""


def waiting(home: Home, when: str) -> None:
    """Before the press the plot shows a faint cloud under a line that names the button, and the result
    shows what goes in (the target and the 32 positions) with no numbers."""
    now = home.page.evaluate(WAITING)
    if not now["cloud"] or not 0 < now["faint"] <= 0.5:
        home.faults.append(f"{when}: the plot does not show a faint cloud (shown: {now['cloud']}, opacity {now['faint']})")
    if not now["button"] or now["button"] not in now["line"]:
        home.faults.append(f"{when}: the plot says {now['line']!r}, which does not name the button {now['button']!r}")
    if not now["input"] or now["result"] or now["numbers"] or now["ring"]:
        home.faults.append(f"{when}: the result does not show only what goes in: {now}")
    home.expect(f"{when}, the result", home.text("[data-says=pairs]"), "32 positions, one target")


def ready(home: Home, when: str) -> bool:
    """Whether the search gets ready for its button (search.js marks it), a fault if not."""
    home.page.wait_for_function("document.readyState === 'complete'")
    try:  # its scripts set it up once the page has loaded; software rendering takes a while
        home.page.wait_for_selector("#search.is-ready", timeout=30_000)
        return True
    except Exception:
        home.faults.append(f"{when} the search never gets ready for its button")
        return False


def check_search(home: Home, expected: dict, search: dict) -> None:
    """Nothing loads or starts before the press, however long the plot is in view; the press starts the
    search, the button runs it again, and choosing a target runs that one."""
    page = home.page
    if not ready(home, "at first"):
        return
    page.evaluate(SEARCH_WATCH)
    page.locator("#search .plot__area").evaluate("e => e.scrollIntoView({ block: 'center', behavior: 'instant' })")
    settle(page)
    page.wait_for_timeout(1500)  # the point is that nothing starts
    if home.loaded("search.bin") or page.evaluate("window.workers"):
        home.faults.append("the search loads or starts before the button is pressed")
    waiting(home, "before the press")
    for target in sorted(search["targets"], key=lambda t: t != "thalamus"):  # the one chosen at first
        want = expected["targets"][target]
        page.evaluate("window.said = []; window.saidAt = []")
        if target == "thalamus":
            page.locator("[data-run]").click()
        else:  # choosing a target is asking for its search
            page.locator(f"#search input[value={target}]").evaluate("e => e.click()")
        try:  # 1.6 MB to load and 107,880 montages to score in software rendering
            page.wait_for_selector(f"#search[data-done={target}]", timeout=90_000)
        except Exception:
            home.faults.append(f"{target}: the search does not run when {'its button is pressed' if target == 'thalamus' else 'it is chosen'}")
            return
        said, at, frames = page.evaluate("[said, saidAt, framesAt]")
        counts = [int(t.split()[0].replace(",", "")) for t in said if t.endswith(" montages")]
        # The dots arrive over 1.8 s however fast they are scored, so the count takes that long to reach
        # the end on any machine. It can change only when the page draws: in at least half the frames
        # drawn meanwhile, up to five. A starved machine that draws one frame in 2.4 s shows one count;
        # a cloud that comes whole shows none.
        grew = [t for t, text in zip(at, said) if text.endswith(" montages") or text.startswith("Select a point")]
        drawn = sum(grew[0] < t <= grew[-1] for t in frames)
        if len(set(counts)) < min(5, (drawn + 1) // 2) or not counts or counts != sorted(counts) or grew[-1] - grew[0] < 1500:
            home.faults.append(f"{target}: the count does not grow in view over 1.5 s, or starts again: {counts} in {grew[-1] - grew[0]:.0f} ms, {drawn} frames")
        if not home.text("[data-status]").startswith("Select a point"):
            home.faults.append(f"{target}: the status says {home.text('[data-status]')!r}")
        scores(home, f"{target}, best", want["best"], want)
        if target == "thalamus":
            loading, blank = page.evaluate("[loading, blank]")
            if not loading or not all(loading):
                home.faults.append(f"the faint cloud and what goes in do not stand while the search loads: {loading}")
            if blank:
                home.faults.append(f"the plot stands empty while the status says {blank[:3]}")
            home.expect("the searches after the press", page.evaluate("window.workers"), 1)
            home.expect("loads of the search's file", home.loaded("search.bin"), 1)
            home.expect("the button after the search", home.text("[data-run]"), "Replay")
            page.evaluate("window.said = []")
            page.locator("[data-run]").click()
            page.wait_for_selector("#search:not([data-done])")
            page.wait_for_selector("#search[data-done=thalamus]", timeout=90_000)
            home.expect("the searches after the button", page.evaluate("window.workers"), 2)


# Where the line that names the button stands, and the button, with the section at the top of the window.
CLEAR = """() => { const root = document.getElementById('search'), line = root.querySelector('.plot__empty');
  const box = (r) => ({ top: r.top, bottom: r.bottom, left: r.left, right: r.right });
  const text = document.createRange();
  text.selectNodeContents(line);
  let paper = line, color;
  while (paper && /rgba\\(0, 0, 0, 0\\)|transparent/.test(color = getComputedStyle(paper).backgroundColor)) paper = paper.parentElement;
  return { header: document.querySelector('.site-header').getBoundingClientRect().bottom, height: innerHeight,
    button: box(root.querySelector('[data-run]').getBoundingClientRect()), plot: box(root.querySelector('.plot__area').getBoundingClientRect()),
    line: box(text.getBoundingClientRect()), shown: line.offsetHeight > 0 && getComputedStyle(line).visibility !== 'hidden',
    words: line.textContent.trim(), name: root.querySelector('[data-run]').textContent.trim(),
    size: parseFloat(getComputedStyle(line).fontSize), ink: getComputedStyle(line).color, paper: color || 'rgb(255, 255, 255)' }; }"""


def contrast(ink: str, paper: str) -> float:
    """WCAG contrast of two computed colours, `ink` blended over an opaque `paper`."""
    def rgba(css: str) -> list[float]:
        v = [float(x) for x in re.findall(r"[\d.]+", css)]
        return v[:3] + [v[3] if len(v) > 3 else 1.0]

    (*fg, a), (*bg, _) = rgba(ink), rgba(paper)
    mixed = [a * f + (1 - a) * b for f, b in zip(fg, bg)]

    def luminance(rgb: list[float]) -> float:
        lin = [c / 255 / 12.92 if c / 255 <= 0.04045 else ((c / 255 + 0.055) / 1.055) ** 2.4 for c in rgb]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]

    hi, lo = sorted((luminance(mixed), luminance(bg)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def check_search_clear(home: Home) -> None:
    """Before the press, with the section's top just under the header (where a link lands and its
    heading is read), the line that names the button stands in the plot, readable, and the button is in
    view: the plot explains itself before anything has run."""
    page = home.page
    if not ready(home, "before the press"):
        return
    page.evaluate("document.getElementById('search').scrollIntoView({ block: 'start', behavior: 'instant' })")
    settle(page)
    got = page.evaluate(CLEAR)
    size = f"{page.viewport_size['width']}x{page.viewport_size['height']}"
    button, line, plot = got["button"], got["line"], got["plot"]
    if button["top"] < got["header"] - 1 or button["bottom"] > got["height"] + 1:
        home.faults.append(f"at {size} the button stands at {button['top']:.0f} to {button['bottom']:.0f} px, out of the window below the header ({got['header']:.0f} px)")
    if not got["shown"] or not got["name"] or got["name"] not in got["words"]:
        home.faults.append(f"at {size} the plot does not name the button {got['name']!r}: it says {got['words']!r} (shown: {got['shown']})")
        return
    inside = plot["left"] <= line["left"] and line["right"] <= plot["right"] and plot["top"] <= line["top"] and line["bottom"] <= plot["bottom"]
    seen = got["header"] <= line["top"] and line["bottom"] <= got["height"]
    if not inside or not seen:
        home.faults.append(f"at {size} the line that names the button stands at {line}, not inside the plot {plot} and the window")
    ratio = contrast(got["ink"], got["paper"])
    if got["size"] < 14 or ratio < 4.5:
        home.faults.append(f"at {size} the line that names the button is hard to read: {got['size']:.0f} px, contrast {ratio:.1f} ({got['ink']} on {got['paper']})")


def check_search_waits(home: Home, how: str, expected: dict) -> None:
    """With Save-Data, as without it, nothing loads before the press; with reduced motion the cloud
    comes whole; where the file cannot load the still pictures of the result come back with a sentence."""
    page = home.page
    if not ready(home, f"with {how}" if how != "no file" else "where its file cannot load"):
        return
    page.evaluate(SEARCH_WATCH)
    page.locator("#search .plot__area").evaluate("e => e.scrollIntoView({ block: 'center', behavior: 'instant' })")
    if how == "Save-Data":
        settle(page)
        page.wait_for_timeout(1500)  # the point is that nothing starts
        if home.loaded("search.bin") or page.evaluate("window.workers"):
            home.faults.append("with Save-Data the search loads or starts before the button is pressed")
        waiting(home, "with Save-Data, before the press")
        page.locator("[data-run]").click()
        page.wait_for_selector("#search[data-done=thalamus]", timeout=90_000)
        if page.evaluate("blank"):
            home.faults.append("with Save-Data the plot stands empty")
    elif how == "reduced motion":
        page.locator("[data-run]").click()
        page.wait_for_selector("#search[data-done=thalamus]", timeout=90_000)
        if page.evaluate("early"):
            home.faults.append("with reduced motion the cloud grows instead of standing there whole")
    else:  # the file cannot load
        page.locator("[data-run]").click()
        page.wait_for_function("document.querySelector('[data-status]').textContent.includes('could not load')", timeout=30_000)
        if not page.locator(".plot__still").is_visible() or not page.locator(".slice__still:not(.slice__still--input)").is_visible():
            home.faults.append("where the search cannot load the still pictures of its result do not come back")
        want = expected["targets"]["thalamus"]
        scores(home, "where the search cannot load", want["best"], want)


def check_still(home: Home, still) -> None:
    """The still picture and the first live frame are the same picture."""
    from PIL import ImageChops

    home.page.wait_for_selector("#opening.is-live")
    home.page.wait_for_timeout(600)
    live = home.picture("#opening .scene")
    if live.size != still.size:
        home.faults.append(f"the live scene is {live.size}, the still {still.size}")
        return
    apart = ImageChops.difference(live, still).convert("L").point(lambda v: 255 if v > 48 else 0)
    share = apart.histogram()[255] / (live.width * live.height)
    if share > 0.03:
        home.faults.append(f"{share:.1%} of the opening differs from its still: run dev/build_site_stills.py")


STORY = """() => ({
  opacity: [...document.querySelectorAll('.story__pictures img')].map((i) => Math.round(getComputedStyle(i).opacity * 100) / 100),
  hidden: [...document.querySelectorAll('.story__pictures img')].map((i) => i.getAttribute('aria-hidden') === 'true'),
  loaded: [...document.querySelectorAll('.story__pictures img')].map((i) => i.complete && i.naturalWidth > 0),
  pressed: [...document.querySelectorAll('.story__steps button')].map((b) => b.getAttribute('aria-pressed') === 'true'),
  texts: [...document.querySelectorAll('.story__steps p')].filter((p) => p.offsetHeight).length,
  pinned: (() => { const r = document.querySelector('.story__pictures').getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight; })(),
  film: (() => { const c = document.querySelector('.story__film'); return c && c.offsetHeight ? Number(getComputedStyle(c).opacity) : 0; })(),
  frame: Number(document.querySelector('.story__film')?.dataset.frame ?? NaN),
  scale: !!document.querySelector('.story__pictures > .scale')?.offsetHeight,
  readout: (() => { const r = document.querySelector('.story__readout'); return !!r?.offsetHeight && getComputedStyle(r).opacity === '1'; })(),
})"""
# The film as it plays: the mean difference, of 255, between its canvas and the frame of the file that
# it names, decoded apart (DECODER) and scaled to the canvas, in premultiplied colour (what the canvas
# holds), over every 7th pixel, and the share of those pixels it draws on. The video may move on by a frame
# or two between the browser's word of a frame and its copy, so where they differ the next two are tried.
# Null while no film shows, or while it mixes two pictures (where it sets off, turns round or comes to rest).
FILM_PIXELS = """async () => {
  const film = document.querySelector('.story__film');
  if (getComputedStyle(film).opacity !== '1' || film.dataset.mix !== 'film') return null;
  const [file, n] = [Number(film.dataset.file), Number(film.dataset.n)];
  const pen = new OffscreenCanvas(film.width, film.height).getContext('2d');
  pen.drawImage(film, 0, 0);
  const f = pen.getImageData(0, 0, film.width, film.height).data;
  const against = async (m) => {
    const ref = await storyFrame(file, m, film.width, film.height);
    let [sum, count, drawn] = [0, 0, 0];
    for (let p = 0; p < f.length; p += 28) {
      for (let c = 0; c < 4; c++) sum += Math.abs((c === 3 ? f[p + 3] : (f[p + c] * f[p + 3]) / 255) - ref[p + c]);
      count += 4;
      drawn += f[p + 3] > 0;
    }
    return { apart: sum / count, drawn: (4 * drawn) / count, file, n };
  };
  let best = await against(n);
  for (const m of [n + 1, n + 2]) if (best.apart > 3) { const next = await against(m); if (next.apart < best.apart) best = next; }
  return best;
}"""
# What the canvas holds against the still of step i, both at the canvas's size: the mean difference, of
# 255, in premultiplied colour over every 7th pixel. At rest the canvas has turned into the still.
REST_PIXELS = """async (i) => {
  const film = document.querySelector('.story__film'), img = document.querySelectorAll('.story__pictures img')[i];
  const read = (picture) => { const pen = new OffscreenCanvas(film.width, film.height).getContext('2d');
    pen.drawImage(picture, 0, 0, film.width, film.height); return pen.getImageData(0, 0, film.width, film.height).data; };
  const [f, g] = [read(film), read(img)];
  let sum = 0;
  for (let p = 0; p < f.length; p += 28) for (let c = 0; c < 4; c++) sum += Math.abs(c === 3 ? f[p + 3] - g[p + 3] : (f[p + c] * f[p + 3] - g[p + c] * g[p + 3]) / 255);
  return sum / (f.length / 7);
}"""
# Every frame of the screen until the page stands at a step with its still shown: where the page is,
# the film's frame, whether a picture shows (a still that has loaded, or the film drawn on), and
# whether the readout shows while the film does, and when.
WATCH = """async ([i, ms]) => {
  const film = document.querySelector('.story__film'), readout = document.querySelector('.story__readout');
  const stills = [...document.querySelectorAll('.story__pictures img')];
  const shows = (e) => getComputedStyle(e).opacity === '1';
  const seen = [];
  const end = performance.now() + ms;
  while (performance.now() < end) {
    await new Promise(requestAnimationFrame);
    const rest = stills.findIndex((e) => shows(e) && e.complete && e.naturalWidth);
    seen.push([Math.round(scrollY), Number(film.dataset.frame), rest >= 0 || shows(film), shows(film) && !!readout.offsetHeight && getComputedStyle(readout).opacity !== '0', performance.now()]);
    if (rest === i && !shows(film) && document.documentElement.dataset.at === String(i + 1)) break;
  }
  return seen;
}"""
# In every frame of the screen, from now on: the film's frame, that frame's number in its file, the file, and when.
RECORD = """() => { window.played = []; const film = document.querySelector('.story__film');
  const look = () => { played.push([Number(film.dataset.frame), Number(film.dataset.n), film.dataset.file, performance.now()]); requestAnimationFrame(look); }; requestAnimationFrame(look); }"""
# The bays: for each the first and the last scroll position, and where the page is. The pipeline ends with
# the pictures, code and sentences it shows, not with the height it keeps for its longest step.
BAYS = """() => { const top = document.querySelector('.site-header').offsetHeight, most = document.documentElement.scrollHeight - innerHeight;
  const starts = [...document.querySelectorAll('[data-bay]')].map((e) => Math.min(Math.round(e.getBoundingClientRect().top + scrollY - top), most));
  const shown = [...document.querySelectorAll('.run .pipeline, .run__step :is(p, .run__shot, .run__box)')].filter((e) => getComputedStyle(e).visibility === 'visible');
  const seen = Math.round(Math.max(...shown.map((e) => e.getBoundingClientRect().bottom)) + scrollY - innerHeight);
  const ends = [...document.querySelectorAll('[data-bay]')].map((e, i) => (e.matches('.run') ? seen : i + 1 < starts.length ? starts[i + 1] - innerHeight + top : most));
  return { y: scrollY, room: innerHeight - top, bays: starts.map((s, i) => [s, Math.max(s, ends[i])]) }; }"""
STANDS = """() => new Promise((done) => { let [last, since, frames] = [scrollY, performance.now(), 0];
  const look = (now) => { frames++; if (scrollY !== last) [last, since, frames] = [scrollY, now, 0]; now - since > 600 && frames > 12 ? done(scrollY) : requestAnimationFrame(look); };
  requestAnimationFrame(look); })"""
TURN = "(sizes) => { for (const deltaY of sizes) document.querySelector('main').dispatchEvent(new WheelEvent('wheel', { deltaY, bubbles: true, cancelable: true })); }"
FLICK = (4, 12, 30, 60, 90, 80, 60, 45, 33, 24, 17, 12, 8, 5, 3, 2, 1)  # px, one flick of a trackpad


def check_bays(home: Home, route: str = "") -> None:
    """Each turn lands exactly on the next bay, or goes on inside one taller than the window."""
    page = home.page
    if route:
        page.goto(page.evaluate(f"new URL({route!r}, location.href).href"), wait_until="load")
    page.mouse.move(5, 300)
    page.evaluate(STANDS)
    turns = {
        "a notch of the wheel": lambda way: page.mouse.wheel(0, 120 * way),
        # In one go: a slow runner would take so long over each event that they were several turns.
        "a flick": lambda way: page.evaluate(TURN, [d * way for d in FLICK]),
        "a hard turn": lambda way: page.evaluate(TURN, [900 * way] * 6),
        "Page Down or Up": lambda way: page.keyboard.press("PageDown" if way > 0 else "PageUp"),
    }
    names = list(turns)

    def at() -> tuple[int, float, list]:
        page.evaluate(STANDS)
        now = page.evaluate(BAYS)
        inside = [i for i, (a, b) in enumerate(now["bays"]) if a - 1.5 <= now["y"] <= b + 1.5]
        if not inside:
            home.faults.append(f"the page rests at {now['y']}, in none of the bays {now['bays']}")
        return (inside[0] if inside else -1), now["y"], now["bays"]

    for way in (1, -1):
        bay, y, bays = at()
        for turn in range(4 * len(bays)):
            name = names[turn % len(names)]
            turns[name](way)
            then, to, bays = at()
            last = bays[bay][1 if way > 0 else 0]
            if bay == (len(bays) - 1 if way > 0 else 0) and abs(y - last) <= 2:
                if abs(to - y) > 2:
                    home.faults.append(f"{name} at the page's end goes from {y} to {to}")
                break
            if abs(y - last) <= 2:  # at the bay's end: to the next one's beginning
                want = bays[bay + way][0 if way > 0 else 1]
                if abs(to - want) > 1.5:
                    home.faults.append(f"{name} from bay {bay} lands at {to}, not at {want}")
            elif then != bay or (to - y) * way <= 0:
                home.faults.append(f"{name} inside bay {bay} ({bays[bay]}) goes from {y} to {to}")
            if then < 0:
                return
            bay, y = then, to
        else:
            home.faults.append(f"{4 * len(bays)} turns do not cross the page")
    # However hard it was, a turn inside a bay taller than the window ends at that bay's end.
    for first, last in [bay for bay in bays if bay[1] - bay[0] > 300]:
        for way, end in ((1, last), (-1, first)):
            page.evaluate("(y) => scrollTo({ top: y, behavior: 'instant' })", end - 200 * way)
            at()
            turns["a hard turn"](way)
            got = at()[1]
            if abs(got - end) > 1.5:
                home.faults.append(f"a hard turn 200 px before the end of a tall bay goes to {got}, not to {end}")
    # Left between two bays, the page goes to the nearer one.
    for share in (0.2, 0.8):
        first, second = (bays[i][0] for i in (1, 2))
        page.evaluate("(y) => scrollTo({ top: y, behavior: 'instant' })", first + share * (second - first))
        got = at()[1]
        if abs(got - (second if share > 0.5 else first)) > 1.5:
            home.faults.append(f"left at {share:.0%} of the way from {first} to {second} the page goes to {got}")
    # The rail has a mark for each bay, says which one the page is in, and goes to each.
    marks = page.locator(".rail button")
    if marks.count() != len(bays):
        home.faults.append(f"the rail has {marks.count()} marks for {len(bays)} bays")
        return
    for i in (len(bays) - 1, len(bays) // 2, 0):
        marks.nth(i).click()
        got, current = at(), marks.evaluate_all("(ms) => ms.flatMap((m, i) => (m.getAttribute('aria-current') ? [i] : []))")
        if abs(got[1] - got[2][i][0]) > 1.5 or current != [i]:
            home.faults.append(f"mark {i} of the rail goes to {got[1]}, not to {got[2][i][0]}, and the rail shows bays {current}")
    page.mouse.move(5, 300)
    # The story's heading and picture stand in the middle of the window, its words beside the picture's.
    if page.locator(".story__pictures").count():
        marks.nth(1).click()
        at()
        off = page.evaluate("""() => {
          const box = (e) => e.getBoundingClientRect();
          const picture = box(document.querySelector('.story__pictures'));
          const words = document.querySelector('.story__steps li').children;
          return [
            (picture.top + picture.bottom - box(words[0]).top - box(words[words.length - 1]).bottom) / 2,
            box(document.querySelector('.story h2')).top - box(document.querySelector('header')).bottom - (innerHeight - picture.bottom),
          ];
        }""")
        if max(map(abs, off)) > 3:
            home.faults.append(f"the story's words are {off[0]:.0f} px off its picture's middle, and the two {off[1]:.0f} px off the window's")
    slider = page.locator("input[type=range]:visible").first
    slider.focus()
    before, y = slider.input_value(), at()[1]
    page.keyboard.press("ArrowDown")
    if slider.input_value() == before or abs(at()[1] - y) > 2:
        home.faults.append("an arrow key on a slider moves the page, or not the slider")


def readout(home: Home) -> None:
    """Step 5's readout and words say the Analyzer's numbers as story.json holds them."""
    t = STORY_DATA["target"]
    want = {"mean": f"{t['mean']:.2f}", "max": f"{t['max']:.2f}", "focality": f"{t['focality']:.1f}"}
    said = home.page.evaluate("""() => [...document.querySelectorAll('#story [data-reads]')].map((e) =>
      [e.dataset.reads, e.textContent.trim(), !!e.closest('.story__readout')])""")
    for name, text, panel in said:
        if text != want[name] + (" V/m" if panel and name != "focality" else ""):
            home.faults.append(f"step 5 says {text!r} for the {name} {'in its readout' if panel else 'in its words'}, story.json {want[name]}")
    if sorted({(n, p) for n, _, p in said}) != sorted({*((n, True) for n in want), ("mean", False), ("focality", False)}):
        home.faults.append(f"step 5 says {said}: its readout says the mean, the max and the focality ratio, its words the mean and the ratio")


def plays(frames: list[float], *stops: float) -> bool:
    """Whether the film showed more than its stops: two frames between them, or one where a slow machine drew one."""
    between = [f for f in frames if f not in stops]
    return len(set(between)) >= min(2, max(len(between), 1))


def leaps(played: list, asked: list[float], fps: float) -> list[str]:
    """Where the film goes on by more frames of its file than the time that passed plays (and 8 more), so that a
    machine that draws few frames may skip many: the time since the look before the last new frame came, for
    that frame may be a look old, or since the film was `asked` to play."""
    out, came = [], 0
    for k in range(1, len(played)):
        (_, m, file, _), (_, n, now_file, now) = played[k - 1], played[k]
        if (n, now_file) == (m, file):
            continue
        since = max([played[max(came - 1, 0)][3], *(t for t in asked if t <= now)])
        if now_file == file and n - m > fps * (now - since) / 1000 + 8:
            out.append(f"from {m:.0f} to {n:.0f} of file {file} in {now - since:.0f} ms")
        came = k
    return out


def check_story(home: Home, scrolls: bool, film: str = "") -> None:
    """Every step shows its own picture and no other. On a wide page the film plays from one step to
    the next as the page sets off for it, and rests on the step's still, and a button scrolls; on a
    phone, with reduced motion and with Save-Data a button switches, and the film never loads
    (`film` "never"); where it cannot load (`film` "fails") the stills stand in for it."""
    film = film or ("plays" if scrolls else "never")
    page = home.page
    steps = page.locator(".story__steps > li")
    count = steps.count()
    home.expect("the story's steps and pictures", page.locator(".story__pictures img").count(), count)
    if scrolls or film == "fails":
        page.wait_for_function("document.readyState === 'complete'")
        settle(page)
        page.wait_for_timeout(500)  # the point is that nothing loads yet
        if home.loaded("story-film"):
            home.faults.append("the story's film loads before the section is near")
    page.locator("#story").scroll_into_view_if_needed()
    if scrolls:
        page.wait_for_selector("#story.has-film", timeout=60_000)
        movie = page.evaluate(DECODER)
        stops = movie["stops"]
    elif film == "fails":
        page.wait_for_function("performance.getEntriesByType('resource').some((r) => r.name.includes('story-film'))", timeout=30_000)

    def arrive(i: int, how: str, **more) -> None:
        one = [k == i for k in range(count)]
        colors = i + 1 in SCALES.get("story", {}).get("steps", [])  # the scale stands over these steps only
        want = {"shown": i, "hidden": [not v for v in one], "pressed": one, "scale": colors, "readout": i == count - 1, **more}
        for _ in range(300):  # a button's scroll and the film take a moment, longer in software rendering
            now = page.evaluate(STORY)
            # The pictures lie on one another: the topmost one that is not clear is the one seen.
            top = max((k for k, v in enumerate(now["opacity"]) if v), default=None)
            now["shown"] = top if top is not None and now["opacity"][top] == 1 and now["loaded"][top] and not now["film"] else now["opacity"]
            got = {k: now[k] for k in want}
            if got == want:
                return
            page.wait_for_timeout(100)
        home.faults.append(f"step {i + 1} {how}: {got}, expected {want}")

    def pixels(how: str, when: str, most: float) -> None:
        """The film's pixels against its file's, at the first frame of the screen where `when` holds."""
        # Found and read in one go: on a slow machine the film is at rest by the next call.
        got = page.evaluate(f"""async () => {{ const film = document.querySelector('.story__film'), f = film.dataset, end = performance.now() + 30000;
          while (!(f.mix === 'film' && {when} && getComputedStyle(film).opacity === '1')) {{
            if (performance.now() > end) return null;
            await new Promise(requestAnimationFrame);
          }}
          return ({FILM_PIXELS})(); }}""")
        if got is None:
            return home.faults.append(f"{how}: the film never shows one of its frames unmixed")
        if got["apart"] > most or got["drawn"] < 0.05:
            home.faults.append(f"{how}: the film draws frame {got['n']} of file {got['file']} on {got['drawn']:.0%} of its pixels, "
                               f"{got['apart']:.2f} of 255 from the file's")

    if scrolls:
        page.mouse.move(5, 300)
        steps.nth(0).evaluate("(li) => li.scrollIntoView({ block: 'start', behavior: 'instant' })")
        arrive(0, "where the page lands", pinned=True)

        def cross(how: str, go, i: int, j: int, sample: str = "") -> None:
            page.evaluate(STANDS)
            page.evaluate("window.setOff = undefined")
            # Watched from before it sets off: reading its pixels can take a slow runner the whole crossing.
            page.evaluate(f"(how) => {{ window.watched = ({WATCH})(how); }}", [j, 60_000])
            go()
            if sample:
                pixels(how, sample, 3)
            seen = page.evaluate("watched")
            arrive(j, how, pinned=True)
            frames = [f for _, f, *_ in seen]
            way = 1 if j > i else -1
            if frames != sorted(frames, reverse=way < 0):
                home.faults.append(f"{how}: the film does not run one way from step {i + 1} to {j + 1}: {frames}")
            # A turn glides: the film is on its way before the page has landed. A jump lands at once.
            gliding = [at for y, *_, at in seen if abs(y - seen[-1][0]) > 8]
            if abs(j - i) == 1 and gliding and not page.evaluate("(landing) => setOff < landing", gliding[-1]):
                home.faults.append(f"{how}: the film waits until the page has landed")
            if blank := sum(not shown for _, _, shown, *_ in seen):
                home.faults.append(f"{how}: no picture in {blank} of {len(seen)} frames of the screen")
            if not plays(frames, stops[i], stops[j]):
                home.faults.append(f"{how}: the film does not play from step {i + 1} to {j + 1}: {sorted(set(frames))}")
            # Two steps or more away, the film plays the last crossing only.
            if abs(j - i) > 1 and (far := [f for f in frames if f != stops[i] and not min(stops[j - way], stops[j]) - 0.5 <= f <= max(stops[j - way], stops[j]) + 0.5]):
                home.faults.append(f"{how}: the film plays more than the crossing to step {j + 1}: {sorted(set(far))[:6]}")
            if any(readout for *_, readout, _ in seen):
                home.faults.append(f"{how}: the readout shows while the film plays")
            # At rest the canvas has turned into the still, so the still takes over with no jump.
            if (apart := page.evaluate(REST_PIXELS, j)) > 1:
                home.faults.append(f"{how}: the film comes to rest {apart:.2f} of 255 from the still")

        for i in range(count - 1):
            cross(f"a turn from step {i + 1}", lambda: page.mouse.wheel(0, 120), i, i + 1,
                  sample=f"f.file === '0' && Number(f.frame) > {stops[i] + 6}" if i == 1 else "")
        for i in range(count - 1, 0, -1):
            # From step 3 the film goes back by a dissolve that leaves out the search.
            cross(f"a turn back from step {i + 1}", lambda: page.mouse.wheel(0, -120), i, i - 1,
                  sample=f"f.file === '1' && Number(f.frame) < {stops[i] - 6} && Number(f.frame) > {stops[i - 1] + 6}" if i in (2, 4) else "")
        cross("a jump", lambda: steps.nth(count - 1).evaluate("(li) => li.scrollIntoView({ block: 'start', behavior: 'instant' })"), 0, count - 1)
        cross("a jump back", lambda: steps.nth(0).evaluate("(li) => li.scrollIntoView({ block: 'start', behavior: 'instant' })"), count - 1, 0,
              sample=f"f.file === '1' && Number(f.frame) < {stops[1] - 6} && Number(f.frame) > {stops[0] + 6}")
        # Turned round on its way, the film goes back from where it is, and rests where it set off: a
        # turn from step 2 lands in step 3's bay long before the film gets there, and a turn back goes.
        steps.nth(1).locator("button").click()
        arrive(1, "pressed")
        page.evaluate(STANDS)
        page.evaluate("asked.length = 0")
        page.evaluate(RECORD)
        page.mouse.wheel(0, 120)
        page.wait_for_function("document.documentElement.dataset.at === '3'", timeout=30_000)  # the page has landed
        page.mouse.wheel(0, -120)
        seen = page.evaluate(WATCH, [1, 60_000])
        arrive(1, "turned round", pinned=True)
        looks, asked, sent = page.evaluate("[played, asked, sent]")
        played = [f for f, *_ in looks]
        top = played.index(max(played))
        if played != sorted(played[: top + 1]) + sorted(played[top + 1:], reverse=True) or played[top] - played[0] < 15 or played[top] > stops[2] - 15 or played[-1] != stops[1]:
            home.faults.append(f"turned round, the film does not go back and rest where it set off: {played[: top + 3]} ... {played[-3:]}")
        if skips := leaps(looks, [a["at"] for a in asked], movie["fps"]):
            home.faults.append(f"turned round, the film jumps {skips}")
        if asked:  # else it never played, which the first rule says
            # Exact on any machine: the backward file is played from the frame that was drawn.
            begins, drawn = asked[-1]["stands"] * movie["fps"] - 0.25, asked[-1]["drawn"]
            (f0, b0), (f1, b1) = next(pair for pair in zip(movie["knots"], movie["knots"][1:]) if drawn <= pair[1][0])
            if abs(begins - (want := b0 + (b1 - b0) * (drawn - f0) / (f1 - f0))) > 1:
                home.faults.append(f"turned round at frame {drawn:.0f}, the film plays its backward file from frame {begins:.1f}, not {want:.1f}")
            # From there it plays on: sent elsewhere, it may stand so long that the time would allow the jump.
            if away := [t for t in sent if asked[-1]["at"] < t <= max((t for f, *_, t in looks if f != stops[1]), default=0)]:
                home.faults.append(f"turned round, the film is sent to another place {len(away)} times while it plays back")
        if blank := sum(not shown for _, _, shown, *_ in seen):
            home.faults.append(f"turned round: no picture in {blank} of {len(seen)} frames of the screen")
    for i in (*range(count - 1, -1, -1), count - 1):
        steps.nth(i).locator("button").click()
        arrive(i, "pressed")
    readout(home)
    if home.page.viewport_size["width"] < 900:
        home.expect("the texts open on a phone", page.evaluate(STORY)["texts"], 1)
    if film == "never":
        page.wait_for_timeout(500)  # the point is that nothing loads
        if home.loaded("story-film") or page.locator("#story.has-film").count():
            home.faults.append("the story's film loads where the stills should stand")
    if film == "fails" and page.locator("#story.has-film, .story__film[data-frame]").count():
        home.faults.append("the story's film does not give way to the stills where it cannot load")


def written(v: float) -> str:
    """A number of scales.json as a scale writes it: two decimals, 0 for nothing."""
    return "0" if v == 0 else f"{v:.2f}"


# Every color scale on the page: the entry it names, what it says, whether it and its picture show, its
# box, its picture's (the image inside its box, as object-fit: contain draws it) and the box of the
# picture's place on the page, in px; and the files of what can show under it: a diagram picture or the
# lesson's film (every frame, and the last one, which stands at rest), or the story's stills (any of
# them fades out under it as a step's button switches the picture) and its film.
SCALE_READ = """() => [...document.querySelectorAll('[data-scale]')].map((e) => {
  const img = e.parentElement.querySelector('img'), b = img.getBoundingClientRect(), r = e.getBoundingClientRect();
  const k = Math.min(b.width / img.getAttribute('width'), b.height / img.getAttribute('height'));
  const [w, h] = [img.getAttribute('width') * k, img.getAttribute('height') * k];
  const [x, y] = [b.left + (b.width - w) / 2, b.top + (b.height - h) / 2];
  const place = e.closest('.pipeline__pictures, .story__pictures, .lesson__stage').getBoundingClientRect();
  const ends = e.querySelectorAll('.scale__ends > span'), story = e.closest('.story__pictures');
  const url = (u) => new URL(u, location.href).href, film = img.dataset.film;
  return { name: e.dataset.scale, top: ends[0]?.textContent.trim().replace(/\\s+/g, ' '), bottom: ends[1]?.textContent.trim(),
    label: e.getAttribute('aria-label'), bar: !!e.querySelector('.scale__bar'), laid: e.offsetHeight > 0,
    opacity: +getComputedStyle(e).opacity, picture: img.closest('.pipeline__scaled') ? +getComputedStyle(img).opacity : null,
    box: [r.left, r.top, r.right, r.bottom], within: [x, y, x + w, y + h], place: [place.left, place.top, place.right, place.bottom],
    files: story ? [...story.querySelectorAll('img')].map((i) => url(i.getAttribute('src')))
      : film ? [url(film), url(film.replace(/[.]webp$/, '-end.webp'))] : [url(img.getAttribute('src'))],
    film: story ? url(document.getElementById('story').dataset.ahead) : null };
})"""
# The diagram's pictures: the name of each (a film is named by its film) and the scale beside it.
PICTURES = """() => [...document.querySelectorAll('.pipeline__pictures img')].map((i) => ({
  name: (i.dataset.film || i.getAttribute('src')).split('/').pop().replace(/[.]webp$/, ''),
  scale: i.closest('.pipeline__scaled')?.querySelector('[data-scale]')?.dataset.scale ?? null }))"""
GROUND = 8  # px round a scale where its picture shows nothing either


def scale_faults(scales: list[dict], page=None) -> list[str]:
    """What is wrong with these scales (SCALE_READ): numbers other than scales.json's, a box outside
    its picture's place, a scale that shows while its picture in the diagram does not or the other way,
    or a scale over anything but the picture's ground (ground_faults). `page` decodes the story's film."""
    faults = []
    for s in scales:
        entry = SCALES.get(s["name"])
        if entry is None:
            faults.append(f"a scale stands for {s['name']!r}, which scales.json does not hold")
            continue
        lo, hi, over = written(entry["lo"]), written(entry["hi"]), entry.get("over", False)
        want = {"top": f"{'≥ ' if over else ''}{hi} V/m", "bottom": lo, "bar": entry["colormap"] == "inferno",  # the one bar the page draws
                "label": f"Color scale from {lo} to {hi}{' or more' if over else ''} volts per meter"}
        if got := {k: s[k] for k in want if s[k] != want[k]}:
            faults.append(f"the scale of {s['name']} says {got}, not {({k: want[k] for k in got})} (scales.json)")
        x0, y0, x1, y1 = s["place"]
        if s["laid"] and not (x0 - 0.5 <= s["box"][0] and s["box"][2] <= x1 + 0.5 and y0 - 0.5 <= s["box"][1] and s["box"][3] <= y1 + 0.5):
            faults.append(f"the scale of {s['name']} stands at {[round(v) for v in s['box']]}, outside its picture's place {[round(v) for v in s['place']]}")
        if s["picture"] is not None and s["laid"] and (s["opacity"] > 0) != (s["picture"] > 0):
            faults.append(f"the scale of {s['name']} is at opacity {s['opacity']} while its picture is at {s['picture']}")
        if s["laid"]:
            faults.extend(ground_faults(s, page))
    return faults


# The ground of the story's film: the largest alpha of each pixel over the frames of both files that
# count (as `ground` says), decoded here: each file played once, every frame taken as it shows, and any
# frame missed sought after; a PNG at the film's size.
FILM_GROUND = """async (colors) => {
  const root = document.getElementById('story'), { fps, width, height, stops, knots } = JSON.parse(root.dataset.film);
  const counts = (f) => { const i = Math.max(stops.findLastIndex((s) => s <= f + 1e-6), 0);
    const u = i + 1 < stops.length ? (f - stops[i]) / (stops[i + 1] - stops[i]) : 0;
    return (u <= 0.55 && colors.includes(i + 1)) || (u >= 0.45 && colors.includes(i + 2)); };
  const along = (x, xs, ys) => { let k = 1; while (k < xs.length - 1 && x > xs[k]) k++; return ys[k - 1] + ((ys[k] - ys[k - 1]) * (x - xs[k - 1])) / (xs[k] - xs[k - 1]); };
  const behind = knots.map(([, b]) => b).reverse(), ahead = knots.map(([f]) => f).reverse();
  const pen = new OffscreenCanvas(width, height).getContext('2d');
  pen.globalCompositeOperation = 'lighten';
  for (const [k, url] of [root.dataset.ahead, root.dataset.back].entries()) {
    const video = Object.assign(document.createElement('video'), { muted: true, preload: 'auto' });
    video.src = URL.createObjectURL(await (await fetch(url)).blob());
    await new Promise((done) => video.addEventListener('loadeddata', done, { once: true }));
    const want = new Set([...Array(Math.round(video.duration * fps)).keys()].filter((n) => counts(k ? along(n, behind, ahead) : n)));
    const take = () => pen.drawImage(video, 0, video.videoHeight / 2, video.videoWidth, video.videoHeight / 2, 0, 0, width, height);
    await new Promise((done) => {
      const look = (now, meta) => { if (want.delete(Math.round(meta.mediaTime * fps))) take(); video.ended ? done() : video.requestVideoFrameCallback(look); };
      video.addEventListener('ended', done, { once: true });
      video.requestVideoFrameCallback(look);
      video.play();
    });
    video.pause();
    for (const n of want) {
      video.currentTime = (n + 0.5) / fps;
      await new Promise((done) => video.addEventListener('seeked', done, { once: true }));
      take();
    }
  }
  const bytes = new Uint8Array(await (await pen.canvas.convertToBlob()).arrayBuffer());
  let text = ''; for (const b of bytes) text += String.fromCharCode(b);
  return btoa(text);
}"""


@functools.cache
def ground(url: str, colors: tuple[int, ...] = (), page=None):
    """Where any frame of the picture or film at `url` draws (the largest alpha of each pixel over its
    frames), as a Pillow image. From the story's film only the frames of the steps in `colors` (1-based)
    count, with a twentieth of the way on either side of the switch halfway to a step: the scale may
    stand there. The film is decoded by the browser of `page`; its alpha, decoded, is ground up to 4."""
    import base64
    from urllib.request import urlopen

    from PIL import Image, ImageChops, ImageSequence

    if url.split("?")[0].endswith(".mp4"):  # the story's films, colour above alpha
        png = base64.b64decode(page.evaluate(FILM_GROUND, list(colors)))
        return Image.open(io.BytesIO(png)).convert("L").point(lambda a: 0 if a <= 4 else a)
    drawn = None
    for frame in ImageSequence.Iterator(Image.open(io.BytesIO(urlopen(url).read()))):
        alpha = frame.convert("RGBA").getchannel("A")
        drawn = alpha if drawn is None else ImageChops.lighter(drawn, alpha)
    return drawn


def ground_faults(s: dict, page=None) -> list[str]:
    """Under a scale and GROUND px round it, its picture shows only ground (alpha 0) in every frame
    that can stand there: the scale never covers the head, its electrodes or its field."""
    x0, y0, x1, y1 = s["within"]
    left, top, right, bottom = s["box"]
    colors = tuple(SCALES.get("story", {}).get("steps", []))
    for url in [*s["files"], *([s["film"]] if s["film"] else [])]:
        drawn = ground(url, colors, page) if url == s["film"] else ground(url)
        k = drawn.width / (x1 - x0)  # picture px per page px
        box = (max(0, math.floor((left - GROUND - x0) * k)), max(0, math.floor((top - GROUND - y0) * k)),
               min(drawn.width, math.ceil((right + GROUND - x0) * k)), min(drawn.height, math.ceil((bottom + GROUND - y0) * k)))
        if box[0] < box[2] and box[1] < box[3] and (counts := drawn.crop(box).histogram()) and sum(counts) > counts[0]:
            return [f"the scale of {s['name']} stands over {sum(counts) - counts[0]} px of its picture, within {GROUND} px: "
                    f"{url.split('?')[0].rsplit('/', 1)[-1]}"]
    return []


def check_scales(home: Home, steps: bool = True, route: str = "") -> None:
    """Every picture with an entry in scales.json stands with its color scale, and no other: the
    story once, each such picture of the diagram, each saying the file's numbers on its picture's
    ground, within the picture's place. In the diagram a scale comes with its picture, also when a step
    plays its In and its Out (`steps`; a phone shows the diagram's pictures too small to hold a scale).
    `route` is another page with the diagram, which has no story."""
    page = home.page
    if route:
        page.goto(page.evaluate(f"new URL({route!r}, location.href).href"), wait_until="load")
    colors = SCALES.get("story", {}).get("steps", [])
    if colors and not route and page.evaluate("document.documentElement.classList.contains('js')"):
        page.locator(f".story__steps > li:nth-child({colors[0]}) button").click()  # a step that shows the scale
        page.wait_for_function("!!document.querySelector('.story__pictures > .scale')?.offsetHeight", timeout=10_000)
    names = [s["name"] for s in page.evaluate(SCALE_READ)]
    if not route and names.count("story") != ("story" in SCALES):
        home.faults.append(f"the story has {names.count('story')} color scales, {int('story' in SCALES)} expected")
    for picture in page.evaluate(PICTURES):
        if picture["scale"] != (picture["name"] if picture["name"] in SCALES else None):
            home.faults.append(f"the diagram's picture {picture['name']} stands with the scale {picture['scale']!r}")
    home.faults.extend(scale_faults(page.evaluate(SCALE_READ), page))
    if not steps:
        return
    for step in ("flex", "ex"):
        page.locator(f'[data-part="{step}"]').first.click()
        page.wait_for_selector(f'[data-detail="{step}"] img[data-show="out"].is-shown', timeout=20_000)
        settle(page)  # the scale's opacity follows the picture's in the same frame
        shown = [s for s in page.evaluate(SCALE_READ) if s["name"] == step]
        if not shown or not shown[0]["laid"] or shown[0]["opacity"] != 1:
            home.faults.append(f"the {step} step shows its Out picture without its scale: {shown}")
        home.faults.extend(f for f in scale_faults(shown, page) if f not in home.faults)


def check_opening_scale(home: Home) -> None:
    """The opening scene's scale stands on the page's ground: with the scale hidden, its box and GROUND
    px round it show only the page's background, none of the head the scene draws (at rest, as it
    first stands)."""
    page = home.page
    page.wait_for_selector("#opening.is-live", timeout=60_000)
    page.evaluate("document.querySelector('#opening .scene').scrollIntoView({ block: 'center' })")
    settle(page)
    left, top, right, bottom = page.evaluate("(({ left, top, right, bottom }) => [left, top, right, bottom])(document.querySelector('#opening .scale').getBoundingClientRect())")
    ground = tuple(map(int, re.findall(r"\d+", page.evaluate("getComputedStyle(document.body).backgroundColor"))[:3]))
    page.add_style_tag(content="#opening .scale { visibility: hidden; }")
    settle(page)
    x0, y0, x1 = max(0, left - GROUND), max(0, top - GROUND), min(page.viewport_size["width"], right + GROUND)
    from PIL import Image

    shot = Image.open(io.BytesIO(page.screenshot(clip={"x": x0, "y": y0, "width": x1 - x0, "height": bottom + GROUND - y0}))).convert("RGB")
    drawn = sum(max(abs(a - b) for a, b in zip(pixel, ground)) > 3 for pixel in shot.get_flattened_data())
    if drawn:
        home.faults.append(f"the opening's scale stands over {drawn} px of the scene, within {GROUND} px of its box {[round(v) for v in (left, top, right, bottom)]}")


# The target's choices (search.html): what stands in their row, and how tall the row and its tallest
# part are, in px.
ROW = """() => { const row = document.querySelector('#search .choices');
  const parts = [...row.children].filter((e) => e.localName !== 'legend' && e.offsetHeight).map((e) => e.getBoundingClientRect());
  return { middles: parts.map((b) => Math.round((b.top + b.bottom) / 2)), height: Math.round(row.getBoundingClientRect().height),
    tallest: Math.round(Math.max(...parts.map((b) => b.height))) }; }"""


def check_row(home: Home) -> None:
    """The target's name and its three choices stand in one row, in a group named Target once."""
    got = home.page.evaluate(ROW)
    if len(got["middles"]) != 4 or max(got["middles"]) - min(got["middles"]) > 1 or got["height"] > got["tallest"] + 8:
        home.faults.append(f"the target's name and choices do not stand in one row: {got}")
    if home.page.get_by_role("group", name="Target", exact=True).count() != 1:
        home.faults.append("the target's choices are not one group named Target")
    if home.page.locator("#search .choices > :not(legend, label):not([aria-hidden=true])").count():
        home.faults.append("a screen reader reads the target's name twice: the name in the row is not aria-hidden")


# The diagram's words (pipeline.html), measured where they are drawn: a box's words within its border,
# a label's words and marks within the diagram, clear of every box and of the text above the diagram.
# Every empty mark says "out", the widest it can say, so that one look covers each step's choice.
DIAGRAM_WORDS = """() => {
  const chart = document.querySelector('.pipeline__chart'), c = chart.getBoundingClientRect();
  const filled = [...chart.querySelectorAll('.pipeline__mark')].filter((m) => !m.textContent);
  filled.forEach((m) => (m.textContent = 'out'));
  const words = (el) => { const out = [];
    const walk = (e) => { for (const n of e.childNodes) {
      if (n.nodeType === 3 && n.textContent.trim()) { const r = document.createRange(); r.selectNodeContents(n); out.push(...[...r.getClientRects()].filter((q) => q.width)); }
      else if (n.nodeType === 1 && !n.classList.contains('pipeline__mark') && n.getClientRects().length) walk(n); } };
    walk(el); return out; };
  const into = (a, b) => a.right > b.left + 0.5 && a.left < b.right - 0.5 && a.bottom > b.top + 0.5 && a.top < b.bottom - 0.5;
  const faults = [], boxes = [...chart.querySelectorAll('.pipeline__step')];
  for (const s of boxes) {
    const r = s.getBoundingClientRect(), w = parseFloat(getComputedStyle(s).borderTopWidth);
    const past = Math.max(0, ...words(s).map((q) => Math.max(r.left + w - q.left, q.right - r.right + w, r.top + w - q.top, q.bottom - r.bottom + w)));
    if (past > 0.5) faults.push(`the words of ${s.querySelector('b').textContent} reach ${past.toFixed(1)} px past its border`);
  }
  let above = chart.closest('.pipeline').previousElementSibling;
  while (above && !above.getClientRects().length) above = above.previousElementSibling;
  for (const d of chart.querySelectorAll('.pipeline__data')) {
    const name = d.querySelector('.pipeline__name').firstChild.textContent.trim();
    const drawn = [...words(d), ...[...d.querySelectorAll('.pipeline__mark')].map((m) => m.getBoundingClientRect())];
    const past = Math.max(c.left - Math.min(...drawn.map((q) => q.left)), Math.max(...drawn.map((q) => q.right)) - c.right);
    if (past > 0.5) faults.push(`${name} reaches ${past.toFixed(1)} px past the diagram`);
    for (const s of boxes) if (drawn.some((q) => into(q, s.getBoundingClientRect()))) faults.push(`${name} runs into ${s.querySelector('b').textContent}`);
    const gap = above && Math.min(...drawn.map((q) => q.top)) - above.getBoundingClientRect().bottom;
    if (above && gap < 8) faults.push(`${name} stands ${gap.toFixed(1)} px under the text above the diagram`);
  }
  filled.forEach((m) => (m.textContent = ''));
  return faults;
}"""
# From the narrowest phone the site serves to a wide screen, with the widths where the diagram changes
# its layout (600 px, 860 px of its own width) on both sides.
DIAGRAM_WIDTHS = (320, 340, 360, 390, 430, 600, 640, 700, 768, 900, 1024, 1180, 1288, 1440, 1920)


def check_diagram(home: Home) -> None:
    """The diagram's words stay in their boxes and its labels in the diagram, at every width, on the
    home page and in the guide: a box is a share of the diagram's width and its height is fixed, so a
    narrow diagram, a phone's or the guide's, is where its words spill."""
    page = home.page
    for route in ("", "wiki/"):
        if route:
            page.goto(page.evaluate(f"new URL({route!r}, location.href).href"), wait_until="load")
        page.evaluate("document.fonts.ready.then(() => true)")
        for width in DIAGRAM_WIDTHS:
            page.set_viewport_size({"width": width, "height": 900})
            home.faults.extend(f"/{route} at {width} px: {f}" for f in page.evaluate(DIAGRAM_WORDS))


# The diagram as it is drawn: the y of each line's points that _data/pipeline.yml gives as a number (the
# others are at a name's edge, which moves with its text and its marks' small gaps in px) and each step's
# box, in px from the chart's top left, with the chart's width and the root's font size.
DIAGRAM_DRAWN = """() => {
  const chart = document.querySelector('.pipeline__chart'), c = chart.getBoundingClientRect();
  const spec = JSON.parse(chart.closest('[data-pipeline]').querySelector('script[type="application/json"]').textContent).lines;
  const lines = Object.fromEntries([...chart.querySelectorAll('svg g[data-line]')].map((g) => [g.dataset.line,
    g.points.map((p, i) => (typeof spec[g.dataset.line][i][1] === 'number' ? p[1] : null))]));
  const parts = Object.fromEntries([...chart.querySelectorAll('.pipeline__step')].map((e) => { const r = e.getBoundingClientRect();
    return [e.dataset.part, [r.left - c.left, r.top - c.top, r.right - c.left, r.bottom - c.top]]; }));
  return { width: chart.clientWidth, rem: parseFloat(getComputedStyle(document.documentElement).fontSize), lines, parts };
}"""
# Windows where the page is drawn larger than at 1920 x 1080 (_base.scss): a 2560 x 1440 screen less the
# browser's bars, 2560 x 1440 itself, 4K.
DIAGRAM_LARGER = ((2560, 1300), (2560, 1440), (3840, 2160))


def check_diagram_larger(home: Home) -> None:
    """In a window where the page is drawn larger, the diagram is the one of 1920 x 1080, larger: each
    step's box at the same share of the diagram's width across and of the root's font size down, and
    each line's turns at the same share of the root's font size down. A turn placed in px while the
    boxes grow with the root misses them."""
    page = home.page
    page.set_viewport_size({"width": 1920, "height": 1080})
    settle(page)
    at = page.evaluate(DIAGRAM_DRAWN)
    for width, height in DIAGRAM_LARGER:
        page.set_viewport_size({"width": width, "height": height})
        settle(page)
        big = page.evaluate(DIAGRAM_DRAWN)
        kx, ky = big["width"] / at["width"], big["rem"] / at["rem"]
        if ky <= 1:
            home.faults.append(f"at {width}x{height} the page is not drawn larger (root {big['rem']} px)")
        off = [(0, abs(y - y0 * ky), f"line {key}")
               for key, ys in at["lines"].items() for y0, y in zip(ys, big["lines"].get(key, [])) if y0 is not None]
        off += [(max(abs(b[0] - a[0] * kx), abs(b[2] - a[2] * kx)), max(abs(b[1] - a[1] * ky), abs(b[3] - a[3] * ky)), f"box {k}")
                for k, a in at["parts"].items() for b in [big["parts"].get(k, a)]]
        worst = max(off, key=lambda o: max(o[:2]))
        if max(worst[:2]) > 1.5:  # px: a box's edge is rounded to a device pixel
            home.faults.append(f"at {width}x{height} the diagram's {worst[2]} stands {worst[0]:.0f} px across and {worst[1]:.0f} px down "
                               f"from where the diagram of 1920 x 1080 drawn {ky:.2f} times would have it")


# The home page as the maintainer approved it at f385c70e, read with SIZES_READ from that commit's build
# in Chromium (2026-12-20): the root's font size; each bay's height; the opening scene's width and height,
# the story's pictures', the search's plot's; the heights of the diagram, the strip under it, the
# pipeline's heading and its words. Up to 1920 x 1080 the page is drawn at the reader's own text size
# (_base.scss), so there it stays as it was. Where the maintainer then asked that every section fit his
# window (2026-12-20), the search at 1440 x 800 came to fit it: its bay and plot, 755 and 411 px before,
# were read again from that commit's build.
SIZES_READ = """() => { const box = (s) => document.querySelector(s).getBoundingClientRect();
  return [parseFloat(getComputedStyle(document.documentElement).fontSize), ...[...document.querySelectorAll('[data-bay]')].map((e) => e.getBoundingClientRect().height),
    ...['#opening', '.story__pictures', '#search .plot__area'].flatMap((s) => [box(s).width, box(s).height]),
    ...['#pipeline .pipeline', '#pipeline .run__strip', '#pipeline h2', '#pipeline .words'].map((s) => box(s).height)]; }"""
SIZES_NAMES = ["the root's font size", *[f"bay {i}" for i in range(9)], "the opening's width", "the opening's height",
               "the story's pictures' width", "their height", "the plot's width", "its height", "the diagram's height",
               "the strip under it", "the pipeline's heading", "its words"]
APPROVED = {
    (1920, 900): [16, 840, 840, 840, 840, 840, 840, 840, 1045, 237, 663, 784, 800, 600, 778, 460, 516, 325, 50, 116],
    (1920, 950): [16, 890, 890, 890, 890, 890, 890, 890, 1045, 241, 663, 784, 800, 600, 778, 460, 516, 325, 50, 116],
    (1920, 1080): [16, 1020, 1020, 1020, 1020, 1020, 1020, 1020, 1045, 251, 663, 784, 800, 600, 778, 460, 516, 325, 50, 116],
    (1728, 1000): [16, 940, 940, 940, 940, 940, 940, 940, 1045, 245, 663, 784, 800, 600, 778, 460, 516, 325, 50, 116],
    (1512, 900): [16, 840, 840, 840, 840, 840, 840, 840, 1045, 237, 665, 784, 803, 602, 781, 460, 516, 325, 50, 116],
    (1440, 800): [16, 740, 740, 740, 740, 740, 740, 740, 1045, 229, 666, 696, 805, 604, 783, 360, 516, 325, 50, 116],
    (960, 950): [16, 890, 890, 890, 890, 890, 890, 890, 1105, 260, 460, 784, 557, 418, 534, 428, 561, 347, 44, 109],
}


def check_approved(home: Home) -> None:
    """Up to 1920 x 1080 the home page has the sizes it had when the maintainer approved it, within 3 px,
    in this machine's own font and in the one a Linux reader gets (_tokens.scss; Verdana, as wide as
    DejaVu Sans, where that font is lost)."""
    page = home.page
    for font in ("", "in a Linux reader's font, "):
        if font:
            page.add_style_tag(content=':root { --font-ui: "Arial fitted", Verdana, "DejaVu Sans" !important; }')
        for (width, height), want in APPROVED.items():
            page.set_viewport_size({"width": width, "height": height})
            settle(page)
            got = page.evaluate(SIZES_READ)
            for name, g, w in zip(SIZES_NAMES, got, want):
                if abs(g - w) > 3:
                    home.faults.append(f"{font}at {width}x{height} {name} is {g:.0f} px, {w} px when approved")


# Every part of a bay that is drawn, as [what, top, bottom], with the header's bottom, the window's
# height and the top of the bay's heading (h2; the opening has none): the opening, the search and the pipeline.
FIT = """(i) => { const bay = document.querySelectorAll('[data-bay]')[i], out = [];
  for (const e of bay.querySelectorAll('*')) {
    const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    if (r.width < 1 || r.height < 1 || s.visibility !== 'visible' || e.closest('.rail')) continue;
    out.push([e.tagName.toLowerCase() + (e.className && e.className.baseVal === undefined ? '.' + e.className.split(' ')[0] : ''), r.top, r.bottom]);
  }
  return { bay: bay.dataset.bay, header: document.querySelector('.site-header').getBoundingClientRect().bottom, height: innerHeight, parts: out,
    heading: bay.querySelector('h2')?.getBoundingClientRect().top ?? null }; }"""
# The windows a browser leaves under its bars: the maintainer's Safari on a 4K screen that looks like
# 1920 x 1080 (1288 x 626, and 705 with fewer bars), laptops (1366 x 768, 1440 x 900, 1512 x 982 less
# their bars), 1680 x 1050 and 1920 x 1080 screens less theirs and whole, 1440 x 800, a 2560 x 1440
# screen less its bars (two heights) and 4K.
# The pipeline is one bay, taller than the window up to 1920 x 1080 (the maintainer's choice, 2026-12-20):
# it must start under the header and goes on below the window (check_bays scrolls through it).
TALL = ("One pipeline",)
FIT_SIZES = ((1288, 626), (1288, 705), (1366, 657), (1440, 760), (1440, 800), (1512, 860), (1680, 950), (1920, 950),
             (1920, 1080), (2560, 1300), (2560, 1350), (3840, 2160))


def check_fit(home: Home) -> None:
    """The page landed on the opening or the search shows the whole of it in the window under the header,
    and on the pipeline its start, a section's heading (h2) at least 24 px below the header: in a larger window the
    page grows, and must still fit; in a lower one, down to 1288 x 626, the search follows its height."""
    page = home.page
    page.mouse.move(5, 300)
    for width, height in FIT_SIZES:
        page.set_viewport_size({"width": width, "height": height})
        settle(page)
        # The story's steps are check_title's; the last bay is not a window high.
        for i in page.evaluate("[...document.querySelectorAll('[data-bay]')].flatMap((e, i) => (e.matches('section:not(.bay--last)') ? [i] : []))"):
            page.locator(".rail button").nth(i).click()
            page.evaluate(STANDS)
            got = page.evaluate(FIT, i)
            tall = got["bay"] in TALL
            out = [p for p in got["parts"] if p[1] < got["header"] - 1 or (p[2] > got["height"] + 1 and not tall)]
            if out:
                what, top, bottom = max(out, key=lambda p: max(got["header"] - p[1], p[2] - got["height"]))
                home.faults.append(f"at {width}x{height}, landed on {got['bay']!r}, its {what} stands from {top:.0f} to {bottom:.0f} px, "
                                   f"outside the window under the header ({got['header']:.0f} to {got['height']} px)")
            elif got["heading"] is not None and got["heading"] < got["header"] + 24:
                home.faults.append(f"at {width}x{height}, landed on {got['bay']!r}, its heading stands {got['heading'] - got['header']:.0f} px "
                                   f"under the header, less than 24")


# Each still against its step's frame in both files, both transparent, laid on the dark page and on
# white: the mean difference, of 255, over what the frame draws on, the still scaled to the film's size.
# And the backward file against the forward one: the same frames, but for a dissolve from step 3 to the
# frame before the search, which the knots of story.json name.
FILM_FILES = """async () => {
  const film = storyFilm, { width: w, height: h, stops, back, knots } = film;
  const stills = [...document.querySelectorAll('.story__pictures img')];
  const out = { stills: [], back: [], fade: [] };
  const apart = (x, y, ground, where = (p) => x[p + 3] > 0) => { let [sum, n] = [0, 0];
    for (let p = 0; p < x.length; p += 4) if (where(p)) for (let c = 0; c < 3; c++) { sum += Math.abs(x[p + c] + ground * (255 - x[p + 3]) / 255 - y[p + c] - ground * (255 - y[p + 3]) / 255); n++; }
    return n ? sum / n : -1; };
  for (let i = 0; i < stops.length; i++) {
    const pen = new OffscreenCanvas(w, h).getContext('2d');
    pen.imageSmoothingQuality = 'high';
    pen.drawImage(await createImageBitmap(await (await fetch(stills[i].src)).blob()), 0, 0, w, h);
    const s = pen.getImageData(0, 0, w, h).data;
    for (let p = 0; p < s.length; p += 4) for (let c = 0; c < 3; c++) s[p + c] = (s[p + c] * s[p + 3]) / 255;
    const frames = [await storyFrame(0, stops[i], w, h), await storyFrame(1, back[i], w, h)];
    out.stills.push(frames.map((f) => [0x16, 255].map((g) => apart(f, s, g))));
  }
  // Where the knots join one frame of one file to one of the other, the two frames are the same.
  const ahead = knots.map(([f]) => f), behind = knots.map(([, b]) => b);
  const along = (x, xs, ys) => { let k = 1; while (k < xs.length - 1 && x > xs[k]) k++; return ys[k - 1] + ((ys[k] - ys[k - 1]) * (x - xs[k - 1])) / (xs[k] - xs[k - 1]); };
  const dissolve = knots.find(([f, b]) => b > back[2] && b < back[1]);
  if (!dissolve) return { ...out, fade: null };
  const [s3, skip] = [stops[2], dissolve[0]];
  const [f3, fskip] = [back[2], dissolve[1]];
  for (const f of [stops[4] - 30, stops[3] + 30, s3 + 0, skip, stops[1] - 30]) {
    const n = Math.round(along(f, ahead, behind));
    out.back.push([f, n, apart(await storyFrame(1, n, w, h), await storyFrame(0, f, w, h), 0x16, () => true)]);
  }
  // In the dissolve each frame is the two frames mixed: step 3 and the frame before the search.
  const [x3, xs] = [await storyFrame(0, s3, w, h), await storyFrame(0, skip, w, h)];
  for (const n of [f3 + Math.round((fskip - f3) / 4), f3 + Math.round((fskip - f3) / 2), f3 + Math.round((3 * (fskip - f3)) / 4)]) {
    const t = (n - f3) / (fskip - f3), mix = x3.map((v, p) => (1 - t) * v + t * xs[p]);
    out.fade.push([n, apart(await storyFrame(1, n, w, h), mix, 0x16, () => true)]);
  }
  return out;
}"""


def first_step(page) -> None:
    """The story on screen, its film loaded and the page standing at step 1."""
    page.locator("#story").scroll_into_view_if_needed()
    page.wait_for_selector("#story.has-film", timeout=60_000)
    page.mouse.move(5, 300)
    page.locator(".story__steps > li").nth(0).evaluate("(li) => li.scrollIntoView({ block: 'start', behavior: 'instant' })")
    page.evaluate(WATCH, [0, 60_000])
    page.evaluate(STANDS)


def into_crossing(page, frames: int = 3) -> None:
    """A turn of the wheel to the next step, waited on until the film has drawn `frames` frames of it."""
    start = page.evaluate("Number(document.querySelector('.story__film').dataset.frame)")
    page.mouse.wheel(0, 120)
    page.wait_for_function(f"Number(document.querySelector('.story__film').dataset.frame) >= {start + frames}", timeout=30_000, polling="raf")


def at_still(home: Home, i: int, how: str, film: bool, tries: int = 100) -> None:
    """Step i's still shows alone, loaded, with no film over it; the film is still the story's (`film`)
    or has given way to the stills for good; no video plays. Waits `tries` tenths of a second."""
    want = {"still": i, "has film": film, "playing": 0}
    for _ in range(tries):  # the stills fade in over 0.5 s, longer in software rendering
        now = home.page.evaluate(STORY)
        got = {"still": next((k for k, v in enumerate(now["opacity"]) if v == 1 and now["loaded"][k]), None) if not now["film"]
               and sum(v > 0 for v in now["opacity"]) == 1 else now["opacity"],
               "has film": bool(home.page.locator("#story.has-film").count()),
               "playing": home.page.evaluate("[...(window.videos ?? [])].filter((v) => !v.paused).length")}
        if got == want:
            return
        home.page.wait_for_timeout(100)
    home.faults.append(f"{how}: {got}, expected {want}")


def check_stall(home: Home) -> None:
    """Where the decoder stops in the middle of a crossing, the step's still takes over the picture; the
    film plays the next crossing, and where it stops a second time the stills stay for the visit."""
    page = home.page
    first_step(page)
    page.evaluate("""() => { window.stallAt = 3; window.shown = []; const film = document.querySelector('.story__film');  // a few frames on
      const look = () => { if (getComputedStyle(film).opacity === '1') shown.push(Number(film.dataset.frame)); requestAnimationFrame(look); };
      requestAnimationFrame(look); }""")
    page.mouse.wheel(0, 120)
    page.evaluate(WATCH, [1, 8_000])
    now = page.evaluate(STORY)
    if (top := max(page.evaluate("shown"), default=0)) > 100:  # the film drew most of the crossing
        home.faults.append(f"the decoder did not stop before the film reached frame {top}: nothing was checked")
    if now["film"] or now["opacity"][1] != 1:
        home.faults.append(f"where the decoder stops, the story keeps the film's frame (film at opacity {now['film']}, stills at {now['opacity']})")
    at_still(home, 1, "after one stop of the decoder", film=True)
    page.evaluate(STANDS)
    page.evaluate("window.stallAt = 3")
    page.mouse.wheel(0, 120)
    at_still(home, 2, "after a second stop of the decoder", film=False)
    plays = page.evaluate("plays")
    page.evaluate(STANDS)
    page.mouse.wheel(0, 120)
    at_still(home, 3, "the crossing after the second stop", film=False)
    if (more := page.evaluate("plays") - plays):
        home.faults.append(f"after the decoder stopped twice, the story asks its film to play {more} times more")


def check_refused(home: Home) -> None:
    """Where the browser refuses to play, the step's still shows at once (before the 1.5 s a stopped
    decoder is given) and the stills stay: the film is asked no more. The videos are muted, inline,
    not for a remote screen and preloaded, so a browser has no reason of the page's to refuse."""
    page = home.page
    first_step(page)
    page.mouse.wheel(0, 120)
    page.wait_for_function("asked.length > 0", timeout=30_000)
    late = page.evaluate("""async () => { const end = asked[0].at + 10000;  // the point is that it may never come
      while (window.stills === undefined && performance.now() < end) await new Promise(requestAnimationFrame);
      return (window.stills ?? performance.now()) - asked[0].at; }""")
    if late > 1000:
        home.faults.append(f"a refused play gives way to the stills {late:.0f} ms after the film was asked (the film keeps its place {'for good' if late >= 10000 else 'until then'})")
    at_still(home, 1, "after a refused play", film=False)
    asked = page.evaluate("asked.length")
    page.evaluate(STANDS)
    page.mouse.wheel(0, 120)
    at_still(home, 2, "the crossing after a refused play", film=False)
    if (more := page.evaluate("asked.length") - asked):
        home.faults.append(f"after a refused play, the story asks its film to play {more} times more")
    for v in page.evaluate("asked"):
        if not (v["muted"] and v["inline"] and v["remote"] and v["preload"] == "auto"):
            home.faults.append(f"the story's video is asked to play as {v}: muted, inline, remote playback off and preloaded, expected")
            break


def check_away(home: Home) -> None:
    """A visitor who leaves the tab in the middle of a crossing finds the step's still on coming back,
    and no video playing; twice over, the film still plays the next crossing: a hidden tab is not a
    stopped decoder."""
    page = home.page
    first_step(page)
    for i in (1, 2):
        page.evaluate(STANDS)
        into_crossing(page)
        page.evaluate("leave()")
        page.wait_for_function(f"getComputedStyle(document.querySelectorAll('.story__pictures img')[{i}]).opacity === '1'", timeout=10_000)
        page.evaluate("back()")
        at_still(home, i, f"back in the tab after leaving it on the way to step {i + 1}", film=True, tries=3)  # at once
    page.evaluate(STANDS)
    page.evaluate(RECORD)
    page.mouse.wheel(0, 120)
    page.evaluate(WATCH, [3, 60_000])
    at_still(home, 3, "the crossing after two visits away", film=True)
    if not plays([f for f, *_ in page.evaluate("played")], STOPS[2], STOPS[3]):
        home.faults.append("after the visitor left the tab twice, the film no longer plays")


def check_seek(home: Home) -> None:
    """Where the film turns round and its seek never ends, the still of the step it turned to shows;
    twice over, the film still plays the next crossing: a seek is not a frame that was due."""
    page = home.page
    first_step(page)
    for _ in range(2):
        page.evaluate(STANDS)
        into_crossing(page)
        page.wait_for_function("document.documentElement.dataset.at === '2'", timeout=30_000)  # the page has landed
        page.evaluate("seekHangs = true")
        page.mouse.wheel(0, -120)  # turned round: the film goes back in the other file, from where it is
        at_still(home, 0, "turned round with a seek that never ends", film=True)
        page.evaluate("seekHangs = false")
    page.evaluate(STANDS)
    page.evaluate(RECORD)
    page.mouse.wheel(0, 120)
    page.evaluate(WATCH, [1, 60_000])
    at_still(home, 1, "the crossing after two seeks that never ended", film=True)
    if not plays([f for f, *_ in page.evaluate("played")], STOPS[0], STOPS[1]):
        home.faults.append("after two seeks that never ended, the film no longer plays")


def check_lost(home: Home) -> None:
    """Where the film's WebGL context is lost in the middle of a crossing (a GPU reset), the step's
    still takes over and the stills stay for the visit."""
    page = home.page
    first_step(page)
    into_crossing(page)
    page.evaluate("document.querySelector('.story__film').getContext('webgl').getExtension('WEBGL_lose_context').loseContext()")
    at_still(home, 1, "after the film's WebGL context is lost", film=False)
    plays = page.evaluate("plays")
    page.evaluate(STANDS)
    page.mouse.wheel(0, 120)
    at_still(home, 2, "the crossing after the context was lost", film=False)
    if (more := page.evaluate("plays") - plays):
        home.faults.append(f"after its WebGL context was lost, the story asks its film to play {more} times more")


def check_narrowed(home: Home) -> None:
    """A window narrowed to a phone's in the middle of a crossing shows the still of the step it marks,
    with no video playing from the moment the stills take over; widened again, the film is back and
    rests on the still of the step the page stands at, and of the step it is sent to."""
    page = home.page
    first_step(page)
    into_crossing(page)
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_function("!document.querySelector('#story.has-film')", timeout=10_000)
    now = page.evaluate(STORY)
    playing = page.evaluate("[...videos].filter((v) => !v.paused).length")  # the moment the stills take over
    at_still(home, now["pressed"].index(True), "narrowed to a phone in a crossing", film=False)
    if playing:
        home.faults.append(f"narrowed to a phone in a crossing, the story still plays {playing} videos")
    page.set_viewport_size({"width": 1440, "height": 900})
    page.wait_for_selector("#story.has-film", timeout=10_000)
    page.evaluate(STANDS)  # the page may glide on to the bay it was heading for when the window narrowed
    if 0 <= (at := page.evaluate("Number(document.documentElement.dataset.at) - 1")) < page.locator(".story__steps > li").count():
        at_still(home, at, f"widened again, the page standing at step {at + 1}", film=True)
    page.locator(".story__steps > li").nth(0).evaluate("(li) => li.scrollIntoView({ block: 'start', behavior: 'instant' })")
    page.evaluate(STANDS)
    page.evaluate(WATCH, [0, 60_000])
    at_still(home, 0, "widened again, back at step 1", film=True)


def check_film_files(home: Home) -> None:
    """Each still is its step's frame in both files, at most 4 of 255 apart on average on the dark page
    and on white (a still with a ground baked in differs on one of the two), and the backward file is
    the forward one played back, the search left out for a dissolve (at most 3 of 255)."""
    page = home.page
    page.locator("#story").scroll_into_view_if_needed()
    page.wait_for_selector("#story.has-film", timeout=60_000)
    page.evaluate(DECODER)
    got = page.evaluate(FILM_FILES)
    for i, files in enumerate(got["stills"]):
        for name, pages in zip(("forward", "backward"), files):
            for ground, mean in zip(("dark", "light"), pages):
                if not 0 <= mean <= 4:
                    home.faults.append(f"on the {ground} page still {i + 1} differs from its frame of the {name} file by {mean:.2f} of 255"
                                       + (" (the frame is empty)" if mean < 0 else ""))
    for f, n, mean in got["back"]:
        if mean > 3:
            home.faults.append(f"frame {n} of the backward file is {mean:.2f} of 255 from frame {f} of the forward one, which the knots join")
    if got["fade"] is None:
        return home.faults.append("the knots name no dissolve from step 3 to the frame before the search: the way back plays the search")
    for n, mean in got["fade"]:
        if mean > 3:
            home.faults.append(f"frame {n} of the backward file is {mean:.2f} of 255 from step 3 and the frame before the search mixed: "
                               "the way back plays the search")


# The story's title, picture and words, where they stand: boxes [left, top, right, bottom] in px, the
# opacity of each step's words, the header's bottom and the heading of the next section.
TITLE = """() => { const box = (e) => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; };
  const story = document.getElementById('story'), steps = [...story.querySelectorAll('.story__steps > li')];
  const next = [...document.querySelectorAll('h2')].find((h) => story.compareDocumentPosition(h) & Node.DOCUMENT_POSITION_FOLLOWING && !story.contains(h));
  return { y: scrollY, height: innerHeight, header: document.querySelector('.site-header').getBoundingClientRect().bottom,
    title: box(story.querySelector('h2')), picture: box(story.querySelector('.story__pictures')),
    words: steps.map((li) => [box(li.querySelector('h3'))[1], box(li.querySelector('p'))[3]]),
    shown: steps.map((li) => +getComputedStyle(li).opacity), next: box(next),
    above: box(story.previousElementSibling), bays: [...document.querySelectorAll('[data-bay]')].map((e) => story.contains(e)) }; }"""
# The owner's window, laptops, desktops (1920 x 1080 and 2560 x 1440 whole and less a browser's bars), an ultrawide
# and 4K at 100 % (drawn 1.75 times, _base.scss), then low windows.
TITLE_SIZES = ((1288, 678), (1280, 720), (1440, 900), (1920, 950), (1920, 1080), (2560, 1300), (2560, 1350), (2560, 1440), (3440, 1440), (3840, 2160), (1440, 640), (1280, 560))
BAY_SIZES = ((1288, 678), (1440, 900), (1920, 1080), (3840, 2160), (1440, 640))


def check_title(home: Home) -> None:
    """At each step the title stands whole at one place, under the header and over the picture; the
    title, the picture and the first step's words arrive together, and leave with the last step's,
    which never reach the next section's heading; nor does the section above reach the title."""
    page = home.page
    page.mouse.move(5, 300)
    page.evaluate(STANDS)
    page.evaluate("document.body.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }))")  # held: the bays stay where scrolled
    bays = page.evaluate(BAYS)["bays"]
    mine = [i for i, inside in enumerate(page.evaluate(TITLE)["bays"]) if inside]
    first, last = mine[0], mine[-1]

    def at(y: float) -> dict:
        page.evaluate("(y) => scrollTo({ top: y, behavior: 'instant' })", y)
        settle(page)
        return page.evaluate(TITLE)

    rests = [at(bays[b][0]) for b in mine]
    for k, g in enumerate(rests):
        t, p = g["title"], g["picture"]
        if max(abs(a - b) for a, b in zip(t, rests[0]["title"])) > 1:
            home.faults.append(f"at step {k + 1} the story's title stands at {[round(v) for v in t]}, at step 1 at {[round(v) for v in rests[0]['title']]}")
        if t[1] < g["header"] - 0.5 or t[3] > p[1] + 0.5 or p[3] > g["height"] + 0.5 or g["words"][k][0] < t[3] - 0.5:
            home.faults.append(f"at step {k + 1} the story's title {[round(v) for v in t]} is not whole between the header "
                               f"({g['header']:.0f}) and the picture {[round(v) for v in p]} or the words {[round(v) for v in g['words'][k]]}")
    ways = {"arriving": (bays[first - 1][1] if first else 0, bays[first][0], 0, rests[0]),
            "leaving": (bays[last][1], bays[last + 1][0] if last + 1 < len(bays) else bays[last][1] + rests[-1]["height"], len(rests) - 1, rests[-1])}
    for how, (a, z, k, rest) in ways.items():
        for n in range(11):
            g = at(a + (z - a) * n / 10)
            moved = [g["picture"][1] - g["title"][1] - (rest["picture"][1] - rest["title"][1]),
                     g["words"][k][0] - g["picture"][1] - (rest["words"][k][0] - rest["picture"][1])]
            if max(map(abs, moved)) > 1 or g["shown"][k] != 1:
                home.faults.append(f"{how} at {g['y']:.0f}, the story's picture is {moved[0]:+.0f} px from its title, step {k + 1}'s words "
                                   f"{moved[1]:+.0f} px from the picture, at opacity {g['shown'][k]}: they do not move as one")
                break
            if g["next"][1] < max(g["picture"][3], g["words"][-1][1]) - 0.5 or g["above"][3] > g["title"][1] + 0.5:
                home.faults.append(f"{how} at {g['y']:.0f}, the story reaches the next heading ({g['next'][1]:.0f}) or the section above it the title")
                break


def check_rest(home: Home) -> None:
    """Nothing draws while nobody touches the page: after the welcome, and in the story's film."""
    page = home.page
    page.wait_for_selector("html[data-opening=rest]", timeout=120_000)
    settle(page)
    for where in ("the opening", "the story's film"):
        if where != "the opening":  # a crossing from step 1 to step 2, played to its end
            page.locator("#story").scroll_into_view_if_needed()
            page.wait_for_selector("#story.has-film", timeout=60_000)
            page.mouse.move(5, 300)
            page.locator(".story__steps > li").nth(0).evaluate("(li) => li.scrollIntoView({ block: 'start', behavior: 'instant' })")
            page.evaluate(WATCH, [0, 60_000])
            page.evaluate(STANDS)
            page.mouse.wheel(0, 120)
            page.evaluate(WATCH, [1, 60_000])
            settle(page)
            if not page.evaluate("videos.size"):
                home.faults.append("the story's film never played")
        before = page.evaluate("window.draws")
        page.wait_for_timeout(2000)  # the point is that nothing happens
        drawn = page.evaluate("window.draws") - before
        if not before or drawn:
            home.faults.append(f"{where} at rest drew {drawn} times in 2 s ({before} before)")
        if playing := page.evaluate("[...videos].filter((v) => !v.paused).length"):
            home.faults.append(f"{where} at rest plays {playing} videos")


def check_missing(home: Home, without: str, expected: dict) -> None:
    """The page without WebGL2 or JavaScript: the picture stays, and no control is dead."""
    home.page.wait_for_timeout(800)
    shown = lambda s: home.page.locator(s).first.is_visible()  # noqa: E731
    scripted = without != "JavaScript"
    for selector, wanted in (
        (".scene__still", True),
        ("#split-face", False),
        ("#opening .choices", False),
        ("#search .plot__still", True),  # until the search has run
        ("#search .search__bar", scripted),
        (".story__pictures > .scale", False),  # the story's first step shows the scan
        (".story__readout", False),  # and measures nothing yet
    ):
        if shown(selector) != wanted:
            home.faults.append(f"without {without}, {selector} is {'hidden' if wanted else 'shown'}")
    if not scripted:
        want = expected["targets"]["thalamus"]
        scores(home, "the best montage written in index.md", want["best"], want)


def main(site: Path, only: str = "", skip: str = "") -> int:
    from playwright.sync_api import sync_playwright

    expected = json.loads((DEMO / "expected.json").read_text())
    faults: list[str] = []
    ran: list[str] = []
    server = check_pages.serve(site, slow={})
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1", *SOFTWARE])

        def run(name: str, steps, engine=None, **context) -> None:
            if not re.search(only, name) or (skip and re.search(skip, name)):
                return
            ran.append(name)
            mine: list[str] = []
            home = Home(engine or browser, server, mine, **context)
            try:
                steps(home)
            except Exception as error:  # a missing element or a timeout is a fault of the page
                mine.append(f"stopped: {str(error).splitlines()[0]}")
            home.context.close()
            faults.extend(f"{name}: {f}" for f in mine)
            print(f"{name}: {'clean' if not mine else f'{len(mine)} faults'}", flush=True)

        stills = {}

        def without_script(home: Home) -> None:
            check_missing(home, "JavaScript", expected)
            stills["opening"] = home.picture("#opening .scene")

        opening = {t: header(f"opening-{t}.bin") for t in TARGETS}
        run("opening", lambda h: check_opening(h, expected, opening))
        run("reading a point", check_point)
        run("welcome", check_welcome, script=SAMPLE_SPLIT, reduced_motion="no-preference")
        run("welcome, a scroll", lambda h: check_welcome(h, "a scroll"), script=SAMPLE_SPLIT, reduced_motion="no-preference")
        run("welcome, the slider", lambda h: check_welcome(h, "the slider"), script=SAMPLE_SPLIT, reduced_motion="no-preference")
        run("welcome, reduced motion", lambda h: check_welcome(h, "reduced motion"), script=SAMPLE_SPLIT)
        for width, height in BAY_SIZES:
            run(f"bays, {width}x{height}", check_bays, width=width, height=height, reduced_motion="no-preference")
            run(f"bays of the lessons, {width}x{height}", lambda h: check_bays(h, "learn/"), width=width, height=height, reduced_motion="no-preference")
        run("story, scrolled", lambda h: check_story(h, True), width=1288, height=678, reduced_motion="no-preference", script=FILM_OPEN)
        run("story, reduced motion", lambda h: check_story(h, False))
        run("story, phone", lambda h: check_story(h, False), width=390, reduced_motion="no-preference")
        run("story, Save-Data", lambda h: check_story(h, False), script=SAVE_DATA, reduced_motion="no-preference")
        run("story, no film", lambda h: check_story(h, False, "fails"), abort="**/story-film*", reduced_motion="no-preference")
        run("story, film files", check_film_files, reduced_motion="no-preference")
        run("story, a decoder that stops", check_stall, width=1288, height=678, reduced_motion="no-preference", script=[FILM_OPEN, STALLS])
        run("story, a refused play", check_refused, width=1288, height=678, reduced_motion="no-preference", script=REFUSES)
        run("story, a tab left and come back to", check_away, width=1288, height=678, reduced_motion="no-preference", script=[FILM_OPEN, AWAY])
        run("story, a seek that never ends", check_seek, width=1288, height=678, reduced_motion="no-preference", script=[FILM_OPEN, SEEKS])
        run("story, a lost WebGL context", check_lost, width=1288, height=678, reduced_motion="no-preference", script=FILM_OPEN)
        run("story, narrowed to a phone", check_narrowed, reduced_motion="no-preference", script=FILM_OPEN)
        for width, height in TITLE_SIZES:
            run(f"story's title, {width}x{height}", check_title, width=width, height=height, reduced_motion="no-preference")
        run("search", lambda h: check_search(h, expected, header("search.bin")), script=COUNT_WORKERS, reduced_motion="no-preference")
        for width, height in ((1288, 678), (390, 844)):  # the owner's window, and a phone
            run(f"search, before the press, {width}x{height}", check_search_clear, width=width, height=height)
        run("search, Save-Data", lambda h: check_search_waits(h, "Save-Data", expected), script=[SAVE_DATA, COUNT_WORKERS], reduced_motion="no-preference")
        run("search, reduced motion", lambda h: check_search_waits(h, "reduced motion", expected))
        run("search, no file", lambda h: check_search_waits(h, "no file", expected), abort="**/search.bin*", reduced_motion="no-preference")
        run("at rest", check_rest, script=[COUNT_DRAWS, FILM_OPEN], reduced_motion="no-preference")
        run("no JavaScript", without_script, java_script_enabled=False)
        run("still picture", lambda h: check_still(h, stills["opening"]))
        run("color scales", check_scales, width=1288, height=678)  # the owner's window
        run("color scales, phone", lambda h: check_scales(h, steps=False), width=320, height=568)  # the narrowest the site serves
        run("color scales, guide", lambda h: check_scales(h, route="wiki/"), width=1288, height=678)
        run("color scales, no JavaScript", lambda h: check_scales(h, steps=False), java_script_enabled=False)
        run("the opening's scale, phone", check_opening_scale, width=320, height=568)  # the narrowest the site serves
        run("no WebGL2", lambda h: check_missing(h, "WebGL2", expected), script=NO_WEBGL2)
        run("target row", check_row, width=1288, height=678)
        run("diagram's words", check_diagram)
        run("diagram, drawn larger", check_diagram_larger, reduced_motion="no-preference")
        run("sizes as approved, up to 1920 x 1080", check_approved, reduced_motion="no-preference")
        run("each section fits its window", check_fit, reduced_motion="no-preference")
        try:
            webkit = p.webkit.launch()
        except Exception as missing:  # a machine with Chromium alone; the workflow installs WebKit too
            why = str(missing).splitlines()[0].split(" at /")[0][:90]
            print(f"target row, WebKit: not run, {why}\ndiagram's words, WebKit: not run\neach section fits its window, WebKit: not run", flush=True)
        else:
            run("target row, WebKit", check_row, engine=webkit, width=1288, height=678, local_only=True)
            run("diagram's words, WebKit", check_diagram, engine=webkit, local_only=True)
            run("each section fits its window, WebKit", check_fit, engine=webkit, local_only=True, reduced_motion="no-preference")
            webkit.close()
        browser.close()
    server.close()
    for f in faults:
        print("FAULT", f)
    if not ran:
        faults.append("no check has such a name")
        print("FAULT", faults[-1])
    print(f"Home page: {len(faults)} faults in {len(ran)} checks.")
    return 1 if faults else 0


if __name__ == "__main__":
    parts = check_pages.parts(sys.argv[2:]) if len(sys.argv) > 1 else None
    if parts is None or not (Path(sys.argv[1]) / "index.html").is_file():
        print("usage: check_home.py <built site> [--only PATTERN] [--skip PATTERN]")
        sys.exit(2)
    try:
        import playwright  # noqa: F401
        from PIL import Image  # noqa: F401
    except ImportError as missing:
        print(f"cannot check: {missing.name} is missing (pip install -r docs/tests/requirements.txt)")
        sys.exit(2)
    sys.exit(main(Path(sys.argv[1]), **parts))
