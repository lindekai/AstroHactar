from zoneinfo import ZoneInfo

import pytest

from astrohactar.core.config import (
    DEFAULT_PATTERNS,
    DEFAULT_PREFER_NOT,
    ConfigError,
    example_config_text,
    parse_config,
)

ONE = {"sources": [{"name": "N", "kind": "nas", "path": "/n"}]}


def test_defaults():
    cfg = parse_config(ONE)
    assert cfg.timezone == "auto" and cfg.cameras == []
    assert cfg.path_patterns == DEFAULT_PATTERNS and cfg.keep_prefer_not == DEFAULT_PREFER_NOT


def test_derive_sections():
    cfg = parse_config(
        {
            **ONE,
            "general": {"timezone": "Europe/Berlin", "night_starts_at": "13:30"},
            "cameras": [{"match": "Canon EOS 600D", "timezone": "Europe/Berlin"}],
            "filters": {"UV-IR": ["UVIR", "L"]},
            "objects": {"aliases": {"B33": ["Pferdekopfnebel"]}},
            "image_types": {"dark": "Schwarz"},
            "path_rules": {"patterns": ["{root}/{object}/*"]},
            "keep": {"prefer_not": ["*old*"]},
        }
    )
    assert cfg.zone() == ZoneInfo("Europe/Berlin")
    assert cfg.cameras[0].match == "Canon EOS 600D"
    assert cfg.filters == {"UV-IR": ("UVIR", "L")}
    assert cfg.object_aliases == {"B33": ("Pferdekopfnebel",)}
    assert cfg.image_type_terms == {"dark": ("Schwarz",)}
    assert cfg.path_patterns == ("{root}/{object}/*",)
    assert cfg.keep_prefer_not == ("*old*",)


@pytest.mark.parametrize(
    ("extra", "key"),
    [
        ({"general": {"timezone": "Mars/Olympus"}}, "config.err_timezone"),
        ({"cameras": [{"match": "X", "timezone": "Nowhere"}]}, "config.err_timezone"),
        ({"general": {"night_starts_at": "25:00"}}, "config.err_time"),
        ({"image_types": {"sky": ["x"]}}, "config.err_image_type"),
        ({"path_rules": {"patterns": ["{root}/{telescope}/*"]}}, "config.err_pattern"),
        ({"cameras": [{"timezone": "Europe/Berlin"}]}, "config.err_missing_key"),
    ],
)
def test_errors(extra, key):
    with pytest.raises(ConfigError) as err:
        parse_config({**ONE, **extra})
    assert err.value.key == key


def test_example_has_derive_sections(tmp_path):
    text = example_config_text()
    parts = ("[[cameras]]", "[filters]", "[objects.aliases]", "[image_types]", "[path_rules]", "[keep]", "timezone")
    assert all(part in text for part in parts)
