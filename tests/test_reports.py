import json
from datetime import datetime, timedelta, timezone

import pytest

from astrohactar.reports.common import to_json
from astrohactar.reports.conflicts import conflicts_report
from astrohactar.reports.duplicates import duplicates_report, folder_pair
from astrohactar.reports.storage import storage_report
from astrohactar.store.reindex import reindex


@pytest.fixture
def db(demo_db):
    m, cfg, conn = demo_db
    reindex(conn, cfg)
    return m, cfg, conn


def test_storage_groups_categories_and_drives(db):
    m, cfg, conn = db
    r = storage_report(conn, cfg)
    assert {g: a.files for g, a in r.groups.items()} == {"archive": 23, "reclaimable": 21, "not_archived": 4,
                                                         "workspace": 2}
    assert {c.category: (c.files, c.rating) for c in r.categories} == {
        "dup_same": (9, "certain"), "dup_cross": (8, "certain"), "dup_header": (1, "review"),
        "intermediate": (1, "review"), "superseded": (2, "review"),
    }
    assert r.archive.source == "SYN-01" and r.archive.fresh and r.archive.age_days == 0
    assert r.total == sum(a.bytes for a in r.groups.values())
    syn = next(s for s in r.sources if s.name == "SYN-01")
    assert syn.role == "archive" and syn.free_after == syn.volume_free + syn.reclaimable
    assert r.fits_into_archive is True
    assert json.loads(to_json(r))["groups"]["workspace"]["files"] == 2


def test_storage_with_outdated_archive_scan(db):
    m, cfg, conn = db
    r = storage_report(conn, cfg, now=datetime.now(timezone.utc) + timedelta(days=45))
    assert not r.archive.fresh and r.archive.age_days == 45
    assert {c.category: c.rating for c in r.categories}["dup_same"] == "stale"


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ("N.I.N.A/M 97/2026-01-21/LIGHT/x.fit", "N.I.N.A/NewSetUp-TMP/M 97/2026-01-21/LIGHT/x.fit",
         ("N.I.N.A/M 97", "N.I.N.A/NewSetUp-TMP/M 97")),
        ("Canon/2019/M42/IMG.CR2", "Backup/Orion/IMG.CR2", ("Canon/2019/M42", "Backup/Orion")),
        ("a.fit", "a.fit", ("", "")),
    ],
)
def test_folder_pair(a, b, expected):
    assert folder_pair(a, b) == expected


def test_duplicates_by_file_and_folder(db):
    m, cfg, conn = db
    r = duplicates_report(conn, cfg)
    assert r.groups == 17 and r.header_changed == 1 and r.wasted > 0
    assert all(g.files[0].startswith("SYN-01:N.I.N.A/") or g.files[0].startswith("SYN-01:Canon") for g in r.items)
    f = duplicates_report(conn, cfg, by_folder=True)
    first = f.folders[0]
    assert (first.a, first.b, first.files, first.relation, first.cross) == (
        "SYN-01:N.I.N.A/M 97", "SYN-01:N.I.N.A/NewSetUp-TMP/M 97", 9, "b_in_a", False)
    pairs = {(p.a, p.b): (p.relation, p.cross) for p in f.folders}
    assert pairs[("SYN-01:N.I.N.A/M 51/2025-03-05", "WD-ELEM-3:Archiv/M51/2025-03-05")] == ("identical", True)
    assert len(f.folders) == 4


def test_conflicts(db):
    m, cfg, conn = db
    r = conflicts_report(conn, code="filter_mismatch")
    assert (r.files, r.nights, len(r.rows)) == (6, 1, 2)
    row = r.rows[0]
    assert (row.night, row.object, row.header_value, row.path_value) == ("2026-01-21", "M97", "L-eXtreme", "UV-IR")
    assert len(row.paths) == 3
    assert {x.code for x in conflicts_report(conn).rows} == {"filter_mismatch", "missing_object", "ambiguous_time",
                                                            "truncated_fits", "header_changed_copy"}
    assert conflicts_report(conn, field="time").files == 1
