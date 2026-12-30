"""EXIF for camera RAWs and images: exiftool if installed, otherwise exifread."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import exifread

from astrohactar.core.paths import fs_path

_SKIP = ("JPEGThumbnail", "TIFFThumbnail", "Thumbnail ", "EXIF MakerNote", "MakerNote Tag 0x")
_EXIFREAD = f"exifread {getattr(exifread, '__version__', '')}".strip()


def exiftool_available() -> bool:
    return shutil.which("exiftool") is not None


def read_exifread(path: Path) -> dict | None:
    with open(fs_path(path), "rb") as f:
        tags = exifread.process_file(f, details=True, debug=False)
    out = {k: str(v) for k, v in tags.items() if not k.startswith(_SKIP)}
    return {"format": "exif", "extractor": _EXIFREAD, "tags": out} if out else None


def read_exiftool(path: Path) -> dict | None:
    """All tags with group names. File system tags (name, folder, dates) are dropped."""
    proc = subprocess.run(
        ["exiftool", "-json", "-G1", "-a", "-n", fs_path(path)],
        capture_output=True, text=True, encoding="utf-8", timeout=120, check=False,
    )
    if proc.returncode not in (0, 1) or not proc.stdout.strip():
        return None
    data = json.loads(proc.stdout)[0]
    tags = {
        k: v
        for k, v in data.items()
        if k != "SourceFile"
        and not k.startswith(("System:", "ExifTool:"))
        and not (isinstance(v, str) and v.startswith("(Binary data"))
    }
    return {"format": "exif", "extractor": "exiftool", "tags": tags} if tags else None


def read_raw_meta(path: Path, use_exiftool: bool) -> dict | None:
    if use_exiftool:
        meta = read_exiftool(path)
        if meta:
            return meta
    return read_exifread(path)
