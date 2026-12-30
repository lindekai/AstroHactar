"""Recognise session log files by name and parse them into whitelisted records."""

from __future__ import annotations

import re
from pathlib import Path

from astrohactar.core.paths import fs_path
from astrohactar.scanner.parsers.nina_log import parse_nina_log
from astrohactar.scanner.parsers.nina_meta import parse_nina_meta
from astrohactar.scanner.parsers.phd2 import parse_phd2

PARSERS = ("nina_log", "phd2", "nina_meta")
_PHD2 = re.compile(r"^PHD2_GuideLog_.*\.txt$", re.IGNORECASE)
_META = re.compile(r"^(ImageMetaData|AcquisitionDetails|WeatherData)\.(csv|json)$", re.IGNORECASE)


def log_parser_for(rel_path: str) -> str | None:
    name = rel_path.replace("\\", "/").rsplit("/", 1)[-1]
    if _PHD2.match(name):
        return "phd2"
    if _META.match(name):
        return "nina_meta"
    if name.casefold().endswith(".log"):
        return "nina_log"
    return None


def parse_log(path: Path, parser: str) -> list[dict] | None:
    """Records of the file, or None if it is not a log of this kind."""
    with open(fs_path(path), encoding="utf-8-sig", errors="replace", newline="") as f:
        if parser == "nina_log":
            return parse_nina_log(f)
        if parser == "phd2":
            return parse_phd2(f)
        return parse_nina_meta(path.name, f.read())
