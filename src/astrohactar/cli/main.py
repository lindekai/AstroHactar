"""Command line entry point."""

from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path

import typer

from astrohactar import __version__
from astrohactar.cli.context import State
from astrohactar.core import i18n
from astrohactar.core.config import ConfigError, default_config_path, load_config
from astrohactar.core.i18n import t

# Every module has register(app). Later tasks extend this tuple.
COMMANDS = ("cmd_config", "cmd_demo", "cmd_scan", "cmd_import", "cmd_reindex", "cmd_report", "cmd_sources",
            "cmd_logs", "cmd_session")


def _print_version(value: bool) -> None:
    if value:
        typer.echo(t("app.version", version=__version__))
        raise typer.Exit()


def build_app() -> typer.Typer:
    """Build the app. Help texts use the language that is active at this moment."""
    app = typer.Typer(no_args_is_help=True, add_completion=False, help=t("app.help"))

    @app.callback()
    def main(
        ctx: typer.Context,
        config: Path | None = typer.Option(None, "--config", help=t("cli.config_help")),
        lang: str | None = typer.Option(None, "--lang", help=t("cli.lang_help")),
        version: bool = typer.Option(
            False, "--version", is_eager=True, callback=_print_version, help=t("cli.version_help")
        ),
    ) -> None:
        if lang:
            i18n.set_language(lang)
        ctx.obj = State(config_path=config or default_config_path())

    @app.command("version", help=t("cli.version_help"))
    def version_cmd() -> None:
        typer.echo(t("app.version", version=__version__))

    for name in COMMANDS:
        importlib.import_module(f"astrohactar.cli.{name}").register(app)
    return app


def _preparse(argv: list[str], name: str) -> str | None:
    for i, arg in enumerate(argv):
        if arg == name and i + 1 < len(argv):
            return argv[i + 1]
        if arg.startswith(name + "="):
            return arg.split("=", 1)[1]
    return None


def run() -> None:
    """Language order: --lang, ASTROHACTAR_LANG, [general] language, system setting."""
    argv = sys.argv[1:]
    lang = _preparse(argv, "--lang") or os.environ.get("ASTROHACTAR_LANG")
    if not lang:
        cfg = _preparse(argv, "--config")
        try:
            lang = load_config(Path(cfg) if cfg else default_config_path()).language
        except ConfigError:
            lang = None
    i18n.set_language(lang)
    build_app()(args=argv, prog_name="astrohactar")
