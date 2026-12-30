"""FITS: every header card of every HDU, plus a hash over the image data only.

The data hash covers the data bytes of all HDUs without headers and padding, so a copy
is still recognised after a header correction.
"""

from __future__ import annotations

import hashlib
import math

from astropy.io import fits
from astropy.io.fits.card import Undefined

from astrohactar.scanner.hashing import CHUNK, HashingReader

BLOCK = 2880


class FitsError(ValueError):
    """Not a FITS file, or damaged."""


def _json_value(value: object) -> object:
    if value is None or isinstance(value, Undefined):
        return None
    if isinstance(value, bool | int | str):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else repr(value)
    if isinstance(value, complex):
        return [value.real, value.imag]
    return str(value)


def _card(card: fits.Card) -> list:
    try:
        return [card.keyword, _json_value(card.value), card.comment]
    except Exception:  # malformed card: keep its raw text
        return [card.keyword, card.image[10:].strip(), ""]


def _has_end(header: bytes | bytearray) -> bool:
    return any(header[i : i + 8] == b"END     " for i in range(0, len(header), 80))


def _data_size(header: fits.Header) -> int:
    naxis = int(header.get("NAXIS", 0))
    if naxis == 0:
        return 0
    dims = [int(header.get(f"NAXIS{i}", 0)) for i in range(1, naxis + 1)]
    if header.get("GROUPS") is True and dims[0] == 0:
        dims = dims[1:]
    count = math.prod(dims)
    gcount = int(header.get("GCOUNT", 1))
    pcount = int(header.get("PCOUNT", 0))
    return abs(int(header["BITPIX"])) // 8 * gcount * (pcount + count)


def read_fits(reader: HashingReader) -> tuple[dict, str | None]:
    """Parse all HDUs from the stream. The caller drains the rest of the file afterwards."""
    hdus: list[list[list]] = []
    data_hash = hashlib.sha256()
    data_bytes = 0
    while True:
        first = not hdus
        block = reader.read(BLOCK)
        if len(block) < BLOCK:
            if first:
                raise FitsError("not a FITS file" if block else "empty file")
            break
        if first and not block.startswith(b"SIMPLE  ="):
            raise FitsError("not a FITS file")
        if not first and not block.startswith(b"XTENSION="):
            break
        raw = bytearray(block)
        while not _has_end(raw):
            more = reader.read(BLOCK)
            if len(more) < BLOCK:
                raise FitsError(f"truncated header in HDU {len(hdus)}")
            raw += more
        header = fits.Header.fromstring(raw.decode("ascii", errors="replace"))
        hdus.append([_card(c) for c in header.cards])
        size = _data_size(header)
        expected = reader.pos + size
        remaining = size
        while remaining:
            chunk = reader.read(min(remaining, CHUNK))
            if not chunk:
                raise FitsError(f"truncated: expected {expected} bytes, got {reader.pos}")
            data_hash.update(chunk)
            remaining -= len(chunk)
        data_bytes += size
        reader.read((-size) % BLOCK)
    return {"format": "fits", "hdus": hdus}, ("sha256:" + data_hash.hexdigest()) if data_bytes else None
