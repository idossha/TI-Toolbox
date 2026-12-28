"""A measured network's ``.trx`` and the record of it, as v3.2.0 wrote them: no fingerprint.

The record's numbers are the ones authored here, not read back from the file.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

import numpy as np

MEDIANS = {"length_mm": 20.0, "ti_along_mean": 0.1, "ti_along_max": 0.2}


def synthetic():
    """``dev/tract_synthetic.py``, whose TRX writer is not the code under test."""
    import importlib.util

    source = Path(__file__).resolve().parents[1] / "dev" / "tract_synthetic.py"
    spec = importlib.util.spec_from_file_location("tract_synthetic", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def older_record(n_streamlines: int, **more) -> dict:
    """What v3.2.0 recorded of a file by :func:`write_measured` or with its values."""
    medians = {
        key: {"median": value, "p25": 0.75 * value, "p75": 1.25 * value}
        for key, value in MEDIANS.items()
    }
    return {"n_selected": n_streamlines, **medians, **more}


def write_measured(path: Path, edge_id: list[int], **more) -> dict:
    """The part of a ``.trx`` that a record is of, one streamline per *edge_id*; its record."""
    n = len(edge_id)
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("dps/edge_id.int32", np.array(edge_id, "<i4").tobytes())
        for key, value in MEDIANS.items():
            values = np.linspace(0.5 * value, 1.5 * value, n) if n > 1 else [value]
            archive.writestr(f"dps/{key}.float32", np.array(values, "<f4").tobytes())
    return older_record(n, **more)
