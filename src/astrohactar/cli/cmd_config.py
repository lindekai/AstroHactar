"""astrohactar config init | check"""

from __future__ import annotations

import typer

from astrohactar.cli.context import State, console
from astrohactar.core.config import example_config_text
from astrohactar.core.i18n import t


def register(app: typer.Typer) -> None:
    config_app = typer.Typer(help=t("config.help"), no_args_is_help=True)
    app.add_typer(config_app, name="config")

    @config_app.command("init", help=t("config.init_help"))
    def init(ctx: typer.Context) -> None:
        state: State = ctx.obj
        path = state.config_path
        if path.exists():
            console.print(t("config.exists", path=str(path)))
            raise typer.Exit(1)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(example_config_text(), encoding="utf-8")
        console.print("[green]✔[/green] " + t("config.created", path=str(path)))

    @config_app.command("check", help=t("config.check_help"))
    def check(ctx: typer.Context) -> None:
        cfg = ctx.obj.config()
        archive = cfg.archive.source if cfg.archive else "—"
        console.print("[green]✔[/green] " + t("config.ok", sources=len(cfg.sources), archive=archive))
