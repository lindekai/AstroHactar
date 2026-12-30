import json
from datetime import datetime, timedelta

from astrohactar.demo.logs import (
    FAKE_LAT,
    FAKE_LON,
    FAKE_USER,
    DemoExposure,
    acquisition_csv,
    image_metadata_csv,
    nina_log_text,
    phd2_log_text,
)
from astrohactar.scanner.logs import log_parser_for, parse_log
from astrohactar.scanner.parsers.nina_log import parse_nina_log
from astrohactar.scanner.parsers.nina_meta import parse_nina_meta
from astrohactar.scanner.parsers.phd2 import parse_phd2
from astrohactar.scanner.parsers.winpath import split_saved_path

START = datetime(2026, 1, 21, 20, 30, 0)
FOLDER = "M 97/2026-01-21/LIGHT/UV-IR"


def exposures():
    out = [DemoExposure(START + timedelta(seconds=200 * i), f"M97_{i + 1:04d}.fit", FOLDER, hfr=2.5 + i / 10,
                        stars=1000 - i) for i in range(4)]
    out.append(DemoExposure(START + timedelta(hours=10), "FLAT_0001.fit", "M 97/2026-01-21/FLAT/UV-IR", "FLAT", 1.8))
    return out


def private(text):
    return [p for p in (FAKE_USER, FAKE_LAT, FAKE_LON, "Users", "AppData", "Profil") if p in text]


def nina_records():
    text = nina_log_text(exposures(), af_at=START - timedelta(minutes=10), flip_at=START + timedelta(minutes=5))
    return parse_nina_log(text.splitlines(keepends=True))


def test_split_saved_path():
    assert split_saved_path("D:\\\\LDN 1177\\2025-08-30\\LIGHT\\UV-IR\\0000_x.fits") == (
        "LDN 1177/2025-08-30/LIGHT/UV-IR", "0000_x.fits")
    assert split_saved_path("C:\\Users\\Kai\\Pictures\\M 42\\LIGHT\\a.fit") == ("Pictures/M 42/LIGHT", "a.fit")
    assert split_saved_path("\\\\nas\\astro\\M 42\\LIGHT\\a.fit") == ("M 42/LIGHT", "a.fit")
    assert split_saved_path("E:\\a\\b\\c\\d\\e\\f.fits") == ("b/c/d/e", "f.fits")
    assert split_saved_path("/home/kai/astro/x.fits") == ("astro", "x.fits")


def test_nina_images_and_sequence():
    recs = nina_records()
    assert recs[0] == {"k": "app", "version": "3.1.2.9001"}
    seq = [r for r in recs if r["k"] == "sequence"]
    assert len(seq) == 1 and seq[0]["t"] == "2026-01-21T20:10:00"
    images = [r for r in recs if r["k"] == "image"]
    assert [r["type"] for r in images] == ["light"] * 4 + ["flat"]  # the plate solve image is skipped
    first = images[0]
    assert first == {"k": "image", "t": "2026-01-21T20:30:00", "saved": "2026-01-21T20:33:02", "type": "light",
                     "exp": 180.0, "filter": "UV/IR", "name": "M97_0001.fit", "dir": FOLDER, "hfr": 2.5,
                     "stars": 1000}
    assert "hfr" not in images[-1]
    assert sum(r["k"] == "started" for r in recs) == 4


def test_nina_autofocus_and_events():
    recs = nina_records()
    af = [r for r in recs if r["k"] == "autofocus"]
    assert len(af) == 1
    assert af[0]["start"] == 15500 and af[0]["end"] == 15520 and af[0]["ok"] is True and af[0]["temp"] == 4.25
    assert [p[0] for p in af[0]["points"]] == [15800, 15650, 15500, 15350, 15200]
    codes = [r["code"] for r in recs if r["k"] == "event"]
    for code in ("cool", "target", "center", "error", "filter", "flip_start", "flip_end", "dither", "park", "warm"):
        assert code in codes, code
    events = {r["code"]: r["p"] for r in recs if r["k"] == "event"}
    assert events["target"] == {"name": "M 97"}
    assert events["filter"] == {"name": "UV/IR"}
    assert events["error"] == {"kind": "plate_solve_failed"}
    assert events["cool"] == {"temp": -10.0}


def test_nina_whitelist_drops_private_values():
    assert private(json.dumps(nina_records(), ensure_ascii=False)) == []


def test_not_a_nina_log():
    assert parse_nina_log(["hello\n", "world\n"]) is None


def test_phd2():
    start = datetime(2026, 1, 21, 20, 25)
    text = phd2_log_text(start, start + timedelta(minutes=2), lost=(3, 4), dither_every=20)
    recs = parse_phd2(text.splitlines(keepends=True))
    assert recs[0] == {"k": "app", "version": "2.6.13"}
    guide = [r for r in recs if r["k"] == "guide"]
    assert len(guide) == 1
    g = guide[0]
    assert (g["t"], g["end"], g["scale"], g["focal_length"], g["camera"], g["exposure_ms"]) == (
        "2026-01-21T20:25:00", "2026-01-21T20:27:00", 3.2, 242.0, "ZWO ASI120MM Mini", 2000)
    assert len(g["frames"]) == 60 and g["frames"][2] == [6.0, None, None]
    assert g["frames"][0] == [2.0, 0.117, 0.076]
    events = [r for r in recs if r["k"] == "event"]
    assert [e["code"] for e in events] == ["calibration", "dither", "dither", "dither"]
    assert events[1]["t"] == "2026-01-21T20:25:40"
    assert private(json.dumps(recs, ensure_ascii=False)) == []
    assert parse_phd2(["no phd2\n"]) is None


def test_nina_meta():
    exps = exposures()
    recs = parse_nina_meta("ImageMetaData.csv", image_metadata_csv(exps, 1))
    assert len(recs) == 4
    r = recs[0]
    assert r["k"] == "image" and r["name"] == "M97_0001.fit" and r["dir"] == FOLDER
    assert r["start_utc"] == "2026-01-21T19:30:00Z"
    assert (r["hfr"], r["stars"], r["rms"], r["rms_ra"], r["adu"], r["focus"], r["exp"]) == (
        2.5, 1000, 0.62, 0.47, 728.0, 15520, 180.0)
    acq = parse_nina_meta("AcquisitionDetails.csv", acquisition_csv())
    assert acq == [{"k": "acq", "target": "M 97", "telescope": "PDS 200/1000", "focal_length": 1000.0,
                    "camera": "ZWO ASI2600MC Pro", "pixel_size": 3.76}]
    assert private(json.dumps(acq)) == []
    weather = parse_nina_meta("WeatherData.csv", "ExposureNumber,Temperature,DewPoint,Humidity,CloudCover,"
                              "WindSpeed,SkyQuality,ExposureStartUTC\n0,3.5,1.0,80,NaN,2,NaN,2026-01-21T19:30:00Z\n")
    assert weather == [{"k": "weather", "start_utc": "2026-01-21T19:30:00Z", "temp": 3.5, "dew": 1.0, "hum": 80.0,
                        "cloud": None, "wind": 2.0, "sqm": None}]
    assert parse_nina_meta("Other.csv", "a,b\n1,2\n") is None


def test_detection_and_parse_log(tmp_path):
    assert log_parser_for("N.I.N.A/Logs/20260121-200000-3.1.2.9001.1-202601.log") == "nina_log"
    assert log_parser_for("x/PHD2_GuideLog_2026-01-21_200000.txt") == "phd2"
    assert log_parser_for("x/PHD2_DebugLog_2026-01-21_200000.txt") is None
    assert log_parser_for("M 97/2026-01-21/ImageMetaData.csv") == "nina_meta"
    assert log_parser_for("M 97/a.fit") is None
    log = tmp_path / "n.log"
    log.write_text(nina_log_text(exposures()), encoding="utf-8")
    assert parse_log(log, "nina_log")[0]["k"] == "app"
    other = tmp_path / "other.log"
    other.write_text("just text\n", encoding="utf-8")
    assert parse_log(other, "nina_log") is None
