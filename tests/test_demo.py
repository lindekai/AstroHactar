import unicodedata

from astrohactar.core.config import load_config
from astrohactar.demo.archive import make_demo_archive


def test_demo_archive(tmp_path):
    m = make_demo_archive(tmp_path / "demo")
    assert m.files == {"SYN-01": 36, "WD-ELEM-3": 12, "MBP-PixInsight": 2}
    cfg = load_config(m.config_path)
    assert cfg.find_source("SYN-01").path == m.sources["SYN-01"]
    assert cfg.archive.source == "SYN-01"
    assert cfg.find_source("MBP-PixInsight").role == "workspace"
    assert cfg.cameras[0].timezone == "Europe/Berlin" and cfg.timezone == "Europe/Berlin"
    syn = m.sources["SYN-01"]
    a = (syn / "N.I.N.A/M 97/2026-01-21/LIGHT/UV-IR/M97_0001.fit").read_bytes()
    b = (syn / "N.I.N.A/NewSetUp-TMP/M 97/2026-01-21/LIGHT/UV-IR/M97_0001.fit").read_bytes()
    assert a == b
    names = [p.name for p in (syn / "N.I.N.A").iterdir()]
    assert any(unicodedata.normalize("NFC", n) == "Pferdekopfnebel – Übung" for n in names)


def test_demo_command(cli, tmp_path):
    (tmp_path / "x").write_text("x")
    assert cli("demo", tmp_path).exit_code == 1
    result = cli("demo", tmp_path / "new")
    assert result.exit_code == 0, result.output
    assert (tmp_path / "new" / "astrohactar-demo.toml").exists()
    assert "50" in result.output
