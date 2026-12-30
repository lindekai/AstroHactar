"""astrohactar sources list"""

from __future__ import annotations

import typer
from rich.table import Table

from astrohactar.cli.context import State, console
from astrohactar.core import i18n
from astrohactar.core.i18n import t

LAST_SCANS = """
SELECT o.name,
       (SELECT MAX(s.started_utc) FROM scans s WHERE s.source_id = o.id AND s.complete = 1) AS started,
       (SELECT COUNT(*) FROM files f WHERE f.source_id = o.id AND f.present = 1) AS files
FROM sources o
"""


def register(app: typer.Typer) -> None:
    sources_app = typer.Typer(help=t("sources.help"), no_args_is_help=True)
    app.add_typer(sources_app, name="sources")

    @sources_app.command("list", help=t("sources.list_help"))
    def list_cmd(ctx: typer.Context) -> None:
        state: State = ctx.obj
        cfg, conn = state.config(), state.db()
        last = {row["name"]: row for row in conn.execute(LAST_SCANS)}
        table = Table(title=t("sources.title"))
        for col in ("col_name", "col_kind", "col_role", "col_path", "col_last_scan", "col_files"):
            table.add_column(t(f"sources.{col}"), justify="right" if col == "col_files" else "left")
        for src in cfg.sources:
            row = last.get(src.name)
            started = i18n.local_time(row["started"]) if row and row["started"] else t("sources.never")
            table.add_row(src.name, t(f"sources.kind_{src.kind}"), t(f"sources.role_{src.role}"), str(src.path),
                          started, i18n.num(row["files"] if row else 0))
        console.print(table)
