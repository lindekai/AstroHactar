from astrohactar.core import i18n


def test_size_units_and_languages():
    assert i18n.size(0) == "0 B" and i18n.size(999) == "999 B"
    assert i18n.size(1_530_000_000_000) == "1.53 TB"
    assert i18n.size(305_000_000_000) == "305 GB" and i18n.size(44_300_000_000) == "44.3 GB"
    i18n.set_language("de")
    assert i18n.size(1_530_000_000_000) == "1,53 TB"


def test_hours():
    assert i18n.hours(1080) == "0 h 18 m"
    assert i18n.hours(38 * 3600 + 60) == "38 h 01 m"
