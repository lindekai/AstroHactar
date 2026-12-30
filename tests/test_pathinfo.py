import pytest

from astrohactar.core.config import DEFAULT_PATTERNS
from astrohactar.core.terms import Terms
from astrohactar.derive.pathinfo import PathRules, parse_date, path_values

RULES = PathRules(DEFAULT_PATTERNS, Terms.load(), roots=("N.I.N.A",))


def pv(rel, kind="fits", **kw):
    return path_values(rel, kind, RULES, **kw)


def test_full_pattern():
    p = pv("N.I.N.A/M 97/2026-01-21/LIGHT/UV-IR/M97_0001.fit")
    assert (p.object, p.date, p.image_type, p.filter, p.stage, p.pattern) == ("M97", "2026-01-21", "light", "UV-IR", "raw", 0)


def test_extra_leading_folders_are_ignored():
    p = pv("N.I.N.A/NewSetUp-TMP/M 97/2026-01-21/FLAT/UV-IR/F.fit")
    assert (p.object, p.image_type, p.filter) == ("M97", "flat", "UV-IR")


def test_container_is_not_an_object():
    p = pv("N.I.N.A/2026-03-18/LIGHT/Light_0001.fit")
    assert (p.object, p.date, p.image_type, p.pattern) == (None, "2026-03-18", "light", 3)


def test_german_words_and_alias_with_suffix():
    p = pv("Astro/Pferdekopfnebel – Übung/20260310/Dunkelbilder/D.fit")
    assert (p.object, p.object_suffix, p.date, p.image_type) == ("B33", "Übung", "2026-03-10", "dark")


def test_image_type_from_folder_without_pattern():
    p = pv("Backup/Flats/f.fit")
    assert (p.image_type, p.object, p.pattern) == ("flat", None, None)


def test_stages():
    assert pv("CalibrationMasterFits_IMX571/Master-DARK_60x.fit").stage == "master"
    assert pv("x/y.fit", master=True).stage == "master"
    assert pv("N.I.N.A/M 97/registered/M97_r.fit").stage == "intermediate"
    assert pv("N.I.N.A/M 97/M97_final.xisf", "xisf").stage == "processed"
    assert pv("N.I.N.A/M 97/2026-01-21/LIGHT/x.tif", "image").stage == "intermediate"
    assert pv("IMG_0001.CR2", "raw").stage == "raw"
    assert pv("notes.txt", "other").stage is None


@pytest.mark.parametrize(
    ("text", "iso"),
    [("2026-01-21", "2026-01-21"), ("20260121", "2026-01-21"), ("2026_01_21", "2026-01-21"),
     ("2026-13-01", None), ("M 97", None)],
)
def test_parse_date(text, iso):
    assert parse_date(text) == iso
