from astrohactar.derive.calibration import CalFrame, master_matches, superseded

MASTER = CalFrame(1, "dark", "ASI", 100.0, 50.0, "1x1", -10.0, 180.0)


def light(**kw):
    values = {"id": 2, "image_type": "light", "camera": "ASI", "gain": 100.0, "offset": 50.0, "binning": "1x1",
              "temp": -10.0, "exposure": 180.0}
    values.update(kw)
    return CalFrame(**values)


def test_dark_master_matches_within_tolerance():
    assert master_matches(MASTER, light(temp=-8.5))
    assert not master_matches(MASTER, light(temp=-7.5))
    assert not master_matches(MASTER, light(exposure=120.0))
    assert not master_matches(MASTER, light(gain=120.0))
    assert not master_matches(MASTER, light(camera="Canon"))
    assert not master_matches(CalFrame(1, "dark", None, 100.0, 50.0, "1x1", -10.0, 180.0), light(camera=None))


def test_bias_ignores_exposure():
    bias = CalFrame(3, "bias", "ASI", 100.0, 50.0, "1x1", -10.0, 0.0)
    assert master_matches(bias, light(exposure=300.0))


def test_superseded_single_frames():
    singles = [
        CalFrame(10, "dark", "ASI", 100.0, 50.0, "1x1", -10.0, 180.0),
        CalFrame(11, "dark", "ASI", 100.0, 50.0, "1x1", -10.0, 300.0),
        CalFrame(12, "bias", "ASI", 100.0, 50.0, "1x1", -10.0, 0.0),
    ]
    assert superseded(singles, [MASTER]) == {10}
