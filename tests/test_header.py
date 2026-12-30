from datetime import datetime

from astrohactar.core.terms import Terms
from astrohactar.derive.header import header_values

T = Terms.load()


def fits_meta(**cards):
    return {"format": "fits", "hdus": [[[k.replace("_", "-"), v, ""] for k, v in cards.items()]]}


def test_fits_values():
    h = header_values(
        fits_meta(OBJECT="M 97", FILTER="L-eXtreme", IMAGETYP="LIGHT", EXPOSURE=180.0, GAIN=100, OFFSET=50,
                  CCD_TEMP=-9.8, SET_TEMP=-10.0, XBINNING=1, YBINNING=1, INSTRUME="ZWO ASI2600MC Pro",
                  DATE_OBS="2026-01-21T19:33:05.000", DATE_LOC="2026-01-21T20:33:05.000"),
        T,
    )
    assert (h.object, h.object_raw, h.filter, h.image_type, h.master) == ("M97", "M 97", "L-eXtreme", "light", False)
    assert (h.exposure, h.gain, h.offset, h.binning, h.set_temp, h.ccd_temp) == (180, 100, 50, "1x1", -10, -9.8)
    assert h.camera == "ZWO ASI2600MC Pro"
    assert h.date_obs == datetime(2026, 1, 21, 19, 33, 5) and h.date_loc == datetime(2026, 1, 21, 20, 33, 5)


def test_master_and_frame_words():
    assert header_values(fits_meta(IMAGETYP="MASTER DARK"), T).master is True
    assert header_values(fits_meta(IMAGETYP="MASTER DARK"), T).image_type == "dark"
    assert header_values(fits_meta(IMAGETYP="Dark Frame"), T).image_type == "dark"


def test_unknown_filter_is_kept_raw_and_exptime_fallback():
    h = header_values(fits_meta(FILTER="Clear-X", EXPTIME=60), T)
    assert (h.filter, h.filter_raw, h.filter_value, h.exposure) == (None, "Clear-X", "Clear-X", 60)


def test_first_hdu_wins_and_history_is_skipped():
    meta = {"format": "fits", "hdus": [[["OBJECT", "M 51", ""], ["HISTORY", "x", ""]], [["OBJECT", "M 1", ""]]]}
    assert header_values(meta, T).object == "M51"


def test_xisf_keywords():
    meta = {"format": "xisf", "fits_keywords": [["OBJECT", "'M 97'", ""], ["FILTER", "'UV-IR'", ""],
                                               ["EXPOSURE", "180.0", ""]], "properties": {}}
    h = header_values(meta, T)
    assert (h.object, h.filter, h.exposure) == ("M97", "UV-IR", 180)


def test_exif_from_exifread_and_exiftool():
    a = header_values({"format": "exif", "tags": {"Image Model": "Canon EOS 600D", "Image DateTime": "2019:02:03 21:14:05",
                                                  "EXIF ExposureTime": "1/100", "EXIF ISOSpeedRatings": "800"}}, T)
    assert (a.camera, a.camera_time, a.exposure, a.iso) == ("Canon EOS 600D", datetime(2019, 2, 3, 21, 14, 5), 0.01, 800)
    b = header_values({"format": "exif", "tags": {"IFD0:Model": "Canon EOS 600D", "ExifIFD:ExposureTime": 180,
                                                  "ExifIFD:DateTimeOriginal": "2019:02:03 21:14:05", "ExifIFD:ISO": 1600}}, T)
    assert (b.camera, b.exposure, b.iso, b.camera_time.hour) == ("Canon EOS 600D", 180, 1600, 21)


def test_unknown_or_missing_meta():
    assert header_values(None, T) is None
    assert header_values({"format": "other"}, T) is None
