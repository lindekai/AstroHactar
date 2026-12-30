"""CSV/JSON files of the N.I.N.A. Session Metadata plugin: per image, per target and weather.

Only the listed columns are kept. Observer coordinates and full paths are never taken over.
"""

from __future__ import annotations

import csv
import io
import json
import math

from astrohactar.scanner.parsers.winpath import split_saved_path

IMAGE = {"hfr": "HFR", "rms": "GuidingRMSArcSec", "rms_ra": "GuidingRMSRAArcSec", "rms_dec": "GuidingRMSDECArcSec",
         "adu": "ADUMedian", "ecc": "Eccentricity", "foc_temp": "FocuserTemp", "cam_temp": "CameraTemp",
         "airmass": "Airmass", "exp": "Duration"}
IMAGE_INT = {"stars": "DetectedStars", "focus": "FocuserPosition"}
WEATHER = {"temp": "Temperature", "dew": "DewPoint", "hum": "Humidity", "cloud": "CloudCover", "wind": "WindSpeed",
           "sqm": "SkyQuality"}


def _num(value: object) -> float | None:
    try:
        x = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) or math.isinf(x) else x


def _int(value: object) -> int | None:
    x = _num(value)
    return int(x) if x is not None else None


def _utc(value: object) -> str | None:
    text = str(value or "").strip()
    return text[:19] + "Z" if len(text) >= 19 and text[10] == "T" else None


def _text(value: object) -> str | None:
    text = str(value).strip() if value is not None else ""
    return text or None


def _rows(name: str, text: str) -> list[dict]:
    if name.casefold().endswith(".json"):
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return []
        return [r for r in data if isinstance(r, dict)] if isinstance(data, list) else []
    return list(csv.DictReader(io.StringIO(text)))


def parse_nina_meta(name: str, text: str) -> list[dict] | None:
    kind = name.casefold()
    rows = _rows(name, text)
    if kind.startswith("imagemetadata"):
        out = []
        for r in rows:
            folder, file_name = split_saved_path(str(r.get("FilePath") or ""))
            rec: dict = {"k": "image", "name": file_name or None, "dir": folder, "filter": _text(r.get("FilterName")),
                         "start_utc": _utc(r.get("ExposureStartUTC"))}
            rec.update({key: _num(r.get(col)) for key, col in IMAGE.items()})
            rec.update({key: _int(r.get(col)) for key, col in IMAGE_INT.items()})
            out.append(rec)
        return out
    if kind.startswith("acquisitiondetails"):
        return [{"k": "acq", "target": _text(r.get("TargetName")), "telescope": _text(r.get("TelescopeName")),
                 "focal_length": _num(r.get("FocalLength")), "camera": _text(r.get("CameraName")),
                 "pixel_size": _num(r.get("PixelSize"))} for r in rows]
    if kind.startswith("weatherdata"):
        out = []
        for r in rows:
            rec = {"k": "weather", "start_utc": _utc(r.get("ExposureStartUTC"))}
            rec.update({key: _num(r.get(col)) for key, col in WEATHER.items()})
            out.append(rec)
        return out
    return None
