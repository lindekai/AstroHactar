"""Artificial N.I.N.A. and PHD2 logs for tests and the demo.

They imitate the real formats. On purpose they contain a user folder, a profile name and site coordinates,
so tests can prove that the parsers drop them.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta

FAKE_USER = "Beobachterin"
FAKE_LAT = "52.123456"
FAKE_LON = "13.654321"


@dataclass(frozen=True)
class DemoExposure:
    start: datetime  # local time of the capture computer
    name: str
    folder: str  # below the image folder, with "/"
    image_type: str = "LIGHT"
    exposure: float = 180.0
    filter: str = "UV/IR"
    hfr: float = 2.5
    stars: int = 1000


def _line(t: datetime, level: str, src: str, member: str, msg: str) -> str:
    return f"{t:%Y-%m-%dT%H:%M:%S}.{t.microsecond // 100:04d}|{level}|{src}|{member}|100|{msg}"


def nina_log_text(exposures: list[DemoExposure], *, target: str = "M 97", root: str = "D:\\Astro",
                  af_at: datetime | None = None, flip_at: datetime | None = None,
                  end: datetime | None = None) -> str:
    first = min(e.start for e in exposures)
    last = max(e.start + timedelta(seconds=e.exposure) for e in exposures)
    end = end or last + timedelta(minutes=5)
    s = timedelta(seconds=1)
    rows: list[tuple[datetime, str, str, str, str]] = []

    def add(t: datetime, member: str, msg: str, level: str = "INFO", src: str = "X.cs") -> None:
        rows.append((t, level, src, member, msg))

    t0 = first - timedelta(minutes=40)
    add(t0, "Load", f"Loading profile C:\\Users\\{FAKE_USER}\\AppData\\Local\\NINA\\Profiles\\p.profile")
    add(t0 + s, "Init", f"Site latitude {FAKE_LAT} longitude {FAKE_LON}")
    add(t0 + 2 * s, "CoolCamera", "Cooling Camera to target temperature. Target: -10")
    seq = first - timedelta(minutes=20)
    add(seq, "StartSequence", "Advanced Sequence starting", src="Sequence2VM.cs")
    add(seq + s, "Run", "Starting Category: * Instruction Set *, Container: NINA.Sequencer.Container."
        f"DeepSkyObjectContainer, Target: {target} RA: 11h14m48s Dec: 55° 1' 8\"")
    add(seq + 2 * s, "Run", "Starting Category: Telescope, Item: Center, Coordinates RA: 11h14m48s")
    add(seq + 3 * s, "Capture", "Starting Exposure - Exposure Time: 5s; Filter: UV/IR; Gain: 100; Offset 50;")
    add(seq + 9 * s, "SaveToDisk",
        f"Saved image to C:\\Users\\{FAKE_USER}\\AppData\\Local\\NINA\\PlateSolver\\x1.fits")
    add(seq + 10 * s, "Solve", "ASTAP plate solve failed", level="ERROR")
    add(seq + 11 * s, "Run", "Starting Category: Filter Wheel, Item: SwitchFilter, Filter: UV/IR")
    if af_at:
        add(af_at, "RunAutoFocus", "Starting AutoFocus with initial position 15500")
        for i, pos in enumerate((15800, 15650, 15500, 15350, 15200)):
            t = af_at + timedelta(seconds=10 + 8 * i)
            add(t, "MoveFocuserInternal", f"Moving Focuser to position {pos}")
            add(t + s, "Capture", "Starting Exposure - Exposure Time: 3s; Filter: UV/IR; Gain: 100; Offset 50;")
            hfr, stars = 2.2 + abs(i - 2) * 0.6, 900 - abs(i - 2) * 150
            add(t + 5 * s, "Detect", f"Average HFR: {hfr}, HFR σ: 0.4, Detected Stars {stars}, Sensitivity Normal")
        add(af_at + timedelta(seconds=60), "AutoFocusEngine_Completed",
            "AutoFocus completed with focuser starting at 15500 and ending at 15520")
        add(af_at + timedelta(seconds=60, milliseconds=40), "BroadcastSuccessfulAutoFocusRun",
            "Autofocus notification received - Temperature 4.25")
    lights = 0
    for e in sorted(exposures, key=lambda x: x.start):
        if e.image_type == "LIGHT":
            add(e.start - timedelta(milliseconds=5), "Run", f"Starting Category: Camera, Item: TakeExposure, "
                f"ExposureTime {e.exposure:g}, Gain 100, Offset 50, ImageType LIGHT, Binning 1x1")
        add(e.start, "Capture", f"Starting Exposure - Exposure Time: {e.exposure:g}s; Filter: {e.filter}; "
            "Gain: 100; Offset 50; Binning: 1x1;", src="CameraVM.cs")
        done = e.start + timedelta(seconds=e.exposure)
        if e.image_type == "LIGHT":
            add(done + s, "Detect", f"Average HFR: {e.hfr}, HFR σ: 0.3, Detected Stars {e.stars}, Sensitivity Normal")
        path = root + "\\" + e.folder.replace("/", "\\") + "\\" + e.name
        add(done + 2 * s, "SaveToDisk", f"Saved image to {path}", src="BaseImageData.cs")
        if e.image_type == "LIGHT":
            lights += 1
            if lights % 3 == 0:
                add(done + 3 * s, "Run", "Starting Category: Guider, Item: Dither")
    if flip_at:
        add(flip_at, "DoMeridianFlip", "Meridian Flip - Initializing Meridian Flip. ")
        add(flip_at + timedelta(minutes=3), "DoMeridianFlip", "Meridian Flip - Exiting meridian flip")
    add(end - 2 * s, "ParkTelescope", "Mount has parked")
    add(end - s, "WarmCamera", "Warming Camera")
    add(end, "StartSequence", "Advanced Sequence finished", src="Sequence2VM.cs")
    rows.sort(key=lambda r: r[0])
    head = ["-" * 70, "--------------N.I.N.A. - Nighttime Imaging 'N' Astronomy--------------",
            "--------------------------Version 3.1.2.9001--------------------------", "-" * 70,
            "DATE|LEVEL|SOURCE|MEMBER|LINE|MESSAGE"]
    return "\n".join(head + [_line(*r) for r in rows]) + "\n"


FRAME_HEADER = ("Frame,Time,mount,dx,dy,RARawDistance,DECRawDistance,RAGuideDistance,DECGuideDistance,"
                "RADuration,RADirection,DECDuration,DECDirection,XStep,YStep,StarMass,SNR,ErrorCode")


def phd2_log_text(start: datetime, end: datetime, *, step: float = 2.0, lost: tuple[int, ...] = (),
                  dither_every: int = 0) -> str:
    enabled = start - timedelta(minutes=30)
    out = [f"PHD2 version 2.6.13 [Windows], Log version 2.5. Log enabled at {enabled:%Y-%m-%d %H:%M:%S}",
           "", f"Calibration Begins at {start - timedelta(minutes=10):%Y-%m-%d %H:%M:%S}",
           "Calibration complete, mount = GSServer (ASCOM).", "",
           f"Guiding Begins at {start:%Y-%m-%d %H:%M:%S}",
           f"Equipment Profile = {FAKE_USER}-Profil",
           "Pixel scale = 3.20 arc-sec/px, Binning = 1, Focal length = 242 mm",
           " Camera = ZWO ASI120MM Mini, gain = 100, full size = 1280 x 960, pixel size = 3.8 µm",
           "Exposure = 2000 ms",
           f"Site lat = {FAKE_LAT}, long = {FAKE_LON}",
           FRAME_HEADER]
    n = int((end - start).total_seconds() / step)
    for i in range(1, n + 1):
        sec = i * step
        if i in lost:
            out.append(f'{i},{sec:.3f},"DROP",,,,,,,,,,,,,0,0.00,2,"Star lost - low SNR"')
            continue
        ra, dec = 0.15 * math.sin(i * 0.9), 0.1 * math.cos(i * 0.7)
        out.append(f'{i},{sec:.3f},"Mount",{ra:.3f},{dec:.3f},{ra:.3f},{dec:.3f},0.000,0.000,0,,0,,,,1000,20.00,0')
        if dither_every and i % dither_every == 0:
            out.append("INFO: DITHER by 0.000, 6.000, new lock pos = 639.252, 16.321")
    out.append(f"Guiding Ends at {end:%Y-%m-%d %H:%M:%S}")
    return "\n".join(out) + "\n"


META_HEADER = ("ExposureNumber,FilePath,FilterName,ExposureStart,Duration,Binning,CameraTemp,CameraTargetTemp,Gain,"
               "Offset,ADUStDev,ADUMean,ADUMedian,ADUMin,ADUMax,DetectedStars,HFR,HFRStDev,FWHM,Eccentricity,"
               "GuidingRMS,GuidingRMSArcSec,GuidingRMSRA,GuidingRMSRAArcSec,GuidingRMSDEC,GuidingRMSDECArcSec,"
               "FocuserPosition,FocuserTemp,RotatorPosition,PierSide,Airmass,ExposureStartUTC,MountRA,MountDec")


def image_metadata_csv(exposures: list[DemoExposure], utc_offset_hours: int, root: str = "D:/Astro") -> str:
    rows = [META_HEADER]
    for i, e in enumerate(x for x in exposures if x.image_type == "LIGHT"):
        utc = e.start - timedelta(hours=utc_offset_hours)
        rows.append(",".join(str(v) for v in (
            i, f"{root}/{e.folder}/{e.name}", e.filter, f"{e.start:%Y-%m-%d %H:%M}", f"{e.exposure:g}", "1x1",
            -10.0, -10, 100, 50, 500.1, 690.2, 728 + i, 180, 65535, e.stars, e.hfr, 0.3, 4.1, 0.41,
            0.2, 0.62, 0.15, 0.47, 0.13, 0.41, 15520, 4.1, 0, "West", 1.05,
            f"{utc:%Y-%m-%dT%H:%M:%S}.1234567Z", 168.7, 55.0)))
    return "\n".join(rows) + "\n"


def acquisition_csv(target: str = "M 97") -> str:
    return ("TargetName,RACoordinates,DECCoordinates,TelescopeName,FocalLength,FocalRatio,CameraName,PixelSize,"
            "BitDepth,ObserverLatitude,ObserverLongitude,ObserverElevation\n"
            f"{target},168.7,55.0,PDS 200/1000,1000,5,ZWO ASI2600MC Pro,3.76,16,{FAKE_LAT},{FAKE_LON},40\n")
