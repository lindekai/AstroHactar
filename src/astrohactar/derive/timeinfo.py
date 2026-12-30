"""Observation time in UTC and local time, and the observing night (date of the evening)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from astrohactar.derive.header import HeaderValues

UTC = timezone.utc


@dataclass(frozen=True)
class TimeInfo:
    utc: str | None = None
    local: str | None = None
    source: str | None = None  # date_obs | date_loc | camera
    night: str | None = None
    ambiguous: bool = False


def parse_hhmm(text: str) -> time:
    hours, minutes = text.split(":")
    return time(int(hours), int(minutes))


def local_to_utc(local: datetime, zone: ZoneInfo) -> datetime | None:
    """None if the local time is ambiguous or does not exist (daylight saving time change)."""
    first = local.replace(tzinfo=zone, fold=0)
    second = local.replace(tzinfo=zone, fold=1)
    if first.utcoffset() != second.utcoffset():
        return None
    return first.astimezone(UTC)


def night_of(local: datetime, starts: time) -> str:
    day = local.date() - timedelta(days=1) if local.time() < starts else local.date()
    return day.isoformat()


def obs_time(h: HeaderValues, zone: ZoneInfo | None, camera_zone: ZoneInfo | None, starts: time) -> TimeInfo:
    utc: datetime | None = None
    local: datetime | None = None
    source: str | None = None
    ambiguous = False
    if h.date_obs:
        source = "date_obs"
        utc = h.date_obs.replace(tzinfo=UTC)
        if h.date_loc:
            local = h.date_loc
        elif zone:
            local = utc.astimezone(zone).replace(tzinfo=None)
    elif h.date_loc:
        source, local = "date_loc", h.date_loc
        if zone:
            utc = local_to_utc(local, zone)
            ambiguous = utc is None
    elif h.camera_time:
        source, local = "camera", h.camera_time
        if camera_zone:
            utc = local_to_utc(local, camera_zone)
            ambiguous = utc is None
    return TimeInfo(
        utc=utc.strftime("%Y-%m-%dT%H:%M:%SZ") if utc else None,
        local=local.isoformat(timespec="seconds") if local else None,
        source=source,
        night=night_of(local, starts) if local else None,
        ambiguous=ambiguous,
    )
