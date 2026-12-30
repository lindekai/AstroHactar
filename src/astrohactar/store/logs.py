"""Raw table log_files: the whitelisted records of each log file, once per file hash.

Logs arrive in two ways: as `log` records of a scan, or read directly from log folders on the capture computer
([sessions] log_dirs). Reading a log folder never writes into it.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from astrohactar.core.timeutil import utc_iso, utcnow
from astrohactar.scanner.logs import log_parser_for, parse_log


def store_log(conn: sqlite3.Connection, sha256: str, parser: str, name: str, records: list[dict],
              origin: str) -> bool:
    cur = conn.execute(
        "INSERT OR IGNORE INTO log_files(sha256, parser, name, origin, records, imported_utc) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (sha256, parser, name, origin, json.dumps(records, ensure_ascii=False, separators=(",", ":")),
         utc_iso(utcnow())),
    )
    return cur.rowcount == 1


def stored_logs(conn: sqlite3.Connection) -> list[tuple[str, str, list[dict]]]:
    rows = conn.execute("SELECT parser, name, records FROM log_files ORDER BY id")
    return [(r["parser"], r["name"], json.loads(r["records"])) for r in rows]


@dataclass
class LogDirResult:
    found: int = 0
    new: int = 0
    missing_dirs: list[str] = field(default_factory=list)
    errors: list[tuple[str, str]] = field(default_factory=list)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def import_log_dirs(conn: sqlite3.Connection, dirs: Iterable[Path]) -> LogDirResult:
    res = LogDirResult()
    with conn:
        for base in dirs:
            if not base.is_dir():
                res.missing_dirs.append(str(base))
                continue
            for root, subdirs, names in os.walk(base):
                subdirs.sort()
                for name in sorted(names):
                    parser = log_parser_for(name)
                    if parser is None:
                        continue
                    path = Path(root, name)
                    try:
                        records = parse_log(path, parser)
                        sha = _sha256(path) if records is not None else None
                    except OSError as err:
                        res.errors.append((name, str(err) or type(err).__name__))
                        continue
                    if records is None or sha is None:
                        continue
                    res.found += 1
                    res.new += store_log(conn, sha, parser, name, records, "log_dir")
    return res
