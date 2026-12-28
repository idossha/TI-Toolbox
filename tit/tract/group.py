"""One network measured in several subjects and compared: :func:`run_group_network`.

The subjects share a definition (:class:`~tit.tract.config.NetworkDefinition`), as they share a
cortical region's name, and each resolves it on its own network. The subject is the unit: each
gives one number per quantity, its median over streamlines, and the group's mean and spread count
every subject once. Streamlines are never pooled, because their number depends on the tractography.
"""

from __future__ import annotations

import csv
import functools
import json
import logging
import lzma
import os
import time
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from tit import constants as const
from tit.blender.tract_data import read_dps, read_summary
from tit.paths import get_path_manager
from tit.telemetry import track_operation

from .config import (
    NETWORK,
    NETWORK_RECORD,
    TRACTOGRAM,
    AssessConfig,
    NetworkDefinition,
    Selection,
)
from .fields import (
    CONNECTION_METRICS,
    INPUT_FINGERPRINTS,
    TRX_FINGERPRINT,
    carrier_meshes,
    channel_meshes,
    read_connections_csv,
    run_assess,
    tract_inputs,
)
from .io import fingerprint
from .presets import PRESETS, resolve_preset

logger = logging.getLogger(__name__)

#: Every value is a subject's median over streamlines, as its own ``<name>.csv`` names it.
VALUES = tuple(f"{metric}_median" for metric in CONNECTION_METRICS)
#: What the zip reader raises on a damaged file, by which byte it is, and, for an array that is
#: missing, TypeError. Not Exception: a mistake in this module is not a damaged file. An OSError
#: may pass, so it is left to the callers and not cached.
DAMAGED = (
    zipfile.BadZipFile,
    zlib.error,
    lzma.LZMAError,
    EOFError,
    RuntimeError,  # "encrypted"; NotImplementedError, an unknown version or compression
    TypeError,
    ValueError,  # a name or a size that is none
)
#: What both an older version's record and its ``.trx`` hold.
MEDIANS = ("length_mm", "ti_along_mean", "ti_along_max")
_PANELS = (
    "ti_along (V/m)",
    "TI_max (V/m)",
    "ti_avg (V/m)",
    "align_index = ti_along / ti_avg",
)


@dataclass
class GroupNetworkResult:
    """The files of one group run.

    Attributes:
        summary_csv_path: One row per subject, then their average.
        connections_csv_path: One row per subject and connection.
        comparison_plot_path: One dot per subject for each quantity.
    """

    summary_csv_path: Path
    connections_csv_path: Path
    comparison_plot_path: Path


def resolve_network(definition: NetworkDefinition, network: dict) -> Selection:
    """*definition* on one subject's *network* (``names``, ``pairs``, ``counts``).

    Raises:
        ValueError: a named region is not in the network's labels, or no connection is left.
    """
    names = [str(n) for n in network["names"]]
    regions = [*definition.regions_from, *definition.regions_to]
    chosen = definition.pairs
    lit = definition.regions_from
    if definition.preset:
        preset = next(p for p in PRESETS if p.id == definition.preset)
        found = resolve_preset(preset, names, network["pairs"], network["counts"])
        if found["reason"]:
            raise ValueError(found["reason"])
        lit = found["seeds"]
        chosen = found["pairs"]
        if definition.include_opposite:
            chosen = chosen + found["opposite_pairs"]
    regions += [region for pair in chosen for region in pair]
    missing = sorted(set(regions) - set(names))
    if missing:
        raise ValueError(f"its network has no region {', '.join(missing[:4])}")

    wanted = {frozenset(pair) for pair in chosen}
    start, end = set(definition.regions_from), set(definition.regions_to)

    def joins(a: str, b: str) -> bool:
        return a in start and (not end or b in end)

    pairs = []
    for (i, j), n in zip(network["pairs"].tolist(), network["counts"].tolist()):
        a, b = names[i], names[j]
        if n >= definition.min_streamlines and (
            frozenset((a, b)) in wanted or joins(a, b) or joins(b, a)
        ):
            pairs.append([a, b])
    if not pairs:
        least = definition.min_streamlines
        raise ValueError(
            f"no connection of {definition.name} has "
            + (f"{least} streamlines or more" if least > 1 else "a streamline")
        )
    return Selection(name=definition.name, kind="edges", regions=list(lit), pairs=pairs)


NO_NETWORK = (
    "it has no network. Run Tractography first (Pre-processing page, Diffusion)"
)


def _subject_network(sid: str, simulation: str) -> tuple[dict, str]:
    """*sid*'s network and its atlas."""
    pm = get_path_manager()
    if not Path(pm.simulation(sid, simulation)).is_dir():
        raise ValueError(f"it has no simulation {simulation!r}")
    folder = Path(pm.tractography(sid))
    if not (folder / NETWORK).is_file():
        raise ValueError(NO_NETWORK)
    with np.load(folder / NETWORK, allow_pickle=False) as data:
        network = {k: data[k] for k in ("names", "pairs", "counts")}
    try:
        atlas = json.loads((folder / NETWORK_RECORD).read_text()).get("atlas")
    except (OSError, ValueError):
        atlas = None
    return network, str(atlas or "unrecorded")


def _measurable(sid: str, simulation: str) -> None:
    """Refuse *sid* unless what the assess stage reads is there."""
    pm = get_path_manager()
    carrier_meshes(pm, sid, simulation)
    if not Path(pm.tractography(sid), TRACTOGRAM).is_file():
        raise ValueError(NO_NETWORK)


def resolve_cohort(
    subject_ids: list[str], simulation: str, definition: NetworkDefinition
) -> dict[str, Selection]:
    """Every subject's own connections of *definition*, before anything is computed.

    Raises:
        ValueError: ``sub-<id>: ...`` for the first subject that has no such simulation, no
            network, another atlas than the first subject, no streamline of the definition, or
            neither a current measurement of it nor the files to make one from.
    """
    cohort: dict[str, Selection] = {}
    first = ""
    for sid in subject_ids:
        try:
            network, atlas = _subject_network(sid, simulation)
            first = first or atlas
            if atlas != first:
                raise ValueError(
                    f"its network uses the atlas {atlas}, and sub-{subject_ids[0]}'s {first}"
                )
            cohort[sid] = resolve_network(definition, network)
            if not is_current(sid, simulation, cohort[sid]):
                _measurable(sid, simulation)
        except (OSError, ValueError) as exc:
            raise ValueError(f"sub-{sid}: {exc}") from exc
    return cohort


def group_run_name(simulation: str, definition: NetworkDefinition) -> str:
    """What the run's folder is named by, before its date and time."""
    return f"{simulation}_network_{definition.name}"


def _outputs(sid: str, simulation: str, name: str) -> tuple[Path, Path]:
    folder = Path(get_path_manager().sim_tract(sid, simulation))
    return folder / f"{name}.trx", folder / f"{name}.csv"


# What was measured is told by content, not by date: a copy of a project may not keep its files'
# dates. A record holds the fingerprint of its own ``.trx`` and of every file it was measured from.
# One without them is an earlier version's: the values in the ``.trx`` confirm it, and for its inputs
# there are only the dates (``_since``), until the first new run here records what they say.


def _since(earlier: Path, later: Path) -> bool:
    """Without fingerprints: *later* is there and dated no earlier than *earlier*."""
    return later.is_file() and later.stat().st_mtime >= earlier.stat().st_mtime


def _changed(recorded: dict | None, measured: Path, pm, sid: str, sim: str) -> bool:
    """An input is not the file *measured* was made from, by the fingerprints *recorded*.

    A tractogram or network file that is gone has not changed, nor have carrier meshes that are all
    gone: what was measured from them stands. Some of them are another simulation's.
    """
    if recorded == {}:  # known to be out of date: with_inputs
        return True
    try:
        try:
            meshes = carrier_meshes(pm, sid, sim)
        except FileNotFoundError:  # some or all are gone
            meshes = channel_meshes(pm, sid, sim)
        inputs = [p for p in (*tract_inputs(pm, sid), *meshes) if p.exists()]
        if recorded is None:
            return any(not _since(p, measured) for p in inputs)
        carriers = {name for name in recorded if name.endswith(".msh")}
        if meshes and {p.name for p in meshes} != carriers:
            return True
        return any(recorded.get(p.name) != fingerprint(p) for p in inputs)
    except (OSError, ValueError):
        # ValueError: replaced by a simulation with no envelope.
        return True


def missing_inputs(pm, sid: str, simulation: str) -> list[str]:
    """What a measurement here was made from and is gone, so that it cannot be repeated."""
    gone = [str(p) for p in tract_inputs(pm, sid) if not p.exists()]
    try:
        carrier_meshes(pm, sid, simulation)
    except FileNotFoundError as exc:
        gone.append(str(exc))
    return gone


@functools.lru_cache(maxsize=4096)
def _contents(trx: str, _fingerprint: str) -> dict:
    """What *trx* holds of what a record says: its streamlines, their edges and their medians;
    ``{}`` when it is damaged or lacks one of them."""
    try:
        ids = read_dps(trx, "edge_id")
        values = {k: read_dps(trx, k) for k in MEDIANS}
        return {
            "n_selected": len(ids),
            "edges": {str(e) for e in ids.tolist() if e >= 0},
            **{k: float(np.median(v)) for k, v in values.items()},
        }
    except DAMAGED:
        return {}


def _confirmed(record: dict, trx: Path) -> bool:
    """*record*, an earlier version's, was made of the values that *trx* holds."""
    held = _contents(str(trx), fingerprint(trx))
    return (
        record.get("n_selected") == held.get("n_selected")
        and set(record.get("edges", held["edges"])) == held["edges"]
        # Stored in single precision there.
        and all(
            np.isclose(record[k]["median"], held[k], 1e-5, equal_nan=True)
            for k in MEDIANS
        )
    )


def record_of(trx: Path) -> dict | None:
    """What ``summary.json`` says of *trx*; ``None`` unless it is known to be of that very file."""
    record = (read_summary(trx.parent).get("bundles") or {}).get(trx.stem)
    if not record or not trx.is_file():
        return None
    try:
        if TRX_FINGERPRINT in record:
            return record if record[TRX_FINGERPRINT] == fingerprint(trx) else None
        return record if _confirmed(record, trx) else None
    except (KeyError, OSError, TypeError):  # nothing to compare, or it cannot be read
        return None


def edges_json_explains(trx: Path) -> bool:
    """``edges.json`` says what the edge ids in *trx* are, whose record is from before records did."""
    return _since(trx, trx.with_name("edges.json"))


def with_inputs(
    record: dict, measured: Path, inputs: dict, pm, sid: str, sim: str
) -> dict:
    """*record* as the next ``summary.json`` keeps it: an earlier version's gets the *inputs* that
    are there now if by the dates it was measured from them, or none, and is then out of date for
    good. From now on a copy that keeps no dates can say nothing else."""
    if INPUT_FINGERPRINTS in record:
        return record
    changed = _changed(None, measured, pm, sid, sim)
    return {**record, INPUT_FINGERPRINTS: {} if changed else inputs}


def bundle_problem(pm, sid: str, simulation: str, name: str) -> str:
    """Why ``<name>.trx`` of *simulation* cannot be used; empty when it can."""
    trx = Path(pm.sim_tract(sid, simulation), f"{name}.trx")
    if not trx.is_file():
        return "it has not been measured in this simulation"
    record = record_of(trx)
    if record is None:
        why = "damaged or incomplete"
        try:
            if _contents(str(trx), fingerprint(trx)):
                return "its measurement was interrupted"
        except OSError as exc:
            why = exc.strerror or why
        return f"its file cannot be read ({why})"
    if "edges" not in record and not edges_json_explains(trx):
        return "an earlier version measured it, and what it recorded of its connections is gone"
    if _changed(record.get(INPUT_FINGERPRINTS), trx, pm, sid, simulation):
        return "the simulation or the tractography changed since it was measured"
    return ""


def whole_tractogram_problem(pm, sid: str, simulation: str) -> str:
    """Why *simulation* has no usable whole-tractogram measurement; empty when it has one.

    It covers ``edges.json`` and all that is written with it: the connectomes, the profiles and
    ``summary.json``'s ``top_edges``. A network's own run refreshes none of them.
    """
    edges = Path(pm.sim_tract(sid, simulation), "edges.json")
    if not edges.is_file():
        return "the whole tractogram has not been measured in this simulation"
    recorded = read_summary(edges.parent).get(INPUT_FINGERPRINTS)
    if _changed(recorded, edges, pm, sid, simulation):
        return "the simulation or the tractography changed since the whole tractogram was measured"
    return ""


def is_current(sid: str, simulation: str, selection: Selection) -> bool:
    """The simulation already holds *selection*, measured from its inputs as they are now."""
    pm = get_path_manager()
    bundle, table = _outputs(sid, simulation, selection.name)
    if bundle_problem(pm, sid, simulation, selection.name) or not table.is_file():
        return False
    held = record_of(bundle) or {}
    pairs = {frozenset(p) for p in held.get("pairs") or []}
    return held.get("step_mm") == AssessConfig().step_mm and (
        pairs == {frozenset(p) for p in selection.pairs}
    )


def needs_replacing(sid: str, simulation: str, selection: Selection) -> bool:
    """A run would write over what is there under this name, whatever that is."""
    there = any(p.is_file() for p in _outputs(sid, simulation, selection.name))
    return there and not is_current(sid, simulation, selection)


def _write_table(path: Path, header: list[str], rows: list[dict]) -> Path:
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, header, restval="")
        writer.writeheader()
        writer.writerows(rows)
    return path


def _number(value: float) -> str:
    return f"{value:.6g}"


def summary_rows(tables: dict[str, list[dict[str, str]]]) -> list[dict]:
    """One row per subject from its own table's whole-network row, then their plain mean."""
    rows = []
    for sid, (whole, *connections) in tables.items():
        rows.append(
            {
                "Subject": sid,
                "n_connections": len(connections),
                "n_streamlines": int(whole["n_streamlines"]),
                **{key: _number(float(whole[key])) for key in VALUES},
            }
        )
    average = {
        key: _number(
            float(np.mean([float(whole[key]) for whole, *_ in tables.values()]))
        )
        for key in VALUES
    }
    return [*rows, {"Subject": "AVERAGE", **average}]


def connection_rows(
    tables: dict[str, list[dict[str, str]]], asked: list[list[str]]
) -> list[dict]:
    """One row per connection and subject, the connections most subjects have first.

    A connection a subject lacks has empty cells, never zeros. *asked* are the pairs the
    definition names itself: one that no subject has is still listed.
    """
    found: dict[frozenset, dict[str, dict[str, str]]] = {}
    names: dict[frozenset, tuple[str, str]] = {}
    for sid, (_, *connections) in tables.items():
        for row in connections:
            key = frozenset((row["region_a"], row["region_b"]))
            names.setdefault(key, (row["region_a"], row["region_b"]))
            found.setdefault(key, {})[sid] = row
    for a, b in asked:
        names.setdefault(frozenset((a, b)), (a, b))
        found.setdefault(frozenset((a, b)), {})
    rows = []
    for key in sorted(found, key=lambda k: (-len(found[k]), names[k])):
        for sid in tables:
            out = {
                "region_a": names[key][0],
                "region_b": names[key][1],
                "n_subjects": len(found[key]),
                "Subject": sid,
            }
            row = found[key].get(sid)
            if row:
                out["n_streamlines"] = row["n_streamlines"]
                out.update({k: _number(float(row[k])) for k in VALUES})
            rows.append(out)
    return rows


def run_group_network(
    subject_ids: list[str],
    simulation: str,
    network: NetworkDefinition,
    output_dir: str | os.PathLike | None = None,
) -> GroupNetworkResult:
    """Measure one network in several subjects, each on its own fibers, and compare them.

    Every subject is checked first, so nothing runs when one cannot be measured. A subject whose
    simulation already holds this network, up to date, is read as it is; the others run the
    ``assess`` stage, which writes the subject's own network analysis as a single run does.

    Args:
        subject_ids: Subjects (without ``sub-``); each counts once.
        simulation: Simulation folder name, shared by all subjects.
        network: The network's definition.
        output_dir: Output folder; by default a new
            ``derivatives/ti-toolbox/group_analysis/<simulation>_network_<name>_<timestamp>/``.

    Returns:
        The paths of ``group_summary.csv``, ``group_connections.csv`` and
        ``group_comparison.pdf``.

    Raises:
        ValueError: ``sub-<id>: ...``, see :func:`resolve_cohort`.
    """
    from tit.analyzer.group import (
        _detach_log_handler,
        _resolve_output_dir,
        comparison_plot,
    )
    from tit.logger import add_file_handler

    with track_operation(const.TELEMETRY_OP_GROUP_ANALYSIS):
        cohort = resolve_cohort(subject_ids, simulation, network)
        if not cohort:
            raise ValueError("a group analysis needs at least one subject")
        out = _resolve_output_dir(output_dir, group_run_name(simulation, network))
        stamp = time.strftime("%Y%m%d_%H%M%S")
        handler = add_file_handler(out / f"group_analysis_{stamp}.log")
        try:
            logger.info("Group network analysis: %s in %s", network, simulation)
            tables = {}
            for sid, selection in cohort.items():
                if is_current(sid, simulation, selection):
                    logger.info("sub-%s: already measured, up to date", sid)
                else:
                    logger.info("sub-%s: measuring", sid)
                    cfg = AssessConfig(simulations=[simulation], selections=[selection])
                    try:
                        run_assess(sid, cfg)
                    except (OSError, ValueError) as exc:
                        raise ValueError(f"sub-{sid}: {exc}") from exc
                table = _outputs(sid, simulation, network.name)[1]
                tables[sid] = read_connections_csv(table)
            summary = summary_rows(tables)
            summary_path = _write_table(
                out / "group_summary.csv",
                ["Subject", "n_connections", "n_streamlines", *VALUES],
                summary,
            )
            connections_path = _write_table(
                out / "group_connections.csv",
                ["region_a", "region_b", "n_subjects", "Subject", "n_streamlines"]
                + list(VALUES),
                connection_rows(tables, network.pairs),
            )
            plot = comparison_plot(
                list(tables),
                {
                    label: np.array([float(t[0][key]) for t in tables.values()])
                    for label, key in zip(_PANELS, VALUES)
                },
                f"{network.name}: median over each subject's streamlines",
                out,
            )
            logger.info("Group tables and figure written to %s", out)
            return GroupNetworkResult(summary_path, connections_path, plot)
        finally:
            _detach_log_handler(handler)
