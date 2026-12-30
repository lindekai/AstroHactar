"""Nights, sessions and targets from N.I.N.A. and PHD2 logs and from the frames in the database.

Pure functions without database access. Times are local times of the capture computer (naive datetimes);
frames use DATE-LOC or the camera clock. Rules (spec 10.1):

- A session is a sequence run of the N.I.N.A. log; runs at most `gap` apart are merged. Without a log, frames
  more than `gap` apart, or taken with another camera, start a new session.
- Log events are placed by their time: in the session that contains them, otherwise in the next session of the
  same night, otherwise in its last session.
- Flats after night_starts_at on a day without lights belong to the previous night if it has lights with the same
  filter (and camera, if known). Such sessions are marked as late flats.
- Every image the log says was saved gets a status: ok (in the archive), renamed (in the archive under another
  name), outside (only outside the archive), rejected (in a folder for rejected frames), accepted (confirmed as
  deleted), probably_rejected (missing, but weak according to the log), missing.
"""

from __future__ import annotations

import bisect
import math
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from astrohactar.core.config import WeakFrames
from astrohactar.derive.timeinfo import night_of

TIME_MATCH_S = 5.0  # log exposure start vs. DATE-LOC of the file
NAME_MATCH = timedelta(days=1)
ATTEMPT_CODES = frozenset({"center", "target", "polar_alignment", "flip_start", "dither", "calibration"})
STATUSES = ("ok", "renamed", "outside", "rejected", "accepted", "probably_rejected", "missing")


def name_key(name: str) -> str:
    return unicodedata.normalize("NFC", name).casefold()


def parse_local(text: str | None) -> datetime | None:
    if not text:
        return None
    try:
        return datetime.fromisoformat(text[:19])
    except ValueError:
        return None


def _same(value: str | None) -> str | None:
    return value


def _pick(first, second):
    return first if first is not None else second


def _rms(values: list[float]) -> float | None:
    if len(values) < 3:
        return None
    mean = sum(values) / len(values)
    return math.sqrt(sum((v - mean) ** 2 for v in values) / len(values))


@dataclass(frozen=True)
class Settings:
    night_starts: time = time(12, 0)
    gap: timedelta = timedelta(minutes=90)
    weak: WeakFrames = WeakFrames()
    object_key: Callable[[str | None], str | None] = _same
    filter_key: Callable[[str | None], str | None] = _same


@dataclass(frozen=True)
class DbFrame:
    """A raw light or flat in the database, one per file; copies share `identity`."""

    file_id: int
    identity: str
    name: str
    local: datetime | None
    image_type: str
    exposure: float | None = None
    object: str | None = None
    filter: str | None = None
    camera: str | None = None
    in_archive: bool = False
    rejected: bool = False


@dataclass
class Expected:
    """An image the N.I.N.A. log says was saved."""

    t: datetime
    image_type: str
    name: str
    dir: str = ""
    exposure: float | None = None
    filter: str | None = None
    object: str | None = None
    hfr: float | None = None
    stars: int | None = None
    rms: float | None = None
    rms_ra: float | None = None
    rms_dec: float | None = None
    guide_lost: int | None = None
    adu: float | None = None
    ecc: float | None = None
    focus: int | None = None
    foc_temp: float | None = None
    amb_temp: float | None = None
    dew_point: float | None = None
    humidity: float | None = None
    cloud: float | None = None
    night: str = ""
    session: int | None = None
    seq: int = 0
    status: str = "missing"
    file_id: int | None = None
    weak: tuple[str, ...] = ()
    candidates: list[DbFrame] = field(default_factory=list, repr=False)

    @property
    def end(self) -> datetime:
        return self.t + timedelta(seconds=self.exposure or 0)


@dataclass
class Event:
    t: datetime
    source: str  # nina | phd2
    code: str
    params: dict = field(default_factory=dict)
    night: str = ""
    session: int | None = None


@dataclass
class AfRun:
    t: datetime
    t_end: datetime | None
    start_pos: int | None
    end_pos: int | None
    ok: bool | None
    reason: str | None
    temp: float | None
    points: list
    night: str = ""
    session: int | None = None


@dataclass
class Target:
    object: str | None
    filter: str | None
    lights: int = 0
    exposure_s: float = 0.0
    first: datetime | None = None
    last: datetime | None = None


@dataclass
class Session:
    start: datetime
    end: datetime
    origin: str  # nina_log | gap
    night: str = ""
    camera: str | None = None
    lights: int = 0
    exposure_s: float = 0.0
    flats: int = 0
    extra: int = 0
    late_flats: bool = False
    targets: list[Target] = field(default_factory=list)
    images: list[Expected] = field(default_factory=list, repr=False)
    frames: list[DbFrame] = field(default_factory=list, repr=False)
    flat_filters: set = field(default_factory=set, repr=False)


@dataclass
class Night:
    night: str
    kind: str  # session | attempt
    sessions: int = 0
    lights: int = 0
    exposure_s: float = 0.0
    flats: int = 0
    logs: int = 0
    expected: int = 0
    counts: Counter = field(default_factory=Counter)
    extra: int = 0
    guide_frames: int = 0
    guide_lost: int = 0
    rms_ra: float | None = None
    rms_dec: float | None = None


@dataclass
class Logs:
    sequences: list[tuple[datetime, datetime]] = field(default_factory=list)
    images: list[Expected] = field(default_factory=list)
    events: list[Event] = field(default_factory=list)
    autofocus: list[AfRun] = field(default_factory=list)
    guide: list[tuple[datetime, float | None, float | None, bool]] = field(default_factory=list)  # t, RA″, Dec″, lost
    meta: dict[str, dict] = field(default_factory=dict)
    weather: dict[str, dict] = field(default_factory=dict)
    spans: list[tuple[datetime, datetime]] = field(default_factory=list)  # time span of each log file


@dataclass
class Result:
    nights: list[Night]
    sessions: list[Session]
    images: list[Expected]
    events: list[Event]
    autofocus: list[AfRun]
    late_flat_files: dict[int, str]


def _load_nina(out: Logs, records: list[dict]) -> None:
    times: list[datetime] = []
    target: str | None = None
    for r in records:
        t = parse_local(r.get("t"))
        if t is None:
            continue
        times.append(t)
        kind = r.get("k")
        if kind == "sequence":
            out.sequences.append((t, max(t, parse_local(r.get("end")) or t)))
        elif kind == "image" and r.get("name") and r.get("type"):
            out.images.append(Expected(t, r["type"], r["name"], r.get("dir") or "", r.get("exp"), r.get("filter"),
                                       target, r.get("hfr"), r.get("stars")))
        elif kind == "autofocus":
            out.autofocus.append(AfRun(t, parse_local(r.get("end_t")), r.get("start"), r.get("end"), r.get("ok"),
                                       r.get("reason"), r.get("temp"), r.get("points") or []))
        elif kind == "event":
            params = r.get("p") or {}
            if r.get("code") == "target":
                target = params.get("name")
            out.events.append(Event(t, "nina", r.get("code") or "other", params))
    if times:
        out.spans.append((min(times), max(times)))


def _load_phd2(out: Logs, records: list[dict]) -> None:
    times: list[datetime] = []
    for r in records:
        t = parse_local(r.get("t"))
        if t is None:
            continue
        if r.get("k") == "guide":
            scale = r.get("scale")
            last = t
            for sec, ra, dec in r.get("frames") or []:
                last = t + timedelta(seconds=sec)
                lost = ra is None or dec is None
                out.guide.append((last, None if lost or scale is None else ra * scale,
                                  None if lost or scale is None else dec * scale, lost))
            times += [t, last]
        elif r.get("k") == "event":
            out.events.append(Event(t, "phd2", r.get("code") or "other", r.get("p") or {}))
            times.append(t)
    if times:
        out.spans.append((min(times), max(times)))


def load_logs(logs: list[tuple[str, str, list[dict]]]) -> Logs:
    out = Logs()
    best: dict[tuple[str, str], list[dict]] = {}
    for parser, name, records in logs:
        if parser == "nina_meta":
            for r in records:
                if r.get("k") == "image" and r.get("name"):
                    out.meta[name_key(r["name"])] = r
                elif r.get("k") == "weather" and r.get("start_utc"):
                    out.weather[r["start_utc"]] = r
            continue
        key = (parser, name_key(name))
        if key not in best or len(records) > len(best[key]):
            best[key] = records
    for (parser, _name), records in sorted(best.items()):
        (_load_nina if parser == "nina_log" else _load_phd2)(out, records)
    out.guide.sort(key=lambda g: g[0])
    return out


def _enrich(images: list[Expected], logs: Logs) -> None:
    times = [g[0] for g in logs.guide]
    for e in images:
        m = logs.meta.get(name_key(e.name)) or {}
        e.hfr, e.stars = _pick(m.get("hfr"), e.hfr), _pick(m.get("stars"), e.stars)
        e.adu, e.ecc, e.focus, e.foc_temp = m.get("adu"), m.get("ecc"), m.get("focus"), m.get("foc_temp")
        w = logs.weather.get(m.get("start_utc") or "") or {}
        e.amb_temp, e.dew_point, e.humidity, e.cloud = w.get("temp"), w.get("dew"), w.get("hum"), w.get("cloud")
        rms_ra = rms_dec = rms = None
        if e.image_type == "light" and e.exposure and times:
            window = logs.guide[bisect.bisect_left(times, e.t):bisect.bisect_right(times, e.end)]
            if window:
                e.guide_lost = sum(1 for g in window if g[3])
            ra = _rms([g[1] for g in window if g[1] is not None])
            dec = _rms([g[2] for g in window if g[2] is not None])
            if ra is not None and dec is not None:
                rms_ra, rms_dec, rms = round(ra, 2), round(dec, 2), round(math.hypot(ra, dec), 2)
        e.rms, e.rms_ra, e.rms_dec = _pick(m.get("rms"), rms), _pick(m.get("rms_ra"), rms_ra), _pick(
            m.get("rms_dec"), rms_dec)


def _match(images: list[Expected], frames: list[DbFrame]) -> set[str]:
    """Find the files of each logged image: by name, otherwise by time. Returns the identities found."""
    by_name: dict[str, list[DbFrame]] = defaultdict(list)
    by_type: dict[str, list[DbFrame]] = defaultdict(list)
    by_identity: dict[str, list[DbFrame]] = defaultdict(list)
    for f in frames:
        by_name[name_key(f.name)].append(f)
        by_identity[f.identity].append(f)
        if f.local is not None:
            by_type[f.image_type].append(f)
    for group in by_type.values():
        group.sort(key=lambda f: f.local)
    starts = {k: [f.local for f in group] for k, group in by_type.items()}
    tolerance = timedelta(seconds=TIME_MATCH_S)
    found: set[str] = set()
    for e in images:
        cands = [f for f in by_name.get(name_key(e.name), []) if f.local is None or abs(f.local - e.t) <= NAME_MATCH]
        if not cands:
            group, keys = by_type.get(e.image_type, []), starts.get(e.image_type, [])
            window = group[bisect.bisect_left(keys, e.t - tolerance):bisect.bisect_right(keys, e.t + tolerance)]
            cands = [f for f in window
                     if e.exposure is None or f.exposure is None or abs(f.exposure - e.exposure) < 0.5]
        ids = {f.identity for f in cands}
        e.candidates = sorted({f.file_id: f for i in ids for f in by_identity[i]}.values(), key=lambda f: f.file_id)
        found |= ids
    return found


def _merge(spans: list[tuple[datetime, datetime]], gap: timedelta) -> list[list[datetime]]:
    out: list[list[datetime]] = []
    for start, end in sorted(spans):
        if out and start - out[-1][1] <= gap:
            out[-1][1] = max(out[-1][1], end)
        else:
            out.append([start, end])
    return out


def _containing(sessions: list[Session], t: datetime) -> Session | None:
    return next((s for s in sessions if s.start <= t <= s.end), None)


def _gap_sessions(frames: list[DbFrame], gap: timedelta) -> list[Session]:
    out: list[Session] = []
    groups: dict[str | None, list[DbFrame]] = defaultdict(list)
    for f in frames:
        groups[f.camera].append(f)
    for camera, group in groups.items():
        current: Session | None = None
        for f in sorted(group, key=lambda x: x.local):
            end = f.local + timedelta(seconds=f.exposure or 0)
            if current and f.local - current.end <= gap:
                current.end = max(current.end, end)
                current.frames.append(f)
            else:
                current = Session(f.local, end, "gap", camera=camera, frames=[f])
                out.append(current)
    return out


def _add(session: Session, image_type: str, t: datetime, exposure: float | None, obj: str | None,
         filt: str | None) -> None:
    if image_type == "flat":
        session.flats += 1
        session.flat_filters.add(filt)
    if image_type != "light":
        return
    session.lights += 1
    session.exposure_s += exposure or 0
    target = next((x for x in session.targets if (x.object, x.filter) == (obj, filt)), None)
    if target is None:
        target = Target(obj, filt)
        session.targets.append(target)
    target.lights += 1
    target.exposure_s += exposure or 0
    target.first = min(target.first or t, t)
    target.last = max(target.last or t, t)


def _late_flats(sessions: list[Session], s: Settings) -> None:
    by_night: dict[str, list[Session]] = defaultdict(list)
    for x in sessions:
        by_night[x.night].append(x)
    for x in sessions:
        if x.lights or not x.flats or x.start.time() < s.night_starts or any(y.lights for y in by_night[x.night]):
            continue
        prev = (date.fromisoformat(x.night) - timedelta(days=1)).isoformat()
        cands = [y for y in by_night.get(prev, [])
                 if y.lights and (x.camera is None or y.camera is None or y.camera == x.camera)]
        light_filters = {t.filter for y in cands for t in y.targets}
        if cands and None not in x.flat_filters and x.flat_filters <= light_filters:
            x.night, x.late_flats = prev, True


def _weak(lights: list[Expected], w: WeakFrames) -> None:
    hfrs = [e.hfr for e in lights if e.hfr]
    stars = [e.stars for e in lights if e.stars]
    mean_hfr = sum(hfrs) / len(hfrs) if hfrs else None
    mean_stars = sum(stars) / len(stars) if stars else None
    for e in lights:
        reasons = []
        if mean_hfr and e.hfr and e.hfr > w.hfr_factor * mean_hfr:
            reasons.append("hfr")
        if e.stars is not None and ((mean_stars and e.stars < w.stars_factor * mean_stars)
                                    or (w.min_stars and e.stars < w.min_stars)):
            reasons.append("stars")
        if e.rms is not None and e.rms > w.max_rms_arcsec:
            reasons.append("guiding")
        e.weak = tuple(reasons)


def _status(e: Expected, accepted: set[str]) -> None:
    archive = [f for f in e.candidates if f.in_archive and not f.rejected]
    if archive:
        same = [f for f in archive if name_key(f.name) == name_key(e.name)]
        e.status, e.file_id = ("ok", same[0].file_id) if same else ("renamed", archive[0].file_id)
    elif any(f.rejected for f in e.candidates):
        e.status, e.file_id = "rejected", next(f.file_id for f in e.candidates if f.rejected)
    elif e.candidates:
        e.status, e.file_id = "outside", e.candidates[0].file_id
    elif "" in accepted or name_key(e.name) in accepted:
        e.status = "accepted"
    else:
        e.status = "probably_rejected" if e.weak else "missing"


def _place(t: datetime, sessions: list[Session], s: Settings) -> tuple[str, int | None]:
    night = night_of(t, s.night_starts)
    for i, x in enumerate(sessions):
        if x.start <= t <= x.end:
            return x.night, i
    same = [i for i, x in enumerate(sessions) if night_of(x.start, s.night_starts) == night]
    later = [i for i in same if sessions[i].start > t]
    if later:
        return sessions[later[0]].night, later[0]
    if same:
        return sessions[same[-1]].night, same[-1]
    return night, None


def build(logs: Logs, frames: list[DbFrame], s: Settings, accepted: dict[str, set[str]]) -> Result:
    images = sorted(logs.images, key=lambda e: e.t)
    _enrich(images, logs)
    found = _match(images, frames)

    sessions = [Session(a, b, "nina_log") for a, b in _merge(logs.sequences, s.gap)]
    loose = [(e.t, e.end) for e in images if _containing(sessions, e.t) is None]
    sessions += [Session(a, b, "nina_log") for a, b in _merge(loose, s.gap)]
    sessions.sort(key=lambda x: x.start)
    for e in images:
        session = _containing(sessions, e.t)
        session.images.append(e)  # type: ignore[union-attr]
        e.object = next((f.object for f in e.candidates if f.object), None) or s.object_key(e.object)
        e.filter = next((f.filter for f in e.candidates if f.filter), None) or s.filter_key(e.filter)

    unique: dict[str, DbFrame] = {}
    for f in sorted(frames, key=lambda f: (not f.in_archive, f.file_id)):
        if f.local is not None and f.identity not in found:
            unique.setdefault(f.identity, f)
    rest = []
    for f in unique.values():
        session = _containing(sessions, f.local)
        if session is None:
            rest.append(f)
        elif f.image_type == "light":
            session.extra += 1
    sessions += _gap_sessions(rest, s.gap)
    sessions.sort(key=lambda x: x.start)

    for x in sessions:
        x.night = night_of(x.start, s.night_starts)
        x.camera = x.camera or next((f.camera for e in x.images for f in e.candidates if f.camera), None)
        for e in x.images:
            _add(x, e.image_type, e.t, e.exposure, e.object, e.filter)
        for f in x.frames:
            _add(x, f.image_type, f.local, f.exposure, f.object, f.filter)  # type: ignore[arg-type]
    _late_flats(sessions, s)

    late_files: dict[int, str] = {}
    by_identity: dict[str, list[int]] = defaultdict(list)
    for f in frames:
        by_identity[f.identity].append(f.file_id)
    for index, x in enumerate(sessions):
        for e in x.images:
            e.night, e.session = x.night, index
        if x.late_flats:
            ids = [fid for f in x.frames for fid in by_identity[f.identity]]
            ids += [f.file_id for e in x.images for f in e.candidates]
            late_files.update({fid: x.night for fid in ids})

    per_night: dict[tuple[str, str], list[Expected]] = defaultdict(list)
    for e in images:
        per_night[(e.night, e.image_type)].append(e)
    for (night, image_type), group in per_night.items():
        for i, e in enumerate(group, 1):
            e.seq = i
        if image_type == "light":
            _weak(group, s.weak)
        for e in group:
            _status(e, accepted.get(night, set()))

    nights: dict[str, Night] = {}
    for x in sessions:
        n = nights.setdefault(x.night, Night(x.night, "session"))
        n.sessions += 1
        n.lights += x.lights
        n.exposure_s += x.exposure_s
        n.flats += x.flats
        n.extra += x.extra

    events: list[Event] = []
    for ev in sorted(logs.events, key=lambda e: e.t):
        ev.night, ev.session = _place(ev.t, sessions, s)
        if ev.session is None and ev.code in ATTEMPT_CODES:
            nights.setdefault(ev.night, Night(ev.night, "attempt"))
        events.append(ev)
    for af in logs.autofocus:
        af.night, af.session = _place(af.t, sessions, s)
        if af.session is None:
            nights.setdefault(af.night, Night(af.night, "attempt"))
    guide_by_night: dict[str, list] = defaultdict(list)
    for g in logs.guide:
        guide_by_night[night_of(g[0], s.night_starts)].append(g)
    for night, group in guide_by_night.items():
        n = nights.setdefault(night, Night(night, "attempt"))
        n.guide_frames, n.guide_lost = len(group), sum(1 for g in group if g[3])
        ra, dec = _rms([g[1] for g in group if g[1] is not None]), _rms([g[2] for g in group if g[2] is not None])
        n.rms_ra = round(ra, 2) if ra is not None else None
        n.rms_dec = round(dec, 2) if dec is not None else None
    for e in images:
        nights[e.night].expected += 1
        nights[e.night].counts[e.status] += 1
    for first, last in logs.spans:
        day = date.fromisoformat(night_of(first, s.night_starts))
        while day.isoformat() <= night_of(last, s.night_starts):
            if day.isoformat() in nights:
                nights[day.isoformat()].logs += 1
            day += timedelta(days=1)

    return Result(
        nights=[nights[k] for k in sorted(nights)],
        sessions=sessions,
        images=images,
        events=[e for e in events if e.night in nights],
        autofocus=sorted((a for a in logs.autofocus if a.night in nights), key=lambda a: a.t),
        late_flat_files=late_files,
    )
