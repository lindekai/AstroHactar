"""Duplicates: groups of identical files, or summed up per pair of folders."""

from __future__ import annotations

import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from astrohactar.core.config import Config
from astrohactar.derive.classify import FileRec, keep_order

PRESENT_SQL = """
SELECT f.id, f.source_id, o.name AS source, o.role, f.rel_path, f.size, f.sha256, f.data_hash, f.in_archive,
       s.started_utc AS first_seen
FROM files f JOIN sources o ON o.id = f.source_id JOIN scans s ON s.id = f.first_seen_scan
WHERE f.present = 1
"""


@dataclass
class DupGroup:
    sha256: str
    size: int
    wasted: int
    files: list[str]


@dataclass
class FolderPair:
    a: str
    b: str
    files: int
    bytes: int
    relation: str  # identical | b_in_a | a_in_b | partial
    cross: bool  # on different sources


@dataclass
class DuplicatesReport:
    groups: int
    wasted: int
    header_changed: int
    omitted: int = 0
    items: list[DupGroup] = field(default_factory=list)
    folders: list[FolderPair] = field(default_factory=list)


def folder_pair(a: str, b: str) -> tuple[str, str]:
    """Drop the common end of both paths but keep its first folder: the pair that differs."""
    pa, pb = a.split("/"), b.split("/")
    common = 0
    while common < min(len(pa), len(pb)) and pa[-1 - common] == pb[-1 - common]:
        common += 1
    if common >= 2:
        return "/".join(pa[: len(pa) - common + 1]), "/".join(pb[: len(pb) - common + 1])
    return "/".join(pa[:-1]), "/".join(pb[:-1])


def _relation(n: int, in_a: int, in_b: int) -> str:
    if n == in_a == in_b:
        return "identical"
    if n == in_b < in_a:
        return "b_in_a"
    if n == in_a < in_b:
        return "a_in_b"
    return "partial"


def _folder_counts(recs: list[FileRec]) -> Counter:
    counts: Counter = Counter()
    for r in recs:
        parts = r.rel_path.split("/")
        for i in range(len(parts)):
            counts[(r.source, "/".join(parts[:i]))] += 1
    return counts


def _label(source: str, folder: str) -> str:
    return f"{source}:{folder or '.'}"


def duplicates_report(conn: sqlite3.Connection, config: Config, by_folder: bool = False,
                      limit: int = 30) -> DuplicatesReport:
    recs = [
        FileRec(r["id"], r["source_id"], r["source"], r["role"], r["rel_path"], r["sha256"], r["data_hash"],
                r["size"], bool(r["in_archive"]), r["first_seen"])
        for r in conn.execute(PRESENT_SQL)
    ]
    by_sha: dict[str, list[FileRec]] = defaultdict(list)
    for r in recs:
        if r.sha256:
            by_sha[r.sha256].append(r)

    def order(f: FileRec) -> tuple:
        return (not f.in_archive, *keep_order(f, config.keep_prefer_not))

    groups = [sorted(g, key=order) for g in by_sha.values() if len(g) > 1]
    groups.sort(key=lambda g: (-g[0].size * (len(g) - 1), g[0].rel_path))
    header_changed = conn.execute("SELECT COUNT(*) FROM issues WHERE code = 'header_changed_copy'").fetchone()[0]
    report = DuplicatesReport(len(groups), sum(g[0].size * (len(g) - 1) for g in groups), header_changed)
    if not by_folder:
        report.items = [DupGroup(g[0].sha256 or "", g[0].size, g[0].size * (len(g) - 1),
                                 [f"{r.source}:{r.rel_path}" for r in g]) for g in groups[:limit]]
        report.omitted = max(0, len(groups) - limit)
        return report
    counts = _folder_counts(recs)
    pairs: dict[tuple[str, str, str, str], list[int]] = {}
    for g in groups:
        ref = g[0]
        for other in g[1:]:
            fa, fb = folder_pair(ref.rel_path, other.rel_path)
            entry = pairs.setdefault((ref.source, fa, other.source, fb), [0, 0])
            entry[0] += 1
            entry[1] += other.size
    folders = [
        FolderPair(_label(sa, fa), _label(sb, fb), n, size, _relation(n, counts[(sa, fa)], counts[(sb, fb)]), sa != sb)
        for (sa, fa, sb, fb), (n, size) in pairs.items()
    ]
    folders.sort(key=lambda p: (-p.bytes, p.a, p.b))
    report.folders = folders[:limit]
    report.omitted = max(0, len(folders) - limit)
    return report
