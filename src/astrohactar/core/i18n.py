"""Translations. All user-facing text lives in i18n/locales/<lang>.toml."""

from __future__ import annotations

import locale
import os
import string
import tomllib
from datetime import datetime, timezone
from importlib import resources

_PKG = "astrohactar.i18n.locales"
_ALIASES = {"german": "de", "deutsch": "de", "english": "en", "c": "en", "posix": "en"}
_cache: dict[str, dict[str, str]] = {}
_lang = "en"


def available() -> list[str]:
    return sorted(p.name[:-5] for p in resources.files(_PKG).iterdir() if p.name.endswith(".toml"))


def _flatten(data: dict, prefix: str = "") -> dict[str, str]:
    out: dict[str, str] = {}
    for key, value in data.items():
        if isinstance(value, dict):
            out.update(_flatten(value, f"{prefix}{key}."))
        else:
            out[f"{prefix}{key}"] = str(value)
    return out


def load(lang: str) -> dict[str, str]:
    if lang not in _cache:
        text = resources.files(_PKG).joinpath(f"{lang}.toml").read_text(encoding="utf-8")
        _cache[lang] = _flatten(tomllib.loads(text))
    return _cache[lang]


def _normalize(code: str | None) -> str | None:
    if not code:
        return None
    code = code.split(":")[0].split(".")[0].split("_")[0].split("-")[0].strip().lower()
    code = _ALIASES.get(code, code)
    return code if code in available() else None


def detect_system_language() -> str:
    for var in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"):
        value = os.environ.get(var)
        if value:
            return _normalize(value) or "en"
    try:
        return _normalize(locale.getlocale()[0]) or "en"
    except ValueError:
        return "en"


def set_language(lang: str | None) -> str:
    """Set the output language. None or 'auto' = system setting, unknown = English."""
    global _lang
    chosen = _normalize(lang) if lang and lang.lower() != "auto" else None
    _lang = chosen or detect_system_language()
    return _lang


def get_language() -> str:
    return _lang


def t(key: str, **params: object) -> str:
    text = load(_lang).get(key) or load("en").get(key) or key
    return text.format(**params) if params else text


def placeholders(text: str) -> set[str]:
    return {field for _, field, _, _ in string.Formatter().parse(text) if field}


def num(value: float, decimals: int = 0) -> str:
    text = f"{value:,.{decimals}f}"
    if _lang == "de":
        text = text.replace(",", "\x00").replace(".", ",").replace("\x00", ".")
    return text


def local_time(iso_utc: str) -> str:
    """'2026-12-29T19:02:11Z' -> local time, e.g. '29.12.2026 20:02' (de) or '2026-12-29 20:02' (en)."""
    dt = datetime.strptime(iso_utc, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).astimezone()
    return dt.strftime("%d.%m.%Y %H:%M" if _lang == "de" else "%Y-%m-%d %H:%M")


def day(iso_date: str) -> str:
    """'2026-01-21' -> '21.01.2026' (de) or '2026-01-21' (en)."""
    y, m, d = iso_date[:10].split("-")
    return f"{d}.{m}.{y}" if _lang == "de" else iso_date[:10]


def size(n: float) -> str:
    """Decimal units: 1 GB = 10^9 bytes."""
    units = ("B", "KB", "MB", "GB", "TB", "PB")
    value, index = float(n), 0
    while value >= 1000 and index < len(units) - 1:
        value /= 1000
        index += 1
    if index == 0:
        return f"{int(value)} B"
    decimals = 2 if value < 10 else 1 if value < 100 else 0
    return f"{num(value, decimals)} {units[index]}"


def hours(seconds: float) -> str:
    minutes = round(seconds / 60)
    return f"{minutes // 60} h {minutes % 60:02d} m"
