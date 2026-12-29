"""Tractogram files, TRX/TCK through DIPY's ``StatefulTractogram`` (positions in RAS mm);
:func:`write_text`, which like them never leaves half a file; and :func:`fingerprint`.
"""

from __future__ import annotations

import functools
import hashlib
import os
import tempfile

import numpy as np


def _reference(ref):
    """A NIfTI image (or its path) as the tractogram's spatial reference."""
    import nibabel as nib

    return nib.load(ref) if isinstance(ref, (str, os.PathLike)) else ref


def write_text(path: str | os.PathLike, text: str) -> None:
    """Write *text* beside *path* and rename it into place: a killed job leaves the old file, and
    a hidden one."""
    folder, name = os.path.split(path)
    tmp = os.path.join(folder, f".{name}.tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as stream:
        stream.write(text)
    os.replace(tmp, path)


def fingerprint(path: str | os.PathLike) -> str:
    """What tells *path*'s content from another's, whatever its date: its size and a hash of 16
    blocks of 64 KiB, the first, the last and the ones evenly between (all of a file under 1 MiB).

    A ``.trx`` or ``.npz`` is a zip whose last block holds the checksum of every array in it. A
    carrier mesh is over half field values (``E``, then ``magnE``), so about nine of its blocks
    are, and a new simulation changes every one of those values.
    """
    stat = os.stat(path)
    # Its inode and change time too: a file replaced by one of the same size and date has others.
    return _fingerprint(
        os.fspath(path), stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns, stat.st_ino
    )


@functools.lru_cache(maxsize=4096)
def _fingerprint(path: str, size: int, *_stat: int) -> str:
    block, n = 1 << 16, 16
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        if size <= n * block:
            digest.update(stream.read())
        else:
            for k in range(n):
                stream.seek(k * (size - block) // (n - 1))
                digest.update(stream.read(block))
    return f"{size}-{digest.hexdigest()[:32]}"


def save_tractogram(
    path: str,
    streamlines,
    ref,
    data_per_vertex: dict[str, np.ndarray] | None = None,
    data_per_streamline: dict[str, np.ndarray] | None = None,
) -> str:
    """Write *streamlines* (world RAS mm) to ``.trx``/``.tck``/``.trk`` at *path*.

    *data_per_vertex* arrays are (P,) over the concatenated points (stored float32);
    *data_per_streamline* arrays are (S,) (float32, or int32 for integer input). The file
    is written beside *path* and renamed into place, so a reader never sees half a file.
    """
    from dipy.io.stateful_tractogram import Space, StatefulTractogram
    from dipy.io.streamline import save_tractogram as dipy_save

    counts = np.cumsum([len(s) for s in streamlines])[:-1]
    dpp = {
        k: np.split(np.asarray(v, np.float32).reshape(-1, 1), counts)
        for k, v in (data_per_vertex or {}).items()
    }
    dps = {}
    for k, v in (data_per_streamline or {}).items():
        v = np.asarray(v)
        dtype = np.int32 if np.issubdtype(v.dtype, np.integer) else np.float32
        dps[k] = v.astype(dtype).reshape(-1, 1)
    sft = StatefulTractogram(
        [np.asarray(s, np.float32) for s in streamlines],
        _reference(ref),
        Space.RASMM,
        data_per_point=dpp,
        data_per_streamline=dps,
    )
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    suffix = os.path.splitext(path)[1]
    fd, tmp = tempfile.mkstemp(
        prefix=".tmp", suffix=suffix, dir=folder  # hidden: a killed job's is no network
    )
    os.close(fd)
    try:
        dipy_save(sft, tmp, bbox_valid_check=False)
        os.chmod(tmp, 0o644)  # mkstemp creates 0600; the file is a shared output
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return path


def load_streamlines(path: str) -> list[np.ndarray]:
    """Streamlines of a ``.trx``/``.tck``/``.trk`` file, world RAS mm, float64."""
    if path.endswith(".trx"):
        import shutil

        from dipy.io.streamline import load_tractogram

        # trx-python memory-maps the archive read-write, which fails on a read-only
        # mount; a private copy keeps the source untouched.
        with tempfile.TemporaryDirectory() as tmp:
            copy = shutil.copy(path, os.path.join(tmp, "t.trx"))
            sft = load_tractogram(copy, "same", bbox_valid_check=False)
            sft.to_rasmm()
            return [np.array(s, np.float64) for s in sft.streamlines]
    import nibabel as nib

    return [np.asarray(s, np.float64) for s in nib.streamlines.load(path).streamlines]


def save_nifti(data: np.ndarray, affine: np.ndarray, path: str) -> str:
    """Save a NIfTI; ``.nii.gz`` goes through a plain ``.nii`` and stdlib gzip (bind mounts)."""
    from pathlib import Path

    from tit.pre.qsi.dti_extractor import _save_nifti_gz

    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    _save_nifti_gz(data, affine, Path(path))
    return path
