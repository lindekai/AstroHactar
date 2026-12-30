"""XISF (PixInsight): FITS keywords and properties from the XML header."""

from __future__ import annotations

import struct
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

from astrohactar.scanner.hashing import HashingReader

SIGNATURE = b"XISF0100"
MAX_HEADER = 16 * 1024 * 1024


class XisfError(ValueError):
    """Not an XISF file, or damaged header."""


def read_xisf(reader: HashingReader) -> dict:
    if reader.read(8) != SIGNATURE:
        raise XisfError("not an XISF file")
    raw = reader.read(8)
    if len(raw) < 8:
        raise XisfError("truncated XISF header")
    length = struct.unpack("<I", raw[:4])[0]
    if length > MAX_HEADER:
        raise XisfError("XISF header too large")
    xml = reader.read(length)
    if len(xml) < length:
        raise XisfError("truncated XISF header")
    try:
        root = ET.fromstring(xml.rstrip(b"\x00 "))
    except ET.ParseError as err:
        raise XisfError(f"invalid XISF header: {err}") from None
    keywords: list[list[str]] = []
    properties: dict[str, str] = {}
    for el in root.iter():
        tag = el.tag.rsplit("}", 1)[-1]
        if tag == "FITSKeyword":
            keywords.append([el.get("name", ""), el.get("value", ""), el.get("comment", "")])
        elif tag == "Property" and el.get("id"):
            value = el.get("value")
            properties[el.get("id")] = value if value is not None else (el.text or "").strip()
    return {"format": "xisf", "fits_keywords": keywords, "properties": properties}


def build_xisf(keywords: list[tuple[str, str, str]], properties: dict[str, str], data: bytes = b"\0" * 128) -> bytes:
    """A minimal valid XISF file – for tests and the demo archive."""
    q = {'"': "&quot;"}
    kw = "".join(f'<FITSKeyword name="{n}" value="{escape(v, q)}" comment="{escape(c, q)}"/>' for n, v, c in keywords)
    props = "".join(f'<Property id="{i}" type="String">{escape(v)}</Property>' for i, v in properties.items())
    offset = 4096
    body = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<xisf version="1.0" xmlns="http://www.pixinsight.com/xisf">'
        f'<Image geometry="8:8:1" sampleFormat="UInt16" location="attachment:{offset}:{len(data)}">'
        f"{kw}{props}</Image></xisf>"
    ).encode()
    head = SIGNATURE + struct.pack("<I", len(body)) + b"\0\0\0\0" + body
    return head + b"\0" * (offset - len(head)) + data
