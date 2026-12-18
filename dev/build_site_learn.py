# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "nibabel", "trimesh", "shapely", "mapbox-earcut", "networkx", "rtree", "fast-simplification"]
# ///
"""Build the data behind the page that teaches temporal interference, ``docs/assets/demo/learn*``.

Two public SimNIBS heads: the home page's example head "ernie" and the average head MNI152, each with a
leadfield of the home page's 32 positions made as the toolbox makes it (``tit/opt/leadfield.py``). The
first head's level slice comes as it is from the home page's ``search.bin``, so both pages show the same
numbers; the comparison of the heads is sampled here, on the home page's tilted cut through the thalamus
(``opening-thalamus.bin``) and on the same cut through MNI152's thalamus. Two steps per head, because
only SimNIBS reads its meshes and only the second needs the polygon libraries::

    PYTHONPATH=. simnibs_python dev/build_site_learn.py sample ernie LEADFIELD.hdf5 M2M_DIR ATLAS.nii.gz WORK_ernie.npz
    PYTHONPATH=. simnibs_python dev/build_site_learn.py sample mni LEADFIELD.hdf5 M2M_DIR ATLAS.nii.gz WORK_mni.npz
    uv run --quiet dev/build_site_learn.py pack WORK_ernie.npz WORK_mni.npz ERNIE_M2M MNI_M2M docs/assets/demo

ATLAS is FastSurfer's ``aparc.DKTatlas+aseg.deep.nii.gz`` for ernie (as ``build_site_demo.py`` uses) and
``resources/atlas/HarvardOxford-sub-maxprob-thr25-1mm.nii.gz`` for MNI152 (the head is in MNI space).

``learn-slice.bin``
    the first head's level slice through the thalami with the field of each of the 32 positions, for
    the lesson in which one pair turns around the head.
``learn-heads.bin``
    both heads on the cut through the thalamus, with the beat of three montages: the home page's, and
    the best of all 107,880 for each head, as Ex-search scores them over the whole head.
``learn-expected.json``
    what the page must show, from the same stored numbers, for ``docs/tests/check_learn.py``
    (``tests/test_site_learn.py`` ties them to ``tit.calc``).
"""

from __future__ import annotations

import itertools
import json
import sys
import zlib
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from build_site_demo import (  # noqa: E402
    CUT_STEP,
    CUT_UNIT,
    OPENING,
    POOL,
    SEED,
    cut_frame,
    envelope,
    grid,
    montages,
    outline_of,
    score,
    stand_on,
    write_bin,
)

DEMO = Path(__file__).resolve().parents[1] / "docs" / "assets" / "demo"
NET = "EEG10-10_UI_Jurak_2007"
HOME = (("FT7", "P7"), ("FT8", "P8"))  # the home page's montage
THALAMUS = {"ernie": [10, 49], "mni": [4, 15]}  # FastSurfer; Harvard-Oxford subcortical
SLOPE = OPENING["thalamus"]["cut"][2]
# The pair that turns around the head: positions near the level slice, in turn around the head from
# the front, each with the one eight places on (nearly across the head).
RING = "Fp2 AF8 F8 FT8 T8 TP8 P8 O2 Oz O1 P7 TP7 T7 FT7 F7 AF7 Fp1".split()
ACROSS = 8
# The first head's T1 window in build_site_demo.py (1500 to 24800); the second head's scan gets the
# same percentiles of the brighter half of its voxels, so that both look alike.
WINDOW = (1500, 24800)
PICTURE_STEP = 0.8
LEADERS = 150  # montages of each head scored on every element
STRONG = 0.1  # V/m, the threshold of von Conta 2021


def read_bin(path: Path) -> tuple[dict, dict[str, np.ndarray]]:
    """A file written by ``write_bin``: its header and its arrays."""
    raw = zlib.decompress(path.read_bytes(), -15)
    size = int.from_bytes(raw[:4], "little")
    head = json.loads(raw[4 : 4 + size])
    arrays = {}
    for name, a in head["arrays"].items():
        kind = {"u1": np.uint8, "u2": "<u2", "i2": "<i2"}[a["type"]]
        arrays[name] = np.frombuffer(raw, kind, int(np.prod(a["shape"])), 4 + size + a["at"]).reshape(a["shape"])
    return head, arrays


def inside_rings(rings: list, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Points inside any of the closed rings (each ring one region, even-odd within it), as
    docs/assets/js/learn/flat.js tests them."""
    found = np.zeros(len(x), bool)
    for ring in rings:
        ring = np.asarray(ring)
        x0, y0 = ring[:, 0], ring[:, 1]
        x1, y1 = np.roll(x0, -1), np.roll(y0, -1)
        inside = np.zeros(len(x), bool)
        for a, b, c, d in zip(x0, y0, x1, y1):
            if b != d:
                inside ^= ((b > y) != (d > y)) & (x < (c - a) * (y - b) / (d - b) + a)
        found |= inside
    return found


# ── sample: read a head's leadfield with SimNIBS ──────────────────────────────────────────


def sample(head: str, leadfield: Path, m2m: Path, atlas: Path, out: Path) -> None:
    """The 32 positions' fields on the cut through the thalamus, the thalamus on it, and the skin."""
    import h5py
    import nibabel as nib
    import scipy.sparse as sp
    from simnibs import mesh_io

    mesh = mesh_io.Msh.read_hdf5(str(leadfield), "mesh_leadfield")
    tag, centre = mesh.elm.tag1, mesh.elements_baricenters().value
    volume = mesh.elements_volumes_and_areas().value
    image = nib.load(atlas)
    labels = np.asarray(image.dataobj).astype(np.int32)
    to_voxel = np.linalg.inv(image.affine)

    def label_at(points: np.ndarray) -> np.ndarray:
        ijk = np.rint(nib.affines.apply_affine(to_voxel, points)).astype(int)
        ok = ((ijk >= 0) & (ijk < labels.shape)).all(1)
        found = np.zeros(len(points), np.int32)
        found[ok] = labels[tuple(ijk[ok].T)]
        return found

    # As build_site_demo.py samples: SimNIBS's recovery to nodes within each tissue, then linear.
    def operator(points: np.ndarray):
        tet, bary = mesh.find_tetrahedron_with_points(points, compute_baricentric=True)
        total = sp.csr_matrix((len(points), mesh.elm.nr))
        for t in (1, 2):
            here = np.flatnonzero((tet > 0) & (tag[np.maximum(tet, 1) - 1] == t))
            nodes = mesh.elm.node_number_list[tet[here] - 1] - 1
            weights = sp.csr_matrix(
                (bary[here].ravel(), (np.repeat(here, 4), nodes.ravel())), shape=(len(points), mesh.nodes.nr)
            )
            total = total + weights @ mesh.elm2node_matrix(np.flatnonzero(tag == t) + 1).tocsr()
        return total.tocsr(), tet > 0

    if head == "ernie":
        cut = OPENING["thalamus"]["cut"]
    else:  # through the thalamus's centre, tilted as the first head's cut is
        deep = np.isin(label_at(centre), THALAMUS[head])
        c = np.average(centre[deep], axis=0, weights=volume[deep])
        cut = (float(np.round(c[2], 1)), float(np.round(c[1], 1)), SLOPE)
    origin, axes = cut_frame(cut)
    us, vs = grid(CUT_STEP)
    points = origin + np.stack(np.meshgrid(us, vs), -1).reshape(-1, 2) @ axes[:2]
    op, inside = operator(points)
    roi, gm = np.flatnonzero(np.isin(label_at(centre), THALAMUS[head])), np.flatnonzero(tag == 2)
    on_cut, in_roi, in_gm = [], [], []
    with h5py.File(leadfield) as f:
        data = f["mesh_leadfield/leadfields/tdcs_leadfield"]
        names = [n.decode() if isinstance(n, bytes) else str(n) for n in data.attrs["electrode_names"]]
        assert data.attrs["units"] == "V/m" and data.attrs["current"] == "1A"
        reference, rows = names[0], {n: i for i, n in enumerate(names[1:])}  # the reference has no row
        for n in POOL:
            e = np.zeros((mesh.elm.nr, 3)) if n == reference else data[rows[n]] * 1e-3  # V/m for 1 mA
            on_cut.append(op @ e)
            in_roi.append(e[roi].astype(np.float32))
            in_gm.append(e[gm].astype(np.float32))
    field = np.stack(on_cut)
    leaders, strength, focality = leading(np.stack(in_roi), volume[roi], np.stack(in_gm), volume[gm])
    thalamus = np.isin(label_at(points), THALAMUS[head]) & inside
    skin = mesh_io.read_msh(str(m2m / f"{m2m.name.removeprefix('m2m_')}.msh"))
    outer = (skin.elm.elm_type == 2) & (skin.elm.tag1 == 1005)
    used, index = np.unique(skin.elm.node_number_list[outer, :3] - 1, return_inverse=True)
    np.savez_compressed(
        out,
        cut=np.array(cut),
        field=(field @ axes.T).astype(np.float32),  # in the cut's frame: right, front, up
        inside=inside,
        thalamus=thalamus,
        leaders=leaders,
        strength=strength,
        focality=focality,
        skin_v=skin.nodes.node_coord[used].astype(np.float32),
        skin_f=index.reshape(-1, 3),
    )
    print(f"{head}: cut {cut}, {int(inside.sum())} points in the brain, {int(thalamus.sum())} in the thalamus")


# ── pack ───────────────────────────────────────────────────────────────────────────────────


def pack(work_ernie: Path, work_mni: Path, m2m_ernie: Path, m2m_mni: Path, out: Path) -> None:
    import csv

    import fast_simplification
    import nibabel as nib
    import trimesh
    from scipy.ndimage import map_coordinates

    # The level slice: for each turn of the pair, the size of its field (1 mA) at the brain's points,
    # from search.bin's stored fields, in steps of search.bin's unit.
    search, s = read_bin(DEMO / "search.bin")
    first = search["targets"]["thalamus"]
    pool = list(POOL)
    field = s["thalamusSlice"].astype(float)
    turns = [(one, RING[(i + ACROSS) % len(RING)]) for i, one in enumerate(RING)]
    sizes = np.stack([np.round(np.linalg.norm(field[pool.index(a)] - field[pool.index(b)], axis=1)) for a, b in turns])
    write_bin(
        out / "learn-slice.bin",
        {
            "turns": turns,
            "stands": {n: search["stands"][pool.index(n)] for n in RING},
            "unit": search["unit"],
            "z": first["z"],
            "outline": first["outline"],
            "skin": first["skin"],
            "scan": search["scan"],
            "slice": search["slice"],
        },
        {"size": sizes.astype("<u2"), "inside": s["thalamusInside"], "t1": s["thalamusT1"]},
    )

    def brighter_half(m2m: Path):
        scan = nib.load(m2m / "T1.nii.gz")
        voxels = np.asarray(scan.dataobj, np.float32)
        return scan, voxels, voxels[voxels > np.percentile(voxels, 50)]

    first_brain = brighter_half(m2m_ernie)[2]
    share = [float((first_brain < x).mean() * 100) for x in WINDOW]

    us, vs = grid(CUT_STEP)
    shape = (len(vs), len(us))
    works = {"ernie": np.load(work_ernie), "mni": np.load(work_mni)}
    # As the page reads them: V/m per mA in steps of CUT_UNIT, at the brain's points.
    stored = {k: np.round(w["field"][:, w["inside"]] / CUT_UNIT) * CUT_UNIT for k, w in works.items()}
    thalamus = {k: w["thalamus"][w["inside"]] for k, w in works.items()}
    table = montages(len(POOL))
    name = lambda m: tuple(tuple(POOL[i] for i in pair) for pair in (m[:2], m[2:]))  # noqa: E731
    places = {k: {name(table[j]): i + 1 for i, j in enumerate(w["leaders"])} for k, w in works.items()}
    best = {k: next(iter(v)) for k, v in places.items()}
    shown = [HOME, best["ernie"], best["mni"]]
    assert len(set(shown)) == 3, "two heads with one best montage: the page's third choice repeats its second"
    print("best montages:", best)

    pool = list(POOL)
    heads, arrays, beat = {}, {}, {"ernie": [], "mni": []}
    for k, m2m in (("ernie", m2m_ernie), ("mni", m2m_mni)):
        w = works[k]
        origin, axes = cut_frame(tuple(w["cut"]))
        whole = trimesh.Trimesh(w["skin_v"], w["skin_f"], process=False)
        shell = max(whole.split(only_watertight=False), key=lambda part: len(part.faces))
        v, f = fast_simplification.simplify(shell.vertices.astype(np.float32), shell.faces.astype(np.int64), target_count=30000)
        shell = trimesh.Trimesh(v, f)
        trimesh.smoothing.filter_taubin(shell, iterations=4)
        to_cut = np.eye(4)
        to_cut[:3, :3], to_cut[:3, 3] = axes, -axes @ origin
        section, _ = shell.section(plane_origin=origin, plane_normal=axes[2]).to_2D(to_2D=to_cut)
        face = max(section.polygons_full, key=lambda p: p.area)
        x0, y0, x1, y1 = face.bounds
        tu = np.arange(np.floor(x0) - 3, x1 + 3, PICTURE_STEP)
        tv = np.arange(np.ceil(y1) + 3, y0 - 3, -PICTURE_STEP)
        scan, voxels, brain = brighter_half(m2m)
        lo, hi = WINDOW if k == "ernie" else tuple(float(np.percentile(brain, p)) for p in share)
        where = origin + np.stack(np.meshgrid(tu, tv), -1) @ axes[:2]
        at = np.moveaxis(nib.affines.apply_affine(np.linalg.inv(scan.affine), where), -1, 0)
        t1 = np.round(np.clip((map_coordinates(voxels, at, order=3) - lo) / (hi - lo), 0, 1) * 255).astype(np.uint8)
        rows = csv.reader((m2m / "eeg_positions" / f"{NET}.csv").open())
        position = {r[4]: np.array([float(x) for x in r[1:4]]) for r in rows if "Electrode" in r[0]}
        used = sorted({n for m in shown for pair in m for n in pair}, key=pool.index)
        # Only the beat ships, in steps of CUT_UNIT: the page shows nothing else of these montages.
        for j, ((a, b), (c, d)) in enumerate(shown):
            p, q = (stored[k][pool.index(x)] - stored[k][pool.index(y)] for x, y in ((a, b), (c, d)))
            beat[k].append(np.round(envelope((p**2).sum(1), (q**2).sum(1), (p * q).sum(1)) / CUT_UNIT))
        arrays[f"{k}Beat"] = np.stack(beat[k]).astype("<u2")
        arrays[f"{k}Inside"] = w["inside"].reshape(shape).astype(np.uint8)
        arrays[f"{k}Thalamus"] = thalamus[k].astype(np.uint8)
        arrays[f"{k}T1"] = t1
        arrays[f"{k}Rim"] = np.round(np.asarray(face.exterior.coords) * 64).astype("<i2")
        heads[k] = {
            "name": {"ernie": "Example head", "mni": "MNI152"}[k],
            "origin": origin.round(3).tolist(),
            "axes": axes.round(6).tolist(),
            "outline": outline_of(w["thalamus"].reshape(shape), us, vs, CUT_STEP),
            "electrodes": {n: stand_on(shell, position[n]) for n in used},
            "scan": {"x": float(tu[0]), "y": float(tv[0]), "step": PICTURE_STEP},
        }
        print(f"{k}: T1 window {lo:.0f} to {hi:.0f}")
    write_bin(
        out / "learn-heads.bin",
        {
            "montages": shown,
            "best": {k: shown.index(v) for k, v in best.items()},
            "ranks": {k: [v.get(m) for m in shown] for k, v in places.items()},  # none past the leaders
            "heads": heads,
            "field": {"x": float(us[0]), "y": float(vs[0]), "step": CUT_STEP, "unit": CUT_UNIT, "shape": list(shape)},
        },
        arrays,
    )
    write_expected(out, places, shown, {k: np.stack(v) * CUT_UNIT for k, v in beat.items()}, thalamus)


def pair_table(n: int):
    """Every pair of n positions, and each two-pair montage's two pairs as numbers into that list."""
    pairs = np.array(list(itertools.combinations(range(n), 2)))
    number = {tuple(p): k for k, p in enumerate(pairs.tolist())}
    table = montages(n)
    first = np.array([number[(a, b)] for a, b in table[:, :2].tolist()])
    second = np.array([number[(a, b)] for a, b in table[:, 2:].tolist()])
    return pairs, first, second


def beats(field: np.ndarray):
    """The beat (TI_max, 1 mA each pair) of every two-pair montage, 4,000 montages at a time."""
    pairs, first, second = pair_table(len(field))
    e = field[pairs[:, 0]] - field[pairs[:, 1]]
    square = (e**2).sum(2)
    for k in range(0, len(first), 4000):
        p, q = first[k : k + 4000], second[k : k + 4000]
        yield k, envelope(square[p], square[q], np.einsum("ijk,ijk->ij", e[p], e[q]))


def leading(roi, roi_volume, gm, gm_volume, sizes=(4000, 16000), count=LEADERS):
    """The ``count`` best of every two-pair montage, best first, with the strength (mean beat in the
    target) and focality (that over the grey matter's mean) that Ex-search gives them (tit.opt.ex).

    Every montage is scored on a sample, the leaders then on every element: a rank needs more than the
    home page's sample of 160 and 640, which puts the first head's best 383rd in MNI152. It is 2nd.
    """
    rng = np.random.default_rng(SEED)

    def sampled(at, volume, n):
        some = rng.choice(at.shape[1], n, replace=False, p=volume / volume.sum())
        parts = np.split(some, n // 1000)
        return np.mean([np.concatenate([b.mean(1) for _, b in beats(at[:, part])]) for part in parts], 0)

    def whole(at, volume, m):
        p, q = (at[m[0]] - at[m[1]]).astype(float), (at[m[2]] - at[m[3]]).astype(float)
        return np.average(envelope((p**2).sum(1), (q**2).sum(1), (p * q).sum(1)), weights=volume)

    first = np.argsort(-(sampled(roi, roi_volume, sizes[0]) ** 2) / sampled(gm, gm_volume, sizes[1]))[:count]
    chosen = montages(len(roi))[first]
    strength = np.array([whole(roi, roi_volume, m) for m in chosen])
    focality = strength / np.array([whole(gm, gm_volume, m) for m in chosen])
    order = np.argsort(-strength * focality)
    return first[order], strength[order], focality[order]


def level_slice_counts(field: np.ndarray, thalamus: np.ndarray) -> dict:
    """On the level slice: of every pair and every two-pair montage (1 mA each), how many are
    strongest in the thalamus, and the thalamus's mean over the slice's strongest point at best."""
    pairs, _, _ = pair_table(len(field))
    size = np.linalg.norm(field[pairs[:, 0]] - field[pairs[:, 1]], axis=2)
    found = sum(int(thalamus[beat.argmax(1)].sum()) for _, beat in beats(field))
    return {
        "pairs": len(pairs),
        "pairsStrongestInThalamus": int(thalamus[size.argmax(1)].sum()),
        "pairsBestShare": round(float((size[:, thalamus].mean(1) / size.max(1)).max()), 4),
        "montages": len(montages(len(field))),
        "montagesStrongestInThalamus": found,
    }


def depth_facts(roi, gm, level, thalamus) -> dict:
    """In the whole thalami: the best montage (1 mA in each pair) beside one pair at the same 2 mA, and
    the strongest of the montages whose beat peaks in the thalamus on the level slice."""
    strength, focality = score(roi, gm, montages(len(roi)))
    best = int((strength * focality).argmax())
    pairs, _, _ = pair_table(len(roi))
    size = lambda at: 2 * np.linalg.norm(at[pairs[:, 0]] - at[pairs[:, 1]], axis=2).mean(1)  # noqa: E731
    one = size(roi)
    peaks = np.concatenate([thalamus[beat.argmax(1)] for _, beat in beats(level)])
    return {
        "best": {"strength": round(float(strength[best]), 4), "focality": round(float(focality[best]), 2)},
        "onePair": {"strength": round(float(one.max()), 4), "focality": round(float((one / size(gm))[one.argmax()]), 2)},
        "strongestPeakingThere": round(float(strength[peaks].max()), 4),
    }


def slow_facts() -> dict:
    """The first lesson at three moments of a beat, from the opening's fields: how strong the field is
    (V/m) where the beat is largest, 12 mm into the brain beside the blue pair, and where the two
    fields push against each other, which is weak when the others are strong. Each is the longest the
    field gets over one fast cycle. The last point comes with its place on the picture, in percent.
    """
    head, s = read_bin(DEMO / "opening-thalamus.bin")
    f, inside = head["field"], s["inside"].astype(bool)
    rows, columns = inside.shape
    blue, yellow = (s[k].reshape(3, -1).T * f["unit"] for k in ("blue", "yellow"))
    dot = (blue * yellow).sum(1)
    beat = np.where(inside.ravel(), envelope((blue**2).sum(1), (yellow**2).sum(1), dot), 0)
    origin, axes = np.array(head["origin"]), np.array(head["axes"])

    def point(x: float, y: float) -> int:
        c, r = (int(np.floor(v / f["step"] + 0.5)) for v in (x - f["x"], f["y"] - y))
        return r * columns + c if 0 <= c < columns and 0 <= r < rows and inside[r, c] else -1

    x, y = np.mean([axes @ (np.array(head["electrodes"][n][:3]) - origin) for n in head["pairs"]["blue"]], 0)[:2]
    while point(x, y) < 0:
        x += 1
    points = {"meet": int(beat.argmax()), "near": point(x + 12, y)}
    where = lambda i: np.array([f["x"] + i % columns * f["step"], f["y"] - i // columns * f["step"]])  # noqa: E731
    # The most opposed place that is brain all round and clear of the two marks.
    all_round = np.zeros_like(inside)
    all_round[3:-3, 3:-3] = np.lib.stride_tricks.sliding_window_view(inside, (7, 7)).all((2, 3))
    against = np.where(all_round.ravel(), np.linalg.norm(blue - yellow, axis=1) - np.linalg.norm(blue + yellow, axis=1), 0)
    for i in np.argsort(-against):
        if all(np.hypot(*(where(i) - where(j))) > 15 for j in points.values()):
            points["apart"] = int(i)
            break
    turn = np.linspace(0, 2 * np.pi, 3601)

    def strength(i: int, ms: int) -> float:
        ahead = 2 * np.pi * 10 * ms / 1000  # the beat is 10 Hz
        return float(np.linalg.norm(np.outer(blue[i], np.cos(turn)) + np.outer(yellow[i], np.cos(turn + ahead)), axis=0).max())

    rim = s["rim"] / 64
    low, high = rim.min(0) - 9, rim.max(0) + 9  # the picture's edges, as docs/assets/js/home/slice.js sets them
    x, y = (where(points["apart"]) - low) / (high - low) * 100
    return {
        "at": [round(float(x), 2), round(float(100 - y), 2)],
        "top": head["top"],
        "moments": {str(ms): {k: round(strength(i, ms), 4) for k, i in points.items()} for ms in (0, 25, 50)},
    }


def write_expected(out: Path, places: dict, shown: list, beat: dict, thalamus: dict) -> None:
    """The answers, from the stored numbers, for the page's tests."""
    head, sl = read_bin(out / "learn-slice.bin")
    search, s = read_bin(DEMO / "search.bin")
    g = head["slice"]
    inside = sl["inside"].astype(bool)
    r, c = np.divmod(np.flatnonzero(inside), g["shape"][1])
    x, y = g["x"] + c * g["step"], g["y"] - r * g["step"]
    in_thalamus = inside_rings(head["outline"], x, y)
    ring = np.concatenate([np.asarray(q) for q in head["skin"]])
    depth = np.sqrt(((x[:, None] - ring[None, :, 0]) ** 2 + (y[:, None] - ring[None, :, 1]) ** 2).min(1))
    turns = []
    for pair, size in zip(head["turns"], sl["size"].astype(float) * head["unit"]):
        top = int(size.argmax())
        turns.append(
            {
                "pair": pair,
                "strongest": round(float(size[top]), 4),
                "depth": round(float(depth[top]), 1),
                "thalamus": round(float(size[in_thalamus].mean()), 4),
                "inThalamus": bool(in_thalamus[top]),
            }
        )
    field = s["thalamusSlice"].astype(float) * search["unit"]
    expected = {
        "slow": slow_facts(),
        "levelSlice": {"turns": turns, **level_slice_counts(field, in_thalamus)},
        "heads": {
            "montages": [[list(p) for p in m] for m in shown],
            "thalamusPoints": {k: int(v.sum()) for k, v in thalamus.items()},
            # for each head and each montage shown: the mean beat in the thalamus (V/m) and the share of
            # it above STRONG, as the page computes them from the shipped beat, and its place among all
            # montages (none past the leaders)
            **{
                k: [
                    {
                        "thalamus": round(float(beat[k][j][thalamus[k]].mean()), 4),
                        "above": round(float((beat[k][j][thalamus[k]] > STRONG).mean()), 4),
                        "rank": places[k].get(m),
                    }
                    for j, m in enumerate(shown)
                ]
                for k in places
            },
        },
        "depth": depth_facts(
            s["thalamusAt"].astype(float) * search["unit"], s["gm"].astype(float) * search["unit"], field, in_thalamus
        ),
    }
    (out / "learn-expected.json").write_text(json.dumps(expected, indent=1) + "\n")
    print(json.dumps(expected["heads"], indent=1))
    print({k: v for k, v in expected["levelSlice"].items() if k != "turns"})


if __name__ == "__main__":
    step, *rest = sys.argv[1:]
    if step == "sample":
        sample(rest[0], *map(Path, rest[1:]))
    else:
        pack(*map(Path, rest))
