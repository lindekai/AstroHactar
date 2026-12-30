"""astrohactar reindex – and the review list shown after an import."""

from __future__ import annotations

import typer

from astrohactar.cli.context import State, console
from astrohactar.core import i18n
from astrohactar.core.i18n import t
from astrohactar.derive.issues import CODES
from astrohactar.store.reindex import ReindexSummary, reindex


def print_review(summary: ReindexSummary) -> None:
    done = t("reindex.done", files=i18n.num(summary.files), frames=i18n.num(summary.frames))
    console.print("[green]✔[/green] " + done)
    lines: list[tuple[str, str]] = []
    if summary.reclaimable:
        text = t("review.reclaimable", size=i18n.size(summary.reclaimable), certain=i18n.size(summary.certain))
        lines.append((text, "astrohactar report storage"))
    for code in CODES:
        n = summary.issues.get(code)
        if n:
            lines.append((t(f"review.{code}", n=i18n.num(n)), f"astrohactar report conflicts --code {code}"))
    if summary.missing:
        lines.append((t("review.missing_frames", n=i18n.num(summary.missing), nights=i18n.num(summary.missing_nights)),
                      "astrohactar session list"))
    if lines:
        console.print(t("review.title"))
        for text, command in lines:
            console.print(f"  {text}  [dim]→ {command}[/dim]")


def register(app: typer.Typer) -> None:
    @app.command("reindex", help=t("reindex.help"))
    def reindex_cmd(ctx: typer.Context) -> None:
        state: State = ctx.obj
        print_review(reindex(state.db(), state.config()))
