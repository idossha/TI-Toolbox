"""Which names :func:`tit.paths.is_junk` treats as OS junk, and the two helpers built on it.

What this pins (2026-12-18)
    The names macOS, Windows, Linux desktops and NAS boxes write into folders on their own
    (Finder, Explorer, Spotlight, the Trash, NFS/FUSE, Synology), from GitHub's gitignore
    templates (``Global/macOS.gitignore``, ``Global/Windows.gitignore``,
    ``Global/Linux.gitignore``), are junk. Names that only look like them -- editor backups,
    ``Icons``, ``desktop.ini.txt``, a leading underscore -- are real user files and must stay.

How
    Two hand-written tables (groundTruth: authored -- the names come from those templates, not
    from the code). ``iter_real`` and ``has_real_entries`` run on folders in ``tmp_path``.

Run: .venv/bin/python -m pytest tests/test_junk_names.py -q -p no:cacheprovider
"""

from __future__ import annotations

import pytest

from tit.paths import has_real_entries, is_junk, iter_real

JUNK = [
    ".DS_Store",
    "._T1w.nii.gz",
    "._",
    ".AppleDouble",
    ".LSOverride",
    ".Spotlight-V100",
    ".Trashes",
    ".fseventsd",
    ".TemporaryItems",
    ".DocumentRevisions-V100",
    ".VolumeIcon.icns",
    ".com.apple.timemachine.donotpresent",
    ".Trash-1000",
    ".nfs0000000001234",
    ".fuse_hidden0000000100000001",
    ".directory",
    "Icon\r",
    "__MACOSX",
    "Network Trash Folder",
    "Temporary Items",
    "Thumbs.db",
    "thumbs.db",
    "ehthumbs.db",
    "ehthumbs_vista.db",
    "desktop.ini",
    "Desktop.ini",
    "DESKTOP.INI",
    "$RECYCLE.BIN",
    "System Volume Information",
    "@eaDir",
    "~$report.docx",
    "~$montages.csv",
]

REAL = [
    "sub-01~backup.nii.gz",
    "notes.txt~",
    "Icons",
    "Icon",
    "desktop.ini.txt",
    "_T1w.nii.gz",
    "Thumbs.db.bak",
    "my~$file",
    "nohup.out",
    "bash.exe.stackdump",
    "T1w.nii.gz",
    "sub-ernie",
    "__init__.py",
    "MACOSX",
]


@pytest.mark.parametrize("name", JUNK, ids=repr)
def test_os_junk_name_is_junk(name):
    assert is_junk(name)


@pytest.mark.parametrize("name", REAL, ids=repr)
def test_a_look_alike_user_file_is_not_junk(name):
    assert not is_junk(name)


def test_iter_real_skips_junk_and_sorts(tmp_path):
    for name in ("b.nii.gz", "a.nii.gz", ".DS_Store", "._a.nii.gz", "Thumbs.db"):
        (tmp_path / name).write_bytes(b"")
    (tmp_path / "__MACOSX").mkdir()
    (tmp_path / "c").mkdir()
    assert [p.name for p in iter_real(tmp_path)] == ["a.nii.gz", "b.nii.gz", "c"]
    assert iter_real(str(tmp_path))[0] == tmp_path / "a.nii.gz"


def test_has_real_entries_ignores_a_folder_of_junk(tmp_path):
    assert not has_real_entries(tmp_path)
    for name in (".DS_Store", "._x", "Thumbs.db", "desktop.ini", "~$x.docx"):
        (tmp_path / name).write_bytes(b"")
    (tmp_path / "__MACOSX").mkdir()
    assert not has_real_entries(tmp_path)
    (tmp_path / "x").write_bytes(b"")
    assert has_real_entries(str(tmp_path))
