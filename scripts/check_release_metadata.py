"""Validate release version and changelog metadata before merging to main."""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, override

if TYPE_CHECKING:
    from collections.abc import Iterable

_VERSION_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
_TAG_RE = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")


@dataclass(frozen=True, order=True, slots=True)
class Version:
    """Semantic version components with numeric ordering."""

    major: int
    minor: int
    patch: int

    @override
    def __str__(self) -> str:
        """Return the canonical major.minor.patch version string."""
        return f"{self.major}.{self.minor}.{self.patch}"


class ReleaseMetadataError(Exception):
    """Raised when release metadata is missing or invalid."""


def parse_version(raw: str) -> Version:
    """Parse a MAJOR.MINOR.PATCH version string."""
    match = _VERSION_RE.fullmatch(raw.strip())
    if match is None:
        msg = f"unsupported release version {raw!r}; expected MAJOR.MINOR.PATCH"
        raise ReleaseMetadataError(msg)
    major, minor, patch = (int(part) for part in match.groups())
    return Version(major, minor, patch)


def parse_tag(raw: str) -> Version | None:
    """Parse a v-prefixed version tag or return None."""
    match = _TAG_RE.fullmatch(raw.strip())
    if match is None:
        return None
    major, minor, patch = (int(part) for part in match.groups())
    return Version(major, minor, patch)


def read_version(root: Path) -> Version:
    """Read and parse project.version from pyproject.toml."""
    path = root / "pyproject.toml"
    try:
        payload = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        msg = f"cannot read {path}: {exc}"
        raise ReleaseMetadataError(msg) from exc
    project = payload.get("project")
    if not isinstance(project, dict) or not isinstance(project.get("version"), str):
        msg = "pyproject.toml is missing project.version"
        raise ReleaseMetadataError(msg)
    return parse_version(project["version"])


def changelog_has_entry(path: Path, version: Version) -> bool:
    """Return whether CHANGELOG.md has a heading for version."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return False
    pattern = re.compile(rf"^##\s+\[?{re.escape(str(version))}\]?(?:\s|$)", re.MULTILINE)
    return pattern.search(text) is not None


def git_tags(root: Path) -> tuple[str, ...]:
    """Return all v-prefixed git tags in the repository."""
    git = shutil.which("git")
    if git is None:
        msg = "git executable was not found"
        raise ReleaseMetadataError(msg)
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
        msg = f"cannot list git tags: {exc}"
        raise ReleaseMetadataError(msg) from exc
    if completed.returncode != 0:
        msg = f"cannot list git tags: {completed.stderr.strip()}"
        raise ReleaseMetadataError(msg)
    return tuple(line.strip() for line in completed.stdout.splitlines() if line.strip())


def evaluate_release(root: Path, tags: Iterable[str]) -> list[str]:
    """Return release metadata errors for the current tree and tags."""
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
    """Validate release metadata and return a process exit code."""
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
