"""Valid-skin-region visualization for flex-search outputs."""

from __future__ import annotations

import csv
import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import nibabel
import numpy as np
from scipy.spatial import cKDTree

from tit.opt.config import FlexConfig
from tit.opt.flex.utils import eeg_net_csv_path
from tit.plotting._common import FIGURE_RC
from tit.tools.map_electrodes import read_csv_positions


def create_valid_skin_region_visualization(
    config: FlexConfig,
    output_folder: str,
    logger,
) -> None:
    """Write the valid-skin-region PNG for a flex-search run."""
    try:
        from simnibs.mesh_tools import mesh_io
        from simnibs.utils.file_finder import Templates
        from simnibs.utils.transformations import (
            create_new_connectivity_list_point_mask,
            subject2mni_coords,
        )
        from tit.paths import get_path_manager, is_junk
    except ImportError as exc:
        logger.warning(
            f"Could not import SimNIBS skin visualization dependencies: {exc}"
        )
        return

    pm = get_path_manager()
    m2m = Path(pm.m2m(config.subject_id))
    mesh_path = m2m / f"{m2m.name.removeprefix('m2m_')}.msh"
    if not mesh_path.exists():
        candidates = sorted(p for p in m2m.glob("*.msh") if not is_junk(p.name))
        if not candidates:
            logger.warning(f"Could not create skin visualization: no .msh under {m2m}")
            return
        mesh_path = candidates[0]

    try:
        mesh = mesh_io.read_msh(str(mesh_path))
        mesh.fn = str(mesh_path)
        mesh_relabel = mesh.relabel_internal_air()
        skin_surface = mesh_relabel.crop_mesh(tags=1005)
        points = skin_surface.nodes.node_coord.copy()
        con = skin_surface.elm.node_number_list[:, :3] - 1

        raw_mask = _skin_mask_from_mni_volume(
            skin_surface,
            mesh_relabel,
            Templates().mni_volume_upper_head_mask,
            subject2mni_coords,
        )
        mask = _largest_component_mask(
            points,
            con,
            raw_mask,
            create_new_connectivity_list_point_mask,
        )
        if config.skin_region_margin_mm:
            mask = _apply_margin(
                points,
                con,
                mask,
                float(config.skin_region_margin_mm),
                create_new_connectivity_list_point_mask,
            )

        guard_mask = None
        guard_boundary_mask = None
        plot_points = points
        fiducial_frame = None
        if config.avoid_landmark_regions and config.skin_region_margin_mm > 0:
            fiducials = _read_fiducials(m2m)
            fiducial_frame = _make_fiducial_frame(fiducials)
            guard_mask = _landmark_guard_mask(points, fiducials, fiducial_frame)
            mask = _largest_component_mask(
                points,
                con,
                mask & ~guard_mask,
                create_new_connectivity_list_point_mask,
            )
            guard_boundary_mask = np.zeros(points.shape[0], dtype=bool)
            guard_boundary_mask[_boundary_nodes(con, guard_mask, side=True)] = True
            plot_points = _local_coords(points, *fiducial_frame)

        net_csv = config.skin_visualization_net and eeg_net_csv_path(
            pm.eeg_positions(config.subject_id), config.skin_visualization_net
        )
        electrodes = _load_electrodes(net_csv, points, mask, fiducial_frame, logger)

        output_path = Path(output_folder)
        output_path.mkdir(parents=True, exist_ok=True)
        png_path = output_path / "valid_skin_region.png"
        _plot_skin_region(
            plot_points=plot_points,
            con=con,
            mask=mask,
            out_png=png_path,
            guard_boundary_mask=guard_boundary_mask,
            electrodes=electrodes,
            margin_mm=float(config.skin_region_margin_mm or 0),
        )
        logger.info(f"Valid skin region visualization saved to: {png_path}")
    except Exception as exc:
        logger.warning(f"Could not create valid skin region visualization: {exc}")


def _skin_mask_from_mni_volume(skin_surface, mesh, fn_electrode_mask, transform_fn):
    nodes_all = skin_surface.nodes.node_coord.copy()
    mask_img = nibabel.load(fn_electrode_mask)
    mask_img_data = mask_img.get_fdata()

    skin_nodes_mni_ras = transform_fn(
        coordinates=nodes_all,
        m2m_folder=os.path.split(mesh.fn)[0],
        transformation_type="nonl",
    )
    skin_nodes_mni_voxel = np.floor(
        np.linalg.inv(mask_img.affine)
        @ np.hstack((skin_nodes_mni_ras, np.ones((skin_nodes_mni_ras.shape[0], 1)))).T
    )[:3, :].T.astype(int)
    for axis in range(3):
        skin_nodes_mni_voxel[
            skin_nodes_mni_voxel[:, axis] >= mask_img.shape[axis], axis
        ] = (mask_img.shape[axis] - 1)

    mask_valid_nodes = mask_img_data[
        skin_nodes_mni_voxel[:, 0],
        skin_nodes_mni_voxel[:, 1],
        skin_nodes_mni_voxel[:, 2],
    ].astype(bool)
    mask_valid_nodes[(skin_nodes_mni_voxel < 0).any(axis=1)] = False
    return mask_valid_nodes


def _largest_component_mask(points, con, mask, filter_fn):
    nodes_valid, con_valid = filter_fn(points=points, con=con, point_mask=mask)
    if con_valid.size == 0 or nodes_valid.size == 0:
        return np.zeros(points.shape[0], dtype=bool)

    tri_domain = np.ones(con_valid.shape[0], dtype=int) * -1
    point_domain = np.ones(nodes_valid.shape[0], dtype=int) * -1
    domain = 0
    while (tri_domain == -1).any():
        nodes_idx = np.array([])
        tri_idx = np.where(tri_domain == -1)[0][0]
        n_current = -1
        n_last = 0
        while n_last != n_current:
            n_last = n_current
            nodes_idx = np.unique(np.append(nodes_idx, con_valid[tri_idx, :])).astype(
                int
            )
            tri_idx = np.isin(con_valid, nodes_idx).any(axis=1)
            n_current = np.sum(tri_idx)
        tri_domain[tri_idx] = domain
        point_domain[nodes_idx] = domain
        domain += 1

    main_domain = np.argmax([np.sum(point_domain == d) for d in range(domain)])
    nodes_final, _ = filter_fn(
        points=nodes_valid,
        con=con_valid,
        point_mask=point_domain == main_domain,
    )
    _, indices = cKDTree(points).query(nodes_final, k=1)
    final_mask = np.zeros(points.shape[0], dtype=bool)
    final_mask[indices] = True
    return final_mask


def _boundary_nodes(con, mask, side):
    edges = np.vstack((con[:, [0, 1]], con[:, [1, 2]], con[:, [2, 0]]))
    crosses = mask[edges[:, 0]] != mask[edges[:, 1]]
    edge_nodes = np.unique(edges[crosses])
    return edge_nodes[mask[edge_nodes] == side]


def _apply_margin(points, con, base_mask, margin, filter_fn):
    next_mask = base_mask.copy()
    if margin > 0:
        seeds = points[_boundary_nodes(con, base_mask, side=True)]
        candidates = np.where(~base_mask)[0]
        if seeds.size and candidates.size:
            dist, _ = cKDTree(seeds).query(points[candidates], k=1)
            next_mask[candidates[dist <= margin]] = True
    else:
        seeds = points[_boundary_nodes(con, base_mask, side=False)]
        candidates = np.where(base_mask)[0]
        if seeds.size and candidates.size:
            dist, _ = cKDTree(seeds).query(points[candidates], k=1)
            next_mask[candidates[dist <= abs(margin)]] = False
    return _largest_component_mask(points, con, next_mask, filter_fn)


def _read_fiducials(m2m):
    fiducials_path = m2m / "eeg_positions" / "Fiducials.csv"
    fiducials = {}
    with open(fiducials_path, newline="") as f:
        for row in csv.reader(f):
            if len(row) >= 5 and row[0] == "Fiducial":
                fiducials[row[4]] = np.array(row[1:4], dtype=float)
    missing = {"Nz", "LPA", "RPA"} - set(fiducials)
    if missing:
        raise ValueError(f"{fiducials_path} is missing fiducials: {sorted(missing)}")
    return fiducials


def _make_fiducial_frame(fiducials):
    origin = 0.5 * (fiducials["LPA"] + fiducials["RPA"])
    x_axis = fiducials["RPA"] - fiducials["LPA"]
    x_axis /= np.linalg.norm(x_axis)
    y_axis = fiducials["Nz"] - origin
    y_axis -= np.dot(y_axis, x_axis) * x_axis
    y_axis /= np.linalg.norm(y_axis)
    z_axis = np.cross(x_axis, y_axis)
    z_axis /= np.linalg.norm(z_axis)
    if z_axis[2] < 0:
        z_axis *= -1
    return origin, x_axis, y_axis, z_axis


def _local_coords(points, origin, x_axis, y_axis, z_axis):
    centered = points - origin
    return np.column_stack((centered @ x_axis, centered @ y_axis, centered @ z_axis))


def _landmark_guard_mask(points, fiducials, frame):
    origin, x_axis, y_axis, z_axis = frame
    coords = _local_coords(points, origin, x_axis, y_axis, z_axis)
    landmarks = {
        name: _local_coords(pos[None, :], origin, x_axis, y_axis, z_axis)[0]
        for name, pos in fiducials.items()
    }
    width = np.linalg.norm(fiducials["RPA"] - fiducials["LPA"])
    nz = landmarks["Nz"]
    guard = np.zeros(points.shape[0], dtype=bool)

    ear_radius = 28.0
    ear_offset = -3.0 * y_axis - 8.0 * z_axis
    for name in ("LPA", "RPA"):
        center = _local_coords(
            (fiducials[name] + ear_offset)[None, :],
            origin,
            x_axis,
            y_axis,
            z_axis,
        )[0]
        radius_y = np.where(coords[:, 1] >= center[1], 0.8 * ear_radius, ear_radius)
        ear_distance = (
            ((coords[:, 0] - center[0]) / ear_radius) ** 2
            + ((coords[:, 1] - center[1]) / radius_y) ** 2
            + ((coords[:, 2] - center[2]) / (1.1 * ear_radius)) ** 2
        )
        guard |= ear_distance <= 1.0

    eye_y = nz[1] - 0.10 * width
    eye_z = nz[2] - 0.06 * width
    horizontal = (np.maximum(np.abs(coords[:, 0]) - 0.23 * width, 0.0) / 18.0) ** 2
    anterior = ((coords[:, 1] - eye_y) / (0.16 * width)) ** 2
    vertical = ((coords[:, 2] - eye_z) / 18.0) ** 2
    guard |= horizontal + anterior + vertical <= 1.0
    return guard


def _load_electrodes(net_csv, points, mask, frame, logger):
    if not net_csv or not os.path.exists(net_csv):
        return None
    try:
        # The net reader the mapping uses, so the picture shows the electrodes a
        # mapped result can land on (Electrode rows; labels stay strings).
        raw_positions, labels = read_csv_positions(net_csv)
        if not labels:
            return None
        _, nearest_idx = cKDTree(points).query(raw_positions, k=1)
        positions = (
            _local_coords(raw_positions, *frame) if frame is not None else raw_positions
        )
        return {
            "positions": positions,
            "labels": np.array(labels, dtype=object),
            "valid_mask": mask[nearest_idx],
            "nearest": nearest_idx,
        }
    except Exception as exc:
        logger.warning(f"Error loading skin visualization electrodes: {exc}")
        return None


#: (name, right on the page, up on the page, towards the viewer), in RAS.
_VIEWS = (
    ("Top", (1, 0, 0), (0, 1, 0), (0, 0, 1)),
    ("Front", (-1, 0, 0), (0, 0, 1), (0, 1, 0)),
    ("Right", (0, 1, 0), (0, 0, 1), (1, 0, 0)),
    ("Left", (0, -1, 0), (0, 0, 1), (-1, 0, 0)),
)
_ALLOWED, _NOT_ALLOWED, _EXCLUDED = "#40a873", "#d6d4d1", "#c62828"


def _outward_normals(points, con):
    """Unit normals of the triangles, pointing out of the head."""
    corners = points[con]
    normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    normals /= np.linalg.norm(normals, axis=1, keepdims=True) + 1e-12
    outward = ((corners.mean(axis=1) - points.mean(axis=0)) * normals).sum(axis=1)
    return -normals if outward.mean() < 0 else normals


def _plot_skin_region(
    plot_points,
    con,
    mask,
    out_png,
    guard_boundary_mask=None,
    electrodes=None,
    margin_mm=0.0,
):
    """Draw the scalp from four sides, shaded, with the allowed region in green.

    ``con`` holds the surface's triangles (0-based). A triangle is allowed when its
    three nodes are. The outline of the exclusion zones round the eyes and ears
    (``guard_boundary_mask``, nodes) is drawn in red.
    """
    from matplotlib.collections import PolyCollection
    from matplotlib.colors import to_rgb
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch

    normals = _outward_normals(plot_points, con)
    node_normals = np.zeros_like(plot_points)
    for corner in range(3):
        np.add.at(node_normals, con[:, corner], normals)
    centres = plot_points[con].mean(axis=1)
    colors = np.where(
        mask[con].all(axis=1)[:, None], to_rgb(_ALLOWED), to_rgb(_NOT_ALLOWED)
    )
    handles = [
        Patch(color=_ALLOWED, label="allowed"),
        Patch(color=_NOT_ALLOWED, label="not allowed"),
    ]

    def marker(color, label):
        return Line2D(
            [], [], ls="", marker="o", color=color, markeredgecolor="white", label=label
        )

    with plt.rc_context(FIGURE_RC):
        fig, axes = plt.subplots(1, 4, figsize=(8.4, 2.9))
        for ax, (name, *frame) in zip(axes, _VIEWS):
            right, up, toward = np.array(frame, dtype=float)
            # The painter's algorithm: triangles facing the viewer, farthest first.
            front = np.flatnonzero(normals @ toward > 0)
            front = front[np.argsort(centres[front] @ toward)]
            light = toward + 0.35 * up - 0.3 * right
            shade = 0.45 + 0.6 * np.clip(
                normals[front] @ (light / np.linalg.norm(light)), 0, 1
            )
            faces = np.clip(colors[front] * shade[:, None], 0, 1)
            flat = np.stack([plot_points @ right, plot_points @ up], axis=-1)
            ax.add_collection(
                PolyCollection(
                    flat[con[front]],
                    facecolors=faces,
                    edgecolors=faces,
                    linewidths=0.25,
                    rasterized=True,
                )
            )
            if guard_boundary_mask is not None and guard_boundary_mask.any():
                seen = guard_boundary_mask & (node_normals @ toward > 0)
                ax.scatter(*flat[seen].T, c=_EXCLUDED, s=1.2, linewidths=0, zorder=5)
            if electrodes is not None:
                seen = node_normals[electrodes["nearest"]] @ toward > 0
                at = electrodes["positions"]
                at = np.stack([at @ right, at @ up], axis=-1)
                valid = electrodes["valid_mask"]
                for chosen, color in ((valid, "#2b5db8"), (~valid, _EXCLUDED)):
                    ax.scatter(
                        *at[chosen & seen].T,
                        c=color,
                        s=14,
                        edgecolors="white",
                        linewidths=0.5,
                        zorder=10,
                    )
            ax.autoscale_view()
            ax.set_aspect("equal")
            ax.axis("off")
            ax.set_title(name, fontsize=9.5, color="#5a6473", pad=3)
        if guard_boundary_mask is not None and guard_boundary_mask.any():
            handles.append(Line2D([], [], color=_EXCLUDED, label="eye and ear zones"))
        if electrodes is not None:
            handles.append(marker("#2b5db8", "net electrode, allowed"))
            handles.append(marker(_EXCLUDED, "net electrode, not allowed"))
        fig.subplots_adjust(left=0.01, right=0.99, bottom=0.12, top=0.8, wspace=0.03)
        fig.text(
            0.015,
            0.99,
            "Where flex-search may place electrodes",
            weight="bold",
            size=12,
        )
        fig.text(
            0.015, 0.92, f"Region margin {margin_mm:g} mm", size=9.5, color="#5a6473"
        )
        fig.legend(
            handles=handles,
            loc="upper center",
            bbox_to_anchor=(0.5, 0.1),
            ncols=len(handles),
            fontsize=9,
            handlelength=1.2,
            columnspacing=1.6,
        )
        fig.savefig(out_png, dpi=300, bbox_inches="tight", facecolor="white")
        plt.close(fig)
