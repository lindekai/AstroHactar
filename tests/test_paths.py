import sys
import unicodedata

import pytest

from astrohactar.core.paths import clean_rel, fs_path, is_under, os_path, rel_key, to_rel


def test_rel_key_ignores_normalization_and_case():
    nfd = unicodedata.normalize("NFD", "Pferdekopfnebel – Übung/B33.fit")
    assert rel_key(nfd) == rel_key("pferdekopfnebel – übung/b33.FIT")


def test_to_rel_uses_forward_slashes(tmp_path):
    assert to_rel(tmp_path, tmp_path / "a" / "b c" / "x.fit") == "a/b c/x.fit"


def test_os_path_round_trip(tmp_path):
    assert os_path(tmp_path, "a/b.fit") == tmp_path / "a" / "b.fit"
    assert os_path(tmp_path, "") == tmp_path


def test_clean_rel():
    assert clean_rel(" \\N.I.N.A\\M 97/ ") == "N.I.N.A/M 97"


@pytest.mark.parametrize(
    ("key", "root", "expected"),
    [
        ("n.i.n.a/m 97/a.fit", "n.i.n.a", True),
        ("n.i.n.a", "n.i.n.a", True),
        ("n.i.n.a2/a.fit", "n.i.n.a", False),
        ("x/a.fit", "", True),
    ],
)
def test_is_under(key, root, expected):
    assert is_under(key, root) is expected


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_long_windows_paths_get_prefix(tmp_path):
    assert fs_path(tmp_path / ("x" * 250)).startswith("\\\\?\\")


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX only")
def test_fs_path_is_plain_on_posix(tmp_path):
    assert fs_path(tmp_path / "a") == str(tmp_path / "a")
