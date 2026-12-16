# /// script
# requires-python = ">=3.11"
# dependencies = ["playwright", "pillow"]
# ///
"""Take the home page's still pictures from its own live scenes.

A still stands in while a scene loads, and stays where one cannot run (no WebGL2, no JavaScript),
so it has to match the first frame: same camera, same field, same marks. Run it again after a change
to docs/assets/demo/ or docs/assets/js/home/, with the site being served (docs/serve.sh)::

    uv run --no-project dev/build_site_stills.py http://localhost:4000/ docs/assets/imgs/home

The marks take one grey that reads on the light and the dark page; everything else is transparent.
"""

import io
import sys
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

NEUTRAL = """
  :root { --color-bg: transparent !important; --cloud: rgba(98, 128, 200, 0.3) !important;
          --color-text: #7d8794 !important; }
  html, body { background: none !important; }
  .scene { width: 686px !important; height: 700px !important; color: #7d8794; }
  .scene canvas { transition: none !important; }
  .scene .scale, .plot__tick, .search__ring, .slice__side, .site-header { visibility: hidden !important; }
  .plot__area { border-color: transparent !important; }
"""

url, out = sys.argv[1], Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
with sync_playwright() as p:
    browser = p.chromium.launch(args=["--use-angle=metal", "--enable-gpu", "--ignore-gpu-blocklist"])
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
    browser.close()
