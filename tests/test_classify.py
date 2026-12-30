from astrohactar.core.config import DEFAULT_PREFER_NOT
from astrohactar.derive.classify import FileClass, FileRec, classify, keep_order

IDS = {"A": 1, "B": 2, "W": 3}


def rec(id, path, sha, source="A", role="archive", in_archive=True, data=None, stage="raw", seen="2026-01-01T00:00:00Z"):
    return FileRec(id, IDS[source], source, role, path, sha, data, 100, in_archive, seen, stage)


def out(source="B", **kw):
    return {"source": source, "role": "other", "in_archive": False, **kw}


def test_archive_copy_is_kept_and_tmp_folder_loses():
    files = [rec(1, "N.I.N.A/NewSetUp-TMP/M 97/a.fit", "x"), rec(2, "N.I.N.A/M 97/a.fit", "x")]
    c = classify(files, DEFAULT_PREFER_NOT)
    assert c[2] == FileClass("archive") and c[1] == FileClass("reclaimable", "dup_same", 2)


def test_shorter_path_then_older_first_seen():
    files = [rec(1, "N/longer/a.fit", "x"), rec(2, "N/a.fit", "x")]
    assert classify(files, ())[2].group == "archive"
    files = [rec(1, "N/b/a.fit", "x", seen="2026-02-01T00:00:00Z"), rec(2, "N/c/a.fit", "x")]
    assert classify(files, ())[2].group == "archive"


def test_copies_outside_the_archive():
    files = [rec(1, "N/a.fit", "x", data="d"), rec(2, "Backup/a.fit", "x", **out()),
             rec(3, "Fixed/a.fit", "y", data="d", **out())]
    c = classify(files, DEFAULT_PREFER_NOT)
    assert c[2] == FileClass("reclaimable", "dup_cross", 1)
    assert c[3] == FileClass("reclaimable", "dup_header", 1)


def test_copies_without_archive_copy_stay_not_archived():
    c = classify([rec(1, "a.fit", "z", **out()), rec(2, "b.fit", "z", **out())], ())
    assert {c[1].group, c[2].group} == {"not_archived"}


def test_workspace_is_never_reclaimable():
    c = classify([rec(1, "N/a.fit", "x"), rec(2, "W/a.fit", "x", source="W", role="workspace", in_archive=False)], ())
    assert c[2] == FileClass("workspace")


def test_intermediate_superseded_and_outside_roots():
    files = [rec(1, "N/registered/a.fit", "a", stage="intermediate"), rec(2, "N/DARK/d.fit", "b"),
             rec(3, "PostProduction/x.tif", "c", in_archive=False, stage="processed")]
    c = classify(files, (), superseded={2})
    assert c[1] == FileClass("reclaimable", "intermediate")
    assert c[2] == FileClass("reclaimable", "superseded")
    assert c[3] == FileClass("not_archived")


def test_keep_order_patterns_ignore_case():
    assert keep_order(rec(1, "N/Tmp/a.fit", "x"), ("*tmp*",))[0] is True
    assert keep_order(rec(1, "N/M 97/a.fit", "x"), ("*tmp*",))[0] is False
