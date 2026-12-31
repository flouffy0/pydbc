"""Validate release version and changelog metadata before merging to main."""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

_VERSION_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
_TAG_RE = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")


@dataclass(frozen=True, order=True, slots=True)
class Version:
    major: int
    minor: int
    patch: int

    def __str__(self) -> str:
        return f"{self.major}.{self.minor}.{self.patch}"


class ReleaseMetadataError(Exception):
    """Raised when release metadata is missing or invalid."""


def parse_version(raw: str) -> Version:
    match = _VERSION_RE.fullmatch(raw.strip())
    if match is None:
        raise ReleaseMetadataError(f"unsupported release version {raw!r}; expected MAJOR.MINOR.PATCH")
    major, minor, patch = (int(part) for part in match.groups())
    return Version(major, minor, patch)


def parse_tag(raw: str) -> Version | None:
    match = _TAG_RE.fullmatch(raw.strip())
    if match is None:
        return None
    major, minor, patch = (int(part) for part in match.groups())
    return Version(major, minor, patch)


def read_version(root: Path) -> Version:
    path = root / "pyproject.toml"
    try:
        payload = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ReleaseMetadataError(f"cannot read {path}: {exc}") from exc
    project = payload.get("project")
    if not isinstance(project, dict) or not isinstance(project.get("version"), str):
        raise ReleaseMetadataError("pyproject.toml is missing project.version")
    return parse_version(project["version"])


def changelog_has_entry(path: Path, version: Version) -> bool:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return False
    pattern = re.compile(rf"^##\s+\[?{re.escape(str(version))}\]?(?:\s|$)", re.MULTILINE)
    return pattern.search(text) is not None


def git_tags(root: Path) -> tuple[str, ...]:
    git = shutil.which("git")
    if git is None:
        raise ReleaseMetadataError("git executable was not found")
    try:
        completed = subprocess.run(  # noqa: S603 - fixed local git command
            [git, "tag", "--list", "v*"],
            cwd=root,
            text=True,
            capture_output=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ReleaseMetadataError(f"cannot list git tags: {exc}") from exc
    if completed.returncode != 0:
        raise ReleaseMetadataError(f"cannot list git tags: {completed.stderr.strip()}")
    return tuple(line.strip() for line in completed.stdout.splitlines() if line.strip())


def evaluate_release(root: Path, tags: Iterable[str]) -> list[str]:
    errors: list[str] = []
    try:
        version = read_version(root)
    except ReleaseMetadataError as exc:
        return [str(exc)]
    tag_values = [tag.strip() for tag in tags if tag.strip()]
    parsed_tags = [value for tag in tag_values if (value := parse_tag(tag)) is not None]
    expected_tag = f"v{version}"
    if expected_tag in tag_values:
        errors.append(f"tag {expected_tag} already exists")
    if parsed_tags and version <= max(parsed_tags):
        errors.append(f"version {version} must be greater than latest tag v{max(parsed_tags)}")
    if not changelog_has_entry(root / "CHANGELOG.md", version):
        errors.append(f"CHANGELOG.md has no heading for version {version}")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        tags = git_tags(root)
        errors = evaluate_release(root, tags)
    except ReleaseMetadataError as exc:
        print(f"release metadata check failed: {exc}", file=sys.stderr)
        return 1
    if errors:
        for error in errors:
            print(f"release metadata check failed: {error}", file=sys.stderr)
        return 1
    version = read_version(root)
    print(f"release metadata ok: {version} (tag v{version} not present; changelog entry found)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
