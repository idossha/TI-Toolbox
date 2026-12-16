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
* the story shows another picture than the step in the middle of the window, or two at once, or a
  step's button does nothing;
* the story's film shows another frame than the scroll asks for (halfway between two steps it must
  be halfway between their stops, pixel for pixel what the file holds), steps or runs backward,
  goes blank in a jump, does not rest on the crisp still at a step, loads before the section comes
  into view or where the stills should stand (a phone, reduced motion), or a still does not match
  its stop in the film;
* the search finds another best montage or other scores than the toolbox's formula does, starts
  before its plot is in view, does not start by itself when it is, starts twice, leaves the plot
  empty while it loads, animates with reduced motion, or runs with Save-Data before anyone asks;
  where its file cannot load the still pictures come back;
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
import io
import json
import math
import re
import sys
import zlib
from pathlib import Path

import check_pages

DEMO = Path(__file__).parents[1] / "assets" / "demo"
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
            **{k: v for k, v in context.items() if k not in ("script", "abort")},
        )
        self.page = self.context.new_page()
        for script in [context["script"]] if isinstance(context.get("script"), str) else context.get("script", []):
            self.page.add_init_script(script)
        if "abort" in context:  # a file that cannot load; ERR_ABORTED is not a fault of the page
            self.page.route(context["abort"], lambda route: route.abort("aborted"))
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
        home.expect(f"{name}: place", home.text("[data-place]"), f"{place}, strongest on this cut")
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
        page.get_by_role("button", name="Back to the strongest point").click() if page.locator("[data-strongest]").is_visible() else None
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
    page.get_by_role("button", name="Back to the strongest point").click()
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


def check_beat(home: Home, opening: dict) -> None:
    """Near a pair that pair's field is the larger one and the swing is small; between them it is large."""
    page = home.page
    page.locator("#beat .beat__map").scroll_into_view_if_needed()
    number = lambda name: float(re.search(r"[\d.]+", home.text(f"[data-says={name}]"))[0])  # noqa: E731
    at = lambda s: page.locator(s).evaluate_all("es => es.map(e => [parseFloat(e.style.left), parseFloat(e.style.top)])")  # noqa: E731
    spot = lambda: at(".beat__point")[0]  # noqa: E731
    for target in TARGETS:
        seen = {}
        for label in ("Near the blue pair", "Where they meet", "Near the yellow pair"):
            page.get_by_role("button", name=label).click()
            settle(page)
            blue, yellow, swing = (number(n) for n in ("blue", "yellow", "sum"))
            seen[label] = (blue, yellow, swing)
            if abs(swing - 2 * min(blue, yellow)) > 0.021:  # each number is rounded to 0.01
                home.faults.append(f"{target}, {label}: swings by {swing}, but the weaker field is {min(blue, yellow)}")
        (b1, y1, s1), (_, _, s2), (b3, y3, s3) = seen.values()
        if not (b1 > 1.5 * y1 and y3 > 1.5 * b3 and s2 > max(s1, s3)):
            home.faults.append(f"{target}: the three points do not show what the text says: {seen}")
        # The spot moves toward the pair that gets less: in % of the slice, nearer that pair's middle.
        page.get_by_role("button", name="Where they meet").click()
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
    empty = root.querySelector('.plot__empty'), stills = [...root.querySelectorAll('.plot__still, .slice__still')],
    slice = root.querySelector('.slice canvas');
  window.said = []; window.saidAt = []; window.blank = []; window.loading = []; window.early = 0; window.framesAt = [];
  const frame = (t) => { framesAt.push(t); requestAnimationFrame(frame); };
  requestAnimationFrame(frame);
  const look = () => {
    if (root.classList.contains('has-dots') && !root.dataset.done && matchMedia('(prefers-reduced-motion: reduce)').matches) early++;
    // The plot shows the still cloud, the dots, or a sentence saying what is coming.
    if (!(stills[0].offsetHeight || root.classList.contains('has-dots') || (empty.offsetHeight && empty.textContent.trim()))) blank.push(s.textContent);
    // The result shows the still slice, or the scan in the middle of its canvas.
    if (slice.offsetHeight && !slice.getContext('2d').getImageData(slice.width / 2, slice.height / 2, 1, 1).data[3]) blank.push('the slice: ' + s.textContent);
  };
  new MutationObserver(() => {
    said.push(s.textContent);
    saidAt.push(performance.now());
    if (s.textContent.startsWith('Loading')) loading.push(stills.every((e) => e.offsetHeight > 0));
  }).observe(s, { childList: true });
  new MutationObserver(look).observe(root, { attributes: true, subtree: true, childList: true, characterData: true }); }"""


def check_search(home: Home, expected: dict, search: dict) -> None:
    """The first search starts by itself once its plot is in view, and not before; the button runs
    it again; choosing a target runs that one."""
    page = home.page
    page.wait_for_function("document.readyState === 'complete'")
    settle(page)
    page.evaluate(SEARCH_WATCH)
    # Less than half of the plot in view: too early.
    page.locator("#search .plot__area").evaluate("""e => { const r = e.getBoundingClientRect();
        scrollBy({ top: r.top + 0.4 * r.height - innerHeight, behavior: 'instant' }); }""")
    settle(page)
    page.wait_for_timeout(500)  # the point is that nothing starts
    if home.loaded("search.bin") or page.evaluate("window.workers"):
        home.faults.append("the search loads or starts before its plot is in view")
    if not page.locator(".plot__still").is_visible():
        home.faults.append("before the search the plot does not show its still picture")
    for target in sorted(search["targets"], key=lambda t: t != "thalamus"):  # the one chosen at first
        want = expected["targets"][target]
        page.evaluate("window.said = []; window.saidAt = []")
        if target == "thalamus":  # by itself, as the plot comes into view
            page.locator("#search .plot__area").evaluate("e => e.scrollIntoView({ block: 'center', behavior: 'instant' })")
        else:  # choosing a target is asking for its search
            page.locator(f"#search input[value={target}]").evaluate("e => e.click()")
        page.wait_for_selector(f"#search[data-done={target}]", timeout=90_000)
        said, at, frames = page.evaluate("[said, saidAt, framesAt]")
        counts = [int(t.split()[0].replace(",", "")) for t in said if t.endswith(" montages")]
        # The dots arrive over 1.8 s however fast they are scored, and the count changes with every frame:
        # a busy machine draws few.
        grew = [t for t, text in zip(at, said) if text.endswith(" montages") or text.startswith("Scored")]
        drawn = sum(grew[0] <= t <= grew[-1] for t in frames)
        if len(set(counts)) < max(2, min(5, drawn // 2)) or counts != sorted(counts) or grew[-1] - grew[0] < 1500:
            home.faults.append(f"{target}: the count does not grow in view over 1.5 s, or starts again: {counts} in {grew[-1] - grew[0]:.0f} ms, {drawn} frames")
        if not home.text("[data-status]").startswith("Scored in "):
            home.faults.append(f"{target}: the status says {home.text('[data-status]')!r}")
        scores(home, f"{target}, best", want["best"], want)
        if target == "thalamus":
            loading, blank = page.evaluate("[loading, blank]")
            if not loading or not all(loading):
                home.faults.append(f"the still pictures do not stand while the search loads: {loading}")
            if blank:
                home.faults.append(f"the plot stands empty while the status says {blank[:3]}")
            home.expect("the searches after the plot came into view", page.evaluate("window.workers"), 1)
            home.expect("loads of the search's file", home.loaded("search.bin"), 1)
            home.expect("the button after the search", home.text("[data-run]"), "Watch it again")
            page.evaluate("window.said = []")
            page.locator("[data-run]").click()
            page.wait_for_selector("#search:not([data-done])")
            page.wait_for_selector("#search[data-done=thalamus]", timeout=90_000)
            home.expect("the searches after the button", page.evaluate("window.workers"), 2)


def check_search_waits(home: Home, how: str, expected: dict) -> None:
    """With Save-Data the stills stand until the button; with reduced motion the cloud comes whole;
    where the file cannot load the stills come back with a sentence."""
    page = home.page
    page.wait_for_function("document.readyState === 'complete'")
    page.evaluate(SEARCH_WATCH)
    page.locator("#search .plot__area").evaluate("e => e.scrollIntoView({ block: 'center', behavior: 'instant' })")
    if how == "Save-Data":
        settle(page)
        page.wait_for_timeout(1500)  # the point is that nothing starts
        if home.loaded("search.bin") or not page.locator(".plot__still").is_visible():
            home.faults.append("with Save-Data the search starts by itself, or the still pictures go")
        if page.evaluate("blank"):
            home.faults.append("with Save-Data the plot stands empty")
        page.locator("[data-run]").click()
        page.wait_for_selector("#search[data-done=thalamus]", timeout=90_000)
    elif how == "reduced motion":
        page.wait_for_selector("#search[data-done=thalamus]", timeout=90_000)
        if page.evaluate("early"):
            home.faults.append("with reduced motion the cloud grows instead of standing there whole")
    else:  # the file cannot load
        page.wait_for_function("document.querySelector('[data-status]').textContent.includes('could not load')", timeout=30_000)
        if not page.locator(".plot__still").is_visible() or not page.locator(".slice__still").is_visible():
            home.faults.append("where the search cannot load its still pictures do not come back")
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
})"""
# Scrolls so that the middle of the window below the header lies at a share `f` of the way from a
# step's middle to the next one's, and returns the frame the film must show there: the same share of
# the way from the one stop to the other wherever the film plays symmetrically, which is halfway.
BETWEEN = """(li, f) => { const c = (e) => { const r = e.getBoundingClientRect(); return (r.top + r.bottom) / 2; };
    const line = (innerHeight + document.querySelector('.site-header').offsetHeight) / 2;
    const next = li.nextElementSibling;
    scrollBy({ top: (next ? c(li) + f * (c(next) - c(li)) : c(li)) - line, behavior: 'instant' });
    const film = window.storyFilm; if (!film) return null;
    const k = [...li.parentNode.children].indexOf(li);
    return film.stops[k] + f * ((film.stops[k + 1] ?? film.stops[k]) - film.stops[k]); }"""
# The film's header, read here from the file the page names, independently of the page's own player.
READ_FILM = """async () => { const bytes = await (await fetch(document.getElementById('story').dataset.film)).arrayBuffer();
    const n = new DataView(bytes).getUint32(0, true);
    window.storyFilm = JSON.parse(new TextDecoder().decode(new Uint8Array(bytes, 4, n)));
    window.storyBytes = bytes; window.storyStart = 4 + n; return storyFilm; }"""
# Mean difference, of 255, between the film's canvas and the file's frames at a position mixed by
# their weights, in premultiplied colour (what the canvas holds), over every 7th pixel.
FILM_PIXELS = """async (at) => {
  const { sizes, width, height } = storyFilm;
  const pixels = async (i) => {
    const from = storyStart + sizes.slice(0, i).reduce((a, b) => a + b, 0);
    const frame = await createImageBitmap(new Blob([new Uint8Array(storyBytes, from, sizes[i])], { type: 'image/webp' }));
    const pen = new OffscreenCanvas(width, height).getContext('2d');
    pen.drawImage(frame, 0, 0);
    return pen.getImageData(0, 0, width, height).data;
  };
  const i = Math.floor(at), w = at - i;
  const [a, b] = [await pixels(i), w ? await pixels(i + 1) : null];
  const film = document.querySelector('.story__film');
  const f = film.getContext('2d').getImageData(0, 0, film.width, film.height).data;
  let [sum, count] = [0, 0];
  for (let p = 0; p < f.length; p += 28) {
    for (let c = 0; c < 4; c++) {
      const one = (x) => (c === 3 ? x[p + 3] : (x[p + c] * x[p + 3]) / 255);
      sum += Math.abs((1 - w) * one(a) + (b ? w * one(b) : 0) - one(f));
      count++;
    }
  }
  return sum / count;
}"""
# A jump in one go, then every frame until the film shows where it was sent: the picture is never
# blank on the way (a still that has loaded, or the film's canvas with something drawn on it).
JUMP = """async ([li, f]) => {
  const want = BETWEEN_FN(li, f);
  const film = document.querySelector('.story__film');
  const pen = film.getContext('2d');
  const seen = [];
  for (let n = 0; n < 600; n++) {
    await new Promise(requestAnimationFrame);
    const still = [...document.querySelectorAll('.story__pictures img')].some((i) => getComputedStyle(i).opacity === '1' && i.complete && i.naturalWidth);
    const drawn = getComputedStyle(film).opacity === '1' && pen.getImageData(0, 0, film.width, film.height).data.some((v, i) => i % 4 === 3 && v);
    seen.push([still || drawn, Number(film.dataset.frame)]);
    if (drawn && Math.abs(film.dataset.frame - want) < 0.25) break;
  }
  return { want, seen };
}""".replace("BETWEEN_FN", f"({BETWEEN})")


def steady(page) -> float:
    """The frame the film shows once it has caught up with the scroll: the same over two frames."""
    last = None
    for _ in range(300):
        settle(page)
        now = page.evaluate(STORY)
        if now["frame"] == last and now["film"] == 1:
            return last
        last = now["frame"]
        page.wait_for_timeout(50)
    return last


def check_story(home: Home, scrolls: bool) -> None:
    """Every step shows its own picture and no other. On a wide page the scroll plays the film
    between the steps and rests on each step's still, and a button scrolls; on a phone and with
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
        tall = page.locator("#story").evaluate("e => e.offsetHeight")
        if page.viewport_size == {"width": 1288, "height": 678} and tall > 3000:
            home.faults.append(f"the story is {tall} px high at 1288 x 678, more than 3,000")

    def arrive(i: int, how: str, **more) -> None:
        one = [k == i for k in range(count)]
        want = {"shown": i, "hidden": [not v for v in one], "pressed": one, **more}
        for _ in range(100):  # a button's scroll and a picture's change take a moment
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
        for i in range(count):
            steps.nth(i).evaluate(BETWEEN, 0)
            arrive(i, "in the middle of the window", pinned=True)
            if i + 1 == count:
                break
            # Across the way to the next step the frames only go forward, at 8 to 12 px of scroll each.
            frames = []
            for f in (0.3, 0.4, 0.5, 0.6, 0.7):
                want = steps.nth(i).evaluate(BETWEEN, f)
                frames.append(steady(page))
                if f == 0.5:
                    now = page.evaluate(STORY)
                    if now["film"] != 1 or any(now["opacity"]) or abs(now["frame"] - want) > 0.25:
                        home.faults.append(f"halfway from step {i + 1} to {i + 2} the film shows frame {now['frame']} (expected {want}) at opacity {now['film']}, the stills at {now['opacity']}")
                    apart = page.evaluate(FILM_PIXELS, now["frame"])
                    if apart > 2:  # WebP decoders agree to the bit; 2 of 255 is the canvas's rounding
                        home.faults.append(f"halfway from step {i + 1} to {i + 2} the film's picture differs from frame {now['frame']} of the file by {apart:.1f} of 255")
            way = steps.nth(i).evaluate("li => li.nextElementSibling.getBoundingClientRect().top - li.getBoundingClientRect().top")
            per = [(b - a) / (0.1 * way) for a, b in zip(frames, frames[1:])]
            if frames != sorted(frames) or not all(1 / 12 <= p <= 1 / 8 for p in per[1:-1]):
                home.faults.append(f"from step {i + 1} to {i + 2} the frames go {frames}: {[round(1 / p, 1) if p else None for p in per]} px a frame")
        steps.nth(0).evaluate(BETWEEN, 0)
        arrive(0, "after scrolling back")
        jump = page.evaluate(JUMP, [steps.nth(2).element_handle(), 0.5])
        blank = sum(not ok for ok, _ in jump["seen"])
        if blank or abs(jump["seen"][-1][1] - jump["want"]) >= 0.25:
            home.faults.append(f"a jump to halfway from step 3 to 4: blank in {blank} frames, ends on frame {jump['seen'][-1][1]} (expected {jump['want']})")
    for i in (*range(count - 1, -1, -1), count - 1):
        steps.nth(i).locator("button").click()
        arrive(i, "pressed")
    if home.page.viewport_size["width"] < 900:
        home.expect("the texts open on a phone", page.evaluate(STORY)["texts"], 1)
    if not scrolls:
        page.wait_for_timeout(500)  # the point is that nothing loads
        if home.loaded("story-film.bin") or page.locator("#story.has-film").count():
            home.faults.append("the story's film loads where the stills should stand")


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
            frame = page.locator(".story__steps > li").nth(1).evaluate(BETWEEN, 0.5)
            page.wait_for_function(f"Math.abs(document.querySelector('.story__film').dataset.frame - {frame}) < 0.3", timeout=30_000)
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

        def run(name: str, steps, **context) -> None:
            mine: list[str] = []
            home = Home(browser, server, mine, **context)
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
        run("story, scrolled", lambda h: check_story(h, True), width=1288, height=678, reduced_motion="no-preference")
        run("story, reduced motion", lambda h: check_story(h, False))
        run("story, phone", lambda h: check_story(h, False), width=390, reduced_motion="no-preference")
        run("search", lambda h: check_search(h, expected, header("search.bin")), script=COUNT_WORKERS, reduced_motion="no-preference")
        run("search, Save-Data", lambda h: check_search_waits(h, "Save-Data", expected), script=[SAVE_DATA, COUNT_WORKERS], reduced_motion="no-preference")
        run("search, reduced motion", lambda h: check_search_waits(h, "reduced motion", expected))
        run("search, no file", lambda h: check_search_waits(h, "no file", expected), abort="**/search.bin*", reduced_motion="no-preference")
        run("at rest", check_rest, script=COUNT_DRAWS, reduced_motion="no-preference")
        run("no JavaScript", without_script, java_script_enabled=False)
        run("still picture", lambda h: check_still(h, stills["opening"]))
        run("no WebGL2", lambda h: check_missing(h, "WebGL2", expected), script=NO_WEBGL2)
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
