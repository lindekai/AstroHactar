"""Values from the folder path: object, date, image type, filter and stage. Never mixed with header values."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from astrohactar.core.terms import Terms

_DATE = re.compile(r"^(\d{4})[-_.]?(\d{2})[-_.]?(\d{2})$")


@dataclass(frozen=True)
class PathValues:
    object: str | None = None
    object_suffix: str | None = None
    date: str | None = None
    image_type: str | None = None
    filter: str | None = None
    stage: str | None = None
    pattern: int | None = None


def parse_date(segment: str) -> str | None:
    match = _DATE.match(segment.strip())
    if not match:
        return None
    try:
        return date(int(match[1]), int(match[2]), int(match[3])).isoformat()
    except ValueError:
        return None


class PathRules:
    """Patterns are matched against the end of the path. {root} = any number of leading folders."""

    def __init__(self, patterns: tuple[str, ...], terms: Terms, roots: tuple[str, ...] = ()):
        self.terms = terms
        self.roots = {r.casefold() for r in roots if r}
        self.patterns: list[tuple[bool, list[str]]] = []
        for pattern in patterns:
            segments = [s for s in pattern.split("/") if s]
            any_prefix = bool(segments) and segments[0] == "{root}"
            self.patterns.append((any_prefix, segments[1:] if any_prefix else segments))

    def _is_object(self, value: str) -> bool:
        t = self.terms
        return not (
            parse_date(value) or t.image_type(value) or t.filter(value) or t.is_container(value)
            or t.is_intermediate_dir(value) or value.casefold() in self.roots
        )

    def _segment(self, template: str, value: str, out: dict) -> bool:
        if template == "*":
            return True
        if template == "{date}":
            out["date"] = parse_date(value)
            return out["date"] is not None
        if template == "{image_type}":
            out["image_type"] = self.terms.image_type(value)
            return out["image_type"] is not None
        if template == "{filter}":
            out["filter"] = self.terms.filter(value)
            return out["filter"] is not None
        if template == "{object}":
            name = self.terms.object(value) if self._is_object(value) else None
            if name is None:
                return False
            out["object"], out["object_suffix"] = name.key, name.suffix
            return True
        return template.casefold() == value.casefold()

    def match(self, parts: list[str]) -> tuple[int, dict] | None:
        for index, (any_prefix, segments) in enumerate(self.patterns):
            if len(segments) > len(parts) or (not any_prefix and len(segments) != len(parts)):
                continue
            tail = parts[len(parts) - len(segments):]
            out: dict = {}
            if all(self._segment(t, v, out) for t, v in zip(segments, tail, strict=True)):
                return index, out
        return None


def stage_of(parts: list[str], kind: str, terms: Terms, master: bool, under_light: bool) -> str | None:
    if master or parts[-1].casefold().startswith("master"):
        return "master"
    if any(terms.is_intermediate_dir(d) for d in parts[:-1]):
        return "intermediate"
    if kind in ("image", "xisf"):
        return "intermediate" if under_light else "processed"
    if kind in ("fits", "raw"):
        return "raw"
    return None


def path_values(rel: str, kind: str, rules: PathRules, master: bool = False) -> PathValues:
    parts = rel.split("/")
    dirs = parts[:-1]
    terms = rules.terms
    found = rules.match(parts)
    index, out = found if found else (None, {})
    image_type = out.get("image_type")
    if image_type is None:
        image_type = next((t for d in reversed(dirs) if (t := terms.image_type(d))), None)
    under_light = any(terms.image_type(d) == "light" for d in dirs)
    return PathValues(
        object=out.get("object"),
        object_suffix=out.get("object_suffix"),
        date=out.get("date"),
        image_type=image_type,
        filter=out.get("filter"),
        stage=stage_of(parts, kind, terms, master, under_light),
        pattern=index,
    )
