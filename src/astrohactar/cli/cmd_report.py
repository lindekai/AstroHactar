"""astrohactar report storage | duplicates | conflicts | objects | calibration"""

from __future__ import annotations

import typer
from rich.markup import escape
from rich.table import Table

from astrohactar.cli.context import State, console, fail
from astrohactar.core import i18n
from astrohactar.core.i18n import t
from astrohactar.core.terms import Terms
from astrohactar.derive.classify import GROUPS
from astrohactar.derive.issues import CODES
from astrohactar.reports.calibration import CalibrationReport, calibration_report
from astrohactar.reports.common import to_json
from astrohactar.reports.conflicts import ConflictRow, ConflictsReport, conflicts_report
from astrohactar.reports.duplicates import DuplicatesReport, duplicates_report
from astrohactar.reports.objects import SORTS, ObjectRow, objects_report
from astrohactar.reports.storage import StorageReport, storage_report

RATING_STYLE = {"certain": "green", "review": "yellow", "stale": "red"}


def _table(*columns: str, right: tuple[int, ...] = ()) -> Table:
    table = Table(header_style="bold", show_edge=False, pad_edge=False)
    for i, column in enumerate(columns):
        table.add_column(column, justify="right" if i in right else "left")
    return table


def _choice(value: str | None, allowed: tuple[str, ...]) -> None:
    if value is not None and value not in allowed:
        fail(t("report.bad_choice", value=value, allowed=", ".join(allowed)))


def _size(value: int | None) -> str:
    return i18n.size(value) if value is not None else "–"


def _print_storage(r: StorageReport) -> None:
    a = r.archive
    if a.source is None:
        console.print("[yellow]⚠[/yellow] " + t("storage.no_archive"))
    elif a.last_scan is None:
        console.print("[yellow]⚠[/yellow] " + t("storage.archive_never", name=a.source))
    else:
        age = t("storage.age_today") if a.age_days == 0 else t("storage.age_days", days=a.age_days)
        date = i18n.local_time(a.last_scan)
        line = t("storage.archive_line", name=a.source, date=date, age=age, limit=a.max_age_days)
        state = (f"[green]● {t('storage.fresh')}[/green]" if a.fresh
                 else f"[red]● {t('storage.stale', name=a.source)}[/red]")
        console.print(f"[bold]{line}[/bold]  {state}")
    parts = []
    for group in GROUPS:
        label = t(f"storage.group_{group}")
        parts.append(f"[bold]{i18n.size(r.groups[group].bytes)}[/bold] {label}")
    console.print("  " + "   ".join(parts))
    reclaim = r.groups["reclaimable"].bytes
    pct = i18n.num(100 * reclaim / r.total if r.total else 0, 1)
    console.print(t("storage.potential", size=i18n.size(reclaim), total=i18n.size(r.total), pct=pct))

    cats = _table(t("storage.col_category"), t("storage.col_size"), t("storage.col_files"), t("storage.col_rating"),
                  right=(1, 2))
    for c in r.categories:
        if c.files:
            style = RATING_STYLE[c.rating]
            cats.add_row(t(f"storage.cat_{c.category}"), i18n.size(c.bytes), i18n.num(c.files),
                         f"[{style}]{t(f'storage.rating_{c.rating}')}[/{style}]")
    if cats.row_count:
        console.print(cats)

    drives = _table(t("storage.col_source"), t("storage.col_role"), t("storage.col_volume"), t("storage.col_free"),
                    t("storage.col_astro"), t("storage.col_reclaimable"), t("storage.col_not_archived"),
                    t("storage.col_free_after"), t("storage.col_last_scan"), right=(2, 3, 4, 5, 6, 7))
    for s in r.sources:
        last = i18n.local_time(s.last_scan) if s.last_scan else t("storage.never")
        drives.add_row(escape(s.name), t(f"sources.role_{s.role}"), _size(s.volume_total), _size(s.volume_free),
                       _size(s.astro), _size(s.reclaimable), _size(s.not_archived), _size(s.free_after), last)
    console.print(drives)

    if r.fits_into_archive is not None and a.source:
        free = next(s.volume_free for s in r.sources if s.name == a.source)
        key = "storage.fits_yes" if r.fits_into_archive else "storage.fits_no"
        console.print(t(key, size=i18n.size(r.outside_not_archived), name=a.source, free=_size(free)))
    for ws in r.stale_workspaces:
        console.print("[yellow]⚠[/yellow] " + t("storage.stale_workspace", name=escape(ws["name"]),
                                                  date=i18n.local_time(ws["since"])))
    console.print("[dim]" + t("storage.next_duplicates") + "[/dim]")
    console.print("[dim]" + t("storage.next_conflicts") + "[/dim]")


def _print_duplicates(r: DuplicatesReport, by_folder: bool) -> None:
    if not r.groups:
        console.print("[green]✔[/green] " + t("duplicates.none"))
        return
    key = "duplicates.title_folder" if by_folder else "duplicates.title"
    console.print("[bold]" + t(key, groups=i18n.num(r.groups), size=i18n.size(r.wasted)) + "[/bold]")
    if by_folder:
        table = _table(t("duplicates.col_a"), t("duplicates.col_b"), t("duplicates.col_files"),
                       t("duplicates.col_size"), "", right=(2, 3))
        for p in r.folders:
            relation = t(f"duplicates.rel_{p.relation}") + (" · " + t("duplicates.cross") if p.cross else "")
            table.add_row(escape(p.a), escape(p.b), i18n.num(p.files), i18n.size(p.bytes), escape(relation))
    else:
        table = _table(t("duplicates.col_size"), t("duplicates.col_copies"), t("duplicates.col_wasted"),
                       t("duplicates.col_paths"), right=(0, 1, 2))
        for g in r.items:
            table.add_row(i18n.size(g.size), i18n.num(len(g.files)), i18n.size(g.wasted), escape("\n".join(g.files)))
    console.print(table)
    if r.omitted:
        console.print(t("report.more", n=i18n.num(r.omitted)))
    if r.header_changed:
        console.print("[magenta]◆[/magenta] " + t("duplicates.header_changed", n=i18n.num(r.header_changed)))
    console.print("[dim]" + t("duplicates.footer") + "[/dim]")


def _conflict_cells(x: ConflictRow) -> tuple[str, ...]:
    folder = f"{x.source}:{x.folder}" if x.folder else x.source
    return (x.night or "–", escape(x.object or "–"), escape(x.header_value or "–"), escape(x.path_value or "–"),
            i18n.num(x.files), escape(folder))


def _print_conflicts(r: ConflictsReport, details: bool) -> None:
    if not r.rows:
        console.print("[green]✔[/green] " + t("conflicts.none"))
        return
    by_code: dict[str, list[ConflictRow]] = {}
    for row in r.rows:
        by_code.setdefault(row.code, []).append(row)
    for code, rows in by_code.items():
        files = sum(x.files for x in rows)
        nights = len({x.night for x in rows if x.night})
        label = t(f"conflicts.label_{code}")
        title = t("conflicts.title", label=label, files=i18n.num(files), nights=i18n.num(nights))
        console.print(f"[bold]{title}[/bold]")
        if code == "filter_mismatch":
            console.print(t("conflicts.folder_hint"))
        table = _table(t("conflicts.col_night"), t("conflicts.col_object"), t("conflicts.col_header"),
                       t("conflicts.col_path"), t("conflicts.col_files"), t("conflicts.col_folder"), right=(4,))
        for x in rows:
            table.add_row(*_conflict_cells(x))
            if details:
                for path in x.paths:
                    table.add_row("", "", "", "", "", "[dim]" + escape(path) + "[/dim]")
        console.print(table)
    if not details:
        console.print("[dim]" + t("conflicts.details_hint") + "[/dim]")


def _print_objects(rows: list[ObjectRow], terms: Terms) -> None:
    if not rows:
        console.print(t("objects.none"))
        return
    lang = i18n.get_language()
    table = _table(t("objects.col_object"), t("objects.col_nights"), t("objects.col_filters"), t("objects.col_lights"),
                   t("objects.col_exposure"), t("objects.col_period"), t("objects.col_camera"), right=(1, 3, 4))
    for r in rows:
        if r.object:
            name = terms.object_name(r.object, lang)
            label = escape(r.object) + (f"  [dim]{escape(name)}[/dim]" if name else "")
        else:
            label = "[yellow]" + t("objects.no_object") + "[/yellow]"
        filters = " · ".join(r.filters + (["–"] if r.unknown_filter else []))
        if not r.first_night:
            period = "–"
        elif r.first_night == r.last_night:
            period = r.first_night
        else:
            period = f"{r.first_night} – {r.last_night}"
        table.add_row(label, i18n.num(r.nights), escape(filters), i18n.num(r.lights), i18n.hours(r.exposure), period,
                      escape(" · ".join(r.cameras)))
    console.print(table)
    console.print("[dim]" + t("objects.note") + "[/dim]")


def _print_calibration(r: CalibrationReport) -> None:
    if not (r.masters or r.flats or r.lights_without_flats):
        console.print(t("calibration.none"))
        return
    console.print("[bold]" + t("calibration.title") + "[/bold]")
    if r.masters:
        console.print(t("calibration.masters"))
        for m in r.masters:
            if m.lights:
                text = t("calibration.master_match", n=i18n.num(m.lights), objects=escape(", ".join(m.objects)))
                console.print(f"  [green]●[/green] {escape(m.path)}  {text}")
            else:
                console.print(f"  [yellow]○[/yellow] {escape(m.path)}  " + t("calibration.master_none"))
    if r.flats:
        console.print(t("calibration.flats"))
        for f in r.flats:
            if f.lights:
                text = t("calibration.flat_match", n=i18n.num(f.flats), lights=i18n.num(f.lights),
                         filter=escape(f.filter or "–"))
                console.print(f"  [green]●[/green] {escape(f.folder)}  {text}")
            else:
                text = t("calibration.flat_none", n=i18n.num(f.flats))
                console.print(f"  [yellow]○[/yellow] {escape(f.folder)}  {text}")
    if r.lights_without_flats:
        console.print(t("calibration.without_flats"))
        for x in r.lights_without_flats:
            console.print("  [yellow]○[/yellow] " + t(
                "calibration.lights_line", object=escape(x.object or "?"), night=x.night,
                filter=escape(x.filter or "–"), n=i18n.num(x.lights)))
    console.print("[dim]" + t("calibration.hint") + "[/dim]")


def register(app: typer.Typer) -> None:
    report_app = typer.Typer(help=t("report.help"), no_args_is_help=True)
    app.add_typer(report_app, name="report")

    def json_option() -> bool:
        return typer.Option(False, "--json", help=t("report.json_help"))

    @report_app.command("storage", help=t("report.storage_help"))
    def storage(ctx: typer.Context, as_json: bool = json_option()) -> None:
        state: State = ctx.obj
        report = storage_report(state.db(), state.config())
        typer.echo(to_json(report)) if as_json else _print_storage(report)

    @report_app.command("duplicates", help=t("report.duplicates_help"))
    def duplicates(
        ctx: typer.Context,
        by: str = typer.Option("file", "--by", help=t("report.by_help")),
        limit: int = typer.Option(30, "--limit", help=t("report.limit_help")),
        as_json: bool = json_option(),
    ) -> None:
        _choice(by, ("file", "folder"))
        state: State = ctx.obj
        report = duplicates_report(state.db(), state.config(), by_folder=by == "folder", limit=limit)
        typer.echo(to_json(report)) if as_json else _print_duplicates(report, by == "folder")

    @report_app.command("conflicts", help=t("report.conflicts_help"))
    def conflicts(
        ctx: typer.Context,
        code: str | None = typer.Option(None, "--code", help=t("report.code_help")),
        field: str | None = typer.Option(None, "--field", help=t("report.field_help")),
        details: bool = typer.Option(False, "--details", help=t("report.details_help")),
        as_json: bool = json_option(),
    ) -> None:
        if code is not None and code not in CODES:
            fail(t("conflicts.unknown_code", code=code, codes=", ".join(CODES)))
        state: State = ctx.obj
        report = conflicts_report(state.db(), code=code, field=field)
        typer.echo(to_json(report)) if as_json else _print_conflicts(report, details)

    @report_app.command("objects", help=t("report.objects_help"))
    def objects(
        ctx: typer.Context,
        sort: str = typer.Option("exposure", "--sort", help=t("report.sort_help")),
        as_json: bool = json_option(),
    ) -> None:
        _choice(sort, SORTS)
        state: State = ctx.obj
        rows = objects_report(state.db(), sort=sort)
        typer.echo(to_json(rows)) if as_json else _print_objects(rows, Terms.load(state.config()))

    @report_app.command("calibration", help=t("report.calibration_help"))
    def calibration(ctx: typer.Context, as_json: bool = json_option()) -> None:
        state: State = ctx.obj
        report = calibration_report(state.db())
        typer.echo(to_json(report)) if as_json else _print_calibration(report)
