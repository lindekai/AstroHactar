from astrohactar.demo.archive import make_demo_archive


def test_scan_command_on_demo(cli, tmp_path):
    m = make_demo_archive(tmp_path / "d")
    result = cli("--config", m.config_path, "scan", "SYN-01")
    assert result.exit_code == 0, result.output
    assert "Scan finished: 32 files, 1 unreadable" in result.output
    assert "astrohactar import SYN-01_" in result.output
    assert len(list((m.root / "scans").glob("SYN-01_*.ahscan"))) == 1
    result = cli("--lang", "de", "--config", m.config_path, "scan", "SYN-01")
    assert result.exit_code == 0, result.output
    assert "Schnell-Scan" in result.output and "Scan beendet: 32 Dateien" in result.output


def test_scan_unknown_source(cli, tmp_path):
    m = make_demo_archive(tmp_path / "d")
    result = cli("--config", m.config_path, "scan", "NOPE")
    assert result.exit_code == 2 and "Unknown source 'NOPE'" in result.output


def test_scan_bad_age(cli, tmp_path):
    m = make_demo_archive(tmp_path / "d")
    result = cli("--config", m.config_path, "scan", "SYN-01", "--rehash-older", "soon")
    assert result.exit_code == 2 and "soon" in result.output


def test_scan_with_path_override(cli, tmp_path):
    m = make_demo_archive(tmp_path / "d")
    wd = m.sources["WD-ELEM-3"]
    result = cli("--config", m.config_path, "scan", "WD-ELEM-3", "--path", wd, "--out", tmp_path / "o")
    assert result.exit_code == 0, result.output
    assert len(list((tmp_path / "o").glob("WD-ELEM-3_*.ahscan"))) == 1
