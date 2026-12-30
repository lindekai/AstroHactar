import io
import shutil

import pytest
from PIL import Image, TiffImagePlugin

from astrohactar.scanner.hashing import HashingReader
from astrohactar.scanner.kinds import kind_for
from astrohactar.scanner.parsers.exif import read_exifread, read_exiftool, read_raw_meta
from astrohactar.scanner.parsers.xisf import XisfError, build_xisf, read_xisf


def canon_like(path):
    ifd = TiffImagePlugin.ImageFileDirectory_v2()
    ifd[271] = "Canon"
    ifd[272] = "Canon EOS 600D"
    ifd[306] = "2019:02:03 21:14:05"
    Image.new("RGB", (8, 8), (40, 40, 90)).save(path, format="TIFF", tiffinfo=ifd)
    return path


@pytest.mark.parametrize(
    ("name", "kind"),
    [("a.FIT", "fits"), ("a.fits", "fits"), ("IMG_1.CR2", "raw"), ("x.xisf", "xisf"), ("p.TIF", "image"),
     ("log.txt", "other"), ("noext", "other")],
)
def test_kind_for(name, kind):
    assert kind_for(name) == kind


def test_exifread_reads_canon_tags(tmp_path):
    meta = read_exifread(canon_like(tmp_path / "IMG_0001.CR2"))
    assert meta["format"] == "exif" and meta["extractor"].startswith("exifread")
    assert meta["tags"]["Image Model"] == "Canon EOS 600D"
    assert meta["tags"]["Image DateTime"] == "2019:02:03 21:14:05"


def test_raw_meta_without_exiftool(tmp_path):
    meta = read_raw_meta(canon_like(tmp_path / "IMG_0001.CR2"), use_exiftool=False)
    assert meta["tags"]["Image Make"] == "Canon"


@pytest.mark.skipif(shutil.which("exiftool") is None, reason="exiftool not installed")
def test_exiftool_reads_model_and_drops_file_system_tags(tmp_path):
    meta = read_exiftool(canon_like(tmp_path / "IMG_0001.CR2"))
    assert meta["extractor"] == "exiftool"
    assert any(v == "Canon EOS 600D" for v in meta["tags"].values())
    assert not any(k.startswith("System:") for k in meta["tags"])


def test_xisf_keywords_and_properties():
    data = build_xisf([("FILTER", "'UV-IR'", "Filter name")], {"Instrument:Camera:Name": "ZWO ASI2600MC Pro"})
    meta = read_xisf(HashingReader(io.BytesIO(data)))
    assert meta["format"] == "xisf"
    assert meta["fits_keywords"] == [["FILTER", "'UV-IR'", "Filter name"]]
    assert meta["properties"]["Instrument:Camera:Name"] == "ZWO ASI2600MC Pro"


def test_xisf_rejects_other_files():
    with pytest.raises(XisfError):
        read_xisf(HashingReader(io.BytesIO(b"SIMPLE  = T" + b" " * 100)))
