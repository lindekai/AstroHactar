"""Conflicts and notes, grouped by code, night, values and folder."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field

from astrohactar.derive.issues import CODES
from astrohactar.reports.common import parent

SQL = """
SELECT i.code, i.field, i.header_value, i.path_value, i.rel_path, o.name AS source, fr.night,
       COALESCE(fr.h_object, p.p_object) AS object
FROM issues i
JOIN sources o ON o.id = i.source_id
LEFT JOIN frames fr ON fr.file_id = i.file_id
LEFT JOIN path_info p ON p.file_id = i.file_id
WHERE (:code IS NULL OR i.code = :code) AND (:field IS NULL OR i.field = :field)
ORDER BY i.id
"""


@dataclass
class ConflictRow:
    code: str
    field: str | None
    night: str | None
    object: str | None
    header_value: str | None
    path_value: str | None
    source: str
    folder: str
    files: int = 0
    paths: list[str] = field(default_factory=list)


@dataclass
class ConflictsReport:
    rows: list[ConflictRow]
    files: int
    nights: int


def conflicts_report(conn: sqlite3.Connection, code: str | None = None, field: str | None = None) -> ConflictsReport:
    groups: dict[tuple, ConflictRow] = {}
    for r in conn.execute(SQL, {"code": code, "field": field}):
        folder = parent(r["rel_path"]) if r["rel_path"] else ""
        key = (r["code"], r["field"], r["night"], r["object"], r["header_value"], r["path_value"], r["source"], folder)
        row = groups.get(key)
        if row is None:
            row = groups[key] = ConflictRow(*key)
        row.files += 1
        if r["rel_path"]:
            row.paths.append(r["rel_path"])
    order = {c: i for i, c in enumerate(CODES)}
    rows = sorted(groups.values(), key=lambda x: (order.get(x.code, len(order)), x.source, x.folder))
    rows.sort(key=lambda x: x.night or "", reverse=True)
    rows.sort(key=lambda x: order.get(x.code, len(order)))
    return ConflictsReport(rows, sum(r.files for r in rows), len({r.night for r in rows if r.night}))
