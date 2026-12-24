"""Negativicer rolls: the notes a light-meter app kept while the film was shot.

Reads NFR 1.x (Negative Film Roll, https://github.com/MatthiasToberer/nfr-format): a zip with
`roll.json` at its root, a reference picture and since 1.2 a photo of the developed negative per frame,
or a plain `.nfr.json`. Also reads the
older `.negativicer` zip of the Negativicer app. No Qt here: the dialog is in nfr_dialog.py.

How a roll's scans pair with its frames (`match`):
  * "number": a scan's file name ends in its frame number (roll2_00007.ARW is frame 7).
  * "order": the numbered scans, sorted by name, take the frames in turn; blank frames are skipped.
  * "reverse": the same, the last scan first (a roll scanned from its end).
  * "auto": "number" when every numbered scan names a frame of the roll, else "order".
`offset` moves every scan that many frames on (a leader or a test shot scanned first).
Where film and log differ, the rest moves up: `skipped` frames are in the log but not on the film (shot
before the film was wound on far enough), `unlogged` scans are on the film but not in the log.
"""

import io
import json
import math
import re
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

EXTENSIONS = (".nfr", ".nfr.json", ".negativicer")
MODES = ("auto", "number", "order", "reverse")
_NFR_MAJOR = "1"
_TRAILING_NUMBER = re.compile(r"(\d+)$")
_NFR_TYPES = {"bwnegative": "bw", "colornegative": "color", "colorslide": "slide", "bwslide": "slide"}


class UnsupportedVersion(ValueError):
    """An NFR file of a major version this reader does not know."""


@dataclass
class Frame:
    number: int
    blank: bool = False
    taken: str = ""           # "YYYY-MM-DD HH:MM", the time on the clock where it was taken
    gps: str = ""             # "lat, lon"
    place: str = ""           # its name, when the app noted one ("Viktualienmarkt, München")
    lens: str = ""            # the frame's own lens, when it names one
    exposure: str = ""        # "1/250s f/8 ISO 800"
    image: str = ""           # reference picture, a member of the zip
    title: str = ""
    notes: str = ""
    negative: str = ""        # photo of the developed negative, a member of the zip: as it is, not inverted (NFR 1.2)
    negative_turns: int = 0   # quarter turns to the left that put it upright
    edge_number: str = ""     # the number printed on the film's edge there
    print: str = ""           # the print made of it ("Fibre-based 30 × 40 cm")
    edition: str = ""         # "3 of 10"
    deviation: float | None = None   # stops the film got over (+) or under (-) what the meter read, on purpose
    # spot readings: (x, y, size, zone wanted or None, zone it got on the film or None); x, y, size 0..1 of the picture
    points: list = field(default_factory=list)
    image_frame: tuple | None = None  # (x, y, w, h): the part of the reference picture the film frame covers
    shutter_measured: float | None = None   # seconds the shutter really gave, when the camera's or lens's was measured
    filters: list = field(default_factory=list)   # the filters' names
    zone_development: int = 0         # the roll's Zone System development: 1 for N+1, -1 for N-1
    filter_shift: float = 0.0         # stops a B&W colour filter darkens (-) the metered middle beyond its factor

    def summary(self) -> str:
        if self.blank:
            return "blank"
        return "  ·  ".join(x for x in (self.taken, self.exposure, self.title) if x)


@dataclass
class Roll:
    path: Path
    name: str
    camera: str = ""
    lens: str = ""
    film_brand: str = ""
    film_name: str = ""
    film_iso: int | None = None
    film_type: str = ""       # "bw", "color", "slide" or ""
    edge_print: str = ""      # the film's name as printed on its edge (NFR 1.2)
    photographer: str = ""
    contact: str = ""
    date: str = ""            # "YYYY-MM-DD": when the roll was loaded or its first frame taken
    push_pull: int = 0        # whole stops, -3 .. +3
    development: dict = field(default_factory=dict)   # developer, process_dilution, process_time_seconds, process_temperature_c
    frames: list[Frame] = field(default_factory=list)

    @property
    def film(self) -> str:
        return f"{self.film_brand} {self.film_name}".strip()

    def frame(self, number: int) -> Frame | None:
        return next((f for f in self.frames if f.number == number), None)

    def summary(self) -> str:
        n = len(self.frames)
        return "  ·  ".join(x for x in (self.name, self.camera, self.film, f"{n} frame{'s' if n != 1 else ''}") if x)


# ----- reading ---------------------------------------------------------------
def is_roll_file(path: Path) -> bool:
    return path.is_file() and path.name.lower().endswith(EXTENSIONS) and not path.name.startswith(".")


def find(folder: Path) -> Path | None:
    """The one roll file in a scan folder or, when it has none, in the folder above it."""
    for d in (folder, folder.parent):
        try:
            found = sorted(p for p in d.iterdir() if is_roll_file(p))
        except OSError:
            continue
        if len(found) == 1:
            return found[0]
        if found:
            return None                    # several: the user picks one
    return None


def _document(path: Path) -> tuple[dict, str]:
    """The parsed `roll.json` (of the zip, at its root or in one top folder) and the roll's file name."""
    name = path.name
    for suffix in EXTENSIONS + (".json",):
        if name.lower().endswith(suffix):
            name = name[: -len(suffix)]
            break
    if not zipfile.is_zipfile(path):
        return json.loads(path.read_bytes()), name
    with zipfile.ZipFile(path) as z:
        members = [n for n in z.namelist() if n.rsplit("/", 1)[-1] == "roll.json"]
        if not members:
            raise ValueError("no roll.json in the file")
        member = min(members, key=lambda n: n.count("/"))
        return json.loads(z.read(member)), name


def read(path: Path) -> Roll:
    """Raises OSError or ValueError (UnsupportedVersion for an NFR major version other than 1)."""
    path = Path(path)
    data, name = _document(path)
    if not isinstance(data, dict):
        raise ValueError("not a Negativicer roll")
    if data.get("format") == "nfr":
        return _from_nfr(path, data, name)
    if data.get("format") == "negativicer-roll" and isinstance(data.get("roll"), dict):
        return _from_negativicer(path, data, name)
    raise ValueError("not a Negativicer roll")


def preview(roll: Roll, frame: Frame) -> bytes | None:
    """The frame's reference picture (JPEG), or None."""
    return _read_member(roll.path, frame.image)


def negative(roll: Roll, frame: Frame) -> bytes | None:
    """The photo of the frame's developed negative (JPEG), not turned upright yet, or None."""
    return _read_member(roll.path, frame.negative)


def _read_member(path: Path, image: str) -> bytes | None:
    if not image or not zipfile.is_zipfile(path):
        return None
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            member = next((n for n in names if n == image or n.endswith("/" + image)), None)
            return z.read(member) if member else None
    except (OSError, zipfile.BadZipFile, KeyError):
        return None


def _local_time(text: str) -> str:
    """ "2026-12-12T10:14:22+01:00" -> "2026-12-12 10:14": the clock where it was taken; UTC ("Z")
    is read as this computer's time zone."""
    try:
        t = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return ""
    if t.tzinfo is not None and t.utcoffset().total_seconds() == 0 and str(text).endswith("Z"):
        t = t.astimezone()
    return t.strftime("%Y-%m-%d %H:%M")


def _gps(lat, lon) -> str:
    try:
        return f"{float(lat):.6f}, {float(lon):.6f}" if lat is not None and lon is not None else ""
    except (TypeError, ValueError):
        return ""


def _shutter(seconds) -> str:
    try:
        s = float(seconds or 0)
    except (TypeError, ValueError):
        return ""
    if s <= 0:
        return ""
    return f"1/{round(1 / s)}s" if s < 1 else f"{s:g}s"


def _exposure(shutter_seconds, aperture, iso, comp) -> str:
    parts = [_shutter(shutter_seconds)]
    if aperture not in (None, "", "-", 0):
        try:
            parts.append(f"f/{float(aperture):g}")
        except (TypeError, ValueError):
            parts.append(f"f/{aperture}")
    if iso:
        parts.append(f"ISO {int(float(iso))}")
    if comp:
        parts.append(f"{float(comp):+g} EV")
    return " ".join(p for p in parts if p)


def _lens_name(lens: dict) -> str:
    name = str(lens.get("name") or "").strip()
    make = str(lens.get("make") or "").strip()
    return f"{make} {name}" if make and not name.lower().startswith(make.lower()) else name


def _push(value) -> int:
    try:
        return max(-3, min(3, round(float(value or 0))))
    except (TypeError, ValueError):
        return 0


def _development(developer, dilution, minutes, temperature) -> dict:
    d = {"developer": str(developer or "").strip(), "process_dilution": str(dilution or "").strip()}
    try:
        if minutes:
            d["process_time_seconds"] = round(float(minutes) * 60)
        if temperature is not None:
            d["process_temperature_c"] = float(temperature)
    except (TypeError, ValueError):
        pass
    return {k: v for k, v in d.items() if v not in ("", None)}


def _num(v) -> float | None:
    try:
        return float(v) if v is not None and v != "" else None
    except (TypeError, ValueError):
        return None


def _set_ev(aperture, seconds) -> float | None:
    """The EV the camera was set to, at the film's ISO."""
    n, t = _num(aperture), _num(seconds)
    return math.log2(n * n / t) if n and t and n > 0 and t > 0 else None


def _reciprocity_seconds(seconds: float, reciprocity: dict) -> float:
    """The time the film actually saw, for a long exposure given more time for reciprocity failure
    (Schwarzschild: set = threshold * (metered / threshold) ** exponent)."""
    thr, p = _num(reciprocity.get("thresholdSeconds")), _num(reciprocity.get("exponent"))
    if thr and p and p > 0 and seconds > thr:
        return thr * (seconds / thr) ** (1 / p)
    return seconds


def _shutter_table(*measurements) -> dict:
    """Marked speed -> the mean of what was measured, from camera and lens shutterMeasurements (later wins)."""
    table = {}
    for ms in measurements:
        for m in ms or ():
            if not isinstance(m, dict):
                continue
            nominal = _num(m.get("nominalSeconds"))
            got = [v for v in (_num(x) for x in m.get("measuredSeconds") or ()) if v and v > 0]
            if nominal and nominal > 0 and got:
                table[nominal] = sum(got) / len(got)
    return table


def _measured_seconds(seconds: float, table: dict) -> float | None:
    """What the shutter really gave at the marked `seconds`, when that speed was measured (within 5 %)."""
    near = min(table, key=lambda n: abs(math.log(n / seconds)), default=None)
    return table[near] if near and abs(math.log(near / seconds)) < 0.05 else None


def developed(zone: float, n: int) -> float:
    """Where a zone lands with N+n development: the shadows stay, the highlights move a zone per N at
    zone VII (Zone System: N+1 makes VII a VIII)."""
    return zone if not n or zone <= 3 else 3 + (zone - 3) * (1 + 0.25 * n)


# B&W colour filters: what each passes of red, green and blue light (relative), found by name
_FILTER_COLOURS = (
    (("yellow", "gelb", "jaune", "amarillo", "y2", "y48", "#8", "k2"), (1.0, 0.95, 0.35)),
    (("orange", "naranja", "o56", "#21", "#16"), (1.0, 0.55, 0.08)),
    (("red", "rot", "rouge", "rojo", "r60", "#25", "#29"), (1.0, 0.12, 0.02)),
    (("green", "grün", "gruen", "vert", "verde", "x1", "#11", "#58"), (0.35, 1.0, 0.35)),
    (("blue", "blau", "bleu", "azul", "#47", "#80"), (0.3, 0.6, 1.0)),
)
_PAN = (0.3, 0.45, 0.25)          # a panchromatic film's sensitivity to red, green and blue, roughly


def filter_colour(name: str) -> tuple | None:
    words = re.findall(r"#?[a-zäöüé0-9]+", name.lower())
    for keys, passes in _FILTER_COLOURS:
        if any(w in keys for w in words):
            return passes
    return None


def _filter_stops(rgb, passes) -> float:
    """Stops a colour filter darkens light of this colour (linear r, g, b) beyond what it takes from grey."""
    seen = sum(w * c for w, c in zip(_PAN, rgb))
    through = sum(w * t * c for w, t, c in zip(_PAN, passes, rgb))
    grey = sum(w * t for w, t in zip(_PAN, passes)) / sum(_PAN)
    if seen <= 1e-6 or through <= 1e-6:
        return 0.0
    return max(-3.0, min(3.0, math.log2(through / seen / grey)))


def _picture(data: bytes | None):
    """The reference picture as linear RGB (numpy, 0..1), or None."""
    if not data:
        return None
    try:
        import numpy as np
        from PIL import Image
        img = Image.open(io.BytesIO(data)).convert("RGB")
        img.thumbnail((400, 400))
        c = np.asarray(img, np.float32) / 255.0
        return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    except (OSError, ValueError, ImportError):
        return None


def _mean_rgb(pic, x0: float, y0: float, x1: float, y1: float):
    h, w, _ = pic.shape
    patch = pic[max(int(y0 * h), 0):max(int(y1 * h), int(y0 * h) + 1), max(int(x0 * w), 0):max(int(x1 * w), int(x0 * w) + 1)]
    return tuple(float(v) for v in patch.reshape(-1, 3).mean(axis=0)) if patch.size else None


def _points(points, size_key: str, ev_at_iso, set_ev: float | None, got_at=None) -> list:
    """`ev_at_iso(point)`: the point's reading at the film's ISO. The zone it got is 5 plus how much
    brighter it read than the exposure set (one zone per stop); `got_at(zone, x, y)` corrects it for
    the development and a colour filter."""
    out = []
    for pt in points or ():
        if not isinstance(pt, dict):
            continue
        x, y = _num(pt.get("x")), _num(pt.get("y"))
        if x is None or y is None or not (0 <= x <= 1 and 0 <= y <= 1):
            continue
        ev = ev_at_iso(pt)
        got = 5 + ev - set_ev if ev is not None and set_ev is not None else None
        if got is not None and got_at:
            got = got_at(got, x, y)
        got = round(got, 2) if got is not None else None
        out.append((x, y, _num(pt.get(size_key)) or 0.03, _num(pt.get("zone")), got))
    return out


def _from_nfr(path: Path, data: dict, name: str) -> Roll:
    version = str(data.get("specVersion") or "")
    if version.split(".")[0] != _NFR_MAJOR:
        raise UnsupportedVersion(f"NFR version {version or '?'} is not supported")
    roll = data.get("roll") if isinstance(data.get("roll"), dict) else {}
    owner = roll.get("photographer") if isinstance(roll.get("photographer"), dict) else {}
    camera = data.get("camera") if isinstance(data.get("camera"), dict) else {}
    film = data.get("film") if isinstance(data.get("film"), dict) else {}
    dev = data.get("development") if isinstance(data.get("development"), dict) else {}
    lenses = {str(x.get("id")): x for x in data.get("lenses") or () if isinstance(x, dict)}
    filters = {str(x.get("id")): x for x in data.get("filters") or () if isinstance(x, dict)}
    zone_dev = round(_num(dev.get("zoneDevelopment")) or 0)
    bw = _NFR_TYPES.get(str(film.get("type") or "").lower()) == "bw"
    reciprocity = film.get("reciprocity") if isinstance(film.get("reciprocity"), dict) else {}
    # NFR 1.1 defines the compensation's sign (+ = more light); Negativicer wrote 1.0 files the other way round
    generator = data.get("generator") if isinstance(data.get("generator"), dict) else {}
    comp_sign = -1 if version == "1.0" and str(generator.get("name") or "") == "Negativicer" else 1
    frames = []
    for f in data.get("frames") or ():
        if not isinstance(f, dict) or f.get("number") is None:
            continue
        loc = f.get("location") if isinstance(f.get("location"), dict) else {}
        neg = f.get("negative") if isinstance(f.get("negative"), dict) else {}
        made = f.get("print") if isinstance(f.get("print"), dict) else {}
        lens = lenses.get(str(f.get("lensId") or ""), {})
        metering = f.get("metering") if isinstance(f.get("metering"), dict) else {}
        iso = _num(f.get("iso"))
        seconds = _num(f.get("shutterSeconds"))
        # a measured shutter: the time it really gave (a leaf shutter in the lens before the camera's)
        measured = _measured_seconds(seconds, _shutter_table(camera.get("shutterMeasurements"),
                                                             lens.get("shutterMeasurements"))) if seconds else None
        set_ev = _set_ev(f.get("aperture"), _reciprocity_seconds(measured or seconds, reciprocity)) if seconds else None
        used = [filters[str(i)] for i in f.get("filterIds") or () if str(i) in filters]
        if set_ev is not None:
            set_ev += sum(_num(x.get("factorEV")) or 0.0 for x in used)   # a filter takes light away
        to_iso = (lambda pt, iso=iso: _num(pt.get("ev100")) + math.log2(iso / 100)
                  if iso and _num(pt.get("ev100")) is not None else None)
        # a colour filter on B&W film darkens its complementary colours: by the reference picture's colours
        colours = [c for c in (filter_colour(str(x.get("name") or "")) for x in used) if c] if bw else []
        pic = _picture(_read_member(path, str(f.get("image") or ""))) if colours and not f.get("blank") else None
        frame_box = _image_frame(f.get("imageFrame")) or (0.0, 0.0, 1.0, 1.0)

        def shift_at(x0, y0, x1, y1, pic=pic, colours=colours):
            rgb = _mean_rgb(pic, x0, y0, x1, y1) if pic is not None else None
            return sum(_filter_stops(rgb, c) for c in colours) if rgb else 0.0

        def got_at(zone, x, y, size=0.03, shift_at=shift_at):
            return developed(zone + shift_at(x - size, y - size, x + size, y + size), zone_dev)

        fx, fy, fw, fh = frame_box
        m = (1 - 0.6) / 2                              # the middle a meter averages (metering.CENTRE)
        centre_shift = shift_at(fx + fw * m, fy + fh * m, fx + fw * (1 - m), fy + fh * (1 - m))
        frames.append(Frame(
            number=int(f["number"]), blank=bool(f.get("blank")),
            taken=_local_time(f["takenAt"]) if f.get("takenAt") else "",
            gps=_gps(loc.get("latitude"), loc.get("longitude")),
            place=str(loc.get("name") or f.get("place") or "").strip(),
            lens=_lens_name(lens) if lens else "",
            exposure="" if f.get("blank") else _exposure(f.get("shutterSeconds"), f.get("aperture"), f.get("iso"),
                                                         comp_sign * (_num(f.get("exposureCompensationEV")) or 0)),
            image=str(f.get("image") or ""), title=str(f.get("title") or "").strip(),
            notes=str(f.get("notes") or "").strip(),
            negative=str(neg.get("image") or ""), negative_turns=round(_num(neg.get("turnsLeft")) or 0) % 4,
            edge_number=str(neg.get("edgeNumber") or "").strip(),
            print=str(made.get("description") or "").strip(), edition=str(made.get("edition") or "").strip(),
            deviation=None if f.get("blank") else _deviation(to_iso(metering), set_ev),
            points=[] if f.get("blank") else _points(metering.get("points"), "size", to_iso, set_ev, got_at),
            image_frame=_image_frame(f.get("imageFrame")),
            shutter_measured=measured, filters=[str(x.get("name") or "").strip() for x in used if x.get("name")],
            zone_development=zone_dev, filter_shift=round(centre_shift, 2)))
    frames.sort(key=lambda f: f.number)
    first_lens = next((fr.lens for fr in frames if fr.lens), "")
    title = str(roll.get("title") or "").strip()
    started = roll.get("loadedAt") or next((f.get("takenAt") for f in data.get("frames") or () if isinstance(f, dict) and f.get("takenAt")), "")
    camera_name = str(camera.get("name") or "").strip() or " ".join(str(camera.get(k) or "") for k in ("make", "model")).strip()
    return Roll(
        path=path, name=title or (f"Roll {roll['number']}" if roll.get("number") else name),
        camera=camera_name, lens=first_lens,
        film_brand=str(film.get("brand") or "").strip(), film_name=str(film.get("name") or "").strip(),
        film_iso=int(film["boxISO"]) if film.get("boxISO") else None,
        film_type=_NFR_TYPES.get(str(film.get("type") or "").lower(), ""),
        edge_print=str(film.get("edgePrint") or "").strip(),
        photographer=str(owner.get("name") or "").strip(), contact=str(owner.get("contact") or "").strip(),
        date=_local_time(started)[:10] if started else "",
        push_pull=_push(dev.get("pushPullStops")),
        development=_development(dev.get("developer"), dev.get("dilution"), dev.get("timeMinutes"), dev.get("temperatureC")),
        frames=frames)


def _deviation(reading: float | None, set_ev: float | None) -> float | None:
    """Stops the film got over (+) or under (-) the meter's reading: the reading against what was set,
    filters and the long exposure's reciprocity taken into account. None without a reading."""
    return round(reading - set_ev, 2) if reading is not None and set_ev is not None else None


def _image_frame(v) -> tuple | None:
    if not isinstance(v, dict):
        return None
    r = tuple(_num(v.get(k)) for k in ("x", "y", "width", "height"))
    return r if all(x is not None for x in r) and r[2] > 0 and r[3] > 0 else None


def _from_negativicer(path: Path, data: dict, name: str) -> Roll:
    """The Negativicer app's own export before NFR."""
    roll = data["roll"]
    camera = data.get("camera") if isinstance(data.get("camera"), dict) else {}
    lens = data.get("lens") if isinstance(data.get("lens"), dict) else {}
    film = data.get("film") if isinstance(data.get("film"), dict) else {}
    dev = roll.get("development") if isinstance(roll.get("development"), dict) else {}
    images = data.get("frameImages") if isinstance(data.get("frameImages"), dict) else {}
    frames = []
    for e in roll.get("exposures") or ():
        if not isinstance(e, dict) or e.get("frameNumber") is None:
            continue
        n = int(e["frameNumber"])
        frames.append(Frame(
            number=n, taken=_local_time(e["timestamp"]) if e.get("timestamp") else "",
            gps=_gps(e.get("gpsLatitude"), e.get("gpsLongitude")),
            lens=str(e.get("lensName") or "").strip(),
            exposure=_exposure(e.get("shutterSeconds"), e.get("apertureLabel"), e.get("iso"), -(_num(e.get("compensationEV")) or 0)),
            image=str(images.get(str(n)) or ""),
            deviation=_deviation(_num(e.get("measuredEVAtISO")), _set_ev(e.get("apertureLabel"), e.get("shutterSeconds"))),
            points=_points(e.get("meteringPoints"), "spotSize", lambda pt: _num(pt.get("evAtISO")),
                           _set_ev(e.get("apertureLabel"), e.get("shutterSeconds")))))
    frames.sort(key=lambda f: f.number)
    started = roll.get("startedAt") or next((f.taken for f in frames if f.taken), "")
    number = roll.get("rollNumber")
    return Roll(
        path=path, name=str(roll.get("title") or "").strip() or (f"Roll {number}" if number else name),
        camera=str(camera.get("name") or roll.get("cameraNameSnapshot") or "").strip(),
        lens=str(lens.get("name") or "").strip(),
        film_brand=str(film.get("brand") or "").strip(), film_name=str(film.get("name") or "").strip(),
        film_iso=int(film["boxISO"]) if film.get("boxISO") else None,
        film_type={"bw": "bw", "color": "color", "c41": "color", "slide": "slide", "e6": "slide"}.get(
            str(film.get("stockType") or "").lower(), ""),
        date=(_local_time(started)[:10] if "T" in str(started) else str(started)[:10]) if started else "",
        push_pull=_push(dev.get("pushPull")),
        development=_development(dev.get("developer"), dev.get("dilution"), dev.get("minutes"), dev.get("temperatureC")),
        frames=frames)


# ----- film stock ------------------------------------------------------------
def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(text or "").lower().replace("+", "plus"))


def match_stock(roll: Roll, stocks: list[dict]) -> str:
    """The catalogue id of the roll's film: the same maker and name (the speed in the name may be
    left out), else "Other B&W / colour negative" by its type, else ""."""
    brand, iso = _norm(roll.film_brand), roll.film_iso
    want = _norm(roll.film_name)
    if iso:
        want = want.removesuffix(str(iso)) or want
    if want:
        for s in stocks:
            maker = _norm(s.get("manufacturer", ""))
            if not maker or (brand and maker not in brand and brand not in maker):
                continue
            if iso and s.get("iso") and int(s["iso"]) != iso:
                continue
            names = [s.get("stockName", ""), s.get("displayName", "")]
            names += re.findall(r"formerly ([^)]+)", s.get("displayName", ""))
            for n in names:
                n = _norm(n).removeprefix(maker)
                if iso:
                    n = n.removesuffix(str(iso)) or n
                if n == want:
                    return s["id"]
    other = {"bw": "other-bw", "color": "other-color"}.get(roll.film_type, "")
    return other if any(s["id"] == other for s in stocks) else ""


# ----- scans and frames ------------------------------------------------------
def frame_number(name: str) -> int | None:
    """The number a scan's file name ends in (roll2_00007.ARW: 7), or None."""
    m = _TRAILING_NUMBER.search(Path(name).stem)
    return int(m.group(1)) if m and int(m.group(1)) else None


def natural_key(name: str):
    """bw_neg_2 before bw_neg_10."""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", name)]


def resolve_mode(scans: list[str], roll: Roll) -> str:
    numbers = [n for n in map(frame_number, scans) if n is not None]
    have = {f.number for f in roll.frames}
    return "number" if numbers and len(set(numbers)) == len(numbers) and set(numbers) <= have else "order"


def match(scans: list[str], roll: Roll, mode: str = "auto", offset: int = 0, skipped=(), unlogged=()) -> list[int]:
    """For each scan (by file name, in the roll's order) the number of its frame, 0 for none.
    `skipped`: frame numbers no scan gets; `unlogged`: file names of scans that get no frame."""
    if mode == "auto":
        mode = resolve_mode(scans, roll)
    have = {f.number for f in roll.frames}
    if mode == "number":
        gaps = [n for n in map(frame_number, unlogged) if n is not None]

        def frame_of(scan: str) -> int:
            n = frame_number(scan)
            if n is None or scan in unlogged:
                return 0
            n += offset - sum(gap < n for gap in gaps)
            for s in sorted(skipped):
                n += s <= n
            return n if n in have else 0
        return [frame_of(s) for s in scans]
    numbered = sorted((i for i, s in enumerate(scans) if frame_number(s) is not None), key=lambda i: natural_key(scans[i]))
    if mode == "reverse":
        numbered.reverse()
    numbered = [i for i in numbered if scans[i] not in unlogged]
    frames = [f.number for f in roll.frames if not f.blank and f.number not in skipped]
    out = [0] * len(scans)
    for k, i in enumerate(numbered):
        if 0 <= k + offset < len(frames):
            out[i] = frames[k + offset]
    return out
