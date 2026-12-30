"""Command line entry point."""

from __future__ import annotations

import os
import sys

import typer

from astrohactar import __version__
from astrohactar.core import i18n
from astrohactar.core.i18n import t


def _print_version(value: bool) -> None:
    if value:
        typer.echo(t("app.version", version=__version__))
        raise typer.Exit()


def build_app() -> typer.Typer:
    """Build the app. Help texts use the language that is active at this moment."""
    app = typer.Typer(no_args_is_help=True, add_completion=False, help=t("app.help"))

    @app.callback()
    def main(
        lang: str | None = typer.Option(None, "--lang", help=t("cli.lang_help")),
        version: bool = typer.Option(
            False, "--version", is_eager=True, callback=_print_version, help=t("cli.version_help")
        ),
    ) -> None:
        if lang:
            i18n.set_language(lang)

    @app.command("version", help=t("cli.version_help"))
    def version_cmd() -> None:
        typer.echo(t("app.version", version=__version__))

    return app


def _preparse(argv: list[str], name: str) -> str | None:
    for i, arg in enumerate(argv):
        if arg == name and i + 1 < len(argv):
            return argv[i + 1]
        if arg.startswith(name + "="):
            return arg.split("=", 1)[1]
    return None


def run() -> None:
    argv = sys.argv[1:]
    i18n.set_language(_preparse(argv, "--lang") or os.environ.get("ASTROHACTAR_LANG"))
    build_app()(args=argv, prog_name="astrohactar")
