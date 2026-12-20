#!/usr/bin/env python3
"""Build the site's films: the pipeline diagram's flex-search and ex-search, and the home page's story.

All come from real runs; nothing in them is drawn by hand. Each step with SimNIBS's Python, run from
the repository root with ``PYTHONPATH=.``::

    simnibs_python dev/build_site_films.py flex-run --project P --iterations 30
    simnibs_python dev/build_site_films.py ex-rank  --project P --leadfield LF.hdf5 --work W
    TETRAVOX_APP=... simnibs_python dev/build_site_films.py films --project P --leadfield LF.hdf5 --work W
    TETRAVOX_APP=... simnibs_python dev/build_site_films.py story --project P --leadfield LF.hdf5 --work W

``P`` is a TI-Toolbox project holding ernie's head model (``derivatives/SimNIBS/sub-ernie/m2m_ernie``)
and FastSurfer's segmentation (``derivatives/fastsurfer/sub-ernie/mri/aparc.DKTatlas+aseg.deep.nii.gz``);
``LF`` is the toolbox's leadfield of ernie on EEG10-10_UI_Jurak_2007.

``flex-run`` runs one flex-search through ``tit.opt`` natively: both thalami (labels 10 and 49, grey
and white matter), goal mean TI_max, round electrodes 12.6 mm across, 1 mA in each pair, the
toolbox's default optimiser (SimNIBS's differential evolution) for ``--iterations`` generations. The
toolbox records every valid try with its electrodes and its goal value (``candidate_geometry.jsonl``).

``ex-rank`` scores every montage of the home page's pool of 32 electrodes (``build_site_demo.POOL``)
as ``tit.opt.ex`` does: TI_max of the two pairs at 1 mA each, its volume-weighted mean over the
thalami's leadfield elements (``TImean_ROI``) and over grey matter (``TImean_GM``), ranked by
``Composite_Index = TImean_ROI * TImean_ROI / TImean_GM``. The montages in the film are scored again
with ``tit.calc.envelope_max``, and must agree.

``films`` draws both with Tetravox from jobs, hidden, and writes
``docs/assets/imgs/home/pipeline/{flex,flex-end,ex,ex-end}.webp``; it needs a Tetravox that draws
the electrode shapes (``stim-electrode``, ``disc``). Every number goes to ``W/films.json``; the ones
in the texts of docs/_data/pipeline.yml are from there (flex-search's 1,352 tries are in its own
``summary.txt``). The films' colour scale goes to ``docs/_data/scales.json``, for the pages' colour bar.

``story`` films one continuous shot for the home page's story (``docs/assets/demo/story-film.bin``,
the format in ``pack``) and writes its five resting frames as the stills
``docs/assets/imgs/home/story-*.webp``. It needs ``ex-rank``'s ranking in ``W`` and, in ``P``, the
Thalamus simulation of the home page's study (``derivatives/SimNIBS/sub-ernie/Simulations/Thalamus``,
FT7-P7 and FT8-P8, 1 mA each). Its numbers, and each still's mean difference from its stop frame,
go to ``W/story.json``; its colour scale, with the steps whose picture shows it, to
``docs/_data/scales.json``. Every frame comes without Tetravox's RAD/NEU badge
(``build_site_pictures.unbadge``). Not wired into CI: the films are generated offline and committed.
"""

from __future__ import annotations

import argparse
import itertools
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dev"))

from build_site_pictures import (  # noqa: E402
    AXIAL_Z,
    BIG,
    BRAIN_GREY,
    FIELD,
    GLASS,
    GLASS_RGB,
    GM,
    NECK,
    NO_CHROME,
    PAGE_BG,
    PAIR_RGB,
    SCALP,
    SCAN_CURSOR,
    STEP_CAM,
    STIM,
    STUDY_NET,
    STUDY_PAIRS,
    TARGET_RGB,
    TISSUE_RGB,
    THALAMUS_LABELS,
    TOP_CUT,
    WM,
    camera,
    cap_positions,
    clip,
    field_scale,
    label_at,
    points_geo,
    run_job,
    s,
    save_scales,
    scan_in_head,
    sim_paths,
    thalamus_surface,
    tissue_meshes,
    tissue_style,
    window,
)
from build_site_demo import POOL  # noqa: E402

SUBJECT = "ernie"
M2M = "derivatives/SimNIBS/sub-ernie/m2m_ernie"
ASEG = "derivatives/fastsurfer/sub-ernie/mri/aparc.DKTatlas+aseg.deep.nii.gz"
FLEX_RUN = "site-film"
ELECTRODE_MM = 12.6  # across, as Tetravox draws its stimulation electrode
OUT = ROOT / "docs/assets/imgs/home/pipeline"

#: One colour scale for both films: inferno over this range of mean TI_max in the thalami (V/m).
SCALE = (0.0, 0.28)  # ends in a clear yellow, not white, on the light page
SIZE, WINDOW, SAVED = 960, 320, 640  # rendered at 3x, saved at 640
ALPHA_LEVELS = 6
#: Each film's weight on the page (kB): what each weighed in its first look, plus 15 %.
FILM_KB = {"flex": 252, "ex": 167}
HOLD_MS = 400  # the last frame's own time; the film then stops on it (played once)
CAP_RGB = (0.80, 0.80, 0.82)
CAP_MM = 3.0  # the cap's sites: quiet discs
STIM_MM = ELECTRODE_MM / 2


def flex_dir(project: Path) -> Path:
    return project / "derivatives/SimNIBS/sub-ernie/flex-search" / FLEX_RUN


# ---------------------------------------------------------------------------
# flex-run
# ---------------------------------------------------------------------------
def flex_run(project: Path, iterations: int) -> None:
    os.environ["PROJECT_DIR"] = str(project)
    os.environ.setdefault("TIT_NO_TELEMETRY", "1")
    from tit.opt import FlexConfig, run_flex_search

    cfg = FlexConfig(
        subject_id=SUBJECT,
        goal="mean",
        postproc="max_TI",
        current_mA=1.0,
        electrode=FlexConfig.ElectrodeConfig(shape="ellipse", dimensions=[ELECTRODE_MM] * 2),
        roi=FlexConfig.SubcorticalROI(atlas_path=str(project / ASEG), label=list(THALAMUS_LABELS),
                                      tissues="both"),
        max_iterations=iterations,
        output_folder=FLEX_RUN,
    )
    print(run_flex_search(cfg, report=False))


def flex_tries(project: Path) -> list[dict]:
    """Every valid try in evaluation order: electrode centres (ch1+, ch1-, ch2+, ch2-) and goal."""
    path = next(flex_dir(project).glob("**/candidate_geometry.jsonl"))
    tries = []
    for line in path.read_text().splitlines():
        rec = json.loads(line)
        centres = [np.asarray(e["posmat"])[:3, 3] for ch in rec["electrodes"] for e in ch]
        tries.append({"evaluation": int(rec["candidate_id"].split(":")[1]), "goal": -rec["objective"],
                      "centres": np.array(centres)})
    return tries


def best_so_far(tries: list[dict], n: int) -> tuple[list[dict], list[dict]]:
    """The tries that beat every earlier one, and those thinned to ``n`` evenly spread in goal
    value; the first and the last are always kept."""
    chain, best = [], -np.inf
    for t in tries:
        if t["goal"] > best:
            chain.append(t)
            best = t["goal"]
    if len(chain) <= n:
        return chain, chain
    goals = np.array([t["goal"] for t in chain])
    keep = {0, len(chain) - 1}
    for g in np.linspace(goals[0], goals[-1], n)[1:-1]:
        free = [i for i in range(len(chain)) if i not in keep]
        keep.add(min(free, key=lambda i: abs(goals[i] - g)))
    return chain, [chain[i] for i in sorted(keep)]


# ---------------------------------------------------------------------------
# ex-rank
# ---------------------------------------------------------------------------
_EX: dict = {}


def _envelope(aa, bb, ab):
    """TI_max of two fields from their dot products (``tit.calc.envelope_max`` for K = 1)."""
    low, d = np.minimum(aa, bb), np.abs(ab)
    with np.errstate(divide="ignore", invalid="ignore"):
        apart = (aa * bb - d * d) / (aa + bb - 2 * d)
    return 2 * np.sqrt(np.maximum(np.where(low <= d, low, apart), 0))


def _score_chunk(rows: np.ndarray) -> np.ndarray:
    lf, w_roi, w_gm, roi, gm = (_EX[k] for k in ("lf", "w_roi", "w_gm", "roi", "gm"))
    out = np.empty((len(rows), 2))
    for i, (a, b, c, d) in enumerate(rows):
        e1, e2 = lf[a] - lf[b], lf[c] - lf[d]
        ti = _envelope((e1 * e1).sum(0), (e2 * e2).sum(0), (e1 * e2).sum(0))
        out[i] = ti[roi] @ w_roi, ti[gm] @ w_gm
    return out


def ex_fields(leadfield: Path, project: Path):
    """The pool's unit fields at 1 mA on the thalami and grey matter, and their volume weights."""
    import h5py
    import nibabel as nib
    from simnibs import mesh_io

    mesh = mesh_io.Msh.read_hdf5(str(leadfield), "mesh_leadfield")
    centre, volume = mesh.elements_baricenters().value, mesh.elements_volumes_and_areas().value
    roi = np.isin(label_at(centre, nib.load(str(project / ASEG))), THALAMUS_LABELS)
    gm = mesh.elm.tag1 == 2
    subset = np.flatnonzero(roi | gm)
    with h5py.File(leadfield) as f:
        data = f["mesh_leadfield/leadfields/tdcs_leadfield"]
        names = [n.decode() if isinstance(n, bytes) else str(n) for n in data.attrs["electrode_names"]]
        ref, rows = names[0], {n: i for i, n in enumerate(names[1:])}  # the reference has no row
        assert data.attrs["units"] == "V/m" and data.attrs["current"] == "1A"
        lf = np.stack([np.zeros((len(subset), 3)) if n == ref else data[rows[n]][subset] for n in POOL])
    lf *= 1e-3  # 1 mA
    w = volume[subset]
    in_roi, in_gm = roi[subset], gm[subset]
    return lf, w, in_roi, in_gm


def ex_rank(leadfield: Path, project: Path, work: Path, workers: int) -> None:
    from multiprocessing import get_context

    from build_site_demo import montages

    lf, w, in_roi, in_gm = ex_fields(leadfield, project)
    _EX.update(lf=np.ascontiguousarray(lf.transpose(0, 2, 1), dtype=np.float32),
               roi=np.flatnonzero(in_roi), gm=np.flatnonzero(in_gm),
               w_roi=(w[in_roi] / w[in_roi].sum()).astype(np.float32),
               w_gm=(w[in_gm] / w[in_gm].sum()).astype(np.float32))
    table = montages(len(POOL))
    print(f"{len(table)} montages, {in_roi.sum()} thalamus and {in_gm.sum()} grey-matter elements", flush=True)
    chunks = np.array_split(table, 400)
    with get_context("fork").Pool(workers) as pool:
        means = np.concatenate(pool.map(_score_chunk, chunks))
    np.savez(work / "ex-rank.npz", table=table, roi_mean=means[:, 0], gm_mean=means[:, 1])
    print(f"-> {work / 'ex-rank.npz'}")


def ex_pick(work: Path, n: int) -> dict:
    """``n`` montages from the ranking, worst to best, evenly spread in Composite_Index; where several
    lie close, the one whose TImean_ROI keeps the film brightening."""
    r = np.load(work / "ex-rank.npz")
    roi, gm = r["roi_mean"].astype(float), r["gm_mean"].astype(float)
    comp = roi * roi / gm
    order = np.argsort(-comp)  # rank 1 first
    rank = np.empty(len(comp), int)
    rank[order] = np.arange(1, len(comp) + 1)
    worst, best = order[-1], order[0]
    picks = [worst]
    targets = np.linspace(comp[worst], comp[best], n)
    ramp = np.linspace(roi[worst], roi[best], n)
    for g, m in zip(targets[1:-1], ramp[1:-1]):
        near = np.flatnonzero(np.abs(comp - g) < 0.01 * (comp[best] - comp[worst]))
        near = near[roi[near] > roi[picks[-1]]] if (roi[near] > roi[picks[-1]]).any() else near
        picks.append(int(near[np.argmin(np.abs(roi[near] - m))]))
    picks.append(best)
    return {"table": r["table"], "picks": picks, "rank": rank, "roi": roi, "gm": gm, "comp": comp}


def ex_check(leadfield: Path, project: Path, table: np.ndarray, picks: list[int]) -> list[dict]:
    """The picked montages scored again with ``tit.calc.envelope_max`` in float64, as the engine does."""
    from tit.calc import envelope_max

    lf, w, in_roi, in_gm = ex_fields(leadfield, project)
    out = []
    for k in picks:
        a, b, c, d = table[k]
        ti = envelope_max([lf[a] - lf[b], lf[c] - lf[d]])
        roi_mean = float(np.average(ti[in_roi], weights=w[in_roi]))
        gm_mean = float(np.average(ti[in_gm], weights=w[in_gm]))
        out.append({"montage": [[POOL[a], POOL[b]], [POOL[c], POOL[d]]], "TImean_ROI": roi_mean,
                    "TImean_GM": gm_mean, "Focality": roi_mean / gm_mean,
                    "Composite_Index": roi_mean * roi_mean / gm_mean})
    return out


# ---------------------------------------------------------------------------
# Geometry for the films
# ---------------------------------------------------------------------------
class Skin:
    """ernie's outer skin, and points moved along it.

    SimNIBS's skin surface also lines the nose, the sinuses and the ear canals, so a ray from the
    head's centre may cross it several times. Only the last crossing is where an electrode can be.
    """

    def __init__(self, m2m: Path):
        from simnibs import mesh_io

        skin = mesh_io.read_msh(str(m2m / f"{SUBJECT}.msh")).crop_mesh(tags=[1005])
        nodes = skin.nodes.node_coord
        self.centre = nodes.mean(0)
        self.a, b, c = (nodes[skin.elm.node_number_list[:, k] - 1] for k in range(3))
        self.ab, self.ac = b - self.a, c - self.a

    def at(self, directions: np.ndarray) -> np.ndarray:
        """Where rays from the head's centre leave the skin for the last time."""
        out = []
        for d in directions / np.linalg.norm(directions, axis=-1, keepdims=True):
            h, r = np.cross(d, self.ac), self.centre - self.a
            q = np.cross(r, self.ab)
            with np.errstate(divide="ignore", invalid="ignore"):
                inv = 1 / (self.ab * h).sum(1)
                u, v, t = (r * h).sum(1) * inv, (q @ d) * inv, (self.ac * q).sum(1) * inv
            out.append(self.centre + d * t[(u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9)].max())
        return np.array(out)

    def path(self, a: np.ndarray, b: np.ndarray, steps: int) -> list[np.ndarray]:
        """``steps`` positions from ``a`` to ``b``: those two as they are, and between them the great
        circle about the head's centre, put on the skin."""
        ua, ub = a - self.centre, b - self.centre
        ua /= np.linalg.norm(ua, axis=-1, keepdims=True)
        ub /= np.linalg.norm(ub, axis=-1, keepdims=True)
        om = np.arccos(np.clip((ua * ub).sum(-1), -1, 1))[:, None]
        out = [a]
        for t in np.linspace(0, 1, steps)[1:-1]:
            with np.errstate(invalid="ignore", divide="ignore"):
                d = np.where(om > 1e-6, (np.sin((1 - t) * om) * ua + np.sin(t * om) * ub) / np.sin(om), ua)
            out.append(self.at(d))
        return [*out, b]


#: The montage is the same when a pair's two electrodes swap, or the two pairs do.
SAME_MONTAGE = [[0, 1, 2, 3], [1, 0, 2, 3], [0, 1, 3, 2], [1, 0, 3, 2]]
SAME_MONTAGE += [[c, d, a, b] for a, b, c, d in SAME_MONTAGE]


def closest_labelling(prev: np.ndarray, nxt: np.ndarray) -> np.ndarray:
    """``nxt`` relabelled within its montage so that its electrodes travel least from ``prev``."""
    return min((nxt[p] for p in SAME_MONTAGE), key=lambda q: np.linalg.norm(q - prev, axis=1).sum())


def thalami(project: Path, work: Path) -> Path:
    """Both thalami as smooth surfaces (marching cubes on FastSurfer labels 10 and 49, blurred 1 voxel)."""
    import nibabel as nib
    from scipy import ndimage
    from simnibs import mesh_io
    from skimage import measure

    out = work / "thalami.msh"
    if out.exists():
        return out
    img = nib.load(str(project / ASEG))
    data = np.asanyarray(img.dataobj)
    nodes, tris = [], []
    for lab in THALAMUS_LABELS:
        v, f, _, _ = measure.marching_cubes(ndimage.gaussian_filter((data == lab).astype(np.float32), 1.0), 0.5)
        f = f[:, ::-1] if np.linalg.det(img.affine[:3, :3]) < 0 else f
        tris.append(f + sum(len(n) for n in nodes))
        nodes.append(nib.affines.apply_affine(img.affine, v))
    surf = mesh_io.Msh(mesh_io.Nodes(np.vstack(nodes)), mesh_io.Elements(triangles=np.vstack(tris) + 1))
    surf.elm.tag1 = surf.elm.tag2 = np.full(surf.elm.nr, 1, dtype=int)
    mesh_io.write_msh(surf, str(out))
    return out


def inferno(v: float) -> list[float]:
    from matplotlib import colormaps

    t = (v - SCALE[0]) / (SCALE[1] - SCALE[0])
    return [*map(float, colormaps["inferno"](float(np.clip(t, 0, 1)))[:3]), 1.0]


# ---------------------------------------------------------------------------
# Frames
# ---------------------------------------------------------------------------
def scene(project: Path, work: Path, layers: dict[str, int]):
    """The see-through skin, the thalami and one points layer per entry of ``layers`` (name: count)."""
    tissues = tissue_meshes(project / M2M, work)
    thal = thalami(project, work)
    geos = [points_geo(work / f"{name}.geo", [(0.0, 0.0, 0.0)] * n) for name, n in layers.items()]
    files = [tissues["scalp"], thal, *geos]
    setup = [s(layout="3d-only"),
             s(layer=tissues["scalp"].name, patch={"colorMode": "tag", "showColorbar": False,
                                                   "tagStyle": {**glass_style(GLASS),
                                                                str(SCALP): {"visible": False}}}),
             s(layer=thal.name, patch={"colorMode": "solid", "showColorbar": False}),
             *camera(**STEP_CAM)]
    return files, setup, thal.name, [g.name for g in geos]


def points(layer: str, positions, colours, shape: str, radius: float) -> dict:
    """Tetravox seats each shape on the skin along its normal: positions and colours only."""
    pts = [{"position": [float(x) for x in p], "color": [*map(float, c), 1.0]} for p, c in zip(positions, colours)]
    return s(layer=layer, patch={"points": pts, "shape": shape, "radiusMm": radius, "showLabels": False})


def frame(name: str, thal: str, value: float, *patches: dict) -> list:
    return [s(layer=thal, patch={"solidColor": inferno(value)}), *patches,
            {"type": "screenshot", "out": name, "view": "view3d", "width": SIZE, "height": SIZE,
             "background": "transparent", "include": NO_CHROME}]


def flex_frames(project: Path, work: Path, n: int, between: int) -> tuple[list, list[int], dict]:
    skin = Skin(project / M2M)
    tries = flex_tries(project)
    improved, chain = best_so_far(tries, n)
    colours = [PAIR_RGB[0], PAIR_RGB[0], PAIR_RGB[1], PAIR_RGB[1]]
    files, acts, thal, (geo,) = scene(project, work, {"flex-electrodes": 4})
    prev, k, durations = None, 0, []
    for i, t in enumerate(chain):
        here = t["centres"] if prev is None else closest_labelling(prev, t["centres"])
        # SimNIBS's own positions, so the surface above and the run agree on where the skin is.
        off = np.linalg.norm(here - skin.at(here - skin.centre), axis=1).max()
        assert off < 2, f"try {t['evaluation']}: an electrode is {off:.1f} mm off the outer skin"
        path = [here] if prev is None else skin.path(prev, here, between + 2)[1:]
        # The thalami take the new goal value when the electrodes arrive.
        for j, p in enumerate(path):
            value = t["goal"] if j == len(path) - 1 else chain[i - 1]["goal"]
            acts += frame(f"flex-{k:03d}", thal, value, points(geo, p, colours, "stim-electrode", STIM_MM))
            durations.append(45 if j < len(path) - 1 else 85)
            k += 1
        prev = here
    durations[0], durations[-1] = 300, HOLD_MS
    numbers = {
        "valid_tries": len(tries), "improvements": len(improved),
        "shown": [{"evaluation": t["evaluation"], "goal_V_per_m": round(t["goal"], 4)} for t in chain],
        "start_V_per_m": chain[0]["goal"], "end_V_per_m": chain[-1]["goal"],
        "end_centres_mm": chain[-1]["centres"].round(1).tolist(),
    }
    return [files, acts], durations, numbers


def ex_frames(project: Path, work: Path, leadfield: Path, n: int) -> tuple[list, list[int], dict]:
    pick = ex_pick(work, n)
    checked = ex_check(leadfield, project, pick["table"], pick["picks"])
    for c, k in zip(checked, pick["picks"]):
        # float32 against float64 and a closed form against the root-find: the same to 0.1 %.
        assert abs(c["TImean_ROI"] - pick["roi"][k]) < 1e-3 * c["TImean_ROI"], (c, pick["roi"][k])
        c["rank"] = int(pick["rank"][k])
    m2m = project / M2M
    rows = [r.split(",") for r in (m2m / "eeg_positions" / f"{STUDY_NET}.csv").read_text().splitlines()]
    labels = [r[-1] for r in rows if r[0] in ("Electrode", "ReferenceElectrode")]
    where = dict(zip(labels, cap_positions(m2m, labels)))
    files, acts, thal, (cap, four) = scene(project, work, {"ex-cap": len(labels), "ex-montage": 4})
    acts.append(points(cap, where.values(), [CAP_RGB] * len(labels), "disc", CAP_MM))
    for k, c in enumerate(checked):
        sites = [lab for pair in c["montage"] for lab in pair]
        acts += frame(f"ex-{k:03d}", thal, c["TImean_ROI"],
                      points(four, [where[lab] for lab in sites], [PAIR_RGB[i // 2] for i in range(4)],
                             "stim-electrode", STIM_MM))
    # Slow, quicker, quickest in the middle, slowing onto the winner, which is held.
    durations = [int(d) for d in np.round(90 + 330 * np.abs(np.linspace(-1, 1, len(checked) - 1)) ** 1.6)]
    durations.append(HOLD_MS)
    numbers = {"montages_scored": int(len(pick["table"])), "pool": list(POOL), "shown": checked,
               "start_V_per_m": checked[0]["TImean_ROI"], "end_V_per_m": checked[-1]["TImean_ROI"]}
    return [files, acts], durations, numbers


def render(name: str, job: list, durations: list[int], work: Path, out: Path) -> dict:
    from PIL import Image

    files, acts = job
    pngs = sorted(run_job(f"film-{name}", files, acts, work, (WINDOW, WINDOW)))
    assert len(pngs) == len(durations), (len(pngs), len(durations))
    small = work / "frames" / name
    small.mkdir(parents=True, exist_ok=True)
    for old in small.glob("*.png"):
        old.unlink()
    frames = []
    for png in pngs:
        im = np.asarray(Image.open(png).convert("RGBA").resize((SAVED, SAVED), Image.LANCZOS)).copy()
        # A few levels of alpha: the glass head is one band of it, and a film whose alpha varies
        # smoothly costs four times the bytes (lossless alpha in every changed rectangle).
        im[..., 3] = np.round(im[..., 3] / 255 * ALPHA_LEVELS) * (255 / ALPHA_LEVELS)
        Image.fromarray(im).save(small / png.name)
        frames.append(small / png.name)
    out.mkdir(parents=True, exist_ok=True)
    end = out / f"{name}-end.webp"
    Image.open(frames[-1]).save(end, "WEBP", quality=86, method=6)
    film = out / f"{name}.webp"
    for q in (60, 50, 40, 30):
        cmd = ["img2webp", "-loop", "1", "-kmax", "12"]
        for f, d in zip(frames, durations):
            cmd += ["-d", str(d), "-lossy", "-q", str(q), "-m", "4", str(f)]
        subprocess.run([*cmd, "-o", str(film)], check=True, capture_output=True)
        if film.stat().st_size <= FILM_KB[name] * 1000:
            break
    sizes = {"film_kB": round(film.stat().st_size / 1000, 1), "end_kB": round(end.stat().st_size / 1000, 1),
             "frames": len(frames), "seconds": round(sum(durations) / 1000, 2), "quality": q}
    print(f"  -> {film} {sizes}")
    return sizes


def films(project: Path, work: Path, leadfield: Path, which: set[str], out: Path) -> None:
    path = work / "films.json"
    numbers = json.loads(path.read_text()) if path.exists() else {}
    numbers["scale_V_per_m"] = {"colormap": "inferno", "lo": SCALE[0], "hi": SCALE[1]}
    numbers["camera"] = STEP_CAM
    numbers["electrodes"] = {"flex": "stim-electrode", "ex": ["disc", "stim-electrode"]}
    if "flex" in which:
        job, durations, nums = flex_frames(project, work, 16, 2)
        numbers["flex"] = {**nums, **render("flex", job, durations, work, out)}
    if "ex" in which:
        job, durations, nums = ex_frames(project, work, leadfield, 16)
        numbers["ex"] = {**nums, **render("ex", job, durations, work, out)}
    save_scales({name: numbers["scale_V_per_m"] for name in ("flex", "ex") if name in which})
    path.write_text(json.dumps(numbers, indent=1) + "\n")
    print(json.dumps({k: v for k, v in numbers.items() if k != "ex"}, indent=1))


# ---------------------------------------------------------------------------
# The home page's story: one shot, five resting points
# ---------------------------------------------------------------------------
STORY_SIM = "derivatives/SimNIBS/sub-ernie/Simulations/Thalamus"
STORY_FILM = ROOT / "docs/assets/demo/story-film.bin"
STORY_STILLS = ("story-1-scan", "story-2-head", "story-3-electrodes", "story-4-field", "story-5-target")
#: Rendered at twice the stills' size and scaled down: Tetravox draws only the nearest sheets of a glass
#: surface, and where two of them meet it leaves speckles that only a finer render averages away.
RENDER_SIZE, STILL_SIZE, FILM_SIZE = (3200, 2400), (1600, 1200), (1200, 900)
FILM_BYTES = 4_000_000  # loaded once, after the page, and never on a phone
FILM_ALPHA = 20  # the frames' alpha quality: smooth edges, without the steps that a few levels leave
STOP_QUALITY = 90
STILL_QUALITY = 84  # the five stills at most 160 kB each, 430 kB together: the mesh's lines are most of the second
CLOSED = 250.0  # a clip offset above the whole head: the cut closed
NO_FIELD = 0.3  # a threshold (V/m) above the whole field: nothing of it shows
#: Step 5 moves in on the thalami, a little (1.03 times): the chin must stay in the picture.
TARGET_CAM = {"distance": 440.0, "target": [11.0, 9.0, -22.0]}
#: The montages tried at step 3: this many from the pool's ranking, evenly in TImean_ROI over this
#: range (V/m), each followed by the study's own; the thalami take each one's colour on the field's scale.
TRIED, TRIED_RANGE = 3, (0.04, 0.08)
#: The brain's opacity at step 3: thinner than the diagram's montage, so the thalami keep their colour.
STORY_GM = 0.12
#: The brain's opacity at step 5: there to place the thalami, thinner still so that they keep the field's colours.
TARGET_GM = 0.08
#: The mesh's own lines at step 2, on the skin and on the cut.
MESH_LINE = [0.08, 0.08, 0.1]
MESH_ALPHA = 0.25


class Shot:
    """A Tetravox job that films one continuous shot: tweens on one sequence at RENDER_SIZE, and
    the frames to keep."""

    def __init__(self, setup: list):
        self.acts, self.n, self.keep, self.stops, self.coloured = list(setup), 0, [], [], []
        self.skip = None  # the last frame before the search, which the page skips on its way back
        self.cam = {"distance": float(STEP_CAM["distance"]), "target": [float(v) for v in STEP_CAM["target"]]}

    def set(self, *acts):
        self.acts += acts

    def tween(self, frames: int, layers=(), ease="inOut", new=False, **to):
        """``frames`` frames to ``to``; the first is the last one's twin and dropped, unless a ``set``
        just changed the scene (``new``)."""
        to = {**to, "layers": [{"layer": k, "patch": v} for k, v in layers]} if layers else to
        self.cam.update({k: v for k, v in to.items() if k in self.cam})
        self.acts.append({"type": "tween", "out": "film", "frames": frames, "ease": ease, "view": "view3d",
                          "width": RENDER_SIZE[0], "height": RENDER_SIZE[1], "gif": False,
                          "background": "transparent", "include": NO_CHROME, "to": to or {"distance": self.cam["distance"]},
                          "sequence": "start" if not self.n else "continue"})
        self.keep += list(range(self.n + (0 if new or not self.n else 1), self.n + frames))
        self.n += frames

    def hold(self, frames: int):
        self.tween(frames, new=True, distance=self.cam["distance"])

    def stop(self, coloured: bool = False):
        """The last frame is a step at rest; its full-size render is the step's still. ``coloured``:
        it shows colours of the field's scale, so the page puts that scale beside it."""
        self.stops.append(len(self.keep) - 1)
        self.coloured.append(coloured)


#: The glass head is the skin's outside: the parts of its surface deeper than SHELL_MM below a skin
#: closed over gaps up to twice CLOSE_MM wide (the sinuses, the nose's and the ears' passages) go.
SHELL_MM, CLOSE_MM = 9.0, 8.0


def skin_shell(scalp: Path, m2m: Path, work: Path) -> Path:
    """The outside of the head model's skin as one closed surface. SimNIBS's skin surface also lines the
    sinuses, the mouth and the ear canals, which through glass read as clutter in the face. Every
    triangle kept is the model's own; only the few openings the cut leaves get a flat cap."""
    import nibabel as nib
    from scipy import ndimage
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from simnibs import mesh_io

    out = work / "skin-shell.msh"
    labels = nib.load(str(m2m / "final_tissues.nii.gz"))
    mm = np.linalg.norm(labels.affine[:3, :3], axis=0)
    pad = int(np.ceil(CLOSE_MM / mm.min())) + 4
    inside = np.pad(np.squeeze(np.asanyarray(labels.dataobj)) > 0, pad)
    edt = lambda mask: ndimage.distance_transform_edt(mask, sampling=mm)
    closed = edt(ndimage.binary_fill_holes(edt(~inside) < CLOSE_MM)) >= CLOSE_MM
    mesh = mesh_io.read_msh(str(scalp))
    nodes = mesh.nodes.node_coord
    to_voxel = np.linalg.inv(labels.affine)
    depth = ndimage.map_coordinates(edt(closed), (nodes @ to_voxel[:3, :3].T + to_voxel[:3, 3] + pad).T, order=1)

    def largest(tri):
        edges = np.vstack([tri[:, [0, 1]], tri[:, [1, 2]]])
        _, part = connected_components(coo_matrix((np.ones(len(edges)), edges.T), shape=(len(nodes),) * 2), directed=False)
        part = part[tri[:, 0]]
        return tri[part == np.bincount(part).argmax()]

    tri = mesh.elm.node_number_list[mesh.elm.elm_type == 2][:, :3] - 1
    tri = largest(tri[depth[tri].min(1) < SHELL_MM])
    while True:  # until every opening's rim is a simple loop
        edges = np.vstack([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]])
        _, same, count = np.unique(np.sort(edges, 1), axis=0, return_inverse=True, return_counts=True)
        rim = edges[count[same.ravel()] == 1]
        start, times = np.unique(rim[:, 0], return_counts=True)
        if (times == 1).all():
            break
        tri = largest(tri[~np.isin(tri, start[times > 1]).any(1)])
    after, points, caps = dict(map(tuple, rim)), [nodes], []
    while after:  # a fan from each rim's middle
        first, node = after.popitem()
        loop = [first]
        while node != first:
            loop.append(node)
            node = after.pop(node)
        middle = len(nodes) + len(points) - 1
        points.append(nodes[loop].mean(0)[None])
        caps += [[b, a, middle] for a, b in zip(loop, loop[1:] + loop[:1])]
    tri = np.vstack([tri, np.array(caps, int).reshape(-1, 3)])
    used, tri = np.unique(tri, return_inverse=True)
    mesh_io.write_msh(mesh_io.Msh(mesh_io.Nodes(np.vstack(points)[used]),
                                  mesh_io.Elements(triangles=tri.reshape(-1, 3) + 1)), str(out))
    return out


def story_montages(project: Path, work: Path, leadfield: Path) -> list[dict]:
    """``TRIED`` montages of the pool, rising in mean TI_max in the thalami, then the study's; every
    score from ``tit.calc.envelope_max`` (``ex_check``). Each is the one near its score that shares no
    electrode with the last and lies farthest from it, among those with no electrode on the far side
    of the head from this camera."""
    r = np.load(work / "ex-rank.npz")
    table, roi = r["table"], r["roi_mean"].astype(float)
    where = np.array(cap_positions(project / M2M, POOL))
    a, e = np.radians(STEP_CAM["az"]), np.radians(STEP_CAM["el"])
    unit = (where - where.mean(0)) / np.linalg.norm(where - where.mean(0), axis=1, keepdims=True)
    seen = unit @ [-np.sin(a) * np.cos(e), np.cos(a) * np.cos(e), np.sin(e)] > -0.45
    study = [POOL.index(lab) for pair in STUDY_PAIRS for lab in pair]
    picks, last = [], np.array(study)  # the first try lies far from where the shot ends
    for goal in np.linspace(*TRIED_RANGE, TRIED):
        near = np.flatnonzero((np.abs(roi - goal) < 0.003) & seen[table].all(1))
        near = near[~np.isin(table[near], last).any(1)]
        far = np.linalg.norm(where[table[near]].mean(1) - where[last].mean(0), axis=1)
        picks.append(int(near[np.argmax(far)]))
        last = table[picks[-1]]
    picks.append(int(np.flatnonzero((table == study).all(1))[0]))
    checked = ex_check(leadfield, project, table, picks)
    assert all(x["TImean_ROI"] < y["TImean_ROI"] for x, y in itertools.pairwise(checked)), checked
    return checked


def story_job(project: Path, work: Path, leadfield: Path):
    """The shot: scan, head, electrodes, field, target, with its five stops."""
    from simnibs import mesh_io

    m2m, sim = project / M2M, project / STORY_SIM
    scan, win = scan_in_head(m2m / "T1.nii.gz", m2m, work, "scan-t1-film", inset=3)
    top_value = float(np.asanyarray(__import__("nibabel").load(str(scan)).dataobj).max()) + 1
    head = m2m / f"{SUBJECT}.msh"
    tissues = tissue_meshes(m2m, work)
    scalp, brain_mesh, ti = skin_shell(tissues["scalp"], m2m, work), tissues["brain"], sim_paths(sim)["ti"]
    thal = thalamus_surface(project / ASEG, sim, work)
    labels = [r.split(",")[-1] for r in (m2m / "eeg_positions" / f"{STUDY_NET}.csv").read_text().splitlines()
              if r.split(",")[0] in ("Electrode", "ReferenceElectrode")]
    cap = points_geo(work / "story-cap.geo", cap_positions(m2m, labels))
    four = points_geo(work / "story-montage.geo", [(0.0, 0.0, 0.0)] * 4)
    z = mesh_io.read_msh(str(tissues["scalp"])).nodes.node_coord[:, 2]
    bottom, top = float(z.min()), float(z.max())
    tried = story_montages(project, work, leadfield)

    level = lambda d: clip(([0.0, 0.0, -1.0], d))

    def cut(d, *more, on=True, caps=True):
        """The head's top cut at ``d``. Left on above the head it speckles the glass: closed is off."""
        shape = clip((TOP_CUT[0], d), *more, caps=caps)
        shape["planes"][0]["enabled"] = on
        return shape

    planes = lambda d, on=True: {"clip": {"planes": [{"plane": {"offset": d}, "enabled": on}]}}
    glass = lambda o, rgb: {"opacity": o, "solidColor": [*rgb, 1]}
    grey, white = (GM, 1000 + GM), (WM, 1000 + WM)
    # The brain fades by its layer's opacity: the surface of a cut follows that one only, and would stay
    # as an opaque plate if the tissues faded.
    brain = lambda o, w=None: {"opacity": o, "tagStyle": {
        str(t): {"visible": t in grey or w is not None, "color": BRAIN_GREY, "opacity": 1.0 if t in grey else w or 0.0}
        for t in (*grey, *white)}}
    lines = lambda o: {"edgeColor": [*MESH_LINE, o]}
    off = lambda layer: s(layer=layer.name, patch={"visible": False})
    overlay = {"overlay": {"name": "TI_max", "component": "mag"}, "colormap": FIELD["colormap"], "scale": FIELD["scale"],
               "threshold": {"lo": 0, "hi": BIG, "symmetric": False, "mode": "hide", "softEdge": 0}}

    shot = Shot([
        s(layout="3d-only"),
        s(layer=scan.name, patch={"showIn3D": True, "showColorbar": False, **window(win)}),
        s(cursor=[SCAN_CURSOR[0], SCAN_CURSOR[1], AXIAL_Z + 0.4]),  # just above the head's cut
        s(layer=head.name, patch={"colorMode": "tag", "showColorbar": False, "tagStyle": tissue_style(),
                                  "faceMode": "both", "clip": level(bottom - 5),
                                  "edges": {"surface": True, "caps": True}, "edgeWidthPx": 1.2, **lines(0.0)}),
        s(layer=scalp.name, patch={"colorMode": "solid", "showColorbar": False, "visible": False,
                                   **glass(1.0, TISSUE_RGB[SCALP]), "clip": cut(CLOSED, on=False, caps=False)}),
        s(layer=brain_mesh.name, patch={"colorMode": "tag", "showColorbar": False, "visible": False,
                                        "faceMode": "both", **brain(0.0), "clip": cut(CLOSED, NECK, on=False)}),
        s(layer=ti.name, patch={"colorMode": "tag", "showColorbar": False, "visible": False, "faceMode": "both",
                                "field": {"source": "elm", "name": "TI_max", "component": "mag"},
                                "clip": cut(CLOSED, NECK, on=False), "tagStyle": tissue_style(visible=(WM, GM), field=(WM, GM)),
                                **FIELD, "threshold": {**FIELD["threshold"], "lo": NO_FIELD}}),
        s(layer=thal.name, patch={"colorMode": "solid", "solidColor": TARGET_RGB, "showColorbar": False,
                                  "visible": False, "opacity": 0.0}),
        s(layer=cap.name, patch={"color": [*CAP_RGB, 1], "shape": "disc", "showLabels": False,
                                 "visible": False, "radiusMm": 0.05}),
        s(layer=four.name, patch={**STIM, "visible": False}),
        *camera(**STEP_CAM),
    ])
    # 1 -> 2: the head model grows up from the neck under the scan's planes, then the scan's voxels
    # go, darkest first (a plane's opacity fades it to black), and the tissues' colours show on the cut,
    # with the lines of the mesh.
    shot.hold(1)
    shot.stop()
    shot.set(s(layer=head.name, patch={"clip": level(bottom - 1)}))
    shot.tween(26, layers=[(head.name, planes(AXIAL_Z))])
    shot.tween(11, layers=[(scan.name, {"clearBackground": {"value": top_value}}), (head.name, lines(MESH_ALPHA))])
    shot.set(off(scan))
    shot.stop()
    # 2 -> 3: the cut closes, the skin turns to glass over the brain, the thalami and the cap's
    # positions appear, and montages are tried in rising order of the thalami's mean, the study's last:
    # each one's electrodes grow in while the thalami take its colour, stand, and shrink away.
    shot.tween(11, layers=[(head.name, {**planes(top + 5), **lines(0.0)})])
    shot.set(s(layer=scalp.name, patch={"visible": True}), s(layer=brain_mesh.name, patch={"visible": True}), off(head))
    shot.tween(10, layers=[(scalp.name, glass(GLASS, GLASS_RGB)), (brain_mesh.name, brain(STORY_GM))])
    shot.skip = len(shot.keep) - 1
    # A standing electrode is drawn opaque, so the cap's discs grow in rather than fade.
    shot.set(s(layer=thal.name, patch={"visible": True}), s(layer=cap.name, patch={"visible": True}))
    shot.tween(5, layers=[(thal.name, {"opacity": 1.0}), (cap.name, {"radiusMm": CAP_MM})])
    colours = [PAIR_RGB[i // 2] for i in range(4)]
    for m in tried:
        sites = [lab for pair in m["montage"] for lab in pair]
        shot.set(points(four.name, cap_positions(m2m, sites), colours, "stim-electrode", 0.05),
                 s(layer=four.name, patch={"visible": True}))
        shot.tween(5, layers=[(four.name, {"radiusMm": STIM_MM}), (thal.name, {"solidColor": colour(m["TImean_ROI"])})])
        if m is not tried[-1]:
            shot.hold(1)
            shot.tween(3, ease="in", layers=[(four.name, {"radiusMm": 0.05})])
    shot.stop(coloured=True)
    # 3 -> 4: the unused positions and the thalami fade, the head opens down to the cut, and the
    # field spreads from its strongest places as its threshold falls.
    shot.tween(8, layers=[(cap.name, {"radiusMm": 0.05}), (thal.name, {"opacity": 0.0})])
    shot.set(off(cap), s(layer=thal.name, patch={"colorMode": "overlay", **overlay, "visible": False,
                                               "clip": cut(TOP_CUT[1] - 0.2, caps=False)}),
             s(layer=brain_mesh.name, patch=brain(STORY_GM, 0.0)), s(layer=ti.name, patch={"visible": True}))
    shot.tween(20, layers=[(scalp.name, planes(TOP_CUT[1])), (brain_mesh.name, {**planes(TOP_CUT[1]), **brain(1.0, 1.0)}),
                           (ti.name, planes(TOP_CUT[1] + 0.4))])
    shot.tween(16, ease="out", layers=[(ti.name, {"threshold": {"lo": FIELD["threshold"]["lo"]}})])
    shot.stop(coloured=True)
    # 4 -> 5: the head stays open; the field draws back as it came, the brain fades to a thin grey, and the
    # thalami stay whole in the field's colours; then brain and glass close over them as the camera moves in.
    shot.set(s(layer=thal.name, patch={"visible": True, "opacity": 1.0}))
    shot.tween(17, layers=[(brain_mesh.name, brain(TARGET_GM, 0.0)), (ti.name, {"threshold": {"lo": NO_FIELD}}),
                           (thal.name, planes(CLOSED))])
    shot.set(off(ti))
    shot.tween(22, **TARGET_CAM, layers=[(scalp.name, planes(CLOSED)), (brain_mesh.name, planes(CLOSED))])
    shot.set(s(layer=scalp.name, patch={"clip": cut(CLOSED, on=False, caps=False)}),
             s(layer=brain_mesh.name, patch={"clip": cut(CLOSED, NECK, on=False)}),
             s(layer=thal.name, patch={"clip": cut(CLOSED, on=False, caps=False)}))
    shot.hold(1)
    shot.stop(coloured=True)
    files = [scan, head, scalp, brain_mesh, ti, thal, cap, four]
    return files, shot, {"montages": tried, "camera": STEP_CAM, "target_camera": TARGET_CAM, "head_z_mm": [bottom, top]}


#: At step 3 the thalami lie behind the brain and the glass, which give back about VEIL_GAIN of their
#: colour plus VEIL_ADD of grey (measured on the still: an intended (188, 55, 101) came out as
#: (184, 118, 131) over a veil of 146). Their colour is set so that what shows is the colour bar's, as
#: far as it can be: no colour behind the veil comes out darker than VEIL_ADD.
VEIL_GAIN, VEIL_ADD = 0.50, 0.36


def colour(v: float) -> list[float]:
    """``v`` on the field's inferno scale (FIELD), the colour bar's, as seen through the veil."""
    from matplotlib import colormaps

    lo, hi = FIELD["scale"]["lo"], FIELD["scale"]["hi"]
    want = np.array(colormaps["inferno"](float(np.clip((v - lo) / (hi - lo), 0, 1)))[:3])
    return [*map(float, np.clip((want - VEIL_ADD) / VEIL_GAIN, 0, 1)), 1.0]


def pack(frames: list, stops: list[int], skip: list[int], path: Path) -> dict:
    """story-film.bin: uint32 LE header length, the JSON header padded with spaces to a multiple of 4,
    then each frame as WebP (transparent), in order, back to back."""
    import io

    def webp(im, q, alpha):
        buf = io.BytesIO()
        im.save(buf, "WEBP", quality=q, method=6, alpha_quality=alpha)
        return buf.getvalue()

    # A step at rest is looked at: its frame is kept as fine as its still (lossless alpha). The frames
    # between give, their alpha too.
    rest = {k: webp(frames[k], STOP_QUALITY, 100) for k in stops}
    for q in (72, 66, 60, 52, 45, 38, 32, 26, 20):
        blobs = [rest.get(k) or webp(f, q, FILM_ALPHA) for k, f in enumerate(frames)]
        head = json.dumps({"width": FILM_SIZE[0], "height": FILM_SIZE[1], "stops": stops, "skip": skip,
                           "sizes": [len(b) for b in blobs]}, separators=(",", ":")).encode()
        head += b" " * (-len(head) % 4)
        data = len(head).to_bytes(4, "little") + head + b"".join(blobs)
        if len(data) <= FILM_BYTES:
            break
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    print(f"  -> {path.name} {len(frames)} frames, stops {stops}, {len(data) / 1e6:.2f} MB, q{q}")
    return {"frames": len(frames), "stops": stops, "MB": round(len(data) / 1e6, 3), "quality": q}


def unpack(path: Path) -> list[bytes]:
    data = path.read_bytes()
    n = int.from_bytes(data[:4], "little")
    sizes, at, out = json.loads(data[4:4 + n])["sizes"], 4 + n, []
    for size in sizes:
        out.append(data[at:at + size])
        at += size
    assert at == len(data), "story-film.bin: the sizes do not add up to the file"
    return out


def story(project: Path, work: Path, leadfield: Path, film: Path, stills: Path) -> None:
    import io

    from PIL import Image

    files, shot, numbers = story_job(project, work, leadfield)
    pngs = run_job("story", files, shot.acts, work, (WINDOW, WINDOW))
    seq = sorted(p for p in pngs if p.name.startswith("film-"))
    assert len(seq) == shot.n, (len(seq), shot.n)
    seq = [seq[i] for i in shot.keep]
    scaled = lambda p, size: Image.open(p).convert("RGBA").resize(size, Image.LANCZOS)
    frames = [scaled(p, FILM_SIZE) for p in seq]
    # Where nothing moves for several frames (a tween's slow ends), one is kept: the scroll always moves something.
    small = [np.asarray(f.resize((480, 360)), float) for f in frames]
    same = [False] + [float(np.abs(a - b).mean()) < 0.02 for a, b in itertools.pairwise(small)]
    keep = [k for k in range(len(frames)) if k in (*shot.stops, shot.skip) or not (same[k] and same[k - 1])]
    shot.stops = [keep.index(k) for k in shot.stops]
    skip = [keep.index(shot.skip), shot.stops[2]]
    frames, seq = [frames[k] for k in keep], [seq[k] for k in keep]
    for k, f in enumerate(frames):  # the whole head in every frame: nothing touches the picture's edge
        alpha = np.asarray(f)[..., 3]
        edge = max(alpha[0].max(), alpha[-1].max(), alpha[:, 0].max(), alpha[:, -1].max())
        assert edge <= 20, f"frame {k} reaches the edge of the picture (alpha {edge})"
    numbers["film"] = pack(frames, shot.stops, skip, film)
    numbers["stills_vs_stops_mad"] = {}
    blobs = unpack(film)
    for name, k in zip(STORY_STILLS, shot.stops):
        # The still stands on the page as the frames do, on its own alpha.
        scaled(seq[k], STILL_SIZE).save(stills / f"{name}.webp", "WEBP", quality=STILL_QUALITY, method=6, alpha_quality=60)
        # The proof: the still as shipped, scaled, against the frame as shipped, on the dark and the light page.
        still = Image.open(stills / f"{name}.webp").convert("RGBA").resize(FILM_SIZE, Image.LANCZOS)
        stop = Image.open(io.BytesIO(blobs[k])).convert("RGBA")
        subject = np.asarray(stop)[..., 3] > 0
        mad = []
        for page in (PAGE_BG, (255, 255, 255)):
            on = lambda im, page=page: np.asarray(Image.alpha_composite(Image.new("RGBA", FILM_SIZE, (*page, 255)), im))[..., :3]
            mad.append(round(float(np.abs(on(still).astype(int) - on(stop))[subject].mean()), 2))
        numbers["stills_vs_stops_mad"][name] = mad
        print(f"  -> {name}.webp {(stills / f'{name}.webp').stat().st_size // 1024} KB, stop {k}, MAD dark/white {mad}")
    numbers["scale"] = {**field_scale(shot.acts), "steps": [i + 1 for i, c in enumerate(shot.coloured) if c]}
    save_scales({"story": numbers["scale"]})
    (work / "story.json").write_text(json.dumps(numbers, indent=1) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("flex-run")
    p.add_argument("--project", type=Path, required=True)
    p.add_argument("--iterations", type=int, required=True)
    p = sub.add_parser("ex-rank")
    p.add_argument("--project", type=Path, required=True)
    p.add_argument("--leadfield", type=Path, required=True)
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--workers", type=int, default=4)
    p = sub.add_parser("films")
    p.add_argument("--project", type=Path, required=True)
    p.add_argument("--leadfield", type=Path, required=True)
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--out", type=Path, default=OUT, help="where the films go (default: the site's)")
    p.add_argument("only", nargs="*", default=["flex", "ex"])
    p = sub.add_parser("story")
    p.add_argument("--project", type=Path, required=True)
    p.add_argument("--leadfield", type=Path, required=True)
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--film", type=Path, default=STORY_FILM)
    p.add_argument("--stills", type=Path, default=ROOT / "docs/assets/imgs/home")
    args = ap.parse_args()
    project = args.project.resolve()
    if args.cmd == "flex-run":
        flex_run(project, args.iterations)
        return
    args.work.mkdir(parents=True, exist_ok=True)
    if args.cmd == "ex-rank":
        ex_rank(args.leadfield, project, args.work, args.workers)
    elif args.cmd == "story":
        story(project, args.work, args.leadfield, args.film, args.stills)
    else:
        films(project, args.work, args.leadfield, set(args.only), args.out)


if __name__ == "__main__":
    main()
