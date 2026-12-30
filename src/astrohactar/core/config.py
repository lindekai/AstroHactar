"""Configuration file (TOML). Relative paths are resolved against the folder of the file."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

from platformdirs import user_config_path, user_data_path

from astrohactar.core.paths import clean_rel

KINDS = ("nas", "local", "external")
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


def _default_db() -> Path:
    return user_data_path("astrohactar", appauthor=False) / "archive.sqlite"


@dataclass
class Config:
    path: Path | None
    language: str = "auto"
    database: Path = field(default_factory=_default_db)
    night_starts_at: str = "12:00"
    session_gap_minutes: int = 90
    sources: list[Source] = field(default_factory=list)
    archive: Archive | None = None
    workspaces: list[Workspace] = field(default_factory=list)
    exclude: tuple[str, ...] = DEFAULT_EXCLUDE
    scan_out: Path | None = None
    raw: dict = field(default_factory=dict)

    def find_source(self, name: str) -> Source | None:
        return next((s for s in self.sources if s.name == name), None)

    @property
    def scan_dir(self) -> Path:
        return self.scan_out or self.database.parent / "scans"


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


def parse_config(data: dict, path: Path | None = None) -> Config:
    base = path.parent.resolve() if path else Path.cwd()
    general = data.get("general", {})
    cfg = Config(path=path, raw=data)
    cfg.language = str(general.get("language", "auto"))
    if "database" in general:
        cfg.database = _path(general["database"], base)
    cfg.night_starts_at = str(general.get("night_starts_at", "12:00"))
    cfg.session_gap_minutes = int(general.get("session_gap_minutes", 90))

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
