"""Evidence-root initialization, boundary enforcement, and capacity checks."""

from __future__ import annotations

import os
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

LAYOUT = ("staging", "raw", "quarantine", "validated", "exports", "tmp", "diagnostics")


@dataclass(frozen=True)
class Capacity:
    free_bytes: int
    total_bytes: int
    free_inodes: int | None


def contained_path(root: Path, candidate: Path) -> Path:
    canonical_root = root.resolve(strict=True)
    if candidate.is_symlink():
        raise ValueError("symlink paths are not permitted under the evidence root")
    resolved = candidate.resolve(strict=False)
    try:
        resolved.relative_to(canonical_root)
    except ValueError as exc:
        raise ValueError("path escapes the approved evidence root") from exc
    return resolved


def initialize_evidence_root(root: Path, *, production: bool, minimum_free_bytes: int = 1024**3) -> Capacity:
    if root.is_symlink():
        raise ValueError("evidence root must not be a symlink")
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not root.is_dir():
        raise ValueError("evidence root must be a directory")
    mode = stat.S_IMODE(root.stat().st_mode)
    if production and os.name == "posix" and mode & 0o077:
        raise ValueError("production evidence root must not grant group or other access")
    for name in LAYOUT:
        child = root / name
        if child.is_symlink():
            raise ValueError(f"evidence directory must not be a symlink: {name}")
        child.mkdir(mode=0o700, exist_ok=True)
        contained_path(root, child)
    usage = shutil.disk_usage(root)
    if usage.free < minimum_free_bytes:
        raise ValueError(f"evidence filesystem has only {usage.free} free bytes")
    free_inodes: int | None = None
    if hasattr(os, "statvfs"):
        free_inodes = os.statvfs(root).f_favail
        if free_inodes < 1_024:
            raise ValueError(f"evidence filesystem has only {free_inodes} free inodes")
    return Capacity(usage.free, usage.total, free_inodes)


def atomic_publish(staged: Path, destination: Path, root: Path) -> None:
    source = contained_path(root, staged)
    target = contained_path(root, destination)
    if source.is_symlink() or not source.is_file():
        raise ValueError("staged evidence must be a regular file")
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if target.exists() or target.is_symlink():
        raise FileExistsError(f"refusing evidence collision: {target.name}")
    if source.stat().st_dev != target.parent.stat().st_dev:
        raise ValueError("atomic evidence publication requires the same filesystem")
    source.replace(target)


__all__ = ["Capacity", "LAYOUT", "atomic_publish", "contained_path", "initialize_evidence_root"]
