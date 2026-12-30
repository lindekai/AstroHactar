"""Storage report: four groups, savings by category, per drive, archive freshness."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import datetime

from astrohactar.core.config import Config
from astrohactar.core.timeutil import parse_utc, utcnow
from astrohactar.derive.classify import CATEGORIES, CERTAIN, GROUPS

LAST_SCAN_SQL = """
SELECT o.name, s.started_utc, s.volume_total, s.volume_free
FROM sources o JOIN scans s ON s.source_id = o.id
WHERE s.complete = 1 AND s.started_utc = (
    SELECT MAX(x.started_utc) FROM scans x WHERE x.source_id = o.id AND x.complete = 1)
"""

CLASS_SQL = """
SELECT o.name, c.storage_group, c.category, f.size
FROM files f JOIN sources o ON o.id = f.source_id JOIN file_class c ON c.file_id = f.id
WHERE f.present = 1
"""


@dataclass
class Amount:
    bytes: int = 0
    files: int = 0

    def add(self, size: int) -> None:
        self.bytes += size
        self.files += 1


@dataclass
class ArchiveState:
    source: str | None
    last_scan: str | None
    age_days: int | None
    max_age_days: int
    fresh: bool


@dataclass
class CategoryRow:
    category: str
    bytes: int
    files: int
    rating: str  # certain | review | stale


@dataclass
class SourceRow:
    name: str
    kind: str
    role: str
    last_scan: str | None
    volume_total: int | None
    volume_free: int | None
    astro: int = 0
    reclaimable: int = 0
    not_archived: int = 0
    free_after: int | None = None


@dataclass
class StorageReport:
    archive: ArchiveState
    groups: dict[str, Amount]
    categories: list[CategoryRow]
    total: int
    sources: list[SourceRow]
    outside_not_archived: int
    fits_into_archive: bool | None
    stale_workspaces: list[dict[str, str]] = field(default_factory=list)


def rating(category: str, fresh: bool) -> str:
    if category in CERTAIN:
        return "certain" if fresh else "stale"
    return "review"


def last_scans(conn: sqlite3.Connection) -> dict[str, sqlite3.Row]:
    return {row["name"]: row for row in conn.execute(LAST_SCAN_SQL)}


def archive_state(conn: sqlite3.Connection, config: Config, now: datetime | None = None) -> ArchiveState:
    now = now or utcnow()
    if not config.archive:
        return ArchiveState(None, None, None, 0, False)
    max_age = config.archive.max_scan_age_days
    row = last_scans(conn).get(config.archive.source)
    if row is None:
        return ArchiveState(config.archive.source, None, None, max_age, False)
    age = (now - parse_utc(row["started_utc"])).days
    return ArchiveState(config.archive.source, row["started_utc"], age, max_age, age <= max_age)


def storage_report(conn: sqlite3.Connection, config: Config, now: datetime | None = None) -> StorageReport:
    state = archive_state(conn, config, now)
    scans = last_scans(conn)
    rows: dict[str, SourceRow] = {}
    for src in config.sources:
        scan = scans.get(src.name)
        rows[src.name] = SourceRow(src.name, src.kind, src.role, scan["started_utc"] if scan else None,
                                   scan["volume_total"] if scan else None, scan["volume_free"] if scan else None)
    groups = {g: Amount() for g in GROUPS}
    categories = {c: Amount() for c in CATEGORIES}
    for name, group, category, size in conn.execute(CLASS_SQL):
        groups[group].add(size)
        if group == "reclaimable" and category in categories:
            categories[category].add(size)
        row = rows.get(name)
        if row:
            row.astro += size
            if group == "reclaimable":
                row.reclaimable += size
            elif group == "not_archived":
                row.not_archived += size
    for row in rows.values():
        if row.volume_free is not None:
            row.free_after = row.volume_free + row.reclaimable
    outside = sum(r.not_archived for r in rows.values() if r.role != "archive")
    archive_row = rows.get(state.source) if state.source else None
    fits = None if archive_row is None or archive_row.volume_free is None else outside <= archive_row.volume_free
    stale = [{"name": r["path_value"], "since": r["header_value"]}
             for r in conn.execute("SELECT header_value, path_value FROM issues WHERE code = 'stale_workspace'")]
    return StorageReport(
        archive=state,
        groups=groups,
        categories=[CategoryRow(c, a.bytes, a.files, rating(c, state.fresh)) for c, a in categories.items()],
        total=sum(a.bytes for a in groups.values()),
        sources=list(rows.values()),
        outside_not_archived=outside,
        fits_into_archive=fits,
        stale_workspaces=stale,
    )
