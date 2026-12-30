"""Scan one source and write a .ahscan file. Reads only – never writes into the source."""

from __future__ import annotations

import os
import platform
import re
import shutil
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from astrohactar import __version__
from astrohactar.core.paths import fs_path, os_path
from astrohactar.core.timeutil import ns_to_iso, parse_utc, utc_iso, utcnow
from astrohactar.scanner import ahscan
from astrohactar.scanner.kinds import kind_for
from astrohactar.scanner.logs import log_parser_for, parse_log
from astrohactar.scanner.parsers.exif import exiftool_available
from astrohactar.scanner.reader import read_file
from astrohactar.scanner.walk import WalkEntry, walk_files

Progress = Callable[[int, int, str], None]


@dataclass(frozen=True)
class ScanOptions:
    mode: str = "quick"  # quick | full
    rehash_older_days: int | None = None
    restart: bool = False
    use_exiftool: bool | None = None  # None = use it if installed
    exclude: tuple[str, ...] = ()


@dataclass(frozen=True)
class ScanStart:
    total: int
    resumed: int
    resumed_started: str | None
    previous_started: str | None


@dataclass
class ScanResult:
    path: Path
    scan_id: str
    files: int = 0
    errors: int = 0
    hashed: int = 0
    reused: int = 0
    resumed: int = 0


class ScanInterrupted(Exception):
    def __init__(self, partial: Path):
        super().__init__(str(partial))
        self.partial = partial


@dataclass
class _Previous:
    size: int
    mtime_ns: int
    hashed_utc: str | None
    line: str
    errors: list[str] = field(default_factory=list)
    logs: list[str] = field(default_factory=list)


def safe_name(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", name)


def find_partial(out_dir: Path, name: str) -> Path | None:
    if not out_dir.is_dir():
        return None
    found = sorted(out_dir.glob(f"{safe_name(name)}_*.ahscan.partial"))
    return found[-1] if found else None


def load_previous(out_dir: Path, name: str) -> tuple[str, dict[str, _Previous]] | None:
    """The newest complete scan of this source in out_dir: (started_utc, records by path)."""
    if not out_dir.is_dir():
        return None
    for path in sorted(out_dir.glob(f"{safe_name(name)}_*.ahscan"), reverse=True):
        header, complete, files = None, False, {}
        try:
            for record, line in ahscan.read_raw(path):
                kind = record["type"]
                if kind == "header":
                    header = record
                elif kind == "file":
                    files[record["path"]] = _Previous(
                        record["size"], record["mtime_ns"], record.get("hashed_utc"), line
                    )
                elif kind == "error" and record["path"] in files:
                    files[record["path"]].errors.append(line)
                elif kind == "log" and record["path"] in files:
                    files[record["path"]].logs.append(line)
                elif kind == "footer":
                    complete = True
        except (ahscan.AhscanError, KeyError):
            continue
        if header and complete and header.get("source", {}).get("name") == name:
            return header["started_utc"], files
    return None


def _device() -> str:
    if os.environ.get("ASTROHACTAR_DEVICE"):
        return os.environ["ASTROHACTAR_DEVICE"]
    return "container" if Path("/.dockerenv").exists() else platform.system().lower()


def _message(err: Exception) -> str:
    return str(err) or type(err).__name__


def _volume(root: Path) -> tuple[int | None, int | None]:
    try:
        usage = shutil.disk_usage(fs_path(root))
        return usage.total, usage.free
    except OSError:
        return None, None


def _reusable(prev: _Previous | None, entry: WalkEntry, threshold: datetime | None) -> bool:
    if prev is None or prev.size != entry.size or prev.mtime_ns != entry.mtime_ns:
        return False
    if threshold is None:
        return True
    return prev.hashed_utc is not None and parse_utc(prev.hashed_utc) >= threshold


def _scan_entry(entry: WalkEntry, root: Path, writer: ahscan.Writer, result: ScanResult,
                prev: _Previous | None, threshold: datetime | None, use_exiftool: bool,
                now: Callable[[], datetime]) -> None:
    if entry.error:
        writer.write({"type": "error", "path": entry.rel, "stage": "stat", "message": entry.error})
        result.errors += 1
        return
    if _reusable(prev, entry, threshold):
        writer.write_raw(prev.line)
        result.files += 1
        result.reused += 1
        for line in prev.errors:
            writer.write_raw(line)
            result.errors += 1
        for line in prev.logs:
            writer.write_raw(line)
        return
    kind = kind_for(entry.rel)
    read = read_file(os_path(root, entry.rel), kind, use_exiftool)
    if read.sha256 is None:
        stage, message = read.error or ("read", "unreadable")
        writer.write({"type": "error", "path": entry.rel, "stage": stage, "message": message})
        result.errors += 1
        return
    writer.write({
        "type": "file", "path": entry.rel, "size": entry.size, "mtime": ns_to_iso(entry.mtime_ns),
        "mtime_ns": entry.mtime_ns, "sha256": read.sha256, "hashed_utc": utc_iso(now()),
        "data_hash": read.data_hash, "kind": kind, "meta": read.meta,
    })
    result.files += 1
    result.hashed += 1
    if read.error:
        writer.write({"type": "error", "path": entry.rel, "stage": read.error[0], "message": read.error[1]})
        result.errors += 1
    parser = log_parser_for(entry.rel) if kind == "other" else None
    if parser:
        try:
            records = parse_log(os_path(root, entry.rel), parser)
        except Exception as err:  # a damaged log must not stop the scan
            writer.write({"type": "error", "path": entry.rel, "stage": "log", "message": _message(err)})
            result.errors += 1
        else:
            if records is not None:
                writer.write({"type": "log", "path": entry.rel, "parser": parser, "records": records})


def scan_source(name: str, kind: str, root: Path, out_dir: Path, options: ScanOptions = ScanOptions(),
                progress: Progress | None = None, on_start: Callable[[ScanStart], None] | None = None,
                now: Callable[[], datetime] = utcnow) -> ScanResult:
    out_dir.mkdir(parents=True, exist_ok=True)
    partial = find_partial(out_dir, name)
    if partial and options.restart:
        partial.unlink()
        partial = None

    header: dict | None = None
    done: list[str] = []
    done_paths: set[str] = set()
    done_files = done_errors = 0
    if partial:
        for record, line in ahscan.read_raw(partial, tolerate_truncation=True):
            if record["type"] == "header":
                header = record
            elif header and record["type"] in ("file", "error", "log"):
                done.append(line)
                if record["type"] != "log":
                    done_paths.add(record["path"])
                done_files += record["type"] == "file"
                done_errors += record["type"] == "error"
        if header is None:
            partial.unlink()
            partial = None
            done, done_paths, done_files, done_errors = [], set(), 0, 0

    resumed_started = header["started_utc"] if header else None
    if header is None or partial is None:
        started = now()
        total_bytes, free_bytes = _volume(root)
        header = {
            "type": "header", "format": ahscan.FORMAT, "version": ahscan.VERSION, "scan_id": str(uuid.uuid4()),
            "scanner": f"astrohactar {__version__}", "source": {"name": name, "kind": kind},
            "device": _device(), "os": platform.platform(terse=True), "mode": options.mode,
            "started_utc": utc_iso(started), "volume_total": total_bytes, "volume_free": free_bytes,
        }
        stamp = started.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        partial = out_dir / f"{safe_name(name)}_{stamp}_{header['scan_id'][:8]}.ahscan.partial"

    previous = load_previous(out_dir, name) if options.mode == "quick" else None
    prev = previous[1] if previous else {}
    threshold = now() - timedelta(days=options.rehash_older_days) if options.rehash_older_days else None
    use_exiftool = exiftool_available() if options.use_exiftool is None else options.use_exiftool

    entries = list(walk_files(root, options.exclude))
    if on_start:
        on_start(ScanStart(len(entries), len(done_paths), resumed_started, previous[0] if previous else None))
    result = ScanResult(partial.with_suffix(""), header["scan_id"], files=done_files, errors=done_errors,
                        resumed=len(done_paths))

    writer = ahscan.Writer(partial)
    try:
        writer.write(header)
        for line in done:
            writer.write_raw(line)
        for i, entry in enumerate(entries, 1):
            if entry.rel not in done_paths:
                _scan_entry(entry, root, writer, result, prev.get(entry.rel), threshold, use_exiftool, now)
            if progress:
                progress(i, len(entries), entry.rel)
        writer.write({"type": "footer", "files": result.files, "errors": result.errors,
                      "finished_utc": utc_iso(now())})
    except KeyboardInterrupt:
        writer.close()
        raise ScanInterrupted(partial) from None
    except BaseException:
        writer.close()
        raise
    writer.close()
    os.replace(partial, result.path)
    return result
