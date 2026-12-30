"""Values from the file header (FITS, XISF, EXIF). Never mixed with path values."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from astrohactar.core.terms import Terms, norm

_SKIP = {"", "HISTORY", "COMMENT"}
_EXIF_TIME = ("EXIF DateTimeOriginal", "ExifIFD:DateTimeOriginal", "Image DateTime", "IFD0:ModifyDate")


@dataclass(frozen=True)
class HeaderValues:
    object_raw: str | None = None
    object: str | None = None
    object_suffix: str | None = None
    filter_raw: str | None = None
    filter: str | None = None  # known filter name, None if unknown
    image_type: str | None = None
    master: bool = False
    exposure: float | None = None
    gain: float | None = None
    offset: float | None = None
    iso: float | None = None
    ccd_temp: float | None = None
    set_temp: float | None = None
    binning: str | None = None
    camera: str | None = None
    telescope: str | None = None
    focal_length: float | None = None
    date_obs: datetime | None = None  # UTC, naive
    date_loc: datetime | None = None  # local time of the site, naive
    camera_time: datetime | None = None  # camera clock (EXIF), naive

    @property
    def filter_value(self) -> str | None:
        """Known filter name, otherwise the text from the header."""
        return self.filter or self.filter_raw


def _text(value: object) -> str | None:
    if value is None or isinstance(value, bool):
        return None
    text = str(value).strip().strip("'").strip()
    return text or None


def _number(value: object) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    text = str(value).strip().strip("'").strip()
    try:
        if "/" in text:
            top, _, bottom = text.partition("/")
            return float(top) / float(bottom)
        return float(text)
    except (ValueError, ZeroDivisionError):
        return None


def _datetime(value: object) -> datetime | None:
    text = _text(value)
    if not text or "T" not in text:
        return None
    try:
        return datetime.fromisoformat(text.removesuffix("Z")).replace(tzinfo=None)
    except ValueError:
        return None


def _image_type(text: str | None, terms: Terms) -> tuple[str | None, bool]:
    if not text:
        return None, False
    key = norm(text)
    master = key.startswith("master")
    if master:
        key = key[len("master"):]
    return terms.image_type(key) if key else None, master


def _cards(pairs: list) -> dict:
    cards: dict = {}
    for keyword, value, *_ in pairs:
        key = str(keyword).upper()
        if key not in _SKIP and key not in cards:
            cards[key] = value
    return cards


def _from_cards(cards: dict, terms: Terms) -> HeaderValues:
    object_raw = _text(cards.get("OBJECT"))
    name = terms.object(object_raw)
    filter_raw = _text(cards.get("FILTER"))
    image_type, master = _image_type(_text(cards.get("IMAGETYP")) or _text(cards.get("FRAME")), terms)
    exposure = _number(cards.get("EXPOSURE"))
    xbin, ybin = _number(cards.get("XBINNING")), _number(cards.get("YBINNING"))
    return HeaderValues(
        object_raw=object_raw,
        object=name.key if name else None,
        object_suffix=name.suffix if name else None,
        filter_raw=filter_raw,
        filter=terms.filter(filter_raw),
        image_type=image_type,
        master=master,
        exposure=exposure if exposure is not None else _number(cards.get("EXPTIME")),
        gain=_number(cards.get("GAIN")),
        offset=_number(cards.get("OFFSET")),
        ccd_temp=_number(cards.get("CCD-TEMP")),
        set_temp=_number(cards.get("SET-TEMP")),
        binning=f"{int(xbin)}x{int(ybin or xbin)}" if xbin else None,
        camera=_text(cards.get("INSTRUME")),
        telescope=_text(cards.get("TELESCOP")),
        focal_length=_number(cards.get("FOCALLEN")),
        date_obs=_datetime(cards.get("DATE-OBS")),
        date_loc=_datetime(cards.get("DATE-LOC")),
    )


def _from_exif(tags: dict) -> HeaderValues:
    def tag(*names: str) -> object:
        for name in names:
            value = tags.get(name)
            if value is not None and str(value).strip():
                return value
        return None

    when = None
    raw = tag(*_EXIF_TIME)
    if raw:
        try:
            when = datetime.strptime(str(raw).strip()[:19], "%Y:%m:%d %H:%M:%S")
        except ValueError:
            when = None
    return HeaderValues(
        camera=_text(tag("Image Model", "IFD0:Model")),
        exposure=_number(tag("EXIF ExposureTime", "ExifIFD:ExposureTime")),
        iso=_number(tag("EXIF ISOSpeedRatings", "ExifIFD:ISO")),
        camera_time=when,
    )


def header_values(meta: dict | None, terms: Terms) -> HeaderValues | None:
    if not meta:
        return None
    kind = meta.get("format")
    if kind == "fits":
        return _from_cards(_cards([card for hdu in meta.get("hdus", []) for card in hdu]), terms)
    if kind == "xisf":
        return _from_cards(_cards(meta.get("fits_keywords", [])), terms)
    if kind == "exif":
        return _from_exif(meta.get("tags", {}))
    return None
