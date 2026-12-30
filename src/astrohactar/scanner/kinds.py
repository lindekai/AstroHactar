"""File kind by extension."""

from __future__ import annotations

import os

KIND_BY_EXT = {
    ".fit": "fits", ".fits": "fits", ".fts": "fits",
    ".cr2": "raw", ".cr3": "raw", ".nef": "raw", ".arw": "raw", ".dng": "raw", ".raf": "raw", ".orf": "raw",
    ".xisf": "xisf",
    ".jpg": "image", ".jpeg": "image", ".png": "image", ".tif": "image", ".tiff": "image",
}


def kind_for(name: str) -> str:
    return KIND_BY_EXT.get(os.path.splitext(name)[1].lower(), "other")
