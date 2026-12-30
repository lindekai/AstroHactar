from datetime import datetime, time
from zoneinfo import ZoneInfo

from astrohactar.derive.header import HeaderValues
from astrohactar.derive.timeinfo import obs_time, parse_hhmm

BERLIN = ZoneInfo("Europe/Berlin")
NOON = time(12, 0)


def test_date_obs_and_date_loc():
    ti = obs_time(HeaderValues(date_obs=datetime(2026, 1, 21, 19, 33, 5), date_loc=datetime(2026, 1, 21, 20, 33, 5)),
                  None, None, NOON)
    assert (ti.utc, ti.local, ti.source, ti.night) == ("2026-01-21T19:33:05Z", "2026-01-21T20:33:05", "date_obs", "2026-01-21")


def test_after_midnight_belongs_to_previous_night():
    ti = obs_time(HeaderValues(date_obs=datetime(2026, 1, 22, 2, 0)), BERLIN, None, NOON)
    assert (ti.local, ti.night) == ("2026-01-22T03:00:00", "2026-01-21")


def test_date_loc_only_uses_site_zone():
    ti = obs_time(HeaderValues(date_loc=datetime(2026, 7, 1, 23, 0)), BERLIN, None, NOON)
    assert (ti.utc, ti.source) == ("2026-07-01T21:00:00Z", "date_loc")


def test_camera_clock_with_daylight_saving_time():
    winter = obs_time(HeaderValues(camera_time=datetime(2019, 2, 3, 21, 14, 5)), None, BERLIN, NOON)
    summer = obs_time(HeaderValues(camera_time=datetime(2019, 7, 1, 22, 0)), None, BERLIN, NOON)
    assert (winter.utc, summer.utc, winter.source) == ("2019-02-03T20:14:05Z", "2019-07-01T20:00:00Z", "camera")


def test_autumn_double_hour_and_spring_gap_are_ambiguous():
    autumn = obs_time(HeaderValues(camera_time=datetime(2019, 10, 27, 2, 30)), None, BERLIN, NOON)
    assert (autumn.utc, autumn.ambiguous, autumn.night) == (None, True, "2019-10-26")
    spring = obs_time(HeaderValues(camera_time=datetime(2019, 3, 31, 2, 30)), None, BERLIN, NOON)
    assert (spring.utc, spring.ambiguous) == (None, True)


def test_camera_without_zone_has_no_utc():
    ti = obs_time(HeaderValues(camera_time=datetime(2019, 2, 3, 21, 0)), BERLIN, None, NOON)
    assert (ti.utc, ti.local, ti.ambiguous, ti.night) == (None, "2019-02-03T21:00:00", False, "2019-02-03")


def test_no_time_at_all():
    ti = obs_time(HeaderValues(), BERLIN, None, NOON)
    assert (ti.utc, ti.local, ti.night, ti.source) == (None, None, None, None)


def test_parse_hhmm():
    assert parse_hhmm("13:30") == time(13, 30)
