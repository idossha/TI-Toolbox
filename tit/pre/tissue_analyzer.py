#!/usr/bin/env python
"""
Tissue analysis for TI-Toolbox: volume and thickness of bone, CSF and skin.

One pass over charm's label volume (``m2m_<id>/segmentation/labeling.nii.gz``) writes
four files to ``PathManager.tissue_analysis_output(sid)``:

``tissue_analysis.json``
    The record: input, voxel size, method and, per tissue, its labels, voxel counts,
    volume (cm^3), thickness statistics and histogram (mm). Written last, so a folder
    without it holds an unfinished run.
``tissue_analysis.csv``
    The record's numbers as a table, one row per tissue with the subject id in every row,
    so the tables of many subjects concatenate.
``tissue_thickness.png``
    One row per tissue: axial, coronal and sagittal slices of the thickness over the T1,
    drawn to scale through :mod:`tit.plotting.slices`, and the thickness histogram.
``tissue_thickness.nii.gz``
    The thickness (mm) on the label volume's grid: every analysed tissue voxel carries
    the thickness of its nearest medial-surface voxel; 0 elsewhere.

Older releases wrote one ``<tissue>_analysis/`` folder per tissue; a run leaves them in
place.

Public API
----------
run_tissue_analysis
    Analyse a subject's tissues and write the four files.

See Also
--------
tit.pre.structural.run_pipeline : Full preprocessing pipeline.
tit.pre.charm : CHARM head-mesh generation (produces the label volume read here).
"""

import csv
import gzip
import json
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import nibabel as nib
import numpy as np
from scipy import ndimage

from tit import constants as const
from tit.telemetry import track_operation
from tit.constants import (
    FILE_TISSUE_FIGURE,
    FILE_TISSUE_MAP,
    FILE_TISSUE_RECORD,
    FILE_TISSUE_TABLE,
)
from tit.paths import get_path_manager
from .utils import PreprocessError

#: Label IDs per tissue, and the padding (voxels) that grows the brain's box for it.
TISSUE_CONFIGS = {
    "bone": {"name": "Bone", "labels": (515, 516), "padding": 30},
    "csf": {
        "name": "CSF",
        "labels": (4, 5, 14, 15, 43, 44, 72, 24, 520),
        "padding": 40,
    },
    "skin": {"name": "Skin", "labels": (511,), "padding": 35},
}
#: Cerebral cortex (left, right) and brainstem: the box every tissue is counted in.
BRAIN_LABELS = (3, 42, 16)
DEFAULT_TISSUES = ("bone", "csf", "skin")
#: Bumped when a reader of tissue_analysis.json would misread the new shape.
FORMAT_VERSION = 1

#: Histogram bin width (mm): finer than the gaps between the thickness values a 1 mm grid
#: can measure (2*sqrt(k) mm) below 20 mm, so each of them keeps a bar of its own.
HISTOGRAM_BIN_MM = 0.1
#: Wider bins once the drawn range would need more than this many.
MAX_HISTOGRAM_BINS = 200
#: The histogram's range ends at this percentile; the rest is counted as ``beyond``.
HISTOGRAM_TOP_PERCENTILE = 99.5
#: Black pixels between the views of a figure row (``tit.plotting.slices.mosaic``'s default).
MOSAIC_GAP = 4
FIGURE_DPI = 180

METHOD = {
    "thickness": (
        "Twice the distance from a voxel to the nearest voxel outside the tissue, on the "
        "tissue's medial surface (voxels no 26-neighbour exceeds); the statistics and the "
        "histogram pool those medial voxels."
    ),
    "reference": "Hildebrand T, Rüegsegger P (1997) J Microsc 185:67-75",
    "region": (
        "Tissue inside the bounding box of the brain (labels 3, 42, 16) grown by the "
        "tissue's padding, from the inferior limit (the brain's centre slice minus the "
        "padding) upwards; volumes and thickness count only this tissue."
    ),
    "brain_labels": list(BRAIN_LABELS),
    "map": (
        "tissue_thickness.nii.gz: each analysed tissue voxel carries the thickness of its "
        "nearest medial voxel (display); 0 elsewhere."
    ),
}
UNITS = {
    "voxel_size_mm": "mm",
    "volume_cm3": "cm^3",
    "thickness_mm": "mm",
    "inferior_limit_z_mm": "mm (scanner z of the lowest analysed slice)",
    "histogram.edges_mm": "mm",
    "histogram.counts": "medial voxels",
    "histogram.beyond": "medial voxels above the last edge",
}
#: tissue_analysis.csv's columns, in order (the thickness ones from ``thickness_mm``).
TABLE_STATS = ("mean", "sd", "median", "q1", "q3", "min", "max", "p5", "p95")
TABLE_COLUMNS = (
    "subject_id",
    "tissue",
    "labels",
    "voxels_total",
    "voxels_kept",
    "volume_cm3",
    *(f"thickness_{stat}_mm" for stat in TABLE_STATS),
    "voxel_size_mm",
    "toolbox_version",
)


def _centre_slices(mask: np.ndarray) -> list[int]:
    """Voxel index of *mask*'s centre of mass along each axis, where the views cut."""
    return [int(round(float(np.mean(c)))) for c in np.nonzero(mask)]


def _histogram(values: np.ndarray) -> dict:
    """Equal bins of ``HISTOGRAM_BIN_MM`` from half a bin below the thinnest value to the
    ``HISTOGRAM_TOP_PERCENTILE``; values above the last edge are counted as ``beyond``.

    A bar per distinct value a 1 mm grid can measure, so the quantised shape is not
    flattened, and the axis is not stretched to a few far outliers.
    """
    lo = float(values.min()) - HISTOGRAM_BIN_MM / 2
    span = float(np.percentile(values, HISTOGRAM_TOP_PERCENTILE)) - lo
    width = max(HISTOGRAM_BIN_MM, span / MAX_HISTOGRAM_BINS)
    edges = lo + width * np.arange(max(1, int(np.ceil(span / width))) + 1)
    return {
        "edges_mm": edges.tolist(),
        "counts": np.histogram(values, bins=edges)[0].tolist(),
        "beyond": int(np.count_nonzero(values > edges[-1])),
    }


def _analysis_box(brain: np.ndarray, padding: int) -> tuple[tuple, int | None]:
    """Where a tissue is counted: the brain's bounding box grown by *padding* voxels,
    from the inferior limit up (RAS voxel axes, axis 2 inferior to superior).

    Returns the box as slices and the first slice kept along axis 2 -- the brain's
    centre slice minus *padding*, clamped at 0 (a negative start would slice from the
    top). With no brain voxels everything counts and there is no limit.
    """
    coords = np.nonzero(brain)
    if coords[0].size == 0:
        return (slice(None),) * 3, None
    lo = [max(0, int(c.min()) - padding) for c in coords]
    hi = [min(s, int(c.max()) + padding) for c, s in zip(coords, brain.shape)]
    limit = max(0, (int(coords[2].min()) + int(coords[2].max())) // 2 - padding)
    return (
        slice(lo[0], hi[0]),
        slice(lo[1], hi[1]),
        slice(max(lo[2], limit), hi[2]),
    ), limit


def _medial_thickness(
    mask: np.ndarray, kept: np.ndarray, zooms: tuple[float, float, float]
) -> tuple[np.ndarray, np.ndarray]:
    """The tissue's thickness on its medial surface inside *kept*.

    The distance transform of *mask* gives each tissue voxel its distance ``d`` to the
    nearest non-tissue voxel. On the medial surface (voxels no 26-neighbour exceeds)
    ``d`` is the radius of the largest ball inscribed in the tissue there, so ``2d`` is
    the local thickness (the maximal-sphere definition of Hildebrand & Rüegsegger, 1997,
    J Microsc 185:67-75): a shell ``T`` mm thick reads ``T`` within one voxel.
    Distances are measured in the whole tissue, so the box only selects where they are
    reported.

    The transform runs on the tissue's bounding box grown by one voxel: everything
    outside is non-tissue, so that layer holds a nearest non-tissue voxel at least as
    close as any beyond it, and the distances are those of the whole grid at a third to
    a half of the cost.

    Returns:
        ``(medial, values)``: the medial voxels inside *kept*, and ``2d`` on them in
        C order (empty when there are none).
    """
    medial = np.zeros(mask.shape, dtype=bool)
    if not kept.any():
        return medial, np.empty(0)
    box = tuple(
        slice(max(int(i.min()) - 1, 0), int(i.max()) + 2) for i in np.nonzero(mask)
    )
    distance = ndimage.distance_transform_edt(mask[box], sampling=zooms)
    medial[box] = kept[box] & (distance >= ndimage.maximum_filter(distance, size=3))
    return medial, 2 * distance[medial[box]]


def _fill_from_medial(
    kept: np.ndarray,
    medial: np.ndarray,
    values: np.ndarray,
    zooms: tuple[float, float, float],
) -> np.ndarray:
    """Every *kept* voxel given the thickness of its nearest *medial* voxel (float32, 0
    elsewhere): the map the figure slices and the NIfTI holds. Display only; the
    statistics stay on the medial voxels."""
    out = np.zeros(kept.shape, dtype=np.float32)
    if not medial.any():
        return out
    box = tuple(slice(int(i.min()), int(i.max()) + 1) for i in np.nonzero(kept))
    seeds = np.zeros(out[box].shape, dtype=np.float32)
    # medial lies inside kept, so inside its box, in the same C order as values
    seeds[medial[box]] = values
    nearest = ndimage.distance_transform_edt(
        ~medial[box], sampling=zooms, return_distances=False, return_indices=True
    )
    out[box] = np.where(kept[box], seeds[tuple(nearest)], 0)
    return out


def _thickness_stats(values: np.ndarray) -> dict:
    p5, q1, median, q3, p95 = np.percentile(values, [5, 25, 50, 75, 95])
    return {
        "n": int(values.size),
        "mean": float(np.mean(values)),
        "sd": float(np.std(values)),
        "median": float(median),
        "q1": float(q1),
        "q3": float(q3),
        "min": float(np.min(values)),
        "max": float(np.max(values)),
        "p5": float(p5),
        "p95": float(p95),
    }


def _label_names(lut: Path) -> dict[int, str]:
    """``labeling_LUT.txt`` (``<id> <name> R G B A`` per line) as ``{id: name}``; empty if absent."""
    names: dict[int, str] = {}
    try:
        lines = lut.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return names
    for line in lines:
        parts = line.split()
        if len(parts) >= 2 and not line.lstrip().startswith("#"):
            try:
                names[int(parts[0])] = parts[1].rstrip(":")
            except ValueError:
                continue
    return names


def _grey_anatomy(t1_path: Path, labels: np.ndarray, affine: np.ndarray) -> np.ndarray:
    """The T1 on the label grid as greys 0-0.7 for the figure; the head's silhouette if
    the T1 is missing or on another grid."""
    head = labels > 0
    if t1_path.is_file():
        t1 = nib.as_closest_canonical(nib.load(str(t1_path)))
        if t1.shape[:3] == labels.shape and np.allclose(t1.affine, affine, atol=1e-3):
            data = np.asarray(t1.dataobj, dtype=np.float32).reshape(labels.shape)
            lo, hi = np.percentile(data[head][::7], [1, 99])
            return np.clip((data - lo) / max(hi - lo, 1e-6), 0, 1) * 0.7
    return head * np.float32(0.3)


def _write_nifti_gz(data: np.ndarray, affine: np.ndarray, like, path: Path) -> None:
    """*data* (RAS) as a ``.nii.gz`` on the grid of *like*, gzipped with the standard
    library (nibabel's gzip writer fails on the container's bind mounts)."""
    img = nib.Nifti1Image(data, affine)
    img = img.as_reoriented(
        nib.orientations.ornt_transform(
            nib.orientations.io_orientation(affine),
            nib.orientations.io_orientation(like.affine),
        )
    )
    img.header.set_xyzt_units("mm")
    img.header["descrip"] = b"TI-Toolbox tissue thickness (mm)"
    with gzip.open(path, "wb", compresslevel=6) as f:
        f.write(img.to_bytes())


def _draw_histogram(ax, histogram: dict, t: dict, cmap, norm) -> None:
    """The thickness histogram exactly as the record stores it, in % of all medial voxels.

    When the tallest bar is over 2.5 times the next (the grid's thinnest value often holds
    most voxels), the axis is fitted to the others and that bar is cut and labelled with its
    value, so the rest of the distribution keeps a readable height.
    """
    edges = np.asarray(histogram["edges_mm"])
    width = edges[1] - edges[0]
    pct = 100 * np.asarray(histogram["counts"], float) / t["n"]
    centres = edges[:-1] + width / 2
    ax.bar(centres, pct, width=width * 0.85, color=cmap(norm(centres)), zorder=2)
    ranked = np.sort(pct)[::-1]
    second = ranked[1] if ranked.size > 1 else 0.0
    if second > 0 and ranked[0] > 2.5 * second:
        top = 1.3 * second
        ax.text(
            centres[int(np.argmax(pct))],
            top,
            f"{ranked[0]:.0f} %",
            fontsize=6.5,
            ha="center",
            va="bottom",
            clip_on=False,
        )
    else:
        top = 1.12 * ranked[0]
    ax.set_ylim(0, top)
    # The IQR as a bar along the top, never narrower than one bin (q1 == q3 is common).
    half = max((t["q3"] - t["q1"]) / 2, width / 2)
    mid = (t["q1"] + t["q3"]) / 2
    ax.axvspan(mid - half, mid + half, ymin=0.95, color="#bdbdbd", lw=0, zorder=4)
    ax.axvline(t["median"], color="#222222", lw=1, zorder=3)
    ax.set_xlim(edges[0] - width / 2, edges[-1])
    if histogram["beyond"]:
        ax.text(
            0.99,
            0.9,
            f"max {t['max']:.1f} mm\n{100 * histogram['beyond'] / t['n']:.1f} % beyond",
            transform=ax.transAxes,
            ha="right",
            va="top",
            fontsize=6,
            color="#555555",
        )
    ax.tick_params(labelsize=6.5, length=2)


def _draw_figure(path: Path, rows: list[dict], grey: np.ndarray, affine: np.ndarray):
    """One row per tissue: three to-scale slices of its thickness over *grey*, its colour
    bar, then its histogram. ``rows`` items carry ``result`` (the record entry plus
    ``inferior_limit_slice``), ``mask``, ``kept`` and ``thickness`` (the filled map)."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.cm import ScalarMappable
    from matplotlib.colors import ListedColormap, Normalize

    from tit.plotting import slices as sl

    # viridis from a fifth up: the thinnest (and commonest) values stay visible on dark
    # anatomy and on the air beside the skin.
    cmap = ListedColormap(matplotlib.colormaps["viridis"](np.linspace(0.2, 1, 256)))
    union = np.zeros(grey.shape, dtype=bool)
    for row in rows:
        union |= row["kept"]
    cut = _centre_slices(union)
    world = affine[:3, :3] @ np.asarray(cut, float) + affine[:3, 3]
    views = (("Axial", 2, "z"), ("Coronal", 1, "y"), ("Sagittal", 0, "x"))

    def tiles(row, norm):
        out = []
        for _, axis, _ in views:
            g, mask, kept, thick = (
                np.take(v, cut[axis], axis=axis)
                for v in (grey, row["mask"], row["kept"], row["thickness"])
            )
            rgb = np.repeat(g[..., None], 3, axis=-1)
            outside = mask & ~kept  # tissue outside the analysed region: light grey
            rgb[outside] = 0.3 * rgb[outside] + 0.62
            rgb[kept] = cmap(norm(thick[kept]))[:, :3]
            out.append(sl.oriented(np.expand_dims(rgb, axis), affine, axis, 0))
        return out

    # Inches: the slice strip, its colour bar and the histogram side by side.
    width, left, image_w = 11.0, 0.25, 6.7
    cbar_x, hist_x = left + image_w + 0.1, left + image_w + 1.05
    strip = sl.mosaic([sl.oriented(grey, affine, a, cut[a]) for _, a, _ in views], 3)[0]
    image_h = image_w * strip.shape[0] / strip.shape[1]
    row_h, foot = image_h + 0.45, 0.65
    height = row_h * len(rows) + foot + 0.1
    fig = plt.figure(figsize=(width, height), dpi=FIGURE_DPI, facecolor="white")

    def box(x, y, w, h):
        """An axes rectangle in figure fractions from inches."""
        return [x / width, y / height, w / width, h / height]

    # The coronal tile's height in strip pixels, for the inferior limit's line.
    n_z = grey.shape[2]
    tile_h = sl.oriented(grey[:, :1, :], affine, 1, 0).shape[0]

    for r, row in enumerate(rows):
        res, t = row["result"], row["result"]["thickness_mm"]
        norm = Normalize(t["min"], max(t["p95"], t["min"] + 1e-3))
        image, (cell_h, cell_w) = sl.mosaic(tiles(row, norm), 3)
        y0 = height - 0.1 - (r + 1) * row_h
        title_y = (y0 + image_h + 0.2) / height
        fig.text(
            left / width,
            title_y,
            res["name"],
            fontsize=11,
            fontweight="bold",
            va="center",
        )
        fig.text(
            (left + 0.72) / width,
            title_y,
            f"{res['volume_cm3']:.1f} cm³   ·   thickness median {t['median']:.2f} mm "
            f"(IQR {t['q1']:.2f}–{t['q3']:.2f})   ·   mean {t['mean']:.2f} ± {t['sd']:.2f} mm",
            fontsize=8.5,
            color="#444444",
            va="center",
        )

        ax = fig.add_axes(box(left, y0, image_w, image_h))
        ax.imshow(image, interpolation="bilinear")
        ax.set_axis_off()
        for col, (name, axis, letter) in enumerate(views):
            ax.text(
                col * (cell_w + MOSAIC_GAP) + 10,
                12,
                f"{name}   {letter} = {int(round(world[axis]))} mm",
                color="#cfcfcf",
                fontsize=6.5,
                va="top",
            )
        limit = res["inferior_limit_slice"]
        if limit is not None:
            # Coronal and sagittal tiles share a height and a row: one dashed line across both.
            y = (cell_h - tile_h) // 2 + (n_z - limit) * tile_h / n_z - 0.5
            ax.plot(
                [cell_w + MOSAIC_GAP + 4, image.shape[1] - 4],
                [y, y],
                color="white",
                lw=0.8,
                ls=(0, (4, 3)),
            )
            ax.text(
                image.shape[1] - 8,
                y - 3,
                "inferior limit",
                color="white",
                fontsize=6,
                ha="right",
                va="bottom",
            )

        cax = fig.add_axes(box(cbar_x, y0, 0.09, image_h))
        cbar = fig.colorbar(ScalarMappable(norm, cmap), cax=cax, extend="max")
        cbar.ax.tick_params(labelsize=6.5, length=2)
        cbar.ax.set_title("mm", fontsize=6.5, pad=3)

        hax = fig.add_axes(box(hist_x, y0 + 0.3, width - hist_x - 0.2, image_h - 0.45))
        _draw_histogram(hax, res["histogram"], t, cmap, norm)
        hax.set_ylabel("medial voxels (%)", fontsize=7)
        hax.set_xlabel("thickness (mm)", fontsize=7, labelpad=2)
        for side in ("top", "right"):
            hax.spines[side].set_visible(False)

    edges = [r["result"]["histogram"]["edges_mm"] for r in rows]
    widths = {round(e[1] - e[0], 6) for e in edges}
    bins = f"{widths.pop():g} mm bins" if len(widths) == 1 else "equal bins"
    fig.text(
        left / width,
        0.12 / height,
        "Neurological orientation (subject left on image left); one cut through the centre "
        "of all analysed tissue. Colour: thickness (twice the distance to the nearest voxel "
        "outside the tissue,\nread on its medial surface; every voxel shows its nearest "
        "medial voxel). Light: tissue outside the analysed region; dashed: its inferior "
        f"limit.\nHistograms: % of medial voxels in {bins} up to the 99.5th percentile, "
        "coloured as the slices; line: median; grey bar along the top: IQR; a bar cut at "
        "the top carries its value.",
        fontsize=6.5,
        color="#555555",
        va="bottom",
    )
    fig.savefig(path, dpi=FIGURE_DPI, facecolor="white")
    plt.close(fig)


@track_operation(const.TELEMETRY_OP_PRE_TISSUE)
def run_tissue_analysis(
    project_dir: str,
    subject_id: str,
    *,
    tissues: Iterable[str] = DEFAULT_TISSUES,
    logger: logging.Logger,
) -> dict:
    """Measure the volume and thickness of *tissues* for a subject and write the record,
    its table, the figure and the thickness map.

    Parameters
    ----------
    project_dir : str
        BIDS project root.
    subject_id : str
        Subject identifier without the ``sub-`` prefix.
    tissues : iterable of str, optional
        Tissue types to analyze.  Defaults to ``('bone', 'csf', 'skin')``.
    logger : logging.Logger
        Logger for progress output.

    Returns
    -------
    dict
        The record written to ``tissue_analysis.json``.

    Raises
    ------
    PreprocessError
        If the segmentation labeling file does not exist.

    See Also
    --------
    run_pipeline : Full preprocessing pipeline.
    """
    started = time.perf_counter()
    pm = get_path_manager(project_dir)
    label_path = Path(pm.tissue_labeling(subject_id))
    if not label_path.exists():
        raise PreprocessError(f"labeling.nii.gz not found: {label_path}")
    keys = []
    for tissue in tissues:
        if tissue in TISSUE_CONFIGS:
            keys.append(tissue)
        else:
            logger.warning(f"Unknown tissue type: {tissue}, skipping")
    if not keys:
        return {}
    out = Path(pm.ensure(pm.tissue_analysis_output(subject_id)))

    # RAS+ voxel order (axis 0 left->right, 1 posterior->anterior, 2 inferior->superior):
    # charm keeps its input's storage order (Dataset 000's sub-ernie is P, S, R), and the
    # inferior limit and the figure's views assume these axes. Only transposes/flips.
    logger.info(f"Loading labels: {label_path}")
    source = nib.load(str(label_path))
    image = nib.as_closest_canonical(source)
    labels = np.asarray(image.dataobj).reshape(image.shape[:3]).astype(np.int32)
    zooms = tuple(float(z) for z in image.header.get_zooms()[:3])
    voxel_cm3 = float(np.prod(zooms)) / 1000
    counts = np.bincount(labels[labels > 0].ravel())
    names = _label_names(label_path.parent / "labeling_LUT.txt")
    brain = np.isin(labels, BRAIN_LABELS)
    z_of = lambda k: float(
        image.affine[2, :3] @ [0, 0, k] + image.affine[2, 3]
    )  # noqa: E731

    thickness_map = np.zeros(labels.shape, dtype=np.float32)
    results, rows = [], []
    for key in keys:
        cfg = TISSUE_CONFIGS[key]
        mask = np.isin(labels, cfg["labels"])
        box, limit = _analysis_box(brain, cfg["padding"])
        kept = np.zeros_like(mask)
        kept[box] = mask[box]
        medial, values = _medial_thickness(mask, kept, zooms)
        filled = _fill_from_medial(kept, medial, values, zooms)
        thickness_map[kept] = filled[kept]
        result = {
            "tissue": key,
            "name": cfg["name"],
            "labels": [
                {
                    "label": label,
                    "name": names.get(label, str(label)),
                    "voxels": int(counts[label]) if label < counts.size else 0,
                }
                for label in cfg["labels"]
            ],
            "padding_voxels": cfg["padding"],
            "inferior_limit_z_mm": None if limit is None else z_of(limit),
            "voxels_total": int(mask.sum()),
            "voxels_kept": int(kept.sum()),
            "volume_cm3": int(kept.sum()) * voxel_cm3,
            "thickness_mm": _thickness_stats(values) if values.size else None,
            "histogram": None,
        }
        if values.size:
            result["histogram"] = _histogram(values)
            t = result["thickness_mm"]
            logger.info(
                f"{cfg['name']}: {result['volume_cm3']:.1f} cm³, thickness median "
                f"{t['median']:.2f} mm (IQR {t['q1']:.2f}–{t['q3']:.2f}), mean "
                f"{t['mean']:.2f} ± {t['sd']:.2f} mm"
            )
            rows.append(
                {
                    "result": {**result, "inferior_limit_slice": limit},
                    "mask": mask,
                    "kept": kept,
                    "thickness": filled,
                }
            )
        else:
            logger.warning(f"{cfg['name']}: no tissue in the analysed region")
        results.append(result)

    _write_nifti_gz(thickness_map, image.affine, source, out / FILE_TISSUE_MAP)
    del thickness_map
    if rows:
        grey = _grey_anatomy(Path(pm.t1(subject_id)), labels, image.affine)
        _draw_figure(out / FILE_TISSUE_FIGURE, rows, grey, image.affine)

    record = {
        "format_version": FORMAT_VERSION,
        "toolbox_version": _toolbox_version(),
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "input": str(label_path),
        "voxel_size_mm": [round(z, 6) for z in zooms],
        "units": UNITS,
        "method": METHOD,
        "tissues": results,
        "files": {
            "figure": FILE_TISSUE_FIGURE if rows else None,
            "thickness_map": FILE_TISSUE_MAP,
            "table": FILE_TISSUE_TABLE,
        },
    }
    _write_table(out / FILE_TISSUE_TABLE, subject_id, record)
    tmp = out / f".{FILE_TISSUE_RECORD}.tmp"
    tmp.write_text(json.dumps(record, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, out / FILE_TISSUE_RECORD)
    logger.info(
        f"Tissue analysis finished in {time.perf_counter() - started:.1f} s: "
        f"{FILE_TISSUE_RECORD}, {FILE_TISSUE_TABLE}, "
        f"{FILE_TISSUE_FIGURE if rows else 'no figure'}, {FILE_TISSUE_MAP} in {out}"
    )
    return record


def _write_table(path: Path, subject_id: str, record: dict) -> None:
    """The record's numbers as ``tissue_analysis.csv``: one header line, one row per tissue,
    the subject in every row so the tables of many subjects concatenate. Floats are written
    in full (``repr``), so they read back equal to the JSON; lines end in ``\\n``."""
    voxel = "x".join(f"{z:g}" for z in record["voxel_size_mm"])
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(TABLE_COLUMNS)
        for res in record["tissues"]:
            th = res["thickness_mm"] or {}
            writer.writerow(
                [
                    subject_id,
                    res["tissue"],
                    ";".join(str(lab["label"]) for lab in res["labels"]),
                    res["voxels_total"],
                    res["voxels_kept"],
                    repr(res["volume_cm3"]),
                    *(repr(th[stat]) if stat in th else "" for stat in TABLE_STATS),
                    voxel,
                    record["toolbox_version"],
                ]
            )


def _toolbox_version() -> str:
    import tit

    return str(getattr(tit, "__version__", "unknown"))
