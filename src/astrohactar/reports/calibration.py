"""Calibration: which masters fit which lights, which flats fit which nights."""

from __future__ import annotations

import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass

from astrohactar.derive.calibration import master_matches
from astrohactar.reports.common import Frame, load_frames, unique


@dataclass
class MasterRow:
    path: str
    image_type: str
    lights: int
    objects: list[str]


@dataclass
class FlatRow:
    folder: str
    night: str | None
    filter: str | None
    camera: str | None
    flats: int
    lights: int


@dataclass
class LightsWithoutFlats:
    object: str | None
    night: str
    filter: str | None
    lights: int


@dataclass
class CalibrationReport:
    masters: list[MasterRow]
    flats: list[FlatRow]
    lights_without_flats: list[LightsWithoutFlats]


def calibration_report(conn: sqlite3.Connection) -> CalibrationReport:
    frames = unique(load_frames(conn))
    lights = [f for f in frames if f.image_type == "light" and f.stage == "raw"]
    masters: list[MasterRow] = []
    for m in (f for f in frames if f.stage == "master" and f.image_type in ("dark", "bias")):
        hits = [light for light in lights if master_matches(m.cal, light.cal)]
        objects = Counter(light.object for light in hits if light.object)
        masters.append(MasterRow(m.path, m.image_type or "", len(hits), [o for o, _ in objects.most_common(3)]))
    masters.sort(key=lambda r: (-r.lights, r.path))

    flat_groups: dict[tuple, list[Frame]] = defaultdict(list)
    for f in frames:
        if f.image_type == "flat" and f.stage == "raw":
            flat_groups[(f.night, f.filter, f.camera)].append(f)
    light_counts = Counter((light.night, light.filter, light.camera) for light in lights)
    flats = [FlatRow(fs[0].folder, night, filt, camera, len(fs), light_counts.get((night, filt, camera), 0))
             for (night, filt, camera), fs in flat_groups.items()]
    flats.sort(key=lambda r: r.night or "", reverse=True)

    missing = Counter(
        (light.object, light.night, light.filter) for light in lights
        if light.night and (light.night, light.filter, light.camera) not in flat_groups
    )
    without = [LightsWithoutFlats(o, n, f, c) for (o, n, f), c in missing.items()]
    without.sort(key=lambda r: (r.night, r.object or ""), reverse=True)
    return CalibrationReport(masters, flats, without)
