from datetime import datetime, timedelta, timezone

from astrohactar.store.reindex import reindex

EXPECTED_ISSUES = {"filter_mismatch": 6, "missing_object": 2, "ambiguous_time": 1, "truncated_fits": 2,
                   "header_changed_copy": 1}


def classes(conn):
    sql = ("SELECT o.name AS source, f.rel_path, c.storage_group, c.category FROM file_class c "
           "JOIN files f ON f.id = c.file_id JOIN sources o ON o.id = f.source_id")
    return {(r["source"], r["rel_path"]): (r["storage_group"], r["category"]) for r in conn.execute(sql)}


def count(conn, sql, *args):
    return conn.execute(sql, args).fetchone()[0]


def test_issue_counts(demo_db):
    m, cfg, conn = demo_db
    s = reindex(conn, cfg)
    assert s.files == 50
    assert s.issues == EXPECTED_ISSUES
    assert 0 < s.certain < s.reclaimable


def test_storage_groups(demo_db):
    m, cfg, conn = demo_db
    reindex(conn, cfg)
    c = classes(conn)
    groups = {}
    for group, category in c.values():
        groups[(group, category)] = groups.get((group, category), 0) + 1
    assert groups == {
        ("archive", None): 23, ("reclaimable", "dup_same"): 9, ("reclaimable", "dup_cross"): 8,
        ("reclaimable", "dup_header"): 1, ("reclaimable", "intermediate"): 1, ("reclaimable", "superseded"): 2,
        ("not_archived", None): 4, ("workspace", None): 2,
    }
    assert c[("SYN-01", "N.I.N.A/M 97/2026-01-21/LIGHT/UV-IR/M97_0001.fit")] == ("archive", None)
    assert c[("SYN-01", "N.I.N.A/NewSetUp-TMP/M 97/2026-01-21/LIGHT/UV-IR/M97_0001.fit")] == ("reclaimable", "dup_same")
    assert c[("WD-ELEM-3", "Archiv/M 97 korrigiert/M97_0001.fit")] == ("reclaimable", "dup_header")
    assert c[("MBP-PixInsight", "M 97/M97_0004.fit")] == ("workspace", None)
    assert c[("SYN-01", "PostProduction/M97_final.tif")] == ("not_archived", None)


def test_header_and_path_values_stay_separate(demo_db):
    m, cfg, conn = demo_db
    reindex(conn, cfg)
    row = conn.execute(
        "SELECT fr.h_filter, p.p_filter, fr.h_object, p.p_object, fr.night, fr.obs_utc FROM files f "
        "JOIN frames fr ON fr.file_id = f.id JOIN path_info p ON p.file_id = f.id WHERE f.rel_path = ?",
        ("N.I.N.A/M 97/2026-01-21/LIGHT/UV-IR/M97_0001.fit",),
    ).fetchone()
    assert tuple(row)[:5] == ("L-eXtreme", "UV-IR", "M97", "M97", "2026-01-21")
    assert row["obs_utc"].startswith("2026-01-21T19:")
    canon = conn.execute(
        "SELECT fr.obs_utc, fr.obs_local, fr.night FROM files f JOIN frames fr ON fr.file_id = f.id "
        "WHERE f.name = 'IMG_0004.CR2'"
    ).fetchone()
    assert tuple(canon) == (None, "2019-10-27T02:30:00", "2019-10-26")


def test_reindex_is_repeatable_and_keeps_raw_data(demo_db):
    m, cfg, conn = demo_db
    reindex(conn, cfg)
    before = (classes(conn), count(conn, "SELECT COUNT(*) FROM files"), count(conn, "SELECT COUNT(*) FROM raw_metadata"))
    assert reindex(conn, cfg).issues == EXPECTED_ISSUES
    after = (classes(conn), count(conn, "SELECT COUNT(*) FROM files"), count(conn, "SELECT COUNT(*) FROM raw_metadata"))
    assert before == after


def test_stale_workspace(demo_db):
    m, cfg, conn = demo_db

    def later():
        return datetime.now(timezone.utc) + timedelta(days=200)

    assert reindex(conn, cfg, now=later).issues["stale_workspace"] == 1
    assert "stale_workspace" not in reindex(conn, cfg).issues


def test_cli_import_shows_review(cli, tmp_path):
    from astrohactar.demo.archive import make_demo_archive

    m = make_demo_archive(tmp_path / "d")
    for name in m.sources:
        assert cli("--config", m.config_path, "scan", name).exit_code == 0
    result = cli("--config", m.config_path, "import", *sorted((m.root / "scans").glob("*.ahscan")))
    assert result.exit_code == 0, result.output
    assert "To review" in result.output and "6 filter conflicts" in result.output
    assert "report conflicts --code filter_mismatch" in result.output
    result = cli("--lang", "de", "--config", m.config_path, "reindex")
    assert result.exit_code == 0 and "Zur Prüfung" in result.output
