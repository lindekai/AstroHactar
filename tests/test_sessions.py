from datetime import datetime, timedelta

from astrohactar.derive.sessions import DbFrame, Settings, build, load_logs, name_key

D = datetime(2026, 1, 21)
NIGHT = "2026-01-21"
S = Settings(filter_key=lambda f: {"UV/IR": "UV-IR"}.get(f, f) if f else None,
             object_key=lambda o: o.replace(" ", "") if o else None)


def at(hours, minutes=0, seconds=0, day=0):
    return D + timedelta(days=day, hours=hours, minutes=minutes, seconds=seconds)


def iso(t):
    return t.isoformat(timespec="seconds")


def image(t, name, image_type="light", exp=180.0, hfr=2.5, stars=1000, filt="UV/IR"):
    return {"k": "image", "t": iso(t), "saved": iso(t + timedelta(seconds=exp + 2)), "type": image_type, "exp": exp,
            "filter": filt, "name": name, "dir": "M 97/2026-01-21/LIGHT/UV-IR", "hfr": hfr, "stars": stars}


def seq(a, b):
    return {"k": "sequence", "t": iso(a), "end": iso(b)}


def ev(t, code, **params):
    return {"k": "event", "t": iso(t), "code": code, "p": params}


def frame(fid, name, t, image_type="light", archive=True, identity=None, rejected=False, filt="UV-IR", cam="ZWO"):
    return DbFrame(fid, identity or f"id{fid}", name, t, image_type, 180.0 if image_type == "light" else 2.0,
                   "M97", filt, cam, archive, rejected)


def run(nina=(), phd2=(), meta=(), frames=(), accepted=None):
    logs = [("nina_log", "n.log", list(nina))] if nina else []
    logs += [("phd2", "PHD2_GuideLog_x.txt", list(phd2))] if phd2 else []
    logs += [("nina_meta", "ImageMetaData.csv", list(meta))] if meta else []
    return build(load_logs(logs), list(frames), S, accepted or {})


def test_sessions_from_sequence_runs_and_event_placement():
    r = run(nina=[ev(at(21, 30), "polar_alignment"), seq(at(22), at(23)), image(at(22, 10), "L1.fit"),
                  seq(at(23, 30), at(26)), image(at(23, 40), "L2.fit"), ev(at(24), "flip_start"),
                  seq(at(35), at(35, 20)), image(at(35, 5), "F1.fit", "flat", 2.0)])
    assert [(s.start, s.end, s.origin, s.night) for s in r.sessions] == [
        (at(22), at(26), "nina_log", NIGHT), (at(35), at(35, 20), "nina_log", NIGHT)]
    assert (r.sessions[0].lights, r.sessions[0].exposure_s, r.sessions[1].flats) == (2, 360.0, 1)
    assert {(e.code, e.session) for e in r.events} == {("polar_alignment", 0), ("flip_start", 0)}
    assert [(n.night, n.kind) for n in r.nights] == [(NIGHT, "session")]
    t = r.sessions[0].targets
    assert [(x.object, x.filter, x.lights) for x in t] == [(None, "UV-IR", 2)]


def test_target_from_log_event():
    r = run(nina=[seq(at(22), at(23)), ev(at(22), "target", name="M 97"), image(at(22, 10), "L1.fit")])
    assert [(x.object, x.filter) for x in r.sessions[0].targets] == [("M97", "UV-IR")]


def statuses(r):
    return {e.name: e.status for e in r.images}


def completeness_case(accepted=None):
    names = [f"L{i}.fit" for i in range(1, 7)]
    t = [at(22, 0, 200 * i) for i in range(6)]
    nina = [seq(at(21, 50), at(23))] + [image(t[i], names[i], hfr=5.0 if i == 4 else 2.5) for i in range(6)]
    frames = [frame(1, "L1.fit", t[0]), frame(11, "L1.fit", t[0], archive=False, identity="id1"),
              frame(2, "L2.fit", t[1], archive=False), frame(3, "renamed.fit", t[2] + timedelta(seconds=1)),
              frame(4, "L4.fit", t[3], rejected=True)]
    return run(nina=nina, frames=frames, accepted=accepted)


def test_completeness_statuses():
    r = completeness_case()
    assert statuses(r) == {"L1.fit": "ok", "L2.fit": "outside", "L3.fit": "renamed", "L4.fit": "rejected",
                           "L5.fit": "probably_rejected", "L6.fit": "missing"}
    by = {e.name: e for e in r.images}
    assert by["L1.fit"].file_id == 1 and by["L3.fit"].file_id == 3 and by["L6.fit"].file_id is None
    assert by["L5.fit"].weak == ("hfr",) and by["L6.fit"].weak == ()
    assert [e.seq for e in r.images] == [1, 2, 3, 4, 5, 6]
    n = r.nights[0]
    assert (n.counts["ok"], n.counts["missing"], n.extra) == (1, 1, 0)
    assert r.sessions[0].extra == 0  # copies of found images are not counted again


def test_accepted_missing():
    assert statuses(completeness_case({NIGHT: {name_key("L6.FIT")}}))["L6.fit"] == "accepted"
    r = completeness_case({NIGHT: {""}})
    assert statuses(r)["L5.fit"] == statuses(r)["L6.fit"] == "accepted"
    assert statuses(r)["L2.fit"] == "outside"


def test_extra_frames_and_gap_sessions():
    day = 11
    frames = [frame(1, "other.fit", at(22, 30)),
              frame(2, "a.fit", at(20, day=day)), frame(3, "b.fit", at(20, 3, day=day)),
              frame(4, "b-copy.fit", at(20, 3, day=day), archive=False, identity="id3"),
              frame(5, "c.fit", at(23, 30, day=day))]
    r = run(nina=[seq(at(22), at(23)), image(at(22, 10), "L1.fit")], frames=frames)
    assert r.sessions[0].extra == 1 and r.nights[0].extra == 1
    gap = [s for s in r.sessions if s.origin == "gap"]
    assert [(s.night, s.lights, s.camera) for s in gap] == [("2026-02-01", 2, "ZWO"), ("2026-02-01", 1, "ZWO")]


def test_late_flats_move_to_previous_night():
    lights = [frame(1, "a.fit", at(20, day=11)), frame(2, "b.fit", at(20, 3, day=11))]
    flats = [frame(10, "f1.fit", at(14, day=12), "flat"), frame(11, "f2.fit", at(14, 1, day=12), "flat"),
             frame(12, "f2-copy.fit", at(14, 1, day=12), "flat", archive=False, identity="id11")]
    r = run(frames=lights + flats)
    late = [s for s in r.sessions if s.late_flats]
    assert len(late) == 1 and late[0].night == "2026-02-01" and late[0].flats == 2
    assert r.late_flat_files == {10: "2026-02-01", 11: "2026-02-01", 12: "2026-02-01"}
    assert [n.night for n in r.nights] == ["2026-02-01"]

    other = run(frames=lights + [frame(10, "f1.fit", at(14, day=12), "flat", filt="Ha")])
    assert not any(s.late_flats for s in other.sessions) and other.late_flat_files == {}
    assert [n.night for n in other.nights] == ["2026-02-01", "2026-02-02"]


def test_flats_before_noon_stay_in_their_night():
    r = run(frames=[frame(1, "a.fit", at(20)), frame(10, "f.fit", at(31), "flat")])  # 07:00 next morning
    assert {s.night for s in r.sessions} == {NIGHT} and r.late_flat_files == {}


def test_attempt_night_without_lights():
    day = 39
    guide = {"k": "guide", "t": iso(at(21, day=day)), "end": iso(at(21, 10, day=day)), "scale": 2.0,
             "frames": [[2.0, None, None], [4.0, 0.1, 0.1], [6.0, 0.2, 0.1]]}
    r = run(nina=[ev(at(21, day=day), "center"), ev(at(21, day=day + 4), "warm")], phd2=[guide])
    assert [(n.night, n.kind, n.guide_frames, n.guide_lost) for n in r.nights] == [("2026-03-01", "attempt", 3, 1)]
    assert r.sessions == [] and [e.code for e in r.events] == ["center"]


def test_guiding_per_image_and_metadata():
    frames = [[float(sec), 0.5 if i % 2 else -0.5, 0.0] for i, sec in enumerate(range(1, 400, 2))]
    guide = {"k": "guide", "t": iso(at(22)), "end": iso(at(22, 7)), "scale": 2.0, "frames": frames + [[401.0, None, None]]}
    meta = [{"k": "image", "name": "L2.fit", "dir": "", "filter": "UV/IR", "start_utc": "2026-01-21T21:05:00Z",
             "exp": 180.0, "hfr": 2.61, "stars": 1200, "rms": 0.7, "rms_ra": 0.5, "rms_dec": 0.49, "adu": 730.0,
             "ecc": 0.4, "focus": 15520, "foc_temp": 4.1, "cam_temp": -10.0, "airmass": 1.1}]
    weather = [{"k": "weather", "start_utc": "2026-01-21T21:05:00Z", "temp": 3.5, "dew": 1.0, "hum": 80.0,
                "cloud": 10.0, "wind": 2.0, "sqm": None}]
    r = run(nina=[seq(at(22), at(23)), image(at(22, 0, 10), "L1.fit"), image(at(22, 5), "L2.fit")],
            phd2=[guide], meta=meta + weather)
    one, two = r.images
    assert (one.rms_ra, one.rms_dec, one.rms, one.guide_lost) == (1.0, 0.0, 1.0, 0)
    assert (two.rms, two.rms_ra, two.hfr, two.stars, two.adu, two.focus, two.amb_temp, two.cloud) == (
        0.7, 0.5, 2.61, 1200, 730.0, 15520, 3.5, 10.0)
    n = r.nights[0]
    assert (n.guide_frames, n.guide_lost, n.rms_ra, n.rms_dec) == (201, 1, 1.0, 0.0)


def test_weak_reasons():
    nina = [seq(at(22), at(23))] + [image(at(22, i), f"L{i}.fit", hfr=2.5, stars=1000) for i in range(8)]
    nina += [image(at(22, 9), "S.fit", stars=400)]
    r = run(nina=nina)
    assert {e.name: e.weak for e in r.images if e.weak} == {"S.fit": ("stars",)}


def test_autofocus_runs_are_placed():
    af = {"k": "autofocus", "t": iso(at(21, 55)), "end_t": iso(at(21, 58)), "start": 15500, "end": 15520, "ok": True,
          "reason": None, "temp": 4.2, "points": [[15500, 2.4, 900]]}
    r = run(nina=[af, seq(at(22), at(23)), image(at(22, 10), "L1.fit")])
    assert [(a.session, a.end_pos, a.night) for a in r.autofocus] == [(0, 15520, NIGHT)]


def test_longest_copy_of_a_log_wins():
    short = [seq(at(22), at(22, 30)), image(at(22, 10), "L1.fit")]
    full = short + [image(at(22, 20), "L2.fit")]
    logs = load_logs([("nina_log", "n.log", short), ("nina_log", "N.log", full)])
    assert [e.name for e in logs.images] == ["L1.fit", "L2.fit"]
