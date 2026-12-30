import json

from astrohactar.store.reindex import reindex


def rows(conn, sql, *args):
    return [dict(r) for r in conn.execute(sql, args)]


def test_demo_nights(demo_db):
    m, cfg, conn = demo_db
    s = reindex(conn, cfg)
    assert (s.nights, s.sessions, s.missing, s.missing_nights) == (5, 5, 1, 1)
    nights = {r["night"]: r for r in rows(conn, "SELECT * FROM nights")}
    assert {k: (v["kind"], v["sessions"], v["lights"]) for k, v in nights.items()} == {
        "2025-03-05": ("session", 1, 4), "2025-04-26": ("session", 1, 3), "2026-01-21": ("session", 1, 8),
        "2026-03-10": ("session", 1, 2), "2026-03-18": ("session", 1, 2)}
    n = nights["2026-01-21"]
    assert (n["flats"], n["logs"], n["expected"], n["ok"], n["probably_rejected"], n["missing"], n["outside"]) == (
        2, 2, 10, 8, 1, 1, 0)
    assert n["guide_frames"] > 0 and n["guide_rms_ra"] is not None


def test_demo_session_details(demo_db):
    m, cfg, conn = demo_db
    reindex(conn, cfg)
    (session,) = rows(conn, "SELECT * FROM sessions WHERE night = '2026-01-21'")
    assert (session["origin"], session["start_local"], session["camera"]) == (
        "nina_log", "2026-01-21T20:13:05", "ZWO ASI2600MC Pro")
    assert session["start_utc"] == "2026-01-21T19:13:05Z"
    targets = rows(conn, "SELECT object, filter, lights FROM session_targets WHERE session_id = ?", session["id"])
    assert targets == [{"object": "M97", "filter": "UV-IR", "lights": 8}]
    frames = rows(conn, "SELECT * FROM frame_metrics WHERE night = '2026-01-21' AND image_type = 'light' ORDER BY seq")
    assert [f["status"] for f in frames] == ["ok"] * 6 + ["probably_rejected", "missing"]
    assert frames[6]["weak"] == "hfr" and frames[7]["weak"] is None
    assert frames[0]["rms"] == 0.62 and frames[0]["adu"] == 728.0 and frames[0]["file_id"] is not None
    (af,) = rows(conn, "SELECT * FROM autofocus_runs")
    assert (af["ok"], af["end_pos"], af["session_id"]) == (1, 15520, session["id"])
    assert len(json.loads(af["points"])) == 5
    codes = {r["code"] for r in rows(conn, "SELECT code FROM session_events WHERE night = '2026-01-21'")}
    assert {"flip_start", "dither", "error", "park"} <= codes


def test_reindex_keeps_decisions_and_late_flats(demo_db):
    m, cfg, conn = demo_db
    conn.execute("INSERT INTO accepted_missing VALUES ('2026-01-21', 'M97_0008.fit', '2026-12-30T00:00:00Z')")
    conn.commit()
    s = reindex(conn, cfg)
    assert s.missing == 0
    statuses = [r["status"] for r in conn.execute(
        "SELECT status FROM frame_metrics WHERE night = '2026-01-21' AND image_type = 'light' ORDER BY seq")]
    assert statuses[-1] == "accepted"
    assert conn.execute("SELECT COUNT(*) FROM accepted_missing").fetchone()[0] == 1
    conn.execute("DELETE FROM accepted_missing")
    conn.commit()
    assert "late_flats" not in reindex(conn, cfg).issues
