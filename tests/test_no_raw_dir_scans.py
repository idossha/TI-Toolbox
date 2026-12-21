"""No directory scan under ``tit/`` reads a folder without skipping OS junk files.

What this pins (2026-12-18)
    ``os.listdir``, ``os.scandir``, ``os.walk``, ``Path.iterdir`` and ``Path.glob``/``rglob``
    return ``.DS_Store``, ``._<name>`` AppleDouble files, ``Thumbs.db`` and the rest of
    :func:`tit.paths.is_junk`'s list. (Module ``glob.glob`` skips dot-names but still
    returns ``Thumbs.db``.) Each scan must filter through ``is_junk``/``iter_real``/
    ``has_real_entries`` within two lines before or five after (a comprehension's or loop's filter),
    or say why it need not with ``# junk-ok: <reason>`` on the line or the one above. A glob
    whose last path component starts with a literal character
    (``"simnibs_simulation_*.log"``), or a module ``glob.glob`` over ``"*.<ext>"``, cannot
    match a junk name and passes as is.

How
    Reads ``tit/**/*.py`` off disk, line by line; no import. The self-tests drive each rule red.

Run: .venv/bin/python -m pytest tests/test_no_raw_dir_scans.py -q -p no:cacheprovider
"""

from __future__ import annotations

import re
from pathlib import Path

TIT = Path(__file__).resolve().parents[1] / "tit"
SCAN = re.compile(r"\b(?:iterdir|listdir|scandir|glob|rglob)\(|\bos\.walk\(")
FILTERS = ("is_junk", "iter_real", "has_real_entries")
ESCAPE = "# junk-ok:"
STRING = re.compile(r"""f?(["'])(.*?)\1""")
#: Files whose every scan reads a folder only the app writes, with the reason.
ALLOWLIST = {
    "paths.py": "defines is_junk, iter_real and has_real_entries",
    "jobs/locks.py": "the app's own lock folder; each entry is parsed and validated",
    "jobs/registry.py": "the app's own job folder; each name is validated as a job id",
    "server/proposals.py": "the app's own proposals folder; each name is validated",
}


def _safe_glob(line: str) -> bool:
    """``True`` if the line's glob pattern cannot match a junk name.

    Its last path component starts with a literal character, or it is module ``glob.glob``
    (which skips dot-names) over an extension pattern such as ``"*.nii*"``.
    shortcut: a ``~$`` Office lock file can still match ``glob.glob("*.csv")``; no such
    pattern exists in tit/ today.
    """
    if not re.search(r"\b(?:r?glob)\(", line):
        return False
    literals = [m.group(2) for m in STRING.finditer(line)]
    if not literals:
        return False
    last = literals[-1].rsplit("/", 1)[-1]
    if "glob.glob(" in line and last.startswith("*.") and last[2:3].isalnum():
        return True
    return bool(last) and last[0] not in "*?[{."


def violations(sources: dict[str, str]) -> list[str]:
    """``file:line: text`` for every unfiltered scan in *sources* (relative path to text)."""
    found = []
    for rel, text in sorted(sources.items()):
        if rel in ALLOWLIST:
            continue
        lines = text.splitlines()
        for i, line in enumerate(lines):
            escaped = ESCAPE in line or (i > 0 and ESCAPE in lines[i - 1])
            code = "" if escaped else line.split("#", 1)[0]
            if not SCAN.search(code):
                continue
            window = "\n".join(lines[max(0, i - 2) : i + 6])
            if any(f in window for f in FILTERS) or _safe_glob(code):
                continue
            found.append(f"{rel}:{i + 1}: {line.strip()}")
    return found


def _tit_sources() -> dict[str, str]:
    return {
        str(p.relative_to(TIT)): p.read_text(encoding="utf-8")
        for p in TIT.rglob("*.py")
    }


def test_tit_has_sources_to_check():
    assert len(_tit_sources()) > 100


def test_every_tit_directory_scan_skips_junk():
    found = violations(_tit_sources())
    assert not found, (
        "Directory scans that do not skip OS junk files; filter through "
        "tit.paths.is_junk / iter_real / has_real_entries, or add "
        "'# junk-ok: <reason>':\n" + "\n".join(found)
    )


def test_guard_flags_a_raw_listdir():
    assert violations({"m.py": "names = os.listdir(d)\n"}) == [
        "m.py:1: names = os.listdir(d)"
    ]


def test_guard_flags_iterdir_scandir_walk_and_wildcard_globs():
    src = "\n".join(
        [
            "a = list(p.iterdir())",
            "",
            "",
            "",
            "b = os.scandir(d)",
            "",
            "",
            "",
            "for _ in os.walk(d): pass",
            "",
            "",
            "",
            'c = p.glob("*.msh")',
            "",
            "",
            "",
            'e = glob.glob(os.path.join(d, "*"))',
        ]
    )
    assert [v.split(":")[1] for v in violations({"m.py": src})] == [
        "1",
        "5",
        "9",
        "13",
        "17",
    ]


def test_guard_accepts_filters_escapes_and_literal_globs():
    src = "\n".join(
        [
            "a = [n for n in os.listdir(d)",
            "     if not is_junk(n)]",
            "b = iter_real(d)",
            "c = os.listdir(d)  # junk-ok: app-owned folder",
            "# junk-ok: app-owned folder",
            "g = os.scandir(d)",
            'e = p.glob("simnibs_simulation_*.log")',
            'f = glob.glob(os.path.join(d, "sub-*"))',
        ]
    )
    assert violations({"m.py": src}) == []


def test_guard_ignores_scans_in_comments_but_not_a_dotted_pattern():
    src = '# os.listdir(d) is unsafe\nx = p.glob(".tit-*")\n'
    assert violations({"m.py": src}) == ['m.py:2: x = p.glob(".tit-*")']


def test_guard_fails_on_a_planted_violation(tmp_path):
    (tmp_path / "bad.py").write_text("import os\nnames = os.listdir('.')\n")
    sources = {p.name: p.read_text() for p in tmp_path.glob("*.py")}
    assert violations(sources) == ["bad.py:2: names = os.listdir('.')"]
