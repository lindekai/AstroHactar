import re
from pathlib import Path

from astrohactar.core import i18n

SRC = Path(__file__).resolve().parents[1] / "src" / "astrohactar"


def test_english_and_german_are_available():
    assert {"en", "de"} <= set(i18n.available())


def test_every_language_has_every_key_with_same_placeholders():
    base = i18n.load("en")
    for lang in i18n.available():
        other = i18n.load(lang)
        assert set(other) == set(base), f"{lang}: missing {set(base) - set(other)}, extra {set(other) - set(base)}"
        for key, text in base.items():
            assert i18n.placeholders(other[key]) == i18n.placeholders(text), f"{lang}:{key}"


def test_every_key_used_in_code_exists():
    used = set()
    for path in SRC.rglob("*.py"):
        used |= set(re.findall(r'\bt\(\s*"([a-z0-9_]+\.[a-z0-9_.]+)"', path.read_text(encoding="utf-8")))
    missing = used - set(i18n.load("en"))
    assert not missing, missing


def test_translation_and_fallback():
    i18n.set_language("de")
    assert i18n.t("config.created", path="x").startswith("Konfiguration")
    assert i18n.t("no.such.key") == "no.such.key"


def test_number_format():
    i18n.set_language("de")
    assert i18n.num(48213) == "48.213"
    assert i18n.num(2.5, 1) == "2,5"
    i18n.set_language("en")
    assert i18n.num(48213) == "48,213"


def test_auto_uses_environment(monkeypatch):
    for var in ("LC_ALL", "LC_MESSAGES", "LANGUAGE"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("LANG", "de_DE.UTF-8")
    assert i18n.set_language("auto") == "de"
    monkeypatch.setenv("LANG", "fr_FR.UTF-8")
    assert i18n.set_language("auto") == "en"


def test_local_time_format():
    i18n.set_language("de")
    assert re.fullmatch(r"\d{2}\.\d{2}\.\d{4} \d{2}:\d{2}", i18n.local_time("2026-12-29T19:02:11Z"))
