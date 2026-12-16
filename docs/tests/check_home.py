#!/usr/bin/env python3
"""Check the home page's live scenes against the numbers the toolbox gives for the same data.

``docs/assets/demo/expected.json`` is written by ``dev/build_site_demo.py`` from the page's own data
with the toolbox's formula (``tests/test_site_demo.py`` holds that formula to ``tit.calc``). The
faults this prevents:

* the page computes or labels the field wrongly: for each target at three current splits the
  strongest value, its place and its position must be the expected ones, and the colour drawn there
  must be the colour the scale gives that value, whose top is the target's own strongest value;
* a target is shown strongest somewhere else: at an even split the place named must be the target
  itself, or for the insula, a thin ribbon, a place within 3 mm of it that is not called the insula;
* the opening and the beat drift apart: a target or a split chosen in one must show in the other,
  and for every target the spot must move toward the pair that gets less;
* a target whose file failed to load once can never be chosen again;
* the story shows another picture than the step in the middle of the window, or two at once, or a
  step's button does nothing;
* the search finds another best montage or other scores than the toolbox's formula does, or shows
  its answer before anyone has asked;
* a click reads another place than the one under the pointer, or there is no way back;
* text or a still picture goes stale after the data or the scene changes: the numbers written in
  ``index.md`` must be the ones the page computes, and the still must match the first live frame;
* a visitor without WebGL2 or without JavaScript gets an empty hole or a dead control;
* the page keeps drawing while nobody touches it.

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
            viewport={"width": context.pop("width", 1440), "height": 900},
            reduced_motion=context.pop("reduced_motion", "reduce"),
            **{k: v for k, v in context.items() if k != "script"},
        )
        self.page = self.context.new_page()
        if "script" in context:
            self.page.add_init_script(context["script"])
        check_pages.watch(self.page, faults)
        self.page.goto(server.url, wait_until="load")

    def text(self, selector: str) -> str:
        return " ".join((self.page.text_content(selector) or "").split())

    def expect(self, what: str, got, wanted) -> None:
        if got != wanted:
            self.faults.append(f"{what}: the page says {got!r}, expected {wanted!r}")

    def picture(self, selector: str):
        from PIL import Image

        return Image.open(io.BytesIO(self.page.locator(selector).first.screenshot())).convert("RGB")


def settle(page) -> None:
    """Wait until what was asked for is drawn: a scene draws in the next frame, however long that takes."""
    page.evaluate("new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))")


TARGETS = ("thalamus", "hippocampus", "insula")
# The first two requests for one target's file fail: the page's own, when idle, and a visitor's.
TWO_FAIL = """
const real = window.fetch;
window.failed = 0;
window.fetch = (url, ...rest) => String(url).includes('opening-insula') && window.failed < 2
  ? (window.failed++, Promise.reject(new TypeError('planted'))) : real(url, ...rest);
"""


def choose(page, area: str, target: str, pairs: dict) -> None:
    """Chooses a target and waits until its file has come and the scene shows it."""
    page.locator(f"{area} .choices input[value={target}]").evaluate("e => e.click()")
    page.wait_for_function(
        "want => document.querySelector('#opening [data-names=blue]').textContent === want", arg="–".join(pairs["blue"])
    )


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
        choose(page, "#opening", target, head["pairs"])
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
    checked = lambda area: page.locator(f"{area} .choices input:checked").input_value()  # noqa: E731
    for target in ("hippocampus", "insula", "thalamus"):
        choose(page, "#beat", target, opening[target]["pairs"])
        home.expect("the target chosen in the beat, in the opening", checked("#opening"), target)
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
        middles = [[sum(c) / 2 for c in zip(*at(f"#beat .electrode--{k}"))] for k in "ab"]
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


def check_search(home: Home, expected: dict, search: dict) -> None:
    page = home.page
    page.wait_for_selector("#search.is-ready")
    if page.locator(".plot__still").is_visible() or page.locator("#search .plot__area canvas").is_visible():
        home.faults.append("the plot shows the answer before the search has run")
    if not page.locator(".slice__still--input").is_visible() or page.locator("#search dl").evaluate("e => getComputedStyle(e).visibility") != "hidden":
        home.faults.append("before the search the result does not show only what goes in")
    home.expect("before the search", home.text("[data-says=pairs]"), "32 positions, one target")
    for target in sorted(search["targets"], key=lambda t: t != "thalamus"):  # the one chosen at first
        want = expected["targets"][target]
        # Every text the status shows on the way: the count has to be seen growing.
        page.evaluate("""() => { const s = document.querySelector('[data-status]'); window.said = [];
            new MutationObserver(() => said.push(s.textContent)).observe(s, { childList: true }); }""")
        if target == "thalamus":
            page.locator("[data-run]").click()
        else:  # choosing a target is asking for its search
            page.locator(f"#search input[value={target}]").evaluate("e => e.click()")
        page.wait_for_selector(f"#search[data-done={target}]", timeout=90_000)
        counts = [int(t.split()[0].replace(",", "")) for t in page.evaluate("said") if t.endswith(" montages")]
        if len(set(counts)) < 20 or counts != sorted(counts):
            home.faults.append(f"{target}: the count does not grow in view: {counts}")
        if not home.text("[data-status]").startswith("Scored in "):
            home.faults.append(f"{target}: the status says {home.text('[data-status]')!r}")
        scores(home, f"{target}, best", want["best"], want)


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


def check_retry(home: Home, opening: dict) -> None:
    """A target whose file did not come leaves the old one chosen, and comes when chosen again."""
    page = home.page
    page.wait_for_selector("#opening.is-live")
    page.wait_for_function("window.failed === 1")
    page.locator("#opening .choices input[value=insula]").evaluate("e => e.click()")
    page.wait_for_function("window.failed === 2 && document.querySelector('#opening .choices input[value=thalamus]').checked")
    blue = opening["thalamus"]["pairs"]["blue"]
    home.expect("after a failed load, the pair", home.text("#opening [data-names=blue]"), "–".join(blue))
    choose(page, "#opening", "insula", opening["insula"]["pairs"])


STORY = """() => ({
  opacity: [...document.querySelectorAll('.story__pictures img')].map((i) => Math.round(getComputedStyle(i).opacity * 100) / 100),
  hidden: [...document.querySelectorAll('.story__pictures img')].map((i) => i.getAttribute('aria-hidden') === 'true'),
  loaded: [...document.querySelectorAll('.story__pictures img')].map((i) => i.complete && i.naturalWidth > 0),
  pressed: [...document.querySelectorAll('.story__steps button')].map((b) => b.getAttribute('aria-pressed') === 'true'),
  texts: [...document.querySelectorAll('.story__steps p')].filter((p) => p.offsetHeight).length,
  pinned: (() => { const r = document.querySelector('.story__pictures').getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight; })(),
})"""


def check_story(home: Home, scrolls: bool) -> None:
    """Every step shows its own picture and no other. On a wide page the scroll does it, with a
    crossing on the way, and a button scrolls; on a phone and with reduced motion a button switches."""
    page = home.page
    steps = page.locator(".story__steps > li")
    count = steps.count()
    home.expect("the story's steps and pictures", page.locator(".story__pictures img").count(), count)
    page.locator("#story").scroll_into_view_if_needed()

    def arrive(i: int, how: str, **more) -> None:
        one = [k == i for k in range(count)]
        want = {"shown": i, "hidden": [not v for v in one], "pressed": one, **more}
        for _ in range(40):  # a button's scroll and a picture's change take a moment
            now = page.evaluate(STORY)
            # The pictures lie on one another: the topmost one that is not clear is the one seen.
            top = max((k for k, v in enumerate(now["opacity"]) if v), default=None)
            now["shown"] = top if top is not None and now["opacity"][top] == 1 and now["loaded"][top] else now["opacity"]
            got = {k: now[k] for k in want}
            if got == want:
                return
            page.wait_for_timeout(100)
        home.faults.append(f"step {i + 1} {how}: {got}, expected {want}")

    middle = """(li, next) => { const c = (e) => { const r = e.getBoundingClientRect(); return (r.top + r.bottom) / 2; };
        scrollBy({ top: (next ? (c(li) + c(li.nextElementSibling)) / 2 : c(li)) - innerHeight / 2, behavior: 'instant' }); }"""
    if scrolls:
        for i in range(count):
            steps.nth(i).evaluate(middle, False)
            arrive(i, "in the middle of the window", pinned=True)
            if i + 1 < count:
                steps.nth(i).evaluate(middle, True)
                settle(page)
                under, over = page.evaluate(STORY)["opacity"][i : i + 2]
                if under != 1 or not 0.4 < over < 0.6:
                    home.faults.append(f"halfway from step {i + 1} to {i + 2} the pictures' opacities are {under} and {over}")
    for i in (*range(count - 1, -1, -1), count - 1):
        steps.nth(i).locator("button").click()
        arrive(i, "pressed")
    if home.page.viewport_size["width"] < 900:
        home.expect("the texts open on a phone", page.evaluate(STORY)["texts"], 1)


def check_rest(home: Home) -> None:
    home.page.wait_for_selector("#opening.is-live")
    home.page.wait_for_timeout(4000)  # the opening's one movement takes 2.2 s
    before = home.page.evaluate("window.draws")
    home.page.wait_for_timeout(2000)
    drawn = home.page.evaluate("window.draws") - before
    if not before or drawn:
        home.faults.append(f"the page at rest drew {drawn} times in 2 s ({before} before)")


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
        ("#search .plot__still", not scripted),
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
        run("a file that fails twice", lambda h: check_retry(h, opening), script=TWO_FAIL)
        run("story, scrolled", lambda h: check_story(h, True), reduced_motion="no-preference")
        run("story, reduced motion", lambda h: check_story(h, False))
        run("story, phone", lambda h: check_story(h, False), width=390, reduced_motion="no-preference")
        run("search", lambda h: check_search(h, expected, header("search.bin")), reduced_motion="no-preference")
        run("at rest", check_rest, script=COUNT_DRAWS, reduced_motion="no-preference")
        run("no JavaScript", without_script, java_script_enabled=False)
        run("still picture", lambda h: check_still(h, stills["opening"]))
        run("no WebGL2", lambda h: check_missing(h, "WebGL2", expected), script=NO_WEBGL2)
        browser.close()
    server.close()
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
