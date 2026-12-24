#!/usr/bin/env python3
"""Check the Montage explorer (/learn/montage/) in a browser, as a visitor uses it.

The faults this prevents:

* with its data missing (it has a repository of its own, docs/README.md) or a host that does not answer, the page
  keeps a dead Start button and says nothing; or without JavaScript it does not say what it needs;
* on arrival the head's place has no height, or Start lies under something: the first layout of WebKit 27.2 did not
  stretch the grid's columns, on every window from 1180 x 820, until the window changed size. An older WebKit does
  not show this fault, so the check asks for WEBKIT, which the Playwright of requirements.txt brings;
* everything that ``check_montage.mjs`` holds: the layout at eleven window sizes in both themes, something heavy
  loading before Start, numbers that do not follow the currents, a picture that does not follow the numbers, a
  region's mean or focality other than ``tests/site_explorer/``'s, the keyboard, another head, a lost WebGL context.

The second part is a node script: it uses the page's own modules, and node comes with Playwright::

    python docs/tests/check_montage.py _site                       both parts, in Chromium
    python docs/tests/check_montage.py _site --lost                the first part alone, which needs no data
    python docs/tests/check_montage.py _site --engine webkit --sizes '[[1288, 626]]' --shots FOLDER

Exit status: 0 clean, 1 faults, 2 cannot check. Without the data the second part is not run, and that is a 2.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

import check_pages

PAGE = "learn/montage/"
DATA = "assets/explorer/"
AWAY = "ti-toolbox-heads/"  # where a site without the heads reads them
WEBKIT = (27, 2)  # the oldest that shows the fault of the first layout


def check_lost(playwright, server) -> list[str]:
    """No data, wherever it should come from: Start says so and offers to try again. No script: the page says so."""
    faults: list[str] = []
    browser = check_pages.launch(playwright)
    page = browser.new_page()
    page.route(lambda url: DATA in url or AWAY in url, lambda route: route.abort())
    page.goto(server.url + PAGE)
    failed, start = page.locator("[data-failed]"), page.locator("[data-start]")
    if failed.is_visible():
        faults.append("says that the data failed before anyone pressed Start")
    try:
        start.click(timeout=15_000)
        failed.wait_for(state="visible", timeout=15_000)
        if "did not load" not in failed.inner_text():
            faults.append(f"without its data the page says {failed.inner_text()!r}")
        if start.is_disabled() or start.inner_text() != "Try again":
            faults.append(f"without its data the button reads {start.inner_text()!r}, enabled: {start.is_enabled()}")
    except Exception as error:
        faults.append(f"without its data: {str(error).splitlines()[0]}")
    plain = browser.new_context(java_script_enabled=False).new_page()
    plain.goto(server.url + PAGE)
    if "needs JavaScript" not in plain.locator("main").inner_text():
        faults.append("without JavaScript the page does not say that it needs it")
    browser.close()
    return faults


def check_arrival(playwright, server) -> list[str]:
    """At its first layout, in Chromium and in WebKit: the head's place has half the window's height, a quarter on an
    upright one, and Start can be pressed."""
    faults: list[str] = []
    for engine in ("chromium", "webkit"):
        if engine == "webkit" and not Path(playwright.webkit.executable_path).exists():
            print("NOT RUN: the arrival in WebKit, which is not installed.")
            continue
        browser = check_pages.launch(playwright) if engine == "chromium" else playwright.webkit.launch()
        if engine == "webkit" and tuple(int(n) for n in browser.version.split(".")[:2]) < WEBKIT:
            faults.append(f"WebKit {browser.version} is older than {WEBKIT[0]}.{WEBKIT[1]} and misses the fault this looks for")
        for w, h in ((390, 844), (768, 1024), (1288, 626), (1440, 900), (1920, 1080)):
            page = browser.new_page(viewport={"width": w, "height": h})
            page.route(lambda url: AWAY in url, lambda route: route.abort())  # nothing else keeps WebKit offline
            page.goto(server.url + PAGE)
            page.wait_for_selector("[data-start]:enabled")
            tall, free = page.evaluate("""() => { const b = document.querySelector('[data-start]'), r = b.getBoundingClientRect();
              return [document.querySelector('[data-view]').getBoundingClientRect().height / innerHeight,
                      document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2) === b]; }""")
            if tall < (0.5 if w > h else 0.25) or not free:
                faults.append(f"{engine} {w}x{h}: the head has {tall:.0%} of the window's height, Start is {'free' if free else 'covered'}")
            page.close()
        browser.close()
    return faults


def main() -> int:
    parser = argparse.ArgumentParser(description="Check the Montage explorer in a browser.")
    parser.add_argument("site", type=Path)
    parser.add_argument("--lost", action="store_true")
    parser.add_argument("--engine", choices=("chromium", "webkit"), default="chromium")
    parser.add_argument("--sizes", help="windows as JSON; all eleven without it")
    parser.add_argument("--shots", help="a folder for screenshots")
    args = parser.parse_args()
    if not (args.site / PAGE / "index.html").is_file():
        print(f"cannot check: no {PAGE} in {args.site}")
        return 2
    try:
        import playwright
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("cannot check: playwright is missing (pip install -r docs/tests/requirements.txt)")
        return 2
    server = check_pages.serve(args.site, slow={})
    try:
        with sync_playwright() as p:
            faults = check_lost(p, server) + check_arrival(p, server)
        for f in faults:
            print("FAULT", f)
        print(f"Montage explorer on arrival, without data and without JavaScript: {len(faults)} faults.", flush=True)
        if args.lost or faults:
            return 1 if faults else 0
        if not (args.site / DATA / "heads.json").is_file():
            print(f"NOT RUN: the numbers, the pictures and the layout. {DATA}heads.json is not in {args.site}.")
            return 2
        driver = Path(playwright.__file__).parent / "driver"
        env = os.environ | {"HOST": server.url, "PAGE": PAGE, "PLAYWRIGHT": str(driver / "package"), "ENGINE": args.engine}
        if args.sizes:
            env["SIZES"] = args.sizes
        script = [str(driver / "node"), str(Path(__file__).with_suffix(".mjs")), *([args.shots] if args.shots else [])]
        failed = subprocess.run(script, env=env).returncode
        print(f"Montage explorer in {args.engine}: {'FAULT, see above' if failed else 'clean'}.")
        return 1 if failed else 0
    finally:
        server.close()


if __name__ == "__main__":
    sys.exit(main())
