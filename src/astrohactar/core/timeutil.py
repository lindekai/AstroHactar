"""All timestamps in files and database: UTC, 'YYYY-MM-DDTHH:MM:SSZ'."""

from __future__ import annotations

import re
from datetime import datetime, timezone

UTC = timezone.utc
_FMT = "%Y-%m-%dT%H:%M:%SZ"


def utcnow() -> datetime:
    return datetime.now(UTC)


def utc_iso(dt: datetime) -> str:
    return dt.astimezone(UTC).strftime(_FMT)


def parse_utc(text: str) -> datetime:
    return datetime.strptime(text, _FMT).replace(tzinfo=UTC)


def ns_to_iso(ns: int) -> str:
    try:
        return utc_iso(datetime.fromtimestamp(ns // 1_000_000_000, UTC))
    except (OverflowError, OSError, ValueError):
        return "1970-01-01T00:00:00Z"


def parse_age_days(text: str) -> int:
    """'90d' -> 90, '12m' -> 360, '2y' -> 730."""
    match = re.fullmatch(r"\s*(\d+)\s*([dmy])\s*", text.lower())
    if not match:
        raise ValueError(text)
    return int(match.group(1)) * {"d": 1, "m": 30, "y": 365}[match.group(2)]
