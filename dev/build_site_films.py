#!/usr/bin/env python3
"""Build the pipeline diagram's two films: what flex-search and ex-search do, on ernie.

Both come from real runs; nothing in them is drawn by hand. Three steps, each with SimNIBS's
Python, run from the repository root with ``PYTHONPATH=.``::

    simnibs_python dev/build_site_films.py flex-run --project P --iterations 30
    simnibs_python dev/build_site_films.py ex-rank  --project P --leadfield LF.hdf5 --work W
    TETRAVOX_APP=... simnibs_python dev/build_site_films.py films --project P --leadfield LF.hdf5 --work W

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
``summary.txt``). Not wired into CI: the films are generated offline and committed.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dev"))

from build_site_pictures import (  # noqa: E402
    GLASS,
    NO_CHROME,
    PAIR_RGB,
    SCALP,
    STEP_CAM,
    STUDY_NET,
    THALAMUS_LABELS,
    camera,
    cap_positions,
    label_at,
    points_geo,
    run_job,
    s,
    tissue_meshes,
    tissue_style,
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
                                                   "tagStyle": {**tissue_style(opacity={SCALP: GLASS}),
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
        if film.stat().st_size <= 300_000:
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
    path.write_text(json.dumps(numbers, indent=1) + "\n")
    print(json.dumps({k: v for k, v in numbers.items() if k != "ex"}, indent=1))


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
    args = ap.parse_args()
    project = args.project.resolve()
    if args.cmd == "flex-run":
        flex_run(project, args.iterations)
        return
    args.work.mkdir(parents=True, exist_ok=True)
    if args.cmd == "ex-rank":
        ex_rank(args.leadfield, project, args.work, args.workers)
    else:
        films(project, args.work, args.leadfield, set(args.only), args.out)


if __name__ == "__main__":
    main()
