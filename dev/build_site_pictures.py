#!/usr/bin/env python3
"""Build the website's rendered pictures: the pipeline's and the guide's.

Every picture is drawn by Tetravox from a JSON job, without a window (``--job``), on ernie, so the
set has one look: one pose, one colour per tissue, blue and yellow for the two pairs, fields in
inferno. Electrodes are Tetravox's own shapes (``PointsLayer.shape``, Tetravox after 0.9.1). Every
picture is a 3D view, and each comes without the RAD/NEU badge Tetravox draws on it (``unbadge``). Run it
with SimNIBS's Python (it reads and writes meshes with ``simnibs.mesh_io`` and takes every envelope
from ``tit.calc``)::

    export TETRAVOX_APP=/Applications/Tetravox.app/Contents/MacOS/Tetravox
    simnibs_python dev/build_site_pictures.py \\
        --m2m  <project>/derivatives/SimNIBS/sub-ernie/m2m_ernie \\
        --sim  <project>/derivatives/SimNIBS/sub-ernie/Simulations/Thalamus \\
        --aseg <project>/derivatives/fastsurfer/sub-ernie/mri/aparc.DKTatlas+aseg.deep.nii.gz \\
        --dwi  <simnibs4_examples>/org/ernie_dMRI.nii.gz \\
        --work /tmp/site-pictures  [group or picture ...]

Groups: ``numbers`` (the study numbers, no pictures), ``pipeline`` (or one of ``scan-t1`` ...
``viewer``, see ``PIPELINE``), ``nets`` (the two net pictures), ``buckets`` (the ex-search buckets
on a flat map of the cap), ``skin`` (the skin-region margins), ``mti`` (the two drawn mTI figures,
plain numbers only). No argument builds them all; the home page's story is a film and has its own
script, ``build_site_films.py story``. ``tractogram`` builds the tracts picture's tractogram and
needs DIPY, which SimNIBS's Python lacks: run that group once with any Python that has dipy and
nibabel (``python dev/build_site_pictures.py <same arguments> tractogram``); the rest reuses its file.

``--sim`` is a TI-Toolbox simulation of the home page's study (EEG10-10_UI_Jurak_2007, FT7-P7 and
FT8-P8, 1 mA each), with an Analyzer run in it for ``figures``; ``--aseg`` is the FastSurfer
segmentation, whose labels 10 and 49 are the left and right thalamus; ``--dwi`` is the raw
diffusion scan of SimNIBS's public example dataset (github.com/simnibs/example-dataset, release
v4.1, ``org/ernie_dMRI.nii.gz``). The site's set was built from the app study ``ti-study`` with the
Thalamus simulation and SimNIBS 4.6. Nothing is written to the project: derived files go to
``--work``, pictures to ``docs/assets/imgs``. The numbers each picture was staged with (windows,
field threshold, colour range, the tractogram's counts) are printed and written to
``<work>/numbers.json``; the colour scale of each pipeline picture that shows a field goes to
``docs/_data/scales.json``, from which the pages draw its colour bar (``save_scales``).

Not wired into CI: the pictures are generated offline and committed.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
IMGS = ROOT / "docs/assets/imgs"

# ---------------------------------------------------------------------------
# The set's look
# ---------------------------------------------------------------------------
#: One muted colour per SimNIBS tissue, so that a field is the only saturated thing.
TISSUE_RGB = {
    1: (0.95, 0.94, 0.91),  # white matter
    2: (0.64, 0.60, 0.62),  # grey matter
    3: (0.45, 0.63, 0.80),  # CSF
    5: (0.95, 0.84, 0.76),  # scalp
    6: (0.92, 0.92, 0.94),  # eyes
    7: (0.87, 0.80, 0.62),  # compact bone
    8: (0.74, 0.60, 0.46),  # spongy bone
    9: (0.60, 0.16, 0.18),  # blood
    10: (0.66, 0.36, 0.32),  # muscle
}
WM, GM, CSF, SCALP, EYES, COMPACT, SPONGY, BLOOD, MUSCLE = 1, 2, 3, 5, 6, 7, 8, 9, 10
#: The two TI pairs: blue and yellow, the pair that survives colour blindness.
PAIR_RGB = ((0x5B / 255, 0x8F / 255, 0xF9 / 255), (0xF2 / 255, 0xB8 / 255, 0x07 / 255))  # #5b8ff9, #f2b807
CORTEX_GREY = [0.80, 0.79, 0.77, 1]
PAGE_BG = (0x16, 0x18, 0x1C)
#: Tetravox's light is ``base * (ambient + (1 - ambient) * diffuse)`` plus a highlight, from the
#: camera. At its 0.25 a level cut seen from 32 degrees keeps about 65 % of its colour; at 0.55, 86 %.
LIGHT = {"ambient": 0.55, "headlight": True}
BIG = 1e9  # JSON has no Infinity; a threshold's ``hi`` only has to sit above the maximum

STUDY_NET = "EEG10-10_UI_Jurak_2007"
STUDY_PAIRS = (("FT7", "P7"), ("FT8", "P8"))
THALAMUS_LABELS = (10, 49)  # FreeSurfer: Left-, Right-Thalamus(-Proper)

NO_CHROME = {
    "colorbar": False,
    "orientationLabels": False,
    "cornerInfo": False,
    "crosshair": False,
    "scaleBar": False,
    "orientationCube": False,
}


def tissue_style(visible=(), opacity=None, field=()):
    """``tagStyle`` for a tet mesh: each tissue in its colour on its volume and surface tag, so a cut
    cap wears the surface's colour; ``field`` tissues are painted by the layer's field."""
    out = {}
    for n, rgb in TISSUE_RGB.items():
        style = {
            "visible": not visible or n in visible,
            "opacity": (opacity or {}).get(n, 1.0),
            "color": [*rgb, 1],
        }
        if n in field:
            style["colorMode"] = "field"
        out[str(n)] = dict(style)
        out[str(1000 + n)] = dict(style)
    out["1099"] = {"visible": False, "opacity": 1.0}
    return out


def glass_style(opacity):
    """``tagStyle`` for the see-through scalp: the skin in ``GLASS_RGB`` at ``opacity``."""
    style = tissue_style(opacity={SCALP: opacity})
    for t in (SCALP, 1000 + SCALP):
        style[str(t)]["color"] = [*GLASS_RGB, 1]
    return style


def clip(*planes, caps=True):
    return {"planes": [{"plane": {"normal": list(n), "offset": d}, "enabled": True} for n, d in planes],
            "caps": caps, "capColorMode": "inherit"}


# ---------------------------------------------------------------------------
# Tetravox jobs
# ---------------------------------------------------------------------------
ONLY: set[str] = set()
NUMBERS: dict[str, dict] = {}


def s(**kw):
    return {"type": "set", **kw}


def _tween(orbit, to):
    return {"type": "tween", "out": "_camera", "frames": 1, "view": "view3d", "width": 64,
            "height": 64, "gif": False, "orbit": orbit, "to": to}


def camera(az, el, distance, target):
    """Azimuth ``az`` (0 = from the front, 90 = from the left), raised ``el`` degrees, ``distance``
    mm from ``target``: the anterior preset, then two one-frame tweens (up about x, round about z),
    because ``set`` only takes the six axis presets."""
    to = {"distance": distance, "target": list(target)}
    turns = [(d, ax) for d, ax in ((el, "x"), (az, "z")) if d]  # a job refuses a 0-degree orbit
    assert turns, "camera() needs a non-zero azimuth or elevation to carry the target"
    return [s(view="view3d", camera="A", distance=distance),
            *(_tween({"degrees": d, "axis": ax}, to) for d, ax in turns)]


def shot3d(out, size, cam, include=None):
    return [*camera(**cam), {"type": "screenshot", "out": out, "view": "view3d", "width": size[0],
                             "height": size[1], "background": "transparent",
                             "include": include or NO_CHROME}]


def _tetravox(path: Path, out: Path, name: str) -> dict:
    app = os.environ.get("TETRAVOX_APP")
    if not app:
        sys.exit("TETRAVOX_APP is unset (point it at the Tetravox executable)")
    cmd = [app, *shlex.split(os.environ.get("TETRAVOX_APP_ARGS", "")), "--job", str(path),
           "--out", str(out), "--quiet"]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=1800, check=False)
    res_path = out / "job-result.json"
    res = json.loads(res_path.read_text()) if res_path.exists() else {}
    if proc.returncode != 0 or not res.get("ok"):
        print(proc.stdout[-3000:], proc.stderr[-3000:], sep="\n")
        sys.exit(f"job {name} failed: {res.get('errors')}")
    for w in res.get("warnings", []):
        print(f"  [warn] {w}")
    return res


#: Tetravox draws its RAD/NEU badge on every pane and no job can turn it off (its
#: packages/engine/src/overlay/badge.ts); in a 3D view it says nothing. Its 5 x 7 glyphs (render/font.ts)
#: and its two colours in a transparent capture: the theme's text, and the halo round it.
BADGE_GLYPHS = {
    "N": "10001110011010110011100011000110001", "E": "11111100001000011110100001000011111",
    "U": "10001100011000110001100011000101110", "R": "11110100011000111110101001001010001",
    "A": "01110100011000111111100011000110001", "D": "11110100011000110001100011000111110",
}
BADGE_INK, BADGE_HALO = (234, 238, 246, 255), (0, 0, 0, 255)


def badge(word: str, k: int) -> np.ndarray:
    """``word`` as Tetravox draws its badge at font scale ``k``: the RGBA of the box its halo covers,
    19k wide and 9k high (``labelWithHalo``: the word k px aside four times in the halo's colour, then
    the word on top; glyphs 5 wide in cells of 6, each font pixel k x k)."""
    ink = np.zeros((7, 17), bool)
    for i, ch in enumerate(word):
        ink[:, 6 * i:6 * i + 5] = np.array([b == "1" for b in BADGE_GLYPHS[ch]]).reshape(7, 5)
    ink = ink.repeat(k, 0).repeat(k, 1)
    box = np.zeros((9 * k, 19 * k, 4), np.uint8)
    for y, x in ((k, 0), (k, 2 * k), (0, k), (2 * k, k)):
        box[y:y + 7 * k, x:x + 17 * k][ink] = BADGE_HALO
    box[k:8 * k, k:18 * k][ink] = BADGE_INK
    return box


def unbadge(png: Path, window_width: int) -> None:
    """Take the badge out of a transparent 3D capture, in place, once its corner is proven to hold
    the badge and nothing else; stop otherwise, so that nothing drawn is ever painted over.

    The badge stands ``pad`` below the top edge, right-aligned ``pad`` from the right one
    (``drawBadge``), at the capture's font scale k: its pixels per window pixel, rounded, and
    ``pad`` = 4k (``overlayMetrics``). Its box and a margin of ``pad`` round it must be exactly the
    badge on a transparent ground, or empty: anything reaching in would show in the margin.
    """
    from PIL import Image

    im = np.asarray(Image.open(png).convert("RGBA")).copy()
    k = max(1, round(im.shape[1] / window_width))
    corner = im[:16 * k, -27 * k:]  # the box is rows 3k..12k, columns 4k..23k of it
    if not corner.any():
        return
    want = np.zeros_like(corner)
    for word in ("NEU", "RAD"):
        want[3 * k:12 * k, 4 * k:23 * k] = badge(word, k)
        if np.array_equal(corner, want):
            break
    else:
        sys.exit(f"{png}: its top-right corner holds more than Tetravox's badge "
                 f"({np.count_nonzero((corner != want).any(-1))} px differ from it); nothing is painted over")
    corner[...] = 0
    Image.fromarray(im).save(png, compress_level=1)


def run_job(name, files, actions, work, window=(400, 300)):
    """Run ``actions`` on ``files`` hidden, in the set's light; return the PNGs they wrote, the 3D
    views without Tetravox's badge (``unbadge``).

    A job cannot set the light, so it runs in two: the leading ``set`` actions and a ``save-scene``,
    then the scene reopened with ``LIGHT`` written into it, and the rest.
    """
    jobs = work / "jobs"
    out = work / "render"
    jobs.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    k = next((i for i, a in enumerate(actions) if a["type"] != "set"), len(actions))
    print(f"[job] {name}", flush=True)
    win = {"width": window[0], "height": window[1]}
    first = jobs / f"{name}-scene.json"
    first.write_text(json.dumps({"version": 1, "scene": {"files": [str(f) for f in files], "preset": "plain"},
                                 "window": win, "actions": [*actions[:k], {"type": "save-scene", "out": name}]},
                                indent=1) + "\n")
    _tetravox(first, out, name)
    scene = out / f"{name}.tetravox.json"
    doc = json.loads(scene.read_text())
    doc["lighting"] = LIGHT
    scene.write_text(json.dumps(doc))
    path = jobs / f"{name}.json"
    path.write_text(json.dumps({"version": 1, "scene": {"path": str(scene)}, "window": win,
                                "actions": actions[k:]}, indent=1) + "\n")
    res = _tetravox(path, out, name)
    for stray in out.glob("_camera*.png"):
        stray.unlink()
    rest = actions[k:]  # what the outputs' "action" numbers count
    shots = [(out / f, rest[o["action"]].get("view")) for o in res.get("outputs", [])
             for f in o.get("files", []) if not Path(f).name.startswith("_")]
    for png, view in shots:
        if view == "view3d":  # a slice keeps its badge: there it says which side is which
            unbadge(png, window[0])
    return [png for png, _ in shots]


def to_webp(png, dest, size=None, quality=90, ground=PAGE_BG, max_kb=None):
    """Save a transparent capture as WebP under ``docs/assets/imgs``, on ``ground``; ``None`` keeps it
    transparent, for a picture that stands on the light and the dark page alike."""
    from PIL import Image

    im = Image.open(png).convert("RGBA")
    if ground:
        im = Image.alpha_composite(Image.new("RGBA", im.size, (*ground, 255)), im).convert("RGB")
    if size and im.size != tuple(size):
        im = im.resize(size, Image.LANCZOS)
    dest.parent.mkdir(parents=True, exist_ok=True)
    im.save(dest, "WEBP", quality=quality, method=6)
    while max_kb and dest.stat().st_size > max_kb * 1024 and quality > 60:  # the page's weight budget
        quality -= 4
        im.save(dest, "WEBP", quality=quality, method=6)
    print(f"  -> {dest.name} {im.size[0]}x{im.size[1]} {dest.stat().st_size // 1024} KB q{quality}")
    return dest


# ---------------------------------------------------------------------------
# Derived meshes (SimNIBS) and the numbers the pictures are staged with
# ---------------------------------------------------------------------------
#: Tissue groups written as their own meshes, so each can carry its own clip plane.
TISSUE_FILES = {"scalp": (SCALP,), "skull": (COMPACT, SPONGY), "csf": (CSF,), "gm": (GM,),
                "wm": (WM,), "brain": (WM, GM)}


def sim_paths(sim: Path) -> dict[str, Path]:
    """Where a TI-Toolbox TI simulation keeps its meshes (``tit.volume_fields._Simulation``)."""
    name = sim.name
    hf = sim / "high_Frequency" / "mesh"
    return {"ti": sim / "TI" / "mesh" / f"{name}_TI.msh",
            "central": sim / "TI" / "mesh" / "surfaces" / f"{name}_TI_central.msh",
            "hf": sorted(hf.glob("*_TDCS_[12]_scalar.msh"))}


def tissue_meshes(m2m: Path, work: Path) -> dict[str, Path]:
    from simnibs import mesh_io

    out = {k: work / f"tissue-{k}.msh" for k in TISSUE_FILES}
    if all(p.exists() for p in out.values()):
        return out
    head = mesh_io.read_msh(str(m2m / f"{m2m.name.removeprefix('m2m_')}.msh"))
    for k, tags in TISSUE_FILES.items():
        part = head.crop_mesh(tags=[*tags, *(1000 + t for t in tags)])
        part.nodedata, part.elmdata = [], []
        mesh_io.write_msh(part, str(out[k]))
    return out


def tet_volumes_centroids(mesh):
    tets = mesh.elm.elm_type == 4
    return tets, mesh.elements_volumes_and_areas().value[tets], mesh.elements_baricenters().value[tets]


def weighted_percentile(values, weights, q):
    order = np.argsort(values)
    cum = np.cumsum(weights[order])
    return float(values[order][np.searchsorted(cum, q / 100.0 * cum[-1])])


def label_at(points, label_img):
    """FreeSurfer label at world points (nearest voxel); 0 outside the volume."""
    import nibabel as nib

    data = np.asanyarray(label_img.dataobj)
    ijk = np.rint(nib.affines.apply_affine(np.linalg.inv(label_img.affine), points)).astype(int)
    inside = np.all((ijk >= 0) & (ijk < data.shape), axis=1)
    out = np.zeros(len(points), dtype=int)
    out[inside] = data[tuple(ijk[inside].T)]
    return out


def study_numbers(m2m: Path, sim: Path, aseg: Path) -> dict:
    """What the home page's text quotes, read from the data: scan, mesh, cap and field numbers."""
    import nibabel as nib
    from simnibs import mesh_io

    t1 = nib.load(str(m2m / "T1.nii.gz"))
    ti = mesh_io.read_msh(str(sim_paths(sim)["ti"]))
    tets, vol, cen = tet_volumes_centroids(ti)
    field = np.asarray(ti.field["TI_max"].value)[tets]
    tag = ti.elm.tag1[tets]
    gm = tag == GM
    thal = np.isin(label_at(cen, nib.load(str(aseg))), THALAMUS_LABELS)
    cap = [r for r in (m2m / "eeg_positions" / f"{STUDY_NET}.csv").read_text().splitlines()
           if r.split(",")[0] in ("Electrode", "ReferenceElectrode")]
    # The voxel route the Analyzer takes for a volume atlas: the grey-matter NIfTI, positive voxels.
    grey = sim / "TI" / "niftis" / f"grey_{sim.name}_TI_subject_TI_max.nii.gz"
    voxel = {}
    if grey.exists():
        g = nib.load(str(grey))
        gv = np.asanyarray(g.dataobj).astype(float)
        ijk = np.argwhere(gv > 0)
        lab = label_at(nib.affines.apply_affine(g.affine, ijk), nib.load(str(aseg)))
        vals = gv[tuple(ijk.T)]
        t = np.isin(lab, THALAMUS_LABELS)
        voxel = {"grey_nifti": grey.name, "gm_mean": float(vals.mean()),
                 "gm_p99_9": float(np.percentile(vals, 99.9)),
                 "thalamus_mean": float(vals[t].mean()), "thalamus_voxels": int(t.sum())}
    return {
        "TI_max_voxel_V_per_m": voxel,
        "scan": {"shape": list(t1.shape), "voxel_mm": [float(z) for z in t1.header.get_zooms()[:3]]},
        "mesh": {"nodes": int(ti.nodes.nr), "tetrahedra": int(tets.sum())},
        "cap": {"net": STUDY_NET, "electrodes": len(cap)},
        "TI_max_V_per_m": {
            "gm_p99_9_volume_weighted": weighted_percentile(field[gm], vol[gm], 99.9),
            "gm_mean_volume_weighted": float(np.average(field[gm], weights=vol[gm])),
            "thalamus_mean_volume_weighted": float(np.average(field[thal], weights=vol[thal])),
            "gm_p99_9_per_element": float(np.percentile(field[gm], 99.9)),
            "thalamus_tets": int(thal.sum()),
            "thalamus_tissues": {str(int(t)): int(n) for t, n in zip(*np.unique(tag[thal], return_counts=True))},
            "rule": "tetrahedra of the TI mesh, weighted by volume; thalamus = centroid in "
                    "FastSurfer labels 10/49 (any tissue), grey matter = tissue 2",
        },
    }


def thalamus_surface(aseg: Path, sim: Path, work: Path) -> Path:
    """Both thalami as smooth triangle surfaces carrying TI_max at their vertices.

    Marching cubes on each label, blurred by 1 voxel so the surface is not a staircase; TI_max at
    each vertex is the value of the TI mesh's tetrahedron that contains it.
    """
    import nibabel as nib
    from scipy import ndimage
    from simnibs import mesh_io
    from skimage import measure

    out = work / "thalamus-TI_max.msh"
    if out.exists():
        return out
    img = nib.load(str(aseg))
    data = np.asanyarray(img.dataobj)
    nodes, tris, tags = [], [], []
    for lab in THALAMUS_LABELS:
        mask = ndimage.gaussian_filter((data == lab).astype(np.float32), 1.0)
        v, f, _, _ = measure.marching_cubes(mask, 0.5)
        f = f[:, ::-1] if np.linalg.det(img.affine[:3, :3]) < 0 else f  # outward normals
        tris.append(f + sum(len(n) for n in nodes))
        nodes.append(nib.affines.apply_affine(img.affine, v))
        tags.append(np.full(len(f), lab))
    nodes, tris, tags = np.vstack(nodes), np.vstack(tris), np.concatenate(tags)
    ti = mesh_io.read_msh(str(sim_paths(sim)["ti"]))
    values = ti.field["TI_max"].interpolate_scattered(nodes, out_fill="nearest", method="assign")
    surf = mesh_io.Msh(mesh_io.Nodes(nodes), mesh_io.Elements(triangles=tris + 1))
    surf.elm.tag1 = surf.elm.tag2 = tags.astype(int)
    surf.add_node_field(np.asarray(values, dtype=float), "TI_max")
    mesh_io.write_msh(surf, str(out))
    return out


def three_fields(sim: Path, m2m: Path, work: Path) -> Path:
    """The central surface carrying TI_max, TI_normal and TI_tangential, all from ``tit.calc``.

    Each channel's E is interpolated onto the m2m central surfaces inside the grey matter, as
    ``tit.volume_fields.central_surface`` does; TI_max is ``envelope_max``, TI_normal ``envelope``
    along the node normals, TI_tangential ``envelope_max`` in the plane perpendicular to them.
    TI_normal is checked against the simulation's own central surface, which computes it the same
    way. Its TI_max is the volume's TI_max interpolated as a scalar, so it differs a little from the
    envelope of interpolated vectors used here (printed); all three here come from the same vectors.
    """
    from simnibs import mesh_io
    from simnibs.mesh_tools.mesh_io import ElementTags
    from simnibs.utils.file_finder import SubjectFiles

    from tit.calc import envelope, envelope_max

    out = work / "central-three-fields.msh"
    if out.exists():
        return out
    surfaces = mesh_io.load_subject_surfaces(SubjectFiles(subpath=str(m2m)), "central")
    e_fields = []
    for path in sim_paths(sim)["hf"]:
        hf = mesh_io.read_msh(str(path)).crop_mesh(tags=[ElementTags.WM, ElementTags.GM, ElementTags.CSF])
        gm = hf.elm.get_tags(ElementTags.GM, return_element_numbers=True)
        e_fields.append(np.vstack([np.asarray(hf.field["E"].interpolate_to_surface(
            surfaces[h], th_indices=gm).value).reshape(-1, 3) for h in ("lh", "rh")]))
    for h, tag in (("lh", ElementTags.LH_CENTRAL_SURFACE), ("rh", ElementTags.RH_CENTRAL_SURFACE)):
        surfaces[h].elm.tag1 = surfaces[h].elm.tag2 = tag * np.ones(surfaces[h].elm.nr, dtype=int)
    surf = surfaces["lh"].join_mesh(surfaces["rh"])
    surf.nodedata, surf.elmdata = [], []
    normals = surf.nodes_normals().value
    fields = {"TI_max": envelope_max(e_fields), "TI_normal": envelope(e_fields, normals),
              "TI_tangential": envelope_max(e_fields, perpendicular_to=normals)}
    ref = mesh_io.read_msh(str(sim_paths(sim)["central"]))
    err = np.abs(fields["TI_normal"] - np.asarray(ref.field["TI_normal"].value)).max()
    assert err < 1e-6, f"TI_normal differs from the simulation's central surface by {err} V/m"
    d = np.abs(fields["TI_max"] - np.asarray(ref.field["TI_max"].value))
    print(f"  TI_max vs the simulation's surface TI_max: median {np.median(d):.4f}, max {d.max():.4f} V/m")
    for name, v in fields.items():
        surf.add_node_field(v, name)
    mesh_io.write_msh(surf, str(out))
    return out


def cap_positions(m2m: Path, labels, net=STUDY_NET) -> list[tuple[float, float, float]]:
    """Positions of ``labels`` on ``net`` (every electrode and the reference when ``labels`` is None)."""
    rows = [r.split(",") for r in (m2m / "eeg_positions" / f"{net}.csv").read_text().splitlines()]
    rows = {r[-1]: r[1:4] for r in rows if r[0] in ("Electrode", "ReferenceElectrode")}
    return [tuple(float(v) for v in rows[lab]) for lab in (rows if labels is None else labels)]


def points_geo(path: Path, points) -> Path:
    """A Gmsh parsed view of bare points, which Tetravox draws as balls."""
    path.write_text('View""{\n' + "".join(f"SP({x}, {y}, {z}){{0}};\n" for x, y, z in points) + "};\n")
    return path


def brain_field_stats(sim: Path) -> dict[str, float]:
    """Volume-weighted TI_max percentiles over the brain's tetrahedra (grey and white matter)."""
    from simnibs import mesh_io

    ti = mesh_io.read_msh(str(sim_paths(sim)["ti"]))
    tets, vol, _ = tet_volumes_centroids(ti)
    brain = np.isin(ti.elm.tag1[tets], (WM, GM))
    f, w = np.asarray(ti.field["TI_max"].value)[tets][brain], vol[brain]
    return {f"p{q}": weighted_percentile(f, w, q) for q in (50, 90, 95, 99, 99.9)}


# ---------------------------------------------------------------------------
# A. The pipeline: one head, one pose, one scale (the home page's story film shares them)
# ---------------------------------------------------------------------------
#: docs/_data/pipeline.yml's pictures (docs/assets/imgs/home/pipeline/<name>.webp), in the order of the
#: pipeline: the scan's forms, the head model's, the search's target, the montage, the field's forms,
#: the results' and the viewer's scene.
PIPELINE = ("scan-t1", "scan-t2", "scan-dwi", "head", "regions", "caps", "tensors", "tracts", "target",
            "montage", "field", "field-surface", "field-nifti", "overlay", "figures", "viewer")
STEP_SIZE = (1200, 1200)
STEP_SAVED = (640, 640)  # shown at 290 px or less
WINDOW_3D = (300, 300)  # captures render at their own size; this only has to be small
#: One pose for every scene, so that one picture turns into the next in place: in front of the face,
#: 45 degrees towards the head's left and 32 above the horizon, so that the near (blue) pair faces
#: the camera and a cut through the head still reads; the target centres the head in the square.
STEP_CAM = {"az": 45, "el": 32, "distance": 455, "target": (13, 9, -26)}
THAL_CENTRE = (2.0, 9.0, 18.0)  # mean of FastSurfer labels 10 and 49 on ernie (RAS mm)
#: The live scene's opening: z = 18 + 0.10 (y - 10), through both thalami and 10 mm above the
#: electrodes; everything above it is removed. Kept side: normal . x + offset >= 0.
_N = np.array([0.0, 0.1, -1.0])
TOP_CUT = ((_N / np.linalg.norm(_N)).tolist(), 17.0 / float(np.linalg.norm(_N)))
#: The brain stops near the foramen magnum: the brain stem below is a stick under the picture.
NECK = ([0.0, 0.0, 1.0], 70.0)
BRAIN_GREY = [0.80, 0.79, 0.77, 1]
#: The montage's cortex opacity. Behind four cortex sheets the far yellow electrodes keep, at 600 px,
#: a mean core colour of about (157, 128, 65), max - min 92, against about 130 through the glass alone;
#: at 0.55 it was 40 and they read as grey (measured 2026-12-16).
MONTAGE_GM = 0.2
#: A scan's planes in 3D: the axial one at the cut's height and the coronal one through the thalami;
#: the cursor's x is outside the head, so the sagittal plane shows nothing. Every scan uses them.
AXIAL_Z = THAL_CENTRE[2]
SCAN_CURSOR = [-110.0, THAL_CENTRE[1], AXIAL_Z]
#: In 3D a scan's plane drops voxels at or below its ``clearBackground`` value; ``scan_in_head`` sets
#: the air to 0 and lifts every voxel inside the head above it, so only the air goes.
CLEAR = 0.0
#: The field's colours: inferno over 0.03..0.17 V/m, hidden below 0.07 with a soft edge (the
#: thalamus simulation's grey-matter mean is 0.065 V/m and its p99.9 0.164 V/m).
FIELD = {"colormap": "inferno", "scale": {"kind": "linear", "lo": 0.03, "hi": 0.17},
         "threshold": {"lo": 0.07, "hi": BIG, "symmetric": False, "mode": "hide", "softEdge": 0.1}}
#: The same on a NIfTI's planes in 3D: ``clearBackground`` drops what is at or below 0.07 V/m, because a
#: volume's ``threshold`` in ``hide`` mode drew no plane at all in a 3D pane (Tetravox 0.9.0).
NIFTI_FIELD = {"colormap": "inferno", "scale": FIELD["scale"], "clearBackground": {"enabled": True, "value": 0.07}}
#: On the cortex this deep montage is weaker than in the brain's core (TI_max on the central surface:
#: p50 0.062, p90 0.086, p99 0.123 V/m), so cortex pictures have their own scale, shared by all.
CORTEX_FIELD = {**FIELD, "scale": {"kind": "linear", "lo": 0.02, "hi": 0.13},
                "threshold": {**FIELD["threshold"], "lo": 0.055}}
#: The see-through scalp's opacity, one value in every picture (and in the films).
GLASS = 0.34
#: Its colour: the skin's, paler and greyer, so that it reads as glass on the dark page.
GLASS_RGB = (0.90, 0.88, 0.86)
#: The thalami coloured by the field over the range inside them (p2..p98 of TI_max at the vertices of
#: ``thalamus_surface``: 0.051..0.149 V/m), so that they are not dark on dark.
OVERLAY_FIELD = {"colormap": "inferno", "scale": {"kind": "linear", "lo": 0.05, "hi": 0.15},
                 "threshold": {"lo": 0, "hi": BIG, "symmetric": False, "mode": "hide", "softEdge": 0}}
#: The target before anything is computed on it: one plain light colour, not a field's.
TARGET_RGB = [0.93, 0.90, 0.84, 1]
#: Electrodes as Tetravox draws them on the skin (``PointsLayer.shape``): the four that carry current
#: are the 12.6 mm stimulation electrode, a cap's positions the EEG electrode.
STIM = {"shape": "stim-electrode", "radiusMm": 6.3, "showLabels": False}
EEG = {"shape": "eeg-electrode", "radiusMm": 4.0, "showLabels": False}
#: The tractogram: deterministic tracking on the head model's tensors, thinned for a 290 px picture.
TRACT_SEEDS = 200_000
TRACT_MIN_MM = 60.0
TRACT_KEEP = 2500


def scan_in_head(src: Path, m2m: Path, work: Path, name: str, frame: int | None = None,
                 inset: int = 0) -> tuple[Path, list]:
    """``src`` on the T1's grid with nothing outside the head; returns the file and its window
    (p1..p99.5 inside).

    A scan on another grid (the raw DWI, 2 mm) is resampled linearly onto the T1's, so that every
    scan has the same outline: the head of SimNIBS's tissues, closed over the nose and mouth and
    filled, so that a plane has no holes, and cut to where the scan has data. Voxels inside are
    lifted just above ``CLEAR``, never brighter than the window's black (a thousandth of its white).
    ``inset`` voxels come off the outline, so that a plane never shows its dark rim through the skin.
    """
    import nibabel as nib
    from nibabel.processing import resample_from_to
    from scipy import ndimage

    t1 = nib.load(str(m2m / "T1.nii.gz"))
    img = nib.load(str(src))
    if frame is not None:
        img = img.slicer[..., frame]
    if img.shape[:3] != t1.shape or not np.allclose(img.affine, t1.affine):
        img = resample_from_to(img, t1, order=1, cval=np.nan)
    data = np.asanyarray(img.dataobj).astype(np.float32).squeeze()
    solid = np.asanyarray(nib.load(str(m2m / "final_tissues.nii.gz")).dataobj).squeeze() > 0
    pad = 14
    closed = ndimage.binary_closing(np.pad(solid, pad), ndimage.generate_binary_structure(3, 1), iterations=12)
    head = closed[pad:-pad, pad:-pad, pad:-pad]
    head = np.stack([ndimage.binary_fill_holes(plane) for plane in head]) & np.isfinite(data)
    data = np.nan_to_num(data)
    lo, hi = (float(v) for v in np.percentile(data[head], (1, 99.5)))
    if inset:
        head = ndimage.binary_erosion(head, iterations=inset)
    out = work / f"{name}.nii.gz"
    if not out.exists():
        lifted = np.where(head, np.maximum(data, 1e-3 * hi), 0).astype(np.float32)
        nib.save(nib.Nifti1Image(lifted, t1.affine), str(out))
    return out, [lo, hi]


def regions_surface(m2m: Path, aseg: Path, work: Path) -> list[Path]:
    """ernie's two central surfaces with FastSurfer's DKT regions as ``.annot`` files beside them.

    A vertex takes the cortical label (1000s left, 2000s right) of its voxel, or of the nearest
    cortical voxel when it falls just outside one. Each region keeps its FreeSurfer colour mixed
    60 % towards grey, so that the atlas stays quieter than a field. Tetravox puts an ``.annot``
    opened with a surface onto the surface of its hemisphere.
    """
    import nibabel as nib
    from scipy import ndimage

    out = [work / f"{h}.{kind}" for h in ("lh", "rh") for kind in ("central.gii", "DKT.annot")]
    if all(p.exists() for p in out):
        return out
    img = nib.load(str(aseg))
    data = np.asanyarray(img.dataobj).astype(int)
    cortex = (data >= 1000) & (data < 3000)
    _, near = ndimage.distance_transform_edt(~cortex, return_indices=True)
    labels = data[tuple(near)]
    lut = {}
    for row in (ROOT / "resources/atlas/FreeSurferColorLUT.txt").read_text().splitlines():
        f = row.split()
        if len(f) >= 5 and f[0].isdigit():
            lut[int(f[0])] = (f[1], np.array([int(v) for v in f[2:5]]))
    for h in ("lh", "rh"):
        surf = nib.load(str(m2m / "surfaces" / f"{h}.central.gii"))
        ijk = np.rint(nib.affines.apply_affine(np.linalg.inv(img.affine), surf.darrays[0].data)).astype(int)
        lab = labels[tuple(ijk.T)]
        ids = sorted(set(lab.tolist()))
        ctab = np.array([[*np.rint(0.4 * lut[i][1] + 0.6 * 158).astype(int), 0] for i in ids])
        nib.save(surf, str(work / f"{h}.central.gii"))
        nib.freesurfer.write_annot(str(work / f"{h}.DKT.annot"), np.searchsorted(ids, lab).astype(np.int32),
                                   ctab, [lut[i][0].encode() for i in ids], fill_ctab=True)
    return out


def tensor_colours(m2m: Path, work: Path, z: float) -> list[Path]:
    """The head model's tensors as a direction-coloured section at height ``z``: red left-right,
    green front-back, blue up-down, the principal eigenvector's world direction scaled by FA (full
    at 0.7), over grey and white matter. Glyphs at every second voxel cannot be read at 290 px.

    The six FSL components are in FSL's voxel frame, which on this left-handed grid is the voxel
    axes, so the affine's columns take an eigenvector to world RAS. The section is a sheet of one
    square per voxel with an ``.annot`` beside it whose regions are the colours, quantised to six
    levels a channel: Tetravox opened this grid's RGB24 NIfTI as a scalar volume.
    """
    import nibabel as nib

    out = [work / "lh.tensors.gii", work / "lh.tensors.annot"]
    if all(p.exists() for p in out):
        return out
    img = nib.load(str(m2m / "DTI_coregT1_tensor.nii.gz"))
    assert np.linalg.det(img.affine[:3, :3]) < 0, "FSL's frame is the voxel frame only on a left-handed grid"
    inv = np.linalg.inv(img.affine)
    axis = int(np.argmax(np.abs(inv[:3, 2])))  # the voxel axis that runs up
    level = int(round((inv @ [0, 0, z, 1])[axis]))
    tissue = np.asanyarray(nib.load(str(m2m / "final_tissues.nii.gz")).dataobj).squeeze()
    take = [slice(None)] * 3
    take[axis] = level
    brain = np.isin(tissue[tuple(take)], (WM, GM))
    comps = np.asanyarray(img.dataobj).astype(np.float32)[tuple(take)][brain]
    xx, xy, xz, yy, yz, zz = comps.T
    evals, evecs = np.linalg.eigh(np.stack([np.stack([xx, xy, xz], -1), np.stack([xy, yy, yz], -1),
                                            np.stack([xz, yz, zz], -1)], -2))
    lam = np.clip(evals, 0, None)
    fa = np.sqrt(1.5 * ((lam - lam.mean(1, keepdims=True)) ** 2).sum(1) / np.maximum((lam ** 2).sum(1), 1e-30))
    axes = img.affine[:3, :3] / np.linalg.norm(img.affine[:3, :3], axis=0)
    rgb = 0.12 + 0.88 * np.abs(evecs[:, :, -1] @ axes.T) * np.clip(fa / 0.7, 0, 1)[:, None]
    code = np.rint(rgb * 5).astype(int)  # six levels a channel
    label = code[:, 0] * 36 + code[:, 1] * 6 + code[:, 2]
    ids = np.unique(label)
    others = [k for k in range(3) if k != axis]
    cells = np.argwhere(brain)
    corners = []
    for du, dv in ((-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)):
        ijk = np.zeros((len(cells), 3))
        ijk[:, axis] = level
        ijk[:, others[0]] = cells[:, 0] + du
        ijk[:, others[1]] = cells[:, 1] + dv
        corners.append(nib.affines.apply_affine(img.affine, ijk))
    verts = np.stack(corners, 1).reshape(-1, 3).astype(np.float32)
    q = np.arange(len(cells))[:, None] * 4
    tris = np.concatenate([q + [0, 1, 2], q + [0, 2, 3]]).astype(np.int32)
    if np.dot(np.cross(verts[1] - verts[0], verts[2] - verts[0]), [0, 0, 1]) < 0:
        tris = tris[:, ::-1]  # face up, towards the camera
    nib.save(nib.GiftiImage(darrays=[
        nib.gifti.GiftiDataArray(verts, intent="NIFTI_INTENT_POINTSET", datatype="NIFTI_TYPE_FLOAT32"),
        nib.gifti.GiftiDataArray(tris, intent="NIFTI_INTENT_TRIANGLE", datatype="NIFTI_TYPE_INT32")]), str(out[0]))
    levels = np.stack([ids // 36, ids // 6 % 6, ids % 6], 1) * 51
    ctab = np.column_stack([levels, np.zeros(len(ids), int)])
    nib.freesurfer.write_annot(str(out[1]), np.repeat(np.searchsorted(ids, label), 4).astype(np.int32), ctab,
                               [f"rgb{int(i)}".encode() for i in ids], fill_ctab=True)
    return out


def tractogram(m2m: Path, work: Path) -> tuple[Path, dict]:
    """A whole-brain tractogram of ernie from the head model's tensors, with DIPY; returns its numbers.

    ``DTI_coregT1_tensor.nii.gz`` holds the six FSL components (xx, xy, xz, yy, yz, zz) on the T1's
    grid, in FSL's voxel frame, which on this grid (determinant < 0) is the voxel axes themselves, the
    frame DIPY tracks in. Each voxel of grey and white matter gives its principal eigenvector and FA.
    DIPY's EuDX getter follows the eigenvectors from ``TRACT_SEEDS`` seeds drawn at random (seed 0)
    in white matter with FA > 0.25, in 0.5 mm steps, turning at most 35 degrees a step, and stops
    where FA falls below 0.2. Streamlines shorter than ``TRACT_MIN_MM`` are dropped and
    ``TRACT_KEEP`` of the rest kept at random, so that the picture stays readable. This is a picture
    of how a tractogram looks in Tetravox, made for the site: the toolbox itself does not track.
    Needs DIPY (not in SimNIBS's Python; any Python with dipy and nibabel can build this group).
    """
    out = work / "tracts-dti.tck"
    numbers_path = work / "tracts-dti.json"
    if out.exists() and numbers_path.exists():
        return out, json.loads(numbers_path.read_text())
    import nibabel as nib
    from dipy.data import default_sphere
    from dipy.direction.peaks import PeaksAndMetrics
    from dipy.reconst.dti import fractional_anisotropy
    from dipy.tracking import utils
    from dipy.tracking.local_tracking import LocalTracking
    from dipy.tracking.stopping_criterion import ThresholdStoppingCriterion
    from dipy.tracking.streamline import Streamlines, length

    img = nib.load(str(m2m / "DTI_coregT1_tensor.nii.gz"))
    assert np.linalg.det(img.affine[:3, :3]) < 0, "FSL's frame is the voxel frame only on a left-handed grid"
    tissue = np.asanyarray(nib.load(str(m2m / "final_tissues.nii.gz")).dataobj).squeeze()
    brain = np.isin(tissue, (WM, GM))
    xx, xy, xz, yy, yz, zz = np.moveaxis(np.asanyarray(img.dataobj).astype(np.float32)[brain], -1, 0)
    evals, evecs = np.linalg.eigh(np.stack([np.stack([xx, xy, xz], -1), np.stack([xy, yy, yz], -1),
                                            np.stack([xz, yz, zz], -1)], -2))
    evals, v1 = np.clip(evals[:, ::-1], 0, None), evecs[:, :, -1]
    fa = np.zeros(brain.shape, np.float32)
    fa[brain] = np.nan_to_num(fractional_anisotropy(evals))
    verts = default_sphere.vertices.astype(np.float32)
    pam = PeaksAndMetrics()
    pam.sphere = default_sphere
    pam.peak_dirs = np.zeros(brain.shape + (1, 3), np.float32)
    pam.peak_dirs[brain, 0] = v1
    pam.peak_values = pam.qa = fa[..., None]
    pam.gfa = fa
    pam.peak_indices = np.full(brain.shape + (1,), -1, np.int32)
    pam.peak_indices[brain, 0] = np.concatenate(
        [np.abs(v1[i:i + 200_000] @ verts.T).argmax(1) for i in range(0, len(v1), 200_000)])
    pam.ang_thr, pam.qa_thr, pam.total_weight = 35.0, 0.2, 0.5
    seeds = utils.seeds_from_mask((tissue == WM) & (fa > 0.25), img.affine, density=1)
    rng = np.random.default_rng(0)
    seeds = seeds[rng.choice(len(seeds), min(len(seeds), TRACT_SEEDS), replace=False)]
    lines = Streamlines(LocalTracking(pam, ThresholdStoppingCriterion(fa, 0.2), seeds, img.affine,
                                      step_size=0.5, return_all=False, random_seed=0))
    mm = np.asarray(list(length(lines)))
    long = np.flatnonzero(mm >= TRACT_MIN_MM)
    keep = np.sort(rng.choice(long, min(len(long), TRACT_KEEP), replace=False))
    nib.streamlines.save(nib.streamlines.Tractogram([lines[i] for i in keep], affine_to_rasmm=np.eye(4)),
                         str(out))
    numbers = {"seeds": int(len(seeds)), "streamlines": int(len(lines)), "long": int(len(long)),
               "kept": int(len(keep)), "kept_length_mm_p50": float(np.median(mm[keep])),
               "dipy": __import__("dipy").__version__}
    numbers_path.write_text(json.dumps(numbers, indent=1) + "\n")
    return out, numbers


def analyzer_figure(args, work: Path, numbers: dict, dest: Path):
    """The Analyzer's histogram for both thalami, redrawn for a 290 px picture.

    The Analyzer runs as the app runs it for a deep target (voxel space, grey matter,
    ``analyze_subcortical`` on FastSurfer's Left- and Right-Thalamus-Proper, ``visualize=True``,
    written to ``<work>/analyzer``), and the arrays it hands ``save_histogram`` are caught on the
    way: the field and voxel volumes of the whole grey matter and of the ROI, and the ROI mean.
    ``save_histogram`` fixes its own colours, size and text (rainbow bars on a 14 x 10 inch page),
    so it cannot be restyled; this draws the same 100 bins as two shares of volume, grey for the
    whole grey matter and the field's orange for the thalami, with both means, on a transparent
    ground in a grey that reads on the dark and the light page.
    """
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    import tit.analyzer.analyzer as analyzer
    from tit.paths import get_path_manager

    caught = {}
    analyzer.save_histogram = lambda **kw: caught.update(kw)
    get_path_manager(str(args.m2m.parents[3]))
    an = analyzer.Analyzer(args.m2m.name.removeprefix("m2m_"), args.sim.name, space="voxel",
                           output_dir=str(work / "analyzer"))
    result = an.analyze_subcortical(args.aseg.name, ["Left-Thalamus-Proper", "Right-Thalamus-Proper"],
                                    visualize=True)
    gm, gm_w = caught["whole_head_values"], caught["whole_head_weights"]
    roi, roi_w = caught["roi_values"], caught["roi_weights"]
    edges = np.histogram_bin_edges(gm, bins=100)
    shares = [np.histogram(v, bins=edges, weights=w)[0] / w.sum() * 100 for v, w in ((gm, gm_w), (roi, roi_w))]
    means = float(np.average(gm, weights=gm_w)), float(caught["roi_mean"])
    ink, data = "#8b919a", "#f98e09"  # a mid grey reads on #16181c and on white; the field's orange
    plt.rcParams.update({"font.family": "sans-serif", "font.size": 20, "text.color": ink,
                         "axes.labelcolor": ink, "xtick.color": ink, "ytick.color": ink})
    fig, ax = plt.subplots(figsize=(6.4, 6.4), dpi=200)
    width = edges[1] - edges[0]
    ax.bar(edges[:-1], shares[0], width=width, align="edge", color=ink, alpha=0.45, linewidth=0)
    ax.bar(edges[:-1], shares[1], width=width, align="edge", color=data, alpha=0.9, linewidth=0)
    top = max(s.max() for s in shares) * 1.25
    for mean, color, label, side in zip(means, (ink, data), ("grey\nmatter", "thalami"), (-1, 1)):
        ax.axvline(mean, color=color, linewidth=2.5)  # each label on the side away from the other
        ax.text(mean + side * 0.004, top * 0.98, f"{label}\n{mean:.2f} V/m", va="top",
                ha="right" if side < 0 else "left", linespacing=1.15, color=color)
    ax.set_ylim(0, top)
    ax.set_xlim(0, 0.2)
    ax.set_xticks([0, 0.1, 0.2], ["0", "0.1", "0.2"])
    ax.set_xlabel("TI_max (V/m)")
    ax.set_ylabel("share of volume (%)")
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(ink)
    fig.subplots_adjust(0.17, 0.15, 0.94, 0.97)
    png = work / "render" / "figures.png"
    png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(png, transparent=True)
    plt.close(fig)
    to_webp(png, dest, size=STEP_SAVED, quality=90, ground=None)
    numbers["figures"] = {"route": "voxel, analyze_subcortical", "gm_voxels": int(gm.size), "roi_voxels": int(roi.size),
                          "gm_mean": means[0], "roi_mean": means[1], "roi_focality": result.roi_focality,
                          "bins": 100}


def scenes(args, work: Path, numbers: dict, want: set[str]) -> dict:
    """``name -> (files, actions)`` for every 3D scene in ``want``; all share STEP_CAM."""
    paths = sim_paths(args.sim)
    tissues = tissue_meshes(args.m2m, work)
    head = args.m2m / f"{args.m2m.name.removeprefix('m2m_')}.msh"
    pairs = [points_geo(work / f"pair{i + 1}.geo", cap_positions(args.m2m, pair))
             for i, pair in enumerate(STUDY_PAIRS)]
    tag = lambda **kw: {"colorMode": "tag", "showColorbar": False, **kw}
    electrodes = [s(layer=b.name, patch={"color": [*rgb, 1], **STIM}) for b, rgb in zip(pairs, PAIR_RGB)]
    scalp = tissues["scalp"]
    glass = lambda opacity, **kw: s(layer=scalp.name, patch=tag(tagStyle=glass_style(opacity), **kw))
    grey = {str(t): {"visible": True, "opacity": 1, "color": BRAIN_GREY} for t in (1, 2, 1001, 1002)}
    faint = lambda o: {str(t): {"visible": True, "opacity": o, "color": BRAIN_GREY} for t in (1, 2, 1001, 1002)}
    faint_brain = lambda o: s(layer=tissues["brain"].name, patch=tag(
        faceMode="both", clip=clip(NECK, caps=False), tagStyle={**tissue_style(), **faint(o)}))
    planes = lambda layer, extra: s(layer=layer, patch={"showIn3D": True, "showColorbar": False, **extra})
    jobs = {}
    windows = numbers.setdefault("scan_windows", {})

    # The scan's three forms on the same two planes: the T1, the T2 (registered to it by charm) and
    # the raw diffusion scan, a diffusion-weighted frame (b = 1000 s/mm^2), resampled from its 2 mm grid.
    if "scan-t1" in want:
        t1, windows["t1"] = scan_in_head(args.m2m / "T1.nii.gz", args.m2m, work, "scan-t1")
        jobs["scan-t1"] = ([t1], [planes(t1.name, window(windows["t1"])), s(cursor=SCAN_CURSOR)])
    if "scan-t2" in want:
        t2, windows["t2"] = scan_in_head(args.m2m / "T2_reg.nii.gz", args.m2m, work, "scan-t2")
        jobs["scan-t2"] = ([t2], [planes(t2.name, window(windows["t2"])), s(cursor=SCAN_CURSOR)])
    if "scan-dwi" in want:
        if not args.dwi:
            sys.exit("scan-dwi needs --dwi (the raw diffusion scan, e.g. org/ernie_dMRI.nii.gz)")
        dwi, windows["dwi"] = scan_in_head(args.dwi, args.m2m, work, "scan-dwi", frame=DWI_FRAME)
        jobs["scan-dwi"] = ([dwi], [planes(dwi.name, window(windows["dwi"])), s(cursor=SCAN_CURSOR)])

    # The head model: the head mesh opened by the live scene's cut, every tissue in section.
    jobs["head"] = ([head], [s(layer=head.name, patch=tag(tagStyle=tissue_style(), faceMode="both",
                                                            clip=clip(TOP_CUT)))])

    # Its regions: FastSurfer's DKT atlas on the cortex, in muted colours, in the see-through head.
    if "regions" in want:
        jobs["regions"] = ([scalp, *regions_surface(args.m2m, args.aseg, work)], [glass(GLASS)])

    # Its caps: every position of the study's cap on the scalp, the cap's own electrode.
    cap = points_geo(work / "net-study.geo", cap_positions(args.m2m, None))
    jobs["caps"] = ([scalp, cap], [s(layer=scalp.name, patch=tag(tagStyle=tissue_style())),
                                   s(layer=cap.name, patch={"color": [*NET_RGB, 1], **EEG})])

    # Its tensors: their principal directions in colour (``tensor_colours``) on the axial plane
    # through the thalami, on the brain cut just below that plane, in the see-through head.
    if "tensors" in want:
        jobs["tensors"] = ([scalp, tissues["brain"], *tensor_colours(args.m2m, work, AXIAL_Z)], [
            glass(GLASS),
            s(layer=tissues["brain"].name, patch=tag(faceMode="both", clip=clip(([0, 0, -1], AXIAL_Z - 1.0), NECK),
                                                     tagStyle={**tissue_style(), **grey})),
        ])

    # Tracts: a tractogram computed for this picture (``tractogram``), coloured by direction.
    if "tracts" in want:
        tck, numbers["tracts"] = tractogram(args.m2m, work)
        jobs["tracts"] = ([scalp, tck], [glass(GLASS), s(layer=tck.name, patch={
            "colorMode": "direction", "lineWidthPx": 1, "showColorbar": False})])

    # The target, as the two searches take it: both thalami, solid, in the see-through head.
    if want & {"target", "overlay"}:
        thal = thalamus_surface(args.aseg, args.sim, work)
        jobs["target"] = ([scalp, tissues["brain"], thal], [
            glass(GLASS), faint_brain(0.05),
            s(layer=thal.name, patch={"colorMode": "solid", "solidColor": TARGET_RGB, "showColorbar": False})])
        # The overlay: the same thalami coloured by TI_max on the field's scale.
        jobs["overlay"] = ([scalp, tissues["brain"], thal], [
            glass(GLASS), faint_brain(0.05),
            s(layer=thal.name, patch={"colorMode": "overlay", "showColorbar": False,
                                      "overlay": {"name": "TI_max", "component": "mag"},
                                      **OVERLAY_FIELD})])

    # The montage: the four electrodes on the see-through head; the far pair sits behind the cortex
    # from any view that shows the face, so the cortex is faint (MONTAGE_GM).
    jobs["montage"] = ([scalp, tissues["gm"], *pairs], [
        glass(GLASS), s(layer=tissues["gm"].name, patch=tag(tagStyle=tissue_style(opacity={GM: MONTAGE_GM}))),
        *electrodes])

    # The field on the mesh: the brain under the same cut, muted grey; TI_max on grey and white
    # matter only, over FIELD's threshold. The field's cut sits 0.4 mm above the grey one's, so the
    # two caps never fight.
    field_tags = tissue_style(visible=(WM, GM), field=(WM, GM))
    jobs["field"] = ([scalp, tissues["brain"], paths["ti"], *pairs], [
        glass(GLASS, clip=clip(TOP_CUT, caps=False)),
        s(layer=tissues["brain"].name, patch=tag(faceMode="both", clip=clip(TOP_CUT, NECK),
                                                 tagStyle={**tissue_style(), **grey})),
        s(layer=paths["ti"].name, patch=tag(
            faceMode="both", field={"source": "elm", "name": "TI_max", "component": "mag"},
            clip=clip((TOP_CUT[0], TOP_CUT[1] + 0.4), NECK), tagStyle=field_tags, **FIELD)),
        *electrodes])

    # The viewer's scene: what Tetravox opens for a simulation, the head model in section under the
    # same cut, the field on grey and white matter, the electrodes on the scalp.
    jobs["viewer"] = ([head, paths["ti"], *pairs], [
        s(layer=head.name, patch=tag(tagStyle=tissue_style(), faceMode="both", clip=clip(TOP_CUT))),
        s(layer=paths["ti"].name, patch=tag(
            faceMode="both", field={"source": "elm", "name": "TI_max", "component": "mag"},
            clip=clip((TOP_CUT[0], TOP_CUT[1] + 0.4), NECK), tagStyle=field_tags, **FIELD)),
        *electrodes])

    # The field on the cortex: the central surface (``three_fields``) in the see-through head.
    if "field-surface" in want:
        from simnibs import mesh_io

        surf = three_fields(args.sim, args.m2m, work)
        # The whole cortex in colour, from its lowest value: a cut-off leaves grey patches that read
        # as holes at 290 px.
        lo = float(np.min(mesh_io.read_msh(str(surf)).field["TI_max"].value))
        whole = {**CORTEX_FIELD, "scale": {**CORTEX_FIELD["scale"], "lo": round(lo, 4)},
                 "threshold": {**CORTEX_FIELD["threshold"], "lo": 0, "softEdge": 0}}
        numbers["cortex_field_whole"] = whole
        cortex = [s(layer=0, patch={"colorMode": "solid", "solidColor": CORTEX_GREY, "showColorbar": False}),
                  s(layer=1, patch={"colorMode": "overlay", "showColorbar": False,
                                    "overlay": {"name": "TI_max", "component": "mag"}, **whole})]
        jobs["field-surface"] = ([surf, surf, scalp, *pairs], [*cortex, glass(GLASS), *electrodes])

    # The field as NIfTI: the grey- and white-matter TI_max volumes the Simulator writes, over the
    # T1, on three planes through the thalami.
    if "field-nifti" in want:
        t1, windows["t1"] = scan_in_head(args.m2m / "T1.nii.gz", args.m2m, work, "scan-t1")
        niftis = [args.sim / "TI" / "niftis" / f"{part}_{args.sim.name}_TI_subject_TI_max.nii.gz"
                  for part in ("grey", "white")]
        jobs["field-nifti"] = ([scalp, t1, *niftis, *pairs], [
            glass(GLASS), planes(t1.name, window(windows["t1"])), *(planes(n.name, NIFTI_FIELD) for n in niftis),
            s(cursor=list(THAL_CENTRE)), *electrodes])
    return jobs


def window(lo_hi) -> dict:
    lo, hi = lo_hi
    return {"scale": {"kind": "linear", "lo": lo, "hi": hi}, "clearBackground": {"enabled": True, "value": CLEAR}}


#: The raw diffusion scan's frame shown: the first diffusion-weighted one (frames 0-3 are b = 0).
DWI_FRAME = 4


SCALES = ROOT / "docs/_data/scales.json"


def field_scale(actions) -> dict | None:
    """The colour scale a job paints its field in, read off its own actions: colormap, lo and hi (V/m)."""
    found = {(p["colormap"], p["scale"]["lo"], p["scale"]["hi"])
             for p in (a.get("patch", {}) for a in actions if a["type"] == "set") if "colormap" in p}
    assert len(found) <= 1, f"one picture, one colour scale: {found}"
    return dict(zip(("colormap", "lo", "hi"), found.pop())) if found else None


def save_scales(entries: dict[str, dict]) -> None:
    """Write ``entries`` (a picture's or a film's name: its colour scale) into docs/_data/scales.json,
    from which the pages draw a colour bar beside it; the other entries stay as they are."""
    doc = {**(json.loads(SCALES.read_text()) if SCALES.exists() else {}), **entries}
    SCALES.write_text("{\n" + ",\n".join(f" {json.dumps(k)}: {json.dumps(v)}" for k, v in doc.items()) + "\n}\n")
    print(f"  -> {SCALES.name}: {', '.join(entries)}")


def pipeline(args, work: Path, numbers: dict, want: set[str]):
    """Render the pipeline's pictures (640 x 640, transparent), each from its scene, one job each."""
    numbers["pipeline"] = {"camera": STEP_CAM, "cut": TOP_CUT, "neck_clip": NECK, "field": FIELD,
                           "cortex_field": CORTEX_FIELD, "field_percentiles_brain_V_per_m": brain_field_stats(args.sim)}
    if "figures" in want:
        analyzer_figure(args, work, numbers, IMGS / "home" / "pipeline" / "figures.webp")
    need = want & set(PIPELINE) - {"figures"}
    scales = {}
    for name, (files, acts) in scenes(args, work, numbers, need).items():
        if name not in need:
            continue
        if scale := field_scale(acts):
            scales[name] = scale
        shots = shot3d(name, STEP_SIZE, STEP_CAM)
        if name == "target":  # the thalami alone, for their outline
            shots += [*(s(layer=f.name, patch={"visible": False}) for f in files[:2]),
                      *shot3d("target-alone", STEP_SIZE, STEP_CAM)]
        pngs = {p.stem: p for p in run_job(name, files, [s(layout="3d-only"), *acts, *shots], work, WINDOW_3D)}
        if "target-alone" in pngs:
            outline(pngs["target"], pngs.pop("target-alone"))
        for png in pngs.values():
            to_webp(png, IMGS / "home" / "pipeline" / f"{png.stem}.webp", size=STEP_SAVED, quality=86,
                    ground=None, max_kb=130)
    if scales:
        save_scales(scales)


def outline(png: Path, alone: Path, px: int = 4) -> None:
    """A dark line ``px`` wide round the silhouette in ``alone``, drawn into ``png``: a light target
    behind light glass then stands on the white page as on the dark one, as an electrode's rim does."""
    from PIL import Image, ImageFilter

    mask = Image.open(alone).getchannel("A").point(lambda a: 255 if a > 128 else 0)
    ring = np.asarray(mask.filter(ImageFilter.MaxFilter(2 * px + 1))) > np.asarray(mask)
    im = np.asarray(Image.open(png).convert("RGBA")).copy()
    im[ring] = (*PAGE_BG, 255)
    Image.fromarray(im).save(png)


# ---------------------------------------------------------------------------
# B. Guide pages
# ---------------------------------------------------------------------------
GUIDE_SIZE = (1200, 900)
GUIDE_WINDOW = (400, 300)  # rendered at 3x


def save_png(png, dest, size=None):
    """On the page colour, as an optimised PNG (a name already in use keeps its format)."""
    from PIL import Image

    im = Image.open(png).convert("RGBA")
    im = Image.alpha_composite(Image.new("RGBA", im.size, (*PAGE_BG, 255)), im).convert("RGB")
    if size and im.size != tuple(size):
        im = im.resize(size, Image.LANCZOS)
    im.save(dest, optimize=True)  # no palette: PIL's median cut bands the colour bar
    print(f"  -> {dest.name} {im.size[0]}x{im.size[1]} {dest.stat().st_size // 1024} KB")


NETS = ("EEG10-20_Okamoto_2004", "ex-search_EEG10-20_Okamoto_2004_net"), ("GSN-HydroCel-256", "ex-search_GSN256_net")
NET_RGB = (0.40, 0.42, 0.45)  # a dark grey: 3:1 against the light skin
#: The ex-search dialog's example buckets (its settings picture): E1+ F3, F7; E1- P3, P7;
#: E2+ F4, F8; E2- P4, P8, on the study's cap.
BUCKETS = ((("F3", "F7"), ("P3", "P7")), (("F4", "F8"), ("P4", "P8")))


def nets(args, work: Path, numbers: dict):
    """Two nets on ernie's scalp, drawn as Tetravox's EEG electrode."""
    scalp = tissue_meshes(args.m2m, work)["scalp"]
    nets = [points_geo(work / f"net-{net}.geo", cap_positions(args.m2m, None, net)) for net, _ in NETS]
    files = [scalp, *nets]
    hide = [s(layer=f.name, patch={"visible": False}) for f in files[1:]]
    acts = [s(layout="3d-only"), s(layer=scalp.name, patch={"colorMode": "tag", "showColorbar": False,
                                                            "tagStyle": tissue_style()})]
    cam = {"az": 25, "el": 30, "distance": 560, "target": (0, 5, -5)}
    for (_, out), f in zip(NETS, nets):
        acts += [*hide, s(layer=f.name, patch={"visible": True, "color": [*NET_RGB, 1], **EEG}),
                 *shot3d(out, GUIDE_SIZE, cam)]
    for png in run_job("nets", files, acts, work, GUIDE_WINDOW):
        save_png(png, IMGS / "ex-search" / f"{png.stem}.png")
    numbers["nets"] = {"camera": cam,
                       "electrodes": {n: len(cap_positions(args.m2m, None, n)) for n, _ in NETS}}


def buckets_map(args, work: Path, numbers: dict):
    """The ex-search buckets as a flat map of the study's cap on ernie, for the paper style of the
    guide's figures (white page, ``figure--paper``).

    Every position of EEG10-10_UI_Jurak_2007 on ernie is projected azimuthal-equidistantly about the
    line from the head's centre (the centre of the sphere fitted to the positions) through Cz: the distance from the centre is the angle from that line,
    the nose (the anterior direction, projected) points up and the head's left is on the left. The
    eight sites of ``BUCKETS`` are large, in the pair colours, named, and each bucket's name stands
    once beside its two sites. The outline is a circle just outside the lowest position, with a nose.
    """
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rows = [r.split(",") for r in (args.m2m / "eeg_positions" / f"{STUDY_NET}.csv").read_text().splitlines()]
    names = [r[-1] for r in rows if r[0] in ("Electrode", "ReferenceElectrode")]
    pos = np.array(cap_positions(args.m2m, names))
    # sphere fit: |p|^2 = 2 p.c + (r^2 - |c|^2), linear in c
    sol = np.linalg.lstsq(np.c_[2 * pos, np.ones(len(pos))], (pos ** 2).sum(1), rcond=None)[0]
    v = pos - sol[:3]
    up = v[names.index("Cz")] / np.linalg.norm(v[names.index("Cz")])
    north = np.array([0.0, 1.0, 0.0]) - up[1] * up
    north /= np.linalg.norm(north)
    east = np.cross(north, up)  # the head's right in RAS
    unit = v / np.linalg.norm(v, axis=1, keepdims=True)
    theta = np.degrees(np.arccos(np.clip(unit @ up, -1, 1)))
    phi = np.arctan2(unit @ east, unit @ north)
    xy = {n: (t * np.sin(f), t * np.cos(f)) for n, t, f in zip(names, theta, phi)}
    ink, quiet = "#16191d", "#9aa1a9"
    fig = _paper_fig(plt, 5, 5)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_aspect("equal")
    ax.set_axis_off()
    head = theta.max() + 8
    ring = np.linspace(0, 2 * np.pi, 361)
    ax.plot(head * np.sin(ring), head * np.cos(ring), color=quiet, lw=0.8)
    ax.plot([-9, 0, 9], [head - 0.6, head + 11, head - 0.6], color=quiet, lw=0.8)  # the nose
    sites = {lab for pair in BUCKETS for b in pair for lab in b}
    rest = [xy[n] for n in names if n not in sites]
    ax.scatter(*zip(*rest), s=9, color=quiet, linewidths=0)
    for k, (pair, rgb) in enumerate(zip(BUCKETS, PAIR_RGB)):
        for sign, bucket in zip("+-", pair):
            pts = np.array([xy[n] for n in bucket])
            ax.scatter(*pts.T, s=170, color=rgb, edgecolors=ink, linewidths=0.7, zorder=3)
            for n, (x, y) in zip(bucket, pts):
                ax.annotate(n, (x, y), xytext=(0, 10), textcoords="offset points", ha="center", va="bottom",
                            fontsize=14, color=ink)
            mid = pts.mean(0)
            out = np.sign(mid[0]) or 1
            ax.annotate(f"E{k + 1}{sign}", (pts[:, 0].min() if out < 0 else pts[:, 0].max(), mid[1]),
                        xytext=(-14 * (out < 0) + 14 * (out > 0), 0), textcoords="offset points",
                        ha="right" if out < 0 else "left", va="center", fontsize=15, color=ink, weight="bold")
    for side, sx in (("L", -1), ("R", 1)):
        ax.text(sx * (head + 11), 0, side, ha="center", va="center", fontsize=15, color=quiet)
    lim = head + 19
    ax.set_xlim(-lim, lim)
    ax.set_ylim(-lim, lim)
    png = work / "render" / "ex-search_buckets.png"
    png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(png, facecolor="white")
    plt.close(fig)
    from PIL import Image

    im = Image.open(png).convert("RGB")
    im = im.resize((1280, round(1280 * im.height / im.width)), Image.LANCZOS)
    dest = IMGS / "ex-search" / "ex-search_buckets.webp"
    im.save(dest, "WEBP", lossless=True, method=6)
    print(f"  -> {dest.name} {im.size} {dest.stat().st_size // 1024} KB")
    numbers["buckets_map"] = {"net": STUDY_NET, "electrodes": len(names), "projection": "azimuthal equidistant about Cz",
                              "max_angle_deg": float(theta.max())}


#: flex-search's skin region margins compared on one head (mm); positive margins add the
#: eye/ear guard, as ``FlexConfig.avoid_landmark_regions`` does by default.
MARGINS = (-20, 0, 20, 40)
SKIN_CAM = {"az": 40, "el": 20, "distance": 460, "target": (0, 10, -12)}
#: viridis over -2..2 puts the region's 1 at 0.75 of the map: a mid green, not a pair colour.
SKIN_REGION = {"colormap": "viridis", "scale": {"kind": "linear", "lo": -2, "hi": 2},
               "threshold": {"lo": 0.5, "hi": BIG, "symmetric": False, "mode": "hide", "softEdge": 0}}


def skin_regions(m2m: Path, work: Path) -> Path:
    """ernie's skin surface with one node field per margin: 1 where an electrode may go.

    The region is the toolbox's own (``tit.opt.flex.skin_visualization``): SimNIBS's upper-head
    mask warped from MNI, its largest component, grown or shrunk by the margin, minus the
    landmark guard for positive margins.
    """
    from simnibs import mesh_io
    from simnibs.utils.file_finder import Templates
    from simnibs.utils.transformations import (
        create_new_connectivity_list_point_mask as filt,
    )
    from simnibs.utils.transformations import subject2mni_coords

    from tit.opt.flex import skin_visualization as sv

    out = work / "skin-regions.msh"
    if out.exists():
        return out
    mesh_path = m2m / f"{m2m.name.removeprefix('m2m_')}.msh"
    mesh = mesh_io.read_msh(str(mesh_path))
    mesh.fn = str(mesh_path)
    mesh = mesh.relabel_internal_air()
    mesh.fn = str(mesh_path)
    skin = mesh.crop_mesh(tags=1005)
    pts, con = skin.nodes.node_coord.copy(), skin.elm.node_number_list[:, :3] - 1
    base = sv._largest_component_mask(
        pts, con, sv._skin_mask_from_mni_volume(skin, mesh, Templates().mni_volume_upper_head_mask,
                                                subject2mni_coords), filt)
    fid = sv._read_fiducials(m2m)
    guard = sv._landmark_guard_mask(pts, fid, sv._make_fiducial_frame(fid))
    skin.nodedata, skin.elmdata = [], []
    for mm in MARGINS:
        mask = sv._apply_margin(pts, con, base, float(mm), filt) if mm else base
        if mm > 0:
            mask = sv._largest_component_mask(pts, con, mask & ~guard, filt)
        skin.add_node_field(mask.astype(float), f"valid_{mm:+d}mm")
    mesh_io.write_msh(skin, str(out))
    return out


def skin(args, work: Path, numbers: dict):
    """The valid skin region at four margins, one camera, as a 2 x 2 figure."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from PIL import Image

    surf = skin_regions(args.m2m, work)
    pngs = []
    for mm in MARGINS:  # a job each: a scene opened with one region keeps its outline under the next
        pngs += run_job(f"skin{mm:+d}", [surf, surf], [
            s(layout="3d-only"),
            s(layer=0, patch={"colorMode": "solid", "solidColor": [*TISSUE_RGB[SCALP], 1],
                              "showColorbar": False}),
            s(layer=1, patch={"colorMode": "overlay", "showColorbar": False, **SKIN_REGION,
                              "overlay": {"name": f"valid_{mm:+d}mm", "component": "mag"}}),
            *shot3d(f"skin{mm:+d}", (800, 600), SKIN_CAM)], work, (400, 300))
    fig, axes = plt.subplots(2, 2, figsize=(12, 9.6), dpi=200, facecolor=[c / 255 for c in PAGE_BG])
    for ax, mm, png in zip(axes.flat, MARGINS, pngs):
        im = Image.open(png).convert("RGBA")
        im = Image.alpha_composite(Image.new("RGBA", im.size, (*PAGE_BG, 255)), im)
        ax.imshow(im)
        ax.set_axis_off()
        guard = ", eyes and ears guarded" if mm > 0 else ""
        ax.set_title(f"margin {mm:+d} mm{guard}".replace("+0 ", "0 "), color="#e6e6e6", fontsize=20, pad=6)
    fig.subplots_adjust(0.01, 0.01, 0.99, 0.95, 0.02, 0.10)
    dest = IMGS / "flex-search" / "valid_skin_region_margins.webp"
    tmp = work / "render" / "valid_skin_region_margins.png"
    fig.savefig(tmp, facecolor=fig.get_facecolor())
    plt.close(fig)
    Image.open(tmp).convert("RGB").save(dest, "WEBP", quality=90, method=6)
    print(f"  -> {dest.name} {dest.stat().st_size // 1024} KB")
    numbers["skin"] = {"margins_mm": MARGINS, "camera": SKIN_CAM}


#: One point of an mTI field, every channel along x (V/m): pair 1 = channels 1-2, pair 2 = 3-4.
MTI_AXIS = (0.5, 0.5, 0.3, 0.7)
MTI_CARRIERS = ((5000, 5010), (7000, 7010))  # Hz; both pairs beat at 10 Hz
#: Four channel vectors at one point for the 3D figure (V/m), pairs in tit.calc's order.
MTI_VECTORS = ((0.6, 0.05, 0.0), (0.4, -0.05, -0.05), (0.15, 0.35, 0.30), (0.3, -0.1, 0.0))
#: Pair colours on white paper: pair 1 blue, pair 2 the yellow darkened to read on white.
PAPER_PAIR = ("#0d73ff", "#c9a200")


def _paper_fig(plt, w, h):
    plt.rcParams.update({"font.size": 10, "axes.titlesize": 10.5, "axes.labelsize": 10,
                         "legend.fontsize": 9, "axes.spines.top": False, "axes.spines.right": False})
    return plt.figure(figsize=(w, h), dpi=2400 / w)


def mti(work: Path, numbers: dict):
    """The two mTI figures of the field-definitions page, every number from tit.calc."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    from tit import calc

    out = IMGS / "mti"
    x = np.array([[1.0, 0, 0]])
    ch = [np.array([[a, 0, 0]]) for a in MTI_AXIS]
    md1, md2 = (float(calc.envelope(ch[k:k + 2], x)[0]) for k in (0, 2))
    joint = float(calc.envelope(ch, x)[0])
    peak = float(calc.hf_peak(ch)[0])
    rms = float(np.sqrt(calc.hf_power(ch)[0]))

    t = np.linspace(0, 0.1, 40001)
    beat = np.cos(2 * np.pi * 10 * t)
    carrier = [a * np.cos(2 * np.pi * f * t)
               for a, f in zip(MTI_AXIS, [f for pair in MTI_CARRIERS for f in pair])]
    a, b, c, d = MTI_AXIS
    # Amplitude envelope sqrt(2 p(t)), p = P + Q cos(2 pi df t) (field-definitions, mTI details);
    # its swing must be what tit.calc.envelope gives.
    env1 = np.sqrt(a * a + b * b + 2 * a * b * beat)
    env2 = np.sqrt(c * c + d * d + 2 * c * d * beat)
    envj = np.sqrt(env1 ** 2 + env2 ** 2)
    for env, md in ((env1, md1), (env2, md2), (envj, joint)):
        assert abs(env.max() - env.min() - md) < 1e-3, (env.max() - env.min(), md)

    fig = _paper_fig(plt, 7, 7.6)
    axes = fig.subplots(3, 1, sharex=True)
    panels = (
        (axes[0], carrier[0] + carrier[1], env1, PAPER_PAIR[0],
         f"Pair 1 alone: {a} + {b} V/m at 5000 and 5010 Hz, envelope amplitude {md1:.2f} V/m"),
        (axes[1], carrier[2] + carrier[3], env2, PAPER_PAIR[1],
         f"Pair 2 alone: {c} + {d} V/m at 7000 and 7010 Hz, envelope amplitude {md2:.2f} V/m"),
        (axes[2], sum(carrier), envj, "black",
         f"Both pairs: joint envelope amplitude {joint:.2f} V/m, not {md1:.2f} + {md2:.2f}"),
    )
    for ax, sig, env, col, title in panels:
        ax.plot(t, sig, color="0.72", lw=0.3, rasterized=True)
        ax.plot(t, env, color=col, lw=2, label="envelope")
        ax.plot(t, -env, color=col, lw=2)
        ax.set_title(title, loc="left")
        ax.set_ylabel("field (V/m)")
        ax.margins(x=0)
    ax = axes[2]
    ax.axhline(peak, color="0.3", ls="--", lw=1.2, label=f"hf_peak = {peak:.2f} V/m")
    ax.axhline(rms, color="#b4005a", ls=":", lw=1.8, label=f"hf_rms = {rms:.2f} V/m")
    ax.plot(t, env1 + env2, color="0.45", ls=(0, (1, 1.5)), lw=1.2,
            label="sum of pair envelopes (not physical)")
    ax.set_ylim(-2.15, 2.15)
    ax.legend(loc="upper center", ncol=2, frameon=False, bbox_to_anchor=(0.5, -0.24))
    for ax in axes[:2]:
        ax.set_ylim(-1.15, 1.15)
    axes[2].set_xlabel("time (s)", labelpad=1)
    fig.tight_layout(h_pad=0.8)
    save_png_fig(fig, out / "mti_envelope_time.png")

    vec = [np.array([v]) for v in MTI_VECTORS]
    top, n_best = calc.envelope_max(vec, return_direction=True)
    top, n_best = float(top[0]), n_best[0]
    avg = float(calc.envelope_mean(vec)[0])
    th, ph = np.meshgrid(np.linspace(0, np.pi, 121), np.linspace(0, 2 * np.pi, 241))
    dirs = np.stack([np.sin(th) * np.cos(ph), np.sin(th) * np.sin(ph), np.cos(th)], -1)
    r = calc.envelope([np.broadcast_to(v, (dirs[..., 0].size, 3)) for v in vec],
                      dirs.reshape(-1, 3)).reshape(th.shape)
    assert r.max() <= top + 1e-6, (r.max(), top)

    fig = _paper_fig(plt, 8, 4.8)
    lim = 0.75
    ax = fig.add_subplot(1, 2, 1, projection="3d")
    for k, v in enumerate(MTI_VECTORS):
        col = PAPER_PAIR[k // 2]
        ax.quiver(0, 0, 0, *v, color=col, lw=2.4 if k % 2 == 0 else 1.6, arrow_length_ratio=0.12,
                  linestyle="-" if k % 2 == 0 else (0, (3, 1.5)),
                  label=f"pair {k // 2 + 1}, channel {k + 1}")
    ax.plot(*np.outer([-lim, lim], n_best).T, color="0.3", ls="--", lw=1, label="best direction")
    ax.set_title("Four channel fields at one point")
    fig.legend(loc="lower left", bbox_to_anchor=(0.03, 0.0), ncol=3, frameon=False, fontsize=8.5)
    ax2 = fig.add_subplot(1, 2, 2, projection="3d")
    cmap = plt.get_cmap("plasma")
    ax2.plot_surface(*(dirs * r[..., None]).transpose(2, 0, 1), facecolors=cmap(r / top),
                     rstride=2, cstride=2, linewidth=0, antialiased=False, shade=False)
    ax2.plot(*np.outer([top, 1.35 * lim], n_best).T, color="black", lw=1.6)
    ax2.plot(*np.outer([-1.35 * lim, -top], n_best).T, color="black", lw=1.6)
    ax2.set_title(f"Envelope amplitude per direction\nmTI_max = {top:.2f} V/m along the line, TI_avg = {avg:.2f} V/m")
    for a3 in (ax, ax2):
        a3.set(xlim=(-lim, lim), ylim=(-lim, lim), zlim=(-lim, lim), xlabel="x", ylabel="y", zlabel="z")
        a3.set_box_aspect((1, 1, 1))
        a3.view_init(elev=22, azim=-60)
        a3.tick_params(labelsize=7.5, pad=0)
        for axis in (a3.xaxis, a3.yaxis, a3.zaxis):
            axis.set_major_locator(matplotlib.ticker.MultipleLocator(0.5))
    sm = matplotlib.cm.ScalarMappable(cmap=cmap, norm=matplotlib.colors.Normalize(0, top))
    fig.colorbar(sm, ax=ax2, shrink=0.6, pad=0.12, label="envelope amplitude (V/m)")
    fig.subplots_adjust(0.0, 0.14, 0.95, 0.9, 0.05)
    save_png_fig(fig, out / "mti_envelope_3d.png")
    numbers["mti"] = {"pair_md": [md1, md2], "joint_md": joint, "hf_peak": peak, "hf_rms": rms,
                      "sum_of_pair_md": md1 + md2, "3d_mTI_max": top, "3d_TI_avg": avg,
                      "3d_best_direction": n_best.tolist()}


def save_png_fig(fig, dest: Path) -> None:
    """Write a figure as an optimised PNG, no wider than 2400 px."""
    import matplotlib.pyplot as plt
    from PIL import Image

    fig.savefig(dest, facecolor="white")
    plt.close(fig)
    im = Image.open(dest)
    if im.width > 2400:
        im = im.resize((2400, round(im.height * 2400 / im.width)), Image.LANCZOS)
    im.convert("RGB").save(dest, optimize=True)
    print(f"  -> {dest.name} {im.size} {dest.stat().st_size // 1024} KB")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--m2m", type=Path, required=True)
    ap.add_argument("--sim", type=Path, required=True)
    ap.add_argument("--aseg", type=Path, required=True)
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--dwi", type=Path, help="the raw diffusion scan (scan-dwi only)")
    ap.add_argument("only", nargs="*", help="pictures or groups to build (default: all): numbers, pipeline, "
                                            "scan-t1, ...")
    args = ap.parse_args()
    args.work.mkdir(parents=True, exist_ok=True)
    numbers_path = args.work / "numbers.json"
    numbers = json.loads(numbers_path.read_text()) if numbers_path.exists() else {}
    want = set(args.only) or {"numbers", "pipeline", "nets", "buckets", "skin", "mti"}
    if "pipeline" in want:
        want |= set(PIPELINE)
    if "tractogram" in want:  # DIPY only: the one step SimNIBS's Python cannot run
        numbers["tracts"] = tractogram(args.m2m, args.work)[1]
    if "numbers" in want:
        numbers["study"] = study_numbers(args.m2m, args.sim, args.aseg)
    if want & set(PIPELINE):
        pipeline(args, args.work, numbers, want)
    if "nets" in want:
        nets(args, args.work, numbers)
    if "buckets" in want:
        buckets_map(args, args.work, numbers)
    if "skin" in want:
        skin(args, args.work, numbers)
    if "mti" in want:
        mti(args.work, numbers)
    numbers_path.write_text(json.dumps(numbers, indent=1) + "\n")
    print(json.dumps(numbers, indent=1))


if __name__ == "__main__":
    main()
