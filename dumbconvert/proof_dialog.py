"""The proof sheet window: what goes on the sheet at the left, how it will look at the right."""

from dataclasses import replace

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QImage, QPainter, QPixmap
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QFormLayout, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QVBoxLayout, QWidget)

from . import proof
from .exif_panel import ChevronCombo

PREVIEW = 520        # the preview's side, px


def _combo(items: dict, current) -> ChevronCombo:
    box = ChevronCombo()
    for key, label in items.items():
        box.addItem(label, key)
    box.setCurrentIndex(max(box.findData(current), 0))
    return box


class ProofDialog(QDialog):
    """`sheet`: small pictures and the details known so far. `light_table`: the negative from the roll file,
    or None; `scan`: the scan before conversion, or None until `set_scan` brings it."""

    def __init__(self, parent, frame: str, sheet: proof.Proof, light_table: QImage | None, scan: QImage | None,
                 options: proof.ProofOptions, dest: str, file_manager: str):
        super().__init__(parent)
        self.setWindowTitle("Proof Sheet")
        self.sheet, self.light_table, self.scan = sheet, light_table, scan
        self.start = options
        form = QFormLayout()
        form.setVerticalSpacing(9)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        what = QLabel(frame)
        what.setObjectName("hint")
        form.addRow("Frame", what)
        self.kind = _combo(proof.KINDS, options.kind)
        form.addRow("Make", self.kind)
        self.format = _combo({"4:5": "4:5, a post", "1:1": "1:1, square", "9:16": "9:16, a story"}, options.format)
        form.addRow("Format", self.format)
        self.dark = _combo({True: "Dark", False: "Light"}, options.dark)
        form.addRow("Background", self.dark)
        kinds = {proof.LIGHT_TABLE: "Photo from the Negativicer roll"} if light_table else {}
        self.negative = _combo({**kinds, proof.SCAN: "The scan before conversion"}, options.negative)
        form.addRow("Negative", self.negative)

        def line(text: str, example: str = "") -> QLineEdit:
            e = QLineEdit(text)
            e.setPlaceholderText(example)
            e.textChanged.connect(self._changed)
            return e
        self.name = line(sheet.title)
        form.addRow("Title", self.name)
        self.place = line(sheet.values.get("place", ""))
        form.addRow("Place", self.place)
        self.print = line(sheet.print, "e.g. Fibre-based 30 × 40 cm")
        self.edition = line(sheet.edition, "e.g. 3 of 10")
        self.buyer = line("", "Name of the buyer; not remembered")
        self.note = line(sheet.note)
        self.certificate_only = [self.print, self.edition, self.buyer, self.note]
        for label, w in zip(("Print", "Edition", "Made for", "Note"), self.certificate_only):
            form.addRow(label, w)
        self.photographer = line(options.photographer)
        form.addRow("Photographer", self.photographer)
        self.contact = line(options.contact, "e.g. a web page")
        form.addRow("Contact", self.contact)
        self.form = form

        self.phone = QCheckBox("Show the phone's picture")
        self.phone.setChecked(options.phone and sheet.phone is not None)
        self.phone.setEnabled(sheet.phone is not None)
        self.data = QCheckBox("With data")
        self.data.setChecked(options.data)
        checks = QHBoxLayout()
        checks.addWidget(self.phone)
        checks.addWidget(self.data)
        checks.addStretch(1)
        form.addRow("", checks)

        self.picked = {"graphic": set(options.graphic_fields), "certificate": set(options.certificate_fields)}
        self.fields_box = QWidget()
        grid = QGridLayout(self.fields_box)
        grid.setContentsMargins(0, 0, 0, 0)
        self.fields: dict[str, QCheckBox] = {}
        for i, (key, label) in enumerate(proof.FIELDS.items()):
            c = QCheckBox(label)
            c.setToolTip(sheet.values.get(key) or "Not known for this frame: left out")
            c.toggled.connect(lambda on, key=key: self._pick(key, on))
            self.fields[key] = c
            grid.addWidget(c, i // 3, i % 3)
        form.addRow("Data", self.fields_box)

        dest_row = QHBoxLayout()
        self.dest = QLineEdit(dest)
        choose = QPushButton("Choose…")
        choose.clicked.connect(self._choose_dest)
        dest_row.addWidget(self.dest, 1)
        dest_row.addWidget(choose)
        form.addRow("Save to", dest_row)
        self.files = QCheckBox("Also save the finished picture and the negative as files")
        self.files.setToolTip("The picture as the Export window is set, the negative as a JPEG")
        self.files.setChecked(options.files)
        form.addRow("", self.files)
        self.reveal = QCheckBox(f"Show in {file_manager} when done")
        self.reveal.setChecked(options.reveal)
        form.addRow("", self.reveal)

        self.preview = QLabel()
        self.preview.setFixedSize(PREVIEW, PREVIEW)
        self.preview.setAlignment(Qt.AlignCenter)
        cancel, go = QPushButton("Cancel"), QPushButton("Make Proof Sheet")
        cancel.clicked.connect(self.reject)
        go.clicked.connect(self.accept)
        go.setObjectName("primary")
        go.setDefault(True)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(cancel)
        buttons.addWidget(go)
        left = QVBoxLayout()
        left.addLayout(form)
        left.addStretch(1)
        left.addLayout(buttons)
        lay = QHBoxLayout(self)
        lay.setSpacing(20)
        lay.addLayout(left, 1)
        lay.addWidget(self.preview)

        self.timer = QTimer(self)             # typing redraws once it pauses
        self.timer.setSingleShot(True)
        self.timer.setInterval(120)
        self.timer.timeout.connect(self.redraw)
        for c in (self.kind, self.format, self.dark, self.negative):
            c.currentIndexChanged.connect(self._changed)
        self.phone.toggled.connect(self._changed)
        self.data.toggled.connect(self._changed)
        self._kind_shown = ""
        self._changed()
        self.redraw()

    def _pick(self, key: str, on: bool):
        (self.picked[self.kind.currentData()].add if on else self.picked[self.kind.currentData()].discard)(key)
        self._changed()

    def _changed(self, *_):
        kind = self.kind.currentData()
        if kind != self._kind_shown:          # each kind has its own fields
            self._kind_shown = kind
            for w in self.certificate_only:
                self.form.setRowVisible(w, kind == "certificate")
            for w in (self.format, self.dark):
                self.form.setRowVisible(w, kind == "graphic")
            self.data.setVisible(kind == "graphic")
            for key, c in self.fields.items():
                c.blockSignals(True)
                c.setChecked(key in self.picked[kind])
                c.blockSignals(False)
        self.fields_box.setEnabled(kind == "certificate" or self.data.isChecked())
        self.timer.start()

    def _choose_dest(self):
        folder = QFileDialog.getExistingDirectory(self, "Save the proof sheet to", self.dest.text())
        if folder:
            self.dest.setText(folder)

    def set_scan(self, img: QImage | None):
        """The scan before conversion was read (it can take a moment)."""
        self.scan = img
        self._changed()

    def redraw(self):
        o, sheet = self.options(), self.filled()
        size = proof.FORMATS[o.format] if o.kind == "graphic" else (proof.A4[0] * 2 + 40, proof.A4[1])
        dpr = self.devicePixelRatioF()
        scale = PREVIEW * dpr / max(size)
        images = proof.pages(sheet, o, scale)
        gap = round(40 * scale) if len(images) > 1 else 0
        pix = QPixmap(sum(i.width() for i in images) + gap, images[0].height())
        pix.fill(Qt.transparent)
        p, x = QPainter(pix), 0
        for img in images:
            p.drawImage(x, 0, img)
            x += img.width() + gap
        p.end()
        pix.setDevicePixelRatio(dpr)
        self.preview.setPixmap(pix)

    def filled(self) -> proof.Proof:
        """The sheet with what is typed, on the small pictures."""
        source = self.negative.currentData()
        neg = self.light_table if source == proof.LIGHT_TABLE else self.scan
        if neg is None:                       # still being read
            neg = QImage(300, 200, QImage.Format_RGB32)
            neg.fill(Qt.gray)
        text = lambda e: e.text().strip()  # noqa: E731
        return replace(self.sheet, negative=neg, source=source, title=text(self.name), print=text(self.print),
                       edition=text(self.edition), buyer=text(self.buyer), note=text(self.note),
                       values={**self.sheet.values, "place": text(self.place)})

    def options(self) -> proof.ProofOptions:
        has = lambda kind: [k for k in proof.FIELDS if k in self.picked[kind]]  # noqa: E731
        return proof.ProofOptions(
            kind=self.kind.currentData(), format=self.format.currentData(), data=self.data.isChecked(),
            dark=bool(self.dark.currentData()),
            # a choice this frame does not offer keeps its last value for the next frame
            phone=self.phone.isChecked() if self.phone.isEnabled() else self.start.phone,
            negative=self.negative.currentData() if self.light_table else self.start.negative,
            graphic_fields=has("graphic"), certificate_fields=has("certificate"),
            photographer=self.photographer.text().strip(), contact=self.contact.text().strip(),
            files=self.files.isChecked(), reveal=self.reveal.isChecked())
