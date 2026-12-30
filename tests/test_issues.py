from astrohactar.derive.header import HeaderValues
from astrohactar.derive.issues import CODES, Issue, compare
from astrohactar.derive.pathinfo import PathValues

LIGHT = PathValues(object="M97", filter="UV-IR", image_type="light", stage="raw")


def test_filter_mismatch():
    h = HeaderValues(filter_raw="L-eXtreme", filter="L-eXtreme", image_type="light", object="M97")
    assert compare(h, LIGHT) == [Issue("filter_mismatch", "filter", "L-eXtreme", "UV-IR")]


def test_unknown_header_filter_also_conflicts():
    h = HeaderValues(filter_raw="Clear-X", image_type="light", object="M97")
    assert compare(h, LIGHT) == [Issue("filter_mismatch", "filter", "Clear-X", "UV-IR")]


def test_no_issue_when_equal_or_one_side_missing():
    assert compare(HeaderValues(filter="UV-IR", filter_raw="UVIR", object="M97", image_type="light"), LIGHT) == []
    assert compare(HeaderValues(object="M97"), LIGHT) == []


def test_object_and_image_type_mismatch():
    h = HeaderValues(object="M51", object_raw="M 51", image_type="flat")
    codes = [i.code for i in compare(h, LIGHT)]
    assert codes == ["object_mismatch", "image_type_mismatch"]


def test_missing_object_only_for_raw_lights():
    no_object = PathValues(image_type="light", stage="raw")
    assert [i.code for i in compare(HeaderValues(image_type="light"), no_object)] == ["missing_object"]
    assert [i.code for i in compare(None, no_object)] == ["missing_object"]
    assert compare(HeaderValues(image_type="light"), PathValues(stage="intermediate")) == []
    assert compare(HeaderValues(image_type="dark"), PathValues(stage="raw")) == []


def test_ambiguous_time():
    assert compare(None, PathValues(), "2019-10-27T02:30:00", True) == [Issue("ambiguous_time", "time", "2019-10-27T02:30:00")]


def test_codes_are_unique():
    assert len(CODES) == len(set(CODES))
