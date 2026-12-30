import re

from astrohactar.demo.logs import FAKE_USER
from astrohactar.reports.session_export import to_html, to_markdown
from astrohactar.reports.sessions import night_detail
from astrohactar.store.reindex import reindex


def detail(demo_db):
    m, cfg, conn = demo_db
    reindex(conn, cfg)
    return night_detail(conn, "2026-01-21")


def test_markdown(demo_db):
    text = to_markdown(detail(demo_db))
    assert text.startswith("# Session protocol · night 2026-01-21")
    assert "| 1 | 20:13–07:40 | N.I.N.A. log | 8 |" in text
    assert "M97_0008.fit" in text and "missing" in text
    assert "## Autofocus" in text and "15500 → 15520" in text


def test_html_is_self_contained(demo_db):
    html = to_html(detail(demo_db))
    assert html.startswith("<!DOCTYPE html>")
    assert "/*DATA*/" not in html and "/*TEXT*/" not in html
    assert '"M97_0008.fit"' in html and '"status": "missing"' in html
    assert not re.search(r'(src|href)="https?://', html)
    assert FAKE_USER not in html


def test_cli_export(cli, demo_db, tmp_path):
    m, cfg, conn = demo_db
    reindex(conn, cfg)
    out = tmp_path / "n.html"
    result = cli("--config", m.config_path, "session", "export", "2026-01-21", "--out", out)
    assert result.exit_code == 0, result.output
    assert out.read_text(encoding="utf-8").startswith("<!DOCTYPE html>")
    again = cli("--config", m.config_path, "session", "export", "2026-01-21", "--out", out)
    assert again.exit_code == 2 and "--force" in again.output
    md = tmp_path / "n.md"
    assert cli("--config", m.config_path, "session", "export", "2026-01-21", "--format", "md", "--out", md).exit_code == 0
    assert md.read_text(encoding="utf-8").startswith("# ")
