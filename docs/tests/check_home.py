#!/usr/bin/env python3
"""Check the home page's live scenes against the numbers the toolbox gives for the same data.

``docs/assets/demo/expected.json`` is written by ``dev/build_site_demo.py`` from the page's own data
with the toolbox's formula (``tests/test_site_demo.py`` holds that formula to ``tit.calc``). The
faults this prevents:

* the page computes or labels the field wrongly: at three current splits the strongest value, its
  place and its position must be the expected ones, and the colour drawn there must be the colour
  the scale gives that value, whose top is the target's own strongest value;
* the target is shown strongest somewhere else: at an even split the place named must be the target;
* the opening and the beat drift apart: a split chosen in one must show in the other, and the spot
  must move toward the pair that gets less;
* the opening's welcome does not swing to both sides, does not come to rest in the middle, keeps
  going after the visitor's first input, or runs with reduced motion;
* a turn of the wheel, a flick of a trackpad or a key does not land exactly on the next bay of the
  home page or of the lessons, skips one, or leaves a bay taller than the window before its end; a
  page left between two bays stays there; the bays take the keys from a slider; or the rail at the
  side shows another bay than the page's, or goes to another than the mark says;
* the story shows another picture than the step the page stands at, or two at once, or a step's
  button does nothing;
* the story's film moves while the page still does, runs the wrong way, goes blank, shows other
  pixels than its file holds, does not rest on the crisp still at a step, loads before the section
  comes into view or where the stills should stand (a phone, reduced motion), or a still does not
  match its stop in the film;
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
for (const name of ['drawElements', 'drawArrays']) {
  const real = WebGL2RenderingContext.prototype[name];
  WebGL2RenderingContext.prototype[name] = function (...a) { window.draws++; return real.apply(this, a); };
}
for (const name of ['putImageData', 'fillRect', 'drawImage']) {
  const real = CanvasRenderingContext2D.prototype[name];
  CanvasRenderingContext2D.prototype[name] = function (...a) { window.draws++; return real.apply(this, a); };
}
"""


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
            self.context.route(re.compile(r"^(?!http://127\.0\.0\.1[:/])"), lambda route: route.abort())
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
        for area in ("#opening", "#beat"):
            for pair, current in (("blue", 1 + split), ("yellow", 1 - split)):
                home.expect(f"{name}: {area} {pair} pair", home.text(f"{area} [data-names={pair}]"), "–".join(head["pairs"][pair]))
                home.expect(f"{name}: {area} {pair} current", home.text(f"{area} [data-current={pair}]"), f"{current:.1f} mA")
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
    back to the middle, which the beat below shares; the slider stops it where the visitor puts it."""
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
        values = (float(page.locator("#split-face").input_value()), -float(page.locator("#split-above").input_value()))
        if values != (want, want) or len(set(after)) > 1:
            home.faults.append(f"after {interrupt} during the welcome the sliders stand at {values}, then move through {sorted(set(after))}; expected {want}")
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


# At one point: each bracket's two ends, and the same levels read off the drawn waves themselves, in px
# above their zero line: the fast wave's highest crest, the envelope's lowest and highest level.
BRACKETS = """() => { const box = (s) => document.querySelector(s).getBoundingClientRect();
  const path = (n) => document.querySelector(`[data-trace=${n}]`);
  const levels = (n) => { const zero = path(n).closest('.traces__plot').querySelector('.traces__zero').getBoundingClientRect().bottom;
    const m = path(n).getScreenCTM();
    return path(n).getAttribute('d').split(/(?=M)/)[0].split(/[ML]/).filter(Boolean).map((p) => zero - (m.d * p.split(' ')[1] + m.f)); };
  const zero = box('.traces__zero').bottom, top = box('.traces__peak'), ti = box('.traces__swing');
  const line = (n) => zero - box(`.traces__line--${n}`).bottom;
  return { lines: [line('low'), line('high')], peak: [zero - top.bottom, zero - top.top], ti: [zero - ti.bottom, zero - ti.top],
    fast: Math.max(...levels('fast')), low: Math.min(...levels('envelope')), high: Math.max(...levels('envelope')) }; }"""


def check_sizes(home: Home, where: str, blue: float, yellow: float, swing: float, peak: float) -> None:
    """Along one direction the two fields add up to the peak, and TI_max is that peak less the trough,
    twice the weaker field (tests/test_site_demo.py holds the numbers to tit.calc).
    Each bracket and dashed line meets the wave it measures, and the envelope the fast wave's crests."""
    if abs(swing - 2 * min(blue, yellow)) > 0.016 or abs(peak - blue - yellow) > 0.016 or peak < swing - 0.011:
        home.faults.append(f"{where}: TI_max {swing} and the peak {peak} do not fit fields of {blue} and {yellow} V/m")
    px = home.page.evaluate(BRACKETS)
    for what, got, want in (
        ("the peak's bracket", px["peak"], (0, px["fast"])),
        ("TI_max's bracket", px["ti"], (px["low"], px["high"])),
        ("the dashed lines", px["lines"], (px["low"], px["high"])),
        ("the envelope's top", (px["high"],), (px["fast"],)),
    ):
        if max(abs(a - b) for a, b in zip(got, want)) > 1.1:
            home.faults.append(f"{where}: {what} at {got} px, the wave at {want}")
    if abs((px["ti"][1] - px["ti"][0]) * peak - px["peak"][1] * swing) > 72 * 0.011 + peak:
        home.faults.append(f"{where}: the brackets {px['ti']} and {px['peak']} px do not have the sizes {swing} and {peak} V/m")


def check_beat(home: Home, opening: dict) -> None:
    """Near a pair that pair's field is the larger one and the swing is small; between them it is large."""
    page = home.page
    page.locator("#beat .beat__map").scroll_into_view_if_needed()
    number = lambda name: float(re.search(r"[\d.]+", home.text(f"[data-says={name}]"))[0])  # noqa: E731
    at = lambda s: page.locator(s).evaluate_all("es => es.map(e => [parseFloat(e.style.left), parseFloat(e.style.top)])")  # noqa: E731
    spot = lambda: at(".beat__point")[0]  # noqa: E731
    for target in TARGETS:
        seen = {}
        for label in ("Near the blue pair", "Strongest beat", "Near the yellow pair"):
            page.get_by_role("button", name=label).click()
            settle(page)
            blue, yellow, swing, peak = (number(n) for n in ("blue", "yellow", "sum", "peak"))
            seen[label] = (blue, yellow, swing)
            check_sizes(home, f"{target}, {label}", blue, yellow, swing, peak)
        (b1, y1, s1), (_, _, s2), (b3, y3, s3) = seen.values()
        if not (b1 > 1.5 * y1 and y3 > 1.5 * b3 and s2 > max(s1, s3)):
            home.faults.append(f"{target}: the three points do not show what the text says: {seen}")
        # The spot moves toward the pair that gets less: in % of the slice, nearer that pair's middle.
        page.get_by_role("button", name="Strongest beat").click()
        middles = [[sum(c) / 2 for c in zip(*at(f"#beat .slice-electrode--{k}"))] for k in "ab"]
        far = {}
        for value in (-0.6, 0.6):  # blue gets 0.4 mA, then yellow does
            slide(page, "#split-above", value)
            settle(page)
            far[value] = [((spot()[0] - m[0]) ** 2 + (spot()[1] - m[1]) ** 2) ** 0.5 for m in middles]
            home.expect("the split chosen in the beat, in the opening", float(page.locator("#split-face").input_value()), -value)
        if not (far[-0.6][0] < far[0.6][0] and far[0.6][1] < far[-0.6][1]):
            home.faults.append(f"{target}: the spot does not move toward the pair that gets less: {far}")
        slide(page, "#split-above", 0)
    # Anywhere on the slice, at any split.
    area, seen = page.locator("#beat canvas").bounding_box(), set()
    for value in (0, -0.6, 0.6):
        slide(page, "#split-above", value)
        for x in range(2, 9):
            for y in range(1, 10):
                page.locator("#beat canvas").click(position={"x": area["width"] * x / 10, "y": area["height"] * y / 10})
                got = tuple(number(n) for n in ("blue", "yellow", "sum", "peak"))
                seen.add((value, *spot()))
                check_sizes(home, f"at {x / 10}, {y / 10} of the slice, split {value}", *got)
    if len(seen) < 60:
        home.faults.append(f"only {len(seen)} points of the slice were read")
    slide(page, "#split-above", 0)
    page.get_by_role("button", name="Strongest beat").click()
    before = spot()
    page.locator("#beat canvas").focus()
    for _ in range(3):
        page.keyboard.press("ArrowLeft")
    if not spot() < before:
        home.faults.append("the arrow keys do not move the point")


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
})"""
# The film's header, read here from the file the page names, independently of the page's own player.
READ_FILM = """async () => { const bytes = await (await fetch(document.getElementById('story').dataset.film)).arrayBuffer();
    const n = new DataView(bytes).getUint32(0, true);
    window.storyFilm = JSON.parse(new TextDecoder().decode(new Uint8Array(bytes, 4, n)));
    window.storyBytes = bytes; window.storyStart = 4 + n; return storyFilm; }"""
# The film as it plays: the mean difference, of 255, between its canvas and the file's frames at the
# position it names, mixed by their weights (a triangle 4 frames to each side, narrower within 3 frames
# of a stop, down to 1), in premultiplied colour (what the canvas holds), over
# every 7th pixel; null while no film shows.
FILM_PIXELS = """async () => {
  const film = document.querySelector('.story__film');
  const at = Number(film.dataset.frame);
  if (getComputedStyle(film).opacity !== '1' || storyFilm.stops.some((s) => Math.abs(s - at) < 1)) return null;
  const f = film.getContext('2d').getImageData(0, 0, film.width, film.height).data;
  const { sizes } = storyFilm;
  const pixels = async (i) => {
    const from = storyStart + sizes.slice(0, i).reduce((a, b) => a + b, 0);
    const frame = await createImageBitmap(new Blob([new Uint8Array(storyBytes, from, sizes[i])], { type: 'image/webp' }));
    // As the page draws it: on a canvas of the stills' size.
    const { width, height } = document.querySelector('.story__film');
    const pen = new OffscreenCanvas(width, height).getContext('2d');
    pen.imageSmoothingQuality = 'high';
    pen.drawImage(frame, 0, 0, width, height);
    return pen.getImageData(0, 0, width, height).data;
  };
  const reach = 1 + Math.min(3, ...storyFilm.stops.map((s) => Math.abs(s - at)));
  const mix = [];
  for (let i = 0; i < sizes.length; i++) if (Math.abs(i - at) < reach) mix.push([await pixels(i), 1 - Math.abs(i - at) / reach]);
  const all = mix.reduce((s, [, w]) => s + w, 0);
  let [sum, count] = [0, 0];
  for (let p = 0; p < f.length; p += 28) {
    for (let c = 0; c < 4; c++) {
      const one = (x) => (c === 3 ? x[p + 3] : (x[p + c] * x[p + 3]) / 255);
      sum += Math.abs(mix.reduce((s, [x, w]) => s + (w / all) * one(x), 0) - one(f));
      count++;
    }
  }
  return sum / count;
}"""
# Every frame of the screen until the page stands at a step with its still shown: where the page is,
# the film's frame, and whether a picture shows (a still that has loaded, or the film drawn on).
WATCH = """async ([i, ms]) => {
  const film = document.querySelector('.story__film');
  const stills = [...document.querySelectorAll('.story__pictures img')];
  const shows = (e) => getComputedStyle(e).opacity === '1';
  const seen = [];
  const end = performance.now() + ms;
  while (performance.now() < end) {
    await new Promise(requestAnimationFrame);
    const rest = stills.findIndex((e) => shows(e) && e.complete && e.naturalWidth);
    seen.push([Math.round(scrollY), Number(film.dataset.frame), rest >= 0 || shows(film)]);
    if (rest === i && !shows(film) && document.documentElement.dataset.at === String(i + 1)) break;
  }
  return seen;
}"""
# The bays: for each the first and the last scroll position, and where the page is.
BAYS = """() => { const top = document.querySelector('.site-header').offsetHeight, most = document.documentElement.scrollHeight - innerHeight;
  const starts = [...document.querySelectorAll('[data-bay]')].map((e) => Math.min(Math.round(e.getBoundingClientRect().top + scrollY - top), most));
  return { y: scrollY, room: innerHeight - top, bays: starts.map((s, i) => [s, i + 1 < starts.length ? Math.max(s, starts[i + 1] - innerHeight + top) : most]) }; }"""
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


def check_story(home: Home, scrolls: bool) -> None:
    """Every step shows its own picture and no other. On a wide page the film plays from one
    step to the next once the page has landed, and rests on the step's still, and a button scrolls; on a phone and with
    reduced motion a button switches, and the film never loads."""
    page = home.page
    steps = page.locator(".story__steps > li")
    count = steps.count()
    home.expect("the story's steps and pictures", page.locator(".story__pictures img").count(), count)
    if scrolls:
        page.wait_for_function("document.readyState === 'complete'")
        settle(page)
        page.wait_for_timeout(500)  # the point is that nothing loads yet
        if home.loaded("story-film.bin"):
            home.faults.append("the story's film loads before the section is near")
    page.locator("#story").scroll_into_view_if_needed()
    if scrolls:
        page.wait_for_selector("#story.has-film", timeout=60_000)
        film = page.evaluate(READ_FILM)

    def arrive(i: int, how: str, **more) -> None:
        one = [k == i for k in range(count)]
        colors = i + 1 in SCALES.get("story", {}).get("steps", [])  # the scale stands over these steps only
        want = {"shown": i, "hidden": [not v for v in one], "pressed": one, "scale": colors, **more}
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

    if scrolls:
        page.mouse.move(5, 300)
        steps.nth(0).evaluate("(li) => li.scrollIntoView({ block: 'start', behavior: 'instant' })")
        arrive(0, "where the page lands", pinned=True)

        def cross(how: str, go, i: int, j: int) -> None:
            page.evaluate(STANDS)
            go()
            seen = page.evaluate(WATCH, [j, 60_000])
            arrive(j, how, pinned=True)
            frames = [f for _, f, _ in seen]
            way = 1 if j > i else -1
            if frames != sorted(frames, reverse=way < 0):
                home.faults.append(f"{how}: the film does not run one way from step {i + 1} to {j + 1}: {frames}")
            # Half a pixel is left of the way when the page slows down into the bay.
            early = [f for y, f, _ in seen if abs(y - seen[-1][0]) > 8 and abs(f - film["stops"][i]) > 0.001]
            if early:
                home.faults.append(f"{how}: the film moves {len(early)} frames of the screen before the page has landed")
            if blank := sum(not shown for *_, shown in seen):
                home.faults.append(f"{how}: no picture in {blank} of {len(seen)} frames of the screen")
            if len(set(frames)) < 4:
                home.faults.append(f"{how}: the film does not play from step {i + 1} to {j + 1}: {sorted(set(frames))}")

        for i in range(count - 1):
            cross(f"a turn from step {i + 1}", lambda: page.mouse.wheel(0, 120), i, i + 1)
        for i in range(count - 1, 0, -1):
            cross(f"a turn back from step {i + 1}", lambda: page.mouse.wheel(0, -120), i, i - 1)
        cross("a jump", lambda: steps.nth(count - 1).evaluate("(li) => li.scrollIntoView({ block: 'start', behavior: 'instant' })"), 0, count - 1)
        # The pixels of the film on its way back.
        steps.nth(0).evaluate("(li) => li.scrollIntoView({ block: 'start', behavior: 'instant' })")
        page.wait_for_function("!storyFilm.stops.some((s) => Math.abs(s - document.querySelector('.story__film').dataset.frame) < 2)", timeout=30_000)
        apart = page.evaluate(FILM_PIXELS)
        if apart is None or apart > 2:  # WebP decoders agree to the bit; 2 of 255 is the canvas's rounding, up to 8 times over
            home.faults.append(f"on its way the film's picture differs from the file's frames by {apart} of 255")
        arrive(0, "after a jump back")
    for i in (*range(count - 1, -1, -1), count - 1):
        steps.nth(i).locator("button").click()
        arrive(i, "pressed")
    if home.page.viewport_size["width"] < 900:
        home.expect("the texts open on a phone", page.evaluate(STORY)["texts"], 1)
    if not scrolls:
        page.wait_for_timeout(500)  # the point is that nothing loads
        if home.loaded("story-film.bin") or page.locator("#story.has-film").count():
            home.faults.append("the story's film loads where the stills should stand")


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
    film: story ? url(document.getElementById('story').dataset.film) : null };
})"""
# The diagram's pictures: the name of each (a film is named by its film) and the scale beside it.
PICTURES = """() => [...document.querySelectorAll('.pipeline__pictures img')].map((i) => ({
  name: (i.dataset.film || i.getAttribute('src')).split('/').pop().replace(/[.]webp$/, ''),
  scale: i.closest('.pipeline__scaled')?.querySelector('[data-scale]')?.dataset.scale ?? null }))"""
GROUND = 8  # px round a scale where its picture shows nothing either


def scale_faults(scales: list[dict]) -> list[str]:
    """What is wrong with these scales (SCALE_READ): numbers other than scales.json's, a box outside
    its picture's place, a scale that shows while its picture in the diagram does not or the other way,
    or a scale over anything but the picture's ground (ground_faults)."""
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
            faults.extend(ground_faults(s))
    return faults


@functools.cache
def ground(url: str, colors: tuple[int, ...] = ()):
    """Where any frame of the picture or film at `url` draws (the largest alpha of each pixel over its
    frames), as a Pillow image. From the story's film only the frames of the steps in `colors` (1-based)
    count, with a twentieth of the way on either side of the switch halfway to a step: the scale may
    stand there."""
    from urllib.request import urlopen

    from PIL import Image, ImageChops, ImageSequence

    raw = urlopen(url).read()
    if url.split("?")[0].endswith(".bin"):  # story-film.bin, as film.js reads it
        n = int.from_bytes(raw[:4], "little")
        head, at, shown = json.loads(raw[4 : 4 + n]), 4 + n, []
        stops = head["stops"]
        for k, size in enumerate(head["sizes"]):
            i = max(j for j, stop in enumerate(stops) if stop <= k)  # on the way from step i + 1 to step i + 2
            u = (k - stops[i]) / (stops[i + 1] - stops[i]) if i + 1 < len(stops) else 0
            if (u <= 0.55 and i + 1 in colors) or (u >= 0.45 and i + 2 in colors):
                shown.append(Image.open(io.BytesIO(raw[at : at + size])))
            at += size
    else:
        shown = ImageSequence.Iterator(Image.open(io.BytesIO(raw)))
    drawn = None
    for frame in shown:
        alpha = frame.convert("RGBA").getchannel("A")
        drawn = alpha if drawn is None else ImageChops.lighter(drawn, alpha)
    return drawn


def ground_faults(s: dict) -> list[str]:
    """Under a scale and GROUND px round it, its picture shows only ground (alpha 0) in every frame
    that can stand there: the scale never covers the head, its electrodes or its field."""
    x0, y0, x1, y1 = s["within"]
    left, top, right, bottom = s["box"]
    colors = tuple(SCALES.get("story", {}).get("steps", []))
    for url in [*s["files"], *([s["film"]] if s["film"] else [])]:
        drawn = ground(url, colors if url == s["film"] else ())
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
    home.faults.extend(scale_faults(page.evaluate(SCALE_READ)))
    if not steps:
        return
    for step in ("flex", "ex"):
        page.locator(f'[data-part="{step}"]').first.click()
        page.wait_for_selector(f'[data-detail="{step}"] img[data-show="out"].is-shown', timeout=20_000)
        settle(page)  # the scale's opacity follows the picture's in the same frame
        shown = [s for s in page.evaluate(SCALE_READ) if s["name"] == step]
        if not shown or not shown[0]["laid"] or shown[0]["opacity"] != 1:
            home.faults.append(f"the {step} step shows its Out picture without its scale: {shown}")
        home.faults.extend(f for f in scale_faults(shown) if f not in home.faults)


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


def check_film_stills(site: Path) -> list[str]:
    """Each still is its stop in the film: both transparent, laid on the dark page and on white, the
    still scaled to the film's size, at most 3 of 255 apart on average over what the frame draws on
    each. A still with a ground baked in differs on one of the two."""
    from PIL import Image, ImageChops

    path = site / "assets" / "demo" / "story-film.bin"
    if not path.is_file():
        return [f"{path.relative_to(site)} is missing: the story has no film"]
    raw = path.read_bytes()
    size = int.from_bytes(raw[:4], "little")
    film = json.loads(raw[4 : 4 + size])
    starts = [4 + size]
    for s in film["sizes"]:
        starts.append(starts[-1] + s)
    faults = []
    if starts[-1] != len(raw) or size % 4:
        faults.append(f"story-film.bin holds {len(raw)} bytes, its header accounts for {starts[-1]}")
    stills = sorted((site / "assets" / "imgs" / "home").glob("story-[1-9]-*.webp"))
    if len(film["stops"]) != len(stills):
        return [*faults, f"the film has {len(film['stops'])} stops for {len(stills)} stills"]
    for still_path, stop in zip(stills, film["stops"]):
        frame = Image.open(io.BytesIO(raw[starts[stop] : starts[stop + 1]])).convert("RGBA")
        still = Image.open(still_path).convert("RGBA").resize(frame.size, Image.LANCZOS)
        subject = frame.getchannel("A").point(lambda a: 255 if a else 0)
        if not subject.getbbox():
            faults.append(f"frame {stop} of the film is empty")
            continue
        shown = subject.histogram()[255]
        for page, colour in (("dark", (0x16, 0x18, 0x1C)), ("light", (255, 255, 255))):
            ground = Image.new("RGBA", frame.size, (*colour, 255))
            on = lambda im, ground=ground: Image.alpha_composite(ground, im).convert("RGB")
            apart = ImageChops.difference(on(frame), on(still)).convert("L")
            mean = sum(v * n for v, n in enumerate(ImageChops.multiply(apart, subject).histogram())) / shown
            if mean > 3:
                faults.append(f"on the {page} page {still_path.name} differs from frame {stop} of the film by {mean:.1f} of 255 over the subject")
    return faults


def check_rest(home: Home) -> None:
    """Nothing draws while nobody touches the page: after the welcome, and in the story's film."""
    page = home.page
    page.wait_for_selector("html[data-opening=rest]", timeout=120_000)
    settle(page)
    for where in ("the opening", "the story's film"):
        if where != "the opening":
            page.locator("#story").scroll_into_view_if_needed()
            page.wait_for_selector("#story.has-film", timeout=60_000)
            page.evaluate(READ_FILM)
            page.locator(".story__steps > li").nth(1).evaluate("(li) => li.scrollIntoView({ block: 'start', behavior: 'instant' })")
            page.evaluate(WATCH, [1, 60_000])
            settle(page)
        before = page.evaluate("window.draws")
        page.wait_for_timeout(2000)  # the point is that nothing happens
        drawn = page.evaluate("window.draws") - before
        if not before or drawn:
            home.faults.append(f"{where} at rest drew {drawn} times in 2 s ({before} before)")


def check_missing(home: Home, without: str, expected: dict) -> None:
    """The page without WebGL2 or JavaScript: the picture stays, and no control is dead."""
    home.page.wait_for_timeout(800)
    shown = lambda s: home.page.locator(s).first.is_visible()  # noqa: E731
    scripted = without != "JavaScript"
    for selector, wanted in (
        (".scene__still", True),
        ("#split-face", False),
        ("#opening .choices", False),
        ("#beat .beat__split", scripted),
        ("#search .plot__still", True),  # until the search has run
        ("#search .search__bar", scripted),
        (".story__pictures > .scale", False),  # the story's first step shows the scan
    ):
        if shown(selector) != wanted:
            home.faults.append(f"without {without}, {selector} is {'hidden' if wanted else 'shown'}")
    if not scripted:
        want = expected["targets"]["thalamus"]
        scores(home, "the best montage written in index.md", want["best"], want)


def main(site: Path) -> int:
    from playwright.sync_api import sync_playwright

    expected = json.loads((DEMO / "expected.json").read_text())
    faults: list[str] = []
    server = check_pages.serve(site, slow={})
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1", *SOFTWARE])

        def run(name: str, steps, engine=None, **context) -> None:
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
        run("beat", lambda h: check_beat(h, opening))
        run("welcome", check_welcome, script=SAMPLE_SPLIT, reduced_motion="no-preference")
        run("welcome, a scroll", lambda h: check_welcome(h, "a scroll"), script=SAMPLE_SPLIT, reduced_motion="no-preference")
        run("welcome, the slider", lambda h: check_welcome(h, "the slider"), script=SAMPLE_SPLIT, reduced_motion="no-preference")
        run("welcome, reduced motion", lambda h: check_welcome(h, "reduced motion"), script=SAMPLE_SPLIT)
        for width, height in ((1288, 678), (1440, 900), (1920, 1080)):
            run(f"bays, {width}x{height}", check_bays, width=width, height=height, reduced_motion="no-preference")
            run(f"bays of the lessons, {width}x{height}", lambda h: check_bays(h, "learn/"), width=width, height=height, reduced_motion="no-preference")
        run("story, scrolled", lambda h: check_story(h, True), width=1288, height=678, reduced_motion="no-preference")
        run("story, reduced motion", lambda h: check_story(h, False))
        run("story, phone", lambda h: check_story(h, False), width=390, reduced_motion="no-preference")
        run("search", lambda h: check_search(h, expected, header("search.bin")), script=COUNT_WORKERS, reduced_motion="no-preference")
        for width, height in ((1288, 678), (390, 844)):  # the owner's window, and a phone
            run(f"search, before the press, {width}x{height}", check_search_clear, width=width, height=height)
        run("search, Save-Data", lambda h: check_search_waits(h, "Save-Data", expected), script=[SAVE_DATA, COUNT_WORKERS], reduced_motion="no-preference")
        run("search, reduced motion", lambda h: check_search_waits(h, "reduced motion", expected))
        run("search, no file", lambda h: check_search_waits(h, "no file", expected), abort="**/search.bin*", reduced_motion="no-preference")
        run("at rest", check_rest, script=COUNT_DRAWS, reduced_motion="no-preference")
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
        try:
            webkit = p.webkit.launch()
        except Exception as missing:  # the workflow installs Chromium alone
            why = str(missing).splitlines()[0].split(" at /")[0][:90]
            print(f"target row, WebKit: not run, {why}\ndiagram's words, WebKit: not run", flush=True)
        else:
            run("target row, WebKit", check_row, engine=webkit, width=1288, height=678, local_only=True)
            run("diagram's words, WebKit", check_diagram, engine=webkit, local_only=True)
            webkit.close()
        browser.close()
    server.close()
    mine = check_film_stills(site)
    print(f"film stills: {'clean' if not mine else f'{len(mine)} faults'}")
    faults.extend(f"film stills: {f}" for f in mine)
    for f in faults:
        print("FAULT", f)
    print(f"Home page: {len(faults)} faults.")
    return 1 if faults else 0


if __name__ == "__main__":
    if len(sys.argv) != 2 or not (Path(sys.argv[1]) / "index.html").is_file():
        print("usage: check_home.py <built site>")
        sys.exit(2)
    try:
        import playwright  # noqa: F401
        from PIL import Image  # noqa: F401
    except ImportError as missing:
        print(f"cannot check: {missing.name} is missing (pip install -r docs/tests/requirements.txt)")
        sys.exit(2)
    sys.exit(main(Path(sys.argv[1])))
