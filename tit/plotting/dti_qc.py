"""Images for the DTI QC report: WebP bytes plus the label geometry the page needs.

Four figures: the transform flicker (head-model T1 against QSIPrep's T1w carried by the tensor's own
map), the registration flicker (T1w and FA mosaics with the same charm contours), the
direction-encoded colour (DEC) stack with its orientation legend, and the principal direction as line
segments, which unlike DEC change when an axis is flipped. Every panel follows
:mod:`tit.plotting.slices`: canonical RAS, drawn to scale, neurological (subject left on image left), slices chosen
by MNI coordinate through charm's warp, each the whole slice in a black frame. DEC is ``|V1|`` in world RAS
(red L–R, green A–P, blue S–I) scaled by FA.
"""

from __future__ import annotations

import io

import numpy as np

from . import slices as sl

WM_COLOUR = "#ffd23f"
PIAL_COLOUR = "#4cc9f0"
DEC_GAIN = 1.6  # FA-weighted DEC is dark; this makes WM tracts read at report size
FA_DISPLAY_MAX = 0.85

#: MNI targets of every panel (mm). Registration mosaics are 3 x 2 per plane.
REG_PLANES = {
    "axial": (2, (-20, -4, 8, 20, 34, 50), "z"),
    "coronal": (1, (48, 28, 8, -12, -34, -62), "y"),
    "sagittal": (0, (-40, -24, -8, 8, 24, 40), "x"),
}
DEC_STACK_Z = tuple(range(-32, 66, 4))
#: The transform flicker: one row of three slices per plane.
CHAIN_TARGETS = {
    "axial": (-20, 8, 40),
    "coronal": (28, -12, -62),
    "sagittal": (-40, -8, 24),
}

#: Direction sticks per plane: axis, MNI slice (mm), and the zoom box as MNI ranges of the two in-plane
#: axes. Each box holds a bundle that visibly turns, so a flipped axis makes the sticks cross it.
STICK_VIEWS = {
    "axial": (2, 8, {0: (-38, 38), 1: (8, 62)}),  # genu, forceps minor
    "coronal": (1, -18, {0: (-42, 42), 2: (-14, 50)}),  # callosum, corticospinal fan
    "sagittal": (0, 8, {1: (-52, 48), 2: (-12, 52)}),  # cingulum over the callosum
}
STICK_FA_MIN = 0.2
STICK_HEIGHT_PX = 640
#: Image-edge letters (left, right, top, bottom) of each plane, as :func:`slices.oriented` draws it.
EDGES = {"axial": "LRAP", "coronal": "LRSI", "sagittal": "PASI"}


def _coordinates(vols, pial: np.ndarray) -> tuple[np.ndarray, bool]:
    """Per-voxel MNI coordinates from charm's warp, else approximate ones (and ``False``)."""
    if vols.mni is not None:
        return vols.mni, True
    # ponytail: no charm warp -> world mm about the WM+GM centroid, moved to where a typical centroid
    # sits in MNI; captions then say "approximate". Use the warp when it matters.
    centre = (
        vols.affine[:3, :3] @ np.array(np.nonzero(pial)).mean(1) + vols.affine[:3, 3]
    )
    grid = np.indices(pial.shape, dtype=np.float32).reshape(3, -1)
    world = (
        (vols.affine[:3, :3] @ grid).T
        + vols.affine[:3, 3]
        - centre
        + np.array([0.0, -18.0, 18.0])
    )
    return world.reshape(pial.shape + (3,)).astype(np.float32), False


def render_all(vols) -> dict:
    """Every image of the DTI QC report from :class:`tit.pre.qsi.dti_advisories.DtiVolumes`."""
    from tit.pre.qsi import tensor_math as tm

    lab = vols.labels
    valid = vols.valid
    w, v = tm.eig_desc(tm.sym(vols.t6w[valid]))
    fa = np.clip(tm.fa_md(w)[0], 0, 1)
    fa_vol = np.zeros(lab.shape, np.float32)
    fa_vol[valid] = fa
    rgb = np.zeros(lab.shape + (3,), np.float32)
    rgb[valid] = np.abs(v[:, :, 0]) * fa[:, None]
    v1 = np.zeros(lab.shape + (3,), np.float32)
    v1[valid] = v[:, :, 0]
    del w, v
    brain, wm, pial = np.isin(lab, (1, 2, 3)), lab == 1, np.isin(lab, (1, 2))

    def window(t1: np.ndarray) -> np.ndarray:
        """*t1* scaled to 0-1 from its own CSF and white-matter intensities."""
        csf, white = t1[lab == 3], t1[wm]
        lo = float(np.percentile(csf, 40) if csf.size else np.percentile(t1, 5))
        hi = float(np.percentile(white, 98) if white.size else np.percentile(t1, 99))
        return np.clip((t1 - lo) / max(hi - lo, 1e-6), 0, 1).astype(np.float32)

    t1n = window(vols.t1)
    coord, is_mni = _coordinates(vols, pial)

    def pick(axis: int, target: float) -> int:
        return sl.pick_slice(axis, target, coord[..., axis], brain)

    def pair(plane: str, targets, other: np.ndarray, key: str, quality=82) -> dict:
        """One plane's T1 and *other* mosaics under the same charm contours."""
        axis, _, letter = REG_PLANES[plane]
        idx = [pick(axis, t) for t in targets]

        def mosaic(vol):
            return sl.mosaic([sl.oriented(vol, vols.affine, axis, i) for i in idx], 3)

        t1_m, tile = mosaic(t1n)
        contours = [
            (mosaic(pial)[0], PIAL_COLOUR, 0.7),
            (mosaic(wm)[0], WM_COLOUR, 0.9),
        ]
        return {
            "t1": sl.render(t1_m, contours, quality=quality),
            key: sl.render(mosaic(other)[0], contours, quality=quality),
            "labels": [f"{letter} = {t:+d}" for t in targets],
            "cols": 3,
            "tile": tile,
            "shape": t1_m.shape[:2],
            "edges": EDGES[plane],
        }

    fa_shown = np.clip(fa_vol / FA_DISPLAY_MAX, 0, 1)
    registration = {
        plane: pair(plane, targets, fa_shown, "fa")
        for plane, (_, targets, _) in REG_PLANES.items()
    }
    chain = None
    if vols.acpc_t1 is not None:
        acpc = window(vols.acpc_t1)
        chain = {p: pair(p, t, acpc, "acpc", 70) for p, t in CHAIN_TARGETS.items()}
    sticks = {
        plane: stick_panel(
            plane, pick(axis, target), box, t1n, v1, fa_vol, coord, vols.affine
        )
        for plane, (axis, target, box) in STICK_VIEWS.items()
    }
    frames = [
        sl.render(
            np.clip(
                sl.mosaic([sl.oriented(rgb, vols.affine, 2, pick(2, z))], 1)[0]
                * DEC_GAIN,
                0,
                1,
            ),
            quality=80,
        )
        for z in DEC_STACK_Z
    ]
    sphere, sphere_axes = orientation_sphere()
    return {
        "is_mni": is_mni,
        "registration": registration,
        "chain": chain,
        "sticks": sticks,
        "dec": {"z": list(DEC_STACK_Z), "frames": frames},
        "sphere": sphere,
        "sphere_axes": sphere_axes,
    }


def stick_panel(plane: str, i: int, box: dict, t1n, v1, fa_vol, coord, affine) -> bytes:
    """One slice with V1 as line segments, whole and zoomed on *box* (MNI ranges), side by side (WebP).

    A segment is the in-plane part of the unit V1, so a fibre through the slice is a dot; its colour
    is ``|V1|`` as in DEC. Directions are turned from world into the grid's own axes first, so they
    match the anatomy under them on an oblique grid too.
    """
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection
    from matplotlib.patches import Rectangle
    from PIL import Image

    axis = STICK_VIEWS[plane][0]
    zooms = np.linalg.norm(affine[:3, :3], axis=0)
    step = zooms.min()
    u, v = (a for a in range(3) if a != axis)
    grey = sl.oriented(t1n, affine, axis, i)
    height, width = grey.shape
    fa = np.take(fa_vol, i, axis=axis)
    d = np.take(v1, i, axis=axis)
    along = d @ (affine[:3, :3] / zooms)  # components along the voxel axes
    # Voxel centres in panel pixels: columns run along u, rows down along v.
    cu, cv = np.indices(fa.shape)
    x = (cu + 0.5) * zooms[u] / step - 0.5
    y = height - 1 - ((cv + 0.5) * zooms[v] / step - 0.5)
    inside = fa > 0  # the warp reads 0 outside the head, which is inside a box
    for a, (lo, hi) in box.items():
        c = np.take(coord[..., a], i, axis=axis)
        inside &= (c >= lo) & (c <= hi)
    if inside.any():
        x0, x1, y0, y1 = (
            x[inside].min(),
            x[inside].max(),
            y[inside].min(),
            y[inside].max(),
        )
    else:
        x0, x1, y0, y1 = 0, width - 1, 0, height - 1
    views = (
        (-0.5, width - 0.5, -0.5, height - 0.5, 3.0),
        (x0 - 0.5, x1 + 0.5, y0 - 0.5, y1 + 0.5, 2.0),
    )

    gap = 8
    px = [STICK_HEIGHT_PX * (r - l) / (b - t) for l, r, t, b, _ in views]
    fig_w = sum(px) + gap
    fig = plt.figure(
        figsize=(fig_w / 100, STICK_HEIGHT_PX / 100), dpi=100, facecolor="black"
    )
    try:
        left = 0.0
        for n, (l, r, t, b, spacing) in enumerate(views):
            ax = fig.add_axes([left / fig_w, 0, px[n] / fig_w, 1])
            left += px[n] + gap
            ax.imshow(grey * 0.6, cmap="gray", vmin=0, vmax=1, interpolation="bilinear")
            every = [max(1, round(spacing / zooms[a])) for a in (u, v)]
            pick = (fa > STICK_FA_MIN) & (cu % every[0] == 0) & (cv % every[1] == 0)
            pick &= (x >= l) & (x <= r) & (y >= t) & (y <= b)
            half = 0.44 * min(every[0] * zooms[u], every[1] * zooms[v]) / step
            centre = np.stack([x[pick], y[pick]], -1)
            arm = half * np.stack([along[pick][:, u], -along[pick][:, v]], -1)
            ax.add_collection(
                LineCollection(
                    np.stack([centre - arm, centre + arm], 1),
                    colors=np.clip(np.abs(d[pick]) * 1.15 + 0.08, 0, 1),
                    linewidths=1.1 if n == 0 else 1.9,
                    capstyle="round",
                )
            )
            if n == 0:
                ax.add_patch(
                    Rectangle(
                        (x0, y0), x1 - x0, y1 - y0, fill=False, ec="white", lw=0.9
                    )
                )
            for text, at in zip(
                EDGES[plane], ((0.02, 0.5), (0.98, 0.5), (0.5, 0.97), (0.5, 0.03))
            ):
                ax.text(
                    *at,
                    text,
                    transform=ax.transAxes,
                    color="white",
                    fontsize=11,
                    ha="center",
                    va="center",
                    weight="bold",
                    bbox={"fc": "black", "ec": "none", "alpha": 0.6, "pad": 1.5},
                )
            ax.set_xlim(l, r)
            ax.set_ylim(b, t)
            ax.axis("off")
        fig.canvas.draw()
        rgb = Image.fromarray(np.asarray(fig.canvas.buffer_rgba())).convert("RGB")
    finally:
        plt.close(fig)
    out = io.BytesIO()
    rgb.save(out, "WEBP", quality=70, method=6)
    return out.getvalue()


def orientation_sphere(px: int = 220) -> tuple[bytes, dict[str, list[float]]]:
    """Shaded sphere coloured by ``|direction|`` (PNG with alpha) and the screen position of R, A, S."""
    from PIL import Image

    view = np.array([0.52, 0.62, 0.58])
    view /= np.linalg.norm(view)
    up = np.array([0.0, 0.0, 1.0]) - view[2] * view
    up /= np.linalg.norm(up)
    right = np.cross(up, view)
    u, v = np.meshgrid(np.linspace(-1, 1, px), np.linspace(1, -1, px))
    r2 = u**2 + v**2
    n = (
        u[..., None] * right
        + v[..., None] * up
        + np.sqrt(np.clip(1 - r2, 0, 1))[..., None] * view
    )
    light = np.array([0.35, 0.45, 0.82])
    light /= np.linalg.norm(light)
    lam = np.clip(n @ (0.6 * light + 0.4 * view), 0, 1)
    col = np.abs(n) * (0.35 + 0.65 * lam[..., None])
    col = (
        col
        / np.maximum(col.max(-1, keepdims=True), 1e-6)
        * (0.45 + 0.55 * lam[..., None])
    )
    alpha = np.clip((1 - np.sqrt(r2)) * px / 2, 0, 1) * (r2 <= 1)
    buf = io.BytesIO()
    Image.fromarray(
        (np.dstack([np.clip(col, 0, 1), alpha]) * 255).astype(np.uint8), "RGBA"
    ).save(buf, "PNG", optimize=True)
    axes = {
        name: [float(e @ right), float(e @ up)] for name, e in zip("RAS", np.eye(3))
    }
    return buf.getvalue(), axes
