"""Slice PDF of a group-averaged field: eight MNI slices, placed where the field is.

Called by :mod:`tit.plotting.nilearn.__main__`, the runner behind the desktop panel. The
panels follow :mod:`tit.plotting.slices`: neurological, whole slices, all at one scale.
"""

import os

import numpy as np

from tit.plotting._common import (
    FIGURE_RC,
    SaveFigOptions,
    ensure_headless_matplotlib_backend,
    savefig_close,
)
from tit.plotting.nilearn.cutoffs import format_vm, resolve_cutoffs
from tit.plotting.slices import canonical, oriented

#: Two rows of slices: ``(axis, share of the shown field below the slice)``.
_ROWS = (
    ((2, 0.10), (2, 0.35), (2, 0.65), (2, 0.90)),
    ((1, 0.25), (1, 0.75), (0, 0.25), (0, 0.75)),
)
#: Yellow to dark red: every step stands out against the grey brain.
_COLOURS = ("#ffd76a", "#f58220", "#c8102e", "#5b0a2c")


def slice_positions(shown: np.ndarray) -> list[list[tuple]]:
    """The voxel index of every panel, as rows of ``(axis, index)``.

    *shown* holds the field where it is drawn and 0 elsewhere. A panel with share *q* sits
    where a fraction *q* of the summed field lies below it along its axis.
    """
    last: dict[int, int] = {}
    rows = []
    for row in _ROWS:
        rows.append([])
        for axis, share in row:
            other = tuple(a for a in range(3) if a != axis)
            below = np.cumsum(shown.sum(axis=other))
            index = int(np.searchsorted(below, share * below[-1]))
            if axis in last:
                index = max(index, last[axis] + 1)  # never the same slice twice
            last[axis] = index = min(index, shown.shape[axis] - 1)
            rows[-1].append((axis, index))
    return rows


def _brain(img) -> np.ndarray:
    """The MNI152 brain on *img*'s grid, 0 to 1 and 0 outside the brain."""
    from nilearn.datasets import load_mni152_template
    from nilearn.image import resample_to_img

    template = resample_to_img(
        load_mni152_template(resolution=1),
        img,
        interpolation="linear",
        force_resample=True,
        copy_header=True,
    ).get_fdata()
    return np.clip(template / template.max(), 0, 1)


def create_pdf_entry_point_group(
    averaged_img,
    base_filename: str,
    output_dir: str,
    min_cutoff: float | None = None,
    max_cutoff: float | None = None,
    *,
    n_fields: int = 1,
) -> str | None:
    """Draw ``<base_filename>_multiple_views.pdf`` in *output_dir* and return its path.

    Parameters
    ----------
    averaged_img : nibabel.Nifti1Image
        The averaged grey-matter ``TI_max`` field in MNI space (V/m).
    min_cutoff, max_cutoff : float, optional
        Display range in V/m; the 95th and 99.9th percentile of the non-zero voxels when
        ``None``. Voxels below *min_cutoff* are not drawn.
    n_fields : int, optional
        How many simulations were averaged, for the subtitle.

    Returns
    -------
    str or None
        The PDF's path, or ``None`` when the field has no positive voxel.
    """
    import nibabel as nib

    volume = np.asarray(averaged_img.get_fdata(), dtype=float)
    volume = volume.reshape(volume.shape[:3])
    if not (volume > 0).any():
        return None
    nonzero = volume[volume > 0]
    low, high = resolve_cutoffs(nonzero, min_cutoff, max_cutoff)

    brain = _brain(nib.Nifti1Image(volume, averaged_img.affine))
    field, affine = canonical(volume, averaged_img.affine)
    brain, _ = canonical(brain, averaged_img.affine)
    shown = np.where(field >= low, field, 0.0)
    rows = slice_positions(shown if shown.any() else np.maximum(field, 0))

    share = 100 * np.mean(nonzero >= low)
    subtitle = (
        f"Strongest {share:.3g} % of grey matter; slices placed where that field is"
    )
    if n_fields > 1:
        subtitle = f"Average of {n_fields} simulations. {subtitle}"
    path = os.path.join(output_dir, f"{base_filename}_multiple_views.pdf")
    fig = _draw(rows, brain, field, affine, low, high, nonzero.max() > high, subtitle)
    return savefig_close(fig, path, fmt="pdf", opts=SaveFigOptions(dpi=300))


def _draw(rows, brain, field, affine, low, high, clipped, subtitle):
    """The figure: *rows* of panels, laid out in mm so that all share one scale."""
    ensure_headless_matplotlib_backend()
    import matplotlib.pyplot as plt
    from matplotlib.cm import ScalarMappable
    from matplotlib.colors import LinearSegmentedColormap, Normalize

    step = np.linalg.norm(affine[:3, :3], axis=0).min()
    cmap = LinearSegmentedColormap.from_list("field", _COLOURS)
    norm = Normalize(low, high)
    inside = np.nonzero(brain > 0.02)
    box = np.zeros(brain.shape, bool)  # the brain's bounding box: every panel's frame
    box[tuple(slice(ix.min(), ix.max() + 1) for ix in inside)] = True

    panels = []
    for row in rows:
        panels.append([])
        for axis, index in row:
            grey = oriented(brain, affine, axis, index)
            frame = oriented(box.any(axis=axis, keepdims=True), affine, axis, 0) > 0.5
            crop = np.ix_(frame.any(axis=1), frame.any(axis=0))
            colour = oriented(field, affine, axis, index)[crop]
            mm = affine[axis, axis] * index + affine[axis, 3]
            panels[-1].append((axis, mm, grey[crop], colour))

    gap, label, header = 14.0, 16.0, 44.0  # mm on the brain's own scale
    widths = [sum(p[2].shape[1] * step + gap for p in row) + gap for row in panels]
    heights = [max(p[2].shape[0] for p in row) * step + label for row in panels]
    width, height = max(widths), header + sum(heights) + gap
    with plt.rc_context(FIGURE_RC):
        fig = plt.figure(figsize=(11, 11 * height / width))
        top = height - header
        for row, row_width, row_height in zip(panels, widths, heights):
            spare = (width - row_width) / len(row)
            left = gap + spare / 2
            for axis, mm, grey, colour in row:
                h, w = (n * step for n in grey.shape)
                bottom = top - label - (row_height - label + h) / 2
                ax = fig.add_axes(
                    (left / width, bottom / height, w / width, h / height)
                )
                ax.imshow(
                    np.ma.masked_less_equal(grey, 0.02),
                    cmap="Greys_r",
                    vmin=-0.35,
                    vmax=1.05,
                )
                ax.imshow(
                    np.ma.masked_less(colour, low),
                    cmap=cmap,
                    norm=norm,
                    interpolation="nearest",
                )
                ax.axis("off")
                fig.text(
                    (left + w / 2) / width,
                    (top - label / 2) / height,
                    f"{'xyz'[axis]} = {mm:.0f} mm".replace("-", "\u2212"),
                    ha="center",
                    va="center",
                    color="#5a6473",
                )
                if axis != 0:  # a sagittal slice has no left and right
                    for x, side in ((0.03, "L"), (0.97, "R")):
                        ax.text(
                            x,
                            0.95,
                            side,
                            transform=ax.transAxes,
                            ha="center",
                            va="center",
                            color="#5a6473",
                        )
                left += w + gap + spare
            top -= row_height

        fig.text(
            gap / width,
            1 - 13 / height,
            "Where the field is strongest",
            weight="bold",
            size=13,
        )
        fig.text(gap / width, 1 - 25 / height, subtitle, color="#5a6473", size=9.5)
        bar_ax = fig.add_axes((0.71, 1 - 20 / height, 0.26, 7 / height))
        bar = fig.colorbar(
            ScalarMappable(norm, cmap), cax=bar_ax, orientation="horizontal"
        )
        bar.outline.set_visible(False)
        ticks = [low, (low + high) / 2, high]
        bar.set_ticks(ticks, labels=[format_vm(v) for v in ticks])
        if clipped:
            bar.ax.set_xticklabels(
                [*map(format_vm, ticks[:2]), f"\u2265 {format_vm(high)}"]
            )
        bar.ax.tick_params(length=0, labelsize=9)
        bar.ax.set_title("TI_max (V/m)", loc="left", size=9.5, color="#5a6473", pad=4)
    return fig
