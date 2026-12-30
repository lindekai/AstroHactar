"""Storage groups: in the archive, reclaimable, not in the archive yet, workspace.

The archive copy is never reclaimable. Inside the archive, keep.prefer_not decides, then the shorter
path, then the older first_seen.
"""

from __future__ import annotations

import fnmatch
from collections import defaultdict
from collections.abc import Collection, Iterable
from dataclasses import dataclass

GROUPS = ("archive", "reclaimable", "not_archived", "workspace")
CATEGORIES = ("dup_same", "dup_cross", "dup_header", "intermediate", "superseded")
CERTAIN = ("dup_same", "dup_cross")


@dataclass(frozen=True)
class FileRec:
    id: int
    source_id: int
    source: str
    role: str
    rel_path: str
    sha256: str | None
    data_hash: str | None
    size: int
    in_archive: bool
    first_seen: str
    stage: str | None = None


@dataclass(frozen=True)
class FileClass:
    group: str
    category: str | None = None
    ref: int | None = None  # the archive file this one duplicates


def keep_order(f: FileRec, prefer_not: tuple[str, ...]) -> tuple:
    """Lower sorts first = better to keep."""
    path = f.rel_path.casefold()
    unwanted = any(fnmatch.fnmatchcase(path, pattern.casefold()) for pattern in prefer_not)
    return (unwanted, len(f.rel_path), f.first_seen, f.id)


def keepers(files: Iterable[FileRec], prefer_not: tuple[str, ...]) -> dict[str, FileRec]:
    by_sha: dict[str, list[FileRec]] = defaultdict(list)
    for f in files:
        if f.in_archive and f.sha256:
            by_sha[f.sha256].append(f)
    return {sha: min(group, key=lambda f: keep_order(f, prefer_not)) for sha, group in by_sha.items()}


def classify(files: list[FileRec], prefer_not: tuple[str, ...],
             superseded: Collection[int] = frozenset()) -> dict[int, FileClass]:
    keep = keepers(files, prefer_not)
    by_data: dict[str, FileRec] = {}
    for k in sorted(keep.values(), key=lambda f: keep_order(f, prefer_not)):
        if k.data_hash:
            by_data.setdefault(k.data_hash, k)
    out: dict[int, FileClass] = {}
    for f in files:
        k = keep.get(f.sha256) if f.sha256 else None
        if f.role == "workspace":
            out[f.id] = FileClass("workspace")
        elif k is not None and k.id != f.id:
            out[f.id] = FileClass("reclaimable", "dup_same" if k.source_id == f.source_id else "dup_cross", k.id)
        elif f.stage == "intermediate":
            out[f.id] = FileClass("reclaimable", "intermediate")
        elif f.id in superseded:
            out[f.id] = FileClass("reclaimable", "superseded")
        elif f.in_archive:
            out[f.id] = FileClass("archive")
        elif f.data_hash and f.data_hash in by_data:
            out[f.id] = FileClass("reclaimable", "dup_header", by_data[f.data_hash].id)
        else:
            out[f.id] = FileClass("not_archived")
    return out
