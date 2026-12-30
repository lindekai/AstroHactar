import hashlib
import json
import os
import stat
from datetime import datetime, timedelta, timezone
from importlib import resources

import jsonschema
import pytest

import astrohactar.scanner.run as run
from astrohactar.core.config import DEFAULT_EXCLUDE
from astrohactar.core.paths import rel_key
from astrohactar.demo.archive import make_demo_archive
from astrohactar.scanner import ahscan
from astrohactar.scanner.run import ScanInterrupted, ScanOptions, scan_source

OPTS = ScanOptions(exclude=DEFAULT_EXCLUDE, use_exiftool=False)
M97 = "N.I.N.A/M 97/2026-01-21/LIGHT/UV-IR/M97_0001.fit"


@pytest.fixture
def demo(tmp_path):
    return make_demo_archive(tmp_path / "demo")


def scan(demo, name="SYN-01", out=None, options=OPTS, **kw):
    kind = "nas" if name == "SYN-01" else "external"
    return scan_source(name, kind, demo.sources[name], out or demo.root / "scans", options, **kw)


def records(path):
    return list(ahscan.read_records(path))


def by_path(path):
    return {r["path"]: r for r in records(path) if r["type"] == "file"}


def stop_at(n):
    def progress(i, total, rel):
        if i == n:
            raise KeyboardInterrupt

    return progress


def test_scan_writes_complete_file(demo):
    res = scan(demo)
    recs = records(res.path)
    assert recs[0]["type"] == "header" and recs[-1]["type"] == "footer"
    files = [r for r in recs if r["type"] == "file"]
    assert len(files) == demo.files["SYN-01"] == res.files
    assert not any("@eaDir" in r.get("path", "") or "#recycle" in r.get("path", "") for r in recs)
    errors = [r for r in recs if r["type"] == "error"]
    assert [e["path"] for e in errors] == ["N.I.N.A/M 51/2025-03-05/LIGHT/UV-IR/M51_0005.fit"]
    assert "truncated" in errors[0]["message"] and errors[0]["stage"] == "header"
    assert recs[-1]["files"] == len(files) and recs[-1]["errors"] == 1 == res.errors
    assert not list((demo.root / "scans").glob("*.partial"))
    assert res.path.name.startswith("SYN-01_") and res.path.suffix == ".ahscan"


def test_records_match_schema(demo):
    text = resources.files("astrohactar.schema").joinpath("ahscan-1.schema.json").read_text(encoding="utf-8")
    validator = jsonschema.Draft202012Validator(json.loads(text))
    for record in records(scan(demo).path):
        validator.validate(record)


def test_fits_exif_xisf_metadata_and_hashes(demo):
    recs = by_path(scan(demo).path)
    m = recs[M97]
    cards = {k: v for k, v, _ in m["meta"]["hdus"][0]}
    assert cards["FILTER"] == "L-eXtreme" and m["kind"] == "fits" and m["data_hash"].startswith("sha256:")
    assert m["sha256"] == hashlib.sha256((demo.sources["SYN-01"] / M97).read_bytes()).hexdigest()
    assert recs["N.I.N.A/NewSetUp-TMP/M 97/2026-01-21/LIGHT/UV-IR/M97_0001.fit"]["sha256"] == m["sha256"]
    wd = by_path(scan(demo, "WD-ELEM-3").path)
    fixed = wd["Archiv/M 97 korrigiert/M97_0001.fit"]
    assert fixed["sha256"] != m["sha256"] and fixed["data_hash"] == m["data_hash"]
    assert recs["CanonAstroFotos_vor_2025/2019/M42/IMG_0001.CR2"]["meta"]["tags"]["Image Model"] == "Canon EOS 600D"
    assert recs["N.I.N.A/M 97/M97_final.xisf"]["meta"]["format"] == "xisf"


def test_umlaut_paths_are_kept_as_found(demo):
    keys = {rel_key(p) for p in by_path(scan(demo).path)}
    assert rel_key("N.I.N.A/Pferdekopfnebel – Übung/2026-03-10/LIGHT/L-eXtreme/B33_0001.fit") in keys


def snapshot(root):
    out = {}
    for dirpath, dirnames, filenames in os.walk(root):
        for n in dirnames:
            out[os.path.join(dirpath, n)] = "dir"
        for n in filenames:
            p = os.path.join(dirpath, n)
            st = os.stat(p)
            with open(p, "rb") as f:
                out[p] = (st.st_size, st.st_mtime_ns, hashlib.sha256(f.read()).hexdigest())
    return out


def set_read_only(root, read_only):
    mode = stat.S_IREAD if read_only else stat.S_IREAD | stat.S_IWRITE
    for dirpath, _, filenames in os.walk(root):
        for n in filenames:
            os.chmod(os.path.join(dirpath, n), mode)


def test_scan_never_changes_the_source(demo, tmp_path):
    src = demo.sources["SYN-01"]
    set_read_only(src, True)
    before = snapshot(src)
    try:
        scan(demo, out=tmp_path / "out")
        scan(demo, out=tmp_path / "out")
        with pytest.raises(ScanInterrupted):
            scan(demo, out=tmp_path / "out2", progress=stop_at(3))
        scan(demo, out=tmp_path / "out2")
        assert snapshot(src) == before
    finally:
        set_read_only(src, False)


def test_interrupted_scan_resumes(demo):
    with pytest.raises(ScanInterrupted) as err:
        scan(demo, progress=stop_at(5))
    partial = err.value.partial
    assert partial.exists() and partial.name.endswith(".ahscan.partial")
    first_id = next(ahscan.read_records(partial, tolerate_truncation=True))["scan_id"]
    res = scan(demo)
    assert res.resumed == 5 and res.scan_id == first_id and not partial.exists()
    fresh = scan(demo, out=demo.root / "fresh")

    def paths(p):
        return sorted(r["path"] for r in records(p) if r["type"] in ("file", "error"))

    assert paths(res.path) == paths(fresh.path)
    assert res.files == fresh.files and res.errors == fresh.errors


def test_resume_survives_a_damaged_partial(demo):
    with pytest.raises(ScanInterrupted) as err:
        scan(demo, progress=stop_at(5))
    partial = err.value.partial
    partial.write_bytes(partial.read_bytes()[:-10])
    res = scan(demo)
    assert res.resumed <= 5
    assert res.files == demo.files["SYN-01"]


def test_restart_discards_partial(demo):
    with pytest.raises(ScanInterrupted):
        scan(demo, progress=stop_at(5))
    res = scan(demo, options=ScanOptions(exclude=DEFAULT_EXCLUDE, use_exiftool=False, restart=True))
    assert res.resumed == 0 and res.hashed == res.files


def test_quick_scan_reuses_unchanged_files(demo, monkeypatch):
    first = scan(demo)
    calls = []
    real = run.read_file
    monkeypatch.setattr(run, "read_file", lambda *a, **k: calls.append(a[0]) or real(*a, **k))
    second = scan(demo)
    assert calls == [] and second.hashed == 0
    assert second.reused == first.files and second.errors == first.errors
    target = demo.sources["SYN-01"] / "PostProduction" / "M97_final.tif"
    target.write_bytes(target.read_bytes() + b"\0")
    third = scan(demo)
    assert third.hashed == 1 and len(calls) == 1


def test_rehash_older_and_full_mode(demo):
    first = scan(demo)

    def later():
        return datetime.now(timezone.utc) + timedelta(days=400)

    older = ScanOptions(exclude=DEFAULT_EXCLUDE, use_exiftool=False, rehash_older_days=365)
    assert scan(demo, options=older, now=later).hashed == first.files
    full = scan(demo, options=ScanOptions(mode="full", exclude=DEFAULT_EXCLUDE, use_exiftool=False))
    assert full.hashed == first.files and full.reused == 0


def test_on_start_reports_totals(demo):
    seen = []
    scan(demo, on_start=seen.append)
    assert seen[0].total == demo.files["SYN-01"] and seen[0].resumed == 0 and seen[0].previous_started is None
