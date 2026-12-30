import os
import sys

import pytest

from astrohactar.core.config import DEFAULT_EXCLUDE
from astrohactar.scanner.walk import is_excluded, walk_files


def make(root, *rels):
    for rel in rels:
        path = root.joinpath(*rel.split("/"))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x")


def rels(root, patterns=DEFAULT_EXCLUDE):
    return [e.rel for e in walk_files(root, patterns)]


def test_skips_system_folders_and_patterns(tmp_path):
    make(tmp_path, "a/1.fit", "a/b/2.fit", "@eaDir/t.jpg", "a/#recycle/old.fit", "a/._1.fit",
         "API-Keys/k.txt", "x/API-Keys/k.txt", ".DS_Store", "#snapshot/s.fit")
    assert rels(tmp_path, DEFAULT_EXCLUDE + ("**/API-Keys/**",)) == ["a/1.fit", "a/b/2.fit"]


def test_order_size_and_mtime(tmp_path):
    make(tmp_path, "b.fit", "a.fit", "z/c.fit")
    entries = list(walk_files(tmp_path, ()))
    assert [e.rel for e in entries] == ["a.fit", "b.fit", "z/c.fit"]
    assert entries[0].size == 1 and entries[0].mtime_ns > 0 and entries[0].error is None


@pytest.mark.parametrize(
    ("rel", "pattern", "expected"),
    [("a/@eaDir/x", "@eaDir", True), ("a/x.fit", "*.fit", True), ("API-Keys/k", "**/API-Keys/**", True),
     ("a/API-Keys/k", "**/API-Keys/**", True), ("a/APIKeys/k", "**/API-Keys/**", False),
     ("logs/a.log", "logs/*", True), ("x/logs/a.log", "logs/*", False)],
)
def test_is_excluded(rel, pattern, expected):
    assert is_excluded(rel, (pattern,)) is expected


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks need privileges on Windows")
def test_symlinks_are_not_followed(tmp_path):
    make(tmp_path, "a/1.fit")
    os.symlink(tmp_path / "a", tmp_path / "link")
    os.symlink(tmp_path / "a" / "1.fit", tmp_path / "file-link.fit")
    assert rels(tmp_path) == ["a/1.fit"]


@pytest.mark.skipif(sys.platform == "win32" or os.geteuid() == 0, reason="needs POSIX permissions")
def test_unreadable_folder_is_reported(tmp_path):
    make(tmp_path, "ok/1.fit", "locked/2.fit")
    (tmp_path / "locked").chmod(0)
    try:
        entries = list(walk_files(tmp_path, ()))
    finally:
        (tmp_path / "locked").chmod(0o755)
    assert [e.rel for e in entries if e.error] == ["locked"]
    assert [e.rel for e in entries if not e.error] == ["ok/1.fit"]
