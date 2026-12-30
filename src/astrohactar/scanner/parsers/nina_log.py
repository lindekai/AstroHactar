"""N.I.N.A. log (*.log): sequence runs, saved images, autofocus runs and other events.

Only whitelisted fields are kept. Paths are cut down to the file name and the folders below the image folder;
user names, machine names, profiles and coordinates are never taken over. Events are stored as code + params.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from astrohactar.scanner.parsers.winpath import split_saved_path

LINE = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.\d+)?\|(\w+)\|[^|]*\|([^|]*)\|\d*\|(.*)$")
_VERSION = re.compile(r"Version (\d+(?:\.\d+){2,3})")
_CAPTURE = re.compile(r"Starting Exposure - Exposure Time: ([\d.]+)s; Filter: ([^;]*);")
_TAKE = re.compile(r"Item: TakeExposure, ExposureTime [\d.]+.*?ImageType (\w+)")
_DETECT = re.compile(r"Average HFR: ([\d.]+).*Detected Stars (\d+)")
_NUMBER_END = re.compile(r"(-?\d+(?:\.\d+)?)\s*$")
_COOL = re.compile(r"Target: (-?\d+(?:\.\d+)?)")
_TARGET = re.compile(r"Target: (.*?) RA:")
_FILTER = re.compile(r"Item: SwitchFilter, Filter: (.+)$")
IMAGE_TYPES = {"LIGHT": "light", "FLAT": "flat", "DARK": "dark", "BIAS": "bias", "DARKFLAT": "darkflat",
               "FLATDARK": "darkflat"}
ERROR_KINDS = (
    ("plate_solve_failed", re.compile(r"plate ?solv|astap|astrometry", re.I)),
    ("guider", re.compile(r"phd2|guid", re.I)),
    ("focuser", re.compile(r"focuser", re.I)),
    ("camera", re.compile(r"camera", re.I)),
    ("mount", re.compile(r"telescope|mount", re.I)),
)


def _kind(msg: str) -> str:
    if "significantly worse" in msg:
        return "af_worse"
    if "meridian flip is too close" in msg.casefold():
        return "flip_too_close"
    return next((code for code, rx in ERROR_KINDS if rx.search(msg)), "other")


def _int_end(msg: str) -> int | None:
    m = _NUMBER_END.search(msg)
    return int(float(m[1])) if m else None


def _image_type(folder: str, name: str) -> str | None:
    tokens = list(reversed(folder.split("/"))) + re.split(r"[_\s.\-]+", name)
    return next((IMAGE_TYPES[tok.upper()] for tok in tokens if tok.upper() in IMAGE_TYPES), None)


def _event(t: str, code: str, **params: object) -> dict:
    return {"k": "event", "t": t, "code": code, "p": params}


def parse_nina_log(lines: Iterable[str]) -> list[dict] | None:
    out: list[dict] = []
    version: str | None = None
    matched = False
    seq_start: str | None = None
    prev_t = last_t = ""
    capture: tuple[str, float, str | None] | None = None
    take_type: str | None = None
    detect: tuple[str, float, int] | None = None
    af: dict | None = None
    last_af: dict | None = None
    for raw in lines:
        line = raw.rstrip("\r\n")
        m = LINE.match(line)
        if not m:
            if version is None and not matched and (v := _VERSION.search(line)):
                version = v[1]
            continue
        matched = True
        t, level, member, msg = m[1], m[2], m[3], m[4]
        prev_t, last_t = last_t, t
        if "Advanced Sequence starting" in msg:
            if seq_start:
                out.append({"k": "sequence", "t": seq_start, "end": prev_t})
            seq_start = t
        elif "Advanced Sequence finished" in msg:
            if seq_start:
                out.append({"k": "sequence", "t": seq_start, "end": t})
            seq_start = None
        elif member == "Capture" and (c := _CAPTURE.search(msg)):
            capture = (t, float(c[1]), c[2].strip() or None)
        elif msg.startswith("Starting Category:"):
            take = _TAKE.search(msg)
            take_type = IMAGE_TYPES.get(take[1].upper()) if take else None
            if take_type:
                out.append({"k": "started", "t": t, "type": take_type})
            elif "Item: Dither" in msg:
                out.append(_event(t, "dither"))
            elif "Item: Center," in msg:
                out.append(_event(t, "center"))
            elif (f := _FILTER.search(msg)):
                out.append(_event(t, "filter", name=f[1].strip()))
            elif "DeepSkyObjectContainer" in msg and (g := _TARGET.search(msg)):
                out.append(_event(t, "target", name=g[1].strip()))
        elif member == "Detect" and (d := _DETECT.search(msg)):
            if af is not None:
                if af["pos"] is not None:
                    af["points"].append([af["pos"], round(float(d[1]), 3), int(d[2])])
            else:
                detect = (t, round(float(d[1]), 3), int(d[2]))
        elif member == "SaveToDisk" and "Saved image to " in msg:
            folder, name = split_saved_path(msg.split("Saved image to ", 1)[1])
            image_type = take_type or _image_type(folder, name)
            if image_type and name:
                start, exposure, filt = capture if capture else (t, None, None)
                rec = {"k": "image", "t": start, "saved": t, "type": image_type, "exp": exposure, "filter": filt,
                       "name": name, "dir": folder}
                if detect and detect[0] >= start:
                    rec["hfr"], rec["stars"] = detect[1], detect[2]
                out.append(rec)
            take_type = detect = None
        elif "Starting AutoFocus with initial position" in msg:
            af = {"k": "autofocus", "t": t, "end_t": None, "start": _int_end(msg), "end": None, "ok": None,
                  "reason": None, "temp": None, "points": [], "pos": None}
        elif af is not None and member == "MoveFocuserInternal":
            af["pos"] = _int_end(msg)
        elif af is not None and "AutoFocus completed" in msg:
            af.update(end=_int_end(msg), ok=True, end_t=t)
            af.pop("pos")
            out.append(af)
            last_af, af = af, None
        elif af is not None and "restoring the focuser position" in msg:
            af.update(end=_int_end(msg), ok=False, end_t=t)
            af.pop("pos")
            out.append(af)
            last_af, af = af, None
        elif af is not None and "AutoFocus cancelled" in msg:
            af["reason"] = "cancelled"
        elif "Autofocus notification received - Temperature" in msg and last_af is not None:
            temp = _NUMBER_END.search(msg)
            last_af["temp"] = round(float(temp[1]), 2) if temp else None
            last_af = None
        elif "Initializing Meridian Flip" in msg:
            out.append(_event(t, "flip_start"))
        elif "Exiting meridian flip" in msg:
            out.append(_event(t, "flip_end"))
        elif "Mount has parked" in msg:
            out.append(_event(t, "park"))
        elif member == "CoolCamera" and "Cooling Camera" in msg:
            temp = _COOL.search(msg)
            out.append(_event(t, "cool", temp=float(temp[1]) if temp else None))
        elif member == "WarmCamera" and "Warming Camera" in msg:
            out.append(_event(t, "warm"))
        elif "Starting polar alignment" in msg or "Starting Category: Polar Alignment" in msg:
            out.append(_event(t, "polar_alignment"))
        if af is not None and "significantly worse" in msg:
            af["reason"] = "worse"
        if level == "ERROR":
            out.append(_event(t, "error", kind=_kind(msg)))
        elif level == "WARNING" and "will not overwrite" not in msg:
            out.append(_event(t, "warning", kind=_kind(msg)))
    if not matched:
        return None
    if seq_start:
        out.append({"k": "sequence", "t": seq_start, "end": last_t})
    if af is not None:
        af.pop("pos")
        out.append(af)
    return [{"k": "app", "version": version}] + out
