"""astrohactar session list | show | accept-missing | note | export"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import typer
from rich.markup import escape
from rich.table import Table

from astrohactar.cli.context import State, console, fail
from astrohactar.core import i18n
from astrohactar.core.i18n import t
from astrohactar.core.timeutil import utc_iso, utcnow
from astrohactar.reports.common import to_json
from astrohactar.reports.session_export import to_html, to_markdown
from astrohactar.reports.sessions import FrameRow, NightDetail, NightRow, night_detail, night_rows
from astrohactar.store.reindex import reindex

STATUS_STYLE = {"ok": "green", "renamed": "green", "outside": "yellow", "rejected": "dim", "accepted": "dim",
                "probably_rejected": "dim", "missing": "red"}
NOT_FOUND = ("missing", "probably_rejected")


def _time(local: str) -> str:
    return local[11:16]


def _completeness(n: NightRow) -> str:
    if not n.expected:
        return "–"
    style = "red" if n.missing else "yellow" if n.outside else "green"
    text = f"[{style}]{n.found_lights}/{n.expected_lights}[/{style}]"
    extra = []
    if n.outside:
        extra.append(t("session.n_outside", n=i18n.num(n.outside)))
    if n.probably_rejected + n.rejected + n.accepted:
        extra.append(t("session.n_rejected", n=i18n.num(n.probably_rejected + n.rejected + n.accepted)))
    if n.missing:
        extra.append(f"[red]{t('session.n_missing', n=i18n.num(n.missing))}[/red]")
    return text + (" · " + " · ".join(extra) if extra else "")


def _print_list(rows: list[NightRow]) -> None:
    if not rows:
        console.print(t("session.none"))
        return
    table = Table(header_style="bold", show_edge=False, pad_edge=False)
    for i, col in enumerate(("col_night", "col_kind", "col_sessions", "col_targets", "col_lights", "col_exposure",
                             "col_flats", "col_af", "col_guiding", "col_complete")):
        table.add_column(t(f"session.{col}"), justify="right" if i in (2, 4, 5, 6, 7, 8) else "left")
    for n in rows:
        table.add_row(
            i18n.day(n.night), t(f"session.kind_{n.kind}"), i18n.num(n.sessions),
            escape(", ".join(n.targets[:3]) + (" …" if len(n.targets) > 3 else "")) or "–",
            i18n.num(n.lights), i18n.hours(n.exposure_s) if n.exposure_s else "–", i18n.num(n.flats),
            i18n.num(n.autofocus) if n.autofocus else "–",
            f'{i18n.num(n.guide_rms, 2)}″' if n.guide_rms is not None else "–", _completeness(n))
    console.print(table)
    console.print("[dim]" + t("session.list_hint") + "[/dim]")


def _frame_line(f: FrameRow) -> str:
    values = []
    if f.hfr is not None:
        values.append(f"HFR {i18n.num(f.hfr, 2)}")
    if f.stars is not None:
        values.append(t("session.stars", n=i18n.num(f.stars)))
    if f.rms is not None:
        values.append(f"{i18n.num(f.rms, 2)}″")
    status = t(f"session.status_{f.status}")
    if f.status == "probably_rejected" and f.weak:
        status += " (" + ", ".join(t(f"session.weak_{w}") for w in f.weak) + ")"
    style = STATUS_STYLE[f.status]
    where = f"  [dim]{escape(f.path)}[/dim]" if f.path and f.status not in ("ok",) else ""
    return (f"  #{f.seq:<4} {_time(f.t)}  {escape(f.name)}  [dim]{' · '.join(values)}[/dim]  "
            f"[{style}]● {status}[/{style}]{where}")


def _print_detail(d: NightDetail, show_all: bool) -> None:
    n = d.night
    head = t("session.night_title", night=i18n.day(n.night), kind=t(f"session.kind_{n.kind}"),
             sessions=i18n.num(n.sessions), lights=i18n.num(n.lights), exposure=i18n.hours(n.exposure_s),
             logs=i18n.num(n.logs))
    console.print(f"[bold]{head}[/bold]")
    if d.sessions:
        table = Table(header_style="bold", show_edge=False, pad_edge=False)
        for i, col in enumerate(("col_number", "col_time", "col_origin", "col_lights", "col_exposure", "col_flats",
                                 "col_targets")):
            table.add_column(t(f"session.{col}"), justify="right" if i in (0, 3, 4, 5) else "left")
        for s in d.sessions:
            targets = ", ".join(f"{x.object or '?'} {x.filter or '–'} ({x.lights})" for x in s.targets)
            if s.extra:
                targets += " · " + t("session.extra", n=i18n.num(s.extra))
            if s.late_flats:
                targets += " · " + t("session.late_flats")
            table.add_row(str(s.number), f"{_time(s.start)}–{_time(s.end)}", t(f"session.origin_{s.origin}"),
                          i18n.num(s.lights), i18n.hours(s.exposure_s), i18n.num(s.flats), escape(targets) or "–")
        console.print(table)
    if n.expected:
        lights = [f for f in d.frames if f.image_type == "light"]
        flats = [f for f in d.frames if f.image_type == "flat"]
        counts = Counter(f.status for f in lights)
        parts = [t("session.complete_line", found=i18n.num(counts["ok"] + counts["renamed"]),
                   total=i18n.num(len(lights)))]
        for status in ("outside", "rejected", "accepted", "probably_rejected", "missing"):
            if counts[status]:
                parts.append(f"{i18n.num(counts[status])} {t(f'session.status_{status}')}")
        if flats:
            found = sum(f.status in ("ok", "renamed") for f in flats)
            parts.append(t("session.flats_line", found=i18n.num(found), total=i18n.num(len(flats))))
        console.print(t("session.completeness") + ": " + " · ".join(parts))
        shown = d.frames if show_all else [f for f in d.frames if f.status not in ("ok", "renamed")]
        for f in shown:
            console.print(_frame_line(f))
        if any(f.status in NOT_FOUND for f in d.frames):
            console.print("  [dim]→ " + t("session.accept_hint", night=n.night) + "[/dim]")
    if d.autofocus:
        ok = sum(1 for a in d.autofocus if a.ok)
        console.print(t("session.autofocus_line", n=i18n.num(len(d.autofocus)), ok=i18n.num(ok)))
    flips = [e for e in d.events if e.code == "flip_start"]
    dithers = sum(1 for e in d.events if e.code == "dither" and e.source == "nina")
    facts = []
    if flips:
        facts.append(t("session.flips", times=", ".join(_time(e.t) for e in flips)))
    if dithers:
        facts.append(t("session.dithers", n=i18n.num(dithers)))
    if n.guide_rms is not None:
        facts.append(t("session.guiding", rms=i18n.num(n.guide_rms, 2)))
    if facts:
        console.print(" · ".join(facts))
    errors = Counter(e.params.get("kind", "other") for e in d.events if e.code == "error")
    if errors:
        console.print("[yellow]" + t("session.errors") + "[/yellow]: " + ", ".join(
            f"{t(f'session.error_{k}')} {i18n.num(v)}" for k, v in errors.most_common()))
    if d.note:
        console.print(t("session.note") + ": " + escape(d.note))


def _detail(state: State, night: str) -> NightDetail:
    detail = night_detail(state.db(), night)
    if detail is None:
        fail(t("session.unknown_night", night=night))
    return detail


def register(app: typer.Typer) -> None:
    session_app = typer.Typer(help=t("session.help"), no_args_is_help=True)
    app.add_typer(session_app, name="session")

    @session_app.command("list", help=t("session.list_help"))
    def list_cmd(ctx: typer.Context, as_json: bool = typer.Option(False, "--json", help=t("report.json_help"))) -> None:
        state: State = ctx.obj
        rows = night_rows(state.db())
        typer.echo(to_json(rows)) if as_json else _print_list(rows)

    @session_app.command("show", help=t("session.show_help"))
    def show(ctx: typer.Context, night: str = typer.Argument(..., help=t("session.night_help")),
             show_all: bool = typer.Option(False, "--all", help=t("session.all_help")),
             as_json: bool = typer.Option(False, "--json", help=t("report.json_help"))) -> None:
        detail = _detail(ctx.obj, night)
        typer.echo(to_json(detail)) if as_json else _print_detail(detail, show_all)

    @session_app.command("accept-missing", help=t("session.accept_help"))
    def accept(ctx: typer.Context, night: str = typer.Argument(..., help=t("session.night_help")),
               frames: list[int] = typer.Option(None, "--frame", help=t("session.frame_help")),
               undo: bool = typer.Option(False, "--undo", help=t("session.undo_help"))) -> None:
        state: State = ctx.obj
        detail = _detail(state, night)
        conn = state.db()
        lights = {f.seq: f for f in detail.frames if f.image_type == "light"}
        names: list[str] = []
        for number in frames or []:
            frame = lights.get(number)
            if frame is None or (frame.status not in NOT_FOUND and not (undo and frame.status == "accepted")):
                fail(t("session.not_missing", frame=number))
            names.append(frame.name)
        with conn:
            if undo:
                if names:
                    conn.executemany("DELETE FROM accepted_missing WHERE night = ? AND name = ?",
                                     [(night, x) for x in names])
                else:
                    conn.execute("DELETE FROM accepted_missing WHERE night = ?", (night,))
            else:
                conn.executemany("INSERT OR REPLACE INTO accepted_missing VALUES (?, ?, ?)",
                                 [(night, x, utc_iso(utcnow())) for x in names or [""]])
        reindex(conn, state.config())
        key = "session.undone" if undo else "session.accepted"
        shown = ", ".join(names) if names else t("session.all_missing")
        console.print("[green]✔[/green] " + t(key, night=i18n.day(night), frames=escape(shown)))

    @session_app.command("note", help=t("session.note_help"))
    def note(ctx: typer.Context, night: str = typer.Argument(..., help=t("session.night_help")),
             text: str = typer.Argument(..., help=t("session.text_help"))) -> None:
        state: State = ctx.obj
        _detail(state, night)
        conn = state.db()
        with conn:
            if text.strip():
                conn.execute("INSERT OR REPLACE INTO session_notes VALUES (?, ?, ?)",
                             (night, text.strip(), utc_iso(utcnow())))
            else:
                conn.execute("DELETE FROM session_notes WHERE night = ?", (night,))
        console.print("[green]✔[/green] " + t("session.note_saved", night=i18n.day(night)))

    @session_app.command("export", help=t("session.export_help"))
    def export(ctx: typer.Context, night: str = typer.Argument(..., help=t("session.night_help")),
               fmt: str = typer.Option("html", "--format", help=t("session.format_help")),
               out: Path | None = typer.Option(None, "--out", help=t("session.out_help")),
               force: bool = typer.Option(False, "--force", help=t("session.force_help"))) -> None:
        if fmt not in ("html", "md"):
            fail(t("report.bad_choice", value=fmt, allowed="html, md"))
        detail = _detail(ctx.obj, night)
        target = out or Path(f"session-{night}.{fmt}")
        if target.exists() and not force:
            fail(t("session.export_exists", path=str(target)))
        target.write_text(to_html(detail) if fmt == "html" else to_markdown(detail), encoding="utf-8")
        console.print("[green]✔[/green] " + t("session.exported", path=escape(str(target))))
