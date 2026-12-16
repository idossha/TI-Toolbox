#!/usr/bin/env python3
"""Build the website's rendered pictures: the pipeline's steps and the guide pages' field figures.

Every picture is drawn by Tetravox from a JSON job, without a window (``--job``), on ernie, so the
set has one look: one T1 window, one colour per tissue, blue and yellow for the two pairs, fields
in inferno. Run it with SimNIBS's Python (it reads and writes meshes with ``simnibs.mesh_io`` and
takes every envelope from ``tit.calc``)::

    export TETRAVOX_APP=/Applications/Tetravox.app/Contents/MacOS/Tetravox
    simnibs_python dev/build_site_pictures.py \\
        --m2m  <project>/derivatives/SimNIBS/sub-ernie/m2m_ernie \\
        --sim  <project>/derivatives/SimNIBS/sub-ernie/Simulations/Thalamus \\
        --aseg <project>/derivatives/fastsurfer/sub-ernie/mri/aparc.DKTatlas+aseg.deep.nii.gz \\
        --work /tmp/site-pictures  [group or picture ...]

Groups: ``numbers`` (the study numbers, no pictures), ``steps`` (or one of ``step-scan`` ...
``step-cortex``), ``flex`` (the three flex-search field pictures), ``nets`` (the two net pictures and
the buckets), ``skin`` (the skin-region margins), ``mti`` (the two drawn mTI figures, plain
numbers only). No argument builds them all. The site's set was built from the app study
``ti-study`` with the Thalamus simulation, ``TETRAVOX_APP`` set as above, and SimNIBS 4.6::

    ~/Applications/SimNIBS-4.6/bin/simnibs_python dev/build_site_pictures.py \\
        --m2m  ti-study/derivatives/SimNIBS/sub-ernie/m2m_ernie \\
        --sim  ti-study/derivatives/SimNIBS/sub-ernie/Simulations/Thalamus \\
        --aseg ti-study/derivatives/fastsurfer/sub-ernie/mri/aparc.DKTatlas+aseg.deep.nii.gz \\
        --work /tmp/site-pictures

``--sim`` is a TI-Toolbox simulation of the home page's study (EEG10-10_UI_Jurak_2007, FT7-P7 and
FT8-P8, 1 mA each); ``--aseg`` is the FastSurfer segmentation, whose labels 10 and 49 are the left
and right thalamus. Nothing is written to the project: derived meshes go to ``--work``, pictures
to ``docs/assets/imgs``. The numbers each picture was staged with (brightness window, field
threshold, colour range) are printed and written to ``<work>/numbers.json``.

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
#: ernie's T1: white-matter median 19,795 and p99 24,827, so the window keeps white matter grey;
#: ``clearBackground`` drops the air below it, so a slice plane in 3D is the head, not a square.
T1_WINDOW = {
    "scale": {"kind": "linear", "lo": 1500, "hi": 24800},
    "clearBackground": {"enabled": True, "value": 1500},
}
#: One muted colour per SimNIBS tissue, so that a field is the only saturated thing.
TISSUE_RGB = {
    1: (0.95, 0.94, 0.91),  # white matter
    2: (0.64, 0.60, 0.62),  # grey matter
    3: (0.45, 0.63, 0.80),  # CSF
    5: (0.82, 0.64, 0.55),  # scalp
    6: (0.92, 0.92, 0.94),  # eyes
    7: (0.87, 0.80, 0.62),  # compact bone
    8: (0.74, 0.60, 0.46),  # spongy bone
    9: (0.60, 0.16, 0.18),  # blood
    10: (0.66, 0.36, 0.32),  # muscle
}
WM, GM, CSF, SCALP, EYES, COMPACT, SPONGY, BLOOD, MUSCLE = 1, 2, 3, 5, 6, 7, 8, 9, 10
#: The two TI pairs: blue and yellow, the pair that survives colour blindness.
PAIR_RGB = ((0.05, 0.45, 1.0), (1.0, 0.85, 0.0))
CORTEX_GREY = [0.80, 0.79, 0.77, 1]
PAGE_BG = (0x16, 0x18, 0x1C)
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


def run_job(name, files, actions, work, window=(400, 300)):
    """Write ``<work>/jobs/<name>.json``, run it hidden, return the PNGs it wrote."""
    jobs = work / "jobs"
    out = work / "render"
    jobs.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    doc = {"version": 1, "scene": {"files": [str(f) for f in files], "preset": "plain"},
           "window": {"width": window[0], "height": window[1]}, "actions": actions}
    path = jobs / f"{name}.json"
    path.write_text(json.dumps(doc, indent=1) + "\n")
    app = os.environ.get("TETRAVOX_APP")
    if not app:
        sys.exit("TETRAVOX_APP is unset (point it at the Tetravox executable)")
    cmd = [app, *shlex.split(os.environ.get("TETRAVOX_APP_ARGS", "")), "--job", str(path),
           "--out", str(out), "--quiet"]
    print(f"[job] {name}", flush=True)
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=1800, check=False)
    res_path = out / "job-result.json"
    res = json.loads(res_path.read_text()) if res_path.exists() else {}
    if proc.returncode != 0 or not res.get("ok"):
        print(proc.stdout[-3000:], proc.stderr[-3000:], sep="\n")
        sys.exit(f"job {name} failed: {res.get('errors')}")
    for w in res.get("warnings", []):
        print(f"  [warn] {w}")
    for stray in out.glob("_camera*.png"):
        stray.unlink()
    files = [f for o in res.get("outputs", []) for f in o.get("files", [])]
    return [out / f for f in files if not Path(f).name.startswith("_")]


def to_webp(png, dest, size=None, quality=90, ground=PAGE_BG):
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
    print(f"  -> {dest.relative_to(ROOT)} {im.size[0]}x{im.size[1]} {dest.stat().st_size // 1024} KB")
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
# A. The pipeline (docs/_data/pipeline.yml): one head, one study, a picture for each part
# ---------------------------------------------------------------------------
STEPS = ("step-scan", "step-head", "step-flex", "step-ex", "step-electrodes", "step-field", "step-target",
         "step-cortex")
STEP_SIZE = (1200, 1200)
STEP_WINDOW = (300, 300)  # rendered at 4x
STEP_SAVED = (640, 640)  # shown at 290 px or less
#: The home page's live scene's camera, so that the pictures continue it: in front of the face, 25
#: degrees towards the head's left, 46 degrees above the horizon. The left pair (blue) faces it.
STEP_CAM = {"az": 25, "el": 46, "distance": 455, "target": (4, 0, -26)}
#: The scan from the left, level: a side view is what everyone knows an MRI by.
SCAN_CAM = {"az": 90, "el": 0, "distance": 430, "target": (2, 19, 4)}
THAL_CENTRE = (2.0, 9.0, 18.0)  # mean of FastSurfer labels 10 and 49 on ernie (RAS mm)
#: The live scene's opening: z = 18 + 0.10 (y - 10), through both thalami and 10 mm above the
#: electrodes; everything above it is removed. Kept side: normal . x + offset >= 0.
_N = np.array([0.0, 0.1, -1.0])
TOP_CUT = ((_N / np.linalg.norm(_N)).tolist(), 17.0 / float(np.linalg.norm(_N)))
#: The brain stops near the foramen magnum: the brain stem below is a stick under the picture.
NECK = ([0.0, 0.0, 1.0], 70.0)
BRAIN_GREY = [0.50, 0.49, 0.48, 1]
#: In 3D the scan's plane drops voxels below this, which is how the air around the head goes.
T1_CLEAR = 1500
#: The field's colours: inferno over 0.03..0.17 V/m, hidden below 0.07 with a soft edge (the
#: thalamus simulation's grey-matter mean is 0.065 V/m and its p99.9 0.164 V/m).
FIELD = {"colormap": "inferno", "scale": {"kind": "linear", "lo": 0.03, "hi": 0.17},
         "threshold": {"lo": 0.07, "hi": BIG, "symmetric": False, "mode": "hide", "softEdge": 0.1}}
#: On the cortex this deep montage is weaker than in the brain's core (TI_max on the central surface:
#: p50 0.062, p90 0.086, p99 0.123 V/m), so cortex pictures have their own scale, shared by all.
CORTEX_FIELD = {**FIELD, "scale": {"kind": "linear", "lo": 0.02, "hi": 0.13},
                "threshold": {**FIELD["threshold"], "lo": 0.055}}


def scan_without_air(m2m: Path, work: Path) -> Path:
    """The T1 with nothing outside the head, and what is dark inside it (bone, airways) kept dark.

    The head is SimNIBS's own segmentation, closed over the nose and mouth and filled, so that the
    picture has an outline and no holes on a white page. Voxels inside are never made brighter than
    the window's black.
    """
    import nibabel as nib
    from scipy import ndimage

    out = work / "scan-without-air.nii.gz"
    if out.exists():
        return out
    t1 = nib.load(str(m2m / "T1.nii.gz"))
    tissues = np.asanyarray(nib.load(str(m2m / "final_tissues.nii.gz")).dataobj).squeeze() > 0
    pad = 14
    closed = ndimage.binary_closing(np.pad(tissues, pad), ndimage.generate_binary_structure(3, 1), iterations=12)
    head = closed[pad:-pad, pad:-pad, pad:-pad]
    head = np.stack([ndimage.binary_fill_holes(plane) for plane in head])
    data = np.asanyarray(t1.dataobj).astype(np.float32)
    data = np.where(head, np.maximum(data, T1_CLEAR + 1), 0)
    nib.save(nib.Nifti1Image(data, t1.affine), str(out))
    return out


def steps(args, work: Path, numbers: dict, want: set[str]):
    paths = sim_paths(args.sim)
    tissues = tissue_meshes(args.m2m, work)
    head = args.m2m / f"{args.m2m.name.removeprefix('m2m_')}.msh"
    balls = [points_geo(work / f"pair{i + 1}.geo", cap_positions(args.m2m, pair))
             for i, pair in enumerate(STUDY_PAIRS)]
    cam = STEP_CAM
    tag = lambda **kw: {"colorMode": "tag", "showColorbar": False, **kw}
    ball_patches = [s(layer=b.name, patch={"color": [*rgb, 1], "radiusMm": 7.0, "showLabels": False})
                    for b, rgb in zip(balls, PAIR_RGB)]
    glass = lambda opacity, **kw: s(layer=tissues["scalp"].name, patch=tag(
        tagStyle=tissue_style(opacity={SCALP: opacity}), **kw))
    grey = {str(t): {"visible": True, "opacity": 1, "color": BRAIN_GREY} for t in (1, 2, 1001, 1002)}
    close = {**cam, "distance": 330, "target": [-3.0, 2.0, 2.0]}
    numbers["steps"] = {
        "camera": cam, "camera_scan": SCAN_CAM, "camera_target": close, "t1_window": T1_WINDOW["scale"],
        "t1_clear": T1_CLEAR, "cut": TOP_CUT, "neck_clip": NECK, "field": FIELD, "cortex_field": CORTEX_FIELD,
        "field_percentiles_brain_V_per_m": brain_field_stats(args.sim),
    }
    jobs = {}

    # The scan: the T1's sagittal plane beside the midline; the cursor's y and z are outside the
    # head, so the other two planes show nothing.
    if "step-scan" in want:
        scan = scan_without_air(args.m2m, work)
        jobs["step-scan"] = ([scan], [
            s(layer=scan.name, patch={"showIn3D": True, "showColorbar": False, **T1_WINDOW}),
            s(cursor=[THAL_CENTRE[0], 118.0, 118.0])], SCAN_CAM)

    # The head model: the head mesh opened by the live scene's cut, every tissue in section.
    jobs["step-head"] = ([head], [
        s(layer=head.name, patch=tag(tagStyle=tissue_style(), faceMode="both", clip=clip(TOP_CUT)))],
        cam)

    # Flex search: where it may place an electrode on this head, with no margin.
    if "step-flex" in want:
        skin_mesh = skin_regions(args.m2m, work)
        jobs["step-flex"] = ([skin_mesh, skin_mesh], [
            s(layer=0, patch={"colorMode": "solid", "solidColor": [*TISSUE_RGB[SCALP], 1], "showColorbar": False}),
            s(layer=1, patch={"colorMode": "overlay", "showColorbar": False,
                              "overlay": {"name": "valid_+0mm", "component": "mag"}, **SKIN_REGION})], cam)

    # Ex search: every position of the study's cap, the two pairs among them.
    cap = points_geo(work / "net-study.geo", cap_positions(args.m2m, None))
    jobs["step-ex"] = ([tissues["scalp"], cap, *balls], [
        s(layer=tissues["scalp"].name, patch=tag(tagStyle=tissue_style())),
        s(layer=cap.name, patch={"color": [*NET_RGB, 1], "radiusMm": 5.0, "showLabels": False}),
        *ball_patches], cam)

    # The electrodes: four balls on the scalp in their pair's colour; the cortex under a
    # translucent scalp is itself translucent, because P8 sits behind it from any view that
    # shows the face (a ray test against the grey-matter surface).
    jobs["step-electrodes"] = ([tissues["scalp"], tissues["gm"], *balls], [
        glass(0.25), s(layer=tissues["gm"].name, patch=tag(tagStyle=tissue_style(opacity={GM: 0.55}))),
        *ball_patches], cam)

    # The field: the brain under the same cut, muted grey; TI_max on grey and white matter only,
    # over FIELD's threshold. The field's cut sits 0.4 mm above the grey one's, so the two caps
    # never fight.
    field_tags = tissue_style(visible=(WM, GM), field=(WM, GM))
    jobs["step-field"] = ([tissues["scalp"], tissues["brain"], paths["ti"], *balls], [
        glass(0.14, clip=clip(TOP_CUT, caps=False)),
        s(layer=tissues["brain"].name, patch=tag(faceMode="both", clip=clip(TOP_CUT, NECK),
                                                 tagStyle={**tissue_style(), **grey})),
        s(layer=paths["ti"].name, patch=tag(
            faceMode="both", field={"source": "elm", "name": "TI_max", "component": "mag"},
            clip=clip((TOP_CUT[0], TOP_CUT[1] + 0.4), NECK), tagStyle=field_tags, **FIELD)),
        *ball_patches], cam)

    # The target: both thalami as objects coloured by TI_max on the same scale, standing out of
    # the faint cut brain; the same direction, closer.
    if "step-target" in want:
        thal = thalamus_surface(args.aseg, args.sim, work)
        faint = {str(t): {"visible": True, "opacity": 0.15, "color": BRAIN_GREY} for t in (1, 2, 1001, 1002)}
        jobs["step-target"] = ([tissues["brain"], thal], [
            s(layer=tissues["brain"].name, patch=tag(faceMode="both", clip=clip(TOP_CUT, NECK, caps=False),
                                                     tagStyle={**tissue_style(), **faint})),
            s(layer=thal.name, patch={"colorMode": "overlay", "showColorbar": False,
                                      "overlay": {"name": "TI_max", "component": "mag"},
                                      **FIELD, "threshold": {**FIELD["threshold"], "lo": 0}})],
            close)

    # The viewer: head, electrodes and the field on the whole cortex in one scene.
    if "step-cortex" in want:
        surf = three_fields(args.sim, args.m2m, work)
        jobs["step-cortex"] = ([surf, surf, tissues["scalp"], *balls], [
            s(layer=0, patch={"colorMode": "solid", "solidColor": CORTEX_GREY, "showColorbar": False}),
            s(layer=1, patch={"colorMode": "overlay", "showColorbar": False,
                              "overlay": {"name": "TI_max", "component": "mag"}, **CORTEX_FIELD}),
            glass(0.16), *ball_patches], cam)

    for name, (files, acts, view) in jobs.items():
        if name in want:
            png = run_job(name, files, [s(layout="3d-only"), *acts, *shot3d(name, STEP_SIZE, view)], work,
                          STEP_WINDOW)
            to_webp(png[0], IMGS / "home" / f"{name}.webp", size=STEP_SAVED, quality=86, ground=None)


# ---------------------------------------------------------------------------
# B. Guide pages
# ---------------------------------------------------------------------------
GUIDE_SIZE = (1200, 900)
GUIDE_WINDOW = (400, 300)  # rendered at 3x
#: The left hemisphere from the left and a little in front, 15 degrees up: the study's fields lie
#: under the temporal electrodes.
CORTEX_CAM = {"az": 75, "el": 15, "distance": 300, "target": (0, -5, 10)}
FLEX_FIELDS = {"TI_max": "flex-search_max_TI_field", "TI_normal": "flex-search_Normal_field",
               "TI_tangential": "flex-search_tangent_field"}


def save_png(png, dest, size=None):
    """On the page colour, as an optimised PNG (a name already in use keeps its format)."""
    from PIL import Image

    im = Image.open(png).convert("RGBA")
    im = Image.alpha_composite(Image.new("RGBA", im.size, (*PAGE_BG, 255)), im).convert("RGB")
    if size and im.size != tuple(size):
        im = im.resize(size, Image.LANCZOS)
    im.save(dest, optimize=True)  # no palette: PIL's median cut bands the colour bar
    print(f"  -> {dest.relative_to(ROOT)} {im.size[0]}x{im.size[1]} {dest.stat().st_size // 1024} KB")


def flex_fields(args, work: Path, numbers: dict):
    """The three post-processing fields of flex-search on one montage, one camera, one scale."""
    surf = three_fields(args.sim, args.m2m, work)
    # The surface is opened twice: grey underneath, the field over it (layers 0 and 1).
    acts = [s(layout="3d-only"),
            s(layer=0, patch={"colorMode": "solid", "solidColor": CORTEX_GREY, "showColorbar": False}),
            s(layer=1, patch={"colorMode": "overlay", "showColorbar": True,
                              "overlay": {"name": "TI_max", "component": "mag"}, **CORTEX_FIELD})]
    for name, out in FLEX_FIELDS.items():
        acts += [s(layer=1, patch={"overlay": {"name": name, "component": "mag"}, **CORTEX_FIELD}),
                 *shot3d(out, GUIDE_SIZE, CORTEX_CAM, include={**NO_CHROME, "colorbar": True})]
    pngs = run_job("flex-fields", [surf, surf], acts, work, GUIDE_WINDOW)
    for png in pngs:
        save_png(png, IMGS / "flex-search" / f"{png.stem}.png")
    numbers["flex_fields"] = {"camera": CORTEX_CAM, "field": CORTEX_FIELD, "surface": surf.name}


NETS = {"EEG10-20_Okamoto_2004": ("ex-search_EEG10-20_Okamoto_2004_net", 6.0),
        "GSN-HydroCel-256": ("ex-search_GSN256_net", 3.5)}
NET_RGB = (0.93, 0.93, 0.95)
#: The ex-search dialog's example buckets (its settings picture): E1+ F3, F7; E1- P3, P7;
#: E2+ F4, F8; E2- P4, P8, on the study's cap.
BUCKETS = ((("F3", "F7"), ("P3", "P7")), (("F4", "F8"), ("P4", "P8")))


def nets(args, work: Path, numbers: dict):
    """Two nets on ernie's scalp, and the search's candidate sites, from the steps' camera."""
    scalp = tissue_meshes(args.m2m, work)["scalp"]
    files = [scalp]
    for net in NETS:
        files.append(points_geo(work / f"net-{net}.geo", cap_positions(args.m2m, None, net)))
    cap = points_geo(work / "net-study.geo", cap_positions(args.m2m, None))
    cand = [points_geo(work / f"buckets-pair{i + 1}.geo",
                       cap_positions(args.m2m, [lab for b in pair for lab in b]))
            for i, pair in enumerate(BUCKETS)]
    files += [cap, *cand]
    hide = [s(layer=f.name, patch={"visible": False}) for f in files[1:]]
    acts = [s(layout="3d-only"), s(layer=scalp.name, patch={"colorMode": "tag", "showColorbar": False,
                                                            "tagStyle": tissue_style()})]
    cam = {"az": 25, "el": 30, "distance": 560, "target": (0, 5, -5)}
    top = {"az": 0, "el": 85, "distance": 480, "target": (0, 5, 20)}  # all four buckets in view
    for (net, (out, r)), f in zip(NETS.items(), files[1:]):
        acts += [*hide, s(layer=f.name, patch={"visible": True, "color": [*NET_RGB, 1],
                                               "radiusMm": r, "showLabels": False}),
                 *shot3d(out, GUIDE_SIZE, cam)]
    acts += [*hide, s(layer=cap.name, patch={"visible": True, "color": [*NET_RGB, 1], "radiusMm": 3.0,
                                             "showLabels": False}),
             *(s(layer=c.name, patch={"visible": True, "color": [*rgb, 1], "radiusMm": 7.0,
                                      "showLabels": False}) for c, rgb in zip(cand, PAIR_RGB)),
             *shot3d("ex-search_buckets", GUIDE_SIZE, top)]
    for png in run_job("nets", files, acts, work, GUIDE_WINDOW):
        if png.stem == "ex-search_buckets":
            to_webp(png, IMGS / "ex-search" / "ex-search_buckets.webp")
        else:
            save_png(png, IMGS / "ex-search" / f"{png.stem}.png")
    numbers["nets"] = {"camera": cam, "camera_buckets": top, "electrodes": {n: len(cap_positions(args.m2m, None, n)) for n in NETS},
                       "buckets": BUCKETS}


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
    acts = [s(layout="3d-only"),
            s(layer=0, patch={"colorMode": "solid", "solidColor": [*TISSUE_RGB[SCALP], 1],
                              "showColorbar": False}),
            s(layer=1, patch={"showColorbar": False})]
    for mm in MARGINS:
        name = f"valid_{mm:+d}mm"
        acts += [s(layer=1, patch={"colorMode": "overlay", "overlay": {"name": name, "component": "mag"},
                                   **SKIN_REGION}),
                 *shot3d(f"skin{mm:+d}", (800, 600), SKIN_CAM)]
    pngs = run_job("skin", [surf, surf], acts, work, (400, 300))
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
    print(f"  -> {dest.relative_to(ROOT)} {dest.stat().st_size // 1024} KB")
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
    print(f"  -> {dest.relative_to(ROOT)} {im.size} {dest.stat().st_size // 1024} KB")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--m2m", type=Path, required=True)
    ap.add_argument("--sim", type=Path, required=True)
    ap.add_argument("--aseg", type=Path, required=True)
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("only", nargs="*", help="pictures or groups to build (default: all): numbers, steps, step-scan, ...")
    args = ap.parse_args()
    args.work.mkdir(parents=True, exist_ok=True)
    numbers_path = args.work / "numbers.json"
    numbers = json.loads(numbers_path.read_text()) if numbers_path.exists() else {}
    want = set(args.only) or {"numbers", "steps", "flex", "nets", "skin", "mti"}
    if "steps" in want:
        want |= set(STEPS)
    if "numbers" in want:
        numbers["study"] = study_numbers(args.m2m, args.sim, args.aseg)
    if want & set(STEPS):
        steps(args, args.work, numbers, want)
    if "flex" in want:
        flex_fields(args, args.work, numbers)
    if "nets" in want:
        nets(args, args.work, numbers)
    if "skin" in want:
        skin(args, args.work, numbers)
    if "mti" in want:
        mti(args.work, numbers)
    numbers_path.write_text(json.dumps(numbers, indent=1) + "\n")
    print(json.dumps(numbers, indent=1))


if __name__ == "__main__":
    main()
