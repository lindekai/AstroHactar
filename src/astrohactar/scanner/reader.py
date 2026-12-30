"""Read one file once: SHA-256 of the whole file plus metadata of known kinds."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from astrohactar.core.paths import fs_path
from astrohactar.scanner.hashing import HashingReader
from astrohactar.scanner.parsers.exif import read_raw_meta
from astrohactar.scanner.parsers.fits import read_fits
from astrohactar.scanner.parsers.xisf import read_xisf


@dataclass(frozen=True)
class FileRead:
    sha256: str | None
    data_hash: str | None
    meta: dict | None
    error: tuple[str, str] | None  # (stage, message)


def _describe(err: Exception) -> str:
    return str(err) or type(err).__name__


def read_file(path: Path, kind: str, use_exiftool: bool) -> FileRead:
    meta: dict | None = None
    data_hash: str | None = None
    error: tuple[str, str] | None = None
    try:
        with open(fs_path(path), "rb") as f:
            reader = HashingReader(f)
            try:
                if kind == "fits":
                    meta, data_hash = read_fits(reader)
                elif kind == "xisf":
                    meta = read_xisf(reader)
            except OSError:
                raise
            except Exception as err:  # damaged header: keep hash, report the problem
                meta, data_hash, error = None, None, ("header", _describe(err))
            reader.drain()
            sha = reader.hexdigest()
    except OSError as err:
        return FileRead(None, None, None, ("read", _describe(err)))
    if kind in ("raw", "image"):
        try:
            meta = read_raw_meta(path, use_exiftool)
        except Exception as err:
            error = ("header", _describe(err))
    return FileRead(sha, data_hash, meta, error)
