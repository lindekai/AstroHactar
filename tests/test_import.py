import os
from datetime import datetime, timedelta, timezone

import pytest

from astrohactar.core.config import load_config
from astrohactar.demo.archive import make_demo_archive
from astrohactar.scanner import ahscan
from astrohactar.scanner.run import ScanOptions, scan_source
from astrohactar.store.db import connect
from astrohactar.store.importer import import_scan


@pytest.fixture
def env(tmp_path):
    m = make_demo_archive(tmp_path / "d")
    cfg = load_config(m.config_path)
    return m, cfg, connect(cfg.database)


def scan_file(cfg, name="SYN-01", now=None):
    src = cfg.find_source(name)
    kw = {"now": now} if now else {}
    options = ScanOptions(exclude=cfg.exclude, use_exiftool=False)
    return scan_source(name, src.kind, src.path, cfg.scan_dir, options, **kw).path


def count(conn, sql, *args):
    return conn.execute(sql, args).fetchone()[0]


def test_first_import_and_idempotence(env):
    m, cfg, conn = env
    path = scan_file(cfg)
    res = import_scan(conn, path, cfg)
    assert (res.status, res.files, res.new, res.errors) == ("first", m.files["SYN-01"], m.files["SYN-01"], 1)
    assert count(conn, "SELECT COUNT(*) FROM files") == res.files
    assert count(conn, "SELECT complete FROM scans") == 1
    assert count(conn, "SELECT COUNT(*) FROM raw_metadata") > 20
    assert count(conn, "SELECT COUNT(*) FROM scan_errors WHERE stage='header'") == 1
    assert import_scan(conn, path, cfg).status == "already"
    assert count(conn, "SELECT COUNT(*) FROM scans") == 1


def test_in_archive_flags_and_roles(env):
    m, cfg, conn = env
    import_scan(conn, scan_file(cfg), cfg)
    import_scan(conn, scan_file(cfg, "WD-ELEM-3"), cfg)

    def flag(path):
        return count(conn, "SELECT in_archive FROM files WHERE rel_path=?", path)

    assert flag("CanonAstroFotos_vor_2025/2019/M42/IMG_0001.CR2") == 1
    assert flag("N.I.N.A/NewSetUp-TMP/M 97/2026-01-21/LIGHT/UV-IR/M97_0001.fit") == 1
    assert flag("PostProduction/M97_final.tif") == 0
    assert flag("Archiv/M51/2025-03-05/LIGHT/UV-IR/M51_0001.fit") == 0
    roles = {r["name"]: r["role"] for r in conn.execute("SELECT name, role FROM sources")}
    assert roles == {"SYN-01": "archive", "WD-ELEM-3": "other"}


def test_incomplete_scan_is_skipped(env, tmp_path):
    m, cfg, conn = env
    records = list(ahscan.read_records(scan_file(cfg)))[:-1]
    cut = tmp_path / "cut.ahscan"
    with ahscan.Writer(cut) as w:
        for r in records:
            w.write(r)
    assert import_scan(conn, cut, cfg).status == "incomplete"
    assert count(conn, "SELECT COUNT(*) FROM scans") == 0
    assert count(conn, "SELECT COUNT(*) FROM files") == 0


def test_invalid_file(env, tmp_path):
    m, cfg, conn = env
    bad = tmp_path / "bad.ahscan"
    bad.write_bytes(b"not gzip")
    res = import_scan(conn, bad, cfg)
    assert res.status == "invalid" and res.message


def test_gone_changed_and_older(env, tmp_path):
    m, cfg, conn = env
    first = scan_file(cfg)
    import_scan(conn, first, cfg)
    syn = m.sources["SYN-01"]
    (syn / "PostProduction" / "M97_final.tif").unlink()
    target = syn / "N.I.N.A" / "2026-03-18" / "LIGHT" / "Light_0001.fit"
    target.write_bytes(target.read_bytes()[:-1] + b"\1")
    st = target.stat()
    os.utime(target, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))

    def later():
        return datetime.now(timezone.utc) + timedelta(hours=1)

    second = scan_file(cfg, now=later)
    res = import_scan(conn, second, cfg)
    assert (res.status, res.gone, res.changed, res.new) == ("imported", 1, 1, 0)
    assert count(conn, "SELECT present FROM files WHERE rel_path='PostProduction/M97_final.tif'") == 0
    other = connect(tmp_path / "other.sqlite")
    assert import_scan(other, second, cfg).status == "first"
    assert import_scan(other, first, cfg).status == "older"
