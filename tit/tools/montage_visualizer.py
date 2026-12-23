#!/usr/bin/env simnibs_python
"""Render PNG visualizations of electrode montage placements.

Overlays coloured rings and arc connections on a template EEG cap
image using ImageMagick ``convert``.  Called automatically by the
simulation pipeline to document the active montage.

Public API
----------
visualize_montage
    Render a PNG for a single montage or a combined multi-montage image.

See Also
--------
tit.tools.map_electrodes : Map optimised positions to net labels.
tit.sim : Simulation pipeline that invokes the visualiser.
"""

import os
import shutil
import subprocess
from tempfile import TemporaryDirectory

from tit.paths import eeg_net_stem, resolve_resource_path

# ---------------------------------------------------------------------------
# Resources
# ---------------------------------------------------------------------------

# TIT_RESOURCES_DIR env override -> /ti-toolbox/resources (container) -> checkout-relative
# resources/ -- see tit/paths.py:resolve_resources_dir (N0.6 spike, was hard-coded to the
# container-only "/ti-toolbox/resources/amv" path, which doesn't exist on a native host).
_RESOURCES_DIR = resolve_resource_path("amv")

# Net name (without ".csv"; callers pass either form) -> pixel template on GSN-256.png.
_COORD_FILES: dict[str, str] = {
    "GSN-HydroCel-185": "GSN-256.csv",
    "GSN-HydroCel-256": "GSN-256.csv",
    "EEG10-10_UI_Jurak_2007": "10-10.csv",
    "EEG10-10_Cutini_2011": "10-10.csv",
    "EEG10-20_Okamoto_2004": "10-10.csv",
    "EEG10-10_Neuroelectrics": "10-10.csv",
}

# Stored in place of a net by montages whose electrodes are XYZ coordinates.
_COORDINATE_NETS = {"freehand", "flex_mode"}
_SKIP_NETS = {
    "easycap_BC_TMS64_X21",
    "EEG10-20_extended_SPM12",
} | _COORDINATE_NETS

_COLORS = ["blue", "red", "green", "purple", "orange", "cyan", "chocolate", "violet"]
_RINGS = [f"pair{i}ring.png" for i in range(1, 9)]


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def get_expected_output_filename(montage_name: str, sim_mode: str = "U") -> str:
    """Return the expected montage visualization PNG filename."""
    if sim_mode == "U":
        return f"{montage_name}_highlighted_visualization.png"
    return "combined_montage_visualization.png"


def placed_by_coordinates(eeg_net: str | None) -> bool:
    """Return True when *eeg_net* names no net: ``None``, blank, or a coordinate sentinel."""
    return not eeg_net or not eeg_net.strip() or eeg_net in _COORDINATE_NETS


def is_skipped_net(eeg_net: str | None) -> bool:
    """Return True when montage visualization is intentionally skipped.

    A missing net (``None`` or ``""``) means electrodes placed by coordinates.
    """
    return placed_by_coordinates(eeg_net) or eeg_net_stem(eeg_net) in _SKIP_NETS


def is_supported_net(eeg_net: str | None) -> bool:
    """Return True when a coordinate map exists for *eeg_net* (with or without ``.csv``)."""
    return bool(eeg_net) and eeg_net.removesuffix(".csv") in _COORD_FILES


def _load_coordinates(eeg_net: str) -> dict[str, tuple[int, int]] | None:
    """Return {electrode_label: (x, y)} for the given EEG net."""
    fname = _COORD_FILES.get(eeg_net.removesuffix(".csv"))
    if fname is None:
        raise ValueError(f"Unsupported EEG net for montage visualization: {eeg_net}")

    coords: dict[str, tuple[int, int]] = {}
    with open(os.path.join(_RESOURCES_DIR, fname)) as f:
        for lineno, line in enumerate(f):
            parts = line.strip().split(",")
            if lineno == 0 and not parts[1].replace(".", "").replace("-", "").isdigit():
                continue  # skip header row
            coords[parts[0]] = (int(float(parts[1])), int(float(parts[2])))
    return coords


def _overlay_ring(image: str, x: int, y: int, color: str, ring: str) -> None:
    """Composite a coloured ring PNG onto *image* at *(x, y)*."""
    subprocess.run(
        [
            "convert",
            image,
            "(",
            ring,
            "-fill",
            color,
            "-colorize",
            "100,100,100",
            ")",
            "-geometry",
            f"+{x - 50}+{y - 50}",
            "-composite",
            image,
        ],
        check=True,
    )


def _draw_arc(
    image: str,
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    color: str,
    target: tuple[float, float],
) -> None:
    """Draw a Bezier arc between two electrode positions on *image*.

    The arc bulges toward *target* -- the centroid of the *other*
    channels' electrodes -- so each pair's connection curves toward the
    channels it interferes with rather than always toward the cap centre.
    When only one channel is present, *target* is the cap centre and the
    arc simply curves inward.
    """
    dx, dy = x2 - x1, y2 - y1
    dist = (dx**2 + dy**2) ** 0.5
    if dist == 0:
        return
    ux, uy = dx / dist, dy / dist
    sx, sy = x1 + ux * 15, y1 + uy * 15
    ex, ey = x2 - ux * 15, y2 - uy * 15
    # Unit normal to the line; flip it so it points toward *target*.
    nx, ny = -dy / dist, dx / dist
    mx, my = (sx + ex) / 2, (sy + ey) / 2
    if nx * (target[0] - mx) + ny * (target[1] - my) < 0:
        nx, ny = -nx, -ny
    cx = mx + nx * dist * 0.25
    cy = my + ny * dist * 0.25
    subprocess.run(
        [
            "convert",
            image,
            "-stroke",
            color,
            "-strokewidth",
            "3",
            "-fill",
            "none",
            "-draw",
            f"bezier {sx},{sy} {cx},{cy} {ex},{ey}",
            image,
        ],
        check=True,
    )


def _pair_label(idx: int) -> str:
    """The legend name of electrode pair *idx*: channel ``idx + 1`` (made of electrodes
    E<k>+ and E<k>-), the naming the app and the reports use -- never "A"/"B"."""
    return f"Channel {idx + 1}"


def _draw_legend(image: str, n_pairs: int) -> None:
    """Draw a channel colour key in the bottom-left corner of *image*.

    One row per electrode pair, ``Channel 1``, ``Channel 2``, ... in the
    montage's own order.  Positioned low-left so it clears the cap layout.
    """
    if n_pairs < 1:
        return
    row_h = 46
    swatch = 30
    pad = 18
    text_dx = swatch + 14
    panel_w = 270
    panel_h = pad * 2 + n_pairs * row_h
    x0 = 30
    # Anchor to the bottom edge (GSN-256 template is 1816x1536).
    y1 = 1536 - 30
    y0 = y1 - panel_h

    draw = [
        "-stroke",
        "none",
        "-fill",
        "rgba(255,255,255,0.82)",
        "-draw",
        f"roundrectangle {x0},{y0} {x0 + panel_w},{y1} 14,14",
    ]
    for i in range(n_pairs):
        color = _COLORS[i % len(_COLORS)]
        ry = y0 + pad + i * row_h
        sx = x0 + pad
        cy = ry + row_h // 2
        draw += [
            "-fill",
            color,
            "-draw",
            f"roundrectangle {sx},{cy - swatch // 2} "
            f"{sx + swatch},{cy + swatch // 2} 6,6",
            "-fill",
            "black",
            "-stroke",
            "none",
            "-font",
            "DejaVu-Sans",
            "-pointsize",
            "34",
            "-gravity",
            "NorthWest",
            "-annotate",
            f"+{sx + text_dx}+{ry + 6}",
            _pair_label(i),
        ]
    subprocess.run(["convert", image, *draw, image], check=True)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def visualize_montage(
    montage_name: str,
    electrode_pairs: list[list[str]],
    eeg_net: str,
    output_dir: str,
    sim_mode: str = "U",
    logger=None,
) -> None:
    """Render a PNG showing electrode positions and connection arcs.

    Parameters
    ----------
    montage_name : str
        Used as the output filename base (unipolar) or ``"combined"``
        (multipolar).
    electrode_pairs : list of list of str
        Electrode pairs, e.g.
        ``[["E030", "E020"], ["E095", "E070"]]``.
    eeg_net : str
        EEG cap name, e.g. ``"GSN-HydroCel-185.csv"``.
    output_dir : str
        Directory to write the output PNG(s) into.
    sim_mode : str, optional
        ``"U"`` produces one image per montage; ``"M"`` produces a
        single combined image.  Default ``"U"``.  Either way the image is
        drawn on the blank template, so a re-run never keeps an earlier
        run's rings.
    """
    if is_skipped_net(eeg_net):
        expected = get_expected_output_filename(montage_name, sim_mode)
        if logger is not None:
            logger.warning(
                "Montage visualization unavailable for EEG net '%s'; "
                "skipping render. Expected output would be %s in %s.",
                eeg_net,
                expected,
                output_dir,
            )
        return

    coords = _load_coordinates(eeg_net)

    if not electrode_pairs:
        raise ValueError("No electrode pairs provided for montage visualization")
    for pair in electrode_pairs:
        if len(pair) != 2 or any(label not in coords for label in pair):
            raise ValueError(
                f"Electrode pair {pair!r} is not in the {eeg_net} coordinate map"
            )

    # Cap centre: fallback arc target when a pair has no "other" channels.
    center = (
        sum(x for x, _ in coords.values()) / len(coords),
        sum(y for _, y in coords.values()) / len(coords),
    )

    # Consecutive channels beat together: (0,1) work together, (2,3) work
    # together, ... so each channel's arc bulges toward its *partner* channel --
    # channel 1 faces channel 2, channel 3 faces channel 4 -- rather than the
    # whole montage.
    def _partner_target(idx: int) -> tuple[float, float]:
        partner = idx + 1 if idx % 2 == 0 else idx - 1
        pts = (
            [coords[e] for e in electrode_pairs[partner] if e in coords]
            if 0 <= partner < len(electrode_pairs)
            else []
        )
        if not pts:
            return center
        return (
            sum(p[0] for p in pts) / len(pts),
            sum(p[1] for p in pts) / len(pts),
        )

    template = os.path.join(_RESOURCES_DIR, "GSN-256.png")
    os.makedirs(output_dir, exist_ok=True)

    final_image = os.path.join(
        output_dir, get_expected_output_filename(montage_name, sim_mode)
    )
    # Publish only a fully annotated image. A missing renderer or failed drawing command must
    # never leave a bare template at the successful-output path (or damage an existing image).
    with TemporaryDirectory(prefix=".montage-", dir=output_dir) as staging:
        out_image = os.path.join(staging, "montage.png")
        shutil.copy2(template, out_image)
        for i, pair in enumerate(electrode_pairs):
            e1, e2 = pair
            color = _COLORS[i % len(_COLORS)]
            ring = os.path.join(_RESOURCES_DIR, _RINGS[i % len(_RINGS)])
            _overlay_ring(out_image, *coords[e1], color, ring)
            _overlay_ring(out_image, *coords[e2], color, ring)
            _draw_arc(out_image, *coords[e1], *coords[e2], color, _partner_target(i))
        _draw_legend(out_image, len(electrode_pairs))
        os.replace(out_image, final_image)


def montage_webp(
    electrode_pairs: list[list[str]], eeg_net: str, width: int = 720
) -> bytes | None:
    """The image :func:`visualize_montage` draws, as WebP bytes for a report.

    ``None`` when the net has no cap template, a label is not on it, or ImageMagick is
    missing: a report then shows the electrodes as text only.
    """
    import io

    from PIL import Image

    if not is_supported_net(eeg_net):
        return None
    with TemporaryDirectory(prefix="tit-montage-") as tmp:
        try:
            visualize_montage("report", electrode_pairs, eeg_net, tmp)
        except (OSError, subprocess.CalledProcessError, ValueError):
            return None
        image = Image.open(os.path.join(tmp, get_expected_output_filename("report")))
        image = image.convert("RGB")
        image.thumbnail((width, width))
        out = io.BytesIO()
        image.save(out, "WEBP", quality=80, method=6)
    return out.getvalue()
