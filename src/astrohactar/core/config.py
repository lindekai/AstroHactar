"""Configuration file (TOML). Relative paths are resolved against the folder of the file."""

from __future__ import annotations

import os
import re
import tomllib
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from platformdirs import user_config_path, user_data_path

from astrohactar.core.paths import clean_rel

KINDS = ("nas", "local", "external")
IMAGE_TYPES = ("light", "dark", "flat", "bias", "darkflat")
PLACEHOLDERS = ("root", "object", "date", "image_type", "filter")
DEFAULT_EXCLUDE = (
    "@eaDir",
    "#recycle",
    "#snapshot",
    ".DS_Store",
    "._*",
    "Thumbs.db",
    "desktop.ini",
    ".astrohactar-quarantine",
)
DEFAULT_PATTERNS = (
    "{root}/{object}/{date}/{image_type}/{filter}/*",
    "{root}/{object}/{date}/{image_type}/*",
    "{root}/{date}/{image_type}/{filter}/*",
    "{root}/{date}/{image_type}/*",
)
DEFAULT_PREFER_NOT = ("*TMP*", "*Backup*", "*Kopie*", "*copy*")
DEFAULT_REJECTED_DIRS = ("rejected", "aussortiert", "bad", "schlecht", "verworfen", "discarded", "trash")
_PLACEHOLDER = re.compile(r"\{(\w+)\}")
_HHMM = re.compile(r"([01]\d|2[0-3]):[0-5]\d")


class ConfigError(Exception):
    """key is a translation key, params fill its placeholders."""

    def __init__(self, key: str, /, **params: object):
        super().__init__(key)
        self.key = key
        self.params = params


@dataclass(frozen=True)
class Source:
    name: str
    kind: str
    path: Path
    role: str = "other"  # archive | workspace | other


@dataclass(frozen=True)
class Archive:
    source: str
    roots: tuple[str, ...] = ()  # empty = the whole source
    inbox: str | None = None
    max_scan_age_days: int = 30


@dataclass(frozen=True)
class Workspace:
    name: str
    path: Path
    stale_after_days: int = 90


@dataclass(frozen=True)
class Camera:
    match: str  # part of the camera model, compared without case
    timezone: str  # the zone the camera clock runs on


@dataclass(frozen=True)
class WeakFrames:
    """When a light counts as weak, compared with the mean of its night."""

    hfr_factor: float = 1.3
    stars_factor: float = 0.7
    min_stars: int = 0  # fixed minimum, 0 = off
    max_rms_arcsec: float = 1.5


def _default_db() -> Path:
    return user_data_path("astrohactar", appauthor=False) / "archive.sqlite"


def load_zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        raise ConfigError("config.err_timezone", value=name) from None


def system_zone() -> ZoneInfo | None:
    """The system time zone with its daylight saving rules, if it can be determined."""
    candidates = []
    if os.environ.get("TZ"):
        candidates.append(os.environ["TZ"].lstrip(":"))
    try:
        link = os.readlink("/etc/localtime")
    except OSError:
        link = ""
    if "zoneinfo/" in link:
        candidates.append(link.split("zoneinfo/", 1)[1])
    for name in candidates:
        try:
            return ZoneInfo(name)
        except (ZoneInfoNotFoundError, ValueError):
            continue
    return None


@dataclass
class Config:
    path: Path | None
    language: str = "auto"
    database: Path = field(default_factory=_default_db)
    night_starts_at: str = "12:00"
    session_gap_minutes: int = 90
    timezone: str = "auto"
    sources: list[Source] = field(default_factory=list)
    archive: Archive | None = None
    workspaces: list[Workspace] = field(default_factory=list)
    exclude: tuple[str, ...] = DEFAULT_EXCLUDE
    scan_out: Path | None = None
    cameras: list[Camera] = field(default_factory=list)
    filters: dict[str, tuple[str, ...]] = field(default_factory=dict)
    object_aliases: dict[str, tuple[str, ...]] = field(default_factory=dict)
    image_type_terms: dict[str, tuple[str, ...]] = field(default_factory=dict)
    path_patterns: tuple[str, ...] = DEFAULT_PATTERNS
    keep_prefer_not: tuple[str, ...] = DEFAULT_PREFER_NOT
    log_dirs: tuple[Path, ...] = ()
    rejected_dirs: tuple[str, ...] = DEFAULT_REJECTED_DIRS
    weak: WeakFrames = field(default_factory=WeakFrames)
    raw: dict = field(default_factory=dict)

    def find_source(self, name: str) -> Source | None:
        return next((s for s in self.sources if s.name == name), None)

    @property
    def scan_dir(self) -> Path:
        return self.scan_out or self.database.parent / "scans"

    def zone(self) -> ZoneInfo | None:
        """Time zone of the observing site; None if 'auto' cannot be resolved."""
        return system_zone() if self.timezone == "auto" else load_zone(self.timezone)


def default_config_path() -> Path:
    env = os.environ.get("ASTROHACTAR_CONFIG")
    if env:
        return Path(env).expanduser()
    return user_config_path("astrohactar", appauthor=False) / "config.toml"


def example_config_text() -> str:
    return resources.files("astrohactar.data").joinpath("config.example.toml").read_text(encoding="utf-8")


def _path(value: object, base: Path) -> Path:
    path = Path(os.path.expandvars(str(value))).expanduser()
    return path if path.is_absolute() else base / path


def _req(table: dict, key: str, section: str) -> object:
    if key not in table:
        raise ConfigError("config.err_missing_key", key=key, section=section)
    return table[key]


def _strings(value: object) -> tuple[str, ...]:
    if isinstance(value, str):
        return (value,)
    return tuple(str(v) for v in value)  # type: ignore[union-attr]


def _parse_derive(cfg: Config, data: dict) -> None:
    if cfg.timezone != "auto":
        load_zone(cfg.timezone)
    if not _HHMM.fullmatch(cfg.night_starts_at):
        raise ConfigError("config.err_time", key="night_starts_at", value=cfg.night_starts_at)
    for entry in data.get("cameras", []):
        camera = Camera(str(_req(entry, "match", "[[cameras]]")), str(_req(entry, "timezone", "[[cameras]]")))
        load_zone(camera.timezone)
        cfg.cameras.append(camera)
    cfg.filters = {str(k): _strings(v) for k, v in data.get("filters", {}).items()}
    cfg.object_aliases = {str(k): _strings(v) for k, v in data.get("objects", {}).get("aliases", {}).items()}
    for name, words in data.get("image_types", {}).items():
        if name not in IMAGE_TYPES:
            raise ConfigError("config.err_image_type", name=name, types=", ".join(IMAGE_TYPES))
        cfg.image_type_terms[name] = _strings(words)
    patterns = data.get("path_rules", {}).get("patterns")
    if patterns:
        for pattern in patterns:
            if set(_PLACEHOLDER.findall(pattern)) - set(PLACEHOLDERS):
                raise ConfigError("config.err_pattern", pattern=pattern, names=", ".join(PLACEHOLDERS))
        cfg.path_patterns = tuple(str(p) for p in patterns)
    if "prefer_not" in data.get("keep", {}):
        cfg.keep_prefer_not = _strings(data["keep"]["prefer_not"])


def parse_config(data: dict, path: Path | None = None) -> Config:
    base = path.parent.resolve() if path else Path.cwd()
    general = data.get("general", {})
    cfg = Config(path=path, raw=data)
    cfg.language = str(general.get("language", "auto"))
    if "database" in general:
        cfg.database = _path(general["database"], base)
    cfg.night_starts_at = str(general.get("night_starts_at", "12:00"))
    cfg.session_gap_minutes = int(general.get("session_gap_minutes", 90))
    cfg.timezone = str(general.get("timezone", "auto"))

    names: set[str] = set()
    for entry in data.get("sources", []):
        name = str(_req(entry, "name", "[[sources]]"))
        kind = str(_req(entry, "kind", f"[[sources]] {name}"))
        if kind not in KINDS:
            raise ConfigError("config.err_bad_kind", name=name, kind=kind)
        if name in names:
            raise ConfigError("config.err_duplicate_source", name=name)
        names.add(name)
        cfg.sources.append(Source(name, kind, _path(_req(entry, "path", f"[[sources]] {name}"), base)))

    for entry in data.get("workspaces", []):
        name = str(_req(entry, "name", "[[workspaces]]"))
        if name in names:
            raise ConfigError("config.err_duplicate_source", name=name)
        names.add(name)
        wpath = _path(_req(entry, "path", f"[[workspaces]] {name}"), base)
        cfg.workspaces.append(Workspace(name, wpath, int(entry.get("stale_after_days", 90))))
        cfg.sources.append(Source(name, "local", wpath, role="workspace"))

    if not cfg.sources:
        raise ConfigError("config.err_no_sources")

    if "archive" in data:
        table = data["archive"]
        src = str(_req(table, "source", "[archive]"))
        if src not in names or any(w.name == src for w in cfg.workspaces):
            raise ConfigError("config.err_archive_source", name=src)
        cfg.archive = Archive(
            source=src,
            roots=tuple(clean_rel(str(r)) for r in table.get("roots", [])),
            inbox=clean_rel(str(table["inbox"])) if table.get("inbox") else None,
            max_scan_age_days=int(table.get("max_scan_age_days", 30)),
        )
        cfg.sources = [Source(s.name, s.kind, s.path, "archive") if s.name == src else s for s in cfg.sources]

    scan = data.get("scan", {})
    cfg.exclude = DEFAULT_EXCLUDE + tuple(str(x) for x in scan.get("exclude", []))
    if "out" in scan:
        cfg.scan_out = _path(scan["out"], base)
    sessions = data.get("sessions", {})
    cfg.log_dirs = tuple(_path(p, base) for p in sessions.get("log_dirs", []))
    if "rejected_dirs" in sessions:
        cfg.rejected_dirs = _strings(sessions["rejected_dirs"])
    weak = data.get("weak_frames", {})
    try:
        cfg.weak = WeakFrames(float(weak.get("hfr_factor", 1.3)), float(weak.get("stars_factor", 0.7)),
                              int(weak.get("min_stars", 0)), float(weak.get("max_rms_arcsec", 1.5)))
    except (TypeError, ValueError):
        raise ConfigError("config.err_weak_frames") from None
    _parse_derive(cfg, data)
    return cfg


def load_config(path: Path) -> Config:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ConfigError("config.not_found", path=str(path)) from None
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as err:
        raise ConfigError("config.err_syntax", error=str(err)) from None
    return parse_config(data, path)
