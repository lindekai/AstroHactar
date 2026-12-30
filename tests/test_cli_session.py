import json

import pytest

from astrohactar.demo.archive import make_demo_archive


@pytest.fixture
def demo(cli, tmp_path):
    m = make_demo_archive(tmp_path / "d")
    for name in m.sources:
        assert cli("--config", m.config_path, "scan", name).exit_code == 0
    assert cli("--config", m.config_path, "import", *sorted((m.root / "scans").glob("*.ahscan"))).exit_code == 0
    result = cli("--config", m.config_path, "logs", "import")
    assert result.exit_code == 0, result.output
    assert "Images from N.I.N.A. logs missing: 1 in 1 nights" in result.output

    def run(*args):
        return cli("--config", m.config_path, "session", *args)

    return run


def test_list(demo):
    result = demo("list")
    assert result.exit_code == 0, result.output
    out = result.output
    assert "2026-01-21" in out and "2025-03-05" in out
    assert "6/8" in out and "1 missing" in out
    data = json.loads(demo("list", "--json").output)
    first = next(n for n in data if n["night"] == "2026-01-21")
    assert (first["lights"], first["found_lights"], first["found"], first["missing"], first["targets"]) == (
        8, 6, 8, 1, ["M97"])


def test_show(demo):
    result = demo("show", "2026-01-21")
    assert result.exit_code == 0, result.output
    out = result.output
    assert "N.I.N.A. log" in out and "M97" in out
    assert "M97_0008.fit" in out and "missing" in out
    assert "M97_0007.fit" in out and "probably rejected" in out
    assert "M97_0001.fit" not in out
    assert "M97_0001.fit" in demo("show", "2026-01-21", "--all").output
    assert "Autofocus" in out and "plate solve failed" in out
    data = json.loads(demo("show", "2026-01-21", "--json").output)
    assert len(data["frames"]) == 10 and data["autofocus"][0]["end_pos"] == 15520
    assert demo("show", "1999-01-01").exit_code == 2


def test_accept_missing_and_note(demo):
    result = demo("accept-missing", "2026-01-21", "--frame", "8")
    assert result.exit_code == 0, result.output
    assert "M97_0008.fit" in result.output
    assert "8/8" not in demo("list").output and "0 missing" not in demo("list").output
    shown = demo("show", "2026-01-21").output
    assert "deleted on purpose" in shown
    assert demo("accept-missing", "2026-01-21", "--frame", "3").exit_code == 2  # #3 is in the archive
    assert demo("accept-missing", "2026-01-21", "--undo").exit_code == 0
    assert "1 missing" in demo("list").output
    assert demo("note", "2026-01-21", "Wolken ab 23 Uhr").exit_code == 0
    assert "Wolken ab 23 Uhr" in demo("show", "2026-01-21").output


def test_german_texts(demo):
    from astrohactar.core import i18n

    i18n.set_language("de")
    result = demo("show", "2026-01-21")
    assert "fehlt" in result.output and "vermutlich aussortiert" in result.output
