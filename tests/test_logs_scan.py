import gzip
import json
import shutil
from datetime import datetime, timedelta

from astrohactar.core.config import DEFAULT_EXCLUDE, parse_config
from astrohactar.demo.logs import FAKE_LAT, FAKE_USER, DemoExposure, image_metadata_csv, nina_log_text, phd2_log_text
from astrohactar.scanner import ahscan
from astrohactar.scanner.run import ScanOptions, scan_source
from astrohactar.store.db import connect
from astrohactar.store.importer import import_scan
from astrohactar.store.logs import import_log_dirs, stored_logs

OPTS = ScanOptions(exclude=DEFAULT_EXCLUDE, use_exiftool=False)
START = datetime(2026, 1, 21, 20, 30)
NINA = "20260121-200000-3.1.2.9001.1-202601.log"
PHD2 = "PHD2_GuideLog_2026-01-21_202000.txt"


def exposures():
    return [DemoExposure(START + timedelta(seconds=200 * i), f"M97_{i + 1:04d}.fit", "M 97/2026-01-21/LIGHT/UV-IR")
            for i in range(3)]


def make_logs(folder):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / NINA).write_text(nina_log_text(exposures()), encoding="utf-8")
    (folder / PHD2).write_text(phd2_log_text(START, START + timedelta(minutes=12)), encoding="utf-8")


def make_source(tmp_path):
    src = tmp_path / "src"
    make_logs(src / "_Logs")
    night = src / "M 97" / "2026-01-21"
    night.mkdir(parents=True)
    (night / "ImageMetaData.csv").write_text(image_metadata_csv(exposures(), 1), encoding="utf-8")
    shutil.copytree(src / "_Logs", src / "Kopie")
    (src / "notes.log").write_text("not a N.I.N.A. log\n", encoding="utf-8")
    return src


def tree(root):
    return sorted((str(p.relative_to(root)), p.stat().st_size, p.stat().st_mtime_ns) for p in root.rglob("*"))


def log_records(path):
    return [r for r in ahscan.read_records(path) if r["type"] == "log"]


def test_scan_writes_log_records_and_reads_only(tmp_path):
    src = make_source(tmp_path)
    before = tree(src)
    result = scan_source("SRC", "local", src, tmp_path / "scans", OPTS)
    assert tree(src) == before
    logs = {r["path"]: r for r in log_records(result.path)}
    assert set(logs) == {f"_Logs/{NINA}", f"_Logs/{PHD2}", f"Kopie/{NINA}", f"Kopie/{PHD2}",
                         "M 97/2026-01-21/ImageMetaData.csv"}
    assert logs[f"_Logs/{NINA}"]["parser"] == "nina_log"
    assert [r["k"] for r in logs[f"_Logs/{PHD2}"]["records"]] == ["app", "event", "guide"]
    text = gzip.open(result.path, "rt", encoding="utf-8").read()
    assert FAKE_USER not in text and FAKE_LAT not in text


def test_quick_scan_reuses_log_records(tmp_path):
    src = make_source(tmp_path)
    first = scan_source("SRC", "local", src, tmp_path / "scans", OPTS)
    second = scan_source("SRC", "local", src, tmp_path / "scans", OPTS)
    assert second.hashed == 0
    assert log_records(second.path) == log_records(first.path)


def test_import_stores_each_log_once(tmp_path):
    src = make_source(tmp_path)
    cfg = parse_config({"general": {"database": str(tmp_path / "db.sqlite")},
                        "sources": [{"name": "SRC", "kind": "local", "path": str(src)}]})
    conn = connect(cfg.database)
    res = import_scan(conn, scan_source("SRC", "local", src, tmp_path / "scans", OPTS).path, cfg)
    assert res.status == "first" and res.logs == 3  # the copies in Kopie/ have the same hash
    assert sorted((p, n) for p, n, _ in stored_logs(conn)) == [
        ("nina_log", NINA), ("nina_meta", "ImageMetaData.csv"), ("phd2", PHD2)]


def test_import_log_dirs(tmp_path):
    make_logs(tmp_path / "logs")
    conn = connect(tmp_path / "db.sqlite")
    res = import_log_dirs(conn, [tmp_path / "logs", tmp_path / "missing"])
    assert (res.found, res.new, res.missing_dirs) == (2, 2, [str(tmp_path / "missing")])
    assert import_log_dirs(conn, [tmp_path / "logs"]).new == 0
    origins = {r["origin"] for r in conn.execute("SELECT origin FROM log_files")}
    assert origins == {"log_dir"}
    assert all(json.loads(r["records"]) for r in conn.execute("SELECT records FROM log_files"))


def test_cli_logs_import(cli, tmp_path):
    make_logs(tmp_path / "logs")
    config = tmp_path / "c.toml"
    config.write_text('[general]\ndatabase = "db.sqlite"\n\n[[sources]]\nname = "A"\nkind = "local"\npath = "a"\n\n'
                      '[sessions]\nlog_dirs = ["logs"]\n', encoding="utf-8")
    result = cli("--config", config, "logs", "import")
    assert result.exit_code == 0, result.output
    assert "2 log files read, 2 new" in result.output
    again = cli("--config", config, "logs", "import")
    assert "2 log files read, 0 new" in again.output
