"""Import .ahscan files into SQLite. Idempotent via scan_id; incomplete files change nothing."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from astrohactar.core.config import Config
from astrohactar.core.paths import is_under, rel_key
from astrohactar.core.timeutil import utc_iso, utcnow
from astrohactar.scanner import ahscan
from astrohactar.store.logs import store_log


@dataclass
class ImportResult:
    status: str  # imported | first | already | incomplete | older | invalid
    file: Path
    source: str = ""
    files: int = 0
    new: int = 0
    changed: int = 0
    gone: int = 0
    errors: int = 0
    logs: int = 0
    message: str = ""


class _Incomplete(Exception):
    pass


def _role(config: Config, name: str) -> tuple[str, list[str] | None]:
    src = config.find_source(name)
    if src is None:
        return "other", None
    if src.role == "archive" and config.archive:
        return "archive", list(config.archive.roots)
    return src.role, None


def import_scan(conn: sqlite3.Connection, path: Path, config: Config) -> ImportResult:
    res = ImportResult("invalid", path)
    try:
        records = ahscan.read_records(path)
        header = next(records)
        ahscan.check_header(header)
        res.source = header["source"]["name"]
    except (ahscan.AhscanError, StopIteration, OSError, KeyError, TypeError) as err:
        res.message = str(err) or type(err).__name__
        return res
    if conn.execute("SELECT 1 FROM scans WHERE id=?", (header["scan_id"],)).fetchone():
        res.status = "already"
        return res
    latest = conn.execute(
        "SELECT MAX(s.started_utc) FROM scans s JOIN sources o ON o.id = s.source_id "
        "WHERE o.name = ? AND s.complete = 1",
        (res.source,),
    ).fetchone()[0]
    if latest and latest > header["started_utc"]:
        res.status = "older"
        return res
    try:
        with conn:
            _import(conn, header, records, config, res)
    except _Incomplete:
        res.status = "incomplete"
        res.files = res.new = res.changed = res.gone = res.errors = res.logs = 0
    return res


def _import(conn: sqlite3.Connection, header: dict, records: Iterator[dict], config: Config,
            res: ImportResult) -> None:
    scan_id = header["scan_id"]
    role, roots = _role(config, res.source)
    conn.execute(
        "INSERT INTO sources(name, kind, role, archive_roots) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(name) DO UPDATE SET kind=excluded.kind, role=excluded.role, archive_roots=excluded.archive_roots",
        (res.source, header["source"]["kind"], role, json.dumps(roots) if roots is not None else None),
    )
    sid = conn.execute("SELECT id FROM sources WHERE name=?", (res.source,)).fetchone()[0]
    first = conn.execute("SELECT COUNT(*) FROM scans WHERE source_id=?", (sid,)).fetchone()[0] == 0
    conn.execute(
        "INSERT INTO scans(id, source_id, format_version, scanner_version, device, os, mode, started_utc, "
        "complete, volume_total, volume_free, imported_utc) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)",
        (scan_id, sid, header["version"], header.get("scanner"), header.get("device"), header.get("os"),
         header.get("mode"), header["started_utc"], header.get("volume_total"), header.get("volume_free"),
         utc_iso(utcnow())),
    )
    root_keys = [rel_key(r) for r in roots] if roots is not None else None
    existing = {
        row["rel_path_key"]: dict(row)
        for row in conn.execute("SELECT id, rel_path_key, sha256, size FROM files WHERE source_id=?", (sid,))
    }
    seen: dict[str, str] = {}
    shas: dict[str, str | None] = {}
    footer = None
    try:
        for record in records:
            kind = record["type"]
            if kind == "file":
                shas[record["path"]] = record.get("sha256")
                _file(conn, sid, scan_id, record, existing, seen, role, root_keys, res)
            elif kind == "log":
                sha = shas.get(record["path"])
                if sha and isinstance(record.get("records"), list):
                    name = record["path"].rsplit("/", 1)[-1]
                    res.logs += store_log(conn, sha, record["parser"], name, record["records"], "scan")
            elif kind == "error":
                conn.execute(
                    "INSERT INTO scan_errors(scan_id, rel_path, stage, message) VALUES (?, ?, ?, ?)",
                    (scan_id, record["path"], record["stage"], record["message"]),
                )
                res.errors += 1
            elif kind == "footer":
                footer = record
    except ahscan.AhscanError:
        footer = None
    if footer is None:
        raise _Incomplete
    conn.execute(
        "UPDATE scans SET complete=1, finished_utc=?, file_count=?, error_count=? WHERE id=?",
        (footer["finished_utc"], footer["files"], footer["errors"], scan_id),
    )
    cur = conn.execute(
        "UPDATE files SET present=0 WHERE source_id=? AND present=1 AND last_seen_scan<>?", (sid, scan_id)
    )
    res.gone = cur.rowcount
    res.status = "first" if first else "imported"


def _file(conn: sqlite3.Connection, sid: int, scan_id: str, rec: dict, existing: dict[str, dict],
          seen: dict[str, str], role: str, root_keys: list[str] | None, res: ImportResult) -> None:
    path = rec["path"]
    key = rel_key(path)
    if key in seen and seen[key] != path:
        key = key + "\x00" + path
    seen[key] = path
    name = path.rsplit("/", 1)[-1]
    ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    in_archive = int(role == "archive" and (not root_keys or any(is_under(key, r) for r in root_keys)))
    values = (path, key, name, ext, rec["size"], rec["mtime"], rec["mtime_ns"], rec.get("sha256"),
              rec.get("hashed_utc"), rec.get("data_hash"), rec["kind"], in_archive, scan_id)
    old = existing.get(key)
    if old is None:
        cur = conn.execute(
            "INSERT INTO files(rel_path, rel_path_key, name, ext, size, mtime_utc, mtime_ns, sha256, hashed_utc, "
            "data_hash, kind, in_archive, last_seen_scan, source_id, first_seen_scan, present) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)",
            (*values, sid, scan_id),
        )
        file_id = cur.lastrowid
        existing[key] = {"id": file_id, "rel_path_key": key, "sha256": rec.get("sha256"), "size": rec["size"]}
        res.new += 1
        changed = True
    else:
        file_id = old["id"]
        changed = old["sha256"] != rec.get("sha256") or old["size"] != rec["size"]
        conn.execute(
            "UPDATE files SET rel_path=?, rel_path_key=?, name=?, ext=?, size=?, mtime_utc=?, mtime_ns=?, "
            "sha256=?, hashed_utc=?, data_hash=?, kind=?, in_archive=?, last_seen_scan=?, present=1 WHERE id=?",
            (*values, file_id),
        )
        if changed:
            res.changed += 1
    res.files += 1
    meta = rec.get("meta")
    has_meta = conn.execute("SELECT 1 FROM raw_metadata WHERE file_id=?", (file_id,)).fetchone()
    if changed or (meta and not has_meta):
        conn.execute("DELETE FROM raw_metadata WHERE file_id=?", (file_id,))
        if meta:
            conn.execute(
                "INSERT INTO raw_metadata(file_id, format, extractor, payload) VALUES (?, ?, ?, ?)",
                (file_id, meta.get("format", "unknown"), meta.get("extractor"), json.dumps(meta, ensure_ascii=False)),
            )
