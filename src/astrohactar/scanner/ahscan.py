"""The .ahscan file: gzip-compressed JSON Lines. See docs/ahscan-format.md."""

from __future__ import annotations

import gzip
import json
import zlib
from collections.abc import Iterator
from pathlib import Path

FORMAT = "ahscan"
VERSION = 1
FLUSH_EVERY = 200  # lines; a flushed gzip stream stays readable after a crash


class AhscanError(Exception):
    """Not a scan file, damaged, or unsupported version."""


def dumps(record: dict) -> str:
    return json.dumps(record, ensure_ascii=False, separators=(",", ":"))


class Writer:
    def __init__(self, path: Path):
        self.path = path
        self._f = gzip.open(path, "wt", encoding="utf-8", newline="\n")
        self._lines = 0

    def write(self, record: dict) -> None:
        self.write_raw(dumps(record))

    def write_raw(self, line: str) -> None:
        self._f.write(line.rstrip("\n") + "\n")
        self._lines += 1
        if self._lines % FLUSH_EVERY == 0:
            self._f.flush()

    def close(self) -> None:
        if not self._f.closed:
            self._f.close()

    def __enter__(self) -> Writer:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def read_raw(path: Path, tolerate_truncation: bool = False) -> Iterator[tuple[dict, str]]:
    """Yield (record, original line). With tolerate_truncation a damaged end just stops the iteration."""
    try:
        with gzip.open(path, "rt", encoding="utf-8", newline="\n") as f:
            for line in f:
                if not line.endswith("\n"):
                    if tolerate_truncation:
                        return
                    raise AhscanError("unexpected end of file")
                try:
                    record = json.loads(line)
                except json.JSONDecodeError as err:
                    if tolerate_truncation:
                        return
                    raise AhscanError(f"invalid line: {err}") from None
                if not isinstance(record, dict) or "type" not in record:
                    raise AhscanError("record without type")
                yield record, line.rstrip("\n")
    except (EOFError, gzip.BadGzipFile, zlib.error, UnicodeDecodeError) as err:
        if tolerate_truncation:
            return
        raise AhscanError(f"damaged file: {err}") from None


def read_records(path: Path, tolerate_truncation: bool = False) -> Iterator[dict]:
    for record, _ in read_raw(path, tolerate_truncation):
        yield record


def check_header(record: dict) -> None:
    if record.get("type") != "header" or record.get("format") != FORMAT:
        raise AhscanError("not an AstroHactar scan file")
    version = record.get("version")
    if not isinstance(version, int) or version > VERSION:
        raise AhscanError(f"unsupported format version {version}")
