# /// script
# requires-python = ">=3.11"
# dependencies = ["playwright", "pillow"]
# ///
"""Take the still pictures of the home page, of /learn/ and of /learn/vectors/ from their own live scenes.

A still stands in while a scene loads, and stays where one cannot run (no WebGL2, no JavaScript),
so it has to match the first frame: same camera, same field, same marks. Run it again after a change
to docs/assets/demo/, docs/assets/js/home/ or docs/assets/js/learn/, with the site being served
(docs/serve.sh); ``home``, ``learn`` or ``vectors`` after the folder draws only that page's::

    uv run --no-project dev/build_site_stills.py http://localhost:4000/ docs/assets/imgs

The home page's marks take one grey that reads on the light and the dark page, and the rest of its
stills is transparent. A lesson's still has its page's background, so each theme has its own.
search-input.webp is what the search's result shows until the button is pressed: the slice through the
first target with its outline and the 32 positions, drawn by the page's own slice.js.

It also draws social.jpg from the opening's still: the picture other sites and chat programs show
beside a link to a page of this site (1200x630, the size they all accept).
"""

import base64
import io
import sys
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

NEUTRAL = """
  :root { --color-bg: transparent !important; --cloud: rgba(98, 128, 200, 0.3) !important;
          --color-text: #7d8794 !important; --color-border-strong: #7d8794 !important; --electrode-line: #8b94a1 !important; }
  html, body { background: none !important; }
  .scene { width: 686px !important; height: 700px !important; color: #7d8794; }
  .scene canvas { transition: none !important; }
  /* L and R keep a disc of their own, as on the page, so that they read where they lie on the head */
  .scene__side { background: #7d8794 !important; color: #ffffff !important; }
  .scene .scale, .scene-box .choices, .plot__tick, .search__ring, .slice__side, .site-header { visibility: hidden !important; }
  .plot__area { border-color: transparent !important; }
"""

INPUT = r"""async () => {
  const root = document.getElementById('search');
  const base = document.querySelector("script[src*='home/home.js']").src.replace(/home\.js.*/, '');
  const { load } = await import(base + 'field.js');
  const { createSlice, electrodeMark, stand } = await import(base + 'slice.js');
  const { head, data } = await load(root.dataset.file);
  const t = 'thalamus';
  const box = root.querySelector('.slice');
  box.querySelectorAll('img').forEach((e) => (e.style.display = 'none'));
  const canvas = box.querySelector('canvas');
  canvas.style.display = 'block';
  const slice = createSlice(canvas, { scan: head.scan, t1: data[t + 'T1'], field: head.slice, inside: data[t + 'Inside'],
    outline: head.targets[t].skin, range: [0.04, 0.3] });
  canvas.style.aspectRatio = String(slice.aspect);
  await new Promise(requestAnimationFrame);
  slice.paint(new Float32Array(data[t + 'Inside'].length));
  slice.trace(head.targets[t].outline, '#ffffff', 0.9);
  head.pool.forEach((name, i) => {
    const mark = electrodeMark('');
    box.append(mark);
    stand(mark, slice, head.stands[i].slice(0, 3), head.stands[i].slice(3));
  });
}"""

SOCIAL = """<!doctype html><meta charset="utf-8"><style>
  @font-face {{ font-family: Jost; src: url({font}); font-weight: 100 900; }}
  body {{ margin: 0; width: 1200px; height: 630px; overflow: hidden; background: #16181c; color: #eef0f4;
         display: grid; grid-template-columns: 590px 610px; align-items: center; }}
  div {{ padding-left: 64px; }}
  b {{ display: flex; align-items: center; gap: 14px; font: 500 34px/1 Jost; }}
  b img {{ width: 44px; border-radius: 50%; }}
  h1 {{ margin: 44px 0 0; }} .nowrap {{ white-space: nowrap; }} h1 {{ font: 500 50px/1.12 Jost; letter-spacing: -0.01em; }}
  p {{ margin: 28px 0 0; font: 400 23px/1.45 -apple-system, "Segoe UI", sans-serif; color: #99a1ae; }}
  .still {{ height: 606px; }}
</style><div><b><img src="{icon}">TI-Toolbox</b>
<h1>An integrated, <span class="nowrap">open-source</span> platform for temporal interference research</h1>
<p>Plan, simulate and analyze stimulation on a real head. Free for macOS, Windows and Linux.</p></div><img class="still" src="{still}">"""


def data(path: Path, kind: str) -> str:
    return f"data:{kind};base64,{base64.b64encode(path.read_bytes()).decode()}"


def lessons(browser, url: str, out: Path) -> None:
    """Each lesson of /learn/ in both themes, where it rests: with reduced motion it starts there."""
    for scheme, suffix in (("light", ""), ("dark", "-dark")):
        page = browser.new_page(
            viewport={"width": 1288, "height": 800}, device_scale_factor=2, reduced_motion="reduce", color_scheme=scheme
        )
        page.goto(url + "learn/")
        # Cropped to the slice and its letters, so that the still has the live picture's size on a phone too.
        page.add_style_tag(content=".lesson__stage--slice { width: 412px; justify-self: center; }")
        for lesson in page.locator(".lesson:has(.lesson__still)").all():
            name = lesson.get_attribute("id")
            lesson.scroll_into_view_if_needed()
            page.wait_for_selector(f"#{name}.is-live", timeout=60_000)
            page.wait_for_timeout(300)
            picture = Image.open(io.BytesIO(lesson.locator(".lesson__stage").screenshot()))
            picture.save(out / f"{name}{suffix}.webp", quality=80, method=6)
            print(f"{name}{suffix}.webp {picture.width}x{picture.height} {(out / f'{name}{suffix}.webp').stat().st_size / 1000:.0f} kB")


def vectors(browser, url: str, out: Path) -> None:
    """The Field vectors lab in both themes, its first example 0.15 of the way through its two beats."""
    for scheme, suffix in (("light", ""), ("dark", "-dark")):
        page = browser.new_page(
            viewport={"width": 1288, "height": 900}, device_scale_factor=2, reduced_motion="reduce", color_scheme=scheme
        )
        page.goto(url + "learn/vectors/")
        page.wait_for_selector("#vectors.is-live", timeout=60_000)
        # The still stands where a control does nothing: no hint to open, and no rule over it.
        page.add_style_tag(content="#vectors .lab__hint { visibility: hidden; } #vectors .lab__grid { border-top-color: transparent; }")
        page.locator("#lab-time").evaluate("(input) => { input.value = '150'; input.dispatchEvent(new Event('input')); }")
        page.wait_for_timeout(300)
        picture = Image.open(io.BytesIO(page.locator("#vectors .lab__grid").screenshot()))
        picture.save(out / f"vectors{suffix}.webp", quality=80, method=6)
        print(f"vectors{suffix}.webp {picture.width}x{picture.height} {(out / f'vectors{suffix}.webp').stat().st_size / 1000:.0f} kB")


def home(browser, url: str, out: Path) -> None:
    page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=2, reduced_motion="reduce")
    page.goto(url)
    page.add_style_tag(content=NEUTRAL)
    page.wait_for_selector("#opening.is-live")
    # What goes in: the first target's slice with no field, its outline, and the positions in grey.
    page.evaluate(INPUT)
    page.wait_for_timeout(300)
    png = page.locator("#search .slice").screenshot(omit_background=True)
    Image.open(io.BytesIO(png)).save(out / "search-input.webp", quality=88, method=6)
    print(f"search-input.webp {(out / 'search-input.webp').stat().st_size / 1000:.0f} kB")
    page.click("[data-run]")
    page.wait_for_selector("#search[data-done]", timeout=60_000)
    page.wait_for_timeout(500)
    for selector, name in (
        ("#opening .scene", "opening"),
        ("#search .plot__area", "search-cloud"),
        ("#search .slice", "search-slice"),
    ):
        png = page.locator(selector).screenshot(omit_background=True)
        picture = Image.open(io.BytesIO(png))
        picture.save(out / f"{name}.webp", quality=88, method=6)
        print(f"{name}.webp {picture.width}x{picture.height} {(out / f'{name}.webp').stat().st_size / 1000:.0f} kB")
    assets = Path(__file__).resolve().parents[1] / "docs/assets"
    card = browser.new_page(viewport={"width": 1200, "height": 630})
    card.set_content(
        SOCIAL.format(
            font=data(assets / "fonts/jost-latin.woff2", "font/woff2"),
            icon=data(assets / "imgs/icon.png", "image/png"),
            still=data(out / "opening.webp", "image/webp"),
        )
    )
    card.evaluate("document.fonts.ready")
    card.screenshot(path=out / "social.jpg", type="jpeg", quality=88)
    print(f"social.jpg 1200x630 {(out / 'social.jpg').stat().st_size / 1000:.0f} kB")


url, imgs, *only = sys.argv[1:]
with sync_playwright() as p:
    browser = p.chromium.launch(args=["--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist"])
    for name, draw, folder in (("home", home, "home"), ("learn", lessons, "learn"), ("vectors", vectors, "learn")):
        if not only or name in only:
            (Path(imgs) / folder).mkdir(parents=True, exist_ok=True)
            draw(browser, url, Path(imgs) / folder)
    browser.close()
