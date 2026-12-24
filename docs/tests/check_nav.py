#!/usr/bin/env python3
"""Fail the docs build when the navigation loses a page or mixes the two audiences.

The guide is for people who use the toolbox and ``developers`` for people who build on it
(``docs/_data/nav.yml``); developer pages keep their ``/wiki/`` addresses, so only the list
says which is which. Before the lists were checked, a new page appeared in no sidebar and was
reachable only from search, and a user's "Next" button led into developer pages. This guard
reads the sources and the built site:

* every page under ``wiki/``, ``installation/``, ``releases/`` and ``learn/`` with a permalink is
  listed exactly once, in the sidebar its layout belongs to (``wiki`` pages in ``wiki`` or
  ``developers``), or is in ``EXCEPTIONS`` with the reason; a page under ``learn/`` belongs in the
  ``learn`` list whatever its layout (the header's Learn TI menu, ``_includes/nav-key.html``);
* every address the navigation lists (header, footer, sidebars) is a built page, and has the
  anchor the address names;
* a header entry with ``menu: true`` names, in ``nav``, a list whose pages include the entry's own
  address (the entry stays a link to the first of them, and the header marks it on all of them);
* no user page's sidebar or pager leads to a developer page, and the reverse;
* links inside user pages to developer pages are printed, and at most ``MAX_CROSS``.

    python docs/tests/check_nav.py _site --source docs

Needs PyYAML (``docs/tests/requirements.txt``). Exit status: 0 clean, 1 a rule is broken,
2 nothing to check.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Sequence

BASEURL = "/TI-Toolbox"
# Pages with a permalink that are deliberately in no sidebar.
EXCEPTIONS = {
    "/search/": "the search page, reached from the search box on every page",
    "/wiki/scripting/": "an old address that forwards to Notebooks",
    "/about/": "in the header and footer, not in a section",
    "/publications/": "in the header and footer, not in a section",
}
RELEASE_PAGE = re.compile(r"^/releases/v\d+\.\d+\.\d+/$")  # each release, linked from Releases and the changelog
SIDEBAR_OF = {"wiki": ("wiki", "developers"), "installation": ("installation",), "releases": ("releases",)}
SIDEBAR_OF_DIR = {"learn/": ("learn",)}  # the menu's list, not the layout: Field vectors is a page, the others docs
MAX_CROSS = 8  # user pages may point a curious reader at developer pages, but rarely
FRONT = re.compile(r"---[ \t]*\r?\n(.*?)\r?\n---", re.S)


def sources(docs: Path) -> dict[str, tuple[str, str]]:
    """{permalink: (source path, layout)} for the pages under wiki/, installation/, releases/ and learn/."""
    pages = {}
    for path in sorted(docs.glob("*/*.md")) + sorted(docs.glob("*/*.html")):
        rel = path.relative_to(docs).as_posix()
        if not rel.startswith(("wiki/", "installation/", "releases/", *SIDEBAR_OF_DIR)):
            continue
        m = FRONT.match(path.read_text(encoding="utf-8", errors="ignore"))
        if not m:
            continue
        link = re.search(r"^permalink:\s*[\"']?([^\"'\s]+)", m.group(1), re.M)
        layout = re.search(r"^layout:\s*[\"']?([^\"'\s]+)", m.group(1), re.M)
        if link:
            pages[link.group(1)] = (rel, layout.group(1) if layout else "")
    return pages


def items(entries: list) -> list[dict]:
    """The link items of a sidebar, children included, groups left out."""
    out = []
    for e in entries:
        if "url" in e:
            out.append(e)
        out += items(e.get("children", []))
    return out


def listing(nav: dict) -> dict[str, list[str]]:
    """{url: [sidebars that list it]}."""
    where: dict[str, list[str]] = {}
    for key, section in nav.items():
        if isinstance(section, dict) and "items" in section:
            for e in items(section["items"]):
                where.setdefault(e["url"], []).append(key)
    return where


def placement_faults(pages: dict[str, tuple[str, str]], where: dict[str, list[str]]) -> list[str]:
    """Pages listed nowhere, twice, or in the wrong sidebar."""
    faults = []
    for url, (rel, layout) in sorted(pages.items()):
        lists = where.get(url, [])
        if url in EXCEPTIONS or RELEASE_PAGE.match(url):
            if lists:
                faults.append(f"{rel}: {url} is an exception ({EXCEPTIONS.get(url, 'a release page')}) but is listed in {lists}")
            continue
        if not lists:
            faults.append(f"{rel}: {url} is in no sidebar of _data/nav.yml (list it, or add it to EXCEPTIONS with a reason)")
        elif len(lists) > 1:
            faults.append(f"{rel}: {url} is listed {len(lists)} times ({lists})")
        elif lists[0] not in next((v for d, v in SIDEBAR_OF_DIR.items() if rel.startswith(d)), SIDEBAR_OF.get(layout, ())):
            faults.append(f"{rel}: {url} has layout {layout!r} but is listed in {lists[0]!r}")
    return faults


def menu_faults(nav: dict) -> list[str]:
    """Header entries with a menu whose list is missing, empty or leaves out the entry's own page."""
    faults = []
    for e in nav.get("header", []):
        if not e.get("menu"):
            continue
        section = nav.get(e.get("nav"))
        urls = [i["url"] for i in items(section["items"])] if isinstance(section, dict) and section.get("items") else []
        if not urls:
            faults.append(f"header entry {e.get('title')!r} has a menu but nav {e.get('nav')!r} names no list with pages")
        elif e.get("url") not in urls:
            faults.append(f"header entry {e.get('title')!r} links to {e.get('url')}, which its menu {e['nav']!r} does not list")
    return faults


def nav_urls(nav: dict) -> list[str]:
    """Every site address the navigation names: header, footer and sidebars."""
    urls = [e["url"] for e in nav.get("header", [])]
    urls += [i["url"] for col in nav.get("footer", []) for i in col.get("items", [])]
    urls += list(listing(nav))
    return [u for u in urls if u.startswith("/")]


def built(site: Path, url: str) -> bool:
    """Whether the address is a built page, which has the anchor the address names."""
    page, _, anchor = url.partition("#")
    path = site / page.lstrip("/")
    if page.endswith("/"):
        path /= "index.html"
    return path.is_file() and (not anchor or f'id="{anchor}"' in path.read_text(encoding="utf-8", errors="ignore"))


def links(html: str, start: str, end: str | None = None) -> list[str]:
    """The site paths (without BASEURL, anchors or queries) linked between two markers."""
    i = html.find(start)
    if i < 0:
        return []
    j = html.find(end, i) if end else -1
    part = html[i:j if j > 0 else None]
    hrefs = re.findall(r'<a\b[^>]*\bhref="([^"]+)"', part)
    out = []
    for h in hrefs:
        h = h.split("#")[0].split("?")[0]
        if h.startswith(BASEURL + "/"):
            out.append(h[len(BASEURL):])
    return out


def audience_faults(site: Path, user: set[str], dev: set[str]) -> tuple[list[str], list[str]]:
    """(sidebar or pager links across the audiences, content links from user to developer pages)."""
    faults, cross = [], []
    for url in sorted(user | dev):
        page = site / url.lstrip("/") / "index.html"
        if not page.is_file() or url.startswith("/api/"):
            continue
        html = page.read_text(encoding="utf-8", errors="ignore")
        other, mine = (dev, "user") if url in user else (user, "developer")
        chrome = links(html, 'class="docs__sidebar"', "</aside>") + links(html, 'class="docs__pager"', "</nav>")
        for target in chrome:
            if target in other:
                faults.append(f"{url}: a {mine} page whose sidebar or pager leads to {target}")
        if url in user:
            content = links(html, 'class="wiki-content-inner"', 'class="docs__pager"')
            cross += [f"{url} -> {t}" for t in dict.fromkeys(content) if t in dev]
    return faults, cross


def main(argv: Sequence[str] | None = None, log=print) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 3 or args[1] != "--source":
        print("usage: python docs/tests/check_nav.py SITE --source DOCS", file=sys.stderr)
        return 2
    site, docs = Path(args[0]), Path(args[2])
    try:
        import yaml
    except ImportError:
        print("error: PyYAML is not installed (pip install -r docs/tests/requirements.txt)", file=sys.stderr)
        return 2
    nav_file = docs / "_data" / "nav.yml"
    if not nav_file.is_file() or not (site / "index.html").is_file():
        print(f"error: need {nav_file} and a built site at {site}", file=sys.stderr)
        return 2
    nav = yaml.safe_load(nav_file.read_text(encoding="utf-8"))
    pages = sources(docs)
    if not pages:
        print(f"error: no pages with a permalink under {docs}", file=sys.stderr)
        return 2
    where = listing(nav)
    faults = placement_faults(pages, where) + menu_faults(nav)
    faults += [f"_data/nav.yml lists {u}, which is not a built page" for u in dict.fromkeys(nav_urls(nav)) if not built(site, u)]
    dev = {e["url"] for e in items(nav["developers"]["items"])}
    user = {u for u, lists in where.items() if "developers" not in lists and u.startswith("/wiki/")}
    found, cross = audience_faults(site, user, dev)
    faults += found
    log(f"{len(cross)} link(s) from user pages into developer pages (at most {MAX_CROSS}):")
    for c in cross:
        log(f"  {c}")
    if len(cross) > MAX_CROSS:
        faults.append(f"{len(cross)} links from user pages into developer pages, more than {MAX_CROSS}")
    if faults:
        print(f"{len(faults)} navigation fault(s):", file=sys.stderr)
        for f in faults:
            print(f"  {f}", file=sys.stderr)
        return 1
    log(f"Navigation holds: {len(pages)} pages placed, {len(set(nav_urls(nav)))} listed addresses built, "
        f"{len(user)} user and {len(dev)} developer pages kept apart.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
