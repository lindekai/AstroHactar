import pytest

from astrohactar.reports.calibration import calibration_report
from astrohactar.reports.objects import objects_report
from astrohactar.store.reindex import reindex


@pytest.fixture
def conn(demo_db):
    m, cfg, conn = demo_db
    reindex(conn, cfg)
    return conn


def test_objects_sorted_by_exposure(conn):
    rows = objects_report(conn)
    assert [r.object for r in rows] == ["M97", "M51", "B33", "Arp104", None]
    m97 = rows[0]
    assert (m97.lights, m97.exposure, m97.nights, m97.filters, m97.unknown_filter) == (6, 1080, 1, ["UV-IR"], False)
    assert (m97.first_night, m97.cameras) == ("2026-01-21", ["ZWO ASI2600MC Pro"])
    assert rows[2].filters == ["L-eXtreme"]
    assert [r.object for r in objects_report(conn, sort="name")][:2] == ["Arp104", "B33"]


def test_calibration(conn):
    r = calibration_report(conn)
    assert len(r.masters) == 1
    master = r.masters[0]
    assert master.path.endswith("Master-DARK_60x_G100_180s_-10Grad.fit")
    assert (master.lights, master.objects) == (15, ["M97", "M51", "Arp104"])
    assert [(f.night, f.filter, f.flats, f.lights) for f in r.flats] == [("2026-01-21", "UV-IR", 2, 6)]
    assert r.flats[0].folder == "SYN-01:N.I.N.A/M 97/2026-01-21/FLAT/UV-IR"
    missing = {(x.object, x.night, x.filter, x.lights) for x in r.lights_without_flats}
    assert missing == {("B33", "2026-03-10", "L-eXtreme", 2), (None, "2026-03-18", "UV-IR", 2),
                       ("M51", "2025-03-05", "UV-IR", 4), ("Arp104", "2025-04-26", "UV-IR", 3)}
    assert r.lights_without_flats[0].night == "2026-03-18"
