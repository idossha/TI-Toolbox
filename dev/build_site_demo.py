# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "nibabel", "trimesh", "shapely", "mapbox-earcut", "networkx", "rtree", "fast-simplification"]
# ///
"""Build the data behind the website's live scenes, ``docs/assets/demo/``.

Everything comes from the public SimNIBS example head "ernie" and from one leadfield of that head
on the EEG10-10_UI_Jurak_2007 net, made as the toolbox makes it (``tit/opt/leadfield.py``: ellipse
8 x 8 mm, 1 mm gel, 2 mm rubber, tissues 1 and 2, element values). Two steps, because only SimNIBS
reads its meshes and only the second needs the polygon libraries::

    PYTHONPATH=. simnibs_python dev/build_site_demo.py sample LEADFIELD.hdf5 M2M_DIR ATLAS.nii.gz WORK.npz
    uv run dev/build_site_demo.py pack WORK.npz M2M_DIR docs/assets/demo

ATLAS is FastSurfer's ``aparc.DKTatlas+aseg.deep.nii.gz`` for ernie (a pre-processing output).

``opening-<target>.bin``
    for each of three targets, the head cut open through it: the cut face, the T1 and the atlas on
    it, the field of each electrode pair of the target's montage per mA (the page adds the two), and
    where each electrode stands on the skin. The first, the thalamus, also holds the skin, below
    every cut: the page clips it at the cut shown, so that the cut can travel from one target to
    the next.
``search.bin``
    for 32 electrodes: the field at sampled elements of three targets and of the grey matter, and on
    one slice through each target. The page runs the exhaustive search on these.
``expected.json``
    what the toolbox (``tit.calc``) computes from the same numbers, for ``docs/tests/check_home.py``,
    and what it computes on the whole leadfield, which says how good the small search is.

Both ``.bin`` files are raw-deflated: ``uint32`` length of a JSON header, the header, then the
arrays it lists, each starting on a multiple of 4 bytes.
"""

from __future__ import annotations

import csv
import itertools
import json
import sys
import zlib
from pathlib import Path

import numpy as np

NET = "EEG10-10_UI_Jurak_2007"
# The opening's targets, the default first. Each has its own montage, a blue and a yellow pair, and
# its own cut through (x, y0, z0), rising `slope` mm per mm toward the front: z = z0 + slope (y - y0).
# They were chosen by scoring montages of the cap on many cuts, 1.5 mm apart: with 1 mA in each pair
# the strongest point of the cut lies in the target, or for the insula, a ribbon 2 to 4 mm thick,
# within `near` mm of it (check_home.py holds the page to it), and every electrode stands at least
# 3 mm below the cut, so that none floats over the opened head.
OPENING = {
    "thalamus": {"pairs": (("FT7", "P7"), ("FT8", "P8")), "cut": (18.0, 10.0, 0.10), "near": 0},
    "hippocampus": {"pairs": (("T9", "P9"), ("F10", "PO8")), "cut": (2.0, 7.0, -0.075), "near": 0},
    "insula": {"pairs": (("AF7", "AF8"), ("T7", "P9")), "cut": (14.0, 28.0, 0.20), "near": 3},
}
PAIRS = ("blue", "yellow")
# An even cover of the scalp, left and right alike.
POOL = (
    "Fp1 Fp2 AF7 AF8 F7 F3 Fz F4 F8 FT7 FC3 FCz FC4 FT8 T7 C3 Cz C4 T8 "
    "TP7 CP3 CPz CP4 TP8 P7 P3 Pz P4 P8 O1 Oz O2"
).split()
# Atlas labels (FreeSurfer numbering).
TARGETS = {
    "hippocampus": {"name": "Left hippocampus", "labels": [17]},
    "thalamus": {"name": "Thalamus", "labels": [10, 49]},
    "insula": {"name": "Left insula", "labels": [1035]},
}
N_ROI, N_GM, SEED = 160, 640, 20261215

# What the page calls the atlas's labels on the cut. Left has the number given here; right is
# 1000 higher for the cortex, and listed for the rest.
CORTEX = {
    2: "caudal anterior cingulate", 3: "caudal middle frontal gyrus", 5: "cuneus", 6: "entorhinal cortex",
    7: "fusiform gyrus", 8: "inferior parietal cortex", 9: "inferior temporal gyrus", 10: "isthmus of the cingulate",
    11: "lateral occipital cortex", 12: "lateral orbitofrontal cortex", 13: "lingual gyrus",
    14: "medial orbitofrontal cortex", 15: "middle temporal gyrus", 16: "parahippocampal gyrus",
    17: "paracentral lobule", 18: "pars opercularis", 19: "pars orbitalis", 20: "pars triangularis",
    21: "pericalcarine cortex", 22: "postcentral gyrus", 23: "posterior cingulate", 24: "precentral gyrus",
    25: "precuneus", 26: "rostral anterior cingulate", 27: "rostral middle frontal gyrus",
    28: "superior frontal gyrus", 29: "superior parietal cortex", 30: "superior temporal gyrus",
    31: "supramarginal gyrus", 34: "transverse temporal gyrus", 35: "insula",
}  # fmt: skip
DEEP = {
    (2, 41): "white matter", (4, 43): "lateral ventricle", (5, 44): "temporal horn of the lateral ventricle",
    (7, 46): "cerebellar white matter", (8, 47): "cerebellar cortex", (10, 49): "thalamus", (11, 50): "caudate",
    (12, 51): "putamen", (13, 52): "pallidum", (17, 53): "hippocampus", (18, 54): "amygdala",
    (26, 58): "accumbens", (28, 60): "ventral diencephalon", (31, 63): "choroid plexus",
}  # fmt: skip
# The page writes "in the left …" and "in " before the others.
PLACES = {
    14: "the third ventricle",
    15: "the fourth ventricle",
    16: "the brainstem",
    24: "cerebrospinal fluid",
    77: "white matter",
    85: "the optic chiasm",
    **{i + 1000 * h: f"{side} {name}" for i, name in CORTEX.items() for h, side in ((1, "left"), (2, "right"))},
    **{i: f"{side} {name}" for pair, name in DEEP.items() for i, side in zip(pair, ("left", "right"))},
}

CUT_STEP, SLICE_STEP, SCAN_STEP = 1.5, 2.5, 1.0
# V/m per mA in one step of the opening's stored fields: 25 times finer than the page's numbers, and
# a third smaller to download than the full 16 bits.
CUT_UNIT = 4e-4


def cut_frame(cut: tuple[float, float, float]) -> tuple[np.ndarray, np.ndarray]:
    """Origin and axes (right, front, up) of a cut (z0, y0, slope), as rows."""
    z0, y0, slope = cut
    n = np.hypot(1, slope)
    return np.array([0, y0, z0]), np.array([[1, 0, 0], [0, 1 / n, slope / n], [0, -slope / n, 1 / n]])


def grid(step: float, front: float = 111) -> tuple[np.ndarray, np.ndarray]:
    """Columns left to right, rows front to back, in mm on a plane: the brain, or from 121 the head."""
    return np.arange(-93, 96.1, step), np.arange(front, -115.1, -step)


def montages(n: int) -> np.ndarray:
    """Every two-pair montage of ``n`` electrodes once: C(n, 4) subsets, three ways each."""
    four = np.array(list(itertools.combinations(range(n), 4)), np.int16)
    return np.concatenate([four[:, [0, 1, 2, 3]], four[:, [0, 2, 1, 3]], four[:, [0, 3, 1, 2]]])


def electrode_positions(m2m: Path) -> dict[str, np.ndarray]:
    rows = csv.reader((m2m / "eeg_positions" / f"{NET}.csv").open())
    return {r[4]: np.array([float(v) for v in r[1:4]]) for r in rows if "Electrode" in r[0]}


# ── sample: read the leadfield with SimNIBS ───────────────────────────────────────────────


def sample(leadfield: Path, m2m: Path, atlas: Path, out: Path) -> None:
    """Read the fields at the points the page uses, and score the search on the whole leadfield."""
    import h5py
    import nibabel as nib
    import scipy.sparse as sp
    from simnibs import mesh_io

    from tit.calc import envelope_max

    mesh = mesh_io.Msh.read_hdf5(str(leadfield), "mesh_leadfield")
    tag, centre = mesh.elm.tag1, mesh.elements_baricenters().value
    volume = mesh.elements_volumes_and_areas().value
    image = nib.load(atlas)
    labels = np.asarray(image.dataobj).astype(np.int32)
    to_voxel = np.linalg.inv(image.affine)

    from scipy.ndimage import distance_transform_edt

    def label_at(points: np.ndarray) -> np.ndarray:
        ijk = np.rint(nib.affines.apply_affine(to_voxel, points)).astype(int)
        ok = ((ijk >= 0) & (ijk < labels.shape)).all(1)
        found = np.zeros(len(points), np.int32)
        found[ok] = labels[tuple(ijk[ok].T)]
        return found

    def operator(points: np.ndarray) -> tuple[sp.csr_matrix, np.ndarray]:
        """(points x elements): SimNIBS's recovery to nodes within each tissue, then linear."""
        tet, bary = mesh.find_tetrahedron_with_points(points, compute_baricentric=True)
        total = sp.csr_matrix((len(points), mesh.elm.nr))
        for t in (1, 2):
            here = np.flatnonzero((tet > 0) & (tag[np.maximum(tet, 1) - 1] == t))
            nodes = mesh.elm.node_number_list[tet[here] - 1] - 1
            weights = sp.csr_matrix(
                (bary[here].ravel(), (np.repeat(here, 4), nodes.ravel())),
                shape=(len(points), mesh.nodes.nr),
            )
            total = total + weights @ mesh.elm2node_matrix(np.flatnonzero(tag == t) + 1).tocsr()
        return total.tocsr(), tet > 0

    rng = np.random.default_rng(SEED)
    gm = np.flatnonzero(tag == 2)
    element_label = label_at(centre)
    roi = {k: np.flatnonzero(np.isin(element_label, t["labels"])) for k, t in TARGETS.items()}

    def draw(elements: np.ndarray, n: int) -> np.ndarray:
        # Volume-weighted, so a plain mean of the sample estimates the toolbox's weighted mean.
        return rng.choice(elements, n, replace=False, p=volume[elements] / volume[elements].sum())

    picked = {"gm": draw(gm, N_GM), **{k: draw(v, N_ROI) for k, v in roi.items()}}

    us, vs = grid(CUT_STEP)
    result: dict[str, np.ndarray] = {}
    cuts = {}
    for k, target in OPENING.items():
        origin, axes = cut_frame(target["cut"])
        cut = origin + np.stack(np.meshgrid(us, vs), -1).reshape(-1, 2) @ axes[:2]
        cuts[k], result[f"cut_inside_{k}"] = operator(cut)
        result[f"cut_label_{k}"] = label_at(cut)
        # mm from each point of the cut to the target's nearest voxel
        apart = distance_transform_edt(~np.isin(labels, TARGETS[k]["labels"]), sampling=image.header.get_zooms()[:3])
        ijk = np.clip(np.rint(nib.affines.apply_affine(to_voxel, cut)).astype(int), 0, np.array(labels.shape) - 1)
        result[f"cut_apart_{k}"] = apart[tuple(ijk.T)]
    su, sv = grid(SLICE_STEP)
    height = {k: float(np.round(np.average(centre[v], axis=0, weights=volume[v])[2])) for k, v in roi.items()}
    slices = {}
    for k, z in height.items():
        xy = np.stack(np.meshgrid(su, sv), -1).reshape(-1, 2)
        slices[k] = operator(np.column_stack([xy, np.full(len(xy), z)]))
        gu, gv = grid(SCAN_STEP)
        fine = np.stack([*np.meshgrid(gu, gv), np.full((len(gv), len(gu)), z)], -1)
        result[f"target_{k}"] = np.isin(label_at(fine.reshape(-1, 3)), TARGETS[k]["labels"]).reshape(fine.shape[:2])
    with h5py.File(leadfield) as f:
        data = f["mesh_leadfield/leadfields/tdcs_leadfield"]
        names = [n.decode() if isinstance(n, bytes) else str(n) for n in data.attrs["electrode_names"]]
        reference, rows = names[0], {n: i for i, n in enumerate(names[1:])}  # the reference has no row
        assert data.attrs["units"] == "V/m" and data.attrs["current"] == "1A"
        shown = {name for t in OPENING.values() for pair in t["pairs"] for name in pair}
        need = sorted({*POOL, *shown} - {reference})
        whole = {n: data[rows[n]] * 1e-3 for n in need}  # V/m for 1 mA
        whole[reference] = np.zeros_like(next(iter(whole.values())))
    for k, target in OPENING.items():
        for pair, (a, b) in zip(PAIRS, target["pairs"]):
            result[f"cut_{k}_{pair}"] = cuts[k] @ (whole[a] - whole[b])
    for k, elements in picked.items():
        result[f"at_{k}"] = np.stack([whole[n][elements] for n in POOL])
    for k, (op, inside) in slices.items():
        result[f"slice_{k}"] = np.stack([op @ whole[n] for n in POOL])
        result[f"slice_inside_{k}"] = inside
        result[f"height_{k}"] = np.array(height[k])
        result[f"size_{k}"] = np.array([len(roi[k]), volume[roi[k]].sum()])

    # The whole leadfield, as tit.opt.ex scores it (TImean_ROI, Focality), for the sample's best 40
    # montages and 200 at random.
    table = montages(len(POOL))
    for k in TARGETS:
        strength, focality = score(result[f"at_{k}"], result["at_gm"], table)
        best = np.argsort(strength * focality)[::-1][:40]
        some = np.concatenate([table[best], table[rng.choice(len(table), 200, replace=False)]])
        both = np.union1d(roi[k], gm)
        in_roi, in_gm = np.isin(both, roi[k]), tag[both] == 2
        full = []
        for a, b, c, d in some:
            e = envelope_max([(whole[POOL[a]] - whole[POOL[b]])[both], (whole[POOL[c]] - whole[POOL[d]])[both]])
            target = np.average(e[in_roi], weights=volume[both][in_roi])
            full.append((target, target / np.average(e[in_gm], weights=volume[both][in_gm])))
        result[f"check_montage_{k}"], result[f"check_full_{k}"] = some, np.array(full)
        print(k, "full leadfield scored", flush=True)

    skin = mesh_io.read_msh(str(m2m / "ernie.msh"))
    outer = (skin.elm.elm_type == 2) & (skin.elm.tag1 == 1005)
    used, index = np.unique(skin.elm.node_number_list[outer, :3] - 1, return_inverse=True)
    result["skin_v"], result["skin_f"] = skin.nodes.node_coord[used], index.reshape(-1, 3)
    np.savez_compressed(out, **{k: v.astype(np.float32) if v.dtype == np.float64 else v for k, v in result.items()})


def score(at_target: np.ndarray, at_gm: np.ndarray, table: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """TImean_ROI and Focality of every montage from the sampled elements, 1 mA in each pair."""

    def mean_envelope(points: np.ndarray) -> np.ndarray:
        first, second = np.triu_indices(len(points), 1)
        pair = points[first] - points[second]  # (pairs, points, 3)
        number = np.zeros((len(points),) * 2, int)
        number[first, second] = np.arange(len(first))
        one, two = number[table[:, 0], table[:, 1]], number[table[:, 2], table[:, 3]]
        square = (pair**2).sum(-1)
        out = np.empty(len(table))
        for i in range(0, len(table), 4000):
            p, q = one[i : i + 4000], two[i : i + 4000]
            out[i : i + 4000] = envelope(square[p], square[q], (pair[p] * pair[q]).sum(-1)).mean(1)
        return out

    target = mean_envelope(at_target.astype(float))
    return target, target / mean_envelope(at_gm.astype(float))


def envelope(aa: np.ndarray, bb: np.ndarray, ab: np.ndarray) -> np.ndarray:
    """``tit.calc.envelope_max`` of two fields from their dot products, as the page computes it."""
    low, d = np.minimum(aa, bb), np.abs(ab)
    with np.errstate(divide="ignore", invalid="ignore"):
        apart = (aa * bb - d * d) / (aa + bb - 2 * d)
    return 2 * np.sqrt(np.where(low <= d, low, apart))


# ── pack: cut the skin, draw the slices, write the files ─────────────────────────────────


def pack(work: Path, m2m: Path, out: Path) -> None:
    """Write the ``.bin`` files and the expected values."""
    import fast_simplification
    import nibabel as nib
    import trimesh
    from scipy.ndimage import distance_transform_edt, map_coordinates

    data = np.load(work)
    out.mkdir(parents=True, exist_ok=True)
    position = electrode_positions(m2m)
    scan = nib.load(m2m / "T1.nii.gz")
    voxels, to_voxel = np.asarray(scan.dataobj, np.float32), np.linalg.inv(scan.affine)

    def picture(points: np.ndarray) -> np.ndarray:
        """The T1 as 8-bit grey, in the window that keeps white matter grey (1500 to 24800)."""
        at = np.moveaxis(nib.affines.apply_affine(to_voxel, points), -1, 0)
        grey = (map_coordinates(voxels, at, order=3) - 1500) / (24800 - 1500)
        return np.round(np.clip(grey, 0, 1) * 255).astype(np.uint8)

    # The skin: its outer shell, thinned, and kept from just above the highest cut down to the mouth,
    # where the page fades it. The page clips it at the cut it shows.
    whole = trimesh.Trimesh(data["skin_v"], data["skin_f"], process=False)
    shell = max(whole.split(only_watertight=False), key=lambda part: len(part.faces))
    v, f = fast_simplification.simplify(
        shell.vertices.astype(np.float32), shell.faces.astype(np.int64), target_count=30000
    )
    shell = trimesh.Trimesh(v, f)
    trimesh.smoothing.filter_taubin(shell, iterations=4)
    us, vs = grid(CUT_STEP)
    shape = (len(vs), len(us))
    highest = max(z0 + slope * (y - y0) for z0, y0, slope in (t["cut"] for t in OPENING.values()) for y in (-115, 121))
    skin = shell.slice_plane([0, 0, highest + 4], [0, 0, -1]).slice_plane([0, 0, -112], [0, 0, 1])

    def skin_at(z: float) -> list[list[list[float]]]:
        """The skin on a horizontal slice, ears apart, as closed rings in mm."""
        flat, _ = shell.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1]).to_2D(to_2D=np.eye(4))
        return [np.round(q.exterior.coords, 1).tolist() for q in flat.polygons_full if q.area > 30]

    opening = []
    for k, target in OPENING.items():
        origin, axes = cut_frame(target["cut"])
        to_cut = np.eye(4)
        to_cut[:3, :3], to_cut[:3, 3] = axes, -axes @ origin
        outline, _ = shell.section(plane_origin=origin, plane_normal=axes[2]).to_2D(to_2D=to_cut)
        face = max(outline.polygons_full, key=lambda p: p.area)
        cap_v, cap_f = trimesh.creation.triangulate_polygon(face, engine="earcut")

        inside, label = data[f"cut_inside_{k}"], data[f"cut_label_{k}"]
        # Outside the brain the fields repeat their nearest value, so the edge does not fade to zero.
        nearest = distance_transform_edt(~inside.reshape(shape), return_distances=False, return_indices=True)
        far = distance_transform_edt(~inside.reshape(shape)) > 3
        fields, stored = {}, []
        for pair in PAIRS:
            e = data[f"cut_{k}_{pair}"]
            stored.append(np.round(e / CUT_UNIT) * CUT_UNIT)  # what the page reads
            e = e.reshape(*shape, 3)[tuple(nearest)]
            e[far] = 0
            fields[pair] = np.round(np.moveaxis(e, -1, 0) / CUT_UNIT).astype("<i2")
        for split in (-0.6, 0.0, 0.6):
            p, q = stored[0] * (1 + split), stored[1] * (1 - split)
            e = envelope((p**2).sum(1), (q**2).sum(1), (p * q).sum(1)) * inside
            i = int(e.argmax())
            at = origin + np.array([us[i % len(us)], vs[i // len(us)]]) @ axes[:2]
            opening.append(
                {
                    "target": k,
                    "split": split,
                    "strongest": round(float(e[i]), 5),
                    "at": at.round(1).tolist(),
                    "label": int(label[i]),
                    "fromTarget": round(float(data[f"cut_apart_{k}"][i]), 1),
                }
            )
        assert opening[-2]["fromTarget"] <= target["near"], f"at an even split the {k} cut is strongest away from the target"

        # Each electrode stands on the skin, at the point nearest its position, facing along the
        # skin's mean normal under it (12.6 mm across).
        below = shell.slice_plane(origin, -axes[2])
        stands = {}
        for name in itertools.chain(*target["pairs"]):
            foot = trimesh.proximity.closest_point(shell, [position[name]])[0][0]
            near = np.linalg.norm(shell.triangles_center - foot, axis=1) < 6.3
            normal = (shell.face_normals[near] * shell.area_faces[near, None]).sum(0)
            normal *= np.sign(normal @ (foot - shell.centroid)) / np.linalg.norm(normal)
            height = axes[2] @ (foot - origin)
            assert height < -3, f"{name} stands {height:.1f} mm from the {k} cut"
            stands[name] = [*foot.round(2).tolist(), *normal.round(4).tolist()]

        x0, y0, x1, y1 = face.bounds
        tu, tv = np.arange(np.floor(x0) - 3, x1 + 3, 0.8), np.arange(np.ceil(y1) + 3, y0 - 3, -0.8)
        found = np.unique(label[inside]).tolist()
        assert not set(found) - {0, *PLACES}, f"a label on the {k} cut has no name in PLACES"
        skin_arrays = {}
        if not opening[:-3]:  # the first file holds the skin
            skin_arrays = {
                "skin": np.round(skin.vertices * 64).astype("<i2"),
                "skinFaces": ordered(skin.faces).astype("<u2"),
            }
        write_bin(
            out / f"opening-{k}.bin",
            {
                "name": TARGETS[k]["name"],
                "near": target["near"],
                "outline": outline_of(np.isin(label, TARGETS[k]["labels"]).reshape(shape), us, vs, CUT_STEP),
                "pairs": dict(zip(PAIRS, target["pairs"])),
                "electrodes": stands,
                "origin": origin.tolist(),
                "axes": axes.round(6).tolist(),
                "top": round(opening[-2]["strongest"], 2),
                "view": view_of(stands, below, origin + np.array([0, 3, -31]) @ axes),
                "places": {i: PLACES[i] for i in found if i},
                "scan": {"x": float(tu[0]), "y": float(tv[0]), "step": 0.8},
                "field": {"x": float(us[0]), "y": float(vs[0]), "step": CUT_STEP, "unit": CUT_UNIT},
            },
            {
                **skin_arrays,
                "cap": np.round(cap_v * 64).astype("<i2"),
                "capFaces": cap_f.astype("<u2"),
                "rim": np.round(np.asarray(face.exterior.coords) * 64).astype("<i2"),
                "t1": picture(origin + np.stack(np.meshgrid(tu, tv), -1) @ axes[:2]),
                "labels": label.reshape(shape).astype("<u2"),
                "inside": inside.reshape(shape).astype(np.uint8),
                **fields,
            },
        )

    (su, sv), (gu, gv) = grid(SLICE_STEP), grid(SCAN_STEP, front=121)
    arrays, targets, biggest = {}, {}, 0.0
    for k in TARGETS:
        biggest = max(biggest, float(np.abs(data[f"slice_{k}"]).max()), float(np.abs(data[f"at_{k}"]).max()))
    biggest = max(biggest, float(np.abs(data["at_gm"]).max()))
    arrays["gm"] = np.round(data["at_gm"] / biggest * 32767).astype("<i2")
    for k, target in TARGETS.items():
        z = float(data[f"height_{k}"])
        points = np.stack([*np.meshgrid(gu, gv), np.full((len(gv), len(gu)), z)], -1)
        mask = data[f"slice_inside_{k}"]
        arrays[f"{k}At"] = np.round(data[f"at_{k}"] / biggest * 32767).astype("<i2")
        arrays[f"{k}Slice"] = np.round(data[f"slice_{k}"][:, mask] / biggest * 32767).astype("<i2")
        arrays[f"{k}Inside"] = mask.astype(np.uint8)
        arrays[f"{k}T1"] = picture(points)
        targets[k] = {
            "name": target["name"],
            "z": z,
            "elements": int(data[f"size_{k}"][0]),
            "outline": outline_of(data[f"target_{k}"], *grid(SCAN_STEP)),
            "skin": skin_at(z),
        }
    write_bin(
        out / "search.bin",
        {
            "pool": POOL,
            "positions": [position[n].round(1).tolist() for n in POOL],
            "targets": targets,
            "unit": biggest / 32767,
            "scan": {"x": float(gu[0]), "y": float(gv[0]), "step": SCAN_STEP, "shape": [len(gv), len(gu)]},
            "slice": {"x": float(su[0]), "y": float(sv[0]), "step": SLICE_STEP, "shape": [len(sv), len(su)]},
        },
        arrays,
    )
    write_expected(out, data, biggest, opening)


def view_of(stands: dict[str, list[float]], below, centre: np.ndarray) -> dict:
    """Where the page's camera stands (degrees around the head from behind, and up, as in
    home/head.js) so that the most electrodes are in plain sight: facing it, and not hidden by the
    skin below the cut, with the cut seen from at least 40 degrees up. Of equal views, the one
    nearest the first target's view from the front left (205, 46), so that a change of target turns
    the head no more than it has to."""
    from trimesh.ray.ray_triangle import RayMeshIntersector

    rays = RayMeshIntersector(below)
    feet, normals = np.array(list(stands.values()))[:, :3], np.array(list(stands.values()))[:, 3:]
    best = None
    for turn, lift in itertools.product(range(0, 360, 5), range(40, 61, 2)):
        a, e = np.radians([turn, lift])
        back = np.array([np.cos(e) * np.sin(a), -np.cos(e) * np.cos(a), np.sin(e)])
        facing = normals @ back
        start = feet + normals * 3
        hidden = rays.intersects_any(start, centre + back * 900 - start)
        seen = (facing > 0.25) & ~hidden
        merit = (int(seen.sum()), -abs((turn - 205 + 180) % 360 - 180) - abs(lift - 46))
        if best is None or merit > best[0]:
            best = (merit, turn, lift)
    print(f"view: turn {best[1]}, lift {best[2]}, {best[0][0]} electrodes in sight")
    return {"turn": best[1], "lift": best[2], "centre": centre.round(2).tolist()}


def outline_of(mask: np.ndarray, us: np.ndarray, vs: np.ndarray, step: float = SCAN_STEP) -> list[list[list[float]]]:
    """The outline of a region on a slice, as closed rings in mm with the voxel corners rounded."""
    from shapely import box, unary_union

    half = step / 2
    area = unary_union([box(us[c] - half, vs[r] - half, us[c] + half, vs[r] + half) for r, c in np.argwhere(mask)])
    area = area.buffer(1).buffer(-2).buffer(1).simplify(0.15)
    parts = [g for g in getattr(area, "geoms", [area]) if g.area > 8]
    return [np.round(g.exterior.coords, 1).tolist() for g in parts]


def ordered(faces: np.ndarray) -> np.ndarray:
    """Faces sorted by their first vertex: the file packs smaller."""
    return faces[np.argsort(faces.min(1), kind="stable")]


def write_bin(path: Path, header: dict, arrays: dict[str, np.ndarray]) -> None:
    parts, body = {}, b""
    for name, a in arrays.items():
        body += b"\0" * (-len(body) % 4)
        parts[name] = {"at": len(body), "type": a.dtype.str.lstrip("<|"), "shape": list(a.shape)}
        body += a.tobytes()
    head = json.dumps({**header, "arrays": parts}, separators=(",", ":")).encode()
    head += b" " * (-len(head) % 4)
    packer = zlib.compressobj(9, zlib.DEFLATED, -15)
    packed = packer.compress(len(head).to_bytes(4, "little") + head + body) + packer.flush()
    path.write_bytes(packed)
    print(f"{path.name}: {len(packed) / 1000:.0f} kB packed, {(len(head) + len(body)) / 1000:.0f} kB unpacked")


def write_expected(out: Path, data: np.lib.npyio.NpzFile, unit: float, opening: list[dict]) -> None:
    """The answers, from the stored (rounded) numbers, for the page's tests."""
    table = montages(len(POOL))
    name = lambda m: [[POOL[m[0]], POOL[m[1]]], [POOL[m[2]], POOL[m[3]]]]  # noqa: E731
    stored = lambda a, u: np.round(a / u * 32767) / 32767 * u  # noqa: E731
    expected: dict = {"montages": len(table), "targets": {}}
    for k in TARGETS:
        strength, focality = score(stored(data[f"at_{k}"], unit), stored(data["at_gm"], unit), table)
        best = int(np.argmax(strength * focality))
        some, full = data[f"check_montage_{k}"], data[f"check_full_{k}"]
        key = {tuple(m): i for i, m in enumerate(table.tolist())}
        at = np.array([key.get(tuple(m), key.get((m[2], m[3], m[0], m[1]), -1)) for m in some.tolist()])
        small = np.column_stack([strength[at], focality[at]])
        error = np.abs(small / full - 1)
        merit = full[:40].prod(1)
        expected["targets"][k] = {
            "best": name(table[best]),
            "strength": round(float(strength[best]), 5),
            "focality": round(float(focality[best]), 4),
            "wholeLeadfield": {
                "strength": round(float(full[0, 0]), 5),
                "focality": round(float(full[0, 1]), 4),
                "bestShareOfTop40": round(float(merit[0] / merit.max()), 4),
                "meanErrorStrength": round(float(error[:, 0].mean()), 4),
                "meanErrorFocality": round(float(error[:, 1].mean()), 4),
                "rankCorrelation": round(float(np.corrcoef(*(np.argsort(np.argsort(x[40:].prod(1))) for x in (small, full)))[0, 1]), 4),
            },
        }
    expected["opening"] = opening
    (out / "expected.json").write_text(json.dumps(expected, indent=1) + "\n")
    print(json.dumps(expected, indent=1))


if __name__ == "__main__":
    step, *paths = sys.argv[1:]
    {"sample": sample, "pack": pack}[step](*map(Path, paths))
