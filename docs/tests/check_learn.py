#!/usr/bin/env python3
"""Check the page that teaches temporal interference (/learn/) against its own data.

``docs/assets/demo/learn-expected.json`` is written by ``dev/build_site_learn.py`` from the shipped
data in Python (``tests/test_site_learn.py`` holds its formula to ``tit.calc``). The faults this
prevents:

* a lesson computes or labels its numbers wrongly: the first lesson's field at three moments, the
  deep lesson's pair, strongest field, depth and thalamus share at three turns, the heads lesson's
  beat, share and rank in both heads for every montage, the fast lesson's share against the passive
  model's formula, and the numbers written in learn.md (496 pairs, 44 %, 269 of 107,880, 0.2 %, and
  the best montage beside one pair) must be the expected ones;
* the first lesson draws every place swelling together, where the two fields push against each other
  too: there the field is weak when the others are strong;
* the color under the deep lesson's mark, on the turn that sets the scale, is not near its top, so
  the mark and the picture disagree;
* a control moves the sentence but not the picture, or the picture but not the sentence;
* the beat's peak does not move toward the pair that gets less current;
* a neuron turned across the fields sees as large a beat as one along them;
* the first lesson does not play once on arrival, keeps playing, plays with reduced motion, or does
  not fit the first screen at 1288 x 678;
* a lesson loads its data or script before it comes near, or a sound plays before anyone presses
  Listen;
* the page draws while nobody touches it;
* a visitor without JavaScript gets an empty hole or a dead control instead of the stills;
* a phone scrolls sideways, or one head's R runs into the other head's L.

Every wait is for a state of the page, never for a time, except where the point is that nothing
happens. Run against a built site::

    python docs/tests/check_learn.py _site

Exit status: 0 clean, 1 faults, 2 cannot check.
"""

from __future__ import annotations

import io
import json
import math
import re
import sys
from pathlib import Path

import check_pages

DOCS = Path(__file__).parents[1]
EXPECTED = DOCS / "assets" / "demo" / "learn-expected.json"
SOFTWARE = ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"]
LESSONS = ("slow", "deep", "fast", "beat", "weaker", "direction", "heads")
TAU = 0.0165  # s, the membrane time constant the fast lesson names (Eyal 2016)
LOW = 0.03  # V/m, the bottom of the color scale (docs/assets/js/home/field.js)


def inferno() -> list[tuple[int, int, int]]:
    """The page's color scale, read from home/field.js."""
    import base64

    text = (DOCS / "assets" / "js" / "home" / "field.js").read_text()
    raw = base64.b64decode(re.search(r"atob\(\s*'([^']+)'", text).group(1))
    return [tuple(raw[i : i + 3]) for i in range(0, 768, 3)]


def scale_position(rgb) -> float:
    """Where on the color scale a pixel sits, 0 to 1, by its nearest color; -1 for a color that is not
    on the scale (the scan, the page around the picture)."""
    table = inferno()
    far = [sum((a - b) ** 2 for a, b in zip(color, rgb)) for color in table]
    k = min(range(256), key=far.__getitem__)
    return k / 255 if far[k] <= 30**2 else -1.0


COUNT = """
window.draws = 0; window.sounds = 0;
for (const name of ['putImageData', 'fillRect', 'drawImage', 'stroke', 'fill']) {
  const real = CanvasRenderingContext2D.prototype[name];
  CanvasRenderingContext2D.prototype[name] = function (...a) { window.draws++; return real.apply(this, a); };
}
const Real = window.AudioContext;
window.AudioContext = function (...a) { window.sounds++; return new Real(...a); };
new MutationObserver((list) => { window.draws += list.length; })
  .observe(document, { subtree: true, attributes: true, attributeFilter: ['d', 'transform', 'x1', 'x2', 'y1', 'y2'] });
"""
COME_NEAR = """async (id) => {
  const l = document.getElementById(id);
  l.scrollIntoView({ block: 'center', behavior: 'instant' });
  while (!l.classList.contains('is-live')) await new Promise((r) => setTimeout(r, 50));
}"""


class Visit:
    def __init__(self, browser, server, faults: list[str], **context):
        self.faults = faults
        self.context = browser.new_context(
            viewport={"width": context.pop("width", 1288), "height": context.pop("height", 678)},
            reduced_motion=context.pop("reduced_motion", "reduce"),
            **{k: v for k, v in context.items() if k != "script"},
        )
        self.page = self.context.new_page()
        if "script" in context:
            self.page.add_init_script(context["script"])
        self.asked: list[str] = []
        self.page.on("request", lambda r: self.asked.append(r.url.split("?")[0]))
        check_pages.watch(self.page, faults)
        self.page.goto(server.url + "learn/", wait_until="load")

    def text(self, selector: str) -> str:
        return " ".join((self.page.text_content(selector) or "").split())

    def expect(self, what: str, got, wanted) -> None:
        if got != wanted:
            self.faults.append(f"{what}: the page says {got!r}, expected {wanted!r}")

    def near(self, lesson: str) -> None:
        self.page.evaluate(COME_NEAR, lesson)
        settle(self.page)

    def picture(self, selector: str) -> bytes:
        settle(self.page)
        return self.page.locator(selector).first.screenshot(animations="disabled")

    def color(self, selector: str, x: float, y: float) -> tuple[int, int, int]:
        """The color of a picture at x, y percent of it."""
        from PIL import Image

        image = Image.open(io.BytesIO(self.picture(selector))).convert("RGB")
        return image.getpixel((round(image.width * x / 100), round(image.height * y / 100)))


def settle(page) -> None:
    page.evaluate("new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))")


def slide(page, slider: str, value) -> None:
    page.locator(slider).evaluate(
        "(e, v) => { e.value = v; e.dispatchEvent(new Event('input', { bubbles: true })); }", str(value)
    )


def volts(v: float) -> str:
    return f"{v:.2f} V/m"


def ordinal(n: int) -> str:
    end = "th" if 11 <= n % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n:,}{end}"


def check_written(visit: Visit, expected: dict) -> None:
    """The numbers written in learn.md are the ones the data gives."""
    level, depth = expected["levelSlice"], expected["depth"]
    best, one = depth["best"], depth["onePair"]
    share = 100 * level["montagesStrongestInThalamus"] / level["montages"]
    for lesson, wanted in (
        ("deep", f"none of the {level['pairs']} pairs"),
        ("deep", f"at most {round(100 * level['pairsBestShare'])} %"),
        ("search", f"in {level['montages']:,} ways"),
        ("search", f"only {level['montagesStrongestInThalamus']} of them, {share:.1f} %"),
        ("search", f"a beat of {volts(best['strength'])} with 1 mA in each pair, {best['focality']:.1f} times the average"),
        ("search", f"at the same 2 mA can give them {volts(one['strength'])}, but only {one['focality']:.1f} times the average"),
    ):
        if wanted not in visit.text(f"#{lesson} .lesson__words"):
            visit.faults.append(f"learn.md, {lesson}: should read {wanted!r}")
    if level["pairsStrongestInThalamus"] != 0:
        visit.faults.append(f"learn.md says no pair is strongest in the thalamus; {level['pairsStrongestInThalamus']} are")
    if not depth["strongestPeakingThere"] < best["strength"] < one["strength"]:
        visit.faults.append(f"learn.md says the best montage beats those that peak in the thalamus but not one pair: {depth}")


def check_slow(visit: Visit, expected: dict) -> None:
    """The field's size at three moments, in the sentence and where the two fields push against each other."""
    want = expected["slow"]
    visit.near("slow")
    visit.page.add_style_tag(content="#slow .lesson__point { visibility: hidden }")
    for ms, at in want["moments"].items():
        slide(visit.page, "#slow-time", ms)
        text = visit.text("#slow [data-now]")
        said = f"the field is {volts(at['meet'])} where the pairs meet and {volts(at['near'])} beside the blue pair."
        if not text.endswith(said):
            visit.faults.append(f"slow at {ms} ms: says {text!r}, expected {said!r}")
        seen = scale_position(visit.color("#slow canvas", *want["at"]))
        due = (at["apart"] - LOW) / (want["top"] - LOW)
        # Below half the scale the scan shows through the color, which then is none of the scale's.
        if due > 0.5 and abs(seen - due) > 0.12 or due < 0.3 and seen > 0.45:
            visit.faults.append(f"slow at {ms} ms: where the fields oppose the color is {seen:.2f} of the scale, expected {due:.2f}")


def check_deep(visit: Visit, expected: dict) -> None:
    page = visit.page
    visit.near("deep")
    page.add_style_tag(content="#deep .lesson__point { visibility: hidden }")
    turns = expected["levelSlice"]["turns"]
    highest = max(range(len(turns)), key=lambda k: turns[k]["strongest"])
    for turn in sorted({0, 4, 8, highest}):
        want = expected["levelSlice"]["turns"][turn]
        slide(page, "#deep-turn", turn)
        settle(page)
        one, two = want["pair"]
        share = round(100 * want["thalamus"] / want["strongest"])
        visit.expect(
            f"deep, turn {turn}",
            visit.text("#deep [data-now]"),
            f"{one} and {two}, 1 mA: the field is strongest, {volts(want['strongest'])}, {math.floor(want['depth'] + 0.5)} mm under the skin"
            f"{', in the thalamus' if want['inThalamus'] else ''}. The thalamus gets {volts(want['thalamus'])} on average, {share} % of that.",
        )
        # The color under the mark is the top of the scale only on the turn that sets it.
        canvas = page.locator("#deep canvas")
        box, mark = canvas.bounding_box(), page.locator('#deep [data-point="top"]').bounding_box()
        x, y = mark["x"] + mark["width"] / 2 - box["x"], mark["y"] + mark["height"] / 2 - box["y"]
        from PIL import Image

        image = Image.open(io.BytesIO(canvas.screenshot())).convert("RGB")
        sx, sy = image.width / box["width"], image.height / box["height"]
        # the pixel highest on the scale within 3 px of the mark's center: the peak is one grid cell
        cx, cy = round(x * sx), round(y * sy)
        near = [
            image.getpixel((cx + i, cy + j))
            for i in range(-3, 4)
            for j in range(-3, 4)
            if i * i + j * j <= 9 and 0 <= cx + i < image.width and 0 <= cy + j < image.height
        ] or [(0, 0, 0)]  # a mark outside the picture
        r, g, b = max(near, key=scale_position)
        top = max(t["strongest"] for t in expected["levelSlice"]["turns"])
        # The picture is smoothed between grid points, so its peak sits a little below the scale's
        # top: 0.9 of the scale is where a mark beside the peak would no longer reach.
        at = scale_position((r, g, b))
        if want["strongest"] == top and at < 0.9:
            visit.faults.append(f"deep, turn {turn}: the color under the mark, {(r, g, b)}, is {at:.2f} of the scale, not its top")


def check_fast(visit: Visit) -> None:
    visit.near("fast")
    for value in (0.303, 1):
        slide(visit.page, "#fast-frequency", value)
        settle(visit.page)
        text = visit.text("#fast [data-now]")
        f = float(re.search(r"At ([\d.,]+) Hz", text).group(1).replace(",", ""))
        gain = 100 / math.sqrt(1 + (2 * math.pi * f * TAU) ** 2)
        share = f"{round(gain)}" if gain >= 10 else f"{gain:.1f}"
        if f" {share} % " not in text:
            visit.faults.append(f"fast at {f} Hz: says {text!r}; the passive model gives {share} %")


def check_heads(visit: Visit, expected: dict) -> None:
    visit.near("heads")
    heads = expected["heads"]
    names = {"ernie": "the example head", "mni": "the average head"}
    for m, montage in enumerate(heads["montages"]):
        visit.page.locator(f'#heads input[value="{m}"]').check(force=True)
        settle(visit.page)
        for key in ("ernie", "mni"):
            visit.expect(
                f"heads, montage {m}, {key}", visit.text(f'[data-says="{key}"]'), f"{volts(heads[key][m]['thalamus'])} in the thalamus"
            )
        name = f"{'–'.join(montage[0])} with {'–'.join(montage[1])}"
        if m:
            own, other = ("ernie", "mni") if heads["ernie"][m]["rank"] == 1 else ("mni", "ernie")
            said = f"{name}: the best of 107,880 for {names[own]}. In {names[other]} it ranks {ordinal(heads[other][m]['rank'])}."
        else:
            above = {k: f"{round(100 * heads[k][m]['above'])} %" for k in names}
            said = (
                f"{name}, as in the lessons above: {above['ernie']} of the thalamus gets more than 0.1 V/m in the example head, "
                f"{above['mni']} in the average head."
            )
        visit.expect(f"heads, montage {m}", visit.text("#heads [data-now]"), said)


def check_controls(visit: Visit) -> None:
    """Each control changes both its picture and its sentence."""
    page = visit.page
    moves = {
        "slow": lambda: slide(page, "#slow-time", 120),
        "deep": lambda: slide(page, "#deep-turn", 5),
        "fast": lambda: slide(page, "#fast-frequency", 0.6),
        "beat": lambda: slide(page, "#beat-second", 2025),
        "weaker": lambda: slide(page, "#split-above", 0.5),
        "direction": lambda: slide(page, "#direction-angle", 10),
        "heads": lambda: page.locator('#heads input[value="2"]').check(force=True),
    }
    for lesson, move in moves.items():
        visit.near(lesson)
        before = visit.picture(f"#{lesson} .lesson__stage"), visit.text(f"#{lesson} [data-now]")
        move()
        after = visit.picture(f"#{lesson} .lesson__stage"), visit.text(f"#{lesson} [data-now]")
        if before[0] == after[0]:
            visit.faults.append(f"{lesson}: its control does not change the picture")
        if before[1] == after[1] or not after[1]:
            visit.faults.append(f"{lesson}: its control does not change the sentence ({after[1]!r})")
        if page.locator(f"#{lesson} [data-now]").get_attribute("aria-live") != "polite":
            visit.faults.append(f"{lesson}: its sentence is not read out when it changes")


def check_physics(visit: Visit) -> None:
    page = visit.page
    visit.near("weaker")
    peaks = []
    for split in (-0.4, 0, 0.4):
        slide(page, "#split-above", split)
        text = visit.text("#weaker [data-now]")
        m = re.search(r"peaks (?:in the middle|(\d+) mm (left|right) of the middle)", text)
        peaks.append(0 if not m.group(1) else int(m.group(1)) * (1 if m.group(2) == "right" else -1))
    # More current in the blue pair (left) moves the place where the fields are equal to the right.
    if not peaks[0] < peaks[1] < peaks[2]:
        visit.faults.append(f"weaker: the beat's peak moves {peaks} mm as the blue pair gets more, not to the right")
    visit.near("direction")
    start = page.locator("#direction-angle").input_value()
    beat = lambda: float(re.search(r"the beat is ([\d.]+) V/m", visit.text("#direction [data-now]")).group(1))  # noqa: E731
    along = beat()
    slide(page, "#direction-angle", (int(start) + 90) % 180)
    across = beat()
    if not along > 2 * across:
        visit.faults.append(f"direction: along the fields the neuron sees {along} V/m, across them {across} V/m")


def check_arrival(visit: Visit, plays: bool) -> None:
    """The first lesson plays once on arrival and then rests; with reduced motion it does not move."""
    page = visit.page
    page.wait_for_selector("#slow.is-live")
    header = page.evaluate("document.querySelector('.site-header').offsetHeight")
    tall = page.evaluate("document.getElementById('slow').getBoundingClientRect().bottom")
    if tall > 678 + 1:
        visit.faults.append(f"the first lesson ends at {tall:.0f} px, below the first screen (678 px, header {header} px)")
    if plays:
        page.wait_for_function("document.getElementById('slow-time').value < 200", timeout=30_000)
        page.wait_for_function("document.getElementById('slow-time').value == 250", timeout=120_000)
        page.wait_for_timeout(1000)  # the point is that nothing happens
        if page.locator("#slow-time").input_value() != "250":
            visit.faults.append("the first lesson keeps playing after it reached its end")
    else:
        page.wait_for_timeout(1500)  # the point is that nothing happens
        if page.locator("#slow-time").input_value() != "250":
            visit.faults.append("the first lesson plays with reduced motion")


def check_lazy(visit: Visit) -> None:
    """Data and scripts come only when their lesson comes near; sound only after a press."""
    settle(visit.page)
    visit.page.wait_for_timeout(1500)  # the point is that nothing more loads
    for name in ("learn-heads.bin", "heads.js", "direction.js", "search.js"):
        if any(url.endswith(name) for url in visit.asked):
            visit.faults.append(f"{name} loads before its lesson comes near")
    for lesson in LESSONS:
        visit.near(lesson)
    if not any(url.endswith("learn-heads.bin") for url in visit.asked):
        visit.faults.append("learn-heads.bin never loads")
    if visit.page.evaluate("window.sounds"):
        visit.faults.append("a sound starts before anyone presses Listen")
    visit.near("beat")
    visit.page.locator("#beat [data-listen]").click()
    visit.page.wait_for_function("window.sounds === 1", timeout=10_000)


def check_rest(visit: Visit) -> None:
    for lesson in LESSONS:
        visit.near(lesson)
    visit.page.wait_for_timeout(500)
    before = visit.page.evaluate("window.draws")
    visit.page.wait_for_timeout(2000)  # the point is that nothing happens
    drawn = visit.page.evaluate("window.draws") - before
    if not before or drawn:
        visit.faults.append(f"at rest the page drew {drawn} times in 2 s ({before} before)")


def check_no_script(visit: Visit) -> None:
    page = visit.page
    for lesson in LESSONS:
        still = page.locator(f"#{lesson} .lesson__still img")
        still.scroll_into_view_if_needed()
        page.wait_for_function("(e) => e.complete", arg=still.element_handle(), timeout=30_000)
        if not still.is_visible() or not still.evaluate("(e) => e.naturalWidth"):
            visit.faults.append(f"without JavaScript, {lesson} shows no still picture")
        if page.locator(f"#{lesson} .lesson__control").first.is_visible():
            visit.faults.append(f"without JavaScript, {lesson} shows a control that does nothing")


SIDES = """() => {
  const marks = [...document.querySelectorAll('.slice__side')].map((e) => [e.textContent, e.closest('.lesson').id, e.getBoundingClientRect()]);
  const faults = marks.filter(([, , r]) => !r.width || r.left < 0 || r.right > innerWidth).map(([side, lesson]) => `${lesson}: no ${side} in sight`);
  marks.forEach(([a, lesson, p], i) => marks.slice(i + 1).forEach(([b, , q]) => {
    const [x, y] = [Math.max(p.left, q.left) - Math.min(p.right, q.right), Math.max(p.top, q.top) - Math.min(p.bottom, q.bottom)];
    if (x < 6 && y < 0) faults.push(`${lesson}: ${a} and ${b} run into each other`);
  }));
  return marks.length < 8 ? [`only ${marks.length} side letters`] : faults;
}"""


def check_phone(visit: Visit) -> None:
    for lesson in LESSONS:
        visit.near(lesson)
    wide = visit.page.evaluate("document.documentElement.scrollWidth - innerWidth")
    if wide > 0:
        visit.faults.append(f"the page scrolls {wide} px sideways")
    visit.faults.extend(visit.page.evaluate(SIDES))


def main(site: Path) -> int:
    from playwright.sync_api import sync_playwright

    expected = json.loads(EXPECTED.read_text())
    faults: list[str] = []
    server = check_pages.serve(site, slow={})
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1", *SOFTWARE])

        def run(name: str, steps, **context) -> None:
            mine: list[str] = []
            visit = Visit(browser, server, mine, **context)
            try:
                steps(visit)
            except Exception as error:  # a missing element or a timeout is a fault of the page
                mine.append(f"stopped: {str(error).splitlines()[0]}")
            visit.context.close()
            faults.extend(f"{name}: {f}" for f in mine)
            print(f"{name}: {'clean' if not mine else f'{len(mine)} faults'}", flush=True)

        run("written numbers", lambda v: check_written(v, expected))
        run("slow", lambda v: check_slow(v, expected))
        run("deep", lambda v: check_deep(v, expected))
        run("fast", check_fast)
        run("heads", lambda v: check_heads(v, expected))
        run("controls", check_controls)
        run("physics", check_physics)
        run("arrival", lambda v: check_arrival(v, True), reduced_motion="no-preference")
        run("arrival, reduced motion", lambda v: check_arrival(v, False))
        run("lazy", check_lazy, script=COUNT)
        run("at rest", check_rest, script=COUNT)
        run("no JavaScript", check_no_script, java_script_enabled=False)
        for width in (320, 390):
            run(f"phone {width}", check_phone, width=width, height=844)
        browser.close()
    server.close()
    for f in faults:
        print("FAULT", f)
    print(f"Learn page: {len(faults)} faults.")
    return 1 if faults else 0


if __name__ == "__main__":
    if len(sys.argv) != 2 or not (Path(sys.argv[1]) / "learn" / "index.html").is_file():
        print("usage: check_learn.py <built site>")
        sys.exit(2)
    try:
        import playwright  # noqa: F401
        from PIL import Image  # noqa: F401
    except ImportError as missing:
        print(f"cannot check: {missing.name} is missing (pip install -r docs/tests/requirements.txt)")
        sys.exit(2)
    sys.exit(main(Path(sys.argv[1])))
