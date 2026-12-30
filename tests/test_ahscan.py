import json
from importlib import resources

import jsonschema
import pytest

from astrohactar.scanner.ahscan import AhscanError, Writer, check_header, read_records

HEADER = {
    "type": "header", "format": "ahscan", "version": 1, "scan_id": "0b8f4a52-5f0e-4f57-9d9c-6d3f7c0e2a11",
    "scanner": "astrohactar test", "source": {"name": "SYN-01", "kind": "nas"}, "device": "test", "os": "test",
    "mode": "quick", "started_utc": "2026-12-29T19:02:11Z", "volume_total": 100, "volume_free": 50,
}
FILE = {
    "type": "file", "path": "N.I.N.A/M 97/ü.fit", "size": 5760, "mtime": "2026-01-21T22:41:07Z",
    "mtime_ns": 1769035267000000000, "sha256": "a" * 64, "hashed_utc": "2026-12-29T19:02:12Z",
    "data_hash": "sha256:" + "b" * 64, "kind": "fits", "meta": {"format": "fits", "hdus": [[["SIMPLE", True, ""]]]},
}
ERROR = {"type": "error", "path": "N.I.N.A/M 51/x.fit", "stage": "header", "message": "truncated"}
FOOTER = {"type": "footer", "files": 1, "errors": 1, "finished_utc": "2026-12-29T19:05:00Z"}


def write(path, records):
    with Writer(path) as w:
        for r in records:
            w.write(r)
    return path


def test_round_trip(tmp_path):
    path = write(tmp_path / "s.ahscan", [HEADER, FILE, ERROR, FOOTER])
    assert list(read_records(path)) == [HEADER, FILE, ERROR, FOOTER]


def test_truncated_file_strict_raises_and_tolerant_returns_prefix(tmp_path):
    files = [dict(FILE, path=f"f{i}.fit") for i in range(600)]
    path = write(tmp_path / "s.ahscan", [HEADER, *files, FOOTER])
    data = path.read_bytes()
    cut = tmp_path / "cut.ahscan"
    cut.write_bytes(data[: len(data) * 2 // 3])
    with pytest.raises(AhscanError):
        list(read_records(cut))
    records = list(read_records(cut, tolerate_truncation=True))
    assert records[0] == HEADER
    assert 1 < len(records) < 602
    assert all(r["type"] == "file" for r in records[1:])


def test_schema_accepts_all_record_types():
    text = resources.files("astrohactar.schema").joinpath("ahscan-1.schema.json").read_text(encoding="utf-8")
    validator = jsonschema.Draft202012Validator(json.loads(text))
    for record in (HEADER, FILE, ERROR, FOOTER):
        validator.validate(record)
    with pytest.raises(jsonschema.ValidationError):
        validator.validate({"type": "file", "path": ""})


def test_check_header():
    check_header(HEADER)
    with pytest.raises(AhscanError):
        check_header({"type": "header", "format": "other"})
    with pytest.raises(AhscanError):
        check_header(dict(HEADER, version=2))
