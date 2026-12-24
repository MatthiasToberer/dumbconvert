"""Negativicer rolls (.nfr): reading them, pairing scans with frames, and filling in a roll.

The roll files are written here from the NFR specification's example; no real exports in the repository.
"""

import io
import json
import math
import sys
import unittest
import zipfile
from pathlib import Path

import support
from PySide6.QtWidgets import QPushButton
from support import TMP, close, close_all, idle, test_roll, window
from dumbconvert import engine, nfr

def _jpeg() -> bytes:
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtGui import QColor, QImage
    img = QImage(12, 8, QImage.Format_RGB888)
    img.fill(QColor(120, 90, 60))
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "JPG")
    return bytes(buf.data())


JPEG = _jpeg()


def roll_doc(frames: int = 4, blank: int | None = None) -> dict:
    """An NFR document like the specification's example, with `frames` frames (`blank` is skipped)."""
    lens = "1F2E3D4C-5B6A-4798-8A9B-0C1D2E3F4A5B"
    out = []
    for n in range(1, frames + 1):
        if n == blank:
            out.append({"number": n, "blank": True})
            continue
        out.append({"number": n, "takenAt": f"2026-12-12T10:{10 + n:02d}:00+01:00", "lensId": lens,
                    "aperture": 8, "shutterSeconds": 0.004, "iso": 800, "image": f"frames/{n:02d}.jpg",
                    "location": {"latitude": 48.1351, "longitude": 11.582, "name": "Viktualienmarkt, München"}, "futureField": {"x": 1}})
    return {"format": "nfr", "specVersion": "1.3", "generator": {"name": "Test", "version": "1"},
            "roll": {"id": "5B0E6F7A-2C1D-4E8B-9A3F-1D2C3B4A5E6F", "number": 42, "loadedAt": "2026-12-12T09:30:00+01:00"},
            "camera": {"name": "Yashica FX-3", "format": "135"},
            "lenses": [{"id": lens, "name": "Yashica ML 50mm f/1.9", "make": "Yashica"}],
            "film": {"brand": "Kodak", "name": "Tri-X 400", "type": "bwNegative", "boxISO": 400},
            "development": {"developer": "Rodinal", "dilution": "1+50", "pushPullStops": 1, "timeMinutes": 16,
                            "temperatureC": 20},
            "frames": out}


def write_nfr(path: Path, doc: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("roll.json", json.dumps(doc))
        for f in doc["frames"]:
            if f.get("image"):
                z.writestr(f["image"], JPEG)
        z.writestr("roll.pdf", b"unknown files are ignored")
    return path


class ReadTest(unittest.TestCase):
    def test_reads_an_nfr_package(self):
        r = nfr.read(write_nfr(TMP / "nfr" / "read.nfr", roll_doc(4, blank=2)))
        self.assertEqual(r.name, "Roll 42")
        self.assertEqual((r.camera, r.lens, r.film, r.film_iso), ("Yashica FX-3", "Yashica ML 50mm f/1.9", "Kodak Tri-X 400", 400))
        self.assertEqual(r.date, "2026-12-12")
        self.assertEqual(r.push_pull, 1)
        self.assertEqual(r.development, {"developer": "Rodinal", "process_dilution": "1+50",
                                         "process_time_seconds": 960, "process_temperature_c": 20.0})
        f1 = r.frame(1)
        self.assertEqual((f1.taken, f1.gps, f1.exposure), ("2026-12-12 10:11", "48.135100, 11.582000", "1/250s f/8 ISO 800"))
        self.assertTrue(r.frame(2).blank)
        self.assertEqual(nfr.preview(r, f1), JPEG)

    def test_compensation_sign(self):
        doc = roll_doc(1)
        doc["frames"][0]["exposureCompensationEV"] = 1
        self.assertTrue(nfr.read(write_nfr(TMP / "nfr" / "sign11.nfr", doc)).frame(1).exposure.endswith("+1 EV"))
        doc.update(specVersion="1.0", generator={"name": "Negativicer", "version": "1.1.3"})   # wrote it the other way round
        self.assertTrue(nfr.read(write_nfr(TMP / "nfr" / "sign10.nfr", doc)).frame(1).exposure.endswith("-1 EV"))

    def test_reads_plain_json(self):
        path = TMP / "nfr" / "plain.nfr.json"
        path.write_text(json.dumps(roll_doc(2)))
        self.assertEqual(len(nfr.read(path).frames), 2)

    def test_refuses_another_major_version(self):
        doc = roll_doc(1)
        doc["specVersion"] = "2.0"
        with self.assertRaises(nfr.UnsupportedVersion):
            nfr.read(write_nfr(TMP / "nfr" / "v2.nfr", doc))

    def test_refuses_other_json(self):
        path = TMP / "nfr" / "other.nfr.json"
        path.write_text(json.dumps({"format": "something"}))
        with self.assertRaises(ValueError):
            nfr.read(path)

    def test_reads_the_older_negativicer_export(self):
        doc = {"format": "negativicer-roll", "camera": {"name": "Yashica FX-3"}, "lens": {"name": "Yashica ML"},
               "film": {"brand": "AgfaPhoto", "name": "APX400", "boxISO": 400, "stockType": "bw"},
               "frameImages": {"1": "frames/01.jpg"},
               "roll": {"rollNumber": 2, "startedAt": "2026-11-15T12:40:00Z", "exposures": [
                   {"frameNumber": 1, "apertureLabel": "16", "shutterSeconds": 0.004, "iso": 400,
                    "timestamp": "2026-11-15T12:49:32Z", "gpsLatitude": 48.39, "gpsLongitude": 9.98}]}}
        path = TMP / "nfr" / "Rolle-2.negativicer"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("Rolle-2/roll.json", json.dumps(doc))
            z.writestr("Rolle-2/frames/01.jpg", JPEG)
        r = nfr.read(path)
        self.assertEqual((r.name, r.camera, r.film), ("Roll 2", "Yashica FX-3", "AgfaPhoto APX400"))
        self.assertEqual(r.frame(1).exposure, "1/250s f/16 ISO 400")
        self.assertEqual(nfr.preview(r, r.frame(1)), JPEG)
        self.assertEqual(nfr.match_stock(r, engine.film_stocks()), "other-bw")   # not in the catalogue


class StockTest(unittest.TestCase):
    def stock(self, brand, name, iso, kind="bw"):
        r = nfr.Roll(path=Path("x"), name="", film_brand=brand, film_name=name, film_iso=iso, film_type=kind)
        return nfr.match_stock(r, engine.film_stocks())

    def test_names_as_apps_write_them(self):
        self.assertEqual(self.stock("Kodak", "Tri-X 400", 400), "film-tri-x-400")
        self.assertEqual(self.stock("Kodak", "Tri-X", 400), "film-tri-x-400")
        self.assertEqual(self.stock("Ilford", "HP5+", 400), "film-hp5-400")
        self.assertEqual(self.stock("Kodak", "Portra 400", 400, "color"), "film-portra-400")

    def test_unknown_film_takes_other_of_its_kind(self):
        self.assertEqual(self.stock("Nobody", "Mystery 200", 200, "color"), "other-color")
        self.assertEqual(self.stock("Nobody", "Mystery 200", 200, "slide"), "")


class MatchTest(unittest.TestCase):
    roll = nfr.read(write_nfr(TMP / "nfr" / "match.nfr", roll_doc(6, blank=3)))

    def test_by_number_in_the_file_name(self):
        scans = ["flatfile.ARW", "roll2_00001.ARW", "roll2_00002.ARW", "roll2_00004.ARW"]
        self.assertEqual(nfr.resolve_mode(scans, self.roll), "number")
        self.assertEqual(nfr.match(scans, self.roll), [0, 1, 2, 4])
        self.assertEqual(nfr.match(scans, self.roll, "number", 1), [0, 2, 3, 5])

    def test_in_order_skips_blank_frames_and_sorts_naturally(self):
        scans = ["DSC_0102.ARW", "DSC_0010.ARW", "DSC_0011.ARW", "DSC_0100.ARW"]   # camera counters
        self.assertEqual(nfr.resolve_mode(scans, self.roll), "order")
        self.assertEqual(nfr.match(scans, self.roll), [5, 1, 2, 4])
        self.assertEqual(nfr.match(scans, self.roll, "order", 1), [6, 2, 4, 5])
        self.assertEqual(nfr.match(scans, self.roll, "reverse"), [1, 5, 4, 2])


    def test_a_frame_that_is_not_on_the_film_is_skipped(self):
        scans = [f"scan{i}.tif" for i in range(1, 6)]
        roll = nfr.read(write_nfr(TMP / "nfr" / "skip.nfr", roll_doc(6)))
        for mode in ("number", "order"):
            self.assertEqual(nfr.match(scans, roll, mode, skipped={1}), [2, 3, 4, 5, 6])
            self.assertEqual(nfr.match(scans, roll, mode, skipped={3, 4}), [1, 2, 5, 6, 0])
            self.assertEqual(nfr.match(scans, roll, mode, 1, skipped={3}), [2, 4, 5, 6, 0])
        self.assertEqual(nfr.match(scans, roll, "reverse", skipped={6}), [1, 2, 3, 4, 5][::-1])

    def test_a_scan_that_was_not_logged_gets_a_blank(self):
        scans = [f"scan{i}.tif" for i in range(1, 6)]
        roll = nfr.read(write_nfr(TMP / "nfr" / "blank.nfr", roll_doc(6)))
        for mode in ("number", "order"):
            self.assertEqual(nfr.match(scans, roll, mode, unlogged={"scan2.tif"}), [1, 0, 2, 3, 4])
            self.assertEqual(nfr.match(scans, roll, mode, skipped={1}, unlogged={"scan1.tif", "scan3.tif"}), [0, 2, 0, 3, 4])


class MeteringTest(unittest.TestCase):
    """metering.fit on a made-up print: left half zone 4, right half zone 6 at the default settings;
    Exposure moves every zone (2 stops at its end), Contrast spreads them around zone V."""

    @staticmethod
    def render(_path, st):
        import numpy as np
        zones = np.full((40, 60), 4.0)
        zones[:, 30:] = 6.0
        zones = 5 + (zones - 5) * st.contrast + engine.EXPOSURE_STOPS * st.exposure
        y = 0.18 * 2 ** (zones - 5)
        c = np.where(y <= 0.0031308, 12.92 * y, 1.055 * np.clip(y, 0, 1) ** (1 / 2.4) - 0.055)
        return np.repeat((np.clip(c, 0, 1) * 255).round().astype(np.uint8)[..., None], 3, axis=2)

    def frame(self, **kw):
        return nfr.Frame(number=1, **kw)

    def test_deviation_from_the_meter_prints_that_far_off_middle_grey(self):
        from dumbconvert import metering
        r = metering.fit("x", engine.Settings(), self.frame(deviation=-1.0), None, self.render)
        y = metering._luminance(self.render("x", engine.Settings(exposure=r.exposure, contrast=r.contrast)))
        h, w = y.shape
        self.assertAlmostEqual(float(metering.zone_of(y[8:32, 12:48].mean())), 4.0, delta=0.15)
        self.assertEqual(r.contrast, 1.0)

    def test_spots_print_in_their_zones(self):
        from dumbconvert import metering
        spots = [(0.25, 0.5, 0.1, 3.5, 4.0), (0.75, 0.5, 0.1, 6.5, 6.0)]   # wanted 3.5 and 6.5: more contrast
        r = metering.fit("x", engine.Settings(), self.frame(points=spots), True, self.render)
        self.assertEqual(r.note, "")
        self.assertAlmostEqual(r.contrast, 1.5, delta=0.1)
        self.assertAlmostEqual(r.exposure, 0.0, delta=0.05)

    def test_spots_that_do_not_fit_the_scan_are_not_used(self):
        from dumbconvert import metering
        crossed = [(0.25, 0.5, 0.1, 3, 6.0), (0.75, 0.5, 0.1, 7, 4.0)]    # the meter's brighter spot is darker here
        r = metering.fit("x", engine.Settings(), self.frame(points=crossed, deviation=0.0), True, self.render)
        self.assertIn("same places", r.note)
        self.assertIn("metered area", r.how)
        turned = [(0.25, 0.5, 0.1, 3, 4.0), (0.75, 0.5, 0.1, 7, 6.0)]
        r = metering.fit("x", engine.Settings(), self.frame(points=turned, deviation=0.0), False, self.render)
        self.assertIn("turned", r.note)
        inverted = [(0.25, 0.5, 0.1, 7, 4.0), (0.75, 0.5, 0.1, 3, 6.0)]
        r = metering.fit("x", engine.Settings(), self.frame(points=inverted), True, self.render)
        self.assertIsNone(r)                                                   # no deviation to fall back on

    def test_nfr_spots_know_the_zone_they_got(self):
        r = nfr.read(write_nfr(TMP / "nfr" / "spots.nfr", roll_doc(1)))
        self.assertIsNone(r.frame(1).deviation)                                # no reading in this document
        doc = roll_doc(1)
        doc["frames"][0]["metering"] = {"ev100": 9.0, "points": [{"ev100": 7.0, "zone": 3, "x": 0.3, "y": 0.6},
                                                                  {"ev100": 11.0, "zone": 7, "x": 0.7, "y": 0.2}]}
        doc["frames"][0]["shutterSeconds"] = 1 / 125
        doc["frames"][0]["aperture"] = 8
        doc["frames"][0]["iso"] = 400                  # set EV at ISO 400: log2(64 * 125) = 12.97; reading 9 + 2 = 11
        f = nfr.read(write_nfr(TMP / "nfr" / "spots2.nfr", doc)).frame(1)
        self.assertAlmostEqual(f.deviation, -1.97, places=2)
        self.assertEqual([(p[3], p[4]) for p in f.points], [(3.0, 1.03), (7.0, 5.03)])   # 5 + (7 + 2) - 12.97

    def test_a_measured_shutter_gives_its_real_time(self):
        doc = roll_doc(1)
        doc["frames"][0].update(shutterSeconds=1 / 250, aperture=8, iso=400, metering={"ev100": 12.0})
        doc["camera"]["shutterMeasurements"] = [{"nominalSeconds": 1 / 250, "measuredSeconds": [1 / 180, 1 / 180]}]
        f = nfr.read(write_nfr(TMP / "nfr" / "shutter.nfr", doc)).frame(1)
        self.assertAlmostEqual(f.shutter_measured, 1 / 180)
        self.assertAlmostEqual(f.deviation, 14 - math.log2(64 * 180), places=2)   # set EV from 1/180, not 1/250
        doc["lenses"][0]["shutterMeasurements"] = [{"nominalSeconds": 1 / 250, "measuredSeconds": [1 / 300]}]
        f = nfr.read(write_nfr(TMP / "nfr" / "leaf.nfr", doc)).frame(1)
        self.assertAlmostEqual(f.shutter_measured, 1 / 300)                      # the lens's leaf shutter wins
        doc["frames"][0]["shutterSeconds"] = 1 / 60
        self.assertIsNone(nfr.read(write_nfr(TMP / "nfr" / "unmeasured.nfr", doc)).frame(1).shutter_measured)

    def test_zone_development_moves_the_highlights(self):
        self.assertEqual(nfr.developed(7, 1), 8)
        self.assertEqual(nfr.developed(7, -1), 6)
        self.assertEqual(nfr.developed(3, 2), 3)
        doc = roll_doc(1)
        doc["development"]["zoneDevelopment"] = 1
        doc["frames"][0].update(shutterSeconds=1 / 125, aperture=8, iso=400,
                                metering={"ev100": 9.0, "points": [{"ev100": 11.0, "zone": 7, "x": 0.7, "y": 0.2}]})
        f = nfr.read(write_nfr(TMP / "nfr" / "nplus.nfr", doc)).frame(1)
        self.assertEqual(f.zone_development, 1)
        self.assertEqual(f.points[0][4], round(nfr.developed(5.03, 1), 2))

    def test_a_colour_filter_darkens_its_opposite_colour_on_bw(self):
        from PIL import Image
        self.assertIsNotNone(nfr.filter_colour("Hoya Red R25A"))
        self.assertIsNone(nfr.filter_colour("ND1000"))
        img = Image.new("RGB", (100, 100), (90, 140, 230))                   # blue sky above
        img.paste((128, 128, 128), (0, 50, 100, 100))                       # grey street below
        buf = io.BytesIO()
        img.save(buf, "JPEG")
        doc = roll_doc(1)
        doc["filters"] = [{"id": "AAAAAAAA-AAAA-4AAA-8AAA-AAAAAAAAAAAA", "name": "Red 25", "factorEV": 3}]
        doc["frames"][0].update(filterIds=["AAAAAAAA-AAAA-4AAA-8AAA-AAAAAAAAAAAA"], shutterSeconds=1 / 125,
                                aperture=8, iso=400, metering={"ev100": 9.0, "points": [
                                    {"ev100": 12.0, "zone": 6, "x": 0.5, "y": 0.2}, {"ev100": 11.0, "zone": 5, "x": 0.5, "y": 0.8}]})
        path = TMP / "nfr" / "red.nfr"
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("roll.json", json.dumps(doc))
            z.writestr("frames/01.jpg", buf.getvalue())
        f = nfr.read(path).frame(1)
        self.assertEqual(f.filters, ["Red 25"])
        sky, street = f.points[0][4], f.points[1][4]
        self.assertLess(sky, street)                   # read a stop brighter, but the red filter darkens the sky ~1.4 stops more
        self.assertLess(f.filter_shift, 0)
        doc["film"]["type"] = "colorNegative"          # a colour film: only the factor
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("roll.json", json.dumps(doc))
            z.writestr("frames/01.jpg", buf.getvalue())
        self.assertEqual(nfr.read(path).frame(1).filter_shift, 0.0)

    def test_pushed_and_pulled_rolls_start_from_their_own_values(self):
        from dumbconvert import metering
        self.assertEqual(metering.development_start(2), {"shadow_tone": 0.16})
        self.assertEqual(metering.development_start(-1), {"contrast": 1.05})
        self.assertEqual(metering.development_start(0), {})


class DialogTest(unittest.TestCase):
    def test_shift_and_a_pick_by_hand(self):
        from dumbconvert.nfr_dialog import NfrDialog
        roll = nfr.read(write_nfr(TMP / "nfr" / "dialog.nfr", roll_doc(5)))
        dlg = NfrDialog(None, roll, [(f"scan{i}.tif", None) for i in range(1, 5)])
        self.assertEqual(list(dlg.mapping().values()), [1, 2, 3, 4])
        self.assertEqual(dlg.state()["stock_id"], "film-tri-x-400")
        dlg.offset.setValue(1)
        self.assertEqual(list(dlg.mapping().values()), [2, 3, 4, 5])
        dlg.combos[0].setCurrentIndex(dlg.combos[0].findData(0))
        dlg._picked(0)
        self.assertEqual(dlg.mapping()["scan1.tif"], 0)
        self.assertEqual(dlg.state()["chosen"], {"scan1.tif": 0})
        again = NfrDialog(None, roll, [(f"scan{i}.tif", None) for i in range(1, 5)], dlg.state())
        self.assertEqual(list(again.mapping().values()), [0, 3, 4, 5])
        dlg.deleteLater()
        again.deleteLater()

    def test_skip_a_frame_and_insert_a_blank(self):
        from dumbconvert.nfr_dialog import NfrDialog
        roll = nfr.read(write_nfr(TMP / "nfr" / "differ.nfr", roll_doc(5)))
        scans = [(f"scan{i}.tif", None) for i in range(1, 5)]
        dlg = NfrDialog(None, roll, scans)
        self.assertIn("Without a scan: #5", dlg.count.text())
        dlg.skips[0].click()                                    # frame 1 is not on the film
        self.assertEqual(list(dlg.mapping().values()), [2, 3, 4, 5])
        self.assertEqual((dlg.table.rowCount(), dlg._rows), (5, [1, 2, 3, 4]))
        self.assertIn("Not on the film", dlg.table.item(0, 4).text())
        self.assertFalse(dlg.table.cellWidget(1, 3).pixmap().isNull())      # each picture in the row of its scan
        dlg.blanks[1].click()                                   # scan 2 was not logged
        self.assertEqual(list(dlg.mapping().values()), [2, 0, 3, 4])
        self.assertFalse(dlg.combos[1].isEnabled())
        again = NfrDialog(None, roll, scans, json.loads(json.dumps(dlg.state())))       # kept with the roll
        self.assertEqual(list(again.mapping().values()), [2, 0, 3, 4])
        dlg.offset.setValue(1)                                  # what is on the film stays as it was said
        self.assertEqual(list(dlg.mapping().values()), [3, 0, 4, 5])
        dlg.offset.setValue(0)
        dlg.blanks[1].click()
        dlg.table.cellWidget(0, 2).findChildren(QPushButton)[0].click()      # Use again
        support.pump(0.1)
        self.assertEqual(list(dlg.mapping().values()), [1, 2, 3, 4])
        self.assertEqual((dlg.table.rowCount(), dlg.state()["skipped"], dlg.state()["unlogged"]), (4, [], []))
        dlg.deleteLater()
        again.deleteLater()

    def test_scan_pictures_come_in_while_open(self):
        from PySide6.QtGui import QPixmap
        from dumbconvert.nfr_dialog import NfrDialog
        roll = nfr.read(write_nfr(TMP / "nfr" / "pictures.nfr", roll_doc(2)))
        pix = QPixmap(30, 20)
        dlg = NfrDialog(None, roll, [("a1.tif", lambda: pix), ("a2.tif", lambda: None)])
        support.pump(0.2)
        self.assertFalse(dlg.table.cellWidget(0, 0).pixmap().isNull())
        self.assertEqual(dlg.table.cellWidget(1, 0).text(), "–")
        dlg.deleteLater()


class AppTest(unittest.TestCase):
    def tearDown(self):
        close(self.win)
        close_all()

    def test_a_roll_takes_the_film_gear_dates_and_exposures(self):
        self.win = win = window()
        win.add_rolls([test_roll(4)])
        idle(win)
        g = win.group
        g.camera = "Typed by hand"
        g.photos[0].exif["capture_date"] = "2020-01-01"
        roll = nfr.read(write_nfr(TMP / "nfr" / "app.nfr", roll_doc(4, blank=4)))
        names = [p.path.name for p in g.photos]
        state = {"mode": "auto", "offset": 0, "chosen": {}, "stock_id": "film-tri-x-400",
                 "parts": ["film", "gear", "when", "exposure", "development"], "replace": False,  # no metering: no renders
                 "mapping": dict(zip(names, nfr.match(names, roll)))}
        win.apply_nfr(g, roll, state)
        self.assertEqual(g.stock_id, "film-tri-x-400")
        self.assertEqual((g.camera, g.lens, g.date, g.push_pull), ("Typed by hand", "Yashica ML 50mm f/1.9", "2026-12-12", 1))
        first, second, last = g.photos[0], g.photos[1], g.photos[3]
        self.assertEqual(first.exif["capture_date"], "2020-01-01")                 # typed by hand: kept
        self.assertEqual(second.exif["capture_date"], "2026-12-12 10:12")
        self.assertEqual(second.exif["exposure"], "1/250s f/8 ISO 800")
        self.assertEqual(last.exif["nfr_frame"], 4)
        self.assertNotIn("exposure", last.exif)                                    # a blank frame
        self.assertTrue(last.exif["nfr_blank"])
        self.assertEqual(second.settings.shadow_tone, 0.08)                         # pushed one stop
        self.assertEqual(last.settings.shadow_tone, 0.0)
        meta = engine.metadata_from_exif(win.exif_fields(second))
        self.assertEqual((meta.exposure_override, meta.developer, meta.process_time_seconds, meta.push_pull),
                         ("1/250s f/8 ISO 800", "Rodinal", 960, 1))
        self.assertEqual(meta.film_stock_id, "film-tri-x-400")

        win.go_to_frame(1)
        support.pump(0.3)
        self.assertTrue(win.nfr_panel.isVisibleTo(win))                            # the phone's picture of #2
        self.assertIn("#2", win.nfr_title.text())
        self.assertFalse(win.nfr_picture.pixmap().isNull())
        self.assertEqual(g.location, "48.135100, 11.582000")                       # the roll's place: its first frame's
        self.assertEqual((g.location_label, second.exif["gps_label"]), ("Viktualienmarkt, München",) * 2)
        win.nfr_btn.setChecked(False)
        self.assertFalse(win.nfr_body.isVisibleTo(win))                            # folds like Refine
        win.nfr_btn.setChecked(True)

        state.update(replace=True, mapping={n: 0 for n in names})                  # paired with nothing now
        win.apply_nfr(g, roll, state)
        self.assertNotIn("exposure", second.exif)                                  # taken back
        self.assertEqual(second.settings.shadow_tone, 0.0)
        self.assertEqual(g.camera, "Yashica FX-3")
        self.assertFalse(win.nfr_panel.isVisibleTo(win))                           # paired with no frame: no notes

        data = win._session()
        self.assertEqual(data["groups"][0]["nfr"]["path"], str(roll.path))

    def test_a_scan_that_was_not_logged_is_still_part_of_the_roll(self):
        self.win = win = window()
        win.add_rolls([test_roll(3, name="Missed roll")])
        idle(win)
        g = win.group
        roll = nfr.read(write_nfr(TMP / "nfr" / "missed.nfr", roll_doc(3)))
        names = [p.path.name for p in g.photos]
        differ = {"skipped": [1], "unlogged": [names[1]]}
        win.apply_nfr(g, roll, {"mode": "auto", "offset": 0, "chosen": {}, **differ, "stock_id": "", "replace": False,
                                "parts": ["gear", "when", "exposure", "development"],
                                "mapping": dict(zip(names, nfr.match(names, roll, **differ)))})
        self.assertEqual([p.exif.get("nfr_frame") for p in g.photos], [2, None, 3])
        self.assertNotIn("exposure", g.photos[1].exif)
        self.assertEqual([p.settings.shadow_tone for p in g.photos], [0.08] * 3)      # the whole film was pushed
        self.assertEqual((g.nfr["skipped"], g.nfr["unlogged"]), ([1], [names[1]]))    # for the next time

    def test_a_roll_file_in_the_folder_opens_the_import(self):
        folder = TMP / "rolls" / "with-nfr"
        if not folder.exists():
            for i in range(2):
                support.negative(folder / f"frame{i + 1:02d}.tif")
            write_nfr(folder / "roll.nfr", roll_doc(2))
        self.win = win = window()
        seen = []
        win.import_nfr = lambda g, path=None, rename=False: seen.append((g, path, rename))
        win.add_rolls([folder])
        support.pump(0.3)
        self.assertEqual(seen, [(win.group, folder / "roll.nfr", True)])


if __name__ == "__main__":
    sys.exit(unittest.main())
