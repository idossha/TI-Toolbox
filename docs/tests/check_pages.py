#!/usr/bin/env python3
"""Open every built page in headless Chromium, served the way GitHub Pages serves it.

Every other guard reads HTML. These faults passed all of them, on this site or on one built
the same way, because only a browser sees them:

* one wrong style rule blanks a page while its text is still in the HTML: every page needs
  exactly one visible ``<h1>`` that nothing covers;
* pictures that work at ``/`` and break under ``/TI-Toolbox/``: the server answers only under
  the published path, with a 404 (and the site's ``404.html``) everywhere else;
* text that jumps on a first visit because the heading font or a picture came late: the
  server delays fonts and pictures, and the layout shift must stay under 0.1;
* a picture with no reserved space, no alt text, or that never loads, or that is drawn out of
  shape (``data-stretch`` marks a plot, whose axes may stretch);
* a page wider than its window at any width from 320 px, a heading as small as the text, a script
  error, a request that fails;
* a heading alone at the foot of the first screen of a page the header leads to, at any window size
  from 1024 x 600 to 2560 x 1440 or on a phone;
* a multi-megabyte file on the first view: bytes are counted at the server, per page;
* a diagram whose part shows nothing, another part's text, or text outside a phone's window, or
  that lights other lines or marks than its in and out lists in ``_data/pipeline.yml`` say;
* a theme that flashes white on the next page, a menu a phone cannot open, a skip link or a
  focus ring that is not there, sidebar groups that stay shut without JavaScript, motion that
  ignores prefers-reduced-motion;
* a header menu that does not open by pointer, key or tap, does not close on Escape, hides under the
  page, or lists other links than ``_data/nav.yml``; a sidebar whose page's group is shut or whose
  entry is out of view at first paint, that forgets the reader's open and closed groups, or whose
  lines between the columns are missing, thick, short or where they should not be;
* a fold whose text looks like the article's: no line from its summary to its end, text that moves
  sideways as it opens, or a focus ring cut off by its box;
* a header whose search field shows its words cut short, or whose theme switch or GitHub link is
  squeezed, covered or past the page's edge, between the phone header and a wide window;
* on a computer screen of ``SCREENS``, from a 1280 x 720 laptop (or 1920 x 1080 zoomed to 150 %) to 4K at
  100 %, a page that scrolls sideways or a header entry past the window or covered; on a window larger than
  1920 x 1080, a page that sits small in its middle (its content, or its first full-screen section, keeps
  less than 70 % of its share of a 1920 x 1080 window); a line of text over 95 characters at 1920 x 1080 or
  3840 x 2160; or a picture drawn more than 1.25 times its own pixels at 3840 x 2160.

Each page runs in a fresh browser context (a first visit) in both themes at 390, 768 and
1440 px. Third-party hosts never answer: the browser resolves no name except the local server
(``--host-resolver-rules``), so the check never depends on the network. A failed request to a
host in ``EXPECTED_ABSENT`` is allowed; to any other host it is a fault. What that leaves
unchecked is written beside each host.

The harness (``serve``, ``launch``, ``canvas_pixels``) is meant for ``check_home.py`` too.

Run against a built site (after ``optimize_images.py``)::

    python docs/tests/check_pages.py _site [--workers N] [--only wiki/simulator/]

Needs ``pip install -r docs/tests/requirements.txt`` and ``playwright install chromium``.
Exit status: 0 clean, 1 faults, 2 cannot check (no site, no browser).
"""

from __future__ import annotations

import gzip
import hashlib
import io
import mimetypes
import os
import queue
import re
import sys
import threading
import time
import uuid
from email.utils import formatdate
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable, Sequence
from urllib.parse import quote, unquote, urljoin, urlsplit

BASE = "/TI-Toolbox/"
WIDTHS = (390, 768, 1440)
THEMES = ("light", "dark")
HEIGHT = 900
MAX_SHIFT = 0.1

# Hosts that never answer during the check, and what that leaves unchecked.
EXPECTED_ABSENT = {
    "cdn.jsdelivr.net": "KaTeX and Mermaid: typeset maths and drawn diagrams (pages show the source, as offline)",
    "www.googletagmanager.com": "Google Analytics",
    "www.google-analytics.com": "Google Analytics",
    "www.youtube.com": "the embedded tutorial videos",
    "www.youtube-nocookie.com": "the embedded tutorial videos",
    "i.ytimg.com": "video thumbnails",
    "unpkg.com": "model-viewer, the 3D model on the Blender and 3D export page",
    "api.github.com": "today's stars and forks beside the GitHub link (the build's numbers stay without them)",
    # With its folder: the site itself is on this host too, and must never be asked for by its full address.
    "idossha.github.io/ti-toolbox-heads": "the Montage explorer's heads (docs/README.md; check_montage.py has them)",
}

# Bytes the first view (1440 px, light, nothing cached) may download, by page type, with every lazy
# picture, which MEASURE makes load. Measured 2026-12-15 after optimize_images.py: guide pages
# 0.10-1.3 MB except Brain atlases (4.5 MB of volumes, a fault), installation 0.10-0.13 MB, releases
# 0.10-0.24 MB, About 0.61 MB; 2026-12-16: the home page 2.4 MB (1.0 MB before anyone scrolls; the
# story's film, two files of 5.8 MB together, is not in it), Learn TI 0.83 MB, 0.39 MB of it the data of its first two
# lessons; 2026-12-23: the changelog 0.66 MB, with four pictures for the next version. A picture for the other theme is not counted. Each limit leaves room for about one more picture.
BYTE_LIMITS = {
    "home": 3_000_000,
    "learn": 950_000,
    "guide": 1_500_000,
    "install": 600_000,
    "releases": 750_000,
    "other": 800_000,
}

# Server-side delays that make a first visit honest: a heading font or a picture that arrives
# after the first layout moves the text, as it does on a real connection.
SLOW = {"font": 0.3, "image": 0.15}

TYPES = {  # what GitHub Pages sends where Python's table differs or is missing
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".xml": "application/xml",
    ".svg": "image/svg+xml",
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".webp": "image/webp",
    ".wasm": "application/wasm",
    ".glb": "model/gltf-binary",
    ".gz": "application/gzip",
    ".ipynb": "application/octet-stream",
    ".mp4": "video/mp4",
    ".webm": "video/webm",
}
COMPRESSED = re.compile(r"^(text/|application/(javascript|json|xml)|image/svg)")


# ---------------------------------------------------------------- the server


class Server:
    """A local GitHub Pages: ``url`` is the site's address, ``bytes(tag)`` what a context fetched."""

    def __init__(self, site: Path, base: str = BASE, slow: dict | None = None):
        self.site, self.base, self.slow = site.resolve(), base, SLOW if slow is None else slow
        self._bytes: dict[str, int] = {}
        self._lock = threading.Lock()
        # Every file and folder the site has, by its path below the base: a request is looked up here,
        # so no part of it ever reaches the filesystem or a header.
        self.files: dict[str, Path] = {}
        self.dirs: dict[str, str] = {"": ""}
        for f in self.site.rglob("*"):
            rel = f.relative_to(self.site).as_posix()
            if f.is_file():
                self.files[rel] = f
            elif f.is_dir():
                self.dirs[rel] = rel
        server = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_):  # quiet
                pass

            def do_HEAD(self):
                server._answer(self, head=True)

            def do_GET(self):
                server._answer(self, head=False)

        class Quiet(ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, request, client_address):
                if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):  # a browser that hung up
                    super().handle_error(request, client_address)

        self.httpd = Quiet(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_port}{base}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()

    def bytes(self, tag: str) -> int:
        with self._lock:
            return self._bytes.get(tag, 0)

    def resolve(self, path: str) -> tuple[int, Path | None, str | None]:
        """(status, file, redirect) for a URL path, as GitHub Pages answers it."""
        path = unquote(urlsplit(path).path)
        if path + "/" == self.base:
            return 301, None, self.base
        if not path.startswith(self.base):
            return 404, None, None
        rel = path[len(self.base):]
        folder = self.dirs.get(rel.rstrip("/"))
        if folder is not None:
            if rel and not rel.endswith("/"):
                return 301, None, self.base + folder + "/"
            rel = f"{folder}/index.html" if folder else "index.html"
        file = self.files.get(rel) or (None if folder is not None else self.files.get(rel + ".html"))
        if file:
            return 200, file, None
        return 404, self.files.get("404.html"), None

    def _answer(self, h: BaseHTTPRequestHandler, head: bool) -> None:
        status, file, redirect = self.resolve(h.path)
        headers: dict[str, str] = {}
        body = b"Not Found"
        ctype = "text/plain; charset=utf-8"
        if redirect:
            headers["Location"] = redirect
            body = b""
        elif file:
            ctype = TYPES.get(file.suffix.lower()) or mimetypes.guess_type(file.name)[0] or "application/octet-stream"
            body = file.read_bytes()
            etag = '"%s"' % hashlib.md5(body).hexdigest()[:16]
            headers |= {"ETag": etag, "Cache-Control": "max-age=600", "Last-Modified": formatdate(file.stat().st_mtime, usegmt=True)}
            if status == 200:
                headers["Accept-Ranges"] = "bytes"
                if h.headers.get("If-None-Match") == etag:
                    status, body = 304, b""
                elif m := re.fullmatch(r"bytes=(\d*)-(\d*)", h.headers.get("Range", "")):
                    start, end = m.groups()
                    size = len(body)
                    first = int(start) if start else max(0, size - int(end or 0))
                    last = min(int(end), size - 1) if start and end else size - 1
                    if first >= size or first > last:
                        status, body = 416, b""
                        headers["Content-Range"] = f"bytes */{size}"
                    else:
                        status, body = 206, body[first:last + 1]
                        headers["Content-Range"] = f"bytes {first}-{last}/{size}"
            kind = "font" if ctype.startswith("font/") else "image" if ctype.startswith("image/") else ""
            if kind and status in (200, 206):
                time.sleep(self.slow.get(kind, 0))
        if body and status in (200, 404) and COMPRESSED.match(ctype) and "gzip" in h.headers.get("Accept-Encoding", ""):
            body = gzip.compress(body, mtime=0)
            headers["Content-Encoding"] = "gzip"
            headers["Vary"] = "Accept-Encoding"
        h.send_response(status)
        h.send_header("Content-Type", ctype)
        h.send_header("Content-Length", str(len(body)))
        for k, v in headers.items():
            h.send_header(k, v)
        h.end_headers()
        if head or status == 304:
            return
        tag = h.headers.get("x-check")
        for i in range(0, len(body), 65536):  # count what the browser read, not what it was offered
            part = body[i:i + 65536]
            self._count(tag, len(part))  # before it is sent: whoever has read it may ask for the count at once
            try:
                h.wfile.write(part)
            except ConnectionError:  # the browser stopped reading: a video needs only its first bytes to show
                self._count(tag, -len(part))
                return

    def _count(self, tag: str | None, n: int) -> None:
        if tag:
            with self._lock:
                self._bytes[tag] = self._bytes.get(tag, 0) + n


def parts(args: list[str]) -> dict[str, str] | None:
    """``--only`` and ``--skip`` of check_home.py and check_learn.py, patterns of their checks' names, so that
    parts of one can run beside each other; None if the words are others."""
    known = {"--only": "only", "--skip": "skip"}
    if len(args) % 2 or not set(args[::2]) <= set(known):
        return None
    return {known[k]: v for k, v in zip(args[::2], args[1::2])}


def serve(site: Path, base: str = BASE, slow: dict | None = None) -> Server:
    """Serve a built site as GitHub Pages does; ``slow={}`` turns the delays off."""
    return Server(site, base, slow)


# ---------------------------------------------------------------- the browser


def launch(playwright):
    """Headless Chromium that resolves no host name: nothing reaches the network."""
    return playwright.chromium.launch(args=["--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1"])


def canvas_pixels(locator, settle: float = 0.25, tries: int = 20):
    """The pixels a canvas shows, as a Pillow RGBA image, once two readings agree.

    Read from the composited element, so it works for WebGL without preserveDrawingBuffer.
    Raises TimeoutError when the picture keeps changing.
    """
    from PIL import Image  # only check_home.py needs Pillow here

    last = None
    for _ in range(tries):
        png = locator.screenshot(animations="disabled")
        if png == last:
            return Image.open(io.BytesIO(png)).convert("RGBA")
        last = png
        time.sleep(settle)
    raise TimeoutError("the canvas did not settle")


INIT = """
window.__shift = 0;
new PerformanceObserver(l => { for (const e of l.getEntries()) if (!e.hadRecentInput) window.__shift += e.value; })
  .observe({ type: 'layout-shift', buffered: true });
requestAnimationFrame(() => {
  const r = document.documentElement;
  window.__first = { theme: r.dataset.theme || '', bg: getComputedStyle(r).backgroundColor };
});
// The first frame that shows a sidebar: is the group that holds the page open, is the page's entry in
// view in the list (null where the list is folded away, on a phone), and does anything in it move.
(function sidebar() {
  const s = document.getElementById('docs-sidebar'), a = s && s.querySelector('.sidebar-nav a.is-active');
  if (!a || !document.querySelector('.docs__article')) return document.readyState === 'complete' || requestAnimationFrame(sidebar);
  const g = a.closest('.sidebar-nav__group'), b = s.getBoundingClientRect(), e = a.getBoundingClientRect();
  window.__sidebar = {
    entry: a.textContent.trim(),
    group: !g || (g.classList.contains('is-open') && g.firstElementChild.getAttribute('aria-expanded') === 'true'),
    seen: getComputedStyle(s).display === 'none' ? null
      : e.height > 0 && e.top >= b.top && e.bottom <= b.bottom && getComputedStyle(a).visibility === 'visible',
    moving: document.getAnimations().filter(x => s.contains(x.effect?.target)).length,
  };
})();
"""

MEASURE = """async () => {
  const name = e => e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + (e.classList[0] ? '.' + e.classList[0] : '');
  const shown = e => {
    const r = e.getBoundingClientRect();
    if (r.width < 1 || r.height < 1 || getComputedStyle(e).visibility !== 'visible') return false;
    for (let a = e; a; a = a.parentElement) if (+getComputedStyle(a).opacity === 0) return false;
    return true;
  };
  const out = { shift: window.__shift, faults: [] };
  // sideways scroll, and what sticks out
  const root = document.documentElement;
  if (root.scrollWidth > root.clientWidth + 1) {
    const clipped = e => { for (let a = e.parentElement; a && a !== document.body; a = a.parentElement) if (getComputedStyle(a).overflowX !== 'visible') return true; return false; };
    const wide = [...document.body.querySelectorAll('*')].filter(e => e.getBoundingClientRect().right > root.clientWidth + 1 && !clipped(e));
    const outer = wide.filter(e => !wide.includes(e.parentElement)).slice(0, 3).map(name);
    out.faults.push(`scrolls sideways by ${root.scrollWidth - root.clientWidth} px (${outer.join(', ')})`);
  }
  // one visible h1, not covered
  const h1 = [...document.querySelectorAll('h1')].filter(shown);
  if (h1.length !== 1) out.faults.push(`${h1.length} visible <h1>`);
  else {
    const h = h1[0];
    h.scrollIntoView({ block: 'center', behavior: 'instant' });  // the site scrolls smoothly otherwise
    const range = document.createRange(); range.selectNodeContents(h);
    const r = range.getClientRects()[0] || h.getBoundingClientRect();
    const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    if (!hit || !(h === hit || h.contains(hit))) out.faults.push(`the <h1> is covered by ${hit ? name(hit) : 'nothing on screen'}`);
    const c = getComputedStyle(h).color.match(/[\\d.]+/g).map(Number);
    if (c.length > 3 && c[3] === 0) out.faults.push('the <h1> text is transparent');
    window.scrollTo({ top: 0, behavior: 'instant' });
  }
  // headings stand out from the text
  const text = parseFloat(getComputedStyle(document.body).fontSize);
  // The Montage explorer is a tool that fills the window: its name stands in the row of its buttons, not over a text.
  const tool = document.querySelector('.page__inner > .explorer');
  for (const [tag, times] of [['h1', tool ? 1 : 1.7], ['h2', 1.1]]) for (const e of document.querySelectorAll(tag)) {
    const size = parseFloat(getComputedStyle(e).fontSize);
    if (shown(e) && size < times * text) out.faults.push(`<${tag}> "${e.textContent.trim().slice(0, 40)}" is only ${size} px high`);
  }
  // pictures: space before they load, then load, alt, shape. A picture for the other theme is never
  // downloaded (lazy and display: none): the view in that theme checks it.
  const imgs = [...document.images].filter(i => (i.getAttribute('src') || i.getAttribute('srcset'))
    && !(i.matches('.only-light, .only-dark') && getComputedStyle(i).display === 'none'));
  const space = imgs.filter(i => i.getClientRects().length && getComputedStyle(i).aspectRatio === 'auto' && !i.closest('dialog'));
  for (const i of space) out.faults.push(`picture without reserved space (width/height): ${i.getAttribute('src')}`);
  for (const i of imgs) i.loading = 'eager';
  await Promise.race([Promise.allSettled(imgs.map(i => i.decode())), new Promise(r => setTimeout(r, 15000))]);
  for (const i of imgs) {
    const src = i.currentSrc || i.src;
    if (!i.complete || !i.naturalWidth) out.faults.push(`picture does not load: ${src}`);
    const alt = i.getAttribute('alt');
    const labelled = (i.closest('a, button')?.textContent.trim() || '') !== '' || i.getAttribute('aria-hidden') === 'true';
    if (alt === null || (alt.trim() === '' && !labelled && !i.closest('dialog'))) out.faults.push(`picture without alt text: ${i.getAttribute('src')}`);
    const s = getComputedStyle(i), px = k => parseFloat(s[k]) || 0;
    const r = i.getBoundingClientRect();
    const cw = r.width - px('borderLeftWidth') - px('borderRightWidth') - px('paddingLeft') - px('paddingRight');
    const ch = r.height - px('borderTopWidth') - px('borderBottomWidth') - px('paddingTop') - px('paddingBottom');
    if (i.naturalWidth && cw > 4 && ch > 4) {
      const drawn = cw / ch, own = i.naturalWidth / i.naturalHeight;
      const fit = s.objectFit;
      if (Math.abs(drawn / own - 1) > 0.03 && (fit === 'fill' || fit === '') && !('stretch' in i.dataset)) out.faults.push(`picture drawn out of shape (${drawn.toFixed(2)} for ${own.toFixed(2)}): ${src}`);
    }
  }
  return out;
}"""


def page_type(route: str) -> str:
    """The byte budget a route falls under."""
    if route == "":
        return "home"
    if route == "learn/":
        return "learn"
    if route.startswith("wiki/"):
        return "guide"
    if route.startswith("installation/"):
        return "install"
    if route.startswith("releases/"):
        return "releases"
    return "other"


def site_pages(site: Path) -> tuple[list[str], list[str]]:
    """(routes of the site's own pages, other HTML files) from the build. ``api/`` is MkDocs."""
    pages, other = [], []
    for f in sorted(site.rglob("*.html")):
        rel = f.relative_to(site).as_posix()
        if rel.startswith("api/") or rel == "404.html":
            continue
        route = re.sub(r"(^|/)index\.html$", r"\1", rel)
        (pages if 'class="site-header"' in f.read_text(errors="ignore") else other).append(route)
    return pages, other


def absent_host(url: str) -> str | None:
    """The EXPECTED_ABSENT host a URL (or message text) names, if any."""
    for host in EXPECTED_ABSENT:
        if f"//{host}/" in url:
            return host
    return None


def byte_faults(first_view: dict[str, int], limits: dict[str, int] = BYTE_LIMITS) -> list[str]:
    """Pages whose first view is over their type's limit."""
    return [
        f"/{route}: first view {n:,} bytes, over the {page_type(route)} limit of {limits[page_type(route)]:,}"
        for route, n in sorted(first_view.items())
        if n > limits[page_type(route)]
    ]


def watch(page, faults: list[str]) -> None:
    """Record console errors, uncaught errors and failed requests, except EXPECTED_ABSENT hosts."""

    def console(m):
        if m.type == "error" and not absent_host(m.location.get("url", "")) and not absent_host(m.text) \
                and not m.text.startswith("Failed to load resource: net::ERR_NAME_NOT_RESOLVED"):  # reported as its request
            faults.append(f"console: {m.text[:200]}")

    def failed(r):
        if absent_host(r.url) or "ERR_ABORTED" in (r.failure or ""):
            return  # the browser cancelled it: a video has what it shows, or the check moved on
        if r.url.startswith("blob:http://127.0.0.1") and "cancelled" in (r.failure or ""):
            return  # the same in WebKit, which asks for a video's own bytes in parts: "cancelled", on Linux "Load request cancelled"
        if r.url.removeprefix("blob:").startswith("http://127.0.0.1"):
            faults.append(f"request failed: {r.url} ({r.failure})")
        elif "//idossha.github.io/TI-Toolbox/" in r.url:
            faults.append(f"names the published site by its full address, so it shows only what is already public: {r.url}")
        else:
            faults.append(f"request to an unexpected host, which never answers here: {r.url}")

    def response(r):
        if r.status >= 400 and not absent_host(r.url):
            faults.append(f"{r.status} {r.url}")

    page.on("console", console)
    page.on("pageerror", lambda e: faults.append(f"uncaught: {str(e)[:200]}"))
    page.on("requestfailed", failed)
    page.on("response", response)


def open_page(browser, server: Server, route: str, **context):
    """A fresh context (a first visit) on one route: (context, page, faults, tag, response)."""
    tag = uuid.uuid4().hex
    ctx = browser.new_context(viewport={"width": context.pop("width", 1440), "height": context.pop("height", HEIGHT)},
                              **context)
    ctx.set_extra_http_headers({"x-check": tag})
    ctx.add_init_script(INIT)
    page = ctx.new_page()
    faults: list[str] = []
    watch(page, faults)
    response = page.goto(server.url + route, wait_until="load", timeout=30_000)
    return ctx, page, faults, tag, response


def settle(page) -> None:
    """Fonts in, two frames drawn, late scripts done."""
    if page.evaluate("typeof document.fonts !== 'undefined'"):
        page.evaluate("document.fonts.ready.then(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))))")
    page.wait_for_timeout(150)


def check_view(browser, server: Server, route: str, theme: str, width: int) -> tuple[list[str], int]:
    """The faults of one page in one theme at one width, and the bytes its first view fetched."""
    ctx, page, faults, tag, response = open_page(browser, server, route, width=width, color_scheme=theme)
    try:
        if not response or response.status != 200:
            return [f"answered {response.status if response else 'nothing'}"], 0
        settle(page)
        side = page.evaluate("window.__sidebar || null")
        if side:
            if not side["group"]:
                faults.append(f"sidebar: the group holding {side['entry']!r} is shut at first paint")
            if side["seen"] is False:
                faults.append(f"sidebar: {side['entry']!r} is outside the list's view at first paint")
            if side["moving"]:
                faults.append(f"sidebar: {side['moving']} animation(s) running in the list at first paint")
        m = page.evaluate(MEASURE)
        faults += m["faults"]
        if m["shift"] >= MAX_SHIFT:
            faults.append(f"layout shift {m['shift']:.3f} on a first visit (limit {MAX_SHIFT})")
        page.wait_for_timeout(50)  # a request the measurement started has reported by now
        return faults, server.bytes(tag)
    finally:
        ctx.close()


# ---------------------------------------------------------------- once-per-site checks


def check_header(browser, server: Server, pages: list[str]) -> list[str]:
    """Every header link opens a page, and the page marks its own section."""
    faults: list[str] = []
    ctx, page, f, _, _ = open_page(browser, server, "wiki/")
    links = page.eval_on_selector_all(".site-nav__link", "a => a.map(x => [x.textContent.trim(), x.getAttribute('href')])")
    if not links:
        faults.append("header: no links")
    for text, href in links:
        r = page.goto(urljoin(server.url, href))
        if not r or r.status != 200:
            faults.append(f"header link {text!r} ({href}) answered {r.status if r else 'nothing'}")
            continue
        active = page.eval_on_selector_all(".site-nav__link.is-active", "a => a.map(x => x.textContent.trim())")
        if text not in active:
            faults.append(f"header link {text!r}: its page does not mark it as the current section (marked: {active})")
    ctx.close()
    return faults + [f"header: {x}" for x in f]


# The header's tools where the links leave them least room (the phone header takes over at 1020 px):
# for each width, the search field's placeholder, the width its words need in the field's own font and
# the width they have, and for the theme switch and the GitHub link their box, whether the point at their
# middle is theirs, and the right edge of the header's content.
HEADER_TOOLS = """() => { const input = document.getElementById('search-input'), cs = getComputedStyle(input);
  const pen = document.createElement('canvas').getContext('2d'); pen.font = cs.font;
  const inner = document.querySelector('.site-header__inner'), edge = inner.getBoundingClientRect().right - parseFloat(getComputedStyle(inner).paddingRight);
  const tool = (e) => { const r = e.getBoundingClientRect(), hit = document.elementFromPoint((r.left + r.right) / 2, (r.top + r.bottom) / 2);
    return { width: Math.round(r.width), height: Math.round(r.height), right: Math.round(r.right), own: !!hit && e.contains(hit) }; };
  return { placeholder: input.placeholder, label: input.getAttribute('aria-label'), need: pen.measureText(input.placeholder).width,
    room: input.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight), edge: Math.round(edge),
    theme: tool(document.getElementById('theme-toggle')), github: tool(document.querySelector('.site-nav__tools .github')) }; }"""
HEADER_WIDTHS = (1021, 1024, 1100, 1200, 1240)


def check_header_tools(browser, server: Server, pages: list[str]) -> list[str]:
    """From the phone header's last width up, the search field says "Search the docs" or "Search",
    whole, in the room it has, and the theme switch and the GitHub link stand whole, clickable and
    inside the header, in both themes."""
    faults: list[str] = []
    for theme in ("light", "dark"):
        ctx, page, f, _, _ = open_page(browser, server, "", color_scheme=theme)
        for width in HEADER_WIDTHS:
            page.set_viewport_size({"width": width, "height": HEIGHT})
            settle(page)
            g = page.evaluate(HEADER_TOOLS)
            where = f"header at {width} px ({theme})"
            if g["placeholder"] not in ("Search the docs", "Search") or g["need"] > g["room"] + 0.5:
                faults.append(f"{where}: the search field shows {g['placeholder']!r}, {g['need']:.0f} px of words in {g['room']:.0f} px")
            if g["label"] != "Search the documentation":
                faults.append(f"{where}: the search field is named {g['label']!r}")
            for name in ("theme", "github"):
                tool = g[name]
                if tool["width"] < 36 or tool["height"] < 36 or not tool["own"] or tool["right"] > g["edge"] + 0.5:
                    faults.append(f"{where}: the {'theme switch' if name == 'theme' else 'GitHub link'} is {tool['width']} x {tool['height']} px, "
                                  f"{'clickable' if tool['own'] else 'covered'}, its right edge at {tool['right']} (the header's at {g['edge']})")
        ctx.close()
        faults += f
    return faults


def check_outline_groups(browser, server: Server, pages: list[str]) -> list[str]:
    """The changelog's outline: a link past the old versions leaves their group closed and is itself the
    current one; a link into the group opens it, and leaving closes it again."""
    faults: list[str] = []
    ctx, page, f, _, _ = open_page(browser, server, "releases/changelog/")
    state = """() => ({ old: document.querySelectorAll('.docs__toc details')[1].open,
      at: (document.querySelector('.docs__toc .is-active') || {}).textContent })"""

    def go(text: str) -> dict:
        page.evaluate("t => [...document.querySelectorAll('.docs__toc a')].find(a => a.textContent.trim() === t).click()", text)
        last = -1
        for _ in range(40):  # the page scrolls smoothly: wait until it has stood still for a while
            page.wait_for_timeout(300)
            now = page.evaluate("scrollY")
            if now == last:
                break
            last = now
        return page.evaluate(state)

    old = page.evaluate("document.querySelectorAll('.docs__toc details')[1].querySelector('a').textContent.trim()")
    for text, want in (("Version Support", False), ("Getting Help", False), (old, True), ("Getting Help", False)):
        got = go(text)
        if got["old"] != want or (got["at"] or "").strip() != text:
            faults.append(f"outline: after {text!r} the old versions are {'open' if got['old'] else 'closed'} and {got['at']!r} is marked")
    ctx.close()
    return faults + [f"outline: {x}" for x in f]


def check_widths(browser, server: Server, pages: list[str]) -> list[str]:
    """No page is wider than its window, between the widths of the other checks too."""
    faults: list[str] = []
    for route in pages:
        ctx, page, f, _, _ = open_page(browser, server, route, reduced_motion="reduce")
        for width in (*range(320, 1480, 40), 921, 1021, 1241) if route in ("", "wiki/") else (320, 600, 921, 1190):
            page.set_viewport_size({"width": width, "height": HEIGHT})
            try:  # the live scene follows the new width with its next frame
                page.wait_for_function("document.documentElement.scrollWidth <= innerWidth + 1", timeout=2000)
            except Exception:  # still too wide after two seconds, or a busy machine let the wait run out
                over = page.evaluate("document.documentElement.scrollWidth - innerWidth")
                if over > 1:
                    faults.append(f"widths: /{route} is {over} px wider than a window of {width} px")
        ctx.close()
        faults += [f"widths: {x}" for x in f]
    return faults


def check_search(browser, server: Server, pages: list[str]) -> list[str]:
    """The header's search form finds a word that is on the site; an empty search stays put."""
    faults: list[str] = []
    ctx, page, f, _, _ = open_page(browser, server, "wiki/simulator/")
    page.press("#search-input", "Enter")
    page.wait_for_timeout(150)
    if not page.url.endswith("/wiki/simulator/"):
        faults.append(f"search: an empty search left the page for {page.url}")
    page.fill("#search-input", "montage")
    with page.expect_navigation():
        page.press("#search-input", "Enter")
    if "/search/" not in page.url or "q=montage" not in page.url:
        faults.append(f"search: the form went to {page.url}")
    try:
        page.wait_for_selector("#search-results-list a", timeout=5000)
    except Exception:
        faults.append("search: no result for 'montage'")
    ctx.close()
    return faults + [f"search: {x}" for x in f]


# What a reader types, and the page (and section) that has to come first.
ANSWERS = {
    "TI_max": "/wiki/field-definitions/#direction-ti",
    "what is TI_max": "/wiki/field-definitions/#direction-ti",
    "install windows": "/installation/windows/",
    "how do I run a simulation": "/wiki/simulator/#run-a-simulation",
    "ex-search": "/wiki/ex-search/",
    "docker memory": "/wiki/troubleshooting/",
    "freesurfer": "/wiki/fastsurfer/",
    "cite": "/publications/#how-to-cite",
    "what is temporal interference": "/learn/",
    "how does TI work": "/learn/",
}


def check_search_answers(browser, server: Server, pages: list[str]) -> list[str]:
    """The site's own index answers real questions with the right page first."""
    faults: list[str] = []
    ctx, page, f, _, _ = open_page(browser, server, "search/")
    page.wait_for_function("searchData.length > 0")
    for query, expected in ANSWERS.items():
        page.fill("#search-query", query)
        first = page.eval_on_selector_all(".search-result-link", "a => a.slice(0, 1).map(x => x.href)")
        got = first[0].split(BASE.rstrip("/"), 1)[-1] if first else "nothing"
        if not got.startswith(expected):
            faults.append(f"search: {query!r} is answered by {got}, expected {expected}")
        elif "#" in got and not page.evaluate(
            "async url => { const d = new DOMParser().parseFromString(await (await fetch(url)).text(), 'text/html');"
            " return !!d.getElementById(decodeURIComponent(new URL(url).hash.slice(1))); }", first[0]):
            faults.append(f"search: {query!r} opens {got}, which has no such section")
    if f"q={quote(query)}" not in page.url:
        faults.append(f"search: typing does not keep the query in the address ({page.url})")
    ctx.close()
    return faults + [f"search: {x}" for x in f]


# A fixed index, in this order, so the expected order follows from the rules alone: guide pages,
# then developer pages, then release notes; title matches first inside a group; index order after.
SEARCH_INDEX = [
    {"title": "v9.9.9", "content": "a montage in a release", "url": "/releases/v9.9.9/"},
    {"title": "Development", "content": "a montage for developers", "url": "/wiki/development/"},
    {"title": "Simulator", "content": "run a montage", "url": "/wiki/simulator/"},
    {"title": "Montage visualizer", "content": "draws electrodes", "url": "/wiki/montage_visualizer/"},
]


def check_search_order(browser, server: Server, pages: list[str]) -> list[str]:
    """Search results: guide, then developers, then release notes, title matches first, headed by group.

    search-results.test.mjs covers escaping, snippets and counts, not the order or the groups.
    """
    faults: list[str] = []
    cases = (
        ("with the developer list", True, ["/wiki/montage_visualizer/", "/wiki/simulator/", "/wiki/development/", "/releases/v9.9.9/"],
         ["Guide", "For developers", "Release notes"]),
        ("without #search-developer-pages", False, ["/wiki/montage_visualizer/", "/wiki/development/", "/wiki/simulator/", "/releases/v9.9.9/"],
         ["Guide", "Release notes"]),
    )
    for label, keep, order, groups in cases:
        ctx = browser.new_context()
        page = ctx.new_page()
        page.route("**/search/search.json", lambda r: r.fulfill(json=SEARCH_INDEX))
        if not keep:
            def strip(route):
                body = route.fetch().text()
                route.fulfill(body=re.sub(r'<script[^>]*id="search-developer-pages"[^>]*>.*?</script>', "", body, flags=re.S),
                              content_type="text/html; charset=utf-8")
            page.route("**/search/?q=*", strip)
        page.goto(server.url + "search/?q=montage")
        try:
            page.wait_for_selector(".search-result-link", timeout=5000)
        except Exception:
            faults.append(f"search order ({label}): no results")
            ctx.close()
            continue
        got = [urlsplit(h).path.removeprefix(BASE.rstrip("/")) for h in page.eval_on_selector_all(".search-result-link", "a => a.map(x => x.href)")]
        heads = page.eval_on_selector_all(".search-results-group", "h => h.map(x => x.textContent.trim())")
        if got != order:
            faults.append(f"search order ({label}): {got}, expected {order}")
        if heads != groups:
            faults.append(f"search groups ({label}): {heads}, expected {groups}")
        ctx.close()
    return faults


def check_theme(browser, server: Server, pages: list[str]) -> list[str]:
    """The switch changes the theme, the next page has it before its first paint, and stays."""
    faults: list[str] = []
    dark_bg = None
    for system, want in (("light", "dark"), ("dark", "light")):
        ctx, page, f, _, _ = open_page(browser, server, "wiki/", color_scheme=system)
        before = page.evaluate("getComputedStyle(document.body).backgroundColor")
        page.click("#theme-toggle")
        page.wait_for_timeout(400)
        theme = page.evaluate("document.documentElement.dataset.theme")
        after = page.evaluate("getComputedStyle(document.body).backgroundColor")
        if theme != want or after == before:
            faults.append(f"theme: on a {system} system the switch gave theme {theme!r}, background {before} -> {after}")
        page.goto(server.url + "installation/", wait_until="load")
        first = page.evaluate("window.__first")
        now = page.evaluate("getComputedStyle(document.body).backgroundColor")
        if first["theme"] != want:
            faults.append(f"theme: the next page started in {first['theme'] or 'the system theme'}, not the chosen {want}")
        page_bg = page.evaluate("getComputedStyle(document.documentElement).backgroundColor")
        if first["bg"] != page_bg:
            faults.append(f"theme: the next page's first frame was {first['bg']}, then {page_bg} (a flash)")
        if now != after:
            faults.append(f"theme: the next page's background is {now}, the chosen theme's is {after}")
        if want == "dark":
            dark_bg = page_bg
        ctx.close()
        faults += [f"theme: {x}" for x in f]
    # system dark, nothing chosen: dark from the first frame
    ctx, page, f, _, _ = open_page(browser, server, "wiki/", color_scheme="dark")
    first = page.evaluate("window.__first")
    if dark_bg and first["bg"] != dark_bg:
        faults.append(f"theme: on a dark system the first frame was {first['bg']}, not {dark_bg}")
    ctx.close()
    return faults


def check_phone(browser, server: Server, pages: list[str]) -> list[str]:
    """On a phone, the menu, the sidebar and the page's sections open with a tap and close again."""
    faults: list[str] = []
    ctx, page, f, _, _ = open_page(browser, server, "wiki/simulator/", width=390, is_mobile=True, has_touch=True)
    for button, panel in (
        (".nav-toggle", "#site-nav"), (".docs__sidebar-toggle", "#docs-sidebar"), (".docs__toc-toggle", "#docs-toc-list")
    ):
        if not page.is_visible(button):
            faults.append(f"phone: {button} is not shown")
            continue
        if page.locator(f"{panel} a:visible").count():
            faults.append(f"phone: {panel} is open before the tap")
        page.tap(button)
        page.wait_for_timeout(400)
        first = page.locator(f"{panel} a:visible").first
        if page.get_attribute(button, "aria-expanded") != "true" or not first.is_visible():
            faults.append(f"phone: tapping {button} does not open {panel}")
        elif page.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth + 1"):
            faults.append(f"phone: with {panel} open the page scrolls sideways")
        page.tap(button)
        page.wait_for_timeout(400)
        if page.get_attribute(button, "aria-expanded") != "false":
            faults.append(f"phone: a second tap on {button} does not close it")
    # The pages of a header menu stand indented under their entry in the phone menu, no hover needed.
    page.tap(".nav-toggle")
    page.wait_for_timeout(400)
    for entry in page.locator(".has-menu").all():
        head = entry.locator(".site-nav__link").bounding_box()
        subs = entry.locator(".site-nav__menu a")
        shown = [b for b in (subs.nth(i).bounding_box() for i in range(subs.count())) if b]
        if not subs.count() or len(shown) != subs.count() or not subs.first.is_visible():
            faults.append(f"phone: the pages under {entry.locator('.site-nav__link').inner_text()!r} are not all shown")
        elif any(b["x"] <= head["x"] + 4 or b["y"] < head["y"] + head["height"] - 1 for b in shown):
            faults.append(f"phone: the pages under {entry.locator('.site-nav__link').inner_text()!r} are not indented below it")
    ctx.close()
    return faults + [f"phone: {x}" for x in f]


NAV_DATA = Path(__file__).resolve().parents[1] / "_data" / "nav.yml"
MENU_LINKS = """(item) => [...item.querySelectorAll('.site-nav__menu a')].map(a => {
  const r = a.getBoundingClientRect(), hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
  return { title: a.textContent.trim(), href: a.getAttribute('href'), shown: r.height > 0 && getComputedStyle(a).visibility === 'visible',
           top: !!hit && (hit === a || a.contains(hit)), current: a.getAttribute('aria-current') };
})"""


def menu_expect() -> dict[str, list[tuple[str, str]]]:
    """{header title: [(title, href)]} for each header entry with a menu, from _data/nav.yml."""
    import yaml  # docs/tests/requirements.txt

    nav = yaml.safe_load(NAV_DATA.read_text(encoding="utf-8"))
    return {e["title"]: [(i["title"], BASE.rstrip("/") + i["url"]) for i in nav[e["nav"]]["items"]]
            for e in nav["header"] if e.get("menu")}


def check_header_menu(browser, server: Server, pages: list[str]) -> list[str]:
    """A header menu: its links are the data's, it opens by pointer, keyboard and chevron, closes on
    Escape, on leaving and on a click elsewhere, keeps aria-expanded true, stands above the page in both
    themes, and opens on hover and focus without JavaScript."""
    faults: list[str] = []
    expect = menu_expect()
    if not expect:
        return ["menu: no header entry has `menu: true` in _data/nav.yml"]
    routes = [r for r in ("", "learn/", "wiki/simulator/") if r in pages] or pages[:1]
    for title, want in expect.items():
        for route in routes:
            for theme in THEMES:
                ctx, page, f, _, _ = open_page(browser, server, route, color_scheme=theme, reduced_motion="reduce")
                settle(page)
                item = page.locator(".has-menu", has=page.get_by_role("link", name=title, exact=True)).first
                link, more = item.locator(".site-nav__link"), item.locator(".site-nav__more")
                where = f"menu {title!r} on /{route} ({theme})"
                expanded = lambda: more.get_attribute("aria-expanded")
                got = item.evaluate(MENU_LINKS)
                if [(g["title"], g["href"]) for g in got] != want:
                    faults.append(f"{where}: links {[(g['title'], g['href']) for g in got]}, the data says {want}")
                if any(g["shown"] for g in got) or expanded() != "false":
                    faults.append(f"{where}: open before anything happened (aria-expanded {expanded()})")
                # pointer: opens over the page, even half-way down it, and closes on leaving
                page.evaluate("window.scrollTo(0, Math.min(innerHeight * 1.5, document.body.scrollHeight - innerHeight))")
                page.wait_for_timeout(200)
                link.hover()
                page.wait_for_timeout(250)
                got = item.evaluate(MENU_LINKS)
                if not all(g["shown"] for g in got) or expanded() != "true":
                    faults.append(f"{where}: hovering does not open it (aria-expanded {expanded()})")
                elif not all(g["top"] for g in got):
                    faults.append(f"{where}: something on the page covers {[g['title'] for g in got if not g['top']]}")
                page.mouse.move(5, 600)
                page.wait_for_timeout(450)
                if any(g["shown"] for g in item.evaluate(MENU_LINKS)) or expanded() != "false":
                    faults.append(f"{where}: leaving does not close it (aria-expanded {expanded()})")
                ctx.close()
                faults += [f"{where}: {x}" for x in f]
        # keyboard and chevron, on the page of the menu's first entry
        route = want[0][1][len(BASE):]
        ctx, page, f, _, _ = open_page(browser, server, route, reduced_motion="reduce")
        settle(page)
        item = page.locator(".has-menu", has=page.get_by_role("link", name=title, exact=True)).first
        more = item.locator(".site-nav__more")
        expanded = lambda: more.get_attribute("aria-expanded")
        where = f"menu {title!r} on /{route}"
        if [g["current"] for g in item.evaluate(MENU_LINKS)][:1] != ["page"]:
            faults.append(f"{where}: its own page is not marked current in the menu")
        for _ in range(12):
            page.keyboard.press("Tab")
            if page.evaluate("document.activeElement.textContent.trim()") == title:
                break
        else:
            faults.append(f"{where}: Tab never reaches {title!r}")
        if not all(g["shown"] for g in item.evaluate(MENU_LINKS)) or expanded() != "true":
            faults.append(f"{where}: keyboard focus on {title!r} does not open it")
        page.keyboard.press("Tab")
        page.keyboard.press("Tab")
        if page.evaluate("document.activeElement.textContent.trim()") != want[0][0]:
            faults.append(f"{where}: two Tabs after {title!r} do not reach {want[0][0]!r} (chevron, then the first page)")
        page.keyboard.press("Escape")
        page.wait_for_timeout(100)
        if any(g["shown"] for g in item.evaluate(MENU_LINKS)) or expanded() != "false":
            faults.append(f"{where}: Escape does not close it")
        elif not page.evaluate("document.activeElement.classList.contains('site-nav__more')"):
            faults.append(f"{where}: Escape does not leave focus on the chevron")
        page.mouse.move(5, 600)
        more.click()
        page.mouse.move(5, 600)
        page.wait_for_timeout(450)
        if not all(g["shown"] for g in item.evaluate(MENU_LINKS)) or expanded() != "true":
            faults.append(f"{where}: a click on the chevron does not keep it open")
        page.mouse.click(5, 600)
        page.wait_for_timeout(100)
        if any(g["shown"] for g in item.evaluate(MENU_LINKS)) or expanded() != "false":
            faults.append(f"{where}: a click elsewhere does not close it")
        ctx.close()
        faults += [f"{where}: {x}" for x in f]
        # without JavaScript: hover and focus open it
        ctx = browser.new_context(java_script_enabled=False, viewport={"width": 1440, "height": HEIGHT})
        page = ctx.new_page()
        page.goto(server.url + route)
        item = page.locator(".has-menu", has=page.get_by_role("link", name=title, exact=True)).first
        item.locator(".site-nav__link").hover()
        if not all(g["shown"] for g in item.evaluate(MENU_LINKS)):
            faults.append(f"menu {title!r} without JavaScript: hovering does not show its pages")
        page.mouse.move(5, 600)
        item.locator(".site-nav__link").focus()
        if not all(g["shown"] for g in item.evaluate(MENU_LINKS)):
            faults.append(f"menu {title!r} without JavaScript: focus does not show its pages")
        ctx.close()
    return faults


LINES = """() => {
  const probe = document.body.appendChild(document.createElement('i'));
  probe.style.color = 'var(--color-border)';
  const border = getComputedStyle(probe).color; probe.remove();
  const side = (sel, edge) => { const e = document.querySelector(sel); if (!e) return null; const s = getComputedStyle(e);
    return { shown: s.display !== 'none', width: parseFloat(s[`border${edge}Width`]), color: s[`border${edge}Color`],
             height: e.getBoundingClientRect().height }; };
  return { border, header: document.querySelector('.site-header').getBoundingClientRect().height, view: innerHeight,
           sidebar: side('.docs__sidebar', 'Right'), toc: side('.docs__toc', 'Left') };
}"""


def check_lines(browser, server: Server, pages: list[str]) -> list[str]:
    """Thin lines between a docs page's columns, as tall as the window below the header: two at 1440 px,
    the sidebar's alone at 1100 px, none stacked on a phone; in --color-border, in both themes."""
    faults: list[str] = []
    for route in [r for r in ("wiki/analyzer-results/", "wiki/desktop-app/", "installation/") if r in pages]:
        for theme in THEMES:
            for width, want in ((1440, {"sidebar": True, "toc": True}), (1100, {"sidebar": True, "toc": False}),
                                (390, {"sidebar": False, "toc": False})):
                ctx, page, f, _, _ = open_page(browser, server, route, width=width, color_scheme=theme)
                m = page.evaluate(LINES)
                for col, on in want.items():
                    c = m[col]
                    where = f"lines: /{route} ({theme}, {width} px): the {col}"
                    has = bool(c and c["shown"] and c["width"] >= 1)
                    if has != on:
                        faults.append(f"{where} {'has no' if on else 'has a'} line ({c})")
                    elif on and c["width"] > 1:
                        faults.append(f"{where} line is {c['width']} px, not a thin 1 px")
                    elif on and c["color"] != m["border"]:
                        faults.append(f"{where} line is {c['color']}, not --color-border ({m['border']})")
                    elif on and c["height"] < m["view"] - m["header"] - 1:
                        faults.append(f"{where} line is {c['height']:.0f} px tall, the window below the header {m['view'] - m['header']:.0f}")
                ctx.close()
                faults += [f"lines: /{route}: {x}" for x in f]
    return faults


SIDEBAR_STATE = """() => Object.fromEntries([...document.querySelectorAll('.sidebar-nav__group')].map(g => {
  const b = g.querySelector('.sidebar-nav__label'), list = document.getElementById(b.getAttribute('aria-controls'));
  const shown = !!list && [...list.querySelectorAll(':scope > li > a, :scope > li > button')].every(a => a.getBoundingClientRect().height > 0 && getComputedStyle(a).visibility === 'visible');
  return [g.dataset.group, { open: b.getAttribute('aria-expanded') === 'true', shown, list: !!list,
          ms: Math.max(...getComputedStyle(g.querySelector('.sidebar-nav__fold')).transitionDuration.split(',').map(t => parseFloat(t) * 1000)) }];
}))"""


def check_sidebar_memory(browser, server: Server, pages: list[str]) -> list[str]:
    """Sidebar groups: aria-expanded true to what shows, a group the reader opened or closed stays so on the
    section's next page from the first frame (the page's own group always open), opening takes 150 ms at
    most and none with reduced motion."""
    faults: list[str] = []
    steps = ("wiki/simulator/", "wiki/electrode-placement/", "wiki/flex-search/", "installation/macos/")
    if not all(s in pages for s in steps):
        return []
    for motion, limit in (("no-preference", 150), ("reduce", 0)):
        ctx, page, f, _, _ = open_page(browser, server, steps[0], reduced_motion=motion)
        settle(page)

        def state(where: str) -> dict:
            got = page.evaluate(SIDEBAR_STATE)
            for name, g in got.items():
                if not g["list"]:
                    faults.append(f"sidebar: {where}: {name!r} names no list in aria-controls")
                elif g["open"] != g["shown"]:
                    faults.append(f"sidebar: {where}: {name!r} says aria-expanded {g['open']} but its pages {'show' if g['shown'] else 'do not show'}")
                if g["ms"] > limit:
                    faults.append(f"sidebar: {where}: {name!r} folds in {g['ms']:.0f} ms, over {limit} ms ({motion} motion)")
            return got

        start = state(steps[0])
        if not start.get("Simulate", {}).get("open") or [n for n, g in start.items() if g["open"]] != ["Simulate"]:
            faults.append(f"sidebar: on /{steps[0]} the open groups are {[n for n, g in start.items() if g['open']]}, not only 'Simulate'")
        for name in ("Measure", "Simulate"):  # open one, close the page's own
            page.locator(".sidebar-nav__group", has_text=name).locator(".sidebar-nav__label").click()
        page.wait_for_timeout(300)
        after = state(f"/{steps[0]} after two clicks")
        if not after["Measure"]["open"] or after["Simulate"]["open"]:
            faults.append(f"sidebar: a click does not open 'Measure' and close 'Simulate' ({after})")
        for route, want in ((steps[1], {"Simulate", "Measure"}), (steps[2], {"Find the electrodes", "Measure"})):
            page.goto(server.url + route, wait_until="load")
            first = page.wait_for_function("window.__sidebar", timeout=10_000).json_value()  # a busy machine loads the page before it draws a frame
            got = {n for n, g in state(f"/{route}").items() if g["open"]}
            if got != want:
                faults.append(f"sidebar: on /{route} after the reader's clicks the open groups are {sorted(got)}, not {sorted(want)}")
            if not first or not first["group"]:
                faults.append(f"sidebar: on /{route} the page's own group was shut at first paint ({first})")
            if first and first["moving"]:
                faults.append(f"sidebar: on /{route} the list moved at first paint ({first['moving']} animations)")
        page.goto(server.url + steps[3], wait_until="load")
        got = {n for n, g in state(f"/{steps[3]}").items() if g["open"]}
        if got != {"Your system"}:
            faults.append(f"sidebar: another section takes the guide's choices: open on /{steps[3]} {sorted(got)}")
        ctx.close()
        faults += [f"sidebar: {x}" for x in f]
    return faults


FOLD = """(fold) => {
  const summary = fold.querySelector('summary'), text = summary.nextElementSibling;
  const first = (e) => { const r = document.createRange(); r.selectNodeContents(e); return r.getClientRects()[0]; };
  const box = fold.getBoundingClientRect(), s = summary.getBoundingClientRect(), line = first(summary), o = getComputedStyle(summary);
  const ring = o.outlineStyle === 'none' ? null : parseFloat(o.outlineWidth) + parseFloat(o.outlineOffset);
  return { x: line.left, line: line.bottom - box.top, text: fold.open ? first(text).left : null,
           clip: { x: box.left + scrollX, y: box.top + scrollY, width: line.left - box.left, height: box.height },
           bg: getComputedStyle(document.documentElement).backgroundColor.match(/\\d+/g).slice(0, 3).map(Number),
           ms: parseFloat(getComputedStyle(summary, '::before').transitionDuration) * 1000,
           ring, whole: ring !== null && s.left - ring >= box.left && s.right + ring <= box.right && s.top - ring >= box.top && s.bottom + ring <= box.bottom };
}"""


def contrast(a: Sequence[int], b: Sequence[int]) -> float:
    """WCAG's contrast ratio of two sRGB colours."""
    def light(rgb: Sequence[int]) -> float:
        r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (v / 255 for v in rgb[:3]))
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    dark, bright = sorted((light(a), light(b)))
    return (bright + 0.05) / (dark + 0.05)


def fold_line(page, m: dict) -> tuple[int, int, int]:
    """The longest upright line at 3:1 or more in the column left of a fold's text: (top, bottom, width of its last row)."""
    from PIL import Image

    img = Image.open(io.BytesIO(page.screenshot(full_page=True, clip=m["clip"], animations="disabled"))).convert("RGB")
    on = [[contrast(img.getpixel((x, y)), m["bg"]) >= 3 for x in range(img.width)] for y in range(img.height)]
    best = (0, 0, 0)
    for x in range(img.width):
        top = 0
        for y in range(img.height + 1):
            if y == img.height or not on[y][x]:
                if y - top > best[1] - best[0]:
                    best = (top, y, sum(on[y - 1]))
                top = y + 1
    return best


def check_folds(browser, server: Server, pages: list[str]) -> list[str]:
    """A fold of an article shows its extent, or a reader inside a long one cannot tell its text from the
    article's: open, a line at 3:1 or more from the summary's first line to a foot at the fold's end, none
    when shut. Nothing moves sideways when it opens, its marker turns in 150 ms at most and not at all with
    reduced motion, and the summary's focus ring is whole (the fold clips what stands outside it)."""
    faults: list[str] = []
    for route, width in (("wiki/diffusion-processing/", 1440), ("wiki/field-definitions/", 390)):  # one line of summary, two
        for theme in THEMES if route in pages else ():
            where = f"folds: /{route} ({theme}, {width} px):"
            ctx, page, f, _, _ = open_page(browser, server, route, width=width, color_scheme=theme)
            settle(page)
            fold = page.locator(".wiki-content details").first
            shut = fold.evaluate(FOLD)
            top, bottom, _ = fold_line(page, shut)
            if bottom - top > 16:  # px; the marker alone is under 10
                faults.append(f"{where} a shut fold has a line {bottom - top} px long")
            fold.locator("summary").focus()
            page.keyboard.press("Enter")
            page.wait_for_timeout(250)
            m = fold.evaluate(FOLD)
            if max(m["x"], m["text"], shut["x"]) - min(m["x"], m["text"], shut["x"]) > 0.5:
                faults.append(f"{where} the summary's text starts at {shut['x']:.1f} px shut and {m['x']:.1f} open, the text under it at {m['text']:.1f}")
            if not m["whole"]:
                faults.append(f"{where} the summary's focus ring reaches {m['ring']} px outside it, where the fold cuts it off")
            page.evaluate("document.activeElement.blur()")
            top, bottom, foot = fold_line(page, m)
            if top > m["line"] or bottom < m["clip"]["height"] - 3:
                faults.append(f"{where} no line at 3:1 from the summary's first line ({m['line']:.0f} px) to the fold's end ({m['clip']['height']:.0f}): the longest runs from {top} to {bottom}")
            elif foot < 6:
                faults.append(f"{where} the line ends without a foot ({foot} px wide)")
            page.emulate_media(reduced_motion="reduce")
            still = fold.evaluate(FOLD)["ms"]
            if m["ms"] > 150 or still:
                faults.append(f"{where} the marker turns in {m['ms']:.0f} ms, {still:.0f} with reduced motion")
            ctx.close()
            faults += [f"folds: /{route}: {x}" for x in f]
    return faults


# The pipeline diagram (_includes/pipeline.html). What it must light comes from _data/pipeline.yml,
# read here on its own, not from the page's script: every step lights exactly the lines of what it
# needs (its `in` and `out` without the optional forms) and marks that data; data lights the step that
# makes it and the steps that take it and marks those; and a form of a route lights the whole route.
PIPELINE_DATA = Path(__file__).resolve().parents[1] / "_data" / "pipeline.yml"


def pipeline_items(step: dict, way: str, lines: dict) -> list[tuple[str, str | None, bool, str]]:
    """(data, form, optional, line) for every item of a step's `in` or `out`."""
    found = []
    for node, forms in (step.get(way) or {}).items():
        for f in forms or [None]:
            form = f.rstrip("?") if f else None
            own = form and (f"{node}.{form}>{step['id']}" if way == "in" else f"{step['id']}>{node}.{form}")
            whole = f"{node}>{step['id']}" if way == "in" else f"{step['id']}>{node}"
            found.append((node, form, bool(f) and f.endswith("?"), own if own in lines else whole))
    return found


def pipeline_expect(pl: dict, part: str) -> tuple[list[str], dict[str, str], list[str]]:
    """The lines a chosen part lights, sorted; the in or out mark of each data name (for a step) or
    step (for data): what goes into the step is "in", what comes out of it "out"; and the forms that
    light with them, for a step those it needs and for a form of a route the whole route's."""
    steps = {s["id"]: s for s in pl["steps"]}
    if part in steps:
        need = {w: [i for i in pipeline_items(steps[part], w, pl["lines"]) if not i[2]] for w in ("in", "out")}
        marks = {i[0]: w for w in ("in", "out") for i in need[w]}
        return sorted({i[3] for w in need for i in need[w]}), marks, sorted({f"{i[0]}.{i[1]}" for w in need for i in need[w] if i[1]})
    routes = {f"{d['id']}.{f['id']}": f["route"] for d in pl["data"] for f in d.get("forms") or [] if f.get("route")}
    ids = [k for k, r in routes.items() if r == routes[part]] if part in routes else [part]
    lit, marks = set(), {}
    for one in ids:
        node, _, form = one.partition(".")
        for s in pl["steps"]:
            for way in ("in", "out"):
                hit = {i[3] for i in pipeline_items(s, way, pl["lines"]) if i[0] == node and (not form or not i[1] or i[1] == form)}
                lit |= hit
                if hit and one == part:
                    marks[s["id"]] = way
    return sorted(lit), marks, sorted(ids) if part in routes else []


def pipeline_data_faults(pl: dict) -> list[str]:
    """Every id the lists name exists, every item has a line, every line carries an item, and every
    picture is shown."""
    faults = []
    forms = {d["id"]: {f["id"] for f in d.get("forms") or []} for d in pl["data"]}
    steps = {s["id"] for s in pl["steps"]}
    if sorted(pl["order"]) != sorted([*forms, *steps]):
        faults.append(f"order {pl['order']} is not every data and step once")
    used = set()
    for s in pl["steps"]:
        for way in ("in", "out"):
            for node, fs in (s.get(way) or {}).items():
                if node not in forms:
                    faults.append(f"{s['id']} {way}: no data {node}")
                    continue
                faults += [f"{s['id']} {way}: {node} has no form {f}" for f in fs if f.rstrip("?") not in forms[node]]
            for node, _, _, line in pipeline_items(s, way, pl["lines"]):
                if line in pl["lines"]:
                    used.add(line)
                else:
                    faults.append(f"{s['id']} {way}: {node} has no line {line}")
    faults += [f"line {k} carries nothing" for k in pl["lines"] if k not in used]
    faults += [f"quiet line {k} is not a line" for k in pl.get("quiet") or [] if k not in pl["lines"]]
    shown = {p for s in pl["steps"] for p in s["pictures"]}
    for d in pl["data"]:  # a form with `rows` shows a table instead
        shown |= {d["picture"], *(f["picture"] for f in d.get("forms") or [] if "rows" not in f)}
    faults += [f"no picture {p}" for p in sorted(shown - set(pl["pictures"]))]
    faults += [f"picture {p} is shown nowhere" for p in sorted(set(pl["pictures"]) - shown)]
    return faults


PIPELINE = """async (root) => {
  await new Promise((done) => setTimeout(done, 60));
  const on = (selector, test) => [...root.querySelectorAll(selector)].filter(test);
  const details = on('[data-detail]', (d) => getComputedStyle(d).visibility === 'visible' && d.offsetHeight);
  const box = details[0]?.getBoundingClientRect();
  const pictures = details[0] ? [...details[0].querySelectorAll('img')] : [];
  await Promise.all(pictures.map((p) => p.decode().catch(() => {})));
  const shown = pictures.filter((p) => getComputedStyle(p).opacity !== '0');
  const chart = root.querySelector('.pipeline__chart').getBoundingClientRect();
  // A line may end beside a part but not run through one: every drawn segment against every box,
  // name, form word and mark, shrunk by 1.5 px so that an arrow at a box's edge does not count.
  const parts = on('.pipeline__step, .pipeline__name, .pipeline__forms button, .pipeline__mark', (e) => e.offsetWidth)
    .map((e) => { const r = e.getBoundingClientRect(); return { name: e.dataset.part || e.textContent, l: r.left - chart.left + 1.5,
      r: r.right - chart.left - 1.5, t: r.top - chart.top + 1.5, b: r.bottom - chart.top - 1.5 }; });
  const crossed = [];
  for (const g of on('[data-line]', (g) => getComputedStyle(g).display !== 'none')) {
    const pts = g.querySelector('polyline').getAttribute('points').trim().split(/\\s+/).map((p) => p.split(',').map(Number));
    pts.slice(1).forEach(([x1, y1], i) => {
      const [x0, y0] = pts[i];
      for (const p of parts) if (Math.max(x0, x1) > p.l && Math.min(x0, x1) < p.r && Math.max(y0, y1) > p.t && Math.min(y0, y1) < p.b)
        crossed.push(`${g.dataset.line} through ${p.name}`);
    });
  }
  return {
    details: details.map((d) => d.dataset.detail),
    pressed: on('[data-part]', (p) => p.getAttribute('aria-pressed') === 'true').map((p) => p.dataset.part),
    lit: on('[data-line]', (l) => l.classList.contains('is-on')).map((l) => l.dataset.line).sort(),
    marks: Object.fromEntries(on('.pipeline__mark', (m) => m.offsetWidth).map((m) => { const e = m.closest('[data-node], .pipeline__step');
      return [e.dataset.node || e.dataset.part, m.textContent]; })),
    cut: !!details[0] && ((p) => p.scrollHeight > p.clientHeight + 1)(details[0].querySelector('.pipeline__text')),
    forms: on('.pipeline__forms .is-lit', () => true).map((b) => b.dataset.part).sort(),
    picture: shown.length === 1 && shown[0].naturalWidth > 0 || !!details[0]?.querySelector('table td'),
    height: root.querySelector('.pipeline__details').offsetHeight + '/' + root.offsetHeight,
    seen: !!box && box.top >= 0 && box.bottom <= innerHeight + 1,
    crossed,
  };
}"""


def check_pipeline(browser, server: Server, pages: list[str]) -> list[str]:
    """The pipeline diagram: every part lights what _data/pipeline.yml says, and nothing jumps."""
    import yaml  # docs/tests/requirements.txt

    pl = yaml.safe_load(PIPELINE_DATA.read_text(encoding="utf-8"))
    faults = [f"pipeline.yml: {x}" for x in pipeline_data_faults(pl)]
    every = [*pl["order"], *(f"{d['id']}.{f['id']}" for d in pl["data"] for f in d.get("forms") or [])]
    for route, width in (("", 1440), ("", 1190), ("wiki/", 1190), ("", 390), ("wiki/", 390)):
        phone = width < 600
        ctx, page, f, _, _ = open_page(
            browser, server, route, width=width, has_touch=phone, is_mobile=phone, reduced_motion="reduce"
        )
        where = f"the pipeline on /{route} at {width} px"
        root = page.locator("[data-pipeline]")
        heights = set()
        for name in every:
            part = root.locator(f'[data-part="{name}"]')
            # On a phone the panel stands at the foot of the window: a person brings the part above it.
            part.evaluate("(e, phone) => { e.scrollIntoView({ block: phone ? 'start' : 'center', behavior: 'instant' }); if (phone) scrollBy(0, -140); }", phone)
            part.tap() if phone else part.click()
            now = root.evaluate(PIPELINE)
            lit, marks, forms = pipeline_expect(pl, name)
            if now["details"] != [name] or now["pressed"] != [name]:
                faults.append(f"{where}: {name} shows {now['details']}, pressed {now['pressed']}")
            if now["lit"] != lit:
                faults.append(f"{where}: {name} lights {now['lit']}, not {lit}")
            if now["marks"] != marks:
                faults.append(f"{where}: {name} marks {now['marks']}, not {marks}")
            if now["forms"] != forms:
                faults.append(f"{where}: {name} lights the words {now['forms']}, not {forms}")
            if not now["picture"]:
                faults.append(f"{where}: {name} shows no picture, or more than one")
            if now["cut"]:
                faults.append(f"{where}: {name}'s text is cut off")
            if now["crossed"]:
                faults.append(f"{where}: with {name} chosen a line runs through a part: {now['crossed']}")
            if phone and not now["seen"]:
                faults.append(f"{where}: after a tap on {name} its panel is outside the window")
            heights.add(now["height"])
        if not phone:
            if len(heights) > 1:
                faults.append(f"{where}: choosing a part changes the height, {sorted(heights)}")
            # A mouse on its way to a link chooses nothing; one that rests on a part does. The pass is
            # sent in one go: moving a real mouse takes a busy machine long enough to be a rest.
            pressed = lambda: root.evaluate(PIPELINE)["pressed"]  # noqa: E731
            before = pressed()
            part = root.locator('[data-part="flex"]')
            part.evaluate("""e => ['pointermove', 'pointerleave'].forEach((type) =>
                e.dispatchEvent(new PointerEvent(type, { pointerType: 'mouse' })))""")
            page.wait_for_timeout(200)
            if pressed() != before:
                faults.append(f"{where}: a mouse passing over flex chooses it")
            part.hover()
            for _ in range(20):
                if pressed() != before:
                    break
                page.wait_for_timeout(100)
            else:
                faults.append(f"{where}: a mouse resting on a part does not choose it")
        ctx.close()
        faults += [f"{where}: {x}" for x in f]
    return faults + check_pipeline_play(browser, server, pl)


def check_pipeline_play(browser, server: Server, pl: dict) -> list[str]:
    """With motion, a step plays once: its inputs first and the In picture, then its outputs and the
    Out picture, and it ends still with the strip of the home page on that step."""
    faults: list[str] = []
    ctx, page, f, _, _ = open_page(browser, server, "", width=1190, reduced_motion="no-preference")
    root = page.locator("[data-pipeline]")
    state = """root => ({ lit: [...root.querySelectorAll('[data-line].is-on')].map((l) => l.dataset.line).sort(),
      showing: root.querySelector('[data-detail="simulate"] img.is-shown')?.dataset.show,
      strip: document.querySelector('[data-strip].is-on')?.dataset.strip,
      dots: root.querySelectorAll('.pipeline__dot').length })"""
    steps = {s["id"]: s for s in pl["steps"]}
    ins = sorted({i[3] for i in pipeline_items(steps["simulate"], "in", pl["lines"]) if not i[2]})
    part = root.locator('[data-part="simulate"]')
    part.evaluate("e => e.scrollIntoView({ block: 'center', behavior: 'instant' })")
    # Every state is noted as the diagram passes through it: a busy machine looks at any fixed time too late.
    root.evaluate(f"""root => {{ const state = {state}; window.passed = [];
      new MutationObserver(() => window.passed.push(state(root)))
        .observe(root, {{ subtree: true, childList: true, attributes: true, attributeFilter: ['class'] }}); }}""")
    part.click()
    try:
        page.wait_for_function("() => { const now = window.passed.at(-1); return now?.showing === 'out' && !now.dots; }", timeout=20_000)
    except Exception:
        faults.append("play: 20 s after choosing the Simulator its dots still travel, or its Out picture is not there")
    page.wait_for_timeout(300)  # the point is that nothing more happens
    passed = page.evaluate("window.passed")
    early, late = passed[0], root.evaluate(state)
    if early["lit"] != ins or early["showing"] != "in" or not early["dots"]:
        faults.append(f"play: choosing the Simulator starts with {early}, not its inputs {ins} with the In picture and dots")
    if late["lit"] != pipeline_expect(pl, "simulate")[0] or late["showing"] != "out" or late["dots"]:
        faults.append(f"play: choosing the Simulator ends with {late}, not still on its inputs and outputs")
    if late["strip"] != "simulate":
        faults.append(f"play: the strip shows {late['strip']}, not simulate")
    for part, step in (("head.caps", "prepare"), ("montage", "hand"), ("scan.dwi", "prepare")):
        root.locator(f'[data-part="{part}"]').click()
        if (now := root.evaluate(state)["strip"]) != step:
            faults.append(f"play: choosing {part} moves the strip to {now}, not to {step}")
    films = root.locator("[data-detail] img[data-film]").evaluate_all("all => all.map((i) => i.closest('[data-detail]').dataset.detail)")
    if films != ["flex", "ex"]:
        faults.append(f"play: the films are those of {films}, not of the two searches")
    for step in films:
        faults += check_film(page, root, step)
    ctx.close()
    ctx, page, g, _, _ = open_page(browser, server, "", width=1190, reduced_motion="reduce")
    for step in films:
        page.locator(f'[data-pipeline] [data-part="{step}"]').click()
        src = page.locator(f'[data-detail="{step}"] img.is-shown').get_attribute("src")
        if not src.endswith(f"{step}-end.webp"):
            faults.append(f"play: with reduced motion {step} shows {src}, not the last frame of its film")
    ctx.close()
    return faults + [f"play: {x}" for x in f + g]


def check_film(page, root, step: str) -> list[str]:
    """A search's film follows its In picture, moves, ends still, and runs again from its Out row."""
    film = root.locator(f'[data-detail="{step}"] img[data-film]')

    def runs() -> int:
        """How often the picture changed, looked at every 250 ms until it stood still for a second."""
        page.wait_for_function("e => e.classList.contains('is-shown') && e.src.startsWith('blob:')", arg=film.element_handle(), timeout=20_000)
        page.wait_for_timeout(300)  # the pictures cross-fade
        seen, changes, still = film.screenshot(), 0, 0
        while still < 4 and changes < 60:
            page.wait_for_timeout(250)
            now = film.screenshot()
            changes, still, seen = (changes, still + 1, seen) if now == seen else (changes + 1, 0, now)
        return changes

    root.locator(f'[data-part="{step}"]').click()
    first = runs()
    shown = root.locator(f'[data-detail="{step}"] img.is-shown').count()
    root.locator(f'[data-detail="{step}"] button[data-show="in"]').click()
    back = root.locator(f'[data-detail="{step}"] img.is-shown').get_attribute("data-show")
    root.locator(f'[data-detail="{step}"] button[data-show="out"]').click()
    again = runs()
    faults = [] if 3 <= first < 60 and 3 <= again < 60 else [f"play: the film of {step} changed {first} times, then {again} times: it does not play once and stop"]
    if shown != 1 or back != "in":
        faults.append(f"play: {step} shows {shown} pictures after its film, and the {back} picture for its In row")
    return faults


# The pages the header leads to, but Developers: a long guide page, where a heading at the window's foot is
# ordinary reading.
FIRST_SCREENS = ("", "wiki/", "installation/", "learn/", "publications/", "releases/", "about/")
# Desktop windows from 1024 x 600 to 2560 x 1440 (1212 px is the owner's Safari, 1288 their usual window; the
# columns stop widening before 1920 px), then phones' first screens with the browser's bars shown. A heading
# stands alone over a range of window heights as tall as itself and two lines of its text, 75 px at the least
# on these pages (How to cite, on a phone), so a step of 40 px lands in every range.
DESKTOPS = [(w, h) for w in (1024, 1212, 1288, 1440, 1680, 1920, 2560) for h in range(600, 1441, 40)]
PHONES = [(w, h) for w in (360, 390, 430) for h in range(560, 941, 40)]

FIRST_SCREEN = r"""() => {
  // The text of every h2 and h3 whose top is in the first screen with less than two lines of its section in
  // view below it. A section that ends above the fold is whole, however short; the title of a list's item (a
  // paper, a person) is left out, since a list may run on below the fold like a long page.
  const fold = innerHeight, main = document.querySelector('main');
  const shown = (e) => { const r = e.getBoundingClientRect(); return r.width > 1 && r.height > 1 && getComputedStyle(e).visibility === 'visible'; };
  const lineOf = (e) => { const s = getComputedStyle(e); return s.lineHeight === 'normal' ? 1.2 * parseFloat(s.fontSize) : parseFloat(s.lineHeight); };
  const walk = document.createTreeWalker(main, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
  const after = (n) => { walk.currentNode = n; for (;;) { const s = walk.nextSibling(); if (s) return s; if (!walk.parentNode() || walk.currentNode === main) return null; } };
  const range = document.createRange();
  const found = [];
  for (const h of main.querySelectorAll('h2, h3')) {
    if (!shown(h) || h.closest('li')) continue;
    const top = h.getBoundingClientRect().top;
    if (top > fold - 1) continue;  // below the fold, or less than a pixel of its box above it: no ink in view
    // What follows the heading up to the next heading that shows: where its text or picture starts, how far
    // below that two lines end (the second line's letters, or two lines of a picture), and whether all of it
    // is above the fold.
    let first = null, need = 0, whole = true;
    for (let n = after(h); n; n = walk.nextNode()) {
      let box;
      if (n.nodeType === 1) {
        if (/^H[1-6]$/.test(n.tagName) && shown(n)) { whole = n.getBoundingClientRect().top <= fold; break; }
        if (!/^(IMG|CANVAS|VIDEO|IFRAME|svg)$/.test(n.tagName) || !shown(n)) continue;
        box = [n.getBoundingClientRect()];
      } else {
        if (!n.data.trim() || !shown(n.parentElement)) continue;
        range.selectNodeContents(n);
        box = [...range.getClientRects()].filter((b) => b.width > 0 && b.height > 0);
        if (!box.length) continue;
      }
      if (!first) {
        first = box[0];
        const line = lineOf(n.nodeType === 1 ? document.body : n.parentElement);
        need = n.nodeType === 1 ? 2 * line : line + first.height;  // a text box is its first line's letters
      }
      if (box.at(-1).bottom > fold) { whole = false; break; }
    }
    if (first && !whole && fold - first.top < need - 1)
      found.push(h.textContent.trim().slice(0, 60));
  }
  return found;
}"""


def check_first_screen(browser, server: Server, pages: list[str]) -> list[str]:
    """No heading waits alone at the foot of a top-level page's first screen, at any window size.

    As in print, where a heading never ends a page: a heading in the first screen shows two lines of its
    section below it (CSS's default for orphans, the lines a browser keeps together when it prints), or starts
    below the fold. A page whose first part is one screen keeps this by letting that part fill the window
    (_pages.scss .page__first, _docs.scss .next-screen). Each size is read straight after the resize, with no
    wait for a frame: the browser lays the page out when it is read and no script sizes these first screens.
    Motion is reduced so that the live scenes stand still; with them moving the answers are the same and the
    sweep takes twice as long.
    """
    faults: list[str] = []
    for route in (r for r in FIRST_SCREENS if r in pages):
        for sizes, phone in ((DESKTOPS, False), (PHONES, True)):
            ctx, page, f, _, _ = open_page(browser, server, route, width=sizes[0][0], reduced_motion="reduce",
                                           is_mobile=phone, has_touch=phone)
            settle(page)
            found: dict[str, list[str]] = {}
            for w, h in sizes:
                page.set_viewport_size({"width": w, "height": h})
                for text in page.evaluate(FIRST_SCREEN):
                    found.setdefault(text, []).append(f"{w}x{h}")
            ctx.close()
            faults += [f'first screen: /{route} "{text}" stands at the foot of the window without two lines of its'
                       f' section, at {", ".join(at[:5])}{f" and {len(at) - 5} more sizes" if len(at) > 5 else ""}'
                       for text, at in found.items()]
            faults += [f"first screen: /{route}: {x}" for x in f]
    return faults


def check_about(browser, server: Server, pages: list[str]) -> list[str]:
    """About is one screen: the people, Take part and Acknowledgments, in the owner's window of 1288 x 678 px."""
    ctx, page, f, _, _ = open_page(browser, server, "about/", width=1288, height=678)
    settle(page)
    # The words and pictures, not the boxes: the page itself fills the window on purpose.
    ends = page.eval_on_selector_all("main p, main h1, main h2, main h3, main img, main a", "all => all.filter((e) => e.getClientRects().length).map((e) => Math.round(e.getBoundingClientRect().bottom))")
    faults = [] if ends and max(ends) <= 678 else [f"about: the page ends at {max(ends or [0])} px, not in the first 678"]
    # A wide font, as a Linux runner's system font is, must fit too (it measured 55 px taller than macOS's).
    page.add_style_tag(content=':root { --font-ui: Verdana, "DejaVu Sans", sans-serif !important; }')
    wide = page.eval_on_selector_all("main p, main h1, main h2, main h3, main img, main a", "all => all.filter((e) => e.getClientRects().length).map((e) => Math.round(e.getBoundingClientRect().bottom))")
    if wide and max(wide) > 678:
        faults.append(f"about: in a wide font the page ends at {max(wide)} px, not in the first 678")
    # The footer is always below the fold, also in a tall window: the page fills it.
    for height in (678, 1200):
        page.set_viewport_size({"width": 1920 if height > 678 else 1288, "height": height})
        foot = page.evaluate("Math.round(document.querySelector('footer').getBoundingClientRect().top)")
        if foot < height:
            faults.append(f"about: the footer starts at {foot} px, inside a window {height} px tall")
    ctx.close()
    return faults + [f"about: {x}" for x in f]


FOCUS_RING = r"""() => { const e = document.activeElement, s = getComputedStyle(e);
  return { name: e.tagName.toLowerCase() + (e.className && typeof e.className === 'string' ? '.' + e.className.split(' ')[0] : ''),
           ring: (s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) > 0) || s.boxShadow !== 'none' || (() => {
             const p = e.parentElement, ps = p && getComputedStyle(p);  // a box that marks :focus-within, as the search field does
             return !!p && p.matches(':focus-within') && parseFloat(ps.borderTopWidth) > 0 && !/rgba\(.*, 0\)$|transparent/.test(ps.borderTopColor); })(),
           shown: (() => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && r.bottom > 0 && r.top < innerHeight; })() }; }"""


def check_keyboard(browser, server: Server, pages: list[str]) -> list[str]:
    """Skip link first, a visible focus ring on every stop, sidebar groups and the picture viewer by key."""
    faults: list[str] = []
    ctx, page, f, _, _ = open_page(browser, server, "wiki/analyzer/")
    page.keyboard.press("Tab")
    first = page.evaluate(FOCUS_RING)
    if "skip-link" not in first["name"] or not first["shown"]:
        faults.append(f"keyboard: the first Tab reaches {first['name']} (shown: {first['shown']}), not a visible skip link")
    page.keyboard.press("Enter")
    page.wait_for_timeout(200)
    if not page.url.endswith("#content"):
        faults.append("keyboard: the skip link does not move to the content")
    page.goto(server.url + "wiki/analyzer/")
    unringed = set()
    for _ in range(25):
        page.keyboard.press("Tab")
        stop = page.evaluate(FOCUS_RING)
        if stop["name"] != "body" and not stop["ring"]:
            unringed.add(stop["name"])
    if unringed:
        faults.append(f"keyboard: no visible focus on {sorted(unringed)}")
    toggle = page.locator(".sidebar-nav__toggle").first
    if toggle.count():
        before = toggle.get_attribute("aria-expanded")
        toggle.focus()
        page.keyboard.press("Enter")
        if toggle.get_attribute("aria-expanded") == before:
            faults.append("keyboard: Enter on a sidebar group does not open or close it")
    shut = page.locator(".sidebar-nav__label[aria-expanded=false]").first
    if not shut.count():
        faults.append("keyboard: no shut sidebar group on wiki/analyzer/ to open")
    else:
        controls = shut.get_attribute("aria-controls")
        shut = page.locator(f".sidebar-nav__label[aria-controls='{controls}']")  # the same one once it opens
        shut.focus()
        page.keyboard.press("Enter")
        page.wait_for_timeout(250)
        first = page.locator(f"#{controls} > li > :is(a, button)").first  # a page, or a page with pages of its own
        page.keyboard.press("Tab")
        if shut.get_attribute("aria-expanded") != "true" or not first.is_visible():
            faults.append("keyboard: Enter on a shut sidebar group does not open it")
        elif not first.evaluate("e => e === document.activeElement"):
            faults.append("keyboard: Tab after opening a sidebar group does not go to its first entry")
    picture = page.locator("[role=button][aria-label^='See in full']").first
    if not picture.count():
        faults.append("keyboard: no picture to open in the viewer on wiki/analyzer/")
    else:
        picture.focus()
        page.keyboard.press("Enter")
        page.wait_for_timeout(200)
        if not page.is_visible("dialog.wiki-lightbox[open] img"):
            faults.append("keyboard: Enter on a picture does not open the viewer")
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)
        if page.locator("dialog.wiki-lightbox[open]").count():
            faults.append("keyboard: Escape does not close the viewer")
        elif page.evaluate("document.activeElement.getAttribute('role')") != "button":
            faults.append("keyboard: closing the viewer does not return focus to the picture")
    ctx.close()
    return faults + [f"keyboard: {x}" for x in f]


def check_copy(browser, server: Server, pages: list[str]) -> list[str]:
    """Every block of code has one copy button inside it, which puts that block's text on the clipboard."""
    faults: list[str] = []
    for route in ("", "installation/bash-cli/"):
        if route not in pages:
            continue
        ctx, page, f, _, _ = open_page(browser, server, route, permissions=["clipboard-read", "clipboard-write"])
        # The blocks as the page sends them, without its scripts: the home page's are two in one box.
        blocks = page.evaluate("""async () => {
          const sent = new DOMParser().parseFromString(await (await fetch(location.href)).text(), 'text/html');
          const all = [...sent.querySelectorAll('pre:not(.mermaid)')], boxes = new Set(all.map((p) => p.closest('.run__box') || p));
          return [...boxes].map((b) => (b.matches('pre') ? [b] : [...b.querySelectorAll('pre')]).map((p) => p.textContent.trimEnd()).join('\\n\\n') + '\\n'); }""")
        buttons = page.locator(".copy__button")
        if not blocks or buttons.count() != len(blocks):
            faults.append(f"copy: /{route} has {buttons.count()} copy buttons for {len(blocks)} blocks of code")
            ctx.close()
            continue
        for i, code in enumerate(blocks):
            button = buttons.nth(i)
            if not button.is_visible():  # the code of a step not chosen, or of a closed part
                continue
            button.click()
            page.wait_for_function("(b) => b.getAttribute('aria-label') !== 'Copy code'", arg=button.element_handle())
            if button.get_attribute("aria-label") != "Copied" or page.evaluate("navigator.clipboard.readText()") != code:
                faults.append(f"copy: button {i + 1} of /{route} does not copy its block")
            if not button.evaluate("(b) => { const [r, p] = [b, b.parentNode].map((e) => e.getBoundingClientRect()); return r.left >= p.left && r.right <= p.right && r.top >= p.top && r.bottom <= p.bottom; }"):
                faults.append(f"copy: button {i + 1} of /{route} stands outside its block")
        ctx.close()
        faults += [f"copy: {x}" for x in f]
    return faults


def check_no_script(browser, server: Server, route: str) -> list[str]:
    """Without JavaScript the page has its heading, all sidebar groups are open, downloads show."""
    faults: list[str] = []
    ctx = browser.new_context(java_script_enabled=False, viewport={"width": 1440, "height": HEIGHT})
    page = ctx.new_page()
    page.goto(server.url + route)
    if page.locator("h1:visible").count() != 1:
        faults.append("does not show one heading")
    shut = page.locator(".sidebar-nav a").evaluate_all("l => l.filter(e => !e.offsetHeight || getComputedStyle(e).visibility !== 'visible').length")
    if shut:
        faults.append(f"{shut} sidebar entr{'y' if shut == 1 else 'ies'} hidden")
    if route == "installation/" and page.locator(".download-options a:visible").count() < 3:
        faults.append(f"shows {page.locator('.download-options a:visible').count()} download links")
    ctx.close()
    return faults


def check_motion(browser, server: Server, route: str) -> list[str]:
    """With reduced motion asked for, nothing moves on its own and scrolling is not smooth."""
    faults: list[str] = []
    ctx, page, f, _, _ = open_page(browser, server, route, reduced_motion="reduce")
    settle(page)
    moving = page.evaluate("""() => document.getAnimations().filter(a => a.playState === 'running'
        && (a.effect?.getTiming().duration || 0) > 10).map(a => a.effect.target?.tagName + ' ' + (a.animationName || a.transitionProperty || ''))""")
    if moving:
        faults.append(f"still animates {moving[:3]}")
    if page.evaluate("getComputedStyle(document.documentElement).scrollBehavior") == "smooth":
        faults.append("scrolls smoothly")
    ctx.close()
    return faults


def check_missing(browser, server: Server, pages: list[str]) -> list[str]:
    """A missing address answers 404 with the site's 404 page, which works at any depth."""
    faults: list[str] = []
    ctx, page, f, _, r = open_page(browser, server, "wiki/no-such-page/deeper/")
    if not r or r.status != 404:
        faults.append(f"404: a missing page answered {r.status if r else 'nothing'}")
    elif page.locator("h1:visible").count() != 1:
        faults.append("404: the missing-page answer shows no heading")
    settle(page)
    faults += [f"404: {x}" for x in f if "no-such-page" not in x and "status of 404" not in x]  # the 404 itself
    ctx.close()
    return faults


# Computer screens, in CSS px: laptops and desktops from 1280 x 720 to 4K at 100 % (3840 x 2160), ultrawides,
# a short window and narrow desktop windows. Browser zoom is one of these too: 1920 x 1080 at 150 % is 1280 x 720.
SCREENS = ((1920, 1080), (1280, 720), (1280, 800), (1366, 768), (1440, 900), (1536, 864), (1600, 900), (1680, 1050),
           (1920, 1200), (2560, 1080), (2560, 1440), (3440, 1440), (3840, 2160), (1440, 640), (1024, 768), (1100, 800))
MAX_CHARS = 95  # "about 90" characters a line: the article's text runs to 91 (--text, 41rem of 17 px)
SHARE = 0.7  # of the page's share of a 1920 x 1080 window that a larger one keeps (_base.scss, html)
BLUR = 1.25  # how far past its own pixels a picture may be drawn
# About stands in one 1288 x 678 screen (check_about), so its introduction and its thanks run wide: at about
# 90 characters a line the page ended at 689 px (737 in a wide font), measured 2026-12-20.
WIDE_ON_PURPOSE = ".page__inner:has(.people) .page__title + p, .about-more p"

# A window's view: does the page scroll sideways; which header entries stand past the window's edge, below the
# header or under something else; how wide the content is against the window's 16:9 part (an ultrawide's sides
# are not counted); and how tall the first full-screen section's content is against the room under the header.
SCREEN = """() => {
  const vw = document.documentElement.clientWidth, vh = innerHeight;
  const shown = (e) => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e); return r.width >= 1 && r.height >= 1 && s.visibility === 'visible' && s.display !== 'none'; };
  const header = document.querySelector('.site-header').getBoundingClientRect();
  const bad = [...document.querySelectorAll('.site-brand, .site-nav__link, .site-nav__more, #search-input, #theme-toggle, .site-nav__tools .github, .nav-toggle')].filter(shown).filter((e) => {
    const r = e.getBoundingClientRect(), hit = document.elementFromPoint((r.left + r.right) / 2, (r.top + r.bottom) / 2);
    return r.left < 0 || r.right > vw || r.bottom > header.bottom + 1 || !hit || !(e === hit || e.contains(hit)); })
    .map((e) => (e.getAttribute('aria-label') || e.placeholder || e.textContent).trim().slice(0, 30));
  let left = Infinity, right = -Infinity;
  for (const e of document.querySelectorAll('main :is(p, h1, h2, h3, li, img, canvas, video, svg, table, pre)')) {
    const r = e.getBoundingClientRect(); if (!shown(e) || r.top > 3 * vh) continue; left = Math.min(left, r.left); right = Math.max(right, r.right); }
  const bay = document.querySelector('[data-bay], .lab');
  let tall = null;
  if (bay && shown(bay)) {
    let top = Infinity, bottom = -Infinity;
    for (const e of bay.querySelectorAll('*')) { if (e.children.length || !shown(e)) continue; const r = e.getBoundingClientRect(); top = Math.min(top, r.top); bottom = Math.max(bottom, r.bottom); }
    tall = (bottom - top) / (vh - header.height);
  }
  return { over: document.documentElement.scrollWidth - vw, header: bad, wide: (right - left) / Math.min(vw, vh * 16 / 9), tall }; }"""

# Lines longer than MAX_CHARS characters, counted letter by letter, in blocks of text that could hold one
# (their width over half their font size), not in a table's cells, which the table's columns size; and
# pictures drawn more than BLUR times their own pixels.
READING = """([most, blur, skip]) => {
  const lines = [], blurred = [], range = document.createRange();
  for (const p of document.querySelectorAll('main :is(p, li, dd, blockquote, figcaption)')) {
    const r = p.getBoundingClientRect(), size = parseFloat(getComputedStyle(p).fontSize);
    if (r.width < 1 || r.width / (0.45 * size) < most || p.querySelector('p, li, ul, ol, table, pre, div') || p.matches(skip)) continue;
    const walk = document.createTreeWalker(p, NodeFilter.SHOW_TEXT), count = new Map();
    for (let n; (n = walk.nextNode());) for (let i = 0; i < n.data.length; i++) {
      range.setStart(n, i); range.setEnd(n, i + 1);
      const b = range.getClientRects()[0]; if (b) count.set(Math.round(b.top / 6), (count.get(Math.round(b.top / 6)) || 0) + 1); }
    const full = [...count.values()].slice(0, -1);  // the last line of a block is as short as it falls
    if (full.length && Math.max(...full) > most) lines.push([Math.max(...full), p.textContent.trim().slice(0, 40)]);
  }
  for (const i of document.images) {
    const r = i.getBoundingClientRect();
    if (r.width > 200 && i.naturalWidth && r.width * devicePixelRatio > blur * i.naturalWidth && getComputedStyle(i).visibility === 'visible')
      blurred.push([(i.currentSrc || i.src).split('/').pop(), Math.round(r.width), i.naturalWidth]);
  }
  return { lines, blurred }; }"""


def screen_faults(route: str, views: dict[tuple[int, int], dict]) -> list[str]:
    """The faults of a page's SCREEN views, by window size (the first is 1920 x 1080, the reference)."""
    faults: list[str] = []
    ref = views[SCREENS[0]]
    for (w, h), v in views.items():
        at = f"/{route} at {w}x{h}"
        if v["over"] > 1:
            faults.append(f"{at} scrolls sideways by {v['over']} px")
        if v["header"]:
            faults.append(f"{at}: the header's {', '.join(map(repr, v['header']))} past the window, below the header or covered")
        if w >= 1920 and h >= 1080 and (w, h) != SCREENS[0]:  # a larger window: the page keeps its share of it
            if v["wide"] < SHARE * ref["wide"]:
                faults.append(f"{at}: the content takes {v['wide']:.0%} of the window's width, against {ref['wide']:.0%} at 1920x1080"
                              " (lost in the empty space round it)")
            if v["tall"] is not None and ref["tall"] is not None and v["tall"] < SHARE * ref["tall"]:
                faults.append(f"{at}: the first full-screen section's content takes {v['tall']:.0%} of the window's height,"
                              f" against {ref['tall']:.0%} at 1920x1080")
    return faults


def check_screens(browser, server: Server, route: str) -> list[str]:
    """At every computer screen of SCREENS: no sideways scroll, the whole header, and on a larger window than
    1920 x 1080 the content and the first full-screen section keep their share of it; at 1920 x 1080 and at
    3840 x 2160 (where px gaps leave the columns widest) no line of text longer than MAX_CHARS characters, and
    at 3840 x 2160 no picture drawn past its pixels. Each of the two is a first visit at its size, so a picture
    is the one the browser picks there."""
    faults: list[str] = []
    for w, h in ((1920, 1080), (3840, 2160)):
        ctx, page, f, _, _ = open_page(browser, server, route, width=w, height=h)
        try:
            page.evaluate("() => { for (const i of document.images) i.loading = 'eager'; }")
            page.evaluate("Promise.race([Promise.allSettled([...document.images].map((i) => i.decode())), new Promise((r) => setTimeout(r, 15000))])")
            settle(page)
            read = page.evaluate(READING, [MAX_CHARS, BLUR, WIDE_ON_PURPOSE])
            faults += [f"/{route} at {w}x{h}: a line of {n} characters: {text!r}" for n, text in read["lines"]]
            if w == 3840:
                faults += [f"/{route} at {w}x{h}: {name} drawn {shown} px wide from {own} px" for name, shown, own in read["blurred"]]
                views = {}
                for size in SCREENS:
                    page.set_viewport_size({"width": size[0], "height": size[1]})
                    try:  # a live scene follows the new size with its next frame
                        page.wait_for_function("document.documentElement.scrollWidth <= innerWidth + 1", timeout=2000)
                    except Exception:  # still too wide: SCREEN says by how much
                        pass
                    views[size] = page.evaluate(SCREEN)
                faults += screen_faults(route, views)
        finally:
            ctx.close()
        faults += f
    return faults

ONCE: Sequence[Callable] = (
    check_header, check_widths, check_first_screen, check_search, check_search_answers, check_search_order,
    check_pipeline, check_about, check_theme, check_phone, check_keyboard, check_copy, check_missing,
    check_header_menu, check_header_tools, check_outline_groups, check_lines, check_sidebar_memory, check_folds,
)
PER_PAGE = {check_no_script: "no JavaScript", check_motion: "reduced motion", check_screens: "computer screens"}


# ---------------------------------------------------------------- running it


def run(site: Path, routes: list[str], workers: int, log=print) -> tuple[dict[str, list[str]], dict[str, int]]:
    """Every check, spread over ``workers`` threads, each with its own browser."""
    from playwright.sync_api import sync_playwright

    server = serve(site)
    jobs: queue.Queue = queue.Queue()
    for fn in ONCE:  # the long ones first, so they do not trail
        jobs.put((fn, None, None, None))
    for route in routes:
        for theme in THEMES:
            for width in WIDTHS:
                jobs.put((check_view, route, theme, width))
        for fn in PER_PAGE:
            jobs.put((fn, route, None, None))
    faults: dict[str, list[str]] = {}
    first_view: dict[str, int] = {}
    lock = threading.Lock()
    errors: list[BaseException] = []

    def one(browser, fn, route, theme, width) -> tuple[str, list[str]]:
        if fn is check_view:
            found, n = check_view(browser, server, route, theme, width)
            if theme == "light" and width == 1440:
                with lock:
                    first_view[route] = n
            return f"/{route} ({theme}, {width} px)", found
        if fn in PER_PAGE:
            return f"/{route} ({PER_PAGE[fn]})", fn(browser, server, route)
        return fn.__name__, fn(browser, server, routes)

    def worker():
        try:
            with sync_playwright() as p:
                browser = launch(p)
                while True:
                    try:
                        job = jobs.get_nowait()
                    except queue.Empty:
                        break
                    try:
                        key, found = one(browser, *job)
                    except Exception as e:  # a page that hangs or crashes is a fault of that page
                        key, found = f"{job[0].__name__} {job[1:]}", [f"could not check: {str(e).splitlines()[0][:200]}"]
                    if found:
                        with lock:
                            faults.setdefault(key, []).extend(found)
                browser.close()
        except BaseException as e:
            errors.append(e)

    threads = [threading.Thread(target=worker) for _ in range(workers)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    server.close()
    if errors:
        raise errors[0]
    return faults, first_view


def main(argv: Sequence[str] | None = None, log=print) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    workers = os.cpu_count() or 4
    only: list[str] = []
    while len(args) > 1 and args[-2] in ("--workers", "--only"):
        flag, value = args[-2:]
        del args[-2:]
        if flag == "--workers":
            workers = int(value)
        else:
            only.append(value.strip("/") + ("/" if value.strip("/") else ""))
    if len(args) != 1:
        print("usage: python docs/tests/check_pages.py SITE [--workers N] [--only ROUTE]", file=sys.stderr)
        return 2
    site = Path(args[0])
    if not (site / "index.html").is_file():
        print(f"error: no built site at {site}", file=sys.stderr)
        return 2
    try:
        import playwright  # noqa: F401
    except ImportError:
        print("error: Playwright is not installed (pip install -r docs/tests/requirements.txt)", file=sys.stderr)
        return 2
    pages, other = site_pages(site)
    if only:
        pages = [p for p in pages if p in only]
    if not pages:
        print("error: no pages to check", file=sys.stderr)
        return 2
    started = time.monotonic()
    try:
        faults, first_view = run(site, pages, workers)
    except Exception as e:  # no browser, typically
        print(f"error: cannot run the browser: {str(e).splitlines()[0]}", file=sys.stderr)
        return 2
    seconds = time.monotonic() - started
    heavy = sorted(first_view.items(), key=lambda kv: -kv[1])[:8]
    log(f"Heaviest first views (1440 px, nothing cached, third-party hosts not counted):")
    for route, n in heavy:
        log(f"  {n:>10,}  /{route}  ({page_type(route)}, limit {BYTE_LIMITS[page_type(route)]:,})")
    over = byte_faults(first_view)
    if over:
        faults.setdefault("bytes", []).extend(over)
    views = len(pages) * len(THEMES) * len(WIDTHS)
    log(f"{len(pages)} pages, {views} views, {len(pages) * len(PER_PAGE)} without script, with reduced motion or at {len(SCREENS)} computer screens"
        f" and {len(ONCE)} site checks in {seconds:.0f} s on {workers} workers.")
    if faults:
        n = sum(len(v) for v in faults.values())
        print(f"{n} fault(s) in {len(faults)} view(s) or check(s):", file=sys.stderr)
        for key in sorted(faults):
            for fault in dict.fromkeys(faults[key]):
                print(f"  {key}: {fault}", file=sys.stderr)
        return 1
    log(
        f"All pass ({len(other)} other HTML files not checked: {', '.join(other) or 'none'}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
