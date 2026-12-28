# Documentation (Jekyll + MkDocs)

Two static-site generators, one GitHub Pages deployment.

## Open the docs locally

From the **repository root**:

```bash
bash docs/serve.sh
```

Wait for **Server running**, then open **http://127.0.0.1:4000/**.
Leave the terminal running. Saved documentation changes rebuild automatically; refresh the
browser to see them. Press **Ctrl+C** in that terminal to stop.

The script finds its own directory, selects Homebrew Ruby 3.3 when installed, and installs
missing bundled gems. It serves only on your machine. Analytics load only in a production build
(`JEKYLL_ENV=production`, which GitHub's Pages build sets).
You can also run `bash serve.sh` from inside `docs/`.

### First-time setup

On macOS, install Ruby once:

```bash
brew install ruby@3.3
bash docs/serve.sh
```

On Linux, install Ruby 3.3+ and Bundler (`gem install bundler`), then run the same script.

### If port 4000 is already in use

Keep the existing server running and use another port:

```bash
bash docs/serve.sh --port 4001
```

Then open **http://127.0.0.1:4001/**. The script never stops another server.
For usage, run `bash docs/serve.sh --help`.

## Architecture

| Component | Source | URL |
|-----------|--------|-----|
| **Jekyll** (project site) | `docs/wiki/` (user guides), `docs/releases/` (release notes), plus the site shell in `docs/` | `idossha.github.io/TI-Toolbox/` |
| **MkDocs** (API reference) | `docs/api_mkdocs/` | `idossha.github.io/TI-Toolbox/api/` |

## How deployment works

GitHub Actions (`.github/workflows/deploy-docs.yml`) builds and checks the site on every pull
request and every push to `main` that touches `docs/`, `tit/` or another file that links to the
docs; only `main` deploys it:

1. **Build MkDocs** API docs into `docs/api/`
2. **Build Jekyll** from `docs/` (which now includes the fresh API docs)
3. **Write the search index**, **serve the pictures small**, then run the checks below
4. **Check the live scenes** (`check_home.py`, `check_learn.py`, `check_montage.py`), side by side, when the change
   needs the full checks
5. **Deploy** the checked artifact to GitHub Pages via `actions/deploy-pages` (`main` only)

A change to the guide's text or pictures, the changelog, the developer pages or the toolbox code gets the quick checks,
steps 1 to 3. Everything else gets the full ones: the home page, the lessons, styles, scripts, layouts, shared data, and any file
`docs/tests/check_scope.py` does not list. A push to `main` is compared with the last commit published, so a change whose full
checks failed is never published by a small one after it. The full checks also run on `main` every night, without a
deploy, and on a manual run of the workflow.

The repository currently includes a generated `docs/api/` snapshot for local preview; deployment
regenerates it from the API sources and current `tit` code. Do not edit generated API HTML by hand. GitHub Pages source is set to **GitHub Actions** (not legacy branch-based).

## Checks

The workflow runs these commands, the last four only for the full checks; a person runs the same ones. They need Python
3.11; the self-tests, `optimize_images.py`, `check_nav.py`, `check_pages.py`, `check_home.py`,
`check_learn.py` and `check_montage.py` also need `pip install -r docs/tests/requirements.txt` and
`python -m playwright install chromium`. Build into a folder of your own (never `docs/_site`
while `serve.sh` is running there), from the repository root:

```bash
cd docs && bundle exec jekyll build --destination /tmp/site && cd ..
python -m unittest discover -s docs/tests -p 'test_*.py'   # the guards' own self-tests
python docs/tests/check_no_flash.py docs
python docs/tests/build_search_index.py /tmp/site --source docs
python docs/tests/check_search_index.py /tmp/site --source docs
python docs/tests/optimize_images.py /tmp/site    # WebP at 800/1600 px, width and height on every picture
python docs/tests/check_assets.py /tmp/site
python docs/tests/check_published_set.py /tmp/site
python docs/tests/check_links.py /tmp/site --repo .
python docs/tests/check_nav.py /tmp/site --source docs
python docs/tests/check_private.py /tmp/site
python docs/tests/check_pages.py /tmp/site       # every page in a browser; --only wiki/simulator/ for one
python docs/tests/check_home.py /tmp/site        # the home page's live scenes, by their numbers and pixels
python docs/tests/check_learn.py /tmp/site       # the same for the lessons of /learn/ and /learn/vectors/
python docs/tests/check_montage.py /tmp/site     # the Montage explorer; needs its data, --lost is the part that does not
python docs/tests/check_home.py /tmp/site --skip '^bays'   # a part by its checks' names; --only takes one too
```

Each script's docstring names the faults it prevents. Exit status 0 is clean, 1 a fault, 2 could
not check (no site, a missing package); 2 is never a pass.

- `optimize_images.py` changes only the built site: it writes WebP copies beside each large
  picture and rewrites the `<img>` tags. Commit pictures at full size; the originals stay
  published because other places link to them.
- `check_pages.py` serves the site the way GitHub Pages does (under `/TI-Toolbox/`, 404 page,
  gzip, byte ranges) and opens every page in headless Chromium, in both themes at 390, 768 and
  1440 px. It also checks the header, search (real questions, and the order and groups of the
  results), the pipeline diagram, theme switch, phone menus, keyboard, the page without
  JavaScript and with reduced motion, and prints the heaviest first views against the limits in
  `BYTE_LIMITS`. Every page is also opened at the computer screens of `SCREENS` (`check_screens`), from a
  1280 x 720 laptop to 3840 x 2160 (browser zoom is one of these: 1920 x 1080 at 150 % is 1280 x 720): no
  sideways scroll, the whole header, no line of text over 95 characters, no picture drawn past 1.25 times its
  pixels, and above 1920 x 1080 a page that grows with the window (`_sass/_base.scss` scales the root font
  size, up to 1.75 times, so every length of the layout is in rem). It sweeps the header's pages over windows from 1024 x 600 to 2560 x 1440 and on
  phones, and fails when a heading stands at the foot of the first screen without two lines of its
  section (`check_first_screen`): a docs page marks the heading after its first part
  `{: .next-screen}`, a page on the about layout ends that part with `<!-- first screen -->`.
  The header's Learn TI menu (`check_header_menu`) must list the `learn` pages of `_data/nav.yml`,
  open by pointer, keyboard and its chevron, close on Escape, on leaving and on a click elsewhere,
  stand above everything on `/`, `/learn/` and a guide page, and open without JavaScript on hover
  and focus. The header's tools (`check_header_tools`) must stand whole at 1021, 1024, 1100 and 1240 px:
  the search field's words never cut short ("Search" where "Search the docs" does not fit), the theme
  switch and GitHub at full size and inside the header. The docs pages' column lines (`check_lines`) are checked for colour, width and height
  at 1440, 1100 and 390 px, and the folding sidebar groups (`check_sidebar_memory`) for the page's
  own group open from the first frame, the reader's choices kept across a section's pages and
  not into another, and a fold of at most 150 ms, none with reduced motion. An article's folds
  (`check_folds`) must show where they start and end: a line at 3:1 or more from the summary to a foot under
  the last of the text, none when shut, one left edge for both, and a whole focus ring. No request leaves the machine: KaTeX, Mermaid, YouTube, Google Analytics and
  model-viewer never load during the check, so typeset maths, Mermaid diagrams, videos and the 3D
  model are not checked there.
- `check_home.py` reuses `check_pages.py`'s server and checks the home page's live scenes in
  software rendering against `docs/assets/demo/expected.json` (`tests/test_site_demo.py` ties
  that file to `tit.calc`). It turns the wheel through the bays of the home page and of the lessons
  (`assets/js/bays.js`, `_sass/_bays.scss`: every element with `data-bay`,
  whose value names its mark in the rail at the side), which the page must land
  on exactly. It also follows the story's film, which plays as the page sets off for a step, and compares
  each still with the frame the film rests on there: make the stills and the film together. The
  film must give way to the stills for the rest of the visit where the browser refuses to play it,
  its decoder stops a second time or its WebGL context is lost, and not where the tab was only
  hidden or a seek never ended; leaving the tab or narrowing the window mid-crossing must end on a
  step's still with no video playing. Where
  Playwright's WebKit is installed it measures the target row and the diagram's words in WebKit
  too, the engine of Safari. The workflow installs WebKit beside Chromium; on a machine without it
  those steps print "not run".
- `check_learn.py` does the same for the lessons of `/learn/` and the Field vectors page against
  `docs/assets/demo/learn-expected.json` (`tests/test_site_learn.py`).
- `check_montage.py` does it for the Montage explorer: first how the page opens in Chromium
  and in WebKit (27.2 or newer: an older one misses a fault it looks for) and what it says without its data and
  without JavaScript, then, with node from Playwright's own package, `check_montage.mjs`: the layout in both themes at eleven
  window sizes, the numbers against `tests/site_explorer/`, the picture, the keyboard, another head and a lost
  WebGL context. `--engine webkit` runs it in Safari's engine, `--sizes '[[1440, 900]]'` at fewer windows. Without the data the
  second part prints "NOT RUN" and the status is 2; the workflow fetches it.
- `check_nav.py` needs every page in a sidebar of `_data/nav.yml` (or on its short list of
  exceptions; a page under `learn/` in the `learn` list, whatever its layout), a header menu's
  list to hold the entry's own page, and keeps the guide and the developer pages from leading into
  each other.
- `check_no_flash.py` also requires the inline script after the sidebar to set the groups the
  reader left open or shut before it restores the sidebar's scroll.
- `check_private.py` refuses home folders, the account running it and e-mail addresses other
  than the published contact, in pages, scripts, notebooks and picture metadata.

## Site theme

The Jekyll site uses its own theme (`theme: minima` in `_config.yml` is a leftover; no minima
layout or style is used):

| Piece | Where |
|-------|-------|
| Colours, type and sizes, light and dark | `docs/_sass/_tokens.scss`, the only file that names a colour |
| Styles | `docs/assets/css/style.scss` imports `docs/_sass/`: base, chrome (header, footer), docs (sidebar, article, on this page), prose (figures), pages, pipeline, home, learn, lab |
| Header, footer and section sidebars | `docs/_data/nav.yml`: `header`, `footer`, then one list per section (`installation`, `wiki`, `developers`, `releases`, and `learn`, which is also the header's Learn TI menu: `menu: true` on the entry). A new page must be listed there (`check_nav.py`) |
| Guide or developer sidebar | a `wiki` page shows the `developers` sidebar when that list names it (`_includes/nav-key.html`) |
| Three-column docs layout | `docs/_includes/docs.html` (sidebar / article / on this page, thin lines between), with `sidebar.html` (each `group` of the list folds; the reader's choice is kept for the section in `sessionStorage`) and `pager.html` |
| Pictures with captions | `docs/_includes/figure.html` |
| Folds in an article | `<details markdown="1">` with a `<summary>`; `docs/_sass/_prose.scss` draws the chevron, the line and its foot, there and on the version groups of "On this page" |
| Fold labels in the guide | Two are shared by every page, in this order at the end of the section they belong to: **In a script** (the Python for what the section did) and **Files it writes** (names, folders, formats). A label may go on after a colon when a page has two of one kind. Any other fold names what it holds. The page must be complete for a reader who opens none, so nothing needed for a first run goes in one |
| Pipeline diagram, on the home page and in the guide | `docs/_data/pipeline.yml` (data, steps with what goes in and comes out, lines; `check_pages.py` reads it too), `docs/_includes/pipeline.html`, `docs/assets/js/pipeline.js`; the numbers of its table: `pipeline_results.csv`; on the home page each step's app picture and Python: `pipeline_run.yml`; its pictures, `docs/assets/imgs/home/pipeline/`: `dev/build_site_pictures.py`, and the films of the two searches `dev/build_site_films.py films` |
| Papers on the Publications page | `docs/_data/publications.yml`, newest first; the page itself is `docs/wiki/publications.md` |
| Head before the first paint (theme, no flash) | `docs/_includes/head.html` (`check_no_flash.py`) |
| Behaviour | `docs/assets/js/site.js` (menus, theme switch, search box), `toc.js` (on this page), `lightbox.js` (picture viewer), `downloads.js`, `search/` |
| Home page | `docs/index.md` (the order), one file per section in `docs/_includes/home/` and `docs/_sass/home/`, its live parts in `docs/assets/js/home/` |
| Colour scales beside the field pictures and films | `docs/_data/scales.json`, written by `dev/build_site_pictures.py` and `dev/build_site_films.py` with the range each picture was drawn with, never typed by hand; drawn by `docs/_includes/home/scale.html` beside or under its picture, never over what it shows (`check_home.py`) |
| The story's film, on the home page | `docs/assets/demo/story-film.mp4` and `story-film-back.mp4` (the shot forward and backward, each frame its colour above its alpha), `docs/_data/story.json` (their frame map and the Analyzer's numbers for step 5) and the five stills the film rests on, `docs/assets/imgs/home/story-*.webp`, all from `dev/build_site_films.py story`; played by `docs/assets/js/home/film.js` as the reader scrolls |
| The page that teaches temporal interference | `docs/learn.md`, `docs/_sass/_learn.scss`, one file per lesson in `docs/assets/js/learn/` (`play.js` moves each one once when it comes into view), a lesson's still and color scale in `docs/_includes/learn/`; its data and `learn-expected.json`: `dev/build_site_learn.py` |
| Terminology and Key references (`/learn/terms/`, `/learn/references/`) | `docs/learn/terms.md`, `docs/learn/references.md` on the `learn` docs layout (each group of terms or references a heading in "On this page"); `docs/_data/concepts.yml`, whose `refs` are keys of `docs/_data/references.yml`; `docs/_includes/learn-concepts.html`, `learn-references.html`. Every other page lists its references with `{% include ref-list.html keys="grossman2017,huang2017" %}`, by key |
| Field vectors (`/learn/vectors/`) and the direction lesson's picture | `docs/learn/vectors.md`, `docs/assets/js/learn/lab.js` (the picture, its drag and time), `vectors.js` (the page's controls and examples), `docs/_sass/_lab.scss`; its examples' numbers in `learn-expected.json` from `dev/build_site_learn.py`, the equations held to `tit.calc` by `tests/test_site_learn.py` |
| Montage explorer (`/learn/montage/`) | `docs/learn/montage.md`, `docs/_sass/_explorer.scss`, `docs/assets/js/explorer/`: `explorer.js` (the page), `field.js` (the field, the regions), `cloud.js` and `cloud-worker.js` (every montage's score), `plot.js`, `capmap.js`, `viewer.js` (the only contact with TetraVox), `usb.js` (a montage from a USB device, see "A montage from a USB device" below) and `slots.js` (a pick's rules, generated from `desktop/src/renderer/pages/_shared/scene/model.ts`; `desktop/tests/unit/docs-montage-slots.test.ts` holds the two together); its data: `dev/build_site_explorer.py`, `tests/test_site_explorer.py` |
| TetraVox in the browser, for the Montage explorer only | `docs/assets/vendor/tetravox/`: a pinned bundle, its version, commit and build in `README.txt`; replaced whole, never edited |
| Tissue conductivity figures, on the Learn and Tissue conductivity pages | `docs/_includes/tissue/`, drawn by `dev/build_tissue_figures.py` from `docs/_data/tissue_conductivity.json`; `docs/_sass/_tissue.scss` |
| Still pictures of the live scenes, for a page without JavaScript | `docs/assets/imgs/home/{opening,search-cloud,search-slice,search-input}.webp` and `docs/assets/imgs/learn/`, taken from the served pages by `dev/build_site_stills.py`; a lesson's still has one picture for each theme |

### The Montage explorer's data

About 40 MB for each head, in a repository of its own, [ti-toolbox-heads](https://github.com/idossha/ti-toolbox-heads),
because git keeps a file for ever; the page and its code are here. The published page reads the heads from
`https://idossha.github.io/ti-toolbox-heads/v1/`, the same origin as this site. `docs/learn/montage.md` sets `data-base` when
the site is built: a checkout that has the heads in `docs/assets/explorer/` gets a page that reads those, any other one
the published ones, which GitHub Pages serves to a local preview too. To work on the heads, or offline, build them there
(`dev/build_site_explorer.py`) or copy them, and build the site again:

```bash
git clone git@github.com:idossha/ti-toolbox-heads.git ../ti-toolbox-heads
cp -R ../ti-toolbox-heads/v1/. docs/assets/explorer/
```

Git ignores that folder. `tests/test_site_explorer.py` and the second part of
`check_montage.py` need them there, and compare them with `tests/site_explorer/<head>.json`, which the build script writes
with the heads. The workflow's job "Check Montage Explorer" fetches the heads at a
pinned commit, puts them in the built site it checks and publishes none of them; the deploy waits for it. When a head
changes, commit it to ti-toolbox-heads, wait for its Pages, then raise the commit in `deploy-docs.yml`. A format that an
older page could not read goes into a new folder beside `v1/`.

Content pages keep `layout: wiki|installation|releases|learn` in their front matter; those layouts are one-liners that include `docs.html` with the matching nav key.

The API reference (MkDocs Material) takes the same colours and type from
`docs/api_mkdocs/docs/stylesheets/site.css`; its logo and its last tab lead back to the site.

### A montage from a USB device

The Montage explorer can follow a device, such as a phantom with the same cap: the device says which electrodes are on and
at what current, and the page shows the field. `/learn/montage/?usb` shows the **USB** button, in a browser with WebUSB
(Chrome, Edge; not Safari or Firefox); without `?usb` the page looks as it always did.

```text
device --USB, IN endpoint--> usb.js: connect() --a line--> explorer.js: receive() --> pairs, mA --> change()
                                                                |                                     |
                                                  usb.js: parseMontage()          cap, sliders, field.js, viewer.js
```

- **One way in.** `receive()` sets `pairs` and `mA`, the state that the cap and the sliders set, and calls the same
  `change()`. `field.js` and `viewer.js` do not know where a montage came from.
- **The interface.** Vendor-specific (class `0xFF`), with an IN endpoint, bulk or interrupt. The device sends as soon as the interface is
  claimed; the page sends it nothing, so it cannot start, stop or set a current.
- **The message.** UTF-8 JSON, one object a line, ended by a line feed, sent when the montage or a current changes:
  `{"pairs":[{"plus":"F7","minus":"CP5","mA":1},{"plus":"AF7","minus":"P3","mA":1.5}]}`. It may span packets.
- **What is refused.** Anything but two pairs, four different electrodes of the cap (names as the cap writes them) and 0 to
  20 mA a pair. The page says why and keeps the montage it has. The sliders end at 2 mA until a device is connected, then at 20.
- **Changes by hand** stay possible, and last until the next message. While another head loads, the last message waits for it.
- **What the picture is.** The field in the chosen head model for the reported currents, not a measurement and not a model
  of the phantom.

`check_montage.mjs` holds this with a simulated device. No hardware has been connected yet.

## API reference preview (optional)

The main preview includes the existing API pages. To work on the API generator itself,
install `docs/api_mkdocs/requirements.txt` in a Python environment, then run from the repository root:

```bash
python -m mkdocs serve -f docs/api_mkdocs/mkdocs.yml
```

Open the address MkDocs prints (normally http://127.0.0.1:8000/).
