"""A small artificial archive for tests, the demo command and README screenshots."""

from __future__ import annotations

import shutil
import unicodedata
import zlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
from astropy.io import fits
from PIL import Image, TiffImagePlugin

from astrohactar.demo.logs import DemoExposure, image_metadata_csv, nina_log_text, phd2_log_text
from astrohactar.scanner.parsers.xisf import build_xisf

UTC = timezone.utc
DEMO_SITE = (52.52, 13.40)  # a city centre, not a real observing site
SKIP_PARTS = {"@eaDir", "#recycle"}

DEMO_CONFIG = """\
# AstroHactar demo configuration – created by `astrohactar demo`
[general]
language = "auto"
database = "demo.sqlite"
timezone = "Europe/Berlin"

[[sources]]
name = "SYN-01"
kind = "nas"
path = "SYN-01"

[[sources]]
name = "WD-ELEM-3"
kind = "external"
path = "WD-ELEM-3"

[[workspaces]]
name = "MBP-PixInsight"
path = "MBP-PixInsight"

[archive]
source = "SYN-01"
roots = ["N.I.N.A", "CanonAstroFotos_vor_2025", "CalibrationMasterFits_IMX571"]
inbox = "N.I.N.A/_Eingang"

[sessions]
log_dirs = ["logs"]

[[cameras]]
match = "Canon EOS 600D"
timezone = "Europe/Berlin"

[scan]
out = "scans"
"""


@dataclass
class DemoManifest:
    root: Path
    config_path: Path
    sources: dict[str, Path]
    files: dict[str, int] = field(default_factory=dict)
    truncated: list[str] = field(default_factory=list)


def _fits(path: Path, *, imagetyp: str, start: datetime, index: int, obj: str | None = None,
          filt: str | None = None, exposure: float = 180.0) -> None:
    seed = zlib.crc32(f"{path.name}|{obj}|{filt}|{index}|{imagetyp}".encode())
    data = np.random.default_rng(seed).integers(0, 65535, size=(16, 16), dtype=np.uint16)
    hdu = fits.PrimaryHDU(data)
    h = hdu.header
    when = start + timedelta(seconds=index * (exposure + 5))
    h["IMAGETYP"] = imagetyp
    if obj:
        h["OBJECT"] = obj
    if filt:
        h["FILTER"] = filt
    h["EXPOSURE"] = exposure
    h["EXPTIME"] = exposure
    h["GAIN"] = 100
    h["OFFSET"] = 50
    h["CCD-TEMP"] = -10.0
    h["SET-TEMP"] = -10.0
    h["XBINNING"] = 1
    h["YBINNING"] = 1
    h["BAYERPAT"] = "RGGB"
    h["INSTRUME"] = "ZWO ASI2600MC Pro"
    h["TELESCOP"] = "PDS 200/1000"
    h["FOCALLEN"] = 1000.0
    h["DATE-OBS"] = when.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3]
    h["DATE-LOC"] = (when + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3]
    h["SITELAT"] = DEMO_SITE[0]
    h["SITELONG"] = DEMO_SITE[1]
    path.parent.mkdir(parents=True, exist_ok=True)
    hdu.writeto(path)


def _canon(path: Path, when: str, shade: int) -> None:
    ifd = TiffImagePlugin.ImageFileDirectory_v2()
    ifd[271] = "Canon"
    ifd[272] = "Canon EOS 600D"
    ifd[306] = when
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (8, 8), (shade, 40, 90)).save(path, format="TIFF", tiffinfo=ifd)


def _logs(folder: Path) -> None:
    """Logs of the night 2026-01-21 (M 97): 8 lights saved, two of them later deleted (#7 weak, #8 good)."""
    local = datetime(2026, 1, 21, 20, 30)  # DATE-LOC of the demo lights: UTC + 1 h
    lights = [DemoExposure(local + timedelta(seconds=i * 185), f"M97_{i:04d}.fit", "M 97/2026-01-21/LIGHT/UV-IR",
                           filter="L-eXtreme" if i <= 3 else "UV/IR", hfr=4.2 if i == 7 else 2.5,
                           stars=700 if i == 7 else 1000) for i in range(1, 9)]
    flat_start = datetime(2026, 1, 22, 7, 30)
    flats = [DemoExposure(flat_start + timedelta(seconds=i * 6.8), f"FLAT_UV-IR_{i:04d}.fit",
                          "M 97/2026-01-21/FLAT/UV-IR", "FLAT", 1.8) for i in range(1, 3)]
    folder.mkdir(parents=True)
    (folder / "20260121-195000-3.1.2.9001.4242-202601.log").write_text(
        nina_log_text(lights + flats, af_at=datetime(2026, 1, 21, 20, 20), flip_at=datetime(2026, 1, 21, 20, 42),
                      end=datetime(2026, 1, 22, 7, 40)), encoding="utf-8")
    (folder / "PHD2_GuideLog_2026-01-21_201500.txt").write_text(
        phd2_log_text(datetime(2026, 1, 21, 20, 25), datetime(2026, 1, 21, 21, 0), lost=(40, 41), dither_every=45),
        encoding="utf-8")
    (folder / "ImageMetaData.csv").write_text(image_metadata_csv(lights, 1), encoding="utf-8")


def make_demo_archive(root: Path) -> DemoManifest:
    syn, wd = root / "SYN-01", root / "WD-ELEM-3"
    nina = syn / "N.I.N.A"
    jan21 = datetime(2026, 1, 21, 19, 30, tzinfo=UTC)

    m97 = nina / "M 97" / "2026-01-21"
    for i in range(1, 7):
        _fits(m97 / "LIGHT" / "UV-IR" / f"M97_{i:04d}.fit", imagetyp="LIGHT", start=jan21, index=i,
              obj="M 97", filt="L-eXtreme" if i <= 3 else "UV-IR")
    for i in range(1, 3):
        _fits(m97 / "FLAT" / "UV-IR" / f"FLAT_UV-IR_{i:04d}.fit", imagetyp="FLAT",
              start=jan21 + timedelta(hours=11), index=i, filt="UV-IR", exposure=1.8)
    (nina / "M 97" / "M97_final.xisf").write_bytes(
        build_xisf(
            [("OBJECT", "'M 97'", ""), ("FILTER", "'UV-IR'", "")],
            {"Instrument:Camera:Name": "ZWO ASI2600MC Pro"},
        )
    )
    shutil.copytree(nina / "M 97", nina / "NewSetUp-TMP" / "M 97")
    _fits(syn / "CalibrationMasterFits_IMX571" / "Master-DARK_60x_G100_180s_-10Grad.fit",
          imagetyp="DARK", start=jan21, index=0)
    for i in range(1, 3):
        _fits(m97 / "DARK" / f"DARK_180s_{i:04d}.fit", imagetyp="DARK", start=jan21 + timedelta(hours=12), index=i)
    _fits(nina / "M 97" / "registered" / "M97_0001_r.fit", imagetyp="LIGHT", start=jan21, index=101,
          obj="M 97", filt="UV-IR")

    b33 = nina / unicodedata.normalize("NFD", "Pferdekopfnebel – Übung") / "2026-03-10" / "LIGHT" / "L-eXtreme"
    for i in range(1, 3):
        _fits(b33 / f"B33_{i:04d}.fit", imagetyp="LIGHT", start=datetime(2026, 3, 10, 19, 0, tzinfo=UTC),
              index=i, obj="B 33", filt="L-eXtreme", exposure=300.0)
    for i in range(1, 3):
        _fits(nina / "2026-03-18" / "LIGHT" / f"Light_{i:04d}.fit", imagetyp="LIGHT",
              start=datetime(2026, 3, 18, 20, 0, tzinfo=UTC), index=i, filt="UV-IR")

    m51 = nina / "M 51" / "2025-03-05" / "LIGHT" / "UV-IR"
    for i in range(1, 6):
        _fits(m51 / f"M51_{i:04d}.fit", imagetyp="LIGHT", start=datetime(2025, 3, 5, 20, 0, tzinfo=UTC),
              index=i, obj="M 51", filt="UV-IR")
    bad = m51 / "M51_0005.fit"
    bad.write_bytes(bad.read_bytes()[: 2880 + 100])

    canon = syn / "CanonAstroFotos_vor_2025" / "2019" / "M42"
    for i in range(1, 4):
        _canon(canon / f"IMG_{i:04d}.CR2", f"2019:02:03 21:{10 + i:02d}:00", 40 * i)
    _canon(syn / "CanonAstroFotos_vor_2025" / "2019" / "Herbst" / "IMG_0004.CR2", "2019:10:27 02:30:00", 200)
    (syn / "PostProduction").mkdir(parents=True)
    Image.new("RGB", (8, 8), (1, 2, 3)).save(syn / "PostProduction" / "M97_final.tif", format="TIFF")
    for rel, content in (("@eaDir/M97_0001.fit/SYNOFILE_THUMB_M.jpg", b"thumb"), ("#recycle/old.fit", b"old")):
        target = syn.joinpath(*rel.split("/"))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)

    shutil.copytree(nina / "M 51", wd / "Archiv" / "M51")
    shutil.copytree(canon, wd / "Backup" / "Astro 2019" / "Orion")
    fixed = wd / "Archiv" / "M 97 korrigiert" / "M97_0001.fit"
    fixed.parent.mkdir(parents=True)
    with fits.open(m97 / "LIGHT" / "UV-IR" / "M97_0001.fit") as hdul:
        hdul[0].header["FILTER"] = "UV-IR"
        hdul[0].header.add_history("FILTER corrected: L-eXtreme -> UV-IR")
        hdul.writeto(fixed)
    for i in range(1, 4):
        _fits(wd / "Archiv" / "Arp 104" / "2025-04-26" / "LIGHT" / "UV-IR" / f"Arp104_{i:04d}.fit",
              imagetyp="LIGHT", start=datetime(2025, 4, 26, 20, 30, tzinfo=UTC), index=i, obj="Arp 104", filt="UV-IR")

    ws = root / "MBP-PixInsight"
    (ws / "M 97").mkdir(parents=True)
    shutil.copy2(m97 / "LIGHT" / "UV-IR" / "M97_0004.fit", ws / "M 97" / "M97_0004.fit")
    (ws / "M 97" / "M97_integration.xisf").write_bytes(
        build_xisf([("OBJECT", "'M 97'", "")], {"Instrument:Camera:Name": "ZWO ASI2600MC Pro"}, data=b"\1" * 128)
    )
    _logs(root / "logs")
    config = root / "astrohactar-demo.toml"
    config.write_text(DEMO_CONFIG, encoding="utf-8")
    manifest = DemoManifest(root, config, {"SYN-01": syn, "WD-ELEM-3": wd, "MBP-PixInsight": ws})
    for name, src in manifest.sources.items():
        manifest.files[name] = sum(
            1 for p in src.rglob("*") if p.is_file() and not SKIP_PARTS & set(p.relative_to(src).parts)
        )
    manifest.truncated = [
        "SYN-01:N.I.N.A/M 51/2025-03-05/LIGHT/UV-IR/M51_0005.fit",
        "WD-ELEM-3:Archiv/M51/2025-03-05/LIGHT/UV-IR/M51_0005.fit",
    ]
    return manifest
