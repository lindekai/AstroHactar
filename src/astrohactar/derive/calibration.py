"""Which master darks and bias fit which frames: camera, gain, offset, binning, temperature, exposure."""

from __future__ import annotations

from dataclasses import dataclass

TEMP_TOLERANCE = 2.0
EXPOSURE_TOLERANCE = 0.5


@dataclass(frozen=True)
class CalFrame:
    id: int
    image_type: str | None
    camera: str | None
    gain: float | None
    offset: float | None
    binning: str | None
    temp: float | None  # set temperature if known, otherwise sensor temperature
    exposure: float | None


def _close(a: float | None, b: float | None, tolerance: float) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return abs(a - b) <= tolerance


def master_matches(master: CalFrame, frame: CalFrame) -> bool:
    """A master dark must also match the exposure, a master bias not."""
    if not master.camera or master.camera != frame.camera:
        return False
    if (master.gain, master.offset, master.binning) != (frame.gain, frame.offset, frame.binning):
        return False
    if not _close(master.temp, frame.temp, TEMP_TOLERANCE):
        return False
    return master.image_type != "dark" or _close(master.exposure, frame.exposure, EXPOSURE_TOLERANCE)


def superseded(singles: list[CalFrame], masters: list[CalFrame]) -> set[int]:
    """Single darks/bias for which a matching master of the same type exists."""
    return {
        s.id for s in singles
        if any(m.image_type == s.image_type and master_matches(m, s) for m in masters)
    }
