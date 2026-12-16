# /// script
# requires-python = ">=3.11"
# dependencies = ["playwright", "pillow"]
# ///
"""Take the still pictures of the home page and of /learn/ from their own live scenes.

A still stands in while a scene loads, and stays where one cannot run (no WebGL2, no JavaScript),
so it has to match the first frame: same camera, same field, same marks. Run it again after a change
to docs/assets/demo/, docs/assets/js/home/ or docs/assets/js/learn/, with the site being served
(docs/serve.sh); ``home`` or ``learn`` after the folder draws only that page's::

    uv run --no-project dev/build_site_stills.py http://localhost:4000/ docs/assets/imgs

The home page's marks take one grey that reads on the light and the dark page, and the rest of its
stills is transparent. A lesson's still has its page's background, so each theme has its own.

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
          --color-text: #7d8794 !important; --color-border-strong: #7d8794 !important; }
  html, body { background: none !important; }
  .scene { width: 686px !important; height: 700px !important; color: #7d8794; }
  .scene canvas { transition: none !important; }
  /* L and R keep a disc of their own, as on the page, so that they read where they lie on the head */
  .scene__side { background: #7d8794 !important; color: #ffffff !important; }
  .scene .scale, .scene-box .choices, .plot__tick, .search__ring, .slice__side, .site-header { visibility: hidden !important; }
  .plot__area { border-color: transparent !important; }
"""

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
    """Each lesson of /learn/ in both themes, at the moment or choice that shows what it teaches."""
    telling = {"slow": ("#slow-time", 250), "fast": ("#fast-frequency", 1), "heads": ('input[name="montage"]', 0)}
    for scheme, suffix in (("light", ""), ("dark", "-dark")):
        page = browser.new_page(
            viewport={"width": 1288, "height": 800}, device_scale_factor=2, reduced_motion="reduce", color_scheme=scheme
        )
        page.goto(url + "learn/")
        for lesson in page.locator(".lesson:has(.lesson__still)").all():
            name = lesson.get_attribute("id")
            lesson.scroll_into_view_if_needed()
            page.wait_for_selector(f"#{name}.is-live", timeout=60_000)
            control, value = telling.get(name, (None, None))
            if name == "heads":
                page.locator(control).nth(value).check(force=True)
            elif control:
                page.locator(control).evaluate(
                    "(e, v) => { e.value = v; e.dispatchEvent(new Event('input', { bubbles: true })); }", str(value)
                )
            page.wait_for_timeout(300)
            picture = Image.open(io.BytesIO(lesson.locator(".lesson__stage").screenshot()))
            picture.save(out / f"{name}{suffix}.webp", quality=88, method=6)
            print(f"{name}{suffix}.webp {picture.width}x{picture.height} {(out / f'{name}{suffix}.webp').stat().st_size / 1000:.0f} kB")


def home(browser, url: str, out: Path) -> None:
    page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=2, reduced_motion="reduce")
    page.goto(url)
    page.add_style_tag(content=NEUTRAL)
    page.wait_for_selector("#opening.is-live")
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
    for name, draw in (("home", home), ("learn", lessons)):
        if not only or name in only:
            (Path(imgs) / name).mkdir(parents=True, exist_ok=True)
            draw(browser, url, Path(imgs) / name)
    browser.close()
