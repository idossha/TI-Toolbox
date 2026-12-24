#!/usr/bin/env python3
"""Serve the built site's pictures small, from the large originals in the repository.

The guide's screenshots are committed at full size (an app window at 2x is 2-4 MB as PNG) and
pages showed them in an 800 px column: one guide page downloaded 6.4 MB on its first view, and
pages jumped while pictures came in because no ``<img>`` said how big it was. Run after Jekyll,
like ``build_search_index.py``; it changes only the built site, never ``docs/``. For every
``<img>`` in the built pages that names a local PNG or JPEG:

* writes WebP copies at 800 and 1600 px wide (never wider than the original) and one at the
  original size, beside the original, which stays because other places link to it;
* sets ``src`` (800 px), ``srcset``, ``sizes`` (larger in a window that draws the page larger),
  ``width`` and ``height`` (the original's, so the
  page reserves the space before the picture arrives) and ``data-full`` (the full-size WebP,
  which ``assets/js/lightbox.js`` opens);
* leaves pictures that are already small (at most 800 px wide, or WebP would not be smaller)
  alone apart from ``width`` and ``height``, and does the same for GIFs and WebP files that
  were committed as WebP.

Running it twice gives the same bytes: a rewritten ``<img>`` names WebP and is not touched again.

    python docs/tests/optimize_images.py _site

Exit status: 0 done, 1 a picture the pages name is missing or unreadable, 2 no site.
"""

from __future__ import annotations

import os
import re
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Sequence
from urllib.parse import unquote

BASEURL = "/TI-Toolbox"
WIDTHS = (800, 1600)
COLUMN = 800  # the article column; figure--wide is 1000 (docs/_sass/_prose.scss)
# A window over 1920 x 1080 draws the page larger, up to 1.75 times (docs/_sass/_base.scss, html): there a
# column picture asks for the larger copy instead of being drawn past its pixels.
LARGE = "(min-width: 1921px) and (min-height: 1081px)"
LARGEST = 1.75
# Chosen 2026-12-15 by looking at 2x crops of v3/simulator-run-page.png at 800 px (11 px labels)
# and flex-search/flex-search_Normal_field.png at 1600 px (a smooth field, since removed). q70 blurred the labels,
# washed out the blue of the selected entry and flattened the field's facets; q80 matched the PNG
# at the size shown; q90 was 1.5x the bytes for no visible gain. Bytes, mean error /255:
#   labels 800 px: q70 11,580 (1.27), q80 14,532 (1.02), q90 21,780 (0.69); PNG 420,281 at 1600 px
#   field 1600 px: q70 89,794 (1.58), q80 118,672 (1.36), q90 203,810 (1.03); PNG 1,908,824
QUALITY = 80
METHOD = 4  # method 6 took 44 s here for 1.3% fewer bytes; 4 takes 5 s
SMALL_BYTES = 60_000  # below this a picture costs less than the work of replacing it
SOURCES = (".png", ".jpg", ".jpeg")

IMG = re.compile(r"<img\b[^>]*>", re.IGNORECASE)
ATTR = re.compile(r"""([^\s=/>]+)(?:\s*=\s*("[^"]*"|'[^']*'|[^\s>]+))?""")


def parse_img(tag: str) -> list[tuple[str, str | None]]:
    """The attributes of an ``<img>`` tag, in order, values unquoted."""
    inner = tag[4:-1].rstrip("/").strip()
    return [(m.group(1), None if m.group(2) is None else m.group(2).strip("\"'")) for m in ATTR.finditer(inner)]


def build_img(attrs: list[tuple[str, str | None]]) -> str:
    """An ``<img>`` tag from attributes; values are written back as they were read (already escaped)."""
    quote = lambda v: f"'{v}'" if '"' in v else f'"{v}"'
    return "<img " + " ".join(k if v is None else f"{k}={quote(v)}" for k, v in attrs) + ">"


def set_attrs(attrs: list[tuple[str, str | None]], new: dict[str, str]) -> list[tuple[str, str | None]]:
    """Replace or append attributes, keeping the order of the others."""
    out = [(k, new.pop(k.lower())) if k.lower() in new else (k, v) for k, v in attrs]
    return out + list(new.items())


def variant(url: str, width: int) -> str:
    """The URL of a WebP copy of a picture at one width: ``x.png`` -> ``x-800.webp``."""
    return re.sub(r"\.[A-Za-z]+$", f"-{width}.webp", url)


def plan(width: int, shown: int = COLUMN) -> list[int]:
    """The widths to write for an original this wide, shown at most ``shown`` CSS px wide; the last
    is the full-size copy. A picture shown small (the About portraits, 84 px) gets one copy at 3x."""
    if shown < COLUMN:
        small = min(3 * shown, width)
        return [small] + ([width] if width > small else [])
    return [w for w in WIDTHS if w < width] + [width]


def tag_width(attrs: dict[str, str | None]) -> int:
    """The widest an ``<img>`` says it is drawn: its width attribute when narrower than the column."""
    w = attrs.get("width") or ""
    return int(w) if w.isdigit() and int(w) < COLUMN else COLUMN


def display_width(attrs: dict[str, str | None], context: str) -> int:
    """The widest the picture is shown, in CSS px, for ``sizes``."""
    m = re.search(r"(?:^|;)\s*(?:max-)?width:\s*(\d+)px", attrs.get("style") or "")
    if m:
        return int(m.group(1))
    return 1000 if "figure--wide" in context else COLUMN


def local_file(site: Path, page: Path, src: str) -> Path | None:
    """The file a local ``src`` names, or None for external and data URLs."""
    if not src or re.match(r"^([a-z]+:|//|#)", src, re.IGNORECASE):
        return None
    path = unquote(src.split("#")[0].split("?")[0])
    if path.startswith(BASEURL + "/"):
        return site / path[len(BASEURL) + 1:]
    if path.startswith("/"):
        return site / path[1:]
    return page.parent / path


def encode(job: tuple[str, int, list[int]]) -> list[tuple[str, int]]:
    """Write the WebP copies of one original; returns (path, bytes) for each."""
    from PIL import Image

    source, width, widths = job
    out = []
    with Image.open(source) as im:
        icc = im.info.get("icc_profile")
        im = im.convert("RGBA" if im.mode in ("RGBA", "LA", "P", "PA") or "transparency" in im.info else "RGB")
        if im.mode == "RGBA" and im.getchannel("A").getextrema() == (255, 255):
            im = im.convert("RGB")  # an alpha channel that is all opaque only costs bytes
        for w in widths:
            target = Path(variant(source, w))
            if not target.exists() or target.stat().st_mtime < Path(source).stat().st_mtime:
                h = round(im.height * w / width)
                small = im if w == width else im.resize((w, h), Image.LANCZOS)
                small.save(target, "WEBP", quality=QUALITY, method=METHOD, icc_profile=icc or None, exact=False)
            out.append((str(target), target.stat().st_size))
    return out


def optimize(site: Path, log=print) -> tuple[int, dict[str, tuple[int, int, int]]]:
    """Rewrite every page; returns (missing pictures, {page: (before, after 1x, after 2x)})."""
    from PIL import Image

    pages = [p for p in sorted(site.rglob("*.html")) if not p.relative_to(site).as_posix().startswith("api/")]
    sizes: dict[Path, tuple[int, int]] = {}
    missing = 0
    found: list[tuple[Path, str, Path]] = []  # page, tag, file
    for page in pages:
        for tag in IMG.findall(page.read_text(encoding="utf-8")):
            attrs = dict((k.lower(), v) for k, v in parse_img(tag))
            file = local_file(site, page, attrs.get("src") or "")
            if file is None or file.suffix.lower() not in SOURCES + (".gif", ".webp"):
                continue
            if not file.is_file():
                log(f"missing: {page.relative_to(site)} names {attrs.get('src')}")
                missing += 1
                continue
            if file not in sizes:
                try:
                    with Image.open(file) as im:
                        sizes[file] = im.size
                except OSError as e:
                    log(f"unreadable: {file.relative_to(site)}: {e}")
                    missing += 1
                    continue
            found.append((page, tag, file))
    shown: dict[Path, int] = {}  # the widest each picture is drawn on any page
    for _, tag, file in found:
        shown[file] = max(shown.get(file, 0), tag_width(dict((k.lower(), v) for k, v in parse_img(tag))))

    def worth(file: Path) -> bool:
        return (file.suffix.lower() in SOURCES and file.stat().st_size > SMALL_BYTES
                and sizes[file][0] > plan(sizes[file][0], shown[file])[0])

    jobs = [(str(f), sizes[f][0], plan(sizes[f][0], shown[f])) for f in sorted({f for _, _, f in found if worth(f)})]
    made: dict[str, int] = {}
    with ProcessPoolExecutor() as pool:
        for result in pool.map(encode, jobs):
            made.update(result)
    # WebP that is not smaller than the original is not worth serving
    useless = {Path(src) for src, w, ws in jobs if made[variant(src, ws[0])] >= Path(src).stat().st_size}

    report: dict[str, tuple[int, int, int]] = {}
    for page in pages:
        text = page.read_text(encoding="utf-8")
        before = one = two = 0

        def rewrite(m: re.Match) -> str:
            nonlocal before, one, two
            tag = m.group(0)
            attrs = parse_img(tag)
            low = {k.lower(): v for k, v in attrs}
            file = local_file(site, page, low.get("src") or "")
            if file is None or file not in sizes:
                return tag
            w, h = sizes[file]
            size = file.stat().st_size
            before += size
            new = {} if low.get("width") and low.get("height") else {"width": str(w), "height": str(h)}
            if not worth(file) or file in useless:
                one += size
                two += size
                return build_img(set_attrs(attrs, new)) if new else tag
            src = low["src"]
            widths = plan(w, shown[file])
            listed = [x for x in widths if x <= WIDTHS[-1]] or [widths[0]]
            context = text[max(0, m.start() - 200):m.start()]
            dw = display_width(low, context)
            new |= {
                "src": variant(src, widths[0]),
                "srcset": ", ".join(f"{variant(src, x)} {x}w" for x in listed),
                "sizes": f"{shown[file]}px" if shown[file] < COLUMN else f"(max-width: {dw}px) 100vw, {LARGE} {round(dw * LARGEST)}px, {dw}px",
                "data-full": variant(src, w),
            }
            one += made[variant(str(file), widths[0])]
            two += made[variant(str(file), listed[-1])]
            return build_img(set_attrs(attrs, new))

        new_text = IMG.sub(rewrite, text)
        if new_text != text:
            page.write_text(new_text, encoding="utf-8")
        if before:
            report[page.relative_to(site).as_posix()] = (before, one, two)
    log(f"{len(jobs)} pictures served as WebP ({len(useless)} of them kept as they were: WebP was not smaller), "
        f"{len(sizes) - len(jobs)} small ones left alone; {len(made)} WebP files.")
    return missing, report


def main(argv: Sequence[str] | None = None, log=print) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1:
        print("usage: python docs/tests/optimize_images.py SITE", file=sys.stderr)
        return 2
    site = Path(args[0])
    if not (site / "index.html").is_file():
        print(f"error: no built site at {site}", file=sys.stderr)
        return 2
    started = time.monotonic()
    missing, report = optimize(site, log)
    total = [sum(v[i] for v in report.values()) for i in range(3)]
    log("Picture bytes the pages name, before -> after (1x: src, 2x: the widest in srcset); heaviest pages:")
    for page, (b, one, two) in sorted(report.items(), key=lambda kv: -kv[1][0])[:10]:
        log(f"  {b:>11,} -> {one:>10,} / {two:>10,}  {page}")
    log(f"  {total[0]:>11,} -> {total[1]:>10,} / {total[2]:>10,}  all {len(report)} pages with pictures, "
        f"{time.monotonic() - started:.1f} s on {os.cpu_count()} processors")
    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
