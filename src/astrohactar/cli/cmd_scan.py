"""astrohactar scan SOURCE"""

from __future__ import annotations

from pathlib import Path

import typer
from rich.progress import BarColumn, MofNCompleteColumn, Progress, TextColumn, TimeRemainingColumn

from astrohactar.cli.context import State, console, fail
from astrohactar.core import i18n
from astrohactar.core.i18n import t
from astrohactar.core.timeutil import parse_age_days
from astrohactar.scanner.run import ScanInterrupted, ScanOptions, ScanStart, scan_source


def register(app: typer.Typer) -> None:
    @app.command("scan", help=t("scan.help"))
    def scan(
        ctx: typer.Context,
        source: str = typer.Argument(..., help=t("scan.source_help")),
        out: Path | None = typer.Option(None, "--out", help=t("scan.out_help")),
        path: Path | None = typer.Option(None, "--path", help=t("scan.path_help")),
        rehash: bool = typer.Option(False, "--rehash", help=t("scan.rehash_help")),
        rehash_older: str | None = typer.Option(None, "--rehash-older", help=t("scan.rehash_older_help")),
        restart: bool = typer.Option(False, "--restart", help=t("scan.restart_help")),
    ) -> None:
        state: State = ctx.obj
        cfg = state.config()
        src = cfg.find_source(source)
        if src is None:
            fail(t("scan.unknown_source", name=source, names=", ".join(s.name for s in cfg.sources)))
        root = path or src.path
        if not root.is_dir():
            fail(t("scan.path_missing", name=source, path=str(root)))
        try:
            days = parse_age_days(rehash_older) if rehash_older else None
        except ValueError:
            fail(t("scan.bad_age", value=rehash_older))
        options = ScanOptions(mode="full" if rehash else "quick", rehash_older_days=days, restart=restart,
                              exclude=cfg.exclude)

        columns = (TextColumn("{task.description}"), BarColumn(), MofNCompleteColumn(), TimeRemainingColumn())
        with Progress(*columns, console=console, transient=True) as bar:
            task = bar.add_task(t("scan.progress"), total=None)

            def on_start(info: ScanStart) -> None:
                if info.resumed and info.resumed_started:
                    bar.console.print("[yellow]↻[/yellow] " + t(
                        "scan.resuming", started=i18n.local_time(info.resumed_started), done=i18n.num(info.resumed)))
                elif info.previous_started and options.mode == "quick":
                    bar.console.print(t("scan.quick", date=i18n.local_time(info.previous_started)))
                bar.update(task, total=info.total)

            try:
                result = scan_source(src.name, src.kind, root, out or cfg.scan_dir, options,
                                     progress=lambda i, n, rel: bar.update(task, completed=i), on_start=on_start)
            except ScanInterrupted:
                console.print("[yellow]" + t("scan.interrupted") + "[/yellow]")
                raise typer.Exit(130) from None

        console.print("[green]✔[/green] " + t(
            "scan.done", files=i18n.num(result.files), errors=i18n.num(result.errors),
            hashed=i18n.num(result.hashed), reused=i18n.num(result.reused)))
        console.print(t("scan.file", path=str(result.path)))
        console.print(t("scan.next_step", name=result.path.name))
        console.print("[yellow]⚠[/yellow] " + t("scan.privacy"))
