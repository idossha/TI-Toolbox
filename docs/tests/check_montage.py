#!/usr/bin/env python3
"""Check the Montage explorer (/learn/montage/) in a browser, as a visitor uses it.

The faults this prevents:

* with its data missing (it is not in the repository, docs/README.md) or a host that does not answer, the page
  keeps a dead Start button and says nothing; or without JavaScript it does not say what it needs;
* everything that ``check_montage.mjs`` holds: the layout at eleven window sizes in both themes, something heavy
  loading before Start, numbers that do not follow the currents, a picture that does not follow the numbers, a
  region's mean or focality other than ``expected.json``'s, the keyboard, another head, a lost WebGL context.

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


def check_lost(playwright, server) -> list[str]:
    """No data, wherever it should come from: Start says so and offers to try again. No script: the page says so."""
    faults: list[str] = []
    browser = check_pages.launch(playwright)
    page = browser.new_page()
    page.route(lambda url: DATA in url, lambda route: route.abort())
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
            faults = check_lost(p, server)
        for f in faults:
            print("FAULT", f)
        print(f"Montage explorer without data and without JavaScript: {len(faults)} faults.", flush=True)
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
