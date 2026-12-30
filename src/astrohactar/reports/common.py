"""Shared helpers for reports."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict, dataclass, is_dataclass

from astrohactar.derive.calibration import CalFrame

FRAMES_SQL = """
SELECT f.id, f.sha256, f.data_hash, f.size, f.rel_path, o.name AS source,
       fr.h_object, fr.h_filter, fr.h_image_type, fr.h_exposure, fr.h_gain, fr.h_offset, fr.h_binning,
       fr.h_ccd_temp, fr.h_set_temp, fr.h_camera, fr.night,
       p.p_object, p.p_filter, p.p_image_type, p.p_stage
FROM files f
JOIN sources o ON o.id = f.source_id
JOIN frames fr ON fr.file_id = f.id
JOIN path_info p ON p.file_id = f.id
WHERE f.present = 1
ORDER BY f.id
"""


def parent(rel: str) -> str:
    return rel.rsplit("/", 1)[0] if "/" in rel else ""


@dataclass(frozen=True)
class Frame:
    """One file with header data and its effective values (object/type from header, filter from folder)."""

    id: int
    identity: str  # image data hash, otherwise file hash: copies with a changed header count once
    size: int
    source: str
    rel_path: str
    object: str | None
    filter: str | None
    image_type: str | None
    stage: str | None
    exposure: float | None
    camera: str | None
    night: str | None
    cal: CalFrame

    @property
    def path(self) -> str:
        return f"{self.source}:{self.rel_path}"

    @property
    def folder(self) -> str:
        return f"{self.source}:{parent(self.rel_path)}"


def load_frames(conn: sqlite3.Connection) -> list[Frame]:
    frames = []
    for r in conn.execute(FRAMES_SQL):
        temp = r["h_set_temp"] if r["h_set_temp"] is not None else r["h_ccd_temp"]
        image_type = r["h_image_type"] or r["p_image_type"]
        cal = CalFrame(r["id"], image_type, r["h_camera"], r["h_gain"], r["h_offset"], r["h_binning"], temp,
                       r["h_exposure"])
        frames.append(Frame(
            r["id"], r["data_hash"] or r["sha256"], r["size"], r["source"], r["rel_path"],
            r["h_object"] or r["p_object"], r["p_filter"] or r["h_filter"], image_type, r["p_stage"],
            r["h_exposure"], r["h_camera"], r["night"], cal,
        ))
    return frames


def unique(frames: list[Frame]) -> list[Frame]:
    seen: set[str] = set()
    out = []
    for f in frames:
        if f.identity not in seen:
            seen.add(f.identity)
            out.append(f)
    return out


def to_json(value: object) -> str:
    if is_dataclass(value):
        data = asdict(value)  # type: ignore[arg-type]
    else:
        data = [asdict(v) for v in value]  # type: ignore[union-attr]
    return json.dumps(data, ensure_ascii=False, indent=2)
