from astrohactar.demo.archive import make_demo_archive


def test_scan_import_and_sources_list(cli, tmp_path):
    m = make_demo_archive(tmp_path / "d")
    for name in ("SYN-01", "WD-ELEM-3"):
        assert cli("--config", m.config_path, "scan", name).exit_code == 0
    files = sorted((m.root / "scans").glob("*.ahscan"))
    result = cli("--config", m.config_path, "import", *files)
    assert result.exit_code == 0, result.output
    assert "first scan of this source" in result.output
    result = cli("--config", m.config_path, "import", *files)
    assert "already imported" in result.output
    result = cli("--lang", "de", "--config", m.config_path, "sources", "list")
    assert result.exit_code == 0, result.output
    assert "SYN-01" in result.output and "Archiv" in result.output and "32" in result.output
