from datetime import datetime

import pytest

from astrohactar.core.timeutil import UTC, ns_to_iso, parse_age_days, parse_utc, utc_iso


def test_iso_round_trip():
    dt = datetime(2026, 12, 29, 19, 2, 11, tzinfo=UTC)
    assert utc_iso(dt) == "2026-12-29T19:02:11Z"
    assert parse_utc("2026-12-29T19:02:11Z") == dt


def test_ns_to_iso():
    assert ns_to_iso(0) == "1970-01-01T00:00:00Z"
    assert ns_to_iso(1_769_035_267_123_456_789) == "2026-01-21T22:41:07Z"


@pytest.mark.parametrize(("text", "days"), [("90d", 90), ("12m", 360), ("2y", 730), (" 3 D ", 3)])
def test_parse_age_days(text, days):
    assert parse_age_days(text) == days


def test_parse_age_days_rejects_garbage():
    with pytest.raises(ValueError):
        parse_age_days("soon")
