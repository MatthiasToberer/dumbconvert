"""Exposure and contrast from a Negativicer frame's metering: the print places what was metered where the
photographer meant it to go.

A zone is a stop of print brightness around middle grey: zone V is 18 % reflectance, zone III 4.5 %,
zone VII 72 % (zone = 5 + log2(Y / 0.18), Y the linear luminance of the rendered picture).

  * Spot readings with zones (nfr.Frame.points): each spot should print in the zone it was placed in.
    Exposure moves the spots' average, Contrast their spread, like a print's time and paper grade.
    Used only when the readings agree with the scan: the spot that read brighter on the meter must be
    brighter in the scan too, else the spots do not fall on the same places (the frame is turned or
    cropped differently from the phone's picture) and nothing is changed.
  * Without usable spots, the deviation from the meter (nfr.Frame.deviation): the light averaged over the
    middle of the frame, as a reflected-light meter sees it, prints that many zones off middle grey
    (an intended dark frame stays dark). A B&W colour filter's darkening of the middle (by the reference
    picture's colours) and N+/N- development move that target too.

Each fit renders the frame, measures and corrects, a few times over: the print curves are not straight.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import engine
from .nfr import developed

RENDER_EDGE = 600          # px, long edge of the renders measured
ROUNDS = 5                 # render, measure, correct: at most this often
CLOSE_ENOUGH = 0.1         # zones: a fit this close stops early
CONTRAST_RANGE = (0.5, 2.0)
MIN_SPLIT = 0.5            # zones the readings of two spots must differ by to tell which is brighter
CENTRE = 0.6               # share of the frame's width and height measured without spots


@dataclass
class Result:
    exposure: float          # Settings.exposure, -1 .. 1
    contrast: float          # Settings.contrast
    how: str                 # what was used, for the status line
    note: str = ""           # why the spots were not used, if they were not


def zone_of(y: np.ndarray | float) -> np.ndarray | float:
    return 5.0 + np.log2(np.maximum(y, 1e-4) / 0.18)


def _luminance(rgb: np.ndarray) -> np.ndarray:
    c = rgb.astype(np.float32) / 255.0
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return lin @ np.array([0.2126, 0.7152, 0.0722], np.float32)


def _spot(y: np.ndarray, x: float, yy: float, size: float) -> float:
    h, w = y.shape
    r = max(2, int(size * min(h, w) / 2))
    cx, cy = int(round(x * (w - 1))), int(round(yy * (h - 1)))
    patch = y[max(cy - r, 0):cy + r + 1, max(cx - r, 0):cx + r + 1]
    return float(np.median(patch)) if patch.size else float(np.median(y))


def spots_in_frame(points: list, image_frame: tuple | None) -> list:
    """The spots in 0..1 of the film frame (the reference picture's imageFrame, else the whole picture);
    spots outside the frame are left out."""
    fx, fy, fw, fh = image_frame or (0.0, 0.0, 1.0, 1.0)
    out = []
    for x, y, size, wanted, got in points:
        u, v = (x - fx) / fw, (y - fy) / fh
        if 0 <= u <= 1 and 0 <= v <= 1:
            out.append((u, v, size / min(fw, fh), wanted, got))
    return out


def check_spots(spots: list, picture_landscape: bool | None, render_shape: tuple) -> str:
    """"" when the spots can be used on a render of this shape, else why not."""
    if not any(s[3] is not None for s in spots):
        return "no spot was placed in a zone"
    if picture_landscape is not None and picture_landscape != (render_shape[1] >= render_shape[0]):
        return "the frame is turned differently from the phone's picture"
    return ""


def _agree(spots: list, zones: list[float]) -> bool:
    """The spots that read brighter on the meter are brighter in the render as well."""
    for i, a in enumerate(spots):
        for j, b in enumerate(spots):
            if a[4] is not None and b[4] is not None and a[4] - b[4] >= MIN_SPLIT and zones[i] <= zones[j]:
                return False
    return True


def fit(path, st: engine.Settings, frame, picture_landscape: bool | None, render=None) -> Result | None:
    """The exposure and contrast that place the frame's metering, or None when it has none to use.
    `render(path, settings)` makes the picture measured (engine.preview by default; tests pass their own)."""
    render = render or (lambda p, s: engine.preview(p, s, RENDER_EDGE))
    trial = st.copy()
    spots = spots_in_frame(frame.points, frame.image_frame)
    img = render(path, trial)
    note = check_spots(spots, picture_landscape, img.shape) if spots else ""
    use_spots = bool(spots) and not note
    if use_spots:
        spots = [s for s in spots if s[3] is not None]
        if not _agree(spots, [float(zone_of(_spot(_luminance(img), s[0], s[1], s[2]))) for s in spots]):
            use_spots, note = False, "the spots do not fall on the same places in the scan"
        else:
            wanted = np.array([s[3] for s in spots])
            if len(set(wanted)) > 1 and any(a[4] is not None and b[4] is not None and (a[3] - b[3]) * (a[4] - b[4]) < 0
                                           for a in spots for b in spots):
                use_spots, note = False, "the zones ask for the spot that read brighter to print darker"
    if not use_spots and frame.deviation is None:
        return None

    for _ in range(ROUNDS):
        y = _luminance(img)
        if use_spots:
            got = np.array([zone_of(_spot(y, s[0], s[1], s[2])) for s in spots])
            wanted = np.array([s[3] for s in spots])
            shift = float(np.mean(wanted - got))
            slope = 1.0
            if np.ptp(wanted) > 0 and np.ptp(got) > 0.05:
                slope = float(np.polyfit(wanted, got, 1)[0])       # got = a + slope * wanted
            spread = (1.0 / slope) ** 0.8 - 1.0 if slope > 0 else 0.0     # a little short of the full step: the curves bend
            off = float(np.max(np.abs(wanted - got)))
        else:
            h, w = y.shape
            mh, mw = int(h * (1 - CENTRE) / 2), int(w * (1 - CENTRE) / 2)
            got = float(zone_of(np.mean(y[mh:h - mh, mw:w - mw])))   # a meter averages the light it sees
            target = developed(5.0 + frame.deviation + getattr(frame, "filter_shift", 0.0),
                               getattr(frame, "zone_development", 0))
            shift, spread = target - got, 0.0
            off = abs(shift)
        if off < CLOSE_ENOUGH:
            break
        trial.exposure = float(np.clip(trial.exposure + shift / engine.EXPOSURE_STOPS, -1.0, 1.0))
        trial.contrast = float(np.clip(trial.contrast * (1.0 + spread), *CONTRAST_RANGE))
        img = render(path, trial)

    if use_spots:
        how = f"{len(spots)} spot{'s' if len(spots) > 1 else ''} placed in their zones"
    else:
        how = f"metered area {frame.deviation:+.1f} stops off middle grey"
    return Result(round(trial.exposure, 3), round(trial.contrast, 3), how, note)


def development_start(push_pull: int) -> dict:
    """Starting values for a pushed or pulled roll, on top of the automatic conversion: a pushed film's
    thin shadows open up a little, a pulled film's flat negative gets a little more contrast."""
    if push_pull > 0:
        return {"shadow_tone": round(min(0.08 * push_pull, 0.24), 3)}
    if push_pull < 0:
        return {"contrast": round(1.0 + 0.05 * -push_pull, 3)}
    return {}
