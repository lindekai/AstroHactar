"""Protocol of one night as Markdown or as one HTML file with embedded data (works offline)."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict
from html import escape
from importlib import resources

from astrohactar import __version__
from astrohactar.core import i18n
from astrohactar.core.i18n import t
from astrohactar.reports.sessions import NightDetail

FOUND = ("ok", "renamed")


def _hm(local: str | None) -> str:
    return local[11:16] if local else "–"


def _value(v: float | None, decimals: int = 2) -> str:
    return i18n.num(v, decimals) if v is not None else "–"


def head(d: NightDetail) -> dict[str, str]:
    n = d.night
    return {
        "title": t("export.title", night=i18n.day(n.night)),
        "subtitle": t("session.night_title", night=i18n.day(n.night), kind=t(f"session.kind_{n.kind}"),
                      sessions=i18n.num(n.sessions), lights=i18n.num(n.lights), exposure=i18n.hours(n.exposure_s),
                      logs=i18n.num(n.logs)),
        "footer": t("export.private", version=__version__),
    }


def to_markdown(d: NightDetail) -> str:
    h = head(d)
    out = [f"# {h['title']}", "", h["subtitle"], ""]
    if d.sessions:
        out += [f"## {t('export.sessions')}", "",
                f"| # | {t('session.col_time')} | {t('session.col_origin')} | {t('session.col_lights')} | "
                f"{t('session.col_exposure')} | {t('session.col_flats')} | {t('session.col_targets')} |",
                "|---|---|---|---|---|---|---|"]
        for s in d.sessions:
            targets = ", ".join(f"{x.object or '?'} {x.filter or '–'} ({x.lights})" for x in s.targets) or "–"
            out.append(f"| {s.number} | {_hm(s.start)}–{_hm(s.end)} | {t(f'session.origin_{s.origin}')} | "
                       f"{s.lights} | {i18n.hours(s.exposure_s)} | {s.flats} | {targets} |")
        out.append("")
    lights = [f for f in d.frames if f.image_type == "light"]
    if lights:
        counts = Counter(f.status for f in lights)
        out += [f"## {t('export.completeness')}", "",
                t("session.complete_line", found=i18n.num(counts["ok"] + counts["renamed"]),
                  total=i18n.num(len(lights))), ""]
        missing = [f for f in d.frames if f.status not in FOUND]
        if missing:
            out += [f"| # | {t('session.col_time')} | {t('export.col_name')} | HFR | {t('export.stars')} | RMS | "
                    f"{t('export.col_status')} |", "|---|---|---|---|---|---|---|"]
            for f in missing:
                status = t(f"session.status_{f.status}")
                if f.weak:
                    status += " (" + ", ".join(t(f"session.weak_{w}") for w in f.weak) + ")"
                out.append(f"| {f.seq} | {_hm(f.t)} | {f.name} | {_value(f.hfr)} | "
                           f"{i18n.num(f.stars) if f.stars is not None else '–'} | {_value(f.rms)} | {status} |")
            out.append("")
    if d.autofocus:
        out += [f"## {t('export.autofocus_title')}", "",
                f"| {t('session.col_time')} | {t('export.col_position')} | {t('export.col_temp')} | "
                f"{t('export.col_result')} |", "|---|---|---|---|"]
        for a in d.autofocus:
            result = t("export.af_ok") if a.ok else t("export.af_failed")
            if a.reason:
                result += f" ({t(f'export.reason_{a.reason}')})"
            temp = f"{i18n.num(a.temp, 1)} °C" if a.temp is not None else "–"
            out.append(f"| {_hm(a.t)} | {a.start_pos} → {a.end_pos} | {temp} | {result} |")
        out.append("")
    counts = Counter(e.code for e in d.events)
    if counts:
        out += [f"## {t('export.events')}", ""]
        out += [f"- {t(f'export.event_{code}')}: {n}" for code, n in sorted(counts.items())]
        out.append("")
    if d.note:
        out += [f"## {t('session.note')}", "", d.note, ""]
    out += ["---", h["footer"], ""]
    return "\n".join(out)


def _texts() -> dict[str, str]:
    base = i18n.load("en")
    lang = i18n.load(i18n.get_language())
    return {k: lang.get(k, v) for k, v in base.items() if k.startswith(("session.", "export."))}


def to_html(d: NightDetail) -> str:
    template = resources.files("astrohactar.reports").joinpath("templates/session.html").read_text(encoding="utf-8")
    data = {**asdict(d), "head": head(d), "lang": i18n.get_language()}
    safe = json.dumps(data, ensure_ascii=False, indent=1).replace("</", "<\\/")
    texts = json.dumps(_texts(), ensure_ascii=False).replace("</", "<\\/")
    return (template.replace("__LANG__", i18n.get_language()).replace("__TITLE__", escape(data["head"]["title"]))
            .replace("/*DATA*/null", safe).replace("/*TEXT*/null", texts))
