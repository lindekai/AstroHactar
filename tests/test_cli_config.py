def test_config_init_and_check(cli, tmp_path):
    cfg = tmp_path / "c.toml"
    assert cli("--config", cfg, "config", "init").exit_code == 0
    assert cfg.exists()
    assert cli("--config", cfg, "config", "init").exit_code == 1
    result = cli("--config", cfg, "config", "check")
    assert result.exit_code == 0, result.output
    assert "NAS-01" in result.output


def test_check_missing_config_in_german(cli, tmp_path):
    result = cli("--lang", "de", "--config", tmp_path / "x.toml", "config", "check")
    assert result.exit_code == 2
    assert "Keine Konfiguration" in result.output


def test_check_reports_invalid_config(cli, tmp_path):
    cfg = tmp_path / "c.toml"
    cfg.write_text('[[sources]]\nname = "A"\nkind = "cloud"\npath = "/a"\n', encoding="utf-8")
    result = cli("--config", cfg, "config", "check")
    assert result.exit_code == 2
    assert "Configuration error" in result.output and "cloud" in result.output
