import pytest

from astrohactar.core.config import parse_config
from astrohactar.core.terms import Terms, norm

T = Terms.load()


@pytest.mark.parametrize(
    ("text", "key", "suffix"),
    [
        ("M 42", "M42", None),
        ("M42", "M42", None),
        ("M42 Snapshot", "M42", "Snapshot"),
        ("Messier 97", "M97", None),
        ("NGC 7000", "NGC7000", None),
        ("ngc7000_Ha", "NGC7000", "Ha"),
        ("Barnard 10", "B10", None),
        ("B 33", "B33", None),
        ("LDN 1177", "LDN1177", None),
        ("Sh2-129", "Sh2-129", None),
        ("Sh 2-129", "Sh2-129", None),
        ("Arp 104", "Arp104", None),
        ("IC 1805", "IC1805", None),
        ("Eulennebel", "M97", None),
        ("Pferdekopfnebel – Übung", "B33", "Übung"),
        ("Horsehead Nebula", "B33", None),
        ("Mein  Komet", "Mein Komet", None),
    ],
)
def test_object_names(text, key, suffix):
    name = T.object(text)
    assert (name.key, name.suffix) == (key, suffix)


def test_empty_object():
    assert T.object("") is None and T.object(None) is None and T.object("   ") is None


@pytest.mark.parametrize(
    ("text", "kind"),
    [("LIGHT", "light"), ("Light Frame", "light"), ("Lights", "light"), ("Dunkelbilder", "dark"), ("FLATS", "flat"),
     ("Bias Frame", "bias"), ("Flat-Darks", "darkflat"), ("DarkFlat", "darkflat"), ("Holiday", None), ("", None)],
)
def test_image_types(text, kind):
    assert T.image_type(text) == kind


@pytest.mark.parametrize(
    ("text", "canonical"),
    [("UVIR", "UV-IR"), ("UV/IR", "UV-IR"), ("uv-ir", "UV-IR"), ("Lextreme", "L-eXtreme"), ("Ha", "Ha"),
     ("H-alpha", "Ha"), ("Lum", "L"), ("Foo", None), (None, None)],
)
def test_filters(text, canonical):
    assert T.filter(text) == canonical


def test_config_extends_and_overrides_terms():
    cfg = parse_config(
        {
            "sources": [{"name": "N", "kind": "nas", "path": "/n"}],
            "filters": {"UV-IR": ["L"]},
            "objects": {"aliases": {"B 33": ["Pferdchen"]}},
            "image_types": {"dark": ["Schwarz"]},
        }
    )
    terms = Terms.load(cfg)
    assert terms.filter("L") == "UV-IR"
    assert terms.object("Pferdchen").key == "B33"
    assert terms.image_type("Schwarz") == "dark"


def test_object_names_per_language():
    assert T.object_name("M97", "de") == "Eulennebel"
    assert T.object_name("M97", "en") == "Owl Nebula"
    assert T.object_name("Mein Komet", "de") is None


def test_folders_and_norm():
    assert T.is_container("N.I.N.A") and T.is_container("archiv")
    assert T.is_intermediate_dir("registered") and T.is_intermediate_dir("_WBPP")
    assert norm(" UV / IR-Cut ") == "uvircut"
