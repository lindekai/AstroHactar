"""SQLite database. Always on a local disk (WAL does not work on network shares)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA_V1 = """
CREATE TABLE sources (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'other',
    archive_roots TEXT,
    label TEXT,
    notes TEXT
);
CREATE TABLE scans (
    id TEXT PRIMARY KEY,
    source_id INTEGER NOT NULL REFERENCES sources(id),
    format_version INTEGER NOT NULL,
    scanner_version TEXT,
    device TEXT,
    os TEXT,
    mode TEXT,
    started_utc TEXT NOT NULL,
    finished_utc TEXT,
    complete INTEGER NOT NULL DEFAULT 0,
    file_count INTEGER,
    error_count INTEGER,
    volume_total INTEGER,
    volume_free INTEGER,
    imported_utc TEXT NOT NULL
);
CREATE TABLE files (
    id INTEGER PRIMARY KEY,
    source_id INTEGER NOT NULL REFERENCES sources(id),
    rel_path TEXT NOT NULL,
    rel_path_key TEXT NOT NULL,
    name TEXT NOT NULL,
    ext TEXT NOT NULL,
    size INTEGER NOT NULL,
    mtime_utc TEXT NOT NULL,
    mtime_ns INTEGER NOT NULL,
    sha256 TEXT,
    hashed_utc TEXT,
    data_hash TEXT,
    kind TEXT NOT NULL,
    in_archive INTEGER NOT NULL DEFAULT 0,
    first_seen_scan TEXT NOT NULL REFERENCES scans(id),
    last_seen_scan TEXT NOT NULL REFERENCES scans(id),
    present INTEGER NOT NULL DEFAULT 1,
    UNIQUE (source_id, rel_path_key)
);
CREATE INDEX files_sha256 ON files(sha256);
CREATE INDEX files_data_hash ON files(data_hash);
CREATE TABLE raw_metadata (
    file_id INTEGER PRIMARY KEY REFERENCES files(id) ON DELETE CASCADE,
    format TEXT NOT NULL,
    extractor TEXT,
    payload TEXT NOT NULL
);
CREATE TABLE scan_errors (
    id INTEGER PRIMARY KEY,
    scan_id TEXT NOT NULL REFERENCES scans(id),
    rel_path TEXT NOT NULL,
    stage TEXT NOT NULL,
    message TEXT NOT NULL
);
"""

SCHEMA_V2 = """
CREATE TABLE frames (
    file_id INTEGER PRIMARY KEY REFERENCES files(id) ON DELETE CASCADE,
    h_object TEXT, h_object_raw TEXT, h_object_suffix TEXT, h_filter TEXT, h_filter_raw TEXT,
    h_image_type TEXT, h_master INTEGER NOT NULL DEFAULT 0,
    h_exposure REAL, h_gain REAL, h_offset REAL, h_iso REAL, h_ccd_temp REAL, h_set_temp REAL,
    h_binning TEXT, h_camera TEXT, h_telescope TEXT, h_focal_length REAL,
    obs_utc TEXT, obs_local TEXT, obs_time_source TEXT, night TEXT
);
CREATE INDEX frames_night ON frames(night);
CREATE TABLE path_info (
    file_id INTEGER PRIMARY KEY REFERENCES files(id) ON DELETE CASCADE,
    p_object TEXT, p_object_suffix TEXT, p_date TEXT, p_image_type TEXT, p_filter TEXT, p_stage TEXT,
    p_pattern INTEGER
);
CREATE TABLE issues (
    id INTEGER PRIMARY KEY,
    source_id INTEGER NOT NULL REFERENCES sources(id),
    file_id INTEGER REFERENCES files(id) ON DELETE CASCADE,
    rel_path TEXT,
    code TEXT NOT NULL,
    field TEXT,
    header_value TEXT,
    path_value TEXT
);
CREATE INDEX issues_code ON issues(code);
CREATE TABLE file_class (
    file_id INTEGER PRIMARY KEY REFERENCES files(id) ON DELETE CASCADE,
    storage_group TEXT NOT NULL,
    category TEXT,
    ref_file_id INTEGER REFERENCES files(id)
);
"""

MIGRATIONS = [SCHEMA_V1, SCHEMA_V2]


def schema_version(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()
    return int(row[0]) if row else 0


def _migrate(conn: sqlite3.Connection) -> None:
    conn.execute("CREATE TABLE IF NOT EXISTS schema_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    conn.commit()
    current = schema_version(conn)
    for number, sql in enumerate(MIGRATIONS[current:], start=current + 1):
        version = f"INSERT OR REPLACE INTO schema_meta VALUES ('schema_version', '{number}');"
        conn.executescript(f"BEGIN;\n{sql}\n{version}\nCOMMIT;")


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    _migrate(conn)
    return conn
