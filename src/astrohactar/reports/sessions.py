"""Overview of nights and the protocol of one night, read from the derived session tables."""

from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from dataclasses import dataclass, field


@dataclass(frozen=True)
class NightRow:
    night: str
    kind: str
    sessions: int
    lights: int
    exposure_s: float
    flats: int
    targets: list[str]
    logs: int
    expected: int
    ok: int
    renamed: int
    outside: int
    rejected: int
    accepted: int
    probably_rejected: int
    missing: int
    extra: int
    autofocus: int
    guide_rms: float | None
    found: int = 0
    expected_lights: int = 0
    found_lights: int = 0


@dataclass(frozen=True)
class TargetRow:
    object: str | None
    filter: str | None
    lights: int
    exposure_s: float


@dataclass(frozen=True)
class SessionRow:
    number: int
    start: str
    end: str
    origin: str
    camera: str | None
    lights: int
    exposure_s: float
    flats: int
    extra: int
    late_flats: bool
    targets: list[TargetRow] = field(default_factory=list)


@dataclass(frozen=True)
class FrameRow:
    session: int | None
    seq: int
    t: str
    image_type: str
    exposure: float | None
    filter: str | None
    object: str | None
    name: str
    dir: str | None
    status: str
    weak: list[str]
    hfr: float | None
    stars: int | None
    rms: float | None
    rms_ra: float | None
    rms_dec: float | None
    adu: float | None
    ecc: float | None
    focus: int | None
    foc_temp: float | None
    amb_temp: float | None
    cloud: float | None
    path: str | None


@dataclass(frozen=True)
class AfRow:
    session: int | None
    t: str
    t_end: str | None
    start_pos: int | None
    end_pos: int | None
    ok: bool | None
    reason: str | None
    temp: float | None
    points: list


@dataclass(frozen=True)
class EventRow:
    session: int | None
    t: str
    source: str
    code: str
    params: dict


@dataclass(frozen=True)
class NightDetail:
    night: NightRow
    sessions: list[SessionRow]
    frames: list[FrameRow]
    autofocus: list[AfRow]
    events: list[EventRow]
    note: str | None


def _rms(ra: float | None, dec: float | None) -> float | None:
    return round((ra**2 + dec**2) ** 0.5, 2) if ra is not None and dec is not None else None


def night_rows(conn: sqlite3.Connection, night: str | None = None) -> list[NightRow]:
    targets: dict[str, list[str]] = defaultdict(list)
    for r in conn.execute("SELECT s.night, t.object, SUM(t.lights) AS n FROM session_targets t "
                          "JOIN sessions s ON s.id = t.session_id GROUP BY s.night, t.object ORDER BY n DESC"):
        if r["object"] and r["object"] not in targets[r["night"]]:
            targets[r["night"]].append(r["object"])
    af = dict(conn.execute("SELECT night, COUNT(*) FROM autofocus_runs GROUP BY night").fetchall())
    lights = {r["night"]: (r["n"], r["found"]) for r in conn.execute(
        "SELECT night, COUNT(*) AS n, SUM(status IN ('ok', 'renamed')) AS found FROM frame_metrics "
        "WHERE image_type = 'light' GROUP BY night")}
    sql = "SELECT * FROM nights" + (" WHERE night = ?" if night else "") + " ORDER BY night DESC"
    out = []
    for r in conn.execute(sql, (night,) if night else ()):
        n, found = lights.get(r["night"], (0, 0))
        out.append(NightRow(
            r["night"], r["kind"], r["sessions"], r["lights"], r["exposure_s"], r["flats"], targets[r["night"]],
            r["logs"], r["expected"], r["ok"], r["renamed"], r["outside"], r["rejected"], r["accepted"],
            r["probably_rejected"], r["missing"], r["extra"], af.get(r["night"], 0),
            _rms(r["guide_rms_ra"], r["guide_rms_dec"]), r["ok"] + r["renamed"], n, found or 0))
    return out


def night_detail(conn: sqlite3.Connection, night: str) -> NightDetail | None:
    rows = night_rows(conn, night)
    if not rows:
        return None
    numbers: dict[int, int] = {}
    sessions = []
    for i, r in enumerate(conn.execute("SELECT * FROM sessions WHERE night = ? ORDER BY start_local", (night,)), 1):
        numbers[r["id"]] = i
        targets = [TargetRow(t["object"], t["filter"], t["lights"], t["exposure_s"]) for t in conn.execute(
            "SELECT * FROM session_targets WHERE session_id = ? ORDER BY lights DESC", (r["id"],))]
        sessions.append(SessionRow(i, r["start_local"], r["end_local"], r["origin"], r["camera"], r["lights"],
                                   r["exposure_s"], r["flats"], r["extra"], bool(r["late_flats"]), targets))
    frames = [FrameRow(
        numbers.get(r["session_id"]), r["seq"], r["t_local"], r["image_type"], r["exposure"], r["filter"], r["object"],
        r["name"], r["dir"], r["status"], r["weak"].split(",") if r["weak"] else [], r["hfr"], r["stars"], r["rms"],
        r["rms_ra"], r["rms_dec"], r["adu"], r["ecc"], r["focus"], r["foc_temp"], r["amb_temp"], r["cloud"],
        f"{r['source']}:{r['rel_path']}" if r["rel_path"] else None)
        for r in conn.execute(
            "SELECT m.*, f.rel_path, o.name AS source FROM frame_metrics m LEFT JOIN files f ON f.id = m.file_id "
            "LEFT JOIN sources o ON o.id = f.source_id WHERE m.night = ? ORDER BY m.image_type DESC, m.seq",
            (night,))]
    autofocus = [AfRow(numbers.get(r["session_id"]), r["t_local"], r["t_end"], r["start_pos"], r["end_pos"],
                       None if r["ok"] is None else bool(r["ok"]), r["reason"], r["temp"], json.loads(r["points"]))
                 for r in conn.execute("SELECT * FROM autofocus_runs WHERE night = ? ORDER BY t_local", (night,))]
    events = [EventRow(numbers.get(r["session_id"]), r["t_local"], r["source"], r["code"],
                       json.loads(r["params"]) if r["params"] else {})
              for r in conn.execute("SELECT * FROM session_events WHERE night = ? ORDER BY t_local", (night,))]
    note = conn.execute("SELECT text FROM session_notes WHERE night = ?", (night,)).fetchone()
    return NightDetail(rows[0], sessions, frames, autofocus, events, note[0] if note else None)
