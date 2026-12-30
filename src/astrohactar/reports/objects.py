"""Overview per object: nights, filters, lights, total exposure, period, cameras."""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from dataclasses import dataclass

from astrohactar.reports.common import Frame, load_frames, unique

SORTS = ("exposure", "name", "nights", "lights")


@dataclass
class ObjectRow:
    object: str | None
    nights: int
    filters: list[str]
    unknown_filter: bool
    lights: int
    exposure: float
    first_night: str | None
    last_night: str | None
    cameras: list[str]


def _row(key: str | None, frames: list[Frame]) -> ObjectRow:
    nights = sorted({f.night for f in frames if f.night})
    return ObjectRow(
        object=key,
        nights=len(nights),
        filters=sorted({f.filter for f in frames if f.filter}),
        unknown_filter=any(not f.filter for f in frames),
        lights=len(frames),
        exposure=sum(f.exposure or 0 for f in frames),
        first_night=nights[0] if nights else None,
        last_night=nights[-1] if nights else None,
        cameras=sorted({f.camera for f in frames if f.camera}),
    )


def objects_report(conn: sqlite3.Connection, sort: str = "exposure") -> list[ObjectRow]:
    by_object: dict[str | None, list[Frame]] = defaultdict(list)
    for f in unique(load_frames(conn)):
        if f.image_type == "light" and f.stage == "raw":
            by_object[f.object].append(f)
    rows = [_row(key, frames) for key, frames in by_object.items()]
    keys = {
        "exposure": lambda r: (-r.exposure, r.object or ""),
        "name": lambda r: (r.object or "").casefold(),
        "nights": lambda r: (-r.nights, r.object or ""),
        "lights": lambda r: (-r.lights, r.object or ""),
    }
    return sorted((r for r in rows if r.object), key=keys[sort]) + [r for r in rows if not r.object]
