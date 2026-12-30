from pathlib import Path

import pytest

from astrohactar.core.config import DEFAULT_REJECTED_DIRS, ConfigError, WeakFrames, parse_config

BASE = {"sources": [{"name": "A", "kind": "local", "path": "/a"}]}


def test_defaults():
    cfg = parse_config(BASE)
    assert cfg.log_dirs == ()
    assert cfg.rejected_dirs == DEFAULT_REJECTED_DIRS
    assert "aussortiert" in cfg.rejected_dirs and "rejected" in cfg.rejected_dirs
    assert cfg.weak == WeakFrames(1.3, 0.7, 0, 1.5)


def test_sessions_and_weak_frames(tmp_path):
    data = {**BASE, "sessions": {"log_dirs": ["logs", "~/PHD2"], "rejected_dirs": ["Müll"]},
            "weak_frames": {"hfr_factor": 1.5, "min_stars": 300, "max_rms_arcsec": 2}}
    cfg = parse_config(data, tmp_path / "c.toml")
    assert cfg.log_dirs == (tmp_path / "logs", Path("~/PHD2").expanduser())
    assert cfg.rejected_dirs == ("Müll",)
    assert cfg.weak == WeakFrames(1.5, 0.7, 300, 2.0)


def test_weak_frames_must_be_numbers():
    with pytest.raises(ConfigError) as err:
        parse_config({**BASE, "weak_frames": {"hfr_factor": "viel"}})
    assert err.value.key == "config.err_weak_frames"


def test_example_config_has_sessions():
    from astrohactar.core.config import example_config_text

    text = example_config_text()
    assert "[sessions]" in text and "[weak_frames]" in text
    assert Path("config.example.toml").read_text(encoding="utf-8") == text
