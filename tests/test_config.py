from pathlib import Path

import pytest

from astrohactar.core.config import (
    DEFAULT_EXCLUDE,
    ConfigError,
    example_config_text,
    load_config,
    parse_config,
)

ROOT = Path(__file__).resolve().parents[1]
ONE = {"sources": [{"name": "N", "kind": "nas", "path": "/n"}]}


def test_example_config_is_valid_and_identical_to_repo_copy(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(example_config_text(), encoding="utf-8")
    cfg = load_config(path)
    assert cfg.archive is not None and cfg.archive.source == "NAS-01"
    assert (ROOT / "config.example.toml").read_text(encoding="utf-8") == example_config_text()


def test_relative_paths_resolve_against_config_folder(tmp_path):
    cfg = parse_config(
        {"general": {"database": "db/a.sqlite"}, "sources": [{"name": "A", "kind": "local", "path": "data"}]},
        tmp_path / "c.toml",
    )
    assert cfg.database == tmp_path / "db" / "a.sqlite"
    assert cfg.sources[0].path == tmp_path / "data"
    assert cfg.scan_dir == tmp_path / "db" / "scans"


def test_relative_config_path_gives_absolute_paths(tmp_path, monkeypatch):
    (tmp_path / "c.toml").write_text('[[sources]]\nname = "A"\nkind = "local"\npath = "data"\n', encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    cfg = load_config(Path("c.toml"))
    assert cfg.sources[0].path.is_absolute() and cfg.database.is_absolute()


def test_archive_role_and_roots():
    cfg = parse_config(
        {
            "sources": [{"name": "N", "kind": "nas", "path": "/n"}, {"name": "U", "kind": "external", "path": "/u"}],
            "archive": {"source": "N", "roots": ["N.I.N.A/", "\\Canon"]},
        }
    )
    assert [s.role for s in cfg.sources] == ["archive", "other"]
    assert cfg.archive.roots == ("N.I.N.A", "Canon")


def test_workspaces_become_sources():
    cfg = parse_config({**ONE, "workspaces": [{"name": "W", "path": "/w"}]})
    assert cfg.find_source("W").role == "workspace"
    assert cfg.workspaces[0].stale_after_days == 90


def test_user_excludes_are_added():
    cfg = parse_config({**ONE, "scan": {"exclude": ["**/API-Keys/**"]}})
    assert cfg.exclude[: len(DEFAULT_EXCLUDE)] == DEFAULT_EXCLUDE
    assert cfg.exclude[-1] == "**/API-Keys/**"


@pytest.mark.parametrize(
    ("data", "key"),
    [
        ({}, "config.err_no_sources"),
        ({"sources": [{"name": "A", "kind": "cloud", "path": "/a"}]}, "config.err_bad_kind"),
        (
            {"sources": [{"name": "A", "kind": "nas", "path": "/a"}, {"name": "A", "kind": "nas", "path": "/b"}]},
            "config.err_duplicate_source",
        ),
        ({**ONE, "archive": {"source": "B"}}, "config.err_archive_source"),
        ({"sources": [{"name": "A", "kind": "nas"}]}, "config.err_missing_key"),
    ],
)
def test_errors(data, key):
    with pytest.raises(ConfigError) as err:
        parse_config(data)
    assert err.value.key == key


def test_missing_file(tmp_path):
    with pytest.raises(ConfigError) as err:
        load_config(tmp_path / "nope.toml")
    assert err.value.key == "config.not_found"


def test_bad_toml(tmp_path):
    path = tmp_path / "c.toml"
    path.write_text("[general\n", encoding="utf-8")
    with pytest.raises(ConfigError) as err:
        load_config(path)
    assert err.value.key == "config.err_syntax"
