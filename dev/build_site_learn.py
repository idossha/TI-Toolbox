# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "scipy", "nibabel", "trimesh", "shapely", "mapbox-earcut", "networkx", "rtree", "fast-simplification"]
# ///
"""Build the data behind the page that teaches temporal interference, ``docs/assets/demo/learn*``.

The lessons on one head use the home page's example head "ernie", whose level slice comes as it is from
the home page's ``search.bin``, so both pages show the same numbers. The lesson that compares two heads
uses two people of OpenNeuro (``HEADS``), each with a head model that charm made from the T1 alone and a
leadfield of the home page's 32 positions made as the toolbox makes it (``tit/opt/leadfield.py``). Both
are cut through the middle of the thalami at the tilt of the home page's cut, after the cap's positions
of each head are laid on ernie's: how a person lay in the scanner does not change the cut. Two steps,
because only SimNIBS reads its meshes and only the second needs the polygon libraries::

    PYTHONPATH=. simnibs_python dev/build_site_learn.py sample LEADFIELD.hdf5 M2M_DIR ERNIE_M2M WORK_first.npz
    PYTHONPATH=. simnibs_python dev/build_site_learn.py sample LEADFIELD.hdf5 M2M_DIR ERNIE_M2M WORK_second.npz
    uv run --quiet dev/build_site_learn.py pack WORK_first.npz WORK_second.npz FIRST_M2M SECOND_M2M docs/assets/demo

The thalami are those of charm's own labels (``segmentation/labeling.nii.gz``). ``learn-expected.json``
alone, from the files already in ``docs/assets/demo`` (the heads' two numbers kept as ``pack`` wrote them)::

    uv run --quiet dev/build_site_learn.py expected docs/assets/demo

``learn-slice.bin``
    the first head's level slice through the thalami with the field of each of the 32 positions, for
    the lesson in which one pair turns around the head.
``learn-heads.bin``
    both heads on the cut through the thalamus, with the beat of the home page's montage, its mean in
    the thalami and how many times the grey matter's mean that is, both over the whole head.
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
    cut_frame,
    electrode_positions,
    envelope,
    grid,
    montages,
    outline_of,
    score,
    stand_on,
    write_bin,
)

DEMO = Path(__file__).resolve().parents[1] / "docs" / "assets" / "demo"
HOME = (("FT7", "P7"), ("FT8", "P8"))  # the home page's montage
THALAMUS = (10, 49)  # left and right, as FreeSurfer numbers them
# Chosen for their scans before any field was computed: whole heads at 1 mm or finer, with the scalp under
# the electrodes left in place where the face was removed.
HEADS = {"first": "OpenNeuro ds006445 sub-01", "second": "OpenNeuro ds005664 sub-ts001"}
# The pair that turns around the head: positions near the level slice, in turn around the head from
# the front, each with the one eight places on (nearly across the head).
RING = "Fp2 AF8 F8 FT8 T8 TP8 P8 O2 Oz O1 P7 TP7 T7 FT7 F7 AF7 Fp1".split()
ACROSS = 8
# Percentiles of the brighter half of a scan's voxels that are drawn black and white: those of ernie's
# window in build_site_demo.py, so that all the heads look alike.
WINDOW = (24.6, 99.77)
PICTURE_STEP = 0.8
# The point of the opening's cut (mm) at which the direction lesson and the Field vectors page's example
# head show both pairs' fields (docs/assets/js/learn/cut.js POINT), and the page's other examples:
# E1 and E2 in V/m in their plane, n in degrees (docs/assets/js/learn/vectors.js PRESETS).
POINT = (-6, 15)
LAB_PRESETS = {
    "study": ((0.42, 0.08), (0.16, 0.26), 70),
    "eqpar": ((0.30, 0.0), (0.30, 0.0), 0),
    "uneqpar": ((0.42, 0.0), (0.12, 0.0), 0),
    "orth": ((0.30, 0.0), (0.0, 0.30), 45),
    "opp": ((0.50, 0.0), (-0.20, 0.3464), 60),
    "miss": ((0.40, 0.10), (0.10, 0.36), -15.5),
}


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


def sample(leadfield: Path, m2m: Path, m2m_ernie: Path, out: Path) -> None:
    """The 32 positions' fields on the cut through the thalamus, the thalamus on it, and the skin."""
    import h5py
    import nibabel as nib
    import scipy.sparse as sp
    from simnibs import mesh_io

    mesh = mesh_io.Msh.read_hdf5(str(leadfield), "mesh_leadfield")
    tag, centre = mesh.elm.tag1, mesh.elements_baricenters().value
    volume = mesh.elements_volumes_and_areas().value
    image = nib.load(m2m / "segmentation" / "labeling.nii.gz")
    labels = np.asarray(image.dataobj).squeeze().astype(np.int32)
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

    # Through the middle of the thalami, with ernie's axes turned as this head's cap is against ernie's.
    deep = np.isin(label_at(centre), THALAMUS)
    origin = np.average(centre[deep], axis=0, weights=volume[deep])
    caps = [electrode_positions(folder) for folder in (m2m_ernie, m2m)]
    one, two = (np.stack([cap[n] for n in POOL]) for cap in caps)
    u, _, vt = np.linalg.svd((one - one.mean(0)).T @ (two - two.mean(0)))
    turn = u @ np.diag([1, 1, np.sign(np.linalg.det(u @ vt))]) @ vt
    axes = cut_frame(OPENING["thalamus"]["cut"])[1] @ turn
    us, vs = grid(CUT_STEP)
    points = origin + np.stack(np.meshgrid(us, vs), -1).reshape(-1, 2) @ axes[:2]
    op, inside = operator(points)
    with h5py.File(leadfield) as f:
        data = f["mesh_leadfield/leadfields/tdcs_leadfield"]
        names = [n.decode() if isinstance(n, bytes) else str(n) for n in data.attrs["electrode_names"]]
        assert data.attrs["units"] == "V/m" and data.attrs["current"] == "1A"
        reference, rows = names[0], {n: i for i, n in enumerate(names[1:])}  # the reference has no row
        of = lambda n: np.zeros((mesh.elm.nr, 3)) if n == reference else data[rows[n]] * 1e-3  # V/m for 1 mA  # noqa: E731
        pairs = [of(a) - of(b) for a, b in HOME]
    p, q = pairs
    beat = envelope((p**2).sum(1), (q**2).sum(1), (p * q).sum(1))
    strength, grey = (float(np.average(beat[k], weights=volume[k])) for k in (deep, tag == 2))
    thalamus = np.isin(label_at(points), THALAMUS) & inside
    skin = mesh_io.read_msh(str(m2m / f"{m2m.name.removeprefix('m2m_')}.msh"))
    outer = (skin.elm.elm_type == 2) & (skin.elm.tag1 == 1005)
    used, index = np.unique(skin.elm.node_number_list[outer, :3] - 1, return_inverse=True)
    np.savez_compressed(
        out,
        origin=origin,
        axes=axes,
        field=np.stack([op @ e for e in pairs]),  # the two pairs' fields on the cut
        inside=inside,
        thalamus=thalamus,
        strength=strength,
        focality=strength / grey,
        skin_v=skin.nodes.node_coord[used].astype(np.float32),
        skin_f=index.reshape(-1, 3),
    )
    print(f"{m2m.name}: thalami at {origin.round(1)}, {volume[deep].sum() / 1000:.1f} ml, {int(inside.sum())} points in the brain, {int(thalamus.sum())} in the thalamus; {strength:.4f} V/m in the thalami, {strength / grey:.3f} times the grey matter")


# ── pack ───────────────────────────────────────────────────────────────────────────────────


def pack(work_first: Path, work_second: Path, m2m_first: Path, m2m_second: Path, out: Path) -> None:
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

    us, vs = grid(CUT_STEP)
    shape = (len(vs), len(us))
    works = {"first": np.load(work_first), "second": np.load(work_second)}
    heads, arrays = {}, {}
    for k, m2m in (("first", m2m_first), ("second", m2m_second)):
        w = works[k]
        origin, axes = w["origin"], w["axes"]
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
        lo, hi = (float(np.percentile(brain, p)) for p in WINDOW)
        where = origin + np.stack(np.meshgrid(tu, tv), -1) @ axes[:2]
        at = np.moveaxis(nib.affines.apply_affine(np.linalg.inv(scan.affine), where), -1, 0)
        t1 = np.round(np.clip((map_coordinates(voxels, at, order=3) - lo) / (hi - lo), 0, 1) * 255).astype(np.uint8)
        position = electrode_positions(m2m)
        # Only the beat ships, in steps of CUT_UNIT, at the brain's points: the page shows nothing else.
        p, q = w["field"][:, w["inside"]]
        beat = envelope((p**2).sum(1), (q**2).sum(1), (p * q).sum(1))
        arrays[f"{k}Beat"] = np.round(beat / CUT_UNIT).astype("<u2")
        arrays[f"{k}Inside"] = w["inside"].reshape(shape).astype(np.uint8)
        arrays[f"{k}T1"] = t1
        arrays[f"{k}Rim"] = np.round(np.asarray(face.exterior.coords) * 64).astype("<i2")
        heads[k] = {
            "name": HEADS[k],
            "origin": origin.round(3).tolist(),
            "axes": axes.round(6).tolist(),
            "outline": outline_of(w["thalamus"].reshape(shape), us, vs, CUT_STEP),
            "electrodes": {n: stand_on(shell, position[n]) for pair in HOME for n in pair},
            "strength": round(float(w["strength"]), 4),
            "focality": round(float(w["focality"]), 3),
            "scan": {"x": float(tu[0]), "y": float(tv[0]), "step": PICTURE_STEP},
        }
        print(f"{k}: T1 window {lo:.0f} to {hi:.0f}")
    write_bin(
        out / "learn-heads.bin",
        {
            "montage": HOME,
            "heads": heads,
            "field": {"x": float(us[0]), "y": float(vs[0]), "step": CUT_STEP, "unit": CUT_UNIT, "shape": list(shape)},
        },
        arrays,
    )
    write_expected(out, {k: {x: h[x] for x in ("strength", "focality")} for k, h in heads.items()})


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
    """In the whole thalami: the best-scoring montage, 1 mA in each pair, and the
    strongest of the montages whose beat peaks in the thalamus on the level slice."""
    strength, focality = score(roi, gm, montages(len(roi)))
    best = int((strength * focality).argmax())

    def tried(m) -> np.ndarray:
        p, q = roi[m[0]] - roi[m[1]], roi[m[2]] - roi[m[3]]
        return envelope((p**2).sum(1), (q**2).sum(1), (p * q).sum(1))

    top = tried(montages(len(roi))[strength.argmax()])
    peaks = np.concatenate([thalamus[beat.argmax(1)] for _, beat in beats(level)])
    return {
        "best": {"strength": round(float(strength[best]), 4), "focality": round(float(focality[best]), 2)},
        "strongestPeakingThere": round(float(strength[peaks].max()), 4),
        # of all montages: the strongest one's mean in the thalami and its strongest place there, and the mean of HOME
        "strongest": {"strength": round(float(strength.max()), 4), "peak": round(float(top.max()), 4)},
        "home": round(float(tried([POOL.index(x) for pair in HOME for x in pair]).mean()), 4),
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


def beat_facts() -> dict:
    """The beat lesson at its three named points of the opening's cut, found as docs/assets/js/learn/beat.js
    finds them: the strongest beat, and beside each pair the point where its field most outweighs the
    other's (along n*), from three starts toward the middle and 6 mm into the brain, halved where the atlas
    names no place. At each: both fields' lengths (V/m, 1 mA) and the angle between them (0 to 180 degrees,
    both currents in phase), the fields along n*, a = E1.n* > 0 and b = E2.n*, the envelope's peak
    |a| + |b| and trough ||a| - |b||, TI_max (Grossman 2017's two cases) and hf_peak. The squared lengths and
    the dot product are rounded to float32 first, as the page holds them.
    """
    head, s = read_bin(DEMO / "opening-thalamus.bin")
    f, inside = head["field"], s["inside"].astype(bool).ravel()
    rows, columns = s["inside"].shape
    blue, yellow = (s[k].reshape(3, -1).T * f["unit"] for k in ("blue", "yellow"))
    aa, bb, ab = ((u * v).sum(1).astype(np.float32).astype(float) for u, v in ((blue, blue), (yellow, yellow), (blue, yellow)))
    beat = np.where(inside, envelope(aa, bb, ab), 0)
    strongest = int(beat.argmax())
    origin, axes = np.array(head["origin"]), np.array(head["axes"])
    at = lambda i: np.array([f["x"] + i % columns * f["step"], f["y"] - i // columns * f["step"]])  # noqa: E731
    middle = np.mean([at(i) for i in np.flatnonzero(inside)], 0)
    named = lambda i: head["places"].get(str(int(s["labels"].ravel()[i])))  # noqa: E731

    def index(x: float, y: float) -> int:
        c, r = (int(np.floor(v / f["step"] + 0.5)) for v in (x - f["x"], f["y"] - y))
        return r * columns + c if 0 <= c < columns and 0 <= r < rows and inside[r * columns + c] else -1

    def along(i: int) -> tuple[float, float]:
        """|E1.n*| and |E2.n*|: the weaker has half of TI_max, the stronger |E1.E2| / |weaker| where n* is
        along the weaker field, else half of TI_max too."""
        low, d, half = min(aa[i], bb[i]), abs(ab[i]), beat[i] / 2
        strong = d / np.sqrt(low) if 0 < low <= d else half
        return (half, strong) if aa[i] < bb[i] else (strong, half)

    def beside(pair: str) -> int:
        p, q = (axes @ (np.array(head["electrodes"][n][:3]) - origin) for n in head["pairs"][pair])
        best = (0.0, strongest)
        for x, y in (((p[0] + q[0]) / 2, (p[1] + q[1]) / 2), p[:2], q[:2]):
            long = float(np.hypot(*(middle - (x, y))))
            dx, dy = (middle - (x, y)) / long
            i, k = index(x, y), 0
            while k < long and i < 0:
                x, y, k = x + dx, y + dy, k + 1
                i = index(x, y)
            deeper = index(x + 6 * dx, y + 6 * dy)
            i = deeper if deeper >= 0 else i
            if i < 0:
                continue
            a, b = along(i)
            outweighs = (a / b if pair == "blue" else b / a) * (1 if named(i) else 0.5)
            if outweighs > best[0]:
                best = (outweighs, i)
        return best[1]

    out = {}
    for go, i in (("blue", beside("blue")), ("strongest", strongest), ("yellow", beside("yellow"))):
        a, b = along(i)
        b = -b if ab[i] < 0 else b
        e1, e2 = np.sqrt(aa[i]), np.sqrt(bb[i])
        out[go] = {
            "mm": at(i).round(2).tolist(),
            "place": named(i),
            "blue": round(float(e1), 8),
            "yellow": round(float(e2), 8),
            "angle": round(float(np.degrees(np.arccos(np.clip(ab[i] / (e1 * e2), -1, 1)))), 2),
            "a": round(float(a), 8),
            "b": round(float(b), 8),
            "peak": round(float(abs(a) + abs(b)), 8),
            "trough": round(float(abs(abs(a) - abs(b))), 8),
            "tiMax": round(float(beat[i]), 8),
            "hfPeak": round(float(np.sqrt(aa[i] + bb[i] + 2 * abs(ab[i]))), 8),
        }
    return out


def lab_numbers(e1, e2, n_degrees: float | None) -> dict:
    """What the Field vectors page reads out for two fields in their plane and a direction n: TI_normal
    (the beat along n, 2 min(|a|, |b|)), TI_max by Grossman 2017's two cases (largest field first, the
    other flipped to within 90 degrees; the page uses Hirata 2024's form), hf_peak with a beat and without
    one, |E1| + |E2|, and the angle between n and n*, found on a 0.01 degree grid (None where n* is not
    one direction, or without n)."""
    e1, e2 = np.asarray(e1, float), np.asarray(e2, float)
    big, small = (e1, e2) if np.linalg.norm(e1) >= np.linalg.norm(e2) else (e2, e1)
    small = small if big @ small >= 0 else -small
    cos = big @ small / (np.linalg.norm(big) * np.linalg.norm(small))
    if np.linalg.norm(small) <= np.linalg.norm(big) * cos:
        ti_max = 2 * np.linalg.norm(small)
    else:
        d = big - small
        ti_max = 2 * abs(small[0] * d[1] - small[1] * d[0]) / np.linalg.norm(d)
    out = {
        "tiMax": round(float(ti_max), 4),
        "hfPeak": round(float(max(np.linalg.norm(e1 + e2), np.linalg.norm(e1 - e2))), 4),
        "hfPeakCarrierOnly": round(float(np.linalg.norm(e1 + e2)), 4),
        "sum": round(float(np.linalg.norm(e1) + np.linalg.norm(e2)), 4),
    }
    if n_degrees is not None:
        grid = np.radians(np.arange(0, 180, 0.01))
        beat = 2 * np.minimum(abs(e1[0] * np.cos(grid) + e1[1] * np.sin(grid)), abs(e2[0] * np.cos(grid) + e2[1] * np.sin(grid)))
        best = np.flatnonzero(beat > beat.max() - 1e-9)
        n = np.radians(n_degrees)
        unique = np.ptp(best) < 50  # within half a degree: one direction
        to_best = np.degrees(np.arccos(min(1.0, abs(np.cos(grid[best[0]] - n))))) if unique else None
        out |= {
            "tiNormal": round(float(2 * min(abs(e1 @ [np.cos(n), np.sin(n)]), abs(e2 @ [np.cos(n), np.sin(n)]))), 4),
            "toBest": None if to_best is None else round(float(to_best), 1),
        }
    return out


def vector_facts() -> dict:
    """The field vectors of the direction lesson and of the Field vectors page. At POINT of the opening's
    cut: each pair's field (V/m, 1 mA), the angle between their axes (0 to 90 degrees, as each field
    reverses at its carrier), TI_max and how far each tilts out of the cut's plane; the numbers that do not
    depend on how the two are turned into the page's plane (all but the direction-bound ones). Then the
    page's other examples, every number it reads out.
    """
    head, s = read_bin(DEMO / "opening-thalamus.bin")
    f, inside = head["field"], s["inside"].astype(bool)
    rows, columns = inside.shape
    axes = np.array(head["axes"])
    blue, yellow = ((s[k].reshape(3, -1).T * f["unit"]) @ axes.T for k in ("blue", "yellow"))  # the cut's frame
    x, y = POINT
    c, r = (int(np.floor(v / f["step"] + 0.5)) for v in (x - f["x"], f["y"] - y))
    assert 0 <= c < columns and 0 <= r < rows and inside[r, c], POINT
    a, b = blue[r * columns + c], yellow[r * columns + c]
    na, nb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
    lesson = {
        "mm": list(POINT),
        "place": head["places"].get(str(int(s["labels"][r, c]))),
        "blue": round(na, 4),
        "yellow": round(nb, 4),
        "angle": round(float(np.degrees(np.arccos(min(1.0, abs(float(a @ b)) / (na * nb))))), 1),
        "tiMax": round(float(envelope(na**2, nb**2, float(a @ b))), 4),
        "outOfPlane": {k: round(float(np.degrees(np.arcsin(abs(v[2]) / np.linalg.norm(v)))), 1) for k, v in (("blue", a), ("yellow", b))},
        # Any two vectors of the same lengths and angle in a plane: the numbers that do not depend on direction.
        "head": lab_numbers((na, 0.0), (nb * float(a @ b) / (na * nb), nb * float(np.linalg.norm(np.cross(a, b))) / (na * nb)), None),
    }
    return {"lesson": lesson, "presets": {k: lab_numbers(e1, e2, th) for k, (e1, e2, th) in LAB_PRESETS.items()}}


def write_expected(out: Path, heads: dict) -> None:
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
        "beat": beat_facts(),
        "vectors": vector_facts(),
        "levelSlice": {"turns": turns, **level_slice_counts(field, in_thalamus)},
        "heads": heads,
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
        sample(*map(Path, rest))
    elif step == "expected":  # the answers alone, from the shipped files; the heads' numbers as pack wrote them
        (out,) = map(Path, rest)
        write_expected(out, json.loads((out / "learn-expected.json").read_text())["heads"])
    else:
        pack(*map(Path, rest))
