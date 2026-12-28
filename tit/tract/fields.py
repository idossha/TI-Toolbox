"""TI fields along streamlines: sample the carrier meshes, compute the metrics, write outputs.

Carrier fields come from ``Simulations/<sim>/high_Frequency/mesh/<sid>_TDCS_<k>_<cond>.msh``
(element field ``E``, V/m, constant per tetrahedron, full head); 2 meshes for TI, 2K for
mTI, paired in name order as the simulator writes them.

Sampling (spec V2): the tetrahedron containing each point
(``Msh.find_tetrahedron_with_points``) and its element value, exact for SimNIBS's
piecewise-constant element field. The search covers only the brain tissues (WM, GM, CSF); a
point outside them gets a zero field and is counted in ``summary.json``
(``points_outside_brain_mesh``). SimNIBS's node-averaged linear interpolation is the
comparison in ``tests/numerical/test_tract_fields.py``, not an option.

Output, per simulation, in ``Simulations/<sim>/tract/`` (the data contract):

* ``<selection>.trx`` -- the resampled streamlines (m2m T1 world RAS mm) with
  data_per_vertex ``ti_along``, ``ti_max``, ``ti_avg``, ``e1_par``, ``e2_par`` (...
  ``e<2K>_par`` for mTI; float32, V/m) and data_per_streamline ``length_mm``,
  ``ti_along_max``, ``ti_along_mean``, ``edge_id`` (int, -1 = unassigned);
* ``<selection>.csv``, ``<selection>.tetravox.json`` and ``<selection>_histogram.png`` for a
  selection made from region pairs (:mod:`tit.tract.visuals`);
* ``summary.json`` -- ``bundles``, one record per selection measured here by any run; its
  top-level counts, parameters, ``seconds`` and ``top_edges`` are the last whole-tractogram
  run's, absent when there was none;
* only from a run that measured the whole tractogram: ``edges.json`` (edge_id -> region_a,
  region_b, n_streamlines, summary statistics), ``connectome_<metric>.npz`` (``matrix``,
  ``labels``, ``definition``), ``streamline_metrics.npz`` (every per-streamline metric, keyed
  by tractogram index) and ``profiles.npz`` (per-edge along-tract node medians).

A run measures what it was asked for: the streamlines its selections pick, or the whole
tractogram when it has no selection or one of kind ``all``. They are oriented first
(:func:`tit.tract.network.orient`): ``region_a`` ->
``region_b`` when its ends have different regions, so ``e<c>_par``, the activating function
and the profiles have one sign convention per edge.
"""

from __future__ import annotations

import csv
import io
import json
import logging
import os
import time
from dataclasses import replace
from pathlib import Path

import numpy as np

from tit import constants as const
from tit.blender.tract_data import read_summary
from tit.telemetry import track_operation
from tit.paths import is_junk

from . import geometry, visuals
from .config import NETWORK, TRACTOGRAM, Selection, own_selection_name
from .io import fingerprint, load_streamlines, save_tractogram, write_text
from .network import orient, select

logger = logging.getLogger(__name__)

#: Brain tissue tags (SimNIBS ElementTags WM, GM, CSF) the point search is limited to.
BRAIN_TAGS = (1, 2, 3)
#: Metrics summarised per streamline (each with geometry.streamline_stats).
STREAMLINE_METRICS = (
    "ti_along",
    "ti_max",
    "ti_avg",
    "align",
    "avg_ratio",
    "e_par_pk",
    "p_par",
    "f_am",
)
#: Per-streamline keys summarised per edge in edges.json and per bundle in summary.json.
EDGE_KEYS = (
    "length_mm",
    "ti_along_mean",
    "ti_along_max",
    "ti_max_mean",
    "ti_avg_mean",
    "align_mean",
    "avg_ratio_mean",
    "align_index",
    "f_am_max",
    "f_am_mean",
)


def tract_inputs(pm, subject_id: str) -> list[Path]:
    """The files of a subject's tractography that a measurement is made from."""
    return [Path(pm.tractography(subject_id), name) for name in (TRACTOGRAM, NETWORK)]


def channel_meshes(pm, subject_id: str, simulation: str) -> list[Path]:
    """The channel meshes a simulation has on disk, in pairing order."""
    folder = Path(pm.simulation(subject_id, simulation), "high_Frequency", "mesh")
    return sorted(p for p in folder.glob("*_TDCS_*.msh") if not is_junk(p.name))


def carrier_meshes(pm, subject_id: str, simulation: str) -> list[Path]:
    """The channel meshes of a simulation, in pairing order (2 for TI, 2K for mTI).

    Raises:
        FileNotFoundError: fewer than two, or an odd number of, channel meshes.
        ValueError: the run recorded itself as carrier-only (no envelope to assess).
    """
    sim_dir = Path(pm.simulation(subject_id, simulation))
    config = sim_dir / "documentation" / "config.json"
    if config.is_file() and json.loads(config.read_text()).get("carrier_only") is True:
        raise ValueError(f"{simulation} is a carrier-only run; it has no TI envelope")
    paths = channel_meshes(pm, subject_id, simulation)
    if len(paths) < 2 or len(paths) % 2:
        raise FileNotFoundError(
            f"{simulation}: expected an even number (>= 2) of carrier meshes in "
            f"{sim_dir}/high_Frequency/mesh, found {len(paths)}; run the simulation again"
        )
    return paths


def sample_carriers(paths, points: np.ndarray, cache=None):
    """Each carrier's element ``E`` (P, 3) at *points*; returns ``(fields, outside (P,) bool)``.

    *cache* (a dict) keeps the point -> element lookup for the next call on the same points
    (hashed) and the same mesh (several simulations of one head model).
    """
    import hashlib

    from simnibs.mesh_tools import mesh_io

    fields, th = [], None
    cache = {} if cache is None else cache
    points = np.ascontiguousarray(points, dtype=np.float64)
    digest = hashlib.sha1(points.tobytes()).hexdigest()
    for path in paths:
        mesh = mesh_io.read_msh(str(path)).crop_mesh(tags=list(BRAIN_TAGS))
        field = mesh.field["E"]
        nodes = np.ascontiguousarray(mesh.nodes.node_coord)
        key = (digest, mesh.elm.nr, hashlib.sha1(nodes.tobytes()).hexdigest())
        if cache.get("key") != key:
            if th is not None:
                raise ValueError(f"{path.name} is not on the first carrier's mesh")
            cache["key"] = key
            # minutes for a whole tractogram, and SimNIBS prints nothing meanwhile
            logger.info(f"assess: locating {len(points):,} points in the head mesh")
            t0 = time.time()
            cache["th"] = mesh.find_tetrahedron_with_points(
                points, compute_baricentric=False
            )
            logger.info(f"assess: located in {time.time() - t0:.0f} s")
        th = cache["th"]
        outside = th < 1
        values = np.zeros((len(points), 3))
        values[~outside] = field.value[th[~outside] - 1]
        fields.append(values)
        del mesh, field
    return fields, outside


def subset(offsets: np.ndarray, pick: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Point indices and new offsets of the streamlines *pick* (indices) of a set."""
    counts = np.diff(offsets)[pick]
    idx = (
        np.concatenate([np.arange(offsets[i], offsets[i + 1]) for i in pick])
        if len(pick)
        else np.zeros(0, np.intp)
    )
    return idx, np.r_[0, np.cumsum(counts)].astype(np.intp)


def streamline_table(metrics, offsets, h, kappa, thresholds) -> dict[str, np.ndarray]:
    """Every per-streamline array: ``length_mm``, ``kappa_max`` and ``<metric>_<stat>``."""
    table = {
        "length_mm": geometry.lengths(offsets, h),
        "kappa_max": np.maximum.reduceat(kappa, offsets[:-1]),
    }
    for name in STREAMLINE_METRICS:
        taus = thresholds if name == "ti_along" else ()
        for stat, v in geometry.streamline_stats(
            metrics[name], offsets, h, taus
        ).items():
            table[f"{name}_{stat}"] = v
    # ratio of arc-length means: above 1, more envelope along the streamline than along a
    # direction drawn at random (ti_avg); robust where ti_avg is small at single points
    table["align_index"] = np.divide(
        table["ti_along_mean"],
        table["ti_avg_mean"],
        out=np.zeros_like(table["ti_avg_mean"]),
        where=table["ti_avg_mean"] > 0,
    )
    return table


def _edge_records(table, edge_id, pairs, names, thresholds) -> dict:
    """Every edge: regions, ``n_streamlines``, ``share`` (of streamlines with both ends
    assigned) and the per-streamline distributions (median, IQR, p5/p95)."""
    records = {}
    n_assigned = max(int((edge_id >= 0).sum()), 1)
    order = np.argsort(edge_id, kind="stable")
    ids, starts = np.unique(edge_id[order], return_index=True)
    for e, rows in zip(ids, np.split(order, starts[1:])):
        if e < 0:
            continue
        stats = geometry.bundle_summary({k: table[k][rows] for k in EDGE_KEYS}, ())
        for tau in thresholds:
            stats[f"frac_streamlines_ti_along_max_ge_{tau:g}"] = float(
                np.mean(table["ti_along_max"][rows] >= tau)
            )
        a, b = pairs[e]
        records[str(int(e))] = {
            "region_a": names[a],
            "region_b": names[b],
            "share": len(rows) / n_assigned,
            **stats,
        }
    return records


def _profiles(m, idx, offsets, n_nodes):
    """Node values of ``ti_along``/``ti_max``/``ti_avg`` for oriented streamlines."""
    return {
        k: geometry.profiles(m[k][idx], offsets, n_nodes)
        for k in ("ti_along", "ti_max", "ti_avg")
    }


def top_edges(edges: dict, min_streamlines: int, n: int = 10) -> list[dict]:
    """The *n* edges with the highest median streamline-mean ``ti_along`` among edges of at
    least *min_streamlines* streamlines, each with how thin it is: its streamline count,
    its share of the assigned streamlines and the IQR of its streamlines' mean ``ti_along``.
    Edge rankings depend on the tractography; bundle-level values are the robust ones.
    """
    big = [(k, v) for k, v in edges.items() if v["n_streamlines"] >= min_streamlines]
    big.sort(key=lambda kv: -kv[1]["ti_along_mean"]["median"])
    return [
        {
            "edge_id": int(k),
            "region_a": v["region_a"],
            "region_b": v["region_b"],
            "n_streamlines": v["n_streamlines"],
            "share": v["share"],
            "ti_along_mean_iqr": [v["ti_along_mean"]["p25"], v["ti_along_mean"]["p75"]],
            **{
                key: v[key]["median"]
                for key in (
                    "ti_along_mean",
                    "ti_max_mean",
                    "ti_avg_mean",
                    "align_mean",
                    "avg_ratio_mean",
                    "align_index",
                )
            },
        }
        for k, v in big[:n]
    ]


#: What a network analysis reports: the table's columns, in this order.
CONNECTION_METRICS = ("ti_along_mean", "ti_max_mean", "ti_avg_mean", "align_index")

#: The :func:`~tit.tract.io.fingerprint` a record has of its own ``.trx`` and, by file name, of what
#: it was measured from: :mod:`tit.tract.group` tells a complete, current measurement by them.
TRX_FINGERPRINT = "trx_fingerprint"
INPUT_FINGERPRINTS = "input_fingerprints"

#: ``summary.json``'s top level that only a whole-tractogram run writes, and a network's run keeps.
WHOLE_RUN = (
    "step_mm",
    "af_scale_mm",
    "thresholds_v_per_m",
    "n_streamlines",
    "n_points",
    "points_outside_brain_mesh",
    "seconds",
    "min_streamlines",
    "top_edges",
    INPUT_FINGERPRINTS,
)


def write_connections_csv(path: str, bundle: dict, edges: dict, pairs) -> None:
    """One network as a table: its whole, then each of its connections, most streamlines first.

    Every value is over streamlines: the median and quartiles of each streamline's own mean.
    """
    chosen = {frozenset(pair) for pair in pairs}
    rows = [
        r for r in edges.values() if frozenset((r["region_a"], r["region_b"])) in chosen
    ]
    rows.sort(key=lambda r: (-r["n_streamlines"], r["region_a"], r["region_b"]))
    header = ["region_a", "region_b", "n_streamlines"]
    for metric in CONNECTION_METRICS:
        header += [f"{metric}_median", f"{metric}_p25", f"{metric}_p75"]
    text = io.StringIO()
    writer = csv.writer(text)
    writer.writerow(header)
    for record in ({**bundle, "region_a": "whole network", "region_b": ""}, *rows):
        values = [record["region_a"], record["region_b"], record["n_streamlines"]]
        for metric in CONNECTION_METRICS:
            stats = record.get(metric) or {}
            values += [stats.get(k, "") for k in ("median", "p25", "p75")]
        writer.writerow(values)
    write_text(path, text.getvalue())


def read_connections_csv(path: str | os.PathLike) -> list[dict[str, str]]:
    """The rows of :func:`write_connections_csv`, the whole network first."""
    with open(path, newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def _held(summary: Path) -> dict:
    """What *summary* holds, to be kept: ``{}`` when it is absent or was cut off."""
    try:
        summary.read_bytes()
    except FileNotFoundError:
        pass
    except OSError as exc:
        raise OSError(
            f"{summary} cannot be read ({exc.strerror}), and this run would lose what it says of "
            "the other networks measured here; make it readable, then run again"
        ) from exc
    return read_summary(summary.parent)


def assess_simulation(
    subject_id: str,
    simulation: str,
    cfg,
    network,
    masks: dict[str, np.ndarray],
    resampled,
    cache: dict | None = None,
) -> dict:
    """Assess one simulation on the (oriented) streamlines to measure; write its outputs.

    *network* holds their oriented ``labels`` and whether they are the ``whole`` tractogram
    and the fingerprints of its ``inputs`` (:func:`run_assess`); *resampled* is ``(points,
    offsets, h, tangents, curvature)``; *cache* goes to :func:`sample_carriers`.
    """
    from tit.paths import get_path_manager

    from .group import with_inputs

    pm = get_path_manager()
    pts, off, h, t, kappa = resampled
    out_dir = pm.sim_tract(subject_id, simulation)
    if cfg.own_network:
        out_dir = os.path.join(out_dir, own_selection_name(cfg.own_network))
    out_dir = pm.ensure(out_dir)
    summary_path = Path(out_dir, "summary.json")
    _held(summary_path)  # refused before the work, not after it
    t0 = time.time()
    paths = carrier_meshes(pm, subject_id, simulation)
    # Before they are read, as in load_fibers.
    inputs = {**network["inputs"], **{p.name: fingerprint(p) for p in paths}}
    fields, outside = sample_carriers(paths, pts, cache)
    sample_s = time.time() - t0
    m = geometry.point_metrics(fields, t, off, h, cfg.af_scale_mm)
    del fields
    table = streamline_table(m, off, h, kappa, cfg.thresholds)
    names = [str(n) for n in network["names"]]
    edge_id = network["edge_id"]
    pairs = network["pairs"]
    table["edge_id"] = edge_id
    table["label_a"], table["label_b"] = network["labels"].T
    table["reversed"] = network["reversed"]
    table["tractogram_index"] = np.arange(len(edge_id))  # only a whole run writes it

    ref = pm.t1(subject_id)
    bundles = {}
    for sel in cfg.selections:
        pick = np.flatnonzero(masks[sel.name])
        idx, sub_off = subset(off, pick)
        dpv = {k: m[k][idx] for k in ("ti_along", "ti_max", "ti_avg")}
        for c, e_par in enumerate(m["e_par"], start=1):
            dpv[f"e{c}_par"] = e_par[idx]
        sub_pts = pts[idx]
        trx = os.path.join(out_dir, f"{sel.name}.trx")
        save_tractogram(
            trx,
            [sub_pts[a:b] for a, b in zip(sub_off[:-1], sub_off[1:])],
            ref,
            data_per_vertex=dpv,
            data_per_streamline={
                "length_mm": table["length_mm"][pick],
                "ti_along_max": table["ti_along_max"][pick],
                "ti_along_mean": table["ti_along_mean"][pick],
                "edge_id": edge_id[pick],
            },
        )
        written = fingerprint(trx)
        summary = geometry.bundle_summary({k: table[k][pick] for k in EDGE_KEYS}, ())
        for tau in cfg.thresholds:
            summary[f"frac_streamlines_ti_along_max_ge_{tau:g}"] = float(
                np.mean(table["ti_along_max"][pick] >= tau)
            )
        prof = _profiles(m, idx, sub_off, cfg.profile_points)
        summary["profile_median"] = {
            k: np.median(v, axis=0).round(5).tolist() for k, v in prof.items()
        }
        if sel.pairs:
            visuals.write_all(
                out_dir,
                sel.name,
                ref,
                sub_pts,
                {k: dpv[k] for k in visuals.SCENE_FIELDS},
                {k: table[k][pick] for k in ("ti_max_mean", "ti_along_mean")},
            )
        bundles[sel.name] = {
            "selection": sel.kind,
            "regions": sel.regions,
            "pairs": sel.pairs,
            "n_selected": int(len(pick)),
            TRX_FINGERPRINT: written,
            INPUT_FINGERPRINTS: inputs,
            "step_mm": cfg.step_mm,
            "af_scale_mm": cfg.af_scale_mm,
            "thresholds_v_per_m": list(cfg.thresholds),
            "n_points": int(len(idx)),
            "points_outside_brain_mesh": int(outside[idx].sum()),
            **summary,
            # What its .trx's edge ids mean: a rebuilt network renumbers them.
            "edges": {
                str(e): [names[a] for a in pairs[e]]
                for e in np.unique(edge_id[pick]).tolist()
                if e >= 0
            },
        }

    edges = _edge_records(table, edge_id, pairs, names, cfg.thresholds)
    for sel in cfg.selections:
        if sel.pairs:
            write_connections_csv(
                os.path.join(out_dir, f"{sel.name}.csv"),
                bundles[sel.name],
                edges,
                sel.pairs,
            )

    held = _held(summary_path)
    here = (inputs, pm, subject_id, simulation)
    # Assessing one network must not forget another's.
    earlier = {
        name: with_inputs(record, trx, *here)
        for name, record in (held.get("bundles") or {}).items()
        if (trx := Path(out_dir, f"{name}.trx")).is_file()
    }
    bundles = {**earlier, **bundles}
    if (whole := Path(out_dir, "edges.json")).is_file():
        held = with_inputs(held, whole, *here)
    summary = {k: held[k] for k in WHOLE_RUN if k in held}
    if network["whole"]:
        # Its date vouches for every whole-tractogram file and for top_edges
        # (group.whole_tractogram_problem): gone before the first is touched, written last.
        Path(out_dir, "edges.json").unlink(missing_ok=True)
        _write_connectomes(out_dir, table, edge_id, pairs, names)
        _write_edge_profiles(out_dir, off, m, edge_id, cfg.profile_points)
        np.savez_compressed(os.path.join(out_dir, "streamline_metrics.npz"), **table)
        summary = {
            "step_mm": cfg.step_mm,
            "af_scale_mm": cfg.af_scale_mm,
            "thresholds_v_per_m": list(cfg.thresholds),
            "n_streamlines": int(len(edge_id)),
            "n_points": int(len(pts)),
            "points_outside_brain_mesh": int(outside.sum()),
            "seconds": {
                "sampling": round(sample_s, 1),
                "total": round(time.time() - t0, 1),
            },
            "min_streamlines": cfg.min_streamlines,
            "top_edges": top_edges(edges, cfg.min_streamlines),
            INPUT_FINGERPRINTS: inputs,
        }
    summary = {
        **summary,
        "subject_id": subject_id,
        "simulation": simulation,
        "space": "m2m T1 world, RAS mm",
        "carriers": [p.name for p in paths],
        "n_pairs": len(paths) // 2,
        "method": "tet",
        "orientation": "region_a -> region_b (lower region index first) when the ends "
        "differ, else from the end with the lower x, y, z",
        "units": {
            "ti_along, ti_max, ti_avg, e_par, e_par_pk": "V/m",
            "p_par": "V^2/m^2",
            "f_am, f": "V/m^2 (d/ds of E.t smoothed over +/- af_scale_mm)",
            "align": "1 (ti_along / ti_max)",
            "avg_ratio": "1 (ti_avg / ti_max: align for a uniformly random direction)",
            "align_index": "1 (streamline mean ti_along / mean ti_avg; above 1 = more "
            "envelope along the streamline than along a random direction)",
            "length_mm": "mm",
            "kappa_max": "1/mm",
        },
        "bundles": bundles,
    }
    write_text(summary_path, json.dumps(summary, indent=1) + "\n")
    if network["whole"]:
        write_text(Path(out_dir, "edges.json"), json.dumps(edges, indent=1) + "\n")
    logger.info(f"assess: {simulation} measured in {time.time() - t0:.0f} s")
    return summary


def _write_connectomes(out_dir, table, edge_id, pairs, names) -> None:
    n = len(names)
    valid = edge_id >= 0
    counts = np.bincount(edge_id[valid], minlength=len(pairs)).astype(float)
    sums = np.bincount(
        edge_id[valid], weights=table["ti_along_mean"][valid], minlength=len(pairs)
    )
    medians = np.zeros(len(pairs))
    order = np.argsort(edge_id[valid], kind="stable")
    ids, starts = np.unique(edge_id[valid][order], return_index=True)
    for e, rows in zip(ids, np.split(order, starts[1:])):
        medians[e] = np.median(table["ti_along_max"][valid][rows])
    has = counts > 0
    means = np.divide(sums, counts, out=np.zeros_like(sums), where=has)
    for metric, values, definition in (
        (
            "count",
            counts,
            "streamlines per edge (unweighted; not a connection strength)",
        ),
        (
            "ti_along_mean",
            means,
            "mean over the edge's streamlines of each streamline's arc-length mean "
            "ti_along (V/m)",
        ),
        (
            "ti_along_max",
            medians,
            "median over the edge's streamlines of each streamline's maximum ti_along (V/m)",
        ),
    ):
        np.savez_compressed(
            os.path.join(out_dir, f"connectome_{metric}.npz"),
            matrix=_matrix(pairs[has], values[has], n),
            labels=np.array(names),
            definition=definition,
        )


def _matrix(pairs, values, n):
    from .network import connectome

    return connectome(pairs, values, n)


def _write_edge_profiles(out_dir, off, m, edge_id, n_nodes) -> None:
    """Node-wise medians per edge, node 0 at ``region_a`` (streamlines are oriented)."""
    ids, rows = [], {"ti_along": [], "ti_max": [], "ti_avg": []}
    for e in np.unique(edge_id[edge_id >= 0]):
        idx, sub = subset(off, np.flatnonzero(edge_id == e))
        for k, v in _profiles(m, idx, sub, n_nodes).items():
            rows[k].append(np.median(v, axis=0))
        ids.append(e)
    np.savez_compressed(
        os.path.join(out_dir, "profiles.npz"),
        edge_id=np.array(ids, dtype=np.int64),
        **{f"{k}_median": np.array(v).reshape(-1, n_nodes) for k, v in rows.items()},
    )


def load_network(path: Path) -> dict:
    """The network stage's ``network.npz`` (labels, edge_id, pairs, names)."""
    with np.load(path) as data:
        return {k: data[k] for k in data.files}


def load_fibers(pm, subject_id: str) -> tuple[list[np.ndarray], dict]:
    """The subject's streamlines, and the network stage's labels of those very streamlines, with the
    fingerprints of both files as ``inputs``."""
    files = tract_inputs(pm, subject_id)
    for path, stage in zip(files, ("track", "network")):
        if not path.is_file():
            raise FileNotFoundError(f"{path} not found; run the {stage} stage first")
    # Taken before they are read: a file replaced meanwhile must not pass for the one measured.
    inputs = {p.name: fingerprint(p) for p in files}
    streamlines = load_streamlines(str(files[0]))
    network = {**load_network(files[1]), "inputs": inputs}
    if len(network["labels"]) != len(streamlines):
        raise ValueError(
            "network.npz does not match tractogram.trx; rerun the network stage"
        )
    return streamlines, network


@track_operation(const.TELEMETRY_OP_TRACT_ASSESS)
def run_assess(subject_id: str, cfg) -> list[dict]:
    """The ``assess`` stage over every simulation in *cfg*."""
    from tit.paths import get_path_manager

    pm = get_path_manager()
    if cfg.own_network:
        from .own import load_own, own_dir

        files = own_dir(pm, subject_id).glob(f"{cfg.own_network}.*")
        inputs = {p.name: fingerprint(p) for p in files if not is_junk(p.name)}
        streamlines, network = load_own(pm, subject_id, cfg.own_network)
        network["inputs"] = inputs
        name = own_selection_name(cfg.own_network)
        cfg = replace(cfg, selections=[Selection(name=name, kind="all")])
    else:
        streamlines, network = load_fibers(pm, subject_id)
    names = [str(n) for n in network["names"]]
    masks = {
        s.name: select(s, network["labels"], names, network["edge_id"], streamlines)
        for s in cfg.selections
    }
    empty = [name for name, mask in masks.items() if not mask.any()]
    if empty:
        raise ValueError(
            f"no streamline of sub-{subject_id} belongs to {', '.join(empty)}"
        )
    n_total = len(streamlines)
    network["whole"] = not masks or any(s.kind == "all" for s in cfg.selections)
    if not network["whole"]:
        measured = np.flatnonzero(np.logical_or.reduce(list(masks.values())))
        streamlines = [streamlines[i] for i in measured]
        for key in ("labels", "edge_id"):
            network[key] = network[key][measured]
        masks = {name: mask[measured] for name, mask in masks.items()}
    streamlines, network["labels"], network["reversed"] = orient(
        streamlines, network["labels"]
    )
    logger.info(
        f"assess: measuring {len(streamlines):,} of {n_total:,} streamlines; selections "
        + (", ".join(f"{k} {int(v.sum())}" for k, v in masks.items()) or "none")
    )
    pts, off, h = geometry.resample(streamlines, cfg.step_mm)
    del streamlines
    t = geometry.tangents(pts, off, h)
    kappa = geometry.curvature(t, off, h)
    resampled = (pts, off, h, t, kappa)
    cache: dict = {}
    return [
        assess_simulation(subject_id, sim, cfg, network, masks, resampled, cache)
        for sim in cfg.simulations
    ]
