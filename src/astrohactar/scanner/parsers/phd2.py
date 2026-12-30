"""PHD2 guide log (PHD2_GuideLog_*.txt): guiding sections with their frames, calibration and dithers.

Kept: start and end, pixel scale, focal length, guide camera model, exposure and per frame the time offset and
the raw RA/Dec distance in pixels. Profile names, coordinates and messages are dropped.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import datetime, timedelta

_STAMP = r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)"
_BEGIN = re.compile(r"^Guiding Begins at " + _STAMP)
_END = re.compile(r"^Guiding Ends at " + _STAMP)
_CAL = re.compile(r"^Calibration Begins at " + _STAMP)
_SCALE = re.compile(r"^Pixel scale = ([\d.]+) arc-sec/px(?:.*Focal length = ([\d.]+) mm)?")
_CAMERA = re.compile(r"^\s*Camera = ([^,]+)")
_EXPOSURE = re.compile(r"^Exposure = (\d+) ms")


def _iso(text: str) -> str:
    return text.replace(" ", "T")


def _number(text: str) -> float | None:
    try:
        return round(float(text), 3)
    except ValueError:
        return None


def parse_phd2(lines: Iterable[str]) -> list[dict] | None:
    out: list[dict] = []
    cur: dict | None = None
    first = True
    for raw in lines:
        line = raw.rstrip("\r\n")
        if first:
            if not line.startswith("PHD2 version"):
                return None
            out.append({"k": "app", "version": line.split()[2].rstrip(",")})
            first = False
        elif m := _BEGIN.match(line):
            cur = {"k": "guide", "t": _iso(m[1]), "end": None, "scale": None, "focal_length": None, "camera": None,
                   "exposure_ms": None, "frames": []}
            out.append(cur)
        elif m := _END.match(line):
            if cur is not None:
                cur["end"] = _iso(m[1])
            cur = None
        elif m := _CAL.match(line):
            out.append({"k": "event", "t": _iso(m[1]), "code": "calibration", "p": {}})
        elif cur is None:
            continue
        elif m := _SCALE.match(line):
            cur["scale"] = float(m[1])
            cur["focal_length"] = float(m[2]) if m[2] else None
        elif m := _CAMERA.match(line):
            cur["camera"] = m[1].strip()
        elif m := _EXPOSURE.match(line):
            cur["exposure_ms"] = int(m[1])
        elif line[:1].isdigit():
            f = line.split(",")
            sec = _number(f[1]) if len(f) > 6 else None
            if sec is None:
                continue
            if f[2] == '"Mount"':
                cur["frames"].append([sec, _number(f[5]), _number(f[6])])
            elif f[2] == '"DROP"':
                cur["frames"].append([sec, None, None])
        elif line.startswith("INFO: DITHER"):
            offset = cur["frames"][-1][0] if cur["frames"] else 0
            when = datetime.fromisoformat(cur["t"]) + timedelta(seconds=offset)
            out.append({"k": "event", "t": when.isoformat(timespec="seconds"), "code": "dither", "p": {}})
    return None if first else out
