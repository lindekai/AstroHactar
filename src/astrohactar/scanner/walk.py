"""Walk a source read-only. Excluded folders are not entered, symlinks are not followed."""

from __future__ import annotations

import fnmatch
import os
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from astrohactar.core.paths import fs_path, os_path


@dataclass(frozen=True)
class WalkEntry:
    rel: str
    size: int = 0
    mtime_ns: int = 0
    error: str | None = None


def is_excluded(rel: str, patterns: tuple[str, ...]) -> bool:
    """Patterns without '/' match any path part; '**/x/**' matches x at any depth; others match the path."""
    parts = rel.split("/")
    for pattern in patterns:
        if "/" not in pattern:
            if any(fnmatch.fnmatchcase(p, pattern) for p in parts):
                return True
        elif pattern.startswith("**/"):
            rest = pattern[3:]
            if any(fnmatch.fnmatchcase("/".join(parts[i:]), rest) for i in range(len(parts))):
                return True
        elif fnmatch.fnmatchcase(rel, pattern):
            return True
    return False


def walk_files(root: Path, patterns: tuple[str, ...]) -> Iterator[WalkEntry]:
    stack = [""]
    while stack:
        rel_dir = stack.pop()
        try:
            with os.scandir(fs_path(os_path(root, rel_dir))) as it:
                entries = sorted(it, key=lambda e: e.name)
        except OSError as err:
            yield WalkEntry(rel_dir or ".", error=f"{type(err).__name__}: {err.strerror or err}")
            continue
        subdirs: list[str] = []
        for entry in entries:
            rel = f"{rel_dir}/{entry.name}" if rel_dir else entry.name
            if is_excluded(rel, patterns):
                continue
            try:
                if entry.is_symlink():
                    continue
                if entry.is_dir(follow_symlinks=False):
                    subdirs.append(rel)
                elif entry.is_file(follow_symlinks=False):
                    st = entry.stat(follow_symlinks=False)
                    yield WalkEntry(rel, st.st_size, st.st_mtime_ns)
            except OSError as err:
                yield WalkEntry(rel, error=f"{type(err).__name__}: {err.strerror or err}")
        stack.extend(reversed(subdirs))
