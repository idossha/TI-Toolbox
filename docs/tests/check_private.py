#!/usr/bin/env python3
"""Fail the docs build when the built site carries a home folder, an account name or an e-mail.

A public page once showed a home folder in a quoted log, and a render's PNG carried the
``.blend`` file it came from (``/Users/<account>/...``) in a text chunk nobody sees. This guard
reads every file in the built site as bytes (pages, scripts, notebooks, search indexes and the
metadata inside pictures) and every file's name:

* a home folder (``/Users/x``, ``/home/x``, ``C:\\Users\\x``) whose account is not a placeholder;
* the account running the check, as a word (locally only: on CI it is a generic name), and any
  ``--name`` given;
* an e-mail address other than the published contacts.

What a picture shows (text drawn in its pixels) is not read: only its name and metadata.

    python docs/tests/check_private.py _site [--name ACCOUNT ...]

Exit status: 0 clean, 1 something private, 2 no site.
"""

from __future__ import annotations

import getpass
import os
import re
import sys
from pathlib import Path
from typing import Sequence

# Placeholder accounts the guide writes on purpose, the generic ones of CI and containers, and
# one a vendored library uses.
PLACEHOLDERS = {"you", "me", "yourname", "your-name", "your_name", "user", "username", "name", "...", "runner", "root", "web_user", "shared"}
# Addresses that may appear: the maintainer's published contact (footer and About), Git's SSH
# user, and the authors of vendored libraries in the API reference's licence headers.
PUBLISHED = {"ihaber@wisc.edu", "albantakis@wisc.edu", "awjackson2@wisc.edu", "git@github.com"}
VENDORED = {"martin.donath@squidfunk.com": "api/assets/", "taku@chasen.org": "api/assets/"}

HOME = re.compile(rb"(?<![A-Za-z0-9_.-])(?:/Users/|/home/|[A-Za-z]:\\\\?Users\\\\?)([A-Za-z0-9._-]+)")
# Lower-case domain and top-level part: random bytes in a picture rarely look like one.
EMAIL = re.compile(rb"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]{2,}@[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,6}\b")


def findings(rel: str, data: bytes, names: re.Pattern | None) -> list[str]:
    """What is private in one file (its site-relative name and its bytes)."""
    found = []
    for m in HOME.finditer(data):
        account = m.group(1).decode(errors="replace")
        if account.lower() not in PLACEHOLDERS and not account.startswith("<"):
            found.append(f"home folder {m.group(0).decode(errors='replace')}")
    if names:
        found += [f"account name {m.group(0).decode()}" for m in names.finditer(data + b"\n" + rel.encode())]
    for m in EMAIL.finditer(data):
        addr = m.group(0).decode(errors="replace")
        if addr.lower() not in PUBLISHED and not rel.startswith(VENDORED.get(addr.lower(), "\0")):
            found.append(f"e-mail address {addr}")
    return list(dict.fromkeys(found))


def word(names: set[str]) -> re.Pattern | None:
    """One pattern matching any of the names as a whole word, any case."""
    if not names:
        return None
    alternatives = b"|".join(re.escape(n.encode()) for n in sorted(names))
    return re.compile(rb"(?<![A-Za-z0-9])(?:" + alternatives + rb")(?![A-Za-z0-9])", re.I)


def main(argv: Sequence[str] | None = None, log=print) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    names: set[str] = set()
    while len(args) > 1 and args[-2] == "--name":
        names.add(args.pop())
        args.pop()
    if len(args) != 1:
        print("usage: python docs/tests/check_private.py SITE [--name ACCOUNT ...]", file=sys.stderr)
        return 2
    site = Path(args[0])
    if not (site / "index.html").is_file():
        print(f"error: no built site at {site}", file=sys.stderr)
        return 2
    if not os.environ.get("CI"):
        names.add(getpass.getuser())
    names = {n for n in names if n.lower() not in PLACEHOLDERS}
    pattern = word(names)
    files = [p for p in sorted(site.rglob("*")) if p.is_file()]
    faults = []
    for path in files:
        rel = path.relative_to(site).as_posix()
        faults += [f"{rel}: {f}" for f in findings(rel, path.read_bytes(), pattern)]
    if faults:
        print(f"{len(faults)} private thing(s) in the built site:", file=sys.stderr)
        for f in faults:
            print(f"  {f}", file=sys.stderr)
        return 1
    log(f"Nothing private in {len(files)} files (home folders, {len(names)} account name(s), e-mail addresses).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
