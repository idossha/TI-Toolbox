#!/usr/bin/env python3
"""Does a change need the site's full checks, or are the quick ones enough?

The full checks (check_home.py, check_learn.py, check_montage.py) drive the live scenes for half an hour, which no
corrected typo or new guide picture can break. Reads the changed paths, one a line, and prints ``full=true`` or
``full=false`` for the workflow, and on stderr the paths that asked for the full checks::

    git diff --name-only --no-renames origin/main | python docs/tests/check_scope.py

Under docs/ only the paths of QUICK are quick: a file nobody thought of gets the full checks, never fewer. An empty list
is full too, since it is also what a failed diff leaves. Outside docs/ nothing is part of a live scene but FULL.
"""

from __future__ import annotations

import sys

# Text and pictures of the guide, the changelog and the developer pages, and the data only they read.
QUICK = (
    "docs/README.md",
    "docs/_data/atlases.json",
    "docs/_data/github.yml",
    "docs/_data/nav.yml",
    "docs/_data/publications.yml",
    "docs/_data/tissue_conductivity.json",
    "docs/api/",
    "docs/api_mkdocs/",
    "docs/assets/imgs/",
    "docs/dev/",
    "docs/learn/references.md",
    "docs/learn/terms.md",
    "docs/notes/",
    "docs/releases/",
    "docs/wiki/",
)
# These win over QUICK: the pictures the scenes stand on, and what defines or feeds the full checks.
FULL = (
    ".github/workflows/deploy-docs.yml",
    "docs/assets/imgs/home/",
    "docs/assets/imgs/learn/",
    "tests/site_explorer/",
)


def needs_full(path: str) -> bool:
    if path.startswith(FULL):
        return True
    return path.startswith("docs/") and not path.startswith(QUICK)


def main() -> int:
    paths = [line.strip() for line in sys.stdin if line.strip()]
    reasons = [p for p in paths if needs_full(p)]
    for path in reasons[:20]:
        print(f"full checks for {path}", file=sys.stderr)
    if not paths:
        print("full checks: no list of changed files", file=sys.stderr)
    print(f"full={'true' if reasons or not paths else 'false'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
