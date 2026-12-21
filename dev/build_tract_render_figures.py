# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow"]
# ///
"""Cut the tractography pages' 3D pictures out of one network render of the 3D visual exporter::

    uv run dev/build_tract_render_figures.py RENDER_DIR [docs/assets/imgs/tract-renders]

``RENDER_DIR`` holds a Networks run's ``direction.png`` and ``ti_max.png`` (both colourings of one run)
and its ``network.json``, whose ``panel_order`` says where each view is: two to a row, lateral,
superior, anterior, posterior. Writes the panels of ``CUTS`` as ``<colouring>-<view>.webp``, one panel
each. The lateral panel is never cut: it shows the face's profile. Pixels are not altered.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
#: The panels the pages show, as (colouring, view).
CUTS = (("direction", "superior"), ("direction", "anterior"), ("direction", "posterior"), ("ti_max", "anterior"), ("ti_max", "posterior"))


def main(folder: str, out: str = str(ROOT / "docs/assets/imgs/tract-renders")) -> None:
    src, dest = Path(folder), Path(out)
    meta = json.loads((src / "network.json").read_text())["metrics"]["images"]["ti_max.png"]
    assert meta["panel_order"] == "two to a row, left to right, top to bottom", meta["panel_order"]
    panels = meta["panels"]
    dest.mkdir(parents=True, exist_ok=True)
    for colour, view in CUTS:
        image = Image.open(src / f"{colour}.png").convert("RGB")
        w, h, i = image.width // 2, image.height // 2, panels.index(view)
        path = dest / f"{colour}-{view}.webp"
        image.crop(((i % 2) * w, (i // 2) * h, (i % 2 + 1) * w, (i // 2 + 1) * h)).save(path, "WEBP", quality=86, method=6)
        print(f"  -> {path.name} {w}x{h} {path.stat().st_size // 1024} KB")


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    main(*sys.argv[1:])
