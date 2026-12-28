"""Self-tests for the docs guards: each rule driven red once.

What: the local GitHub Pages server and the first-screen rule (check_pages.py), the picture step (optimize_images.py), the
asset addresses (check_assets.py), the navigation rules (check_nav.py), the pipeline diagram's data
(check_pages.py), the sidebar's pre-paint script (check_no_flash.py), the private-data rules (check_private.py) and the choice
between quick and full checks (check_scope.py). The browser checks themselves are proved by planting faults in a built site.
Expected values are written from GitHub Pages' documented behaviour and from the HTML standard,
never read back from the code under test. Run (2026-12-20)::

    python -m unittest discover -s docs/tests -p 'test_*.py'

The canvas read-back runs only where Playwright has a browser; it says so when it skips.
"""

from __future__ import annotations

import gzip
import subprocess
import sys
import tempfile
import types
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import yaml  # noqa: E402

import check_assets  # noqa: E402
import check_nav  # noqa: E402
import check_no_flash  # noqa: E402
import check_pages  # noqa: E402
import check_private  # noqa: E402
import check_scope  # noqa: E402
import optimize_images  # noqa: E402


def fetch(url: str, **headers) -> tuple[int, dict, bytes]:
    """Status, headers and body, without following redirects."""

    class Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None

    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.build_opener(Stay).open(req) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


class Scope(unittest.TestCase):
    def test_text_and_guide_pictures_are_quick(self):
        for path in (
            "docs/wiki/simulator.md",
            "docs/releases/v3.1.3.md",
            "docs/assets/imgs/simulator/new.png",
            "docs/_data/nav.yml",
            "tit/calc.py",
            "README.md",
        ):
            self.assertFalse(check_scope.needs_full(path), path)

    def test_what_a_scene_reads_is_full_and_so_is_an_unknown_file(self):
        for path in (
            "docs/index.md",
            "docs/learn/vectors.md",
            "docs/_sass/_lab.scss",
            "docs/_includes/home/story.html",
            "docs/assets/demo/search.bin",
            "docs/assets/imgs/home/opening.webp",
            "docs/assets/imgs/learn/beat.webp",
            "docs/tests/check_home.py",
            "docs/something-new.txt",
            ".github/workflows/deploy-docs.yml",
        ):
            self.assertTrue(check_scope.needs_full(path), path)

    def test_one_full_path_among_quick_ones_and_an_empty_list_are_full(self):
        for listed, expected in (
            ("docs/wiki/a.md\n", "full=false\n"),
            ("docs/wiki/a.md\ndocs/index.md\n", "full=true\n"),
            ("", "full=true\n"),
        ):
            done = subprocess.run(
                [sys.executable, check_scope.__file__], input=listed, capture_output=True, text=True, check=True
            )
            self.assertEqual(done.stdout, expected)


class PagesServer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        site = Path(cls.tmp.name)
        (site / "wiki" / "a").mkdir(parents=True)
        (site / "index.html").write_text("<h1>home</h1>")
        (site / "404.html").write_text("<h1>missing</h1>")
        (site / "wiki" / "a" / "index.html").write_text("<h1>a</h1>" + "x" * 2000)
        (site / "feed.xml").write_text("<feed/>")
        (site / "clip.mp4").write_bytes(bytes(range(256)) * 4)
        cls.server = check_pages.serve(site, slow={})
        cls.url = cls.server.url
        cls.origin = cls.url[: -len(check_pages.BASE)]

    @classmethod
    def tearDownClass(cls):
        cls.server.close()
        cls.tmp.cleanup()

    def test_answers_only_under_the_published_path(self):
        self.assertEqual(fetch(self.origin + "/wiki/a/")[0], 404)
        self.assertEqual(fetch(self.url + "wiki/a/")[0], 200)

    def test_a_folder_without_its_slash_is_redirected(self):
        status, headers, _ = fetch(self.url + "wiki/a")
        self.assertEqual((status, headers["Location"]), (301, check_pages.BASE + "wiki/a/"))
        self.assertEqual(fetch(self.origin + "/TI-Toolbox")[0], 301)

    def test_a_missing_page_gets_the_sites_404_page(self):
        status, _, body = fetch(self.url + "no/such/page/")
        self.assertEqual((status, body), (404, b"<h1>missing</h1>"))

    def test_text_is_gzipped_when_asked(self):
        _, headers, body = fetch(self.url + "wiki/a/", **{"Accept-Encoding": "gzip"})
        self.assertEqual(headers["Content-Encoding"], "gzip")
        self.assertTrue(gzip.decompress(body).startswith(b"<h1>a</h1>"))
        self.assertTrue(headers["Content-Type"].startswith("text/html"))

    def test_byte_ranges(self):
        status, headers, body = fetch(self.url + "clip.mp4", Range="bytes=10-19")
        self.assertEqual((status, headers["Content-Range"], body), (206, "bytes 10-19/1024", bytes(range(10, 20))))
        self.assertEqual(fetch(self.url + "clip.mp4", Range="bytes=5000-")[0], 416)

    def test_host_file_types(self):
        self.assertEqual(fetch(self.url + "feed.xml")[1]["Content-Type"], "application/xml")
        self.assertEqual(fetch(self.url + "clip.mp4")[1]["Content-Type"], "video/mp4")

    def test_a_cached_file_is_not_sent_again(self):
        etag = fetch(self.url + "feed.xml")[1]["ETag"]
        self.assertEqual(fetch(self.url + "feed.xml", **{"If-None-Match": etag})[0], 304)

    def test_bytes_are_counted_per_visit(self):
        fetch(self.url + "wiki/a/", **{"x-check": "t1"})
        self.assertEqual(self.server.bytes("t1"), len("<h1>a</h1>") + 2000)
        self.assertEqual(self.server.bytes("t2"), 0)


class PagesRules(unittest.TestCase):
    def test_byte_limits_by_page_type(self):
        limit = check_pages.BYTE_LIMITS["guide"]
        self.assertEqual(check_pages.byte_faults({"wiki/x/": limit}), [])
        self.assertEqual(len(check_pages.byte_faults({"wiki/x/": limit + 1})), 1)
        self.assertEqual(check_pages.page_type(""), "home")
        self.assertEqual(check_pages.page_type("learn/"), "learn")

    def test_only_listed_third_parties_may_fail(self):
        self.assertEqual(check_pages.absent_host("https://cdn.jsdelivr.net/npm/katex"), "cdn.jsdelivr.net")
        self.assertIsNone(check_pages.absent_host("https://example.org/x.js"))
        self.assertTrue(check_pages.absent_host("https://idossha.github.io/ti-toolbox-heads/v1/heads.json"))
        self.assertIsNone(check_pages.absent_host("https://idossha.github.io/TI-Toolbox/assets/js/site.js"))

    def test_a_failed_request_is_a_fault_unless_the_browser_cancelled_it(self):
        on, faults = {}, []
        check_pages.watch(types.SimpleNamespace(on=on.__setitem__), faults)

        def fails(url: str, why: str) -> str:
            faults.clear()
            on["requestfailed"](types.SimpleNamespace(url=url, failure=why))
            return " ".join(faults)

        own = "blob:http://127.0.0.1:4000/43e2d3fa"
        # WebKit's words, on macOS and on Linux, for a part of a video it no longer needs
        self.assertEqual(fails(own, "cancelled") + fails(own, "Load request cancelled"), "")
        # and for an address the page gave up too early
        self.assertIn("request failed: blob:", fails(own, "The operation couldn\u2019t be completed. (WebKitBlobResource error 1.)"))
        self.assertIn("unexpected host", fails("blob:https://example.org/43e2d3fa", "cancelled"))
        self.assertIn("unexpected host", fails("https://example.org/x.js", "cancelled"))
        self.assertIn("request failed: http", fails("http://127.0.0.1:4000/x.js", "cancelled"))

    def test_canvas_pixels_are_read_back(self):
        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as p:
                browser = check_pages.launch(p)
                page = browser.new_page()
                page.set_content("<canvas width=40 height=20></canvas><script>const c=document.querySelector('canvas').getContext('2d');"
                                 "c.fillStyle='#ff0000';c.fillRect(0,0,20,20);c.fillStyle='#0000ff';c.fillRect(20,0,20,20)</script>")
                img = check_pages.canvas_pixels(page.locator("canvas"))
                browser.close()
        except Exception as e:  # no Playwright or no browser here
            self.skipTest(f"skipping: no browser ({str(e).splitlines()[0][:80]})")
        self.assertEqual(img.getpixel((5, 10))[:3], (255, 0, 0))
        self.assertEqual(img.getpixel((35, 10))[:3], (0, 0, 255))


class Screens(unittest.TestCase):
    """check_pages.screen_faults over hand-written views, and READING on a page whose lines and pictures follow
    from its CSS: in a monospace font a block ``N ch`` wide holds N characters a line, and a picture's own width is
    the PNG's."""

    def views(self, **at):
        good = {"over": 0, "header": [], "wide": 0.6, "tall": 0.7}
        return {size: dict(good, **at.get(f"{size[0]}x{size[1]}", {})) for size in check_pages.SCREENS}

    def test_a_page_that_keeps_its_share_passes(self):
        self.assertEqual(check_pages.screen_faults("x/", self.views()), [])
        self.assertEqual(check_pages.screen_faults("x/", self.views(**{"3840x2160": {"wide": 0.6 * 0.7}})), [])

    def test_each_rule_fails(self):
        cases = {
            "1280x720": ({"over": 40}, "scrolls sideways by 40 px"),
            "1024x768": ({"header": ["TI-Toolbox on GitHub"]}, "'TI-Toolbox on GitHub' past the window"),
            "3840x2160": ({"wide": 0.3}, "takes 30% of the window's width, against 60%"),
            "2560x1440": ({"tall": 0.3}, "first full-screen section's content takes 30%"),
        }
        for size, (view, words) in cases.items():
            faults = check_pages.screen_faults("x/", self.views(**{size: view}))
            self.assertEqual(len(faults), 1, faults)
            self.assertIn(f"/x/ at {size}", faults[0])
            self.assertIn(words, faults[0])

    def test_share_is_asked_only_of_windows_larger_than_the_reference(self):
        # A short or narrow window shows less of the page by nature; a page with no full-screen section has no tall.
        small = self.views(**{"1440x640": {"wide": 0.1, "tall": 0.1}, "1100x800": {"wide": 0.1}, "1280x720": {"tall": 0.1}})
        self.assertEqual(check_pages.screen_faults("x/", small), [])
        none = {size: dict(v, tall=None) for size, v in self.views().items()}
        self.assertEqual(check_pages.screen_faults("x/", none), [])

    def test_reading_counts_lines_and_pictures(self):
        import base64
        import io

        from PIL import Image

        png = io.BytesIO()
        Image.new("RGB", (100, 50), "white").save(png, "PNG")
        src = "data:image/png;base64," + base64.b64encode(png.getvalue()).decode()
        words = "abcd " * 80  # 400 characters, words of five with the space
        html = (f"<style>main * {{ font: 16px monospace; margin: 0 }}</style><main>"
                f"<p id=long style='width: 100ch'>{words}</p><p style='width: 90ch'>{words}</p>"
                f"<p class=wide style='width: 100ch'>{words}</p><table><tr><td style='width: 100ch'>{words}</td></tr></table>"
                f"<img src='{src}' style='width: 300px'><img src='{src}' style='width: 120px'></main>")
        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as p:
                browser = check_pages.launch(p)
                page = browser.new_page(viewport={"width": 1800, "height": 900})
                page.set_content(html)
                got = page.evaluate(check_pages.READING, [check_pages.MAX_CHARS, check_pages.BLUR, ".wide"])
                browser.close()
        except Exception as e:  # no Playwright or no browser here
            self.skipTest(f"skipping: no browser ({str(e).splitlines()[0][:80]})")
        # 100 ch hold twenty words a line: 99 or 100 characters with the space where the line breaks. The 90 ch
        # block, the skipped one and the table's cell are not reported.
        self.assertEqual(len(got["lines"]), 1, got["lines"])
        self.assertIn(got["lines"][0][0], (99, 100))
        # 300 px from 100 px is three times its pixels; 120 px is under the 200 px a picture must reach to count.
        self.assertEqual([b[1:] for b in got["blurred"]], [[300, 100]])


class FirstScreen(unittest.TestCase):
    """check_pages.FIRST_SCREEN on a page laid out in whole pixels: each answer follows from its CSS, whatever the
    font, since a line's letters sit inside its 20 px."""

    # A at 500-530, its lines at 530, 550 and 570; B at 590, its line at 620; C, a list item's title, at 640,
    # its line at 670; E at 690, a picture at 720-820; D at 820 with nothing after it.
    PAGE = ("<style>body{margin:0;font:16px/20px sans-serif} h2,h3,p,ul,li{margin:0;padding:0}"
            " h2,h3{height:30px;font-size:20px;line-height:30px} canvas{display:block}</style>"
            "<main><div style='height:500px'></div><h2>A</h2><p>a1</p><p>a2</p><p>a3</p><h2>B</h2><p>b1</p>"
            "<ul><li><h3>C</h3><p>c1</p></li></ul><h2>E</h2><canvas width=100 height=100></canvas><h2>D</h2></main>")

    def test_a_heading_shows_two_lines_of_its_section_or_waits_below_the_fold(self):
        want = {
            545: ["A"],  # A's first line cut by the window's foot
            560: ["A"],  # one line and a half
            575: [],     # two lines shown; the section runs on below
            590: [],     # A's section ends at the foot, where B starts
            600: ["B"],  # B cut by the foot
            625: ["B"],  # B whole, the top of its line's letters below it
            655: [],     # B's section whole; C, a list item's title, may run on below
            750: ["E"],  # 30 px of the picture: less than two 20 px lines
            765: [],     # 45 px of it
            830: [],     # E's section whole; nothing follows D
        }
        try:
            from playwright.sync_api import sync_playwright

            playwright = sync_playwright().start()
            browser = check_pages.launch(playwright)
        except Exception as e:  # no Playwright or no browser here
            self.skipTest(f"skipping: no browser ({str(e).splitlines()[0][:80]})")
        try:
            page = browser.new_page(viewport={"width": 400, "height": 600})
            page.set_content(self.PAGE)
            got = {}
            for height in want:
                page.set_viewport_size({"width": 400, "height": height})
                got[height] = page.evaluate(check_pages.FIRST_SCREEN)
        finally:
            browser.close()
            playwright.stop()
        self.assertEqual(got, want)


class Pictures(unittest.TestCase):
    def test_tag_round_trip_keeps_every_attribute(self):
        tag = '<img src="/TI-Toolbox/a.png" alt="A &quot;b&quot;" style="width: 100%;" loading="lazy">'
        self.assertEqual(optimize_images.build_img(optimize_images.parse_img(tag)), tag)

    def test_widths_never_exceed_the_original(self):
        self.assertEqual(optimize_images.plan(3000), [800, 1600, 3000])
        self.assertEqual(optimize_images.plan(1200), [800, 1200])
        self.assertEqual(optimize_images.plan(926, 84), [252, 926])  # an 84 px portrait: one copy at 3x
        self.assertEqual(optimize_images.plan(200, 84), [200])

    def test_a_large_picture_is_served_small_and_twice_gives_the_same_bytes(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            (site / "assets").mkdir()
            Image.effect_noise((2400, 1200), 60).convert("RGB").save(site / "assets" / "big.png")
            Image.new("RGB", (300, 200), "white").save(site / "assets" / "small.png")
            (site / "index.html").write_text(
                '<p><img src="/TI-Toolbox/assets/big.png" alt="big"><img src="/TI-Toolbox/assets/small.png" alt="small"></p>')
            self.assertEqual(optimize_images.optimize(site, log=lambda *_: None)[0], 0)
            html = (site / "index.html").read_text()
            files = {p.name: p.read_bytes() for p in (site / "assets").iterdir()}
            self.assertIn('src="/TI-Toolbox/assets/big-800.webp"', html)
            self.assertIn('srcset="/TI-Toolbox/assets/big-800.webp 800w, /TI-Toolbox/assets/big-1600.webp 1600w"', html)
            self.assertIn('width="2400" height="1200"', html)
            # A window over 1920 x 1080 draws the page up to 1.75 times (_base.scss): the 800 px column then asks for 1400 px.
            self.assertIn('sizes="(max-width: 800px) 100vw, (min-width: 1921px) and (min-height: 1081px) 1400px, 800px"', html)
            self.assertIn('data-full="/TI-Toolbox/assets/big-2400.webp"', html)
            self.assertIn('<img src="/TI-Toolbox/assets/small.png" alt="small" width="300" height="200">', html)
            with Image.open(site / "assets" / "big-800.webp") as small:
                self.assertEqual(small.size, (800, 400))
            self.assertIn("big.png", files)  # the original stays
            optimize_images.optimize(site, log=lambda *_: None)
            self.assertEqual((site / "index.html").read_text(), html)
            self.assertEqual({p.name: p.read_bytes() for p in (site / "assets").iterdir()}, files)

    def test_a_missing_picture_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            (site / "index.html").write_text('<img src="/TI-Toolbox/assets/gone.png" alt="x">')
            self.assertEqual(optimize_images.optimize(site, log=lambda *_: None)[0], 1)


class Assets(unittest.TestCase):
    def test_missing_files_and_addresses_without_the_base_path_fail(self):
        share = '<meta property="og:image" content="https://example.org/TI-Toolbox/assets/share.jpg" />'
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            (site / "assets").mkdir()
            (site / "assets" / "a.png").write_bytes(b"x")
            (site / "index.html").write_text('<img src="/TI-Toolbox/assets/a.png"><img src="/assets/a.png"><img src="/TI-Toolbox/b.png">' + share)
            self.assertEqual(len(check_assets.check(site)), 3)
            (site / "assets" / "share.jpg").write_bytes(b"x")
            (site / "index.html").write_text('<img src="/TI-Toolbox/assets/a.png">' + share)
            self.assertEqual(check_assets.check(site), [])


class Navigation(unittest.TestCase):
    PAGES = {"/wiki/a/": ("wiki/a.md", "wiki"), "/installation/": ("wiki/installation.md", "installation"),
             "/search/": ("wiki/search.md", "default"), "/releases/v1.0.0/": ("releases/v1.0.0.md", "releases"),
             "/learn/terms/": ("learn/terms.md", "learn"), "/learn/vectors/": ("learn/vectors.md", "page")}
    LEARN = {"/learn/terms/": ["learn"], "/learn/vectors/": ["learn"]}

    def test_placed_pages_pass(self):
        where = {"/wiki/a/": ["wiki"], "/installation/": ["installation"], **self.LEARN}
        self.assertEqual(check_nav.placement_faults(self.PAGES, where), [])

    def test_learn_pages_belong_in_the_learn_list_whatever_their_layout(self):
        placed = {"/wiki/a/": ["wiki"], "/installation/": ["installation"], **self.LEARN}
        self.assertEqual(len(check_nav.placement_faults(self.PAGES, dict(placed, **{"/learn/vectors/": ["wiki"]}))), 1)
        self.assertEqual(len(check_nav.placement_faults(self.PAGES, {k: v for k, v in placed.items() if k != "/learn/terms/"})), 1)
        with tempfile.TemporaryDirectory() as tmp:  # sources() reads learn/ as well
            (Path(tmp) / "learn").mkdir()
            (Path(tmp) / "learn" / "terms.md").write_text("---\nlayout: learn\npermalink: /learn/terms/\n---\n")
            self.assertEqual(check_nav.sources(Path(tmp)), {"/learn/terms/": ("learn/terms.md", "learn")})

    def test_unlisted_twice_listed_and_misplaced_pages_fail(self):
        self.assertEqual(len(check_nav.placement_faults(self.PAGES, {**self.LEARN, "/installation/": ["installation"]})), 1)
        self.assertEqual(len(check_nav.placement_faults(self.PAGES, {**self.LEARN, "/wiki/a/": ["wiki", "developers"], "/installation/": ["installation"]})), 1)
        self.assertEqual(len(check_nav.placement_faults(self.PAGES, {**self.LEARN, "/wiki/a/": ["installation"], "/installation/": ["installation"]})), 1)
        self.assertEqual(len(check_nav.placement_faults(self.PAGES, {**self.LEARN, "/wiki/a/": ["wiki"], "/installation/": ["installation"], "/search/": ["wiki"]})), 1)

    def test_a_listed_address_is_a_page_with_its_anchor(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            (site / "papers").mkdir()
            (site / "papers" / "index.html").write_text('<h2 id="cite">How to cite</h2>')
            got = {u: check_nav.built(site, u) for u in ("/papers/", "/papers/#cite", "/papers/#gone", "/gone/", "/gone/#cite")}
            self.assertEqual([u for u, ok in got.items() if ok], ["/papers/", "/papers/#cite"])

    def test_a_pager_into_the_other_audience_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            (site / "wiki" / "a").mkdir(parents=True)
            (site / "wiki" / "a" / "index.html").write_text(
                '<div class="wiki-content-inner"><a href="/TI-Toolbox/wiki/dev/">dev</a></div>'
                '<nav class="docs__pager"><a href="/TI-Toolbox/wiki/dev/">next</a></nav>')
            faults, cross = check_nav.audience_faults(site, {"/wiki/a/"}, {"/wiki/dev/"})
            self.assertEqual((len(faults), cross), (1, ["/wiki/a/ -> /wiki/dev/"]))


    def test_a_menu_names_a_list_that_holds_its_own_page(self):
        learn = {"title": "Learn", "items": [{"title": "Basics", "url": "/learn/"}, {"title": "Terms", "url": "/learn/terms/"}]}
        entry = {"title": "Learn TI", "url": "/learn/", "nav": "learn", "menu": True}
        self.assertEqual(check_nav.menu_faults({"header": [entry, {"title": "About", "url": "/about/"}], "learn": learn}), [])
        self.assertEqual(len(check_nav.menu_faults({"header": [entry]})), 1)  # no such list
        self.assertEqual(len(check_nav.menu_faults({"header": [entry], "learn": {"title": "Learn", "items": []}})), 1)
        self.assertEqual(len(check_nav.menu_faults({"header": [dict(entry, url="/elsewhere/")], "learn": learn})), 1)


class NoFlash(unittest.TestCase):
    ASIDE = '<aside class="docs__sidebar"><nav data-store="k"></nav></aside>'
    ARTICLE = '<article class="docs__article">'
    GROUPS = "var kept = JSON.parse(sessionStorage.getItem(s.querySelector('[data-store]').dataset.store)); s.querySelectorAll('.sidebar-nav__group');"
    SCROLL = "var y = sessionStorage.getItem(key); s.scrollTop = +y;"

    def page(self, script: str) -> str:
        return f"{self.ASIDE}<script>{script}</script>{self.ARTICLE}"

    def test_the_sites_own_docs_layout_passes(self):
        docs = (Path(__file__).parents[1] / "_includes" / "docs.html").read_text(encoding="utf-8")
        self.assertEqual(check_no_flash.sidebar_problems(docs), [])

    def test_groups_then_scroll_before_the_article_passes(self):
        self.assertEqual(check_no_flash.sidebar_problems(self.page(self.GROUPS + self.SCROLL)), [])

    def test_no_script_no_groups_or_groups_after_the_scroll_fail(self):
        for docs in (self.ASIDE + self.ARTICLE, self.page(self.SCROLL), self.page(self.SCROLL + self.GROUPS),
                     self.ASIDE + self.ARTICLE + f"<script>{self.GROUPS + self.SCROLL}</script>"):
            self.assertEqual(len(check_no_flash.sidebar_problems(docs)), 1, docs)


class Pipeline(unittest.TestCase):
    """What the diagram must light is worked out from its data, so the data's own rules come first."""

    def setUp(self):
        self.data = yaml.safe_load(check_pages.PIPELINE_DATA.read_text(encoding="utf-8"))

    def test_the_site_s_own_data_is_whole(self):
        self.assertEqual(check_pages.pipeline_data_faults(self.data), [])

    def test_an_unknown_form_a_missing_line_and_an_idle_line_are_found(self):
        step = next(s for s in self.data["steps"] if s["id"] == "simulate")
        step["in"]["head"].append("bones")
        self.assertEqual(len(check_pages.pipeline_data_faults(self.data)), 1)
        step["in"]["head"].pop()
        line = self.data["lines"].pop("flex>montage")
        self.assertEqual(len(check_pages.pipeline_data_faults(self.data)), 1)
        self.data["lines"] = {**self.data["lines"], "flex>montage": line, "flex>results": line}
        self.assertEqual(len(check_pages.pipeline_data_faults(self.data)), 1)

    def test_a_step_lights_what_it_needs_and_no_more(self):
        lit, marks, forms = check_pages.pipeline_expect(self.data, "simulate")
        self.assertEqual(lit, ["head>simulate", "montage>simulate", "simulate>field"])
        self.assertEqual(marks, {"head": "in", "montage": "in", "field": "out"})
        self.assertEqual(forms, ["field.surface", "field.volume", "head.caps", "head.mesh"])

    def test_data_marks_its_maker_and_users_and_a_route_lights_whole(self):
        lit, marks, forms = check_pages.pipeline_expect(self.data, "field")
        self.assertEqual(lit, ["field>look", "field>measure", "simulate>field"])
        self.assertEqual((marks, forms), ({"simulate": "out", "measure": "in", "look": "in"}, []))
        lit, marks, forms = check_pages.pipeline_expect(self.data, "scan.dwi")
        self.assertEqual(lit, ["head.tensors>simulate", "head.tracts>ex", "head.tracts>flex", "head.tracts>look", "head.tracts>measure", "prepare>head", "scan.dwi>prepare"])
        self.assertEqual((marks, forms), ({"prepare": "in"}, ["head.tensors", "head.tracts", "scan.dwi"]))


class Private(unittest.TestCase):
    def test_home_folders_accounts_and_addresses_are_found(self):
        name = check_private.word({"someone"})
        self.assertEqual(check_private.findings("x.html", b"see /Users/someone/data", name),
                         ["home folder /Users/someone", "account name someone"])
        self.assertEqual(check_private.findings("x.png", b"File\x00C:\\Users\\Aksel\\a.blend", None), ["home folder C:\\Users\\Aksel"])
        self.assertEqual(check_private.findings("x.jpg", b"by a.person@example.org", None), ["e-mail address a.person@example.org"])

    def test_placeholders_and_published_contacts_pass(self):
        self.assertEqual(check_private.findings("x.html", b"cd /Users/you/project; ~/x; ihaber@wisc.edu; git@github.com:o/r", None), [])
        self.assertEqual(check_private.findings("api/assets/x.js", b"martin.donath@squidfunk.com", None), [])
        self.assertEqual(len(check_private.findings("x.html", b"martin.donath@squidfunk.com", None)), 1)


if __name__ == "__main__":
    unittest.main()
