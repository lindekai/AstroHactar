"""astrohactar logs import [DIR…]"""

from __future__ import annotations

from pathlib import Path

import typer
from rich.markup import escape

from astrohactar.cli.cmd_reindex import print_review
from astrohactar.cli.context import State, console, fail
from astrohactar.core import i18n
from astrohactar.core.i18n import t
from astrohactar.store.logs import import_log_dirs
from astrohactar.store.reindex import reindex


def register(app: typer.Typer) -> None:
    logs_app = typer.Typer(help=t("logs.help"), no_args_is_help=True)
    app.add_typer(logs_app, name="logs")

    @logs_app.command("import", help=t("logs.import_help"))
    def import_cmd(ctx: typer.Context,
                   dirs: list[Path] = typer.Argument(None, help=t("logs.dirs_help"))) -> None:
        state: State = ctx.obj
        cfg, conn = state.config(), state.db()
        targets = tuple(dirs) if dirs else cfg.log_dirs
        if not targets:
            fail(t("logs.no_dirs"))
        res = import_log_dirs(conn, targets)
        for path in res.missing_dirs:
            console.print("[yellow]⚠[/yellow] " + t("logs.missing_dir", path=escape(path)))
        for name, error in res.errors:
            console.print("[red]✖[/red] " + t("logs.read_error", name=escape(name), error=escape(error)))
        console.print("[green]✔[/green] " + t("logs.imported", found=i18n.num(res.found), new=i18n.num(res.new)))
        if res.new:
            print_review(reindex(conn, cfg))
