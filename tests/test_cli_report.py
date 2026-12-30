import json

import pytest

from astrohactar.core import i18n
from astrohactar.demo.archive import make_demo_archive
from astrohactar.derive.classify import CATEGORIES, GROUPS
from astrohactar.derive.issues import CODES


@pytest.fixture
def demo(cli, tmp_path):
    m = make_demo_archive(tmp_path / "d")
    for name in m.sources:
        assert cli("--config", m.config_path, "scan", name).exit_code == 0
    assert cli("--config", m.config_path, "import", *sorted((m.root / "scans").glob("*.ahscan"))).exit_code == 0

    def run(*args):
        return cli("--config", m.config_path, "report", *args)

    return run


def test_storage(demo):
    result = demo("storage")
    assert result.exit_code == 0, result.output
    assert "Archive SYN-01" in result.output and "fresh" in result.output
    assert "Exact copies, same drive" in result.output and "certain" in result.output
    assert "MBP-PixInsight" in result.output


def test_storage_german(cli, tmp_path):
    m = make_demo_archive(tmp_path / "d")
    for name in m.sources:
        cli("--config", m.config_path, "scan", name)
    cli("--config", m.config_path, "import", *sorted((m.root / "scans").glob("*.ahscan")))
    result = cli("--lang", "de", "--config", m.config_path, "report", "storage")
    assert result.exit_code == 0, result.output
    assert "einsparbar" in result.output and "noch nicht im Archiv" in result.output and "sicher" in result.output


def test_duplicates_conflicts_objects_calibration(demo):
    result = demo("duplicates", "--by", "folder")
    assert result.exit_code == 0, result.output
    assert "NewSetUp-TMP/M 97" in result.output and "B ⊂ A" in result.output
    result = demo("duplicates")
    assert result.exit_code == 0 and "17 groups" in result.output
    result = demo("conflicts", "--code", "filter_mismatch", "--details")
    assert result.exit_code == 0, result.output
    assert "Filter: header contradicts folder" in result.output and "probably right" in result.output
    assert "M97_0001.fit" in result.output
    result = demo("objects")
    assert result.exit_code == 0 and "Owl Nebula" in result.output and "0 h 18 m" in result.output
    result = demo("calibration")
    assert result.exit_code == 0 and "matches 15 lights" in result.output


def test_json_output(demo):
    data = json.loads(demo("objects", "--json").output)
    assert data[0]["object"] == "M97"
    assert json.loads(demo("storage", "--json").output)["archive"]["source"] == "SYN-01"
    assert json.loads(demo("conflicts", "--json").output)["files"] == 12
    assert json.loads(demo("duplicates", "--json", "--by", "folder").output)["folders"][0]["files"] == 9
    assert len(json.loads(demo("calibration", "--json").output)["masters"]) == 1


def test_bad_options(demo):
    assert demo("duplicates", "--by", "disk").exit_code == 2
    result = demo("conflicts", "--code", "nonsense")
    assert result.exit_code == 2 and "filter_mismatch" in result.output
    assert demo("objects", "--sort", "colour").exit_code == 2


def test_dynamic_translation_keys_exist():
    keys = set(i18n.load("en"))
    needed = [f"review.{c}" for c in CODES] + [f"conflicts.label_{c}" for c in CODES]
    needed += [f"storage.cat_{c}" for c in CATEGORIES] + [f"storage.group_{g}" for g in GROUPS]
    needed += [f"storage.rating_{r}" for r in ("certain", "review", "stale")]
    needed += [f"duplicates.rel_{r}" for r in ("identical", "b_in_a", "a_in_b", "partial")]
    assert not [k for k in needed if k not in keys]
