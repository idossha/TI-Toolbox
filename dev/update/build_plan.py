#!/usr/bin/env python3
"""Resolve build identities without mutating public version or update metadata."""

import argparse
import json
import os
from pathlib import Path
import re


def build_plan(
    root: Path, mode: str, ref: str, sha: str, image_tag: str = ""
) -> dict[str, str]:
    """Resolve the reusable version image; public releases still require a stable tag."""
    if mode not in {"build", "release"}:
        raise ValueError("mode must be build or release")
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ValueError("source SHA must be a full 40-character commit")
    version = json.loads((root / "desktop/package.json").read_text())["version"]
    python_version = re.search(
        r'^__version__\s*=\s*"([^"]+)"', (root / "tit/__init__.py").read_text(), re.M
    )
    if not python_version:
        raise ValueError("tit/__init__.py has no version")
    lock = json.loads((root / "desktop/package-lock.json").read_text())
    runtime_versions = [
        version,
        python_version[1],
        lock.get("version"),
        lock.get("packages", {}).get("", {}).get("version"),
    ]
    if not version or any(value != version for value in runtime_versions):
        raise ValueError(
            f"runtime package and lock versions must agree: {runtime_versions}"
        )
    image_version = version.split("-", 1)[0]
    if not re.fullmatch(
        r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)", image_version
    ):
        raise ValueError("runtime version must start with X.Y.Z")
    expected_image = f"v{image_version}"
    if image_tag and image_tag != expected_image:
        raise ValueError(f"application image tag must be {expected_image}")
    if mode == "release":
        compose = re.search(
            r"image: idossha/ti-toolbox:\$\{TIT_IMAGE_TAG:-([^}]+)\}",
            (root / "docker-compose.yml").read_text(),
        )
        wheel_image = re.search(
            r'BUILTIN_SPEC = StackSpec\(\s*image="idossha/ti-toolbox:\$\{TIT_IMAGE_TAG:-([^}]+)\}"',
            (root / "tit/launch.py").read_text(),
        )
        if not re.fullmatch(
            r"refs/tags/v(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)", ref
        ):
            raise ValueError(
                "release mode requires a stable vX.Y.Z tag, never a branch"
            )
        expected = ref.removeprefix("refs/tags/v")
        metadata_version = re.search(
            r'^__version__\s*=\s*"([^"]+)"', (root / "version.py").read_text(), re.M
        )
        versions = [
            version,
            python_version[1],
            metadata_version[1] if metadata_version else None,
            lock.get("version"),
            lock.get("packages", {}).get("", {}).get("version"),
        ]
        if any(value != expected for value in versions):
            raise ValueError(
                f"release version sites must all equal {expected}: {versions}"
            )
        if not (root / f"docs/releases/v{version}.md").is_file():
            raise ValueError("release requires authored docs/releases/vX.Y.Z.md")
        check_highlights((root / f"docs/releases/v{version}.md").read_text())
        if (compose[1] if compose else None) != expected_image or (
            wheel_image[1] if wheel_image else None
        ) != expected_image:
            raise ValueError(
                f"compose and installed-wheel image defaults must both equal {expected_image}"
            )
    return {
        "mode": mode,
        "version": version,
        "python_version": python_version[1],
        "image_tag": expected_image,
        "sha": sha,
    }


def check_highlights(page: str) -> None:
    """Refuse a release page whose Highlights the update popup could not show whole.

    The app (``releaseHighlights`` in desktop/src/main/updates.ts) and the website's Releases page
    both show these bullets, so they are written once, as ``- **Title.** One sentence.``
    """
    section = re.search(r"^#### Highlights\n(.*?)(?=^#|\Z)", page, re.M | re.S)
    lines = re.findall(r"^- .*(?:\n {2,}\S.*)*", section[1], re.M) if section else []
    if not 1 <= len(lines) <= 4:
        raise ValueError(
            "release page needs '#### Highlights' with one to four bullets"
        )
    for line in lines:
        bullet = re.fullmatch(r"- \*\*([^*]+)\*\* (.+)", " ".join(line.split()))
        text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", bullet[2]) if bullet else ""
        if not re.fullmatch(r"(?:[^.!?]|[.!?](?=\S))+[.!?]", text) or len(text) > 130:
            raise ValueError(
                f"highlight must be '- **Title.** One sentence.', at most 130 characters: {line}"
            )


def stage_compose(content: str, image_tag: str) -> str:
    """Pin the CI installer's fallback to the manually published application version image."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]{0,127}", image_tag):
        raise ValueError("invalid image tag")
    staged, count = re.subn(
        r"image: idossha/ti-toolbox:\$\{TIT_IMAGE_TAG:-[^}]+\}",
        f"image: idossha/ti-toolbox:${{TIT_IMAGE_TAG:-{image_tag}}}",
        content,
    )
    if count != 1:
        raise ValueError("compose must contain exactly one toolbox image default")
    return staged


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[2],
        help="Candidate source checkout (control workflow may be newer)",
    )
    parser.add_argument("--mode", required=True)
    parser.add_argument("--ref", required=True)
    parser.add_argument("--sha", required=True)
    parser.add_argument("--image-tag", default="")
    parser.add_argument(
        "--stage-compose",
        action="store_true",
        help="CI only: stage this build image default for packaging",
    )
    args = parser.parse_args()
    try:
        result = build_plan(
            args.root,
            args.mode,
            args.ref,
            args.sha,
            args.image_tag,
        )
    except (ValueError, OSError, KeyError) as exc:
        parser.exit(1, f"build plan: {exc}\n")
    if args.stage_compose:
        compose = args.root / "docker-compose.yml"
        compose.write_text(stage_compose(compose.read_text(), result["image_tag"]))
    print(json.dumps(result, indent=2))
    if output := os.environ.get("GITHUB_OUTPUT"):
        with open(output, "a", encoding="utf-8") as stream:
            stream.write("".join(f"{key}={value}\n" for key, value in result.items()))


if __name__ == "__main__":
    main()
