"""The Negativicer import window: which scan is which frame of the roll, and what to take from it.

Each scan of the roll is a row: its picture, its file name, the frame it is paired with (a menu) and
that frame's reference picture and notes. The pairing comes from nfr.match (Order and Shift above
the list); a frame picked in a row's menu wins until Order or Shift change.
"""

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QCompleter, QDialog, QDialogButtonBox,
                               QHBoxLayout, QHeaderView, QLabel, QSpinBox, QTableWidget, QTableWidgetItem,
                               QVBoxLayout)

from . import engine, nfr
from .exif_panel import ChevronCombo

THUMB = QSize(84, 56)
ORDERS = [("auto", "Automatic"), ("number", "Number in the file name"), ("order", "File names in order"),
          ("reverse", "File names, last first")]
# (key, label): what the import may fill in
PARTS = [("film", "Film stock"), ("gear", "Camera and lens"), ("when", "Date and place"),
         ("exposure", "Exposure of each frame"), ("development", "Development"),
         ("metering", "Print as metered")]


def _scaled(pix: QPixmap | None) -> QPixmap | None:
    return pix.scaled(THUMB, Qt.KeepAspectRatio, Qt.SmoothTransformation) if pix and not pix.isNull() else None


class NfrDialog(QDialog):
    def __init__(self, parent, roll: nfr.Roll, scans: list[tuple[str, object]], state: dict | None = None):
        """scans: (file name, picture) per frame of the DumbConvert roll, in its order; the picture is a
        QPixmap, None, or a function that makes one (called one row at a time while the window is open).
        state: a previous import's choices (mode, offset, chosen, stock_id, parts, replace)."""
        super().__init__(parent)
        state = state or {}
        self.roll, self.names = roll, [s[0] for s in scans]
        self.chosen: dict[str, int] = dict(state.get("chosen") or {})    # file name -> frame picked by hand
        self.setWindowTitle("Negativicer Roll")
        self.resize(980, 720)
        lay = QVBoxLayout(self)
        lay.setSpacing(10)

        title = QLabel(roll.summary())
        title.setObjectName("exifTitle")
        src = QLabel(f"{roll.path.name}  ·  {len(scans)} scan{'s' if len(scans) != 1 else ''} in this roll")
        src.setObjectName("hint")
        lay.addWidget(title)
        lay.addWidget(src)

        top = QHBoxLayout()
        self.order = ChevronCombo()
        for key, text in ORDERS:
            self.order.addItem(text, key)
        self.order.setCurrentIndex(max(self.order.findData(state.get("mode", "auto")), 0))
        self.order.setToolTip("How scans find their frame: by the number their file name ends in, or one after the other")
        self.offset = QSpinBox()
        self.offset.setRange(-20, 20)
        self.offset.setValue(int(state.get("offset", 0)))
        self.offset.setToolTip("Move every scan this many frames on, e.g. +1 when frame 1 was not scanned")
        self.stock = ChevronCombo()
        self.stock.setEditable(True)
        self.stock.setInsertPolicy(QComboBox.NoInsert)
        self.stock.completer().setFilterMode(Qt.MatchContains)
        self.stock.completer().setCompletionMode(QCompleter.PopupCompletion)
        self.stock.addItem("Keep the roll's film stock", "")
        for d in engine.film_stocks():
            self.stock.addItem(d["displayName"], d["id"])
        found = state.get("stock_id", nfr.match_stock(roll, engine.film_stocks()))
        self.stock.setCurrentIndex(max(self.stock.findData(found), 0))
        self.stock.setMinimumContentsLength(22)
        for text, w in (("Order", self.order), ("Shift", self.offset), (f"Film ({roll.film or 'not named'})", self.stock)):
            lab = QLabel(text)
            lab.setObjectName("hint")
            top.addWidget(lab)
            top.addWidget(w)
            top.addSpacing(12)
        top.addStretch(1)
        lay.addLayout(top)

        self.table = QTableWidget(len(scans), 5)
        self.table.setHorizontalHeaderLabels(["Scan", "File", "Frame", "Negativicer", "Notes"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionMode(QAbstractItemView.NoSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setIconSize(THUMB)
        h = self.table.horizontalHeader()
        for col, mode in enumerate((QHeaderView.Fixed, QHeaderView.ResizeToContents, QHeaderView.ResizeToContents,
                                    QHeaderView.Fixed, QHeaderView.Stretch)):
            h.setSectionResizeMode(col, mode)
        self.table.setColumnWidth(0, THUMB.width() + 12)
        self.table.setColumnWidth(3, THUMB.width() + 12)
        self.table.verticalHeader().setDefaultSectionSize(THUMB.height() + 10)
        self._previews: dict[int, QPixmap | None] = {}
        self.combos: list[QComboBox] = []
        self._waiting: list[tuple[int, object]] = []         # rows whose scan picture is still to make
        for r, (name, pix) in enumerate(scans):
            scan = QLabel("–")
            scan.setAlignment(Qt.AlignCenter)
            self.table.setCellWidget(r, 0, scan)
            if callable(pix):
                self._waiting.append((r, pix))
            elif (pix := _scaled(pix)) is not None:
                scan.setPixmap(pix)
            self.table.setItem(r, 1, QTableWidgetItem(name))
            c = ChevronCombo()
            c.addItem("None", 0)
            for f in roll.frames:
                c.addItem(f"#{f.number}" + ("  (blank)" if f.blank else ""), f.number)
            c.activated.connect(lambda _i, r=r: self._picked(r))
            self.table.setCellWidget(r, 2, c)
            self.combos.append(c)
            pic = QLabel()
            pic.setAlignment(Qt.AlignCenter)
            self.table.setCellWidget(r, 3, pic)
            self.table.setItem(r, 4, QTableWidgetItem(""))
        lay.addWidget(self.table, 1)

        self.count = QLabel("")
        self.count.setObjectName("hint")
        lay.addWidget(self.count)

        parts = state.get("parts") or [k for k, _ in PARTS]
        row = QHBoxLayout()
        lab = QLabel("Fill in")
        lab.setObjectName("hint")
        row.addWidget(lab)
        self.parts: dict[str, QCheckBox] = {}
        for key, text in PARTS:
            box = QCheckBox(text)
            box.setChecked(key in parts)
            row.addWidget(box)
            self.parts[key] = box
        row.addStretch(1)
        lay.addLayout(row)
        self.replace = QCheckBox("Also replace details already filled in by hand")
        self.replace.setChecked(bool(state.get("replace", False)))
        lay.addWidget(self.replace)

        buttons = QDialogButtonBox(QDialogButtonBox.Cancel | QDialogButtonBox.Apply)
        buttons.button(QDialogButtonBox.Apply).setDefault(True)
        buttons.button(QDialogButtonBox.Apply).clicked.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

        self.order.currentIndexChanged.connect(self._rematch)
        self.offset.valueChanged.connect(self._rematch)
        self._fill(keep_chosen=True)
        self._pictures = QTimer(self, interval=0)
        self._pictures.timeout.connect(self._next_picture)
        if self._waiting:
            self._pictures.start()

    def _next_picture(self):
        """One scan picture per turn of the event loop: the window stays responsive while they come in."""
        if not self._waiting:
            self._pictures.stop()
            return
        r, make = self._waiting.pop(0)
        try:
            pix = _scaled(make())
        except Exception:
            pix = None
        if pix is not None:
            self.table.cellWidget(r, 0).setPixmap(pix)

    # ----- pairing -------------------------------------------------------------
    def _rematch(self, *_):
        self.chosen.clear()                 # a new order: the picks by hand belonged to the old one
        self._fill(keep_chosen=False)

    def _fill(self, keep_chosen: bool):
        auto = nfr.match(self.names, self.roll, self.order.currentData(), self.offset.value())
        for r, n in enumerate(auto):
            if keep_chosen and self.names[r] in self.chosen:
                n = self.chosen[self.names[r]]
            self.combos[r].setCurrentIndex(max(self.combos[r].findData(n), 0))
            self._show_frame(r)
        self._count()

    def _picked(self, r: int):
        self.chosen[self.names[r]] = int(self.combos[r].currentData() or 0)
        self._show_frame(r)
        self._count()

    def _preview(self, number: int) -> QPixmap | None:
        if number not in self._previews:
            f = self.roll.frame(number)
            data = nfr.preview(self.roll, f) if f else None
            pix = QPixmap()
            self._previews[number] = _scaled(pix) if data and pix.loadFromData(data) else None
        return self._previews[number]

    def _show_frame(self, r: int):
        n = int(self.combos[r].currentData() or 0)
        f = self.roll.frame(n) if n else None
        pic: QLabel = self.table.cellWidget(r, 3)
        pix = self._preview(n) if f else None
        pic.setPixmap(pix if pix else QPixmap())
        pic.setText("" if pix else "–")
        notes = f.summary() if f else "No frame: nothing is filled in"
        if f and f.gps:
            notes += f"  ·  {f.gps}"
        self.table.item(r, 4).setText(notes)

    def _count(self):
        mapping = self.mapping()
        used = [n for n in mapping.values() if n]
        double = len(used) - len(set(used))
        text = f"{len(used)} of {len(self.names)} scans paired with a frame."
        if double:
            text += f"  {double} frame{'s are' if double > 1 else ' is'} paired with more than one scan."
        self.count.setText(text)

    # ----- result ----------------------------------------------------------------
    def mapping(self) -> dict[str, int]:
        """file name -> frame number (0: none)."""
        return {name: int(c.currentData() or 0) for name, c in zip(self.names, self.combos)}

    def state(self) -> dict:
        return {"mode": self.order.currentData(), "offset": self.offset.value(), "chosen": dict(self.chosen),
                "stock_id": self.stock.currentData() or "",
                "parts": [k for k, b in self.parts.items() if b.isChecked()], "replace": self.replace.isChecked()}
