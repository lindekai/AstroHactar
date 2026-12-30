"""astrohactar demo DIR"""

from __future__ import annotations

from pathlib import Path

import typer

from astrohactar.cli.context import console
from astrohactar.core import i18n
from astrohactar.core.i18n import t
from astrohactar.demo.archive import make_demo_archive


def register(app: typer.Typer) -> None:
    @app.command("demo", help=t("demo.help"))
    def demo(target: Path = typer.Argument(..., help=t("demo.dir_help"))) -> None:
        if target.exists() and (not target.is_dir() or any(target.iterdir())):
            console.print(t("demo.not_empty", path=str(target)))
            raise typer.Exit(1)
        manifest = make_demo_archive(target)
        files = i18n.num(sum(manifest.files.values()))
        sources = len(manifest.sources)
        console.print("[green]✔[/green] " + t("demo.created", path=str(target), files=files, sources=sources))
        console.print(t("demo.next_step", config=str(manifest.config_path)))
