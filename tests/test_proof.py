"""Proof sheets: what NFR 1.2 says about negatives, the sheet's layout and files, and the window's way to them."""

import io
import json
import sys
import unittest
import zipfile

import support
from support import TMP, close, close_all, idle, test_roll, window
from test_nfr import JPEG, roll_doc
from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QImage

from dumbconvert import engine, nfr, proof


def image(w: int, h: int, colour: str = "#884422") -> QImage:
    img = QImage(w, h, QImage.Format_RGB32)
    img.fill(QColor(colour))
    return img


def negative_jpeg() -> bytes:
    """Upside down on purpose: its top half is red."""
    from PIL import Image
    img = Image.new("RGB", (60, 40), (0, 0, 255))
    img.paste((255, 0, 0), (0, 0, 60, 20))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=95)
    return buf.getvalue()


def write_roll(name: str, frames: int = 2):
    doc = roll_doc(frames)
    doc["specVersion"] = "1.2"
    doc["roll"]["photographer"] = {"name": "Erika Mustermann", "contact": "example.com"}
    doc["film"]["edgePrint"] = "KODAK 400TX"
    doc["frames"][0].update(negative={"image": "negatives/01.jpg", "turnsLeft": 2, "edgeNumber": "14"},
                            print={"description": "Fibre 30 × 40", "edition": "3 of 10"}, title="Rain <b>", notes="A note")
    del doc["frames"][1]["location"]
    doc["frames"][1]["place"] = "Ulm"
    path = TMP / "proof" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("roll.json", json.dumps(doc))
        z.writestr("negatives/01.jpg", negative_jpeg())
        for f in doc["frames"]:
            z.writestr(f["image"], JPEG)
    return path


class ReadTest(unittest.TestCase):
    def test_negative_print_and_photographer(self):
        roll = nfr.read(write_roll("read.nfr"))
        f, second = roll.frames
        self.assertEqual((roll.photographer, roll.contact, roll.edge_print), ("Erika Mustermann", "example.com", "KODAK 400TX"))
        self.assertEqual((f.edge_number, f.negative_turns, f.print, f.edition, f.notes), ("14", 2, "Fibre 30 × 40", "3 of 10", "A note"))
        self.assertEqual((f.place, second.place), ("Viktualienmarkt, München", "Ulm"))
        up = proof.upright(nfr.negative(roll, f), f.negative_turns)
        self.assertEqual((up.width(), up.height()), (60, 40))
        self.assertGreater(up.pixelColor(30, 5).blue(), 200)                    # turned: blue is on top now
        self.assertIsNone(proof.upright(nfr.negative(roll, second)))            # no negative: no picture

    def test_a_quarter_turn_goes_left(self):
        up = proof.upright(negative_jpeg(), 1)
        self.assertEqual((up.width(), up.height()), (40, 60))
        self.assertGreater(up.pixelColor(5, 30).red(), 200)                     # the top went to the left side

    def test_older_files_have_none_of_it(self):
        path = TMP / "proof" / "old.nfr.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({**roll_doc(1), "specVersion": "1.1"}))
        roll = nfr.read(path)
        self.assertEqual((roll.photographer, roll.frames[0].negative, roll.frames[0].edition), ("", "", ""))
        self.assertIsNone(nfr.negative(roll, roll.frames[0]))


class SheetTest(unittest.TestCase):
    def sheet(self, picture=(300, 200), **kw):
        values = {k: f"{label} of this frame, a rather long text that has to be cut" for k, label in proof.FIELDS.items()}
        return proof.Proof(picture=image(*picture), negative=image(330, 200, "#ddaa66"), phone=image(400, 300, "#336699"),
                           values=values, title="Title", print="Print", edition="1 of 1", buyer="Buyer", note="Word " * 200, **kw)

    def test_nothing_overlaps_or_leaves_its_box(self):
        for w, h in ((300, 200), (200, 300), (200, 200), (650, 240)):
            for small in ([image(330, 200)], [image(330, 200), image(300, 400)], [image(200, 330), image(400, 300)]):
                for box in (QRectF(48, 48, 984, 900), QRectF(48, 150, 984, 1300)):
                    big, places = proof.arrange(box, image(w, h), small, 16)
                    rects = [big, *places]
                    self.assertEqual(len(places), len(small))
                    for i, r in enumerate(rects):
                        self.assertTrue(box.adjusted(-1, -1, 1, 1).contains(r), (w, h, r))
                        for other in rects[i + 1:]:
                            self.assertFalse(r.adjusted(1, 1, -1, -1).intersects(other), (w, h, r, other))
                    self.assertGreater(big.width() * big.height(), max(r.width() * r.height() for r in places))

    def test_graphic_sizes(self):
        for fmt, (w, h) in proof.FORMATS.items():
            for data in (True, False):
                o = proof.ProofOptions(format=fmt, data=data)
                out = proof.write(self.sheet(), o, TMP / "proof" / "graphic.jpg")
                img = QImage(str(out))
                self.assertEqual((img.width(), img.height()), (w * proof.SCALE, h * proof.SCALE))

    def test_certificate_is_a_pdf_of_two_a4_pages(self):
        out = proof.write(self.sheet((200, 300)), proof.ProofOptions(kind="certificate"), TMP / "proof" / "certificate.pdf")
        data = out.read_bytes()
        self.assertTrue(data.startswith(b"%PDF"))
        self.assertEqual(data.count(b"/Type /Page\n"), 2)
        self.assertEqual(len(proof.pages(self.sheet(), proof.ProofOptions(kind="certificate"), 0.2)), 2)

    def test_a_bw_negative_is_shown_in_neutral_grey(self):
        def spread(img):
            """The largest difference between red, green and blue anywhere in the picture."""
            colours = [img.pixelColor(x, y) for x in range(0, img.width(), 7) for y in range(0, img.height(), 7)]
            return max(max(c.red(), c.green(), c.blue()) - min(c.red(), c.green(), c.blue()) for c in colours)
        for source in (proof.LIGHT_TABLE, proof.SCAN):
            for mono in (True, False):
                sheet = self.sheet(source=source, mono=mono)
                sheet.negative, sheet.phone = image(330, 200, "#5560c0"), None      # on a blue light table
                sheet.picture = image(300, 200, "#808080")
                for kind in proof.KINDS:
                    shown = proof.pages(sheet, proof.ProofOptions(kind=kind), 0.5)[-1]
                    (self.assertLess if mono else self.assertGreater)(spread(shown), 40, (source, kind))
                self.assertGreater(spread(sheet.negative), 40)                      # the photo itself is kept as it was

    def test_only_what_is_chosen_and_known(self):
        sheet = self.sheet()
        sheet.values = {"camera": "FX-3", "gps": "48, 11", "lens": ""}
        self.assertEqual(proof.rows(sheet, ["camera", "lens"]), [("Camera", "FX-3")])
        self.assertNotIn("gps", proof.ProofOptions().certificate_fields)        # where exactly: only when asked for


class AppTest(unittest.TestCase):
    def tearDown(self):
        close(self.win)
        close_all()

    def test_from_the_roll_file_to_the_finished_sheet(self):
        from dumbconvert.proof_dialog import ProofDialog
        self.win = win = window()
        win.add_rolls([test_roll(2)])
        idle(win)
        g = win.group
        roll = nfr.read(write_roll("app.nfr"))
        names = [p.path.name for p in g.photos]
        win.apply_nfr(g, roll, {"mode": "auto", "offset": 0, "chosen": {}, "stock_id": "film-tri-x-400", "replace": False,
                                "parts": ["film", "gear", "when", "exposure", "development"],
                                "mapping": dict(zip(names, (1, 2)))})
        idle(win)
        win.go_to_frame(0)
        support.pump(0.3)
        self.assertTrue(win.nfr_negative.isVisibleTo(win))
        self.assertIn("KODAK 400TX, No. 14", win.nfr_notes.text())
        self.assertIn("Rain &lt;b&gt;", win.nfr_notes.text())                    # the roll's text, not markup

        p = g.photos[0]
        sheet, light_table, _roll = win._proof_parts(p)
        self.assertEqual((sheet.title, sheet.print, sheet.edition, sheet.note), ("Rain <b>", "Fibre 30 × 40", "3 of 10", "A note"))
        self.assertEqual(sheet.values["edge"], "KODAK 400TX, No. 14")
        self.assertTrue(sheet.mono)                                              # Tri-X
        self.assertEqual(sheet.values["place"], "Viktualienmarkt, München")
        self.assertIn("Rodinal 1+50, 16 min, 20 °C, push +1", sheet.values["development"])

        dest = TMP / "proof" / "out"

        def go(kind, source):
            def answer(dlg):
                dlg.kind.setCurrentIndex(dlg.kind.findData(kind))
                dlg.negative.setCurrentIndex(dlg.negative.findData(source))
                dlg.name.setText("Changed")
                dlg.buyer.setText("Secret buyer")
                dlg.dest.setText(str(dest))
                dlg.reveal.setChecked(False)
                dlg.redraw()
                self.assertFalse(dlg.preview.pixmap().isNull())
                return True
            real, ProofDialog.exec = ProofDialog.exec, answer
            try:
                win.open_proof(p)
            finally:
                ProofDialog.exec = real
            for _ in range(600):
                if not win._proofs:
                    break
                support.pump(0.1)
            self.assertFalse(win._proofs)
        go("graphic", proof.LIGHT_TABLE)
        stem = p.path.stem
        written = sorted(f.name for f in dest.iterdir())
        self.assertEqual(written, sorted([f"{stem} negative.jpg", f"{stem} proof sheet.jpg", f"{stem}.jpg"]))
        self.assertEqual(QImage(str(dest / f"{stem} negative.jpg")).width(), 60)         # the roll file's photo
        self.assertEqual(p.exif["proof"]["title"], "Changed")                           # kept for the next sheet
        self.assertNotIn("Secret", json.dumps(win._session()))
        go("certificate", proof.SCAN)
        self.assertTrue((dest / f"{stem} certificate.pdf").read_bytes().startswith(b"%PDF"))
        self.assertGreater(QImage(str(dest / f"{stem} negative (2).jpg")).width(), 1000)  # the scan before conversion

    def test_a_frame_without_a_roll_file_uses_its_scan(self):
        self.win = win = window()
        win.add_rolls([test_roll(2)])
        idle(win)
        sheet, light_table, roll = win._proof_parts(win.group.photos[1])
        self.assertIsNone(light_table)
        self.assertIsNone(roll)
        self.assertIsNone(sheet.phone)
        self.assertIn("frame 2", sheet.values["frame"])
        self.assertIsInstance(engine.negative_preview(win.group.photos[1].path, win.group.photos[1].settings, 300).shape[0], int)


if __name__ == "__main__":
    sys.exit(unittest.main())
