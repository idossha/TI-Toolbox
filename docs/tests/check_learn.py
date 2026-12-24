#!/usr/bin/env python3
"""Check the page that teaches temporal interference (/learn/), and its Field vectors page (/learn/vectors/),
against their own data.

``docs/assets/demo/learn-expected.json`` is written by ``dev/build_site_learn.py`` from the shipped
data in Python (``tests/test_site_learn.py`` holds its formula to ``tit.calc``). The faults this
prevents:

* a lesson computes or labels its numbers wrongly: the first lesson's field at three moments, the
  deep lesson's pair, strongest field and thalamus share at three turns, the heads lesson's
  strength and share in both heads, the strength at the currents people get, the fast lesson's share against the passive
  model's formula, and the numbers written in learn.md (496 pairs, 44 %, 269 of 107,880, 0.2 %) must be the expected ones;
* the first lesson draws every place swelling together, where the two fields push against each other
  too: there the field is weak when the others are strong;
* a picture says something else than its words: left and right change places, a pair's line or its
  share of the slider is in the other pair's color, the sum swells more or less often than the
  sentence says, or a color scale names another top than the one painted with;
* the color under the deep lesson's mark, on the turn that sets the scale, is not near its top, so
  the mark and the picture disagree;
* a control moves the sentence but not the picture, or the picture but not the sentence;
* at a point of the beat's slice the two fields, the sum's peak and TI_max do not fit one another, or a
  bracket does not meet the wave it measures; or a point cannot be chosen by hand or with the keys; at
  the three named points the page reads out other fields along n*, peak, TI_max, lengths or angle than the
  data (learn-expected.json "beat", which tests/test_site_learn.py ties to tit.calc);
* the beat's peak does not move toward the pair that gets less current;
* the direction lesson draws the two fields at its point with other lengths, another angle or another
  TI_max than the data, or its sum's ellipse does not open and close in a beat (a line along E1 + E2, then
  along E1 - E2);
* the Field vectors page reads out other numbers for an example than the toolbox gives (TI_normal, TI_max,
  hf_peak with and without a beat and the angle between n and n*), or |E1| + |E2| beside them, a drag or the keys move a
  field without the numbers following, the sentence under its trace says other numbers than its readouts,
  its summed field and its time trace are not at one moment, it plays
  with reduced motion or not without, it draws while nobody touches it, or without JavaScript it shows a
  dead control instead of its still;
* the Field vectors trace invites reading an envelope's height as TI_max or TI_normal (blind readers, 2026-12-23): an
  envelope's swing has no band from its trough to its top, or the band, its guides or the bracket at its end stand
  elsewhere or are not as tall as the number in the readout; an envelope that does not swing has a band or no word for it;
* the dashed hf_peak line is not at hf_peak or lacks its value, a curve rises above it, or the trace has a further
  curve; the dot of the moment has another colour than the carrier it runs on; its label for a screen reader is that
  of the other mode;
* the words under the trace call two quantities equal, or one less, whose printed numbers say otherwise, give three
  numbers of which two do not make the third, let an envelope swing from a number to itself, name the wrong one of
  |E1 + E2| and |E1 - E2| as hf_peak, or do not give the other one's number;
* equal or opposed fields read NaN or a wrong TI_max, as rounding puts them into the formula's second case;
* an example stands chosen, or the head's note that the thalamus has no cortical surface shows, when the fields or n are
  no longer its own, or goes when a key only selects a field; an example clicked while the head's data loads is
  overridden by it, or a file that does not arrive says nothing;
* a readout's bar is not its number's share of |E1| + |E2|; carrier-only counts beats;
* a ring's value in the vector picture lies under a handle or a field;
* the page's list of what to look for turns into a table or shows its asterisks;
* the Field vectors lab does not fit the window on arrival, under the header, at the laptop and desktop
  sizes of FIT_SIZES (the maintainer's 1223 x 756 among them), in either theme or mode, with any example,
  playing or paused or with its hint open; a part of it leaves it or scrolls; a text is under 12 px, a
  button or the select under 30 px, the picture under 320 px (also in a 1440 x 600 or 640 window); a phone of 390 px
  scrolls sideways; or the live lab takes another box than its still did;
* a drag or the keys, at the windows of LIMIT_SIZES (1440 x 900 and 2560 x 1440 among them), in either mode,
  paused or playing with both rotations on, take |E1| + |E2| past the outer ring or a field under a twentieth
  of it, change the other field, leave the held tip off the limit or pointing elsewhere than the pointer, stop
  at the middle, or let a mark of the picture or of the trace leave its own svg or lie over a control;
* a lesson does not play once when it comes into view, does not come to rest or moves again after
  it has, keeps playing under a person's hand, or plays with reduced motion;
* a screen reader is read a lesson's sentence at every step of a movement, or never;
* the first lesson does not fit the first screen at 1288 x 678, or jumps when it goes live;
* a lesson loads its data or script before it comes near, or a sound plays before anyone presses
  Listen or in a lesson's play;
* the sound is not the beat the picture shows, stops or does not follow when the slider moves (it
  must retune the same sound), or plays on after Stop, a hidden page or the lesson leaving the window;
  the button does not read Stop meanwhile or loses the focus;
* a choice of search shows the other one's film or words, or does not play;
* the search lesson's film stands without the color scale of its entry in docs/_data/scales.json,
  with or without a script, or the scale says other numbers than the file or stands outside the film;
* the page draws while nobody touches it;
* the link to the home page's search lands short of it, as content above grows after the jump, or
  without its button and plot in view; the search starts before its button is pressed, or not when
  it is;
* a visitor without JavaScript, or whose data did not arrive, gets an empty hole, a picture too small
  to read or a dead control instead of the stills, or the stills of the other theme;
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

import check_home
import check_pages

DOCS = Path(__file__).parents[1]
EXPECTED = DOCS / "assets" / "demo" / "learn-expected.json"
SOFTWARE = ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"]
SILENT = "--disable-audio-output"  # sound runs on the browser's own clock: no speakers needed, none heard
LESSONS = ("slow", "deep", "fast", "beat", "weaker", "direction", "heads")
PLAYS = {"slow": (0, 250), "deep": (0, 16), "fast": (0, 1), "beat": (2000, 2010), "weaker": (-0.8, 0.8), "direction": (0, 130)}
RESTS = {"slow": 250, "deep": 0, "fast": 1, "beat": 2010, "weaker": 0, "direction": 130}  # where each slider comes to rest
WINDOW = 0.2  # s, the beat lesson's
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
window.draws = 0; window.sounds = []; window.tones = []; window.oscillators = [];
for (const name of ['putImageData', 'fillRect', 'drawImage', 'stroke', 'fill']) {
  const real = CanvasRenderingContext2D.prototype[name];
  CanvasRenderingContext2D.prototype[name] = function (...a) { window.draws++; return real.apply(this, a); };
}
const Real = window.AudioContext;
window.AudioContext = function (...a) { const made = new Real(...a); window.sounds.push(made); return made; };
const begin = OscillatorNode.prototype.start;
OscillatorNode.prototype.start = function (...a) { window.tones.push(this.frequency.value); window.oscillators.push(this); return begin.apply(this, a); };
new MutationObserver((list) => { window.draws += list.length; })
  .observe(document, { subtree: true, attributes: true, attributeFilter: ['d', 'transform', 'x1', 'x2', 'y1', 'y2'] });
"""
# Each slider's way: how far it went, where it is, and since when.
WAYS = """
window.ways = {}; window.said = [];
const look = () => {
  for (const s of document.querySelectorAll('.lesson.is-live input[type=range]')) {
    if (s !== s.closest('.lesson').querySelector('input[type=range]')) continue; // the one that plays
    const now = +s.value, way = (ways[s.closest('.lesson').id] ??= { min: now, max: now, at: now, since: performance.now() });
    if (now !== way.at) Object.assign(way, { at: now, since: performance.now() });
    Object.assign(way, { min: Math.min(way.min, now), max: Math.max(way.max, now) });
  }
  requestAnimationFrame(look);
};
requestAnimationFrame(look);
new MutationObserver((list) => list.forEach((m) => {
  const said = m.target.nodeType === 1 && m.target.closest('.lesson [aria-live]');
  if (said && said.textContent) window.said.push(said.textContent);
})).observe(document, { subtree: true, childList: true });
"""
SHIFTS = """
window.shifted = 0;
new PerformanceObserver((list) => list.getEntries().forEach((e) => (window.shifted += e.value))).observe({ type: 'layout-shift', buffered: true });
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
            **{k: v for k, v in context.items() if k not in ("script", "lose", "path")},
        )
        self.page = self.context.new_page()
        for script in context.get("script", []):
            self.page.add_init_script(script)
        if "lose" in context:  # files that do not arrive; ERR_ABORTED is not a fault of the page
            pattern, times = context["lose"]
            self.page.route(pattern, lambda route: route.abort("aborted"), times=times)
        self.asked: list[str] = []
        self.page.on("request", lambda r: self.asked.append(r.url.split("?")[0]))
        check_pages.watch(self.page, faults)
        self.page.goto(server.url + context.get("path", "learn/"), wait_until="load")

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
    share = 100 * level["montagesStrongestInThalamus"] / level["montages"]
    for lesson, wanted in (
        ("deep", f"none of the {level['pairs']} pairs"),
        ("deep", f"at most {round(100 * level['pairsBestShare'])} %"),
        ("search", f"in {level['montages']:,} ways"),
        ("search", f"only {level['montagesStrongestInThalamus']} of them, {share:.1f} %"),
        ("known", f"thalami {15 * depth['strongest']['strength']:.1f} V/m on average, and more than 5 in places"),
    ):
        if wanted not in visit.text(f"#{lesson} .lesson__words"):
            visit.faults.append(f"learn.md, {lesson}: should read {wanted!r}")
    if not 15 * depth["strongest"]["peak"] > 5:
        visit.faults.append(f"learn.md says more than 5 V/m in places at 15 mA: {depth['strongest']}")
    ruler = f"0.1 to {15 * depth['strongest']['strength']:.1f}"
    if ruler not in visit.text("#known .ruler"):
        visit.faults.append(f"learn.md, the ruler: 1 to 15 mA should read {ruler!r}")
    if level["pairsStrongestInThalamus"] != 0:
        visit.faults.append(f"learn.md says no pair is strongest in the thalamus; {level['pairsStrongestInThalamus']} are")
    if not depth["strongestPeakingThere"] < depth["best"]["strength"]:
        visit.faults.append(f"learn.md says the best-scoring montage beats those that peak in the thalamus: {depth}")


def check_slow(visit: Visit, expected: dict) -> None:
    """The field's size at three moments, in the sentence and where the two fields push against each other."""
    want = expected["slow"]
    visit.near("slow")
    visit.page.add_style_tag(content="#slow .lesson__point { visibility: hidden }")
    for ms, at in want["moments"].items():
        slide(visit.page, "#slow-time", ms)
        text = visit.text("#slow [data-now]")
        said = f"the field is {volts(at['meet'])} at the peak of the beat and {volts(at['near'])} beside the blue pair."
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
            f"{one} and {two}, 1 mA: the field is strongest at the circle, {volts(want['strongest'])}. "
            f"The thalamus receives {volts(want['thalamus'])} on average, {share} % of that.",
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
    for value, window in ((0.3, "307 ms"), (1, "1.5 ms")):
        slide(visit.page, "#fast-frequency", value)
        settle(visit.page)
        visit.expect(f"fast at {value} of the slider, three cycles", visit.text('#fast [data-says="window"]'), window)
        text = visit.text("#fast [data-now]")
        f = float(re.search(r"At ([\d.,]+) Hz", text).group(1).replace(",", ""))
        gain = 100 / math.sqrt(1 + (2 * math.pi * f * TAU) ** 2)
        share = f"{round(gain)}" if gain >= 10 else f"{gain:.1f}"
        if f" {share} % " not in text:
            visit.faults.append(f"fast at {f} Hz: says {text!r}; the passive model gives {share} %")


def check_heads(visit: Visit, expected: dict) -> None:
    """Each head's strength and share under it, its mark on the one scale, and what the words say of them."""
    visit.near("heads")
    settle(visit.page)
    heads = expected["heads"]
    for key, want in heads.items():
        text = visit.text(f'#heads [data-head="{key}"] figcaption')
        for said in (volts(want["strength"]), f"{want['focality']:.1f} times the grey matter"):
            if said not in text:
                visit.faults.append(f"heads, {key}: says {text!r}, should say {said!r}")
        # Its mark on the one scale, which runs from 0.03 to 0.25 V/m.
        left = visit.page.locator(f'#heads [data-mark="{key}"]').evaluate("(e) => parseFloat(e.style.left)")
        if left is None or abs(left - 100 * (want["strength"] - 0.03) / 0.22) > 0.15:
            visit.faults.append(f"heads, {key}: its mark stands at {left} % of the scale for {want['strength']} V/m")
    a, b = heads["first"], heads["second"]
    if not b["strength"] / a["strength"] - 1 > 3 * abs(b["focality"] / a["focality"] - 1):
        visit.faults.append(f"heads: the caption says the main difference is in field strength, the data does not: {heads}")
    if abs(b["focality"] / a["focality"] - 1) > 0.05:
        visit.faults.append(f"heads: learn.md says the thalami's share does not differ: {heads}")


def check_ways(visit: Visit) -> None:
    """The two searches: each choice shows its own film, words and picture text, and plays."""
    visit.near("search")
    film = visit.page.locator("#search img[data-film]")
    seen = {}
    for way in ("flex", "ex"):
        visit.page.locator(f'#search input[value="{way}"]').check(force=True)
        try:
            visit.page.wait_for_function("document.querySelector('#search img[data-film]').src.startsWith('blob:')", timeout=30_000)
        except Exception:
            visit.faults.append(f"search, {way}: its film does not play when it is chosen")
        if not film.get_attribute("data-film").endswith(f"/{way}.webp"):
            visit.faults.append(f"search, {way}: shows {film.get_attribute('data-film')}")
        seen[way] = (visit.text("#search [data-caption]"), film.get_attribute("alt"))
    if any(a == b for a, b in zip(*seen.values())):
        visit.faults.append(f"search: the two searches share their words: {seen}")
    scales = check_home.SCALES
    if scales["ex"] != scales["flex"]:
        visit.faults.append(f"search: one scale stands for two films with scales of their own: {scales['ex']}, {scales['flex']}")


def check_controls(visit: Visit) -> None:
    """Each control changes both its picture and its words: its sentence, or in the beat lesson, whose sentence
    says only the place and the fields there, the frequency that the control sets."""
    page = visit.page
    words = lambda lesson: '#beat [data-says="second"]' if lesson == "beat" else f"#{lesson} [data-now]"
    moves = {
        "slow": lambda: slide(page, "#slow-time", 120),
        "deep": lambda: slide(page, "#deep-turn", 5),
        "fast": lambda: slide(page, "#fast-frequency", 0.6),
        "beat": lambda: slide(page, "#beat-second", 2025),
        "weaker": lambda: slide(page, "#split-above", 0.5),
        "direction": lambda: slide(page, "#direction-time", 80),  # not a whole beat from where it rests
    }
    # The picture without its words, which change with the control on their own.
    page.add_style_tag(content=".lesson__stage figcaption, .lesson__stage .scale { visibility: hidden !important }")
    for lesson, move in moves.items():
        visit.near(lesson)
        before = visit.picture(f"#{lesson} .lesson__stage"), visit.text(words(lesson))
        move()
        after = visit.picture(f"#{lesson} .lesson__stage"), visit.text(words(lesson))
        if before[0] == after[0]:
            visit.faults.append(f"{lesson}: its control does not change the picture")
        if before[1] == after[1] or not after[1]:
            visit.faults.append(f"{lesson}: its control does not change its words ({after[1]!r})")
        try:
            page.wait_for_function(
                "(id) => { const l = document.getElementById(id); return l.querySelector('[aria-live=polite]')?.textContent === l.querySelector('[data-now]').textContent; }",
                arg=lesson, timeout=10_000,
            )
        except Exception:
            visit.faults.append(f"{lesson}: its sentence is not read out once it rests")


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


# The lab's pictures (docs/assets/js/learn/lab.js): 440 units wide, the origin in the middle, 170 units to the
# outer ring, which stands for `unit` V/m; up is the head's front. An arrow's head starts at its tip.
LAB_MIDDLE, LAB_RING = 220, 170
TIP = """(e) => e.querySelector('path').getAttribute('d').match(/M(-?[\\d.]+),(-?[\\d.]+)/).slice(1).map(Number)"""
ELLIPSE = """(e) => e.getAttribute('d').slice(1).split('L').map((p) => p.split(',').map(Number))"""


def lab_point(xy: list[float], unit: float) -> tuple[float, float]:
    """A point of a lab picture in V/m."""
    return ((xy[0] - LAB_MIDDLE) / LAB_RING * unit, (LAB_MIDDLE - xy[1]) / LAB_RING * unit)


def check_direction(visit: Visit, expected: dict) -> None:
    """At the lesson's point the two fields have the data's lengths and angle and TI_max its size; the sum's
    tip runs along E1 + E2 where the beat begins and along E1 - E2 half a beat later, and the ellipse is open
    between. The sentence says the same numbers."""
    page, want, unit = visit.page, expected["vectors"]["lesson"], 0.15
    visit.near("direction")
    slide(page, "#direction-time", 0)
    settle(page)
    e1, e2 = (lab_point(page.locator(f'#direction [data-trace="{k}"]').evaluate(TIP), unit) for k in ("e1", "e2"))
    lengths = [math.hypot(*e1), math.hypot(*e2)]
    if abs(lengths[0] - want["blue"]) > 0.002 or abs(lengths[1] - want["yellow"]) > 0.002:
        visit.faults.append(f"direction: the fields are drawn {lengths} V/m long, the data says {want['blue']} and {want['yellow']}")
    angle = math.degrees(math.acos(abs(e1[0] * e2[0] + e1[1] * e2[1]) / (lengths[0] * lengths[1])))
    if abs(angle - want["angle"]) > 1:
        visit.faults.append(f"direction: the fields are drawn {angle:.1f}° apart, the data says {want['angle']}°")
    top = math.hypot(*lab_point(page.locator('#direction [data-trace="ti-max-dot"]').evaluate("(e) => [+e.getAttribute('cx'), +e.getAttribute('cy')]"), unit))
    if abs(top - want["tiMax"]) > 0.002:
        visit.faults.append(f"direction: TI_max is drawn {top:.4f} V/m long, the data says {want['tiMax']}")
    sum_, gap = want["head"]["hfPeakCarrierOnly"], math.sqrt(max(0.0, 2 * want["blue"] ** 2 + 2 * want["yellow"] ** 2 - want["head"]["hfPeakCarrierOnly"] ** 2))
    reach = {}
    for ms in (0, 25, 50):
        slide(page, "#direction-time", ms)
        settle(page)
        points = [math.hypot(*lab_point(q, unit)) for q in page.locator('#direction [data-trace="ellipse"]').evaluate(ELLIPSE)]
        reach[ms] = (max(points), min(points))
    if abs(reach[0][0] - sum_) > 0.002 or abs(reach[50][0] - gap) > 0.002 or reach[0][1] > 0.002 or reach[50][1] > 0.002:
        visit.faults.append(f"direction: the sum runs {reach[0]} and {reach[50]} V/m out and in at 0 and 50 ms, not along E1 + E2 ({sum_}) and E1 - E2 ({gap:.4f})")
    if reach[25][1] < 0.2 * reach[25][0]:
        visit.faults.append(f"direction: a quarter of a beat in, the sum's ellipse is not open: {reach[25]}")
    text = visit.text("#direction [data-now]")
    for wanted in (volts(want["blue"]), volts(want["yellow"]), f"{round(want['angle'])}° apart", f"TImax here is {volts(want['tiMax'])}"):
        if wanted not in text:
            visit.faults.append(f"direction: the sentence {text!r} should say {wanted!r}")


READOUT = """() => Object.fromEntries([...document.querySelectorAll('#vectors [data-says]')].map((e) => [e.dataset.says, e.textContent]))"""


def ti_max(e1, e2) -> float:
    """Grossman 2017's two cases, as the field definitions write them: the larger field first, the other
    flipped to within 90 degrees."""
    big, small = (e1, e2) if math.hypot(*e1) >= math.hypot(*e2) else (e2, e1)
    if big[0] * small[0] + big[1] * small[1] < 0:
        small = (-small[0], -small[1])
    nb, ns = math.hypot(*big), math.hypot(*small)
    if ns <= (big[0] * small[0] + big[1] * small[1]) / nb:
        return 2 * ns
    d = (big[0] - small[0], big[1] - small[1])
    return 2 * abs(small[0] * d[1] - small[1] * d[0]) / math.hypot(*d)


def check_lab(visit: Visit, expected: dict) -> None:
    """Every example reads out the numbers the toolbox gives, for TI and for carrier-only; a drag and the
    keys move a field and the numbers follow; the summed field and the trace show one moment."""
    page = visit.page
    page.wait_for_selector("#vectors.is-live")
    examples = {**expected["vectors"]["presets"], "head": expected["vectors"]["lesson"]["head"]}

    def says(what: str) -> str:
        return page.evaluate(READOUT).get(what, "")

    def number(what: str) -> float:
        return float(says(what).split()[0].rstrip("°"))

    for name, want in examples.items():
        page.locator(f'#vectors [data-preset="{name}"]').click()
        page.wait_for_function("(n) => document.querySelector(`#vectors [data-preset=${n}]`).getAttribute('aria-pressed') === 'true'", arg=name)
        settle(page)
        for key, what in (("tiMax", "max"), ("hfPeak", "peak"), ("tiNormal", "normal")):
            if key in want and says(what) != f"{want[key]:.3f}\u00a0V/m":
                visit.faults.append(f"{name}: reads {what} {says(what)!r}, the toolbox gives {want[key]:.3f} V/m")
        if says("sum"):  # no field reaches |E1| + |E2| unless E1 and E2 are parallel: not a field quantity
            visit.faults.append(f"{name}: reads |E1| + |E2| ({says('sum')!r}) beside the field quantities")
        if want.get("toBest") is not None and abs(number("toBest") - want["toBest"]) > 0.15:
            visit.faults.append(f"{name}: reads n* {says('toBest')} from n, the toolbox gives {want['toBest']}°")
        # The sentence under the trace says the readouts' numbers, to three decimals.
        for key, what in (("tiMax", "max"), ("hfPeak", "peak"), ("tiNormal", "normal")):
            if key in want and says(f"caption-{what}") != f"{want[key]:.3f}":
                visit.faults.append(f"{name}: the sentence under the trace says {what} {says(f'caption-{what}')!r}, the readout {want[key]:.3f} V/m")
        page.locator('#vectors [data-mode="co"]').click()
        settle(page)
        if says("peak") != f"{want['hfPeakCarrierOnly']:.3f}\u00a0V/m" or says("max") != "undefined" or says("normal") != "undefined":
            visit.faults.append(f"{name}, carrier-only: reads {page.evaluate(READOUT)}, expected hf_peak {want['hfPeakCarrierOnly']:.3f} V/m and no envelope")
        if says("caption-peak") != f"{want['hfPeakCarrierOnly']:.3f}" or says("caption-max") or says("caption-normal"):
            visit.faults.append(f"{name}, carrier-only: the sentence under the trace says {page.evaluate(READOUT)}, expected only hf_peak {want['hfPeakCarrierOnly']:.3f}")
        page.locator('#vectors [data-mode="ti"]').click()

    # The keys: E2 of the first example, ten steps of 0.01 V/m to the right.
    page.locator('#vectors [data-preset="study"]').click()
    svg = page.locator("#vectors [data-lab=vectors]")
    svg.focus()
    page.keyboard.press("2")
    for _ in range(10):
        page.keyboard.press("ArrowRight")
    settle(page)
    e1, e2 = (0.42, 0.08), (0.26, 0.26)
    hf = max(math.hypot(e1[0] + e2[0], e1[1] + e2[1]), math.hypot(e1[0] - e2[0], e1[1] - e2[1]))
    if abs(number("max") - ti_max(e1, e2)) > 0.0015 or abs(number("peak") - hf) > 0.0015:
        visit.faults.append(f"the keys: E2 at {e2} reads {page.evaluate(READOUT)}, expected TI_max {ti_max(e1, e2):.3f}")
    if page.locator('#vectors [data-preset][aria-pressed="true"]').count():
        visit.faults.append("the keys moved a field, and an example still stands chosen")

    # A drag: E1 of "Equal, parallel" from the right to the front, so that the two stand at right angles.
    page.locator('#vectors [data-preset="eqpar"]').click()
    settle(page)
    box = svg.bounding_box()
    at = lambda x, y: (box["x"] + (LAB_MIDDLE + x * LAB_RING) / 440 * box["width"], box["y"] + (LAB_MIDDLE - y * LAB_RING) / 440 * box["height"])  # noqa: E731
    page.mouse.move(*at(0.3, 0.0))
    page.mouse.down()
    for k in range(1, 11):
        turn = math.radians(9 * k)
        page.mouse.move(*at(0.3 * math.cos(turn), 0.3 * math.sin(turn)))
    page.mouse.up()
    settle(page)
    want = ti_max((0.0, 0.3), (0.3, 0.0))
    if abs(number("max") - want) > 0.004 or abs(number("peak") - math.hypot(0.3, 0.3)) > 0.004 or number("normal") > 0.004:
        visit.faults.append(f"a drag of E1 to the front reads {page.evaluate(READOUT)}, expected TI_max {want:.3f}, TI_normal 0 along n")

    # Words in the vector picture never overlap.
    page.locator('#vectors [data-preset="study"]').click()
    settle(page)
    now = [(0.42, 0.08), (0.16, 0.26)]
    for name, e1, e2 in (("the maintainer's", (0.5, 0.0), (-0.15, 0.48)), ("a tiny E2", (0.85, 0.10), (0.02, 0.06)),
                         ("near-parallel", (0.5, 0.0), (0.3, 0.01)), ("near-antiparallel", (0.45, 0.0), (-0.3, 0.01))):
        for k, goal in ((0, (0.1, 0.0)), (1, e2), (0, e1)):  # E1 first shrinks, so the sum limit never blocks a move
            page.mouse.move(*at(*now[k]))
            page.mouse.down()
            page.mouse.move(*at(*goal), steps=12)
            page.mouse.up()
            now[k] = goal
        settle(page)
        boxes = page.locator("#vectors [data-lab=vectors] text").evaluate_all(
            "(ts) => ts.map((t) => [t.textContent, t.getBoundingClientRect()])")
        for i, (a, ra) in enumerate(boxes):
            for b, rb in boxes[i + 1:]:
                if ra["left"] < rb["right"] and rb["left"] < ra["right"] and ra["top"] < rb["bottom"] and rb["top"] < ra["bottom"]:
                    visit.faults.append(f"{name} state: the labels {a!r} and {b!r} overlap in the vector picture")

    # One moment: a beat in, the carriers are back in phase and the sum is E1 + E2; half a beat in, E1 - E2.
    page.locator('#vectors [data-preset="study"]').click()
    trace = page.locator("#vectors [data-lab=trace]")
    left, right = trace.evaluate("(e) => [+e.querySelector('line').getAttribute('x1'), +e.querySelector('line').getAttribute('x2')]")  # the time axis: its grid's ends
    for value, (x, y) in ((500, (0.58, 0.34)), (250, (0.26, -0.18))):
        slide(page, "#lab-time", value)
        settle(page)
        tip = lab_point(page.locator('#vectors [data-trace="sum"]').evaluate(TIP), 1)
        cursor = page.locator("#vectors [data-lab=trace] line[stroke-opacity]").evaluate("(e) => +e.getAttribute('x1')")
        if math.hypot(tip[0] - x, tip[1] - y) > 0.005:
            visit.faults.append(f"at {value / 500:.1f} beats the summed field is drawn at {tip}, not at {(x, y)}")
        if abs(cursor - (left + value / 1000 * (right - left))) > 0.5:
            visit.faults.append(f"at {value / 500:.1f} beats the trace's moment stands at {cursor}, not at {left + value / 1000 * (right - left)}")


HANDLE = """(k) => { const c = document.querySelector(`#vectors [data-handle=${k}]`); return [+c.getAttribute('cx'), +c.getAttribute('cy')]; }"""
# States a reader drags to, E1 and E2 in V/m and n in degrees: the maintainer's of 2026-12-20 (equal, 107 degrees
# apart: hf_peak = TI_max), that of his screenshot of 2026-12-23 (the envelope along n peaks at 0.82, the one along
# n* at 0.61, and swings less), and two where numbers a hair apart print as different and as the same.
LAB_DRAGGED = {"his": ((0.497, 0.0), (-0.15, 0.48), 70), "his screenshot": ((0.305, 0.0), (0.307, 0.622), 25.3),
               "TI_max just under hf_peak": ((0.45, 0.0), (0.2485, 0.3871), 90), "TI_normal just under TI_max": ((0.45, 0.5), (0.22, 0.0), 1.0)}


def lab_drag(page, k: str, to: tuple[float, float]) -> None:
    """Drags E1, E2 or n's handle to ``to``, in rings of the picture."""
    box = page.locator("#vectors [data-lab=vectors]").bounding_box()
    at = lambda x, y: (box["x"] + (LAB_MIDDLE + x * LAB_RING) / 440 * box["width"], box["y"] + (LAB_MIDDLE - y * LAB_RING) / 440 * box["height"])  # noqa: E731
    page.mouse.move(*at(*lab_point(page.evaluate(HANDLE, k), 1)))
    page.mouse.down()
    page.mouse.move(*at(*to), steps=10)
    page.mouse.up()
    settle(page)


def lab_state(page, name: str) -> None:
    """Loads an example, or drags the first one's fields and n to a state of LAB_DRAGGED."""
    preset = "study" if name in LAB_DRAGGED else name
    page.locator(f'#vectors [data-preset="{preset}"]').click()
    page.wait_for_function("(n) => document.querySelector(`#vectors [data-preset=${n}]`).getAttribute('aria-pressed') === 'true'", arg=preset)
    settle(page)
    if name in LAB_DRAGGED:
        e1, e2, th = LAB_DRAGGED[name]
        # E1 first shrinks, so that the limit on the sum never stops E2; n is out of both fields' way first.
        for k, to in (("n", (1.15 * math.cos(math.radians(th)), 1.15 * math.sin(math.radians(th)))), ("e1", (0.1, 0.0)), ("e2", e2), ("e1", e1)):
            lab_drag(page, k, to)


# The trace as drawn, in its own units: the axis (its grid's heights and the numbers beside them), each swing's band,
# guides, bracket and words, the curves' heights, the carrier (the first curve) and the dot on it. The grid's lines
# come first; the moment's is upright.
TRACE = """() => { const tr = document.querySelector('#vectors [data-lab=trace]'), all = (q) => [...tr.querySelectorAll(q)];
  const ys = (e) => e.getAttribute('d').slice(1).split('L').map((q) => +q.split(',')[1]), num = (e, k) => +e.getAttribute(k);
  const swing = (key, along) => { const band = tr.querySelector(`[data-trace=band-${key}]`), bracket = tr.querySelector(`[data-trace=swing-${key}]`), envelope = tr.querySelector(`[data-trace=envelope-${along}]`);
    return { band: band && [num(band, 'y') + num(band, 'height'), num(band, 'y')], across: band && [num(band, 'x'), num(band, 'x') + num(band, 'width')],
      guides: all(`[data-trace=guide-${key}]`).map((e) => num(e, 'y1')), bracket: bracket && [Math.max(...ys(bracket)), Math.min(...ys(bracket))],
      envelope: envelope && [Math.max(...ys(envelope)), Math.min(...ys(envelope))], colors: [band, envelope, bracket].map((e) => e && e.getAttribute(e === band ? 'fill' : 'stroke')),
      words: all(`[data-label=${key}]`).map((e) => e.textContent) }; };
  const flat = all('line').filter((e) => !e.dataset.trace && num(e, 'y1') === num(e, 'y2')), curves = all('path').filter((e) => e.getAttribute('stroke-dasharray') !== '5 4');
  const ink = getComputedStyle(document.getElementById('vectors')).getPropertyValue('--color-text').trim(), dot = tr.querySelector('circle[r="4"]');
  return { grid: flat.map((e) => num(e, 'y1')), time: [num(flat[0], 'x1'), num(flat[0], 'x2')], ticks: all('text').map((e) => e.textContent).filter((t) => /^-?[\\d.]+$/.test(t)).slice(0, flat.length).map(Number),
    max: swing('max', 'best'), normal: swing('normal', 'n'), dashed: all('path[stroke-dasharray="5 4"]').map((e) => ys(e)[0]), top: Math.min(...curves.flatMap(ys)),
    inked: curves.filter((e) => e.getAttribute('stroke') === ink).length, carrier: curves[0].getAttribute('stroke'), first: ys(curves[0]), dot: [dot.getAttribute('fill'), num(dot, 'cy')],
    words: all('text').map((e) => e.textContent), label: tr.getAttribute('aria-label') || '',
    bars: [...document.querySelectorAll('#vectors .lab__meter i')].map((e) => parseFloat(e.style.width)) }; }"""


def check_trace(visit: Visit) -> None:
    """The time trace and the words and bars under it, for every example and LAB_DRAGGED, with a beat and without,
    against the fields as the vector picture draws them (each envelope runs from ||a| - |b|| to |a| + |b|)."""
    page = visit.page
    page.wait_for_selector("#vectors.is-live")
    fills = {}
    for name in (*LAB_PRESETS, *LAB_DRAGGED):
        lab_state(page, name)
        unit = 0.15 if name == "head" else 1.0
        e1, e2 = (lab_point(page.locator(f'#vectors [data-trace="{k}"]').evaluate(TIP), unit) for k in ("e1", "e2"))
        n = lab_point(page.evaluate(HANDLE, "n"), 1)
        best = lab_point(page.locator('#vectors [data-trace="ti-max-dot"]').evaluate("(e) => [+e.getAttribute('cx'), +e.getAttribute('cy')]"), 1)
        plus, minus = math.hypot(e1[0] + e2[0], e1[1] + e2[1]), math.hypot(e1[0] - e2[0], e1[1] - e2[1])
        for mode in ("ti", "co"):
            def fault(what: str) -> None:
                visit.faults.append(f"{name}, {mode}: {what}")

            page.locator(f'#vectors [data-mode="{mode}"]').click()
            settle(page)
            got, reads = page.evaluate(TRACE), page.evaluate(READOUT)
            text = " ".join(page.locator("#vectors [data-lab=caption]").text_content().split())
            grid, ticks = sorted(got["grid"], reverse=True), sorted(got["ticks"])
            if len(grid) < 2 or len(grid) != len(ticks):
                fault(f"the axis has {len(grid)} lines and the numbers {ticks}")
                continue
            scale = (grid[0] - grid[-1]) / (ticks[-1] - ticks[0])  # units per V/m
            level = lambda y: ticks[0] + (grid[0] - y) / scale  # noqa: B023, E731
            slack = 0.06 / scale  # V/m: a curve's and a bracket's points are written to a tenth of a unit
            numbers = {k: (reads.get(k) or "").split("\u00a0")[0] for k in ("max", "normal", "peak")}
            for key, d in (("max", best), ("normal", n)):
                s, said = got[key], numbers[key]
                if mode == "co":
                    if s["band"] or s["guides"] or s["bracket"] or s["words"] or said != "undefined":
                        fault(f"without a beat {key} has a swing: {s}, {said}")
                    continue
                a, b = (abs(e[0] * d[0] + e[1] * d[1]) / math.hypot(*d) for e in (e1, e2))
                want = (abs(a - b), a + b)
                if not s["envelope"] or not s["bracket"]:
                    fault(f"{key} has no envelope or no bracket")
                    continue
                for what in ("envelope", "bracket"):
                    if max(abs(level(y) - v) for y, v in zip(s[what], want)) > slack + 1e-4 * unit:
                        fault(f"{key}'s {what} runs {[round(level(y), 4) for y in s[what]]} V/m, the fields say {want}")
                if s["words"] != [f"TI_{key}", said, *(["no swing"] if said == "0.000" else [])]:
                    fault(f"{key}'s bracket says {s['words']}, the readout {said}")
                if said == "0.000":
                    if s["band"] or s["guides"]:
                        fault(f"{key} reads 0.000 and has a band")
                    continue
                if not s["band"]:
                    fault(f"{key} reads {said} and its swing has no band")
                    continue
                trough, top = map(level, s["band"])
                if abs(trough - want[0]) > 1e-4 * unit or abs(top - want[1]) > 1e-4 * unit:
                    fault(f"{key}'s band runs {trough:.4f} to {top:.4f} V/m, the envelope {want}")
                if abs(top - trough - float(said)) > 0.000501:
                    fault(f"{key}'s band is {top - trough:.4f} V/m tall, the readout says {said}")
                if len(s["guides"]) != 2 or max(abs(a - b) for a, b in zip(sorted(s["guides"], reverse=True), s["band"])) > 1e-6:
                    fault(f"{key}'s guides stand at {s['guides']}, its band at {s['band']}")
                if s["across"][0] > got["time"][0] + 0.1 or s["across"][1] < got["time"][1]:
                    fault(f"{key}'s band spans {s['across']}, the time {got['time']}")
                if len(set(s["colors"])) != 1:
                    fault(f"{key}'s band, envelope and bracket have the colors {s['colors']}")
            # hf_peak: a dashed line at its number, with its value, over every curve; no curve but the three and the brackets.
            peak = max(plus, minus) if mode == "ti" else plus
            if len(got["dashed"]) != 1 or abs(level(got["dashed"][0]) - peak) > slack + 1e-4 * unit:
                fault(f"the dashed lines stand at {[level(y) for y in got['dashed']]} V/m, hf_peak is {peak:.4f}")
            elif got["top"] < got["dashed"][0] - 0.11:
                fault(f"a curve reaches {level(got['top']):.4f} V/m, over hf_peak {peak:.4f}")
            if f"hf_peak {numbers['peak']}" not in got["words"]:
                fault(f"the dashed line is not labelled hf_peak {numbers['peak']}: {got['words']}")
            if got["inked"]:
                fault("the trace has a further curve, in the text's color")
            along = best if mode == "ti" else (e1[0] + e2[0], e1[1] + e2[1])
            slide(page, "#lab-time", 150)
            settle(page)
            c1, c2 = math.cos(2 * math.pi * 30 * 0.3), math.cos(2 * math.pi * (31 if mode == "ti" else 30) * 0.3)
            now = sum((a * c1 + b * c2) * d for a, b, d in zip(e1, e2, along)) / math.hypot(*along)
            dot = page.evaluate(TRACE)["dot"]
            if dot[0] != got["carrier"] or abs(abs(level(dot[1])) - abs(now)) > 2e-3 * unit:
                fault(f"the dot of the moment is {dot[0]} at {level(dot[1]):.4f} V/m, the carrier {got['carrier']} at {now:.4f}")
            if ("carrier-only" in got["label"].lower()) != (mode == "co") or ("TI max" in got["label"]) != (mode == "ti"):
                fault(f"the trace's label is {got['label']!r}")
            clock = page.locator("#vectors [data-lab=time-label]").text_content() + page.locator("#lab-time").get_attribute("aria-valuetext")
            if clock.count("beats") != (2 if mode == "ti" else 0):
                fault(f"the clock says {clock!r}")
            # A bar is its number's share of |E1| + |E2|, and empty where the number prints 0.
            full = math.hypot(*e1) + math.hypot(*e2)
            for key, bar in zip(("normal", "max", "peak"), got["bars"]):
                value = 0 if numbers[key] == "undefined" else float(numbers[key])
                if abs(bar - 100 * value / full) > 0.06 / full + 0.06 or (value == 0 and bar):
                    fault(f"{key} reads {numbers[key]} and its bar is {bar} % full, |E1| + |E2| is {full:.3f}")
            fills[name, mode] = got["bars"][2]
            if mode == "co":
                continue
            # The words.
            troughs = {k: f"{abs(abs(e1[0] * d[0] + e1[1] * d[1]) - abs(e2[0] * d[0] + e2[1] * d[1])) / math.hypot(*d):.3f}" for k, d in (("max", best), ("normal", n))}
            if re.search(r"from [\d.]+ to [\d.]+", text) or len(re.findall(r"\d\.\d{3}", text)) > 6:
                fault(f"the words give a trough, a top and a swing, three rounded numbers: {text!r}")
            if f"trough at {troughs['max']}" not in text:
                fault(f"the words do not give the trough along n*, {troughs['max']}: {text!r}")
            if (numbers["normal"] == "0.000") != ("so there is no beat" in text):
                fault(f"TI_normal is {numbers['normal']} and the words are {text!r}")
            if "swings less" in text and not float(numbers["normal"]) < float(numbers["max"]):
                fault(f"'swings less' beside TI_max {numbers['max']} and TI_normal {numbers['normal']}")
            if re.search(r"TImax (equals|=) (hf|it)", text) and numbers["max"] != numbers["peak"]:
                fault(f"TI_max is said to equal hf_peak beside {numbers['max']} and {numbers['peak']}")
            # Both terms of hf_peak, with their numbers, and neither called the larger where they print the same.
            in_phase, anti = ("|E₁+E₂|", "in phase", plus), ("|E₁−E₂|", "in antiphase", minus)
            (a, when, _), (b, then, low) = (in_phase, anti) if plus > minus else (anti, in_phase)
            both = (f"hfpeak = {peak:.3f} is reached in phase, as |E₁+E₂|, and in antiphase, as |E₁−E₂|." if f"{plus:.3f}" == f"{minus:.3f}"
                    else f"hfpeak = {peak:.3f} is {a}, carriers {when}; {then} the field reaches {b} = {low:.3f}.")
            if both not in text or "turns" in text or "|E(t)|" in text:
                fault(f"|E1 + E2| is {plus:.4f}, |E1 - E2| {minus:.4f} and the words are {text!r}")
        page.locator('#vectors [data-mode="ti"]').click()
    # The longest words take no more lines than the first example's, or the trace would change its height under a drag.
    size, tall = page.viewport_size, {}
    for name in ("study", "his"):
        lab_state(page, name)
        for w, h in FIT_SIZES:
            page.set_viewport_size({"width": w, "height": h})
            settle(page)
            tall.setdefault((w, h), []).append(page.locator("#vectors [data-lab=caption]").evaluate("(e) => Math.round(e.getBoundingClientRect().height)"))
        page.set_viewport_size(size)
        settle(page)
    if uneven := {f"{w}x{h}": t for (w, h), t in tall.items() if t[0] != t[1]}:
        visit.faults.append(f"the words under the trace change their height, px: {uneven}")
    if abs(fills["opp", "ti"] / fills["opp", "co"] - 0.781 / 0.458) > 0.01:
        visit.faults.append(f"opp: hf_peak's bars are {fills['opp', 'ti']} and {fills['opp', 'co']} % full for 0.781 and 0.458 V/m")
    # Opposed fields by hand: their sum prints 0.000 and its bar is empty.
    lab_state(page, "eqpar")
    lab_drag(page, "n", (0.0, 1.15))
    lab_drag(page, "e2", (-0.3, 0.0))
    page.locator('#vectors [data-mode="co"]').click()
    settle(page)
    if page.evaluate(READOUT)["peak"] != "0.000\u00a0V/m" or page.evaluate(TRACE)["bars"][2]:
        visit.faults.append(f"opposed fields, carrier-only: hf_peak reads {page.evaluate(READOUT)['peak']}, its bar {page.evaluate(TRACE)['bars'][2]} %")


def check_equal_fields(visit: Visit) -> None:
    """Equal and opposed fields off the axes, by the keys: no NaN, TI_max = 2 |E1| (no other direction does better), along
    E1, in the order TI_normal <= TI_max <= hf_peak. First the two sequences that once read NaN and 0.000."""
    page = visit.page
    page.wait_for_selector("#vectors.is-live")

    def look(where: str) -> None:
        settle(page)
        reads = page.evaluate(READOUT)
        if "NaN" in page.locator("#vectors").inner_html():
            visit.faults.append(f"{where}: NaN on the page ({reads})")
            return
        e1, e2 = (lab_point(page.locator(f'#vectors [data-trace="{k}"]').evaluate(TIP), 1) for k in ("e1", "e2"))
        normal, most, peak = (float(reads[k].split()[0]) for k in ("normal", "max", "peak"))
        if abs(most - ti_max_by_hand(e1, e2)) > 0.000501 or not normal <= most <= peak:
            visit.faults.append(f"{where}: TI_normal {normal}, TI_max {most}, hf_peak {peak}; the best of all directions has {ti_max_by_hand(e1, e2):.4f}")
        off = abs(math.degrees(math.atan2(e1[1], e1[0])))  # n lies along x, n* along E1
        if math.dist(e1, e2) < 1e-6 and abs(float(reads["toBest"].rstrip("°")) - min(off, 180 - off)) > 0.051:
            visit.faults.append(f"{where}: n* is {reads['toBest']} from n, E1 {off:.2f}°")

    def keys(sequence: str) -> None:
        for key in sequence.split():
            page.keyboard.press({"^": "ArrowUp", ">": "ArrowRight", "<": "ArrowLeft"}.get(key, key))

    for sequence in ("1 ^ ^ 2 ^ ^", "1 " + "> " * 18 + "^ 2 " + "> " * 21 + "^ < < <"):
        page.locator('#vectors [data-preset="eqpar"]').click()
        settle(page)
        page.locator("#vectors [data-lab=vectors]").focus()
        keys(sequence)
        look(f"Equal, parallel, then {sequence}")
    for sign, start in (("equal", ""), ("opposed", "2 " + "< " * 60)):
        page.locator('#vectors [data-preset="eqpar"]').click()
        settle(page)
        page.locator("#vectors [data-lab=vectors]").focus()
        keys(start)
        for i in range(1, 31):
            page.keyboard.press("1")
            page.keyboard.press("ArrowUp")
            page.keyboard.press("2")
            page.keyboard.press("ArrowUp" if sign == "equal" else "ArrowDown")
            look(f"{sign} fields, {i} steps up")


def ti_max_by_hand(e1, e2) -> float:
    """The largest beat over directions a twentieth of a degree apart: within 1e-6 of TI_max for (nearly) parallel fields."""
    return max(2 * min(abs(e1[0] * c + e1[1] * s), abs(e2[0] * c + e2[1] * s)) for c, s in ((math.cos(t), math.sin(t)) for t in (math.radians(i / 20) for i in range(3600))))


def check_examples(visit: Visit) -> None:
    """An example stands chosen, and the head's note shows, while the fields and n are its own: a rotation clears it, a key
    that only selects does not; a click on another example wins over the head's data still on its way."""
    page = visit.page
    page.wait_for_selector("#vectors.is-live")
    chosen = lambda: [b.get_attribute("data-preset") for b in page.locator('#vectors [data-preset][aria-pressed="true"]').all()]  # noqa: E731
    noted = lambda: "no cortical surface" in page.locator("#vectors [data-lab=readout]").inner_text()  # noqa: E731

    def expect(where: str, names: list[str]) -> None:
        settle(page)
        if chosen() != names or noted() != (names == ["head"]):
            visit.faults.append(f"{where}: {chosen()} stands chosen and the head's note is {'there' if noted() else 'not there'}, expected {names}")

    page.locator("#lab-speed").select_option("2")
    for name in LAB_PRESETS:
        lab_state(page, name)
        expect(name, [name])
        page.locator("#vectors [data-lab=vectors]").focus()
        for key in ("1", "2", "n"):
            page.keyboard.press(key)
        expect(f"{name}, its fields only selected by the keys", [name])
        for spin in ("#lab-spin-n", "#lab-spin-e"):
            lab_state(page, name)
            before = [page.evaluate(HANDLE, "e1"), page.evaluate(HANDLE, "n")]
            page.locator(spin).check()
            page.locator("#vectors [data-play]").click()
            page.wait_for_function("(was) => ['e1', 'n'].some((k, i) => { const c = document.querySelector(`#vectors [data-handle=${k}]`); return Math.hypot(c.getAttribute('cx') - was[i][0], c.getAttribute('cy') - was[i][1]) > 0.2; })", arg=before)
            page.locator("#vectors [data-play]").click()
            page.locator(spin).uncheck()
            expect(f"{name}, after {spin}", [])
        lab_state(page, name)
        for i, (x0, y0, x1, y1) in page.locator("#vectors [data-lab=vectors] text").evaluate_all(
                "(ts) => ts.filter((t) => t.textContent.endsWith('V/m')).map((t) => { const b = t.getBBox(); return [t.textContent, [b.x, b.y, b.x + b.width, b.y + b.height]]; })"):
            for k in ("e1", "e2", "n"):
                cx, cy = page.evaluate(HANDLE, k)
                r = float(page.locator(f'#vectors [data-handle="{k}"]').get_attribute("r"))
                if math.dist((cx, cy), (min(max(cx, x0), x1), min(max(cy, y0), y1))) < r:
                    visit.faults.append(f"{name}: the ring's value {i} lies under {k}'s handle")
                if k != "n" and any(x0 < LAB_MIDDLE + (cx - LAB_MIDDLE) * t / 50 < x1 and y0 < LAB_MIDDLE + (cy - LAB_MIDDLE) * t / 50 < y1 for t in range(51)):
                    visit.faults.append(f"{name}: {k} strikes through the ring's value {i}")


def check_late_head(visit: Visit) -> None:
    """While the head's data is on its way the page says so, and an example clicked meanwhile stays; data that does not
    arrive is said, and another click asks again."""
    page = visit.page
    page.wait_for_selector("#vectors.is-live")
    held: list = []
    page.route("**/opening-thalamus.bin*", held.append)
    pressed = "[...document.querySelectorAll('#vectors [data-preset][aria-pressed=\"true\"]')].map((b) => b.dataset.preset).join()"
    said = lambda: page.locator("#vectors .lab__presets").inner_text()  # noqa: E731
    page.locator('#vectors [data-preset="head"]').click()
    settle(page)
    if "Loading" not in said():
        visit.faults.append("the example head's data is on its way and nothing says so")
    page.locator('#vectors [data-preset="orth"]').click()
    settle(page)
    with page.expect_response("**/opening-thalamus.bin*"):
        held.pop().continue_()
    page.wait_for_timeout(500)  # the point is that nothing happens
    if (now := page.evaluate(pressed)) != "orth" or "Loading" in said():
        visit.faults.append(f"clicked while the head's data was on its way, Equal, orthogonal gives way to it: {now} stands chosen")


def check_lost_head(visit: Visit) -> None:
    """The head's data does not arrive the first time: the page says so, and the next click asks again."""
    page = visit.page
    page.wait_for_selector("#vectors.is-live")
    page.locator('#vectors [data-preset="head"]').click()
    page.wait_for_timeout(500)
    if "did not load" not in page.locator("#vectors .lab__presets").inner_text():
        visit.faults.append("the example head's data did not arrive and nothing says so")
    lab_state(page, "head")
    if "did not load" in page.locator("#vectors .lab__presets").inner_text():
        visit.faults.append("the example head is there and the page still says it did not load")


def check_words(visit: Visit) -> None:
    """The list under the lab is a list: a | in a line makes a table of it, and its bold then shows as asterisks."""
    items = visit.page.locator("#reading + ul")
    if items.locator("li").count() < 4 or visit.page.locator("article table, main table").count() or items.locator("em").count() or "**" in items.inner_text():
        visit.faults.append(f"the list of what to look for is not a plain list: {items.inner_html() if items.count() else 'missing'}")
    if "in phase" not in (items.locator("li", has_text="Carrier-only").inner_text() if items.count() else ""):
        visit.faults.append("the list does not say that carrier-only is in phase")


LAB_DRAWS = """window.labDraws = 0;
addEventListener('DOMContentLoaded', () => new MutationObserver((list) => { labDraws += list.length; })
  .observe(document.getElementById('vectors'), { subtree: true, childList: true, attributes: true }));"""


def check_lab_motion(visit: Visit, moving: bool) -> None:
    """It plays from the start where motion is welcome, and with reduced motion it waits for Play and
    draws nothing meanwhile."""
    page = visit.page
    page.wait_for_selector("#vectors.is-live")
    settle(page)
    before = page.evaluate("[labDraws, +document.getElementById('lab-time').value]")
    page.wait_for_timeout(1500)  # the point is whether anything happens
    after = page.evaluate("[labDraws, +document.getElementById('lab-time').value]")
    pressed = page.locator("#vectors [data-play]").get_attribute("aria-pressed")
    if moving and (pressed != "true" or after[1] == before[1]):
        visit.faults.append(f"the lab does not play by itself (Play pressed: {pressed}, time {before[1]} then {after[1]})")
    if not moving and (pressed != "false" or after != before):
        visit.faults.append(f"with reduced motion the lab plays or draws by itself (Play pressed: {pressed}, {before} then {after})")


def lab_still(visit: Visit) -> None:
    """Without JavaScript the lab's still stands there and no control does."""
    page = visit.page
    still = page.locator("#vectors .lesson__still img:visible")
    if still.count() != 1:
        visit.faults.append(f"without JavaScript the lab shows {still.count()} still pictures")
        return
    page.wait_for_function("(e) => e.complete && e.naturalWidth", arg=still.element_handle(), timeout=30_000)
    if page.locator("#vectors button:visible, #vectors input:visible").count():
        visit.faults.append("without JavaScript the lab shows controls that do nothing")
    if "\\mathrm{TI}_{\\max}" not in page.content():
        visit.faults.append("without JavaScript the page loses its equations")


# The windows the whole lab must fit, under the header and with nothing to scroll: the maintainer's laptop
# (1223 x 756, a Retina screenshot of 2446 x 1512), the common laptop and desktop windows round it, narrow
# desktop windows, ultrawides and 4K at 100 % (where the page is drawn 1.75 times, _base.scss).
FIT_SIZES = ((1223, 756), (1280, 720), (1280, 800), (1366, 768), (1440, 800), (1440, 900), (1512, 860), (1536, 864),
             (1600, 900), (1680, 1050), (1920, 1080), (1920, 1200), (2560, 1080), (2560, 1440), (3440, 1440), (3840, 2160),
             (1024, 768), (1100, 800))
SHORT_SIZES = ((1440, 600), (1440, 640))  # shorter than the lab: the page scrolls, nothing shrinks below its floor
FIT_FLOORS = {"text": 12, "control": 30, "picture": 320}  # px: the smallest text, button or select, picture side
LAB_PRESETS = ("study", "eqpar", "uneqpar", "orth", "opp", "miss", "head")
# Every box of the lab, measured: the lab between the header's foot and the window's foot, no part of it
# outside it or with more to scroll than it shows, no text, button or select under its floor, the picture
# no smaller than its floor. SVG text is measured as drawn: its font size times the picture's scale.
FIT = r"""(floors) => {
  const lab = document.getElementById('vectors'), box = lab.getBoundingClientRect();
  const top = document.querySelector('.site-header').getBoundingClientRect().bottom;
  const faults = [];
  const name = (e) => e.tagName.toLowerCase() + (e.dataset.lab ? `[data-lab=${e.dataset.lab}]` : '') + ((e.getAttribute('class') || '').split(' ')[0] ? '.' + e.getAttribute('class').split(' ')[0] : '') + (e.textContent.trim() ? ` "${e.textContent.trim().slice(0, 24)}"` : '');
  if (box.top < top - 0.5 || box.bottom > innerHeight + 0.5)
    faults.push(`the lab runs from ${box.top.toFixed(0)} to ${box.bottom.toFixed(0)} px, the window shows ${top.toFixed(0)} to ${innerHeight}`);
  for (const e of lab.querySelectorAll('*')) {
    const r = e.getBoundingClientRect(), style = getComputedStyle(e);
    if (r.width < 1 || r.height < 1 || style.visibility !== 'visible') continue;
    if (r.left < box.left - 0.5 || r.right > box.right + 0.5 || r.top < box.top - 0.5 || r.bottom > box.bottom + 0.5)
      faults.push(`${name(e)} leaves the lab: ${r.left.toFixed(0)}..${r.right.toFixed(0)} x ${r.top.toFixed(0)}..${r.bottom.toFixed(0)}`);
    const svg = e instanceof SVGElement;
    if (!svg && e.scrollHeight > e.clientHeight + 1 && !['SELECT', 'INPUT'].includes(e.tagName))
      faults.push(`${name(e)} holds ${e.scrollHeight} px in ${e.clientHeight}`);
    if ([...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim())) {
      const size = parseFloat(style.fontSize) * (svg ? e.ownerSVGElement.getScreenCTM().a : 1);
      if (size < floors.text - 0.05) faults.push(`${name(e)} is ${size.toFixed(1)} px text`);
    }
    if (e.matches('button, select') && r.height < floors.control - 0.5) faults.push(`${name(e)} is ${r.height.toFixed(0)} px tall`);
  }
  const side = lab.querySelector('[data-lab=vectors]').getBoundingClientRect();
  if (Math.min(side.width, side.height) < floors.picture - 0.5) faults.push(`the picture is ${side.width.toFixed(0)} x ${side.height.toFixed(0)} px`);
  return faults;
}"""


def check_fit(visit: Visit, every: bool) -> None:
    """At each window of FIT_SIZES the whole lab is in view on arrival, under the header and above the
    window's foot, and stays so in both modes, with each example, playing and paused and with the hint open;
    nothing in it leaves it or scrolls, and its text, controls and picture keep their floors. ``every`` runs
    each example in each mode (the dark theme's visit); otherwise the first example in both modes. Below the
    range: a short wide window keeps the floors, and a phone does not scroll sideways."""
    page = visit.page
    page.wait_for_selector("#vectors.is-live")
    seen: dict[str, list[str]] = {}

    def measure(where: str, whole: bool = True) -> None:
        settle(page)
        for fault in page.evaluate(FIT, FIT_FLOORS):
            if whole or "the lab runs" not in fault:
                seen.setdefault(fault.split(":")[0] if " leaves " in fault else fault, []).append(where)

    def press(selector: str) -> None:  # by script: a click by the mouse would scroll the button into view
        page.evaluate("(s) => document.querySelector(s).click()", selector)

    for w, h in FIT_SIZES:
        page.set_viewport_size({"width": w, "height": h})
        page.evaluate("scrollTo(0, 0)")
        measure(f"{w}x{h} on arrival")
        title = page.evaluate("document.querySelector('.page__title').getBoundingClientRect().top")
        if not 0 < title < h:
            seen.setdefault("the page's heading is not in view on arrival", []).append(f"{w}x{h}")
        for mode in ("ti", "co"):
            press(f'#vectors [data-mode="{mode}"]')
            for name in LAB_PRESETS if every else LAB_PRESETS[:1]:
                press(f'#vectors [data-preset="{name}"]')
                page.wait_for_function("(n) => document.querySelector(`#vectors [data-preset=${n}]`).getAttribute('aria-pressed') === 'true'", arg=name)
                measure(f"{w}x{h} {mode} {name}")
        press('#vectors [data-mode="ti"]')
        press('#vectors [data-preset="study"]')
        press("#vectors [data-play]")
        measure(f"{w}x{h} play pressed")
        press("#vectors [data-play]")
        page.evaluate("(() => { const d = document.querySelector('#vectors details'); if (d) d.open = true; })()")
        measure(f"{w}x{h} hint open")
        page.evaluate("(() => { const d = document.querySelector('#vectors details'); if (d) d.open = false; })()")
    # Shorter than the range: the page may scroll, but nothing shrinks below its floor.
    for w, h in SHORT_SIZES:
        page.set_viewport_size({"width": w, "height": h})
        measure(f"{w}x{h}", whole=False)
    page.set_viewport_size({"width": 390, "height": 844})
    settle(page)
    if (wide := page.evaluate("document.documentElement.scrollWidth - innerWidth")) > 0:
        seen.setdefault(f"scrolls {wide} px sideways", []).append("390x844")
    for fault, where in seen.items():
        visit.faults.append(f"{fault} (at {', '.join(where[:3])}{f' and {len(where) - 3} more' if len(where) > 3 else ''})")


LAB_BOX = "(() => { const b = document.getElementById('vectors').getBoundingClientRect(); return [Math.round(b.width), Math.round(b.height)]; })()"


def check_live_box(visit: Visit, still: list[int] | None) -> None:
    """The live lab takes the box its still picture held (measured without JavaScript): no jump as it goes live."""
    visit.page.wait_for_selector("#vectors.is-live")
    settle(visit.page)
    live = visit.page.evaluate(LAB_BOX)
    if still is None or abs(live[0] - still[0]) > 1 or abs(live[1] - still[1]) > 1:
        visit.faults.append(f"the lab is {live[0]} x {live[1]} px live and {still} px as its still")


# The limits a reader moves the fields within, in rings (the outer ring is 1, `unit` V/m): |E1| + |E2| at most
# the outer ring, each field at least a twentieth of it (lab.js MOST and LEAST; tests/test_site_learn.py ties
# the two files together and to the picture's size).
LAB_MOST, LAB_LEAST = 1.0, 0.05
LIMIT_SIZES = ((1440, 900), (2560, 1440), (1223, 756), (1440, 600), (390, 844))
# Every mark of the picture and of the trace inside its own svg, as laid out (a clip does not hide a mark
# from this), no control of the bars under a mark, and the two tips in rings, read off their arrows.
LIMITS = r"""() => {
  const lab = document.getElementById('vectors'), faults = [], marks = [];
  const name = (e) => e.tagName.toLowerCase() + (e.dataset.trace ? `[data-trace=${e.dataset.trace}]` : '') + (e.textContent.trim() ? ` "${e.textContent.trim().slice(0, 24)}"` : '');
  for (const svg of lab.querySelectorAll('svg[data-lab]')) {
    const box = svg.getBoundingClientRect();
    for (const e of svg.querySelectorAll('line, path, circle, text')) {
      const r = e.getBoundingClientRect();
      if (!r.width && !r.height) continue;
      marks.push(r);
      const out = Math.max(box.left - r.left, r.right - box.right, box.top - r.top, r.bottom - box.bottom);
      if (out > 0.5) faults.push(`${name(e)} leaves the ${svg.dataset.lab} picture by ${out.toFixed(0)} px`);
    }
  }
  for (const c of lab.querySelectorAll('.lab__bar :is(button, input, select, output)')) {
    const q = c.getBoundingClientRect();
    if (q.width && marks.some((r) => r.left < q.right && r.right > q.left && r.top < q.bottom && r.bottom > q.top))
      faults.push(`a mark is drawn over ${c.matches('output') ? 'the clock' : name(c)}`);
  }
  const tip = (k) => {
    const head = lab.querySelector(`[data-trace=${k}] path`); // an arrow under 4 units has no head
    const [x, y] = head ? head.getAttribute('d').match(/M(-?[\d.e-]+),(-?[\d.e-]+)/).slice(1).map(Number) : [220, 220];
    return [(x - 220) / 170, (220 - y) / 170];
  };
  return { faults, e1: tip('e1'), e2: tip('e2') };
}"""


def check_lab_limits(visit: Visit) -> None:
    """No reach of the reader's hand draws outside the lab's two pictures. At each window of LIMIT_SIZES, for
    TI and carrier-only, paused and playing with both rotations on, each tip is dragged out beyond the
    limit, round the picture at two and a half rings, into the middle, and moved by the keys thirty steps each
    way and through the middle: every mark stays inside its own svg and off the controls, |E1| + |E2| never
    passes the outer ring and neither field gets under a twentieth of it; past the limit the held tip points
    where the pointer does at the length the other leaves (it slides along the limit), and the other field
    keeps its length. The example head (0.15 V/m at the outer ring) once more at 1440 x 900."""
    page = visit.page
    page.wait_for_selector("#vectors.is-live")
    svg = page.locator("#vectors [data-lab=vectors]")
    seen: dict[str, list[str]] = {}

    def press(selector: str) -> None:
        page.evaluate("(s) => document.querySelector(s).click()", selector)

    if page.locator("#vectors [data-play]").get_attribute("aria-pressed") == "true":
        press("#vectors [data-play]")  # it plays on arrival; the first round is paused

    def look(where: str) -> dict:
        settle(page)
        got = page.evaluate(LIMITS)
        for fault in got["faults"]:
            seen.setdefault(fault.split(" by ")[0], []).append(where)
        lengths = [math.hypot(*got["e1"]), math.hypot(*got["e2"])]
        if sum(lengths) > LAB_MOST + 1e-6:
            seen.setdefault("|E1| + |E2| passes the outer ring", []).append(f"{where} ({sum(lengths):.3f})")
        if min(lengths) < LAB_LEAST - 1e-6:
            seen.setdefault(f"a field is shorter than {LAB_LEAST} of the outer ring", []).append(f"{where} ({min(lengths):.3f})")
        return got

    def to_px(xy) -> tuple[float, float]:
        b = svg.bounding_box()
        return (b["x"] + (LAB_MIDDLE + xy[0] * LAB_RING) / 440 * b["width"], b["y"] + (LAB_MIDDLE - xy[1] * LAB_RING) / 440 * b["height"])

    def drag(k: str, path: list[tuple[float, float]], where: str) -> dict:
        other = "e2" if k == "e1" else "e1"
        start = look(where)
        page.mouse.move(*to_px(start[k]))
        page.mouse.down()
        for xy in path:
            page.mouse.move(*to_px(xy))
            got = look(where)
            room = LAB_MOST - math.hypot(*got[other])
            reach, held = math.hypot(*xy), math.hypot(*got[k])
            if abs(math.hypot(*got[other]) - math.hypot(*start[other])) > 1e-6:
                seen.setdefault(f"holding {k} changes the other field's length", []).append(where)
            if reach > room + 0.01 and abs(held - room) > 0.003:
                seen.setdefault(f"{k} held beyond the limit is not at the limit", []).append(f"{where} ({held:.3f}, room {room:.3f})")
            if reach > LAB_LEAST + 0.01:
                turn = math.degrees(math.atan2(got[k][1], got[k][0]) - math.atan2(xy[1], xy[0]))
                if abs((turn + 180) % 360 - 180) > 1.5:
                    seen.setdefault(f"{k} held does not point where the pointer is", []).append(f"{where} ({turn:.1f}°)")
        page.mouse.up()
        return look(where)

    def run(where: str) -> None:
        for k in ("e1", "e2"):
            press('#vectors [data-preset="study"]')
            at = look(where)[k]
            a = math.atan2(at[1], at[0])
            out = [(r * math.cos(a), r * math.sin(a)) for r in (0.6, 1.2, 2.5)]
            round_ = [(2.5 * math.cos(a + math.radians(15 * i)), 2.5 * math.sin(a + math.radians(15 * i))) for i in range(1, 25)]
            drag(k, out + round_ + [(0.0, 0.0), (0.01, 0.004)], f"{where}, {k} dragged")
            press('#vectors [data-preset="study"]')
            svg.focus()
            page.keyboard.press(k[1])
            for key in ("ArrowRight", "ArrowUp", "ArrowLeft", "ArrowDown"):
                for _ in range(30):
                    page.keyboard.press(f"Shift+{key}")
                look(f"{where}, {k} by the keys {key}")
            drag(k, [(0.3, 0.0)], f"{where}, {k} to the right")
            svg.focus()
            page.keyboard.press(k[1])
            for _ in range(14):
                page.keyboard.press("Shift+ArrowLeft")
                got = look(f"{where}, {k} by the keys through the middle")
            if got[k][0] > -0.2:
                seen.setdefault(f"{k} moved left by the keys stops at the middle", []).append(f"{where} ({got[k]})")

    for w, h in LIMIT_SIZES:
        page.set_viewport_size({"width": w, "height": h})
        svg.scroll_into_view_if_needed()
        for mode in ("ti", "co"):
            press(f'#vectors [data-mode="{mode}"]')
            run(f"{w}x{h} {mode} paused")
            for spin in ("#lab-spin-n", "#lab-spin-e", "#vectors [data-play]"):
                press(spin)
            run(f"{w}x{h} {mode} playing, rotating")
            for spin in ("#lab-spin-n", "#lab-spin-e", "#vectors [data-play]"):
                press(spin)
    page.set_viewport_size({"width": 1440, "height": 900})
    press('#vectors [data-mode="ti"]')
    press('#vectors [data-preset="head"]')
    page.wait_for_function("() => document.querySelector('#vectors [data-preset=head]').getAttribute('aria-pressed') === 'true'")
    head = look("the example head")
    at = head["e1"]
    a = math.atan2(at[1], at[0])
    drag("e1", [(2.5 * math.cos(a + math.radians(15 * i)), 2.5 * math.sin(a + math.radians(15 * i))) for i in range(25)], "the example head, e1 dragged")
    for fault, where in seen.items():
        visit.faults.append(f"{fault} (at {', '.join(where[:3])}{f' and {len(where) - 3} more' if len(where) > 3 else ''})")


# At one point: each bracket's two ends, and the same levels read off the drawn waves themselves, in px
# above their zero line: the fast wave's highest crest, the envelope's lowest and highest level.
BRACKETS = """() => { const box = (s) => document.querySelector('#beat ' + s).getBoundingClientRect();
  const path = (n) => document.querySelector(`#beat [data-trace=${n}]`);
  const levels = (n) => { const zero = path(n).closest('.traces__plot').querySelector('.traces__zero').getBoundingClientRect().bottom;
    const m = path(n).getScreenCTM();
    return path(n).getAttribute('d').split(/(?=M)/)[0].split(/[ML]/).filter(Boolean).map((p) => zero - (m.d * p.split(' ')[1] + m.f)); };
  const zero = box('.traces__zero').bottom, top = box('.traces__peak'), ti = box('.traces__swing');
  const line = (n) => zero - box(`.traces__line--${n}`).bottom;
  const level = (p) => 0.1 * 10 ** ((10 - document.querySelector(`#beat [data-trace=spectrum-sum] .spectrum__line--${p}`).getAttribute('y2') / 2) / 20);
  return { half: path('sum').closest('svg').clientHeight / 2, spectrum: [level('first'), level('second')], lines: [line('low'), line('high')], peak: [zero - top.bottom, zero - top.top], ti: [zero - ti.bottom, zero - ti.top],
    fast: Math.max(...levels('sum')), low: Math.min(...levels('envelope')), high: Math.max(...levels('envelope')) }; }"""


def check_sizes(visit: Visit, where: str, blue: float, yellow: float, swing: float, peak: float) -> None:
    """Along one direction the two fields add up to the peak, and TI_max is that peak less the trough,
    twice the weaker field (tests/test_site_demo.py holds the numbers to tit.calc).
    Each bracket and dashed line meets the wave it measures, and the envelope the fast wave's crests."""
    if abs(swing - 2 * min(blue, yellow)) > 0.016 or abs(peak - blue - yellow) > 0.016 or peak < swing - 0.011:
        visit.faults.append(f"{where}: TI_max {swing} and the peak {peak} do not fit fields of {blue} and {yellow} V/m")
    px = visit.page.evaluate(BRACKETS)
    # One scale at every point: the sum's plot ends at 0.3 V/m, and 0 dB is 0.1 V/m.
    if abs(px["fast"] / px["half"] * 0.3 - peak) > 0.006 + 0.3 / px["half"]:
        visit.faults.append(f"{where}: the sum is drawn {px['fast']} px high of {px['half']} for {peak} V/m")
    if max(abs(a - b) for a, b in zip(px["spectrum"], (blue, yellow))) > 0.007:
        visit.faults.append(f"{where}: the spectrum shows {px['spectrum']} V/m, the traces {blue} and {yellow}")
    for what, got, want in (
        ("the peak's bracket", px["peak"], (0, px["fast"])),
        ("TI_max's bracket", px["ti"], (px["low"], px["high"])),
        ("the dashed lines", px["lines"], (px["low"], px["high"])),
        ("the envelope's top", (px["high"],), (px["fast"],)),
    ):
        if max(abs(a - b) for a, b in zip(got, want)) > 1.1:
            visit.faults.append(f"{where}: {what} at {got} px, the wave at {want}")
    if abs((px["ti"][1] - px["ti"][0]) * peak - px["peak"][1] * swing) > 72 * 0.011 + peak:
        visit.faults.append(f"{where}: the brackets {px['ti']} and {px['peak']} px do not have the sizes {swing} and {peak} V/m")


def check_point(visit: Visit, expected: dict) -> None:
    """Near a pair that pair's field is the larger one and the swing is small; between them it is large. At
    the three named points the page reads out the data's fields along n*, peak, TI_max, lengths and angle.
    Any point of the slice can be read, by hand or with the arrow keys."""
    page = visit.page
    visit.near("beat")
    number = lambda name: float(re.search(r"[\d.]+", visit.text(f"#beat [data-says={name}]"))[0])  # noqa: E731
    spot = lambda: page.locator("#beat .beat__point").evaluate("(e) => [parseFloat(e.style.left), parseFloat(e.style.top)]")  # noqa: E731
    seen = {}
    for go in ("blue", "strongest", "yellow"):
        page.locator(f"#beat [data-go={go}]").click()
        blue, yellow, swing, peak = (number(n) for n in ("blue", "yellow", "swing", "peak"))
        seen[go] = (blue, yellow, swing)
        want = expected["beat"][go]
        v3 = lambda v: ("\u2212" if v < 0 else "") + f"{abs(v):.3f} V/m"  # noqa: E731  (Visit.text makes the no-break space a space)
        due = {"blue": v3(want["a"]) + " along n*", "yellow": v3(want["b"]) + " along n*", "peak": v3(want["peak"]), "swing": v3(want["tiMax"])}
        for name, text in due.items():
            visit.expect(f"beat, {go}, {name}", visit.text(f"#beat [data-says={name}]"), text)
        said = f": the two fields are {want['blue']:.3f} and {v3(want['yellow'])} long, {math.floor(want['angle'] + 0.5)}\u00b0 apart."
        if not visit.text("#beat [data-now]").endswith(said):
            visit.faults.append(f"beat, {go}: says {visit.text('#beat [data-now]')!r}, expected it to end {said!r}")
        check_sizes(visit, f"beat, {go}", blue, yellow, swing, peak)
    (b1, y1, s1), (_, _, s2), (b3, y3, s3) = seen.values()
    if not (b1 > 1.5 * y1 and y3 > 1.5 * b3 and s2 > max(s1, s3)):
        visit.faults.append(f"beat: the three points do not show what the text says: {seen}")
    area, read = page.locator("#beat canvas").bounding_box(), set()
    for x in range(2, 9):
        for y in range(1, 10):
            page.locator("#beat canvas").click(position={"x": area["width"] * x / 10, "y": area["height"] * y / 10})
            read.add(tuple(spot()))
            check_sizes(visit, f"beat, at {x / 10}, {y / 10} of the slice", *(number(n) for n in ("blue", "yellow", "swing", "peak")))
    if len(read) < 20:
        visit.faults.append(f"beat: only {len(read)} points of the slice were read")
    page.locator("#beat [data-go=strongest]").click()
    before = spot()
    page.locator("#beat canvas").focus()
    for _ in range(3):
        page.keyboard.press("ArrowLeft")
    if not spot()[0] < before[0]:
        visit.faults.append("beat: the arrow keys do not move the point")
    page.locator("#beat [data-go=strongest]").click()


MARKS = """() => {
  const token = (name) => { const e = document.body.appendChild(document.createElement('i')); e.style.color = `var(${name})`; const c = getComputedStyle(e).color; e.remove(); return c; };
  const [blue, yellow, beat] = ['--pair-a', '--pair-b-line', '--wave-envelope'].map(token);
  const due = { '#beat first': blue, '#beat second': yellow, '#beat envelope': beat, '#weaker blue': blue, '#weaker yellow': yellow,
    '#weaker beat': beat, '#direction e1': blue, '#direction e2': yellow, '#direction ti-max': beat, '#slow meet': beat };
  const faults = [];
  for (const [name, color] of Object.entries(due)) {
    const [lesson, trace] = name.split(' '), seen = getComputedStyle(document.querySelector(`${lesson} [data-trace="${trace}"]`)).stroke;
    if (seen !== color) faults.push(`the line ${name} is drawn in ${seen}, not ${color}`);
  }
  if (new Set(Object.values(due)).size < 3) faults.push('the two pairs and the beat do not have a color each');
  // FT7 and P7, the blue pair, stand on the left of the head; FT8 and P8, the yellow pair, on the right.
  for (const slice of document.querySelectorAll('#slow .slice, #beat .slice, #heads .slice')) {
    const c = slice.querySelector('canvas').getBoundingClientRect(), middle = (c.left + c.right) / 2;
    const x = (pair) => [...slice.querySelectorAll(`.slice-electrode--${pair}`)].map((e) => e.getBoundingClientRect().left);
    if (x('a').length !== 2 || x('b').length !== 2 || Math.max(...x('a')) > middle || Math.min(...x('b')) < middle)
      faults.push(`${slice.closest('.lesson').id}: the blue pair stands at ${x('a')}, the yellow at ${x('b')}, the middle is ${middle}`);
  }
  return faults;
}"""


def check_pictures(visit: Visit, expected: dict) -> None:
    """What a picture draws is what its words say: its colors, its sides, its scale and the beat's count."""
    page = visit.page
    for lesson in LESSONS:
        visit.near(lesson)
    visit.faults.extend(page.evaluate(MARKS))
    tops = {"slow": expected["slow"]["top"], "beat": expected["slow"]["top"], "deep": max(t["strongest"] for t in expected["levelSlice"]["turns"]), "heads": 0.25}
    for lesson, top in tops.items():
        # "AB": the heads lesson's two marks, which stand on its bar.
        if not re.search(rf" 0\.03 to(AB)? (≥ )?{top:.2f} V/m$", visit.text(f"#{lesson} .scale")):
            visit.faults.append(f"{lesson}: its color scale reads {visit.text(f'#{lesson} .scale')!r}, its picture is painted from 0.03 to {top:.2f} V/m")

    def heights(lesson: str, trace: str) -> list[float]:
        d = page.locator(f'#{lesson} [data-trace="{trace}"]').get_attribute("d")
        return [float(y) for y in re.findall(r"[ML]-?[\d.]+ (-?[\d.]+)", d)]

    def turns(ys: list[float]) -> int:
        """How often a line crosses the middle."""
        signs = [y > 0 for y in ys if y]
        return sum(a != b for a, b in zip(signs, signs[1:]))

    for second in (2000, 2010, 2025):
        slide(page, "#beat-second", second)
        beats = (second - 2000) * WINDOW
        one, two, both = (heights("beat", name) for name in ("first", "second", "sum"))
        if round(turns(two) - turns(one)) != round(2 * beats):
            visit.faults.append(f"beat at {second} Hz: the second current has {(turns(two) - turns(one)) / 2} cycles more than the first, expected {beats:.0f}")
        if any(abs(a + b - c) > 0.16 for a, b, c in zip(one, two, both)):
            visit.faults.append(f"beat at {second} Hz: the sum drawn is not the two currents added")
        swing = heights("beat", "envelope")[: len(one)]
        low = [abs(y) < 0.1 * max(map(abs, swing)) for y in swing]
        fades = sum(b and not a for a, b in zip(low, low[1:]))
        if fades != round(beats):
            visit.faults.append(f"beat at {second} Hz: the sum fades {fades} times in {WINDOW} s, the sentence says {second - 2000} times a second")
        # The sum has no line at the difference frequency, the rectified sum has, where the axis has that frequency.
        left = [
            page.locator(f'#beat [data-trace="spectrum-{name}"] .spectrum__line--beat').evaluate_all("es => es.map(e => +e.getAttribute('x1'))")
            for name in ("sum", "rectified")
        ]
        due = [round(470 * k * (second - 2000) / 80, 1) for k in range(1, 5) if 0 < k * (second - 2000) <= 80]
        if left[0] or any(abs(a - b) > 0.11 for a, b in zip(left[1], due)) or len(left[1]) != len(due):
            visit.faults.append(f"beat at {second} Hz: the spectra have slow lines at {left}, expected none and {due}")
    slide(page, "#split-above", 0)
    blue, yellow = heights("weaker", "blue"), heights("weaker", "yellow")
    if not (blue[0] < blue[-1] and yellow[0] > yellow[-1]):  # up is less
        visit.faults.append("weaker: the blue pair's field is not stronger on the left and the yellow pair's on the right")
    for split, share in ((-0.8, "0%"), (0, "50%"), (0.8, "100%")):
        slide(page, "#split-above", split)
        seen = page.locator("#split-above").evaluate("(e) => e.style.getPropertyValue('--at')")
        if seen != share:
            visit.faults.append(f"weaker: at {1 + split:.1f} mA the blue pair's part of the slider is {seen}, not {share}")


def check_arrival(visit: Visit) -> None:
    """The first lesson fits the first screen and takes its still picture's place without a jump."""
    page = visit.page
    page.wait_for_selector("#slow.is-live")
    settle(page)
    header = page.evaluate("document.querySelector('.site-header').offsetHeight")
    tall = page.evaluate("document.getElementById('slow').getBoundingClientRect().bottom")
    if tall > 678 + 1:
        visit.faults.append(f"the first lesson ends at {tall:.0f} px, below the first screen (678 px, header {header} px)")
    if (shifted := page.evaluate("shifted")) > 0.01:
        visit.faults.append(f"the first screen jumps while it loads: layout shift {shifted:.3f}")


def check_plays(visit: Visit) -> None:
    """Each lesson plays once as it comes into view and comes to rest without a word read out; then
    the page draws no more."""
    page = visit.page
    ended = {}  # when each play was seen to have ended, on the page's clock
    for lesson, (low, high) in PLAYS.items():
        page.locator(f"#{lesson} .lesson__picture").evaluate("(e) => e.scrollIntoView({ block: 'center', behavior: 'instant' })")
        # play.js marks the end of a play. A play lasts 2.6 to 10.4 s, and no frame may move a slider more
        # than 160 ms, so where one frame takes 2.4 s (CI in software rendering) the longest takes 156 s:
        # stillness for a while is no sign of an end there. A lesson that has not ended in 160 s does not
        # play; the rest would only wait as long, so the round ends with it.
        try:
            page.wait_for_selector(f"#{lesson}[data-played]", state="attached", timeout=160_000)
        except Exception:
            visit.faults.append(f"{lesson}: does not play when it comes into view, or does not come to rest")
            break
        settle(page)  # the slider's last value is noted in the next frame
        ended[lesson] = page.evaluate("performance.now()")
        way, far = page.evaluate("(id) => ways[id]", lesson), 0.1 * (high - low)
        if way["min"] > low + far or way["max"] < high - far:
            visit.faults.append(f"{lesson}: plays from {way['min']} to {way['max']}, not from {low} to {high}")
        if lesson in RESTS and abs(way["at"] - RESTS[lesson]) > 1e-9:
            visit.faults.append(f"{lesson}: rests at {way['at']}, not at {RESTS[lesson]}")
    # A play that has ended stays ended: no slider has moved since, while the later lessons played.
    for lesson, at in ended.items():
        way = page.evaluate("(id) => ways[id]", lesson)
        if way["since"] > at:
            visit.faults.append(f"{lesson}: moves again after its play ended, so it never rests at {RESTS.get(lesson, way['max'])}")
    if page.evaluate("sounds.length"):
        visit.faults.append("a lesson's play makes a sound")
    visit.near("search")
    if said := page.evaluate("said"):
        visit.faults.append(f"{len(said)} sentences are read out though nobody did anything: {said[0]!r}")
    try:
        page.wait_for_function("document.querySelector('#search img[data-film]').src.startsWith('blob:')", timeout=30_000)
    except Exception:
        visit.faults.append("search: its film does not play when it comes into view")
    page.wait_for_timeout(500)
    before = page.evaluate("draws")
    page.wait_for_timeout(2000)  # the point is that nothing happens
    drawn = page.evaluate("draws") - before
    if not before or drawn:
        visit.faults.append(f"at rest the page drew {drawn} times in 2 s ({before} before)")
    # Ten quick steps are one sentence, the last.
    page.locator("#direction-time").evaluate(
        "(e) => { for (let k = 0; k < 10; k++) { e.value = 20 + k; e.dispatchEvent(new Event('input', { bubbles: true })); } }"
    )
    page.wait_for_function("said.length", timeout=10_000)
    page.wait_for_timeout(1000)  # the point is that no more follows
    if page.evaluate("said") != [page.text_content("#direction [data-now]")]:
        visit.faults.append(f"direction: ten quick steps are read out as {page.evaluate('said')}")


def check_hand(visit: Visit) -> None:
    """A person's hand on the slider ends its movement where it is."""
    page = visit.page
    page.evaluate("document.getElementById('weaker').scrollIntoView({ block: 'center', behavior: 'instant' })")
    page.wait_for_function("ways.weaker?.at < -0.3", timeout=60_000)
    page.locator("#split-above").dispatch_event("pointerdown")
    settle(page)
    held = page.locator("#split-above").input_value()
    page.wait_for_timeout(1000)  # the point is that nothing happens
    if page.locator("#split-above").input_value() != held:
        visit.faults.append("weaker: its slider goes on moving under a person's hand")


def check_still(visit: Visit) -> None:
    """With reduced motion nothing moves by itself: each lesson starts where it would come to rest."""
    for lesson in (*LESSONS, "search"):
        visit.near(lesson)
    visit.page.wait_for_timeout(1500)  # the point is that nothing happens
    for lesson, way in visit.page.evaluate("ways").items():
        if way["min"] != way["max"] or lesson in RESTS and way["at"] != RESTS[lesson]:
            visit.faults.append(f"with reduced motion {lesson} moves from {way['min']} to {way['max']}, or does not rest at {RESTS.get(lesson)}")
    if visit.page.locator("#search img[data-film]").get_attribute("src").startswith("blob:"):
        visit.faults.append("with reduced motion the search's film plays")


def check_lazy(visit: Visit) -> None:
    """Data and scripts come only when their lesson comes near; sound only after a press."""
    page = visit.page
    settle(page)
    page.wait_for_timeout(1500)  # the point is that nothing more loads
    for name in ("learn-heads.bin", "heads.js", "direction.js", "lab.js", "search.js"):
        if any(url.endswith(name) for url in visit.asked):
            visit.faults.append(f"{name} loads before its lesson comes near")
    for lesson in LESSONS:
        visit.near(lesson)
    if not any(url.endswith("learn-heads.bin") for url in visit.asked):
        visit.faults.append("learn-heads.bin never loads")
    if page.evaluate("sounds.length"):
        visit.faults.append("a sound starts before anyone presses Listen")


TONE = 330  # Hz, the lower tone (learn/beat.js): the higher is TONE plus the beat
PITCHES = "(k) => oscillators.filter((o) => o.context === sounds[k]).map((o) => o.frequency.value).sort((a, b) => a - b)"


def check_listen(visit: Visit) -> None:
    """Listen sounds the beat the picture shows and keeps sounding while the slider moves: the same
    sound, its higher tone retuned. The button reads Stop meanwhile and keeps the focus; Stop, a hidden
    page and a lesson out of the window end the sound."""
    page = visit.page
    visit.near("beat")
    listen = page.locator("#beat [data-listen]")
    listen.focus()
    page.keyboard.press("Enter")
    try:
        page.wait_for_function("sounds.length === 1 && tones.length === 2", timeout=10_000)
    except Exception:
        visit.faults.append(f"beat: Listen starts {page.evaluate('sounds.length')} sounds with {page.evaluate('tones')} Hz")
        return
    low, high = sorted(page.evaluate("tones"))
    if (low, high) != (TONE, TONE + RESTS["beat"] - 2000):
        visit.faults.append(f"beat: the two tones are {low} and {high} Hz, not {RESTS['beat'] - 2000} Hz apart")
    if listen.text_content().strip() != "Stop" or not listen.evaluate("(e) => e === document.activeElement"):
        visit.faults.append(f"beat: while it sounds the button reads {listen.text_content().strip()!r} and has the focus: {listen.evaluate('(e) => e === document.activeElement')}")
    for second in (2030, 2003):
        slide(page, "#beat-second", second)
        want = [TONE, TONE + second - 2000]
        follows = f"({PITCHES})(0).every((f, i) => Math.abs(f - {want}[i]) < 0.5)"
        try:  # the tone glides there with a time constant of 30 ms; a busy machine renders its audio late
            page.wait_for_function(f"sounds.length !== 1 || sounds[0].state !== 'running' || {follows}", timeout=5000)
        except Exception:
            pass
        if page.evaluate("sounds.length") != 1 or page.evaluate("sounds[0].state") != "running":
            visit.faults.append(f"beat: moving the slider to {second} Hz ends the sound or starts another ({page.evaluate('sounds.length')} sounds, the first {page.evaluate('sounds[0].state')})")
            return
        if not page.evaluate(follows):
            visit.faults.append(f"beat: at {second} Hz the tones are {page.evaluate(PITCHES, 0)}, not {want}: the sound does not follow the slider")
    hide = "() => { for (const [k, v] of [['hidden', true], ['visibilityState', 'hidden']]) Object.defineProperty(document, k, { value: v, configurable: true }); document.dispatchEvent(new Event('visibilitychange')); }"
    for k, how, end in ((0, "Stop", None), (1, "a hidden page", hide), (2, "the lesson out of the window", "() => scrollTo({ top: 0, behavior: 'instant' })")):
        if end:
            visit.near("beat")
            listen.click()
            try:
                page.wait_for_function(f"sounds.length === {k + 1} && sounds[{k}].state === 'running'", timeout=10_000)
            except Exception:
                visit.faults.append(f"beat: Listen does not sound again after the sound ended ({page.evaluate('sounds.length')} sounds)")
                return
            page.evaluate(end)
        else:
            listen.click()
        try:  # the tones fade out over 0.3 s before the sound closes; a busy machine runs that timer late
            page.wait_for_function(f"sounds[{k}].state === 'closed'", timeout=5000)
        except Exception:
            visit.faults.append(f"beat: {how} does not end the sound")
            return
        page.evaluate("for (const k of ['hidden', 'visibilityState']) delete document[k]")
        if listen.text_content().strip() != "Listen":
            visit.faults.append(f"beat: after {how} the button reads {listen.text_content().strip()!r}")


def check_scale(visit: Visit) -> None:
    """The search lesson's film, and the still of its last frame without a script, stands with the
    color scale of its entry in scales.json, which says the file's numbers within the lesson's picture
    and covers nothing of the film (check_home.scale_faults)."""
    page = visit.page
    if page.evaluate("document.documentElement.classList.contains('js')"):
        visit.near("search")  # live
    scales = page.evaluate(check_home.SCALE_READ)
    want = ["ex"] if "ex" in check_home.SCALES else []
    if [s["name"] for s in scales] != want or not all(s["laid"] and s["opacity"] for s in scales):
        visit.faults.append(f"the page shows the color scales {[(s['name'], s['laid'] and s['opacity'] > 0) for s in scales]}, not {want}")
    visit.faults.extend(check_home.scale_faults(scales))


def stills(visit: Visit, without: str) -> None:
    """Each lesson's still picture stands there, large enough to read."""
    page = visit.page
    for lesson in LESSONS:
        still = page.locator(f"#{lesson} .lesson__still img:visible")
        if still.count() != 1:
            visit.faults.append(f"without {without}, {lesson} shows {still.count()} still pictures")
            continue
        still.scroll_into_view_if_needed()
        page.wait_for_function("(e) => e.complete", arg=still.element_handle(), timeout=30_000)
        if not still.evaluate("(e) => e.naturalWidth"):
            visit.faults.append(f"without {without}, {lesson}'s still picture does not load")
        wide, stage = still.bounding_box()["width"], page.locator(f"#{lesson} .lesson__stage").bounding_box()["width"]
        if wide < (300 if lesson in ("slow", "deep") else 0.98 * stage):  # those two are a slice, as high as the window allows
            visit.faults.append(f"without {without}, {lesson}'s still picture is {wide:.0f} px wide in a place of {stage:.0f} px")
        if page.locator(f"#{lesson} .lesson__control").first.is_visible():
            visit.faults.append(f"without {without}, {lesson} shows a control that does nothing")


def check_lost(visit: Visit) -> None:
    """Where a lesson's data did not arrive its still stays with a word about it, in the theme the
    visitor chose, not the system's; and the lesson tries again when it next comes near."""
    page = visit.page
    page.wait_for_selector("#slow .lesson__missing", timeout=30_000)
    still = page.locator("#slow .lesson__still img:visible")
    if still.count() != 1 or still.get_attribute("src").endswith("-dark.webp"):
        visit.faults.append("a visitor who chose the light theme in a dark system does not see the light still")
    page.evaluate("scrollTo({ top: document.documentElement.scrollHeight, behavior: 'instant' })")
    settle(page)
    page.evaluate("scrollTo({ top: 0, behavior: 'instant' })")
    page.wait_for_selector("#slow.is-live", timeout=30_000)
    if page.locator("#slow .lesson__missing").count():
        visit.faults.append("slow: says that it could not load after it did")


STILL_SCROLL = """() => new Promise((done) => {
  let [last, since] = [scrollY, performance.now()];
  const look = () => {
    if (scrollY !== last) [last, since] = [scrollY, performance.now()];
    if (performance.now() - since > 800) done(); else requestAnimationFrame(look);
  };
  look();
})"""


def check_link(visit: Visit) -> None:
    """The link to the search lands on it, with its button and its plot in view; nothing starts before
    the button is pressed, and the press starts the search (home/search.js)."""
    page = visit.page
    visit.near("search")
    with page.expect_navigation():
        page.locator("#search .lesson__words a[href$='#search']").click()
    page.wait_for_load_state("load")
    # The page scrolls to the section smoothly, once it has loaded: wait for that scroll to begin and to end.
    try:
        page.wait_for_function("scrollY > 0", timeout=20_000)
    except Exception:
        visit.faults.append("the link to the search does not scroll to it")
        return
    page.evaluate(STILL_SCROLL)
    landed = page.evaluate(
        "() => [document.getElementById('search').getBoundingClientRect().top, parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop)]"
    )
    if abs(landed[0] - landed[1]) > 40:
        visit.faults.append(f"the link to the search lands with the section's top at {landed[0]:.0f} px, not at {landed[1]:.0f} px")
    seen = page.evaluate("""() => { const header = document.querySelector('.site-header').getBoundingClientRect().bottom;
      const inside = (s) => { const r = document.querySelector(s).getBoundingClientRect(); return r.top >= header - 1 && r.bottom <= innerHeight + 1; };
      return { button: inside('#search [data-run]'), plot: inside('#search .plot__area') }; }""")
    if not all(seen.values()):
        visit.faults.append(f"the link to the search lands without all of these in view: {seen}")
    page.wait_for_timeout(1500)  # the point is that nothing starts
    if any(url.endswith("search.bin") for url in visit.asked) or page.locator("#search.is-live, #search[data-done]").count():
        visit.faults.append("the search starts by itself after the link, before its button is pressed")
    page.locator("#search [data-run]").click()
    try:
        page.wait_for_selector("#search[data-done]", timeout=90_000)
    except Exception:
        visit.faults.append("after the link, pressing the search's button does not run it")


SIDES = """() => {
  const marks = [...document.querySelectorAll('.slice__side')].map((e) => [e.textContent, e.closest('.lesson').id, e.getBoundingClientRect()]);
  const faults = marks.filter(([, , r]) => !r.width || r.left < 0 || r.right > innerWidth).map(([side, lesson]) => `${lesson}: no ${side} in sight`);
  marks.forEach(([a, lesson, p], i) => marks.slice(i + 1).forEach(([b, , q]) => {
    const [x, y] = [Math.max(p.left, q.left) - Math.min(p.right, q.right), Math.max(p.top, q.top) - Math.min(p.bottom, q.bottom)];
    if (x < 6 && y < 0) faults.push(`${lesson}: ${a} and ${b} run into each other`);
  }));
  // Seen from above, the head's left is on the left: L before the picture, R behind it.
  for (const slice of document.querySelectorAll('.slice')) {
    const c = slice.querySelector('canvas').getBoundingClientRect(), id = slice.closest('.lesson').id;
    const [l, r] = ['L', 'R'].map((side) => [...slice.querySelectorAll('.slice__side')].find((e) => e.textContent === side)?.getBoundingClientRect());
    if (!l || !r || l.right > c.left + 1 || r.left < c.right - 1) faults.push(`${id}: L does not stand on the left of the slice and R on its right`);
  }
  return marks.length < 8 ? [`only ${marks.length} side letters`] : faults;
}"""


def check_phone(visit: Visit) -> None:
    for lesson in LESSONS:
        visit.near(lesson)
    wide = visit.page.evaluate("document.documentElement.scrollWidth - innerWidth")
    if wide > 0:
        visit.faults.append(f"the page scrolls {wide} px sideways")
    visit.faults.extend(visit.page.evaluate(SIDES))


def main(site: Path, only: str = "", skip: str = "") -> int:
    from playwright.sync_api import sync_playwright

    expected = json.loads(EXPECTED.read_text())
    faults: list[str] = []
    ran: list[str] = []
    server = check_pages.serve(site, slow={})
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1", SILENT, *SOFTWARE])

        def run(name: str, steps, **context) -> None:
            if not re.search(only, name) or (skip and re.search(skip, name)):
                return
            ran.append(name)
            mine: list[str] = []
            visit = Visit(browser, server, mine, **context)
            try:
                steps(visit)
            except Exception as error:  # a missing element or a timeout is a fault of the page
                mine.append(f"stopped: {str(error).splitlines()[0]}")
            visit.context.close()
            faults.extend(f"{name}: {f}" for f in mine)
            print(f"{name}: {'clean' if not mine else f'{len(mine)} faults'}", flush=True)

        moving = {"reduced_motion": "no-preference"}
        run("written numbers", lambda v: check_written(v, expected))
        run("slow", lambda v: check_slow(v, expected))
        run("deep", lambda v: check_deep(v, expected))
        run("fast", check_fast)
        run("heads", lambda v: check_heads(v, expected))
        run("the two searches", check_ways, **moving)
        run("a point of the beat", lambda v: check_point(v, expected))
        run("pictures", lambda v: check_pictures(v, expected))
        run("controls", check_controls)
        run("physics", check_physics)
        run("direction", lambda v: check_direction(v, expected))
        lab = {"path": "learn/vectors/"}
        run("field vectors", lambda v: check_lab(v, expected), **lab)
        run("field vectors, the trace", check_trace, color_scheme="light", height=900, **lab)
        run("field vectors, the trace, dark", check_trace, color_scheme="dark", width=1223, height=756, **lab)
        run("field vectors, equal fields", check_equal_fields, **lab)
        run("field vectors, the examples", check_examples, height=900, **lab)
        run("field vectors, the head late", check_late_head, **lab)
        run("field vectors, the head lost", check_lost_head, lose=("**/opening-thalamus.bin*", 1), **lab)
        run("field vectors, its list", check_words, **lab)
        run("field vectors, playing", lambda v: check_lab_motion(v, True), script=[LAB_DRAWS], **lab, **moving)
        run("field vectors, reduced motion", lambda v: check_lab_motion(v, False), script=[LAB_DRAWS], **lab)
        run("field vectors, no JavaScript", lab_still, java_script_enabled=False, **lab)
        run("field vectors, phone", lambda v: v.faults.extend([f"scrolls {w} px sideways" for w in [v.page.evaluate("document.documentElement.scrollWidth - innerWidth")] if w > 0]), width=360, height=780, **lab)
        run("field vectors, in one view", lambda v: check_fit(v, True), color_scheme="dark", **lab, **moving)
        run("field vectors, in one view, light", lambda v: check_fit(v, False), color_scheme="light", **lab, **moving)
        run("field vectors, within its limits", check_lab_limits, color_scheme="dark", **lab, **moving)
        for w, h in ((1223, 756), (1920, 1080)):
            boxes: dict[str, list[int]] = {}
            run(f"field vectors, still {w}x{h}", lambda v: boxes.update(still=v.page.evaluate(LAB_BOX)), java_script_enabled=False, width=w, height=h, **lab)
            run(f"field vectors, live {w}x{h}", lambda v: check_live_box(v, boxes.get("still")), width=w, height=h, **lab)
        run("arrival", check_arrival, script=[SHIFTS], **moving)
        run("plays once", check_plays, script=[WAYS, COUNT], **moving)
        run("a hand on it", check_hand, script=[WAYS], **moving)
        run("reduced motion", check_still, script=[WAYS])
        run("lazy", check_lazy, script=[COUNT])
        run("listen", check_listen, script=[COUNT])
        run("no JavaScript", lambda v: stills(v, "JavaScript"), java_script_enabled=False)
        run("the film's scale", check_scale)
        run("the film's scale, a short window", check_scale, width=1288, height=500)  # the film at its smallest
        run("the film's scale, no JavaScript", check_scale, java_script_enabled=False)
        run("no data", check_lost, lose=("**/opening-thalamus.bin*", 1), color_scheme="dark", script=["localStorage.setItem('theme', 'light')"])
        for width in (320, 390):
            run(f"phone {width}", check_phone, width=width, height=844)
        # 1000 px tall: the button and the whole plot are in view at the jump's end, whatever the fonts make
        # of the words above them.
        run("the link to the search", check_link, width=390, height=1000, **moving)
        browser.close()
    server.close()
    for f in faults:
        print("FAULT", f)
    if not ran:
        faults.append("no check has such a name")
        print("FAULT", faults[-1])
    print(f"Learn page: {len(faults)} faults in {len(ran)} checks.")
    return 1 if faults else 0


if __name__ == "__main__":
    parts = check_pages.parts(sys.argv[2:]) if len(sys.argv) > 1 else None
    if parts is None or not (Path(sys.argv[1]) / "learn" / "index.html").is_file() or not (Path(sys.argv[1]) / "learn" / "vectors" / "index.html").is_file():
        print("usage: check_learn.py <built site> [--only PATTERN] [--skip PATTERN]")
        sys.exit(2)
    try:
        import playwright  # noqa: F401
        from PIL import Image  # noqa: F401
    except ImportError as missing:
        print(f"cannot check: {missing.name} is missing (pip install -r docs/tests/requirements.txt)")
        sys.exit(2)
    sys.exit(main(Path(sys.argv[1]), **parts))
