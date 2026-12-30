"""Conflicts between header and path, and other notes per file. Nothing is corrected here."""

from __future__ import annotations

from dataclasses import dataclass

from astrohactar.derive.header import HeaderValues
from astrohactar.derive.pathinfo import PathValues

CODES = (
    "filter_mismatch",
    "object_mismatch",
    "image_type_mismatch",
    "missing_object",
    "ambiguous_time",
    "truncated_fits",
    "unreadable",
    "header_changed_copy",
    "stale_workspace",
    "late_flats",
)


@dataclass(frozen=True)
class Issue:
    code: str
    field: str | None = None
    header_value: str | None = None
    path_value: str | None = None


def compare(h: HeaderValues | None, p: PathValues, local_time: str | None = None,
            ambiguous: bool = False) -> list[Issue]:
    out: list[Issue] = []
    if h and h.filter_value and p.filter and h.filter_value != p.filter:
        out.append(Issue("filter_mismatch", "filter", h.filter_raw, p.filter))
    if h and h.object and p.object and h.object != p.object:
        out.append(Issue("object_mismatch", "object", h.object_raw, p.object))
    if h and h.image_type and p.image_type and h.image_type != p.image_type:
        out.append(Issue("image_type_mismatch", "image_type", h.image_type, p.image_type))
    image_type = (h.image_type if h else None) or p.image_type
    if image_type == "light" and p.stage == "raw" and not (h and h.object) and not p.object:
        out.append(Issue("missing_object", "object"))
    if ambiguous:
        out.append(Issue("ambiguous_time", "time", local_time))
    return out
