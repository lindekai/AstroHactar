"""Word lists for image types, filters and objects (German and English), extendable via the configuration."""

from __future__ import annotations

import csv
import io
import re
import tomllib
import unicodedata
from dataclasses import dataclass
from importlib import resources
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from astrohactar.core.config import Config

_SEP = re.compile(r"[\s\-_/.]+")
_SUFFIX_CHARS = " _-–—,.()"
_CATALOG = re.compile(
    r"^(?P<cat>messier|barnard|caldwell|abell|ngc|ldn|lbn|arp|vdb|ced|pgc|ugc|sh\s?2|ic|m|b|c)"
    r"\s*-?\s*(?P<num>\d+)(?P<letter>[a-z](?=$|[\s_\-–—,.()]))?(?=$|[\s_\-–—,.()])(?P<rest>.*)$",
    re.IGNORECASE,
)
_PREFIX = {
    "messier": "M", "m": "M", "barnard": "B", "b": "B", "caldwell": "C", "c": "C", "abell": "Abell",
    "ngc": "NGC", "ldn": "LDN", "lbn": "LBN", "arp": "Arp", "vdb": "vdB", "ced": "Ced", "pgc": "PGC",
    "ugc": "UGC", "sh2": "Sh2-", "ic": "IC",
}


def norm(text: str) -> str:
    """Comparison key: Unicode NFC, no case, no spaces or - _ / ."""
    return _SEP.sub("", unicodedata.normalize("NFC", text).casefold())


def clean(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split())


@dataclass(frozen=True)
class ObjectName:
    key: str
    suffix: str | None = None


def _suffix(rest: str) -> str | None:
    rest = rest.strip(_SUFFIX_CHARS)
    return rest or None


def catalog_key(text: str) -> ObjectName | None:
    """'M 42 Snapshot' -> M42 + 'Snapshot'. Only catalog designations, no names."""
    match = _CATALOG.match(clean(text))
    if not match:
        return None
    prefix = _PREFIX[re.sub(r"\s", "", match["cat"]).lower()]
    letter = (match["letter"] or "").upper()
    return ObjectName(f"{prefix}{int(match['num'])}{letter}", _suffix(match["rest"]))


class Terms:
    def __init__(self, types: dict[str, str], filters: dict[str, str], names: dict[str, dict[str, str]],
                 aliases: dict[str, str], containers: list[str], intermediate: list[str]):
        self._types = types
        self._filters = filters
        self._names = names
        self._aliases = sorted(aliases.items(), key=lambda item: -len(item[0]))
        self._containers = {c.casefold() for c in containers}
        self._intermediate = {d.casefold() for d in intermediate}

    @classmethod
    def load(cls, config: Config | None = None) -> Terms:
        data_dir = resources.files("astrohactar.data")
        data = tomllib.loads(data_dir.joinpath("terms.toml").read_text(encoding="utf-8"))
        types: dict[str, str] = {}
        for table in (data["image_types"], config.image_type_terms if config else {}):
            for kind, words in table.items():
                for word in (kind, *words):
                    types[norm(word)] = kind
        filters: dict[str, str] = {}
        for table in (data["filters"], config.filters if config else {}):
            for canonical, words in table.items():
                for word in (canonical, *words):
                    filters[norm(word)] = canonical
        names: dict[str, dict[str, str]] = {}
        aliases: dict[str, str] = {}
        rows = csv.DictReader(io.StringIO(data_dir.joinpath("objects.csv").read_text(encoding="utf-8")))
        for row in rows:
            names[row["key"]] = {"en": row["en"], "de": row["de"] or row["en"]}
            for alias in (row["en"], row["de"], *(row["aliases"] or "").split("|")):
                if alias.strip():
                    aliases[clean(alias).casefold()] = row["key"]
        for key, words in (config.object_aliases if config else {}).items():
            target = (catalog_key(key) or ObjectName(clean(key))).key
            for word in words:
                aliases[clean(word).casefold()] = target
        folders = data["folders"]
        return cls(types, filters, names, aliases, folders["containers"], folders["intermediate"])

    def image_type(self, text: str | None) -> str | None:
        return self._types.get(norm(text)) if text else None

    def filter(self, text: str | None) -> str | None:
        return self._filters.get(norm(text)) if text else None

    def object(self, text: str | None) -> ObjectName | None:
        if not text or not clean(text):
            return None
        found = catalog_key(text)
        if found:
            return found
        original = clean(text)
        low = original.casefold()
        for alias, key in self._aliases:
            if low == alias:
                return ObjectName(key)
            if low.startswith(alias) and low[len(alias)] in _SUFFIX_CHARS:
                rest = original[len(alias):] if len(low) == len(original) else low[len(alias):]
                return ObjectName(key, _suffix(rest))
        return ObjectName(original)

    def object_name(self, key: str, lang: str = "en") -> str | None:
        names = self._names.get(key)
        if not names:
            return None
        return names.get(lang) or names["en"]

    def is_container(self, segment: str) -> bool:
        return segment.casefold() in self._containers

    def is_intermediate_dir(self, segment: str) -> bool:
        return segment.casefold() in self._intermediate
