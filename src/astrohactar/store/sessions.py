"""Write the derived session tables from a derive.sessions.Result. Called by reindex inside its transaction."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from zoneinfo import ZoneInfo

from astrohactar.derive.sessions import Result
from astrohactar.derive.timeinfo import local_to_utc

TABLES = ("frame_metrics", "autofocus_runs", "session_events", "session_targets", "sessions", "nights")
COUNTS = ("ok", "renamed", "outside", "rejected", "accepted", "probably_rejected", "missing")


def _local(t: datetime | None) -> str | None:
    return t.isoformat(timespec="seconds") if t else None


def write_sessions(conn: sqlite3.Connection, result: Result, zone: ZoneInfo | None) -> None:
    def utc(t: datetime) -> str | None:
        u = local_to_utc(t, zone) if zone else None
        return u.strftime("%Y-%m-%dT%H:%M:%SZ") if u else None

    for table in TABLES:
        conn.execute(f"DELETE FROM {table}")
    ids: list[int] = []
    for x in result.sessions:
        cur = conn.execute(
            "INSERT INTO sessions(night, start_local, end_local, start_utc, end_utc, origin, camera, lights, "
            "exposure_s, flats, extra, late_flats) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (x.night, _local(x.start), _local(x.end), utc(x.start), utc(x.end), x.origin, x.camera, x.lights,
             x.exposure_s, x.flats, x.extra, int(x.late_flats)),
        )
        ids.append(cur.lastrowid)  # type: ignore[arg-type]
        conn.executemany("INSERT INTO session_targets VALUES (?, ?, ?, ?, ?, ?, ?)",
                         [(cur.lastrowid, t.object, t.filter, t.lights, t.exposure_s, _local(t.first), _local(t.last))
                          for t in x.targets])

    def sid(index: int | None) -> int | None:
        return ids[index] if index is not None else None

    conn.executemany(
        f"INSERT INTO nights VALUES ({','.join('?' * 20)})",
        [(n.night, n.kind, n.sessions, n.lights, n.exposure_s, n.flats, n.logs, n.expected,
          *(n.counts[k] for k in COUNTS), n.extra, n.guide_frames, n.guide_lost, n.rms_ra, n.rms_dec)
         for n in result.nights],
    )
    conn.executemany(
        "INSERT INTO session_events(night, session_id, t_local, source, code, params) VALUES (?, ?, ?, ?, ?, ?)",
        [(e.night, sid(e.session), _local(e.t), e.source, e.code, json.dumps(e.params, ensure_ascii=False) or None)
         for e in result.events],
    )
    conn.executemany(
        "INSERT INTO autofocus_runs(night, session_id, t_local, t_end, start_pos, end_pos, ok, reason, temp, points) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [(a.night, sid(a.session), _local(a.t), _local(a.t_end), a.start_pos, a.end_pos,
          None if a.ok is None else int(a.ok), a.reason, a.temp, json.dumps(a.points)) for a in result.autofocus],
    )
    conn.executemany(
        f"INSERT INTO frame_metrics(night, session_id, seq, t_local, image_type, exposure, filter, object, name, dir, "
        f"file_id, status, weak, hfr, stars, rms, rms_ra, rms_dec, guide_lost, adu, ecc, focus, foc_temp, amb_temp, "
        f"dew_point, humidity, cloud) VALUES ({','.join('?' * 27)})",
        [(e.night, sid(e.session), e.seq, _local(e.t), e.image_type, e.exposure, e.filter, e.object, e.name, e.dir,
          e.file_id, e.status, ",".join(e.weak) or None, e.hfr, e.stars, e.rms, e.rms_ra, e.rms_dec, e.guide_lost,
          e.adu, e.ecc, e.focus, e.foc_temp, e.amb_temp, e.dew_point, e.humidity, e.cloud) for e in result.images],
    )
