"""What a measured network leaves to look at: its TetraVox scene and its histogram.

Both are drawn from what the analysis itself computed, so neither can disagree with
``<name>.csv``, and neither fails a job: a failure is one log line.
"""

from __future__ import annotations

import json
import logging
import math
import os
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)

SCENE_SUFFIX = ".tetravox.json"
HISTOGRAM_SUFFIX = "_histogram.png"
#: The point fields a scene offers, bottom to top; the first is the one shown.
SCENE_FIELDS = ("ti_along", "ti_max")
#: Points TetraVox loads of one network; above it, it draws an even subset of streamlines.
MAX_POINTS = 8_000_000
#: Half the field of view of ``assemble_scene``'s 3D camera.
HALF_VIEW_DEG = 17.5
#: Fibers drawn this far to either side of a slice: a thinner slab shows only fragments.
SLAB_MM = 5.0


def scene_name(name: str) -> str:
    return f"{name}{SCENE_SUFFIX}"


def histogram_name(name: str) -> str:
    return f"{name}{HISTOGRAM_SUFFIX}"


def picture_name(name: str) -> str:
    """The scene photographed by the desktop app (``desktop/src/main/roiPlates.ts``)."""
    return f"{name}.png"


def _no_threshold() -> dict:
    return {
        "lo": None,
        "hi": None,
        "symmetric": False,
        "mode": "clamp",
        "softEdge": 0.0,
    }


def _tracts_layer(index: int, field: str, values, *, visible: bool) -> dict:
    from tit.figures.roi_plate import _base_layer

    # p99.9, never the maximum: that is one point.
    hi = float(np.percentile(values, 99.9)) or 1.0
    return _base_layer(
        index,
        "ds1",
        field,
        kind="tracts",
        visible=visible,
        # On for the hidden one too: the viewer draws a bar only for a visible layer,
        # so a colouring switched on there would otherwise have none.
        showColorbar=True,
        colorMode="vertex",
        field=field,
        solidColor=[1.0, 1.0, 1.0, 1.0],
        # Its low end is dark blue, not black: seen on the T1 and on a black panel.
        colormap="plasma",
        scale={"kind": "linear", "lo": 0.0, "hi": round(hi, 6)},
        threshold=_no_threshold(),
        lineWidthPx=1.5,
        slabMm=SLAB_MM,
    )


def _cortex_layer(index: int, dataset_id: str, name: str) -> dict:
    """One hemisphere, see-through and out of the way of a click: where the network lies."""
    from tit.figures.roi_plate import _base_layer

    return _base_layer(
        index,
        dataset_id,
        name,
        kind="surface",
        opacity=0.15,
        pickable=False,
        colorMode="solid",
        solidColor=[0.78, 0.78, 0.8, 1.0],
        colormap="gray",
        scale={"kind": "linear", "lo": 0.0, "hi": 1.0},
        threshold=_no_threshold(),
        flatShading=False,
        faceMode="both",
        edges=False,
        edgeColor=[0.0, 0.0, 0.0, 1.0],
        edgeWidthPx=1.0,
        clip={"planes": []},
        contoursIn2D=False,
        contourWidthPx=1.0,
        contourColor=[0.78, 0.78, 0.8, 1.0],
    )


def _densest_point(points: np.ndarray, cell_mm: float = 4.0) -> np.ndarray:
    """A point of the network where most of it runs, so every slice there shows fibers."""
    _, cell, counts = np.unique(
        np.floor(points / cell_mm).astype(np.int64),
        axis=0,
        return_inverse=True,
        return_counts=True,
    )
    return points[np.ravel(cell) == int(np.argmax(counts))].mean(axis=0)


def write_scene(out_dir: str, name: str, anatomy: str, points, fields: dict) -> None:
    """``<name>.tetravox.json``: ``<name>.trx`` over the subject's T1, coloured by ``ti_along``.

    *points* are the network's own (world RAS mm) and *fields* its per-point values; the
    scene points at the ``.trx`` and copies nothing. ``ti_max`` is a second, hidden layer. The
    head model's central surfaces, when it has them, are a see-through cortex around it.
    """
    from tit.figures import roi_plate

    if not roi_plate.enabled() or not len(points):
        return
    try:
        points = np.asarray(points, dtype=float)
        bundle = os.path.join(out_dir, f"{name}.trx")
        surfaces = [
            str(p)
            for p in (
                Path(anatomy).parent / "surfaces" / f"{side}.central.gii"
                for side in ("lh", "rh")
            )
            if p.is_file()
        ]
        lo, hi = _box(surfaces, points)
        centre = (lo + hi) / 2.0
        scene = roi_plate.assemble_scene(
            datasets=[
                roi_plate._dataset(0, anatomy, out_dir, "volume"),
                {
                    **roi_plate._dataset(1, bundle, out_dir, "tractogram"),
                    "tract": {"maxPoints": MAX_POINTS, "seed": 1, "samples": []},
                },
                *(
                    roi_plate._dataset(i, path, out_dir, "surface")
                    for i, path in enumerate(surfaces, start=2)
                ),
            ],
            layers=[
                roi_plate.anatomy_layer(anatomy),
                *(
                    _tracts_layer(i, field, fields[field], visible=i == 1)
                    for i, field in enumerate(SCENE_FIELDS, start=1)
                ),
                *(
                    _cortex_layer(i, f"ds{i}", os.path.basename(path))
                    for i, path in enumerate(surfaces, start=2)
                ),
            ],
            # Every pane is framed on the box; the slices cut where most fibers run (below).
            cursor=[round(float(v), 3) for v in centre],
            mm_per_px=1.2 * max(1.0, float((hi - lo).max())) / roi_plate.PANEL_PX,
            bounds=roi_plate._volume_bounds(anatomy),
            meta={"network": name, "unit": "V/m"},
            layout="1+3",
            transparency="peel",
        )
        scene["cursor"] = [float(v) for v in _densest_point(points)]
        radius = max(1.0, 0.5 * float(np.linalg.norm(hi - lo)))
        rotation = _broadside(points, centre)
        # 0.8: the corners of a brain's box are empty. A bundle alone may reach its own.
        framed = 0.8 * radius / math.sin(math.radians(HALF_VIEW_DEG))
        scene["view3d"]["camera"].update(
            distance=round(max(framed, _fitting(points, centre, rotation)), 3),
            rotation=rotation,
        )
        path = Path(out_dir, scene_name(name))
        path.write_text(json.dumps(scene, indent=1) + "\n", encoding="utf-8")
        roi_plate._announce(path, "json", f"Network scene: {name}")
    except Exception as exc:  # noqa: BLE001 - a scene never fails a job
        logger.warning("network scene could not be written: %s", exc)


def _box(surfaces: list[str], points: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The corners of what the scene draws. The T1's own box is mostly air."""
    import nibabel as nib

    drawn = [np.asarray(nib.load(p).darrays[0].data, dtype=float) for p in surfaces]
    drawn.append(points)
    return (
        np.min([x.min(axis=0) for x in drawn], axis=0),
        np.max([x.max(axis=0) for x in drawn], axis=0),
    )


def _broadside(points: np.ndarray, centre: np.ndarray) -> list[float]:
    """The 3D camera's rotation (x, y, z, w) that looks along the network's thinnest direction.

    A fixed side view stacks the two hemispheres' bundles. The eye is above the brain, or on the
    network's side of it when the view is level. The head is upright, or, within 20 degrees of
    straight above, its front is up: there "upright" would turn the head with a small tilt.
    """
    offset = points.mean(axis=0) - centre
    spread = points - points.mean(axis=0)
    eye = np.linalg.eigh(spread.T @ spread)[1][:, 0]
    if (eye[2] if abs(eye[2]) > 0.3 else eye @ offset) < 0:
        eye = -eye
    x, y, z = (min(1.0, max(-1.0, float(v))) for v in eye)
    if z > 0.94:
        # From above: tilted about x, then rolled about y, so left-right stays level.
        tilt, roll = -math.asin(y) / 2.0, math.atan2(x, z) / 2.0
        rotation = (
            math.cos(roll) * math.sin(tilt),
            math.sin(roll) * math.cos(tilt),
            -math.sin(roll) * math.sin(tilt),
            math.cos(roll) * math.cos(tilt),
        )
    else:
        # Tilted back from the view from above, then turned about the vertical.
        tilt, turn = math.acos(z) / 2.0, math.atan2(x, -y) / 2.0
        rotation = (
            math.cos(turn) * math.sin(tilt),
            math.sin(turn) * math.sin(tilt),
            math.sin(turn) * math.cos(tilt),
            math.cos(turn) * math.cos(tilt),
        )
    return [round(v, 6) for v in rotation]


def _fitting(points: np.ndarray, centre: np.ndarray, rotation: list[float]) -> float:
    """The camera distance from *centre* at which every point is in view, with a small margin."""
    x, y, z, w = rotation
    eye = np.array([2 * (x * z + y * w), 2 * (y * z - x * w), 1 - 2 * (x * x + y * y)])
    toward = (points - centre) @ eye
    aside = np.linalg.norm(points - centre - toward[:, None] * eye, axis=1)
    return float(np.max(toward + 1.05 * aside / math.tan(math.radians(HALF_VIEW_DEG))))


def write_histogram(out_dir: str, name: str, means: dict) -> None:
    """``<name>_histogram.png``: how the streamlines' mean ``TI_max`` and ``ti_along`` spread.

    *means* holds ``ti_max_mean`` and ``ti_along_mean``, one value per streamline. The lines
    are their medians, the numbers ``<name>.csv`` reports.
    """
    from tit.plotting._common import (
        FIGURE_RC,
        SaveFigOptions,
        ensure_headless_matplotlib_backend,
        savefig_close,
    )

    try:
        series = [
            ("TI_max", np.asarray(means["ti_max_mean"], dtype=float), "#aeb6c2"),
            ("ti_along", np.asarray(means["ti_along_mean"], dtype=float), "#3b5ba9"),
        ]
        if not series[0][1].size:
            return
        ensure_headless_matplotlib_backend()
        import matplotlib.pyplot as plt

        top = max(float(values.max()) for _, values, _ in series) or 1.0
        edges = np.linspace(0.0, top, 51)
        with plt.rc_context(FIGURE_RC):
            fig, ax = plt.subplots(figsize=(7.8, 4.0))
            for label, values, color in series:
                median = float(np.median(values))
                share = np.histogram(values, bins=edges)[0] / values.size
                ax.stairs(
                    share,
                    edges,
                    fill=True,
                    color=color,
                    alpha=0.7,
                    lw=0,
                    label=f"{label}, median {median:.3g} V/m",
                )
                ax.axvline(
                    median,
                    color="#5a6473" if label == "TI_max" else color,
                    linewidth=1.2,
                )
            ax.set_xlim(0, top)
            ax.set_ylim(bottom=0)
            ax.set_xlabel("Mean along each streamline (V/m)")
            ax.set_ylabel("Share of streamlines")
            ax.yaxis.set_major_formatter(
                plt.FuncFormatter(lambda share, _: f"{100 * share:g}%")
            )
            ax.yaxis.set_major_locator(plt.MaxNLocator(4))
            ax.legend(
                loc="upper center", bbox_to_anchor=(0.5, -0.16), ncols=2, fontsize=9.5
            )
            path = Path(out_dir, histogram_name(name))
            savefig_close(fig, str(path), fmt="png", opts=SaveFigOptions(dpi=150))
        from tit.figures.roi_plate import _announce

        _announce(path, "png", f"Network histogram: {name}")
    except Exception as exc:  # noqa: BLE001 - a figure never fails a job
        logger.warning("network histogram could not be written: %s", exc)


def write_all(
    out_dir: str, name: str, anatomy: str, points, fields: dict, means: dict
) -> None:
    """Both pictures of one network; an earlier run's are removed first."""
    for old in (scene_name(name), picture_name(name), histogram_name(name)):
        Path(out_dir, old).unlink(missing_ok=True)
    write_scene(out_dir, name, anatomy, points, fields)
    write_histogram(out_dir, name, means)
