"""Shared state of one CLI call: configuration path, lazily loaded config and database."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn

import typer
from rich.console import Console

from astrohactar.core.config import Config, ConfigError, load_config
from astrohactar.core.i18n import t

console = Console(highlight=False, soft_wrap=True)


def fail(message: str, code: int = 2) -> NoReturn:
    console.print(f"[red]✖[/red] {message}")
    raise typer.Exit(code)


def config_error_text(err: ConfigError) -> str:
    text = t(err.key, **err.params)
    return text if err.key == "config.not_found" else t("config.invalid", error=text)


@dataclass
class State:
    config_path: Path
    _config: Config | None = None
    _db: sqlite3.Connection | None = None

    def config(self) -> Config:
        if self._config is None:
            try:
                self._config = load_config(self.config_path)
            except ConfigError as err:
                fail(config_error_text(err))
        return self._config

    def db(self) -> sqlite3.Connection:
        if self._db is None:
            from astrohactar.store.db import connect

            self._db = connect(self.config().database)
        return self._db
