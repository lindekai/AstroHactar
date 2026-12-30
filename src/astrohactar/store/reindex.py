"""Recompute all derived tables from the raw data and the configuration.

Derived: frames, path_info, issues, file_class, plus sources.role and files.in_archive.
Raw data (files, raw_metadata, scans) and user decisions are never changed.
"""

from __future__ import annotations

import json
import sqlite3
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from astrohactar.core.config import Config, load_zone
from astrohactar.core.paths import is_under, rel_key
from astrohactar.core.terms import Terms, norm
from astrohactar.core.timeutil import parse_utc, utcnow
from astrohactar.derive.calibration import CalFrame, superseded
from astrohactar.derive.classify import CERTAIN, FileRec, classify, keep_order
from astrohactar.derive.header import HeaderValues, header_values
from astrohactar.derive.issues import Issue, compare
from astrohactar.derive.pathinfo import PathRules, path_values
from astrohactar.derive.sessions import DbFrame, Settings, build, load_logs, name_key, parse_local
from astrohactar.derive.timeinfo import TimeInfo, obs_time, parse_hhmm
from astrohactar.store.logs import stored_logs
from astrohactar.store.sessions import write_sessions

FILES_SQL = """
SELECT f.id, f.source_id, o.name AS source, o.role, f.rel_path, f.rel_path_key, f.name, f.size, f.sha256,
       f.data_hash, f.kind, f.in_archive, s.started_utc AS first_seen, m.payload
FROM files f
JOIN sources o ON o.id = f.source_id
JOIN scans s ON s.id = f.first_seen_scan
LEFT JOIN raw_metadata m ON m.file_id = f.id
WHERE f.present = 1
ORDER BY f.id
"""

ERRORS_SQL = """
SELECT e.rel_path, e.stage, e.message, s.source_id
FROM scan_errors e JOIN scans s ON s.id = e.scan_id
WHERE s.complete = 1 AND s.started_utc = (
    SELECT MAX(x.started_utc) FROM scans x WHERE x.source_id = s.source_id AND x.complete = 1)
"""

IssueRow = tuple[int, int | None, str | None, Issue]


@dataclass
class ReindexSummary:
    files: int = 0
    frames: int = 0
    issues: dict[str, int] = field(default_factory=dict)
    reclaimable: int = 0
    certain: int = 0
    nights: int = 0
    sessions: int = 0
    missing: int = 0
    missing_nights: int = 0


def _sync_sources(conn: sqlite3.Connection, config: Config) -> None:
    roles = {s.name: s.role for s in config.sources}
    roots = json.dumps(list(config.archive.roots)) if config.archive else None
    for row in conn.execute("SELECT id, name FROM sources").fetchall():
        role = roles.get(row["name"], "other")
        conn.execute("UPDATE sources SET role=?, archive_roots=? WHERE id=?",
                     (role, roots if role == "archive" else None, row["id"]))
    root_keys = [rel_key(r) for r in config.archive.roots] if config.archive else []
    rows = conn.execute("SELECT f.id, f.rel_path_key, o.role FROM files f JOIN sources o ON o.id = f.source_id")
    def inside(key: str) -> bool:
        return not root_keys or any(is_under(key, k) for k in root_keys)

    updates = [(int(r["role"] == "archive" and inside(r["rel_path_key"])), r["id"]) for r in rows.fetchall()]
    conn.executemany("UPDATE files SET in_archive=? WHERE id=?", updates)


def _cal_frame(file_id: int, h: HeaderValues) -> CalFrame:
    temp = h.set_temp if h.set_temp is not None else h.ccd_temp
    return CalFrame(file_id, h.image_type, h.camera, h.gain, h.offset, h.binning, temp, h.exposure)


def _frame_row(file_id: int, h: HeaderValues, ti: TimeInfo) -> tuple:
    return (file_id, h.object, h.object_raw, h.object_suffix, h.filter_value, h.filter_raw, h.image_type,
            int(h.master), h.exposure, h.gain, h.offset, h.iso, h.ccd_temp, h.set_temp, h.binning, h.camera,
            h.telescope, h.focal_length, ti.utc, ti.local, ti.source, ti.night)


def _header_changed(recs: list[FileRec], prefer_not: tuple[str, ...]) -> list[IssueRow]:
    """Same image data, different file hash: every file that differs from the reference copy."""
    by_data: dict[str, list[FileRec]] = defaultdict(list)
    for r in recs:
        if r.data_hash and r.sha256:
            by_data[r.data_hash].append(r)
    out: list[IssueRow] = []
    for group in by_data.values():
        if len({r.sha256 for r in group}) < 2:
            continue
        counts = Counter(r.sha256 for r in ([r for r in group if r.in_archive] or group))
        ref_sha = min(counts, key=lambda sha: (-counts[sha], sha))
        ref = min((r for r in group if r.sha256 == ref_sha), key=lambda r: keep_order(r, prefer_not))
        for r in group:
            if r.sha256 != ref_sha:
                out.append((r.source_id, r.id, r.rel_path,
                            Issue("header_changed_copy", "header", None, f"{ref.source}:{ref.rel_path}")))
    return out


def _stale_workspaces(conn: sqlite3.Connection, config: Config, now: datetime) -> list[IssueRow]:
    out: list[IssueRow] = []
    for ws in config.workspaces:
        row = conn.execute(
            "SELECT o.id, MAX(f.mtime_utc) AS latest FROM sources o JOIN files f ON f.source_id = o.id "
            "WHERE o.name = ? AND f.present = 1 GROUP BY o.id",
            (ws.name,),
        ).fetchone()
        if row and row["latest"] and parse_utc(row["latest"]) < now - timedelta(days=ws.stale_after_days):
            out.append((row["id"], None, None, Issue("stale_workspace", "workspace", row["latest"], ws.name)))
    return out


def reindex(conn: sqlite3.Connection, config: Config, now: Callable[[], datetime] = utcnow) -> ReindexSummary:
    terms = Terms.load(config)
    roots = tuple(r.rsplit("/", 1)[-1] for r in config.archive.roots) if config.archive else ()
    rules = PathRules(config.path_patterns, terms, roots)
    zone = config.zone()
    starts = parse_hhmm(config.night_starts_at)
    cameras = [(c.match.casefold(), load_zone(c.timezone)) for c in config.cameras]

    summary = ReindexSummary()
    frames: list[tuple] = []
    paths: list[tuple] = []
    issues: list[IssueRow] = []
    recs: list[FileRec] = []
    masters: list[CalFrame] = []
    singles: list[CalFrame] = []
    ids: dict[tuple[int, str], int] = {}
    rejected_dirs = {norm(w) for w in config.rejected_dirs}
    db_frames: list[DbFrame] = []
    where: dict[int, tuple[int, str]] = {}

    with conn:
        _sync_sources(conn, config)
        for row in conn.execute(FILES_SQL):
            summary.files += 1
            ids[(row["source_id"], row["rel_path_key"])] = row["id"]
            h = header_values(json.loads(row["payload"]), terms) if row["payload"] else None
            p = path_values(row["rel_path"], row["kind"], rules, master=bool(h and h.master))
            paths.append((row["id"], p.object, p.object_suffix, p.date, p.image_type, p.filter, p.stage, p.pattern))
            ti = TimeInfo()
            if h:
                camera_zone = next((z for match, z in cameras if h.camera and match in h.camera.casefold()), None)
                ti = obs_time(h, zone, camera_zone, starts)
                frames.append(_frame_row(row["id"], h, ti))
                if h.image_type in ("dark", "bias") and p.stage in ("master", "raw"):
                    (masters if p.stage == "master" else singles).append(_cal_frame(row["id"], h))
            image_type = (h.image_type if h else None) or p.image_type
            if image_type in ("light", "flat") and p.stage == "raw" and h:
                folders = row["rel_path"].split("/")[:-1]
                db_frames.append(DbFrame(
                    row["id"], row["data_hash"] or row["sha256"] or str(row["id"]), row["name"], parse_local(ti.local),
                    image_type, h.exposure, h.object or p.object, p.filter or h.filter_value, h.camera,
                    bool(row["in_archive"]), any(norm(part) in rejected_dirs for part in folders)))
                where[row["id"]] = (row["source_id"], row["rel_path"])
            for issue in compare(h, p, ti.local, ti.ambiguous):
                issues.append((row["source_id"], row["id"], row["rel_path"], issue))
            recs.append(FileRec(row["id"], row["source_id"], row["source"], row["role"], row["rel_path"],
                                row["sha256"], row["data_hash"], row["size"], bool(row["in_archive"]),
                                row["first_seen"], p.stage))

        for err in conn.execute(ERRORS_SQL).fetchall():
            file_id = ids.get((err["source_id"], rel_key(err["rel_path"])))
            code = "truncated_fits" if err["stage"] == "header" and "truncated" in err["message"] else "unreadable"
            issues.append((err["source_id"], file_id, err["rel_path"], Issue(code, err["stage"], err["message"])))
        issues.extend(_header_changed(recs, config.keep_prefer_not))
        issues.extend(_stale_workspaces(conn, config, now()))
        classes = classify(recs, config.keep_prefer_not, superseded(singles, masters))

        accepted: dict[str, set[str]] = defaultdict(set)
        for r in conn.execute("SELECT night, name FROM accepted_missing"):
            accepted[r["night"]].add(name_key(r["name"]) if r["name"] else "")
        settings = Settings(starts, timedelta(minutes=config.session_gap_minutes), config.weak,
                            object_key=lambda o: (found.key if (found := terms.object(o)) else None),
                            filter_key=lambda f: (terms.filter(f) or f) if f else None)
        result = build(load_logs(stored_logs(conn)), db_frames, settings, accepted)
        moved = result.late_flat_files
        old_night = {f[0]: f[21] for f in frames if f[0] in moved}
        frames = [(*f[:21], moved[f[0]]) if f[0] in moved else f for f in frames]
        for file_id, night in moved.items():
            source_id, rel_path = where[file_id]
            issues.append((source_id, file_id, rel_path, Issue("late_flats", "night", old_night.get(file_id), night)))

        for table in ("file_class", "issues", "path_info", "frames"):
            conn.execute(f"DELETE FROM {table}")
        conn.executemany(f"INSERT INTO frames VALUES ({','.join('?' * 22)})", frames)
        conn.executemany("INSERT INTO path_info VALUES (?, ?, ?, ?, ?, ?, ?, ?)", paths)
        conn.executemany(
            "INSERT INTO issues(source_id, file_id, rel_path, code, field, header_value, path_value) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(s, f, r, i.code, i.field, i.header_value, i.path_value) for s, f, r, i in issues],
        )
        conn.executemany("INSERT INTO file_class VALUES (?, ?, ?, ?)",
                         [(fid, c.group, c.category, c.ref) for fid, c in classes.items()])
        write_sessions(conn, result, zone)

    sizes = {r.id: r.size for r in recs}
    summary.frames = len(frames)
    summary.issues = dict(Counter(issue.code for *_, issue in issues))
    summary.reclaimable = sum(sizes[f] for f, c in classes.items() if c.group == "reclaimable")
    summary.certain = sum(sizes[f] for f, c in classes.items() if c.category in CERTAIN)
    summary.nights = len(result.nights)
    summary.sessions = len(result.sessions)
    summary.missing = sum(e.status == "missing" for e in result.images)
    summary.missing_nights = len({e.night for e in result.images if e.status == "missing"})
    return summary
