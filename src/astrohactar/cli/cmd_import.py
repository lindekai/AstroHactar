"""astrohactar import FILE…"""

from __future__ import annotations

from pathlib import Path

import typer

from astrohactar.cli.cmd_reindex import print_review
from astrohactar.cli.context import State, console
from astrohactar.core import i18n
from astrohactar.core.i18n import t
from astrohactar.store.importer import import_scan
from astrohactar.store.reindex import reindex

SYMBOL = {
    "imported": "[green]✔[/green]",
    "first": "[green]✔[/green]",
    "already": "[dim]–[/dim]",
    "incomplete": "[yellow]–[/yellow]",
    "older": "[yellow]–[/yellow]",
    "invalid": "[red]✖[/red]",
}


def register(app: typer.Typer) -> None:
    @app.command("import", help=t("import.help"))
    def import_cmd(ctx: typer.Context, files: list[Path] = typer.Argument(..., help=t("import.files_help"))) -> None:
        state: State = ctx.obj
        cfg, conn = state.config(), state.db()
        failed = changed = False
        for path in files:
            res = import_scan(conn, path, cfg)
            failed |= res.status == "invalid"
            changed |= res.status in ("imported", "first")
            text = t(
                f"import.{res.status}", name=path.name, source=res.source, files=i18n.num(res.files),
                new=i18n.num(res.new), changed=i18n.num(res.changed), gone=i18n.num(res.gone), error=res.message,
            )
            console.print(f"{SYMBOL[res.status]} {text}")
        if changed:
            print_review(reindex(conn, cfg))
        if failed:
            raise typer.Exit(1)
