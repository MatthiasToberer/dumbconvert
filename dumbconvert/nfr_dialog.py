"""The Negativicer import window: which scan is which frame of the roll, and what to take from it.

Each scan of the roll is a row: its picture, its file name, the frame it is paired with (a menu) and
that frame's reference picture and notes. The pairing comes from nfr.match (Order and Shift above
the list); a frame picked in a row's menu wins until Order or Shift change.

Film and log can differ: "Skip frame" leaves out a logged frame that is not on the film (it stays in the
list as a row of its own, to take back), "Insert blank" tells that a scan is not in the log. Either way
the scans after it move up.
"""

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QCompleter, QDialog, QDialogButtonBox,
                               QHBoxLayout, QHeaderView, QLabel, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from . import engine, nfr
from .exif_panel import ChevronCombo

THUMB = QSize(228, 176)          # large enough to tell similar scenes apart, upright pictures too
ORDERS = [("auto", "Automatic"), ("number", "Number in the file name"), ("order", "File names in order"),
          ("reverse", "File names, last first")]
# (key, label): what the import may fill in
PARTS = [("film", "Film stock"), ("gear", "Camera and lens"), ("when", "Date and place"),
         ("exposure", "Exposure of each frame"), ("development", "Development"),
         ("metering", "Print as metered")]


def _scaled(pix: QPixmap | None, ratio: float = 1.0) -> QPixmap | None:
    """Fitted into THUMB; `ratio`: the screen's pixels per point, so it is sharp on a Retina display."""
    if not pix or pix.isNull():
        return None
    out = pix.scaled(THUMB * ratio, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    out.setDevicePixelRatio(ratio)
    return out


def _centred(text: str = "") -> QLabel:
    lab = QLabel(text)
    lab.setAlignment(Qt.AlignCenter)
    return lab


def _stack(*widgets) -> QWidget:
    """Widgets one below the other, in the middle of a tall table cell."""
    box = QWidget()
    lay = QVBoxLayout(box)
    lay.setContentsMargins(8, 4, 8, 4)
    lay.setSpacing(6)
    lay.addStretch(1)
    for w in widgets:
        lay.addWidget(w)
    lay.addStretch(1)
    return box


class NfrDialog(QDialog):
    def __init__(self, parent, roll: nfr.Roll, scans: list[tuple[str, object]], state: dict | None = None):
        """scans: (file name, picture) per frame of the DumbConvert roll, in its order; the picture is a
        QPixmap, None, or a function that makes one (called one row at a time while the window is open).
        state: a previous import's choices (mode, offset, chosen, skipped, unlogged, stock_id, parts, replace)."""
        super().__init__(parent)
        state = state or {}
        self.roll, self.names = roll, [s[0] for s in scans]
        self.chosen: dict[str, int] = dict(state.get("chosen") or {})    # file name -> frame picked by hand
        have = {f.number for f in roll.frames}
        self.skipped: set[int] = {n for n in state.get("skipped") or [] if n in have}            # logged, not on the film
        self.unlogged: set[str] = {n for n in state.get("unlogged") or [] if n in self.names}    # on the film, not logged
        self.setWindowTitle("Negativicer Roll")
        room = self.screen().availableSize()
        self.resize(min(1180, room.width() - 40), min(960, room.height() - 60))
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
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self._previews: dict[int, QPixmap | None] = {}
        self.combos: list[QComboBox] = []
        self.skips: list[QPushButton] = []
        self.blanks: list[QPushButton] = []
        self._rows: list[int] = list(range(len(scans)))      # the table row of each scan: skipped frames have rows too
        self._waiting: list[tuple[int, object]] = []         # rows whose scan picture is still to make
        for r, (name, pix) in enumerate(scans):
            scan = _centred("–")
            self.table.setCellWidget(r, 0, scan)
            if callable(pix):
                self._waiting.append((r, pix))
            elif (pix := _scaled(pix, self.devicePixelRatioF())) is not None:
                scan.setPixmap(pix)
            self.table.setItem(r, 1, QTableWidgetItem(name))
            c = ChevronCombo()
            c.addItem("None", 0)
            for f in roll.frames:
                c.addItem(f"#{f.number}" + ("  (blank)" if f.blank else ""), f.number)
            c.activated.connect(lambda _i, r=r: self._picked(r))
            skip, blank = QPushButton("Skip frame"), QPushButton("Insert blank")
            skip.setToolTip("This logged frame is not on the film: leave it out, the next frames move up")
            for b in (skip, blank):
                b.setAutoDefault(False)
            skip.clicked.connect(lambda _=False, r=r: self.skip(r))
            blank.clicked.connect(lambda _=False, r=r: self.toggle_blank(r))
            self.table.setCellWidget(r, 2, _stack(c, skip, blank))
            self.combos.append(c)
            self.skips.append(skip)
            self.blanks.append(blank)
            self.table.setCellWidget(r, 3, _centred())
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
            pix = _scaled(make(), self.devicePixelRatioF())
        except Exception:
            pix = None
        if pix is not None:
            self.table.cellWidget(self._rows[r], 0).setPixmap(pix)

    # ----- pairing -------------------------------------------------------------
    def _rematch(self, *_):
        self.chosen.clear()                 # a new order: the picks by hand belonged to the old one
        self._fill(keep_chosen=False)

    def _fill(self, keep_chosen: bool):
        auto = nfr.match(self.names, self.roll, self.order.currentData(), self.offset.value(), self.skipped, self.unlogged)
        for r, n in enumerate(auto):
            if keep_chosen and self.names[r] in self.chosen:
                n = self.chosen[self.names[r]]
            c = self.combos[r]
            for i in range(1, c.count()):
                c.model().item(i).setEnabled(c.itemData(i) not in self.skipped)
            c.setCurrentIndex(max(c.findData(n), 0))
        self._place_skipped()
        for r in range(len(self.names)):
            self._show_frame(r)
        self._count()

    def skip(self, r: int):
        """The frame this scan is paired with is not on the film."""
        n = int(self.combos[r].currentData() or 0)
        if n:
            self.skipped.add(n)
            self.chosen = {name: f for name, f in self.chosen.items() if f != n}
            self._fill(keep_chosen=True)

    def use_again(self, number: int):
        self.skipped.discard(number)
        self._fill(keep_chosen=True)

    def toggle_blank(self, r: int):
        """This scan is not in the log (or is, after all)."""
        name = self.names[r]
        self.unlogged ^= {name}
        self.chosen.pop(name, None)
        self._fill(keep_chosen=True)

    def _place_skipped(self):
        """A row for each skipped frame, before the first scan paired with a later one."""
        at = self.table.verticalScrollBar().value()
        for row in sorted(set(range(self.table.rowCount())) - set(self._rows), reverse=True):
            self.table.removeRow(row)
        frames = [int(c.currentData() or 0) for c in self.combos]
        backwards = self.order.currentData() == "reverse"
        self._rows = list(range(len(self.names)))
        for n in sorted(self.skipped, reverse=backwards):
            later = (r for r, f in enumerate(frames) if f and (f < n if backwards else f > n))
            r = next(later, len(frames))
            row = self._rows[r] if r < len(frames) else self.table.rowCount()
            self.table.insertRow(row)
            self._rows = [x + (x >= row) for x in self._rows]
            self._fill_skipped(row, n)
        self.table.verticalScrollBar().setValue(at)

    def _fill_skipped(self, row: int, n: int):
        self.table.setCellWidget(row, 0, _centred("Skipped"))
        self.table.setItem(row, 1, QTableWidgetItem(""))
        again = QPushButton("Use again")
        again.setAutoDefault(False)
        # queued: the click removes the row the button is in
        again.clicked.connect(lambda _=False: self.use_again(n), Qt.QueuedConnection)
        self.table.setCellWidget(row, 2, _stack(_centred(f"#{n}"), again))
        pic = _centred("–")
        if (pix := self._preview(n)) is not None:
            pic.setPixmap(pix)
        pic.setEnabled(False)                # drawn faint
        self.table.setCellWidget(row, 3, pic)
        self.table.setItem(row, 4, QTableWidgetItem(f"Not on the film: left out  ·  {self.roll.frame(n).summary()}"))

    def _picked(self, r: int):
        self.chosen[self.names[r]] = int(self.combos[r].currentData() or 0)
        self._show_frame(r)
        self._count()

    def _preview(self, number: int) -> QPixmap | None:
        if number not in self._previews:
            f = self.roll.frame(number)
            data = nfr.preview(self.roll, f) if f else None
            pix = QPixmap()
            self._previews[number] = _scaled(pix, self.devicePixelRatioF()) if data and pix.loadFromData(data) else None
        return self._previews[number]

    def _show_frame(self, r: int):
        n = int(self.combos[r].currentData() or 0)
        f = self.roll.frame(n) if n else None
        pic: QLabel = self.table.cellWidget(self._rows[r], 3)
        pix = self._preview(n) if f else None
        pic.setPixmap(pix if pix else QPixmap())
        pic.setText("" if pix else "–")
        blank = self.names[r] in self.unlogged
        self.combos[r].setEnabled(not blank)
        self.skips[r].setEnabled(f is not None)
        self.blanks[r].setText("Remove blank" if blank else "Insert blank")
        self.blanks[r].setToolTip("This scan is in the log after all" if blank else
                                  "This scan is not in the log: it gets a blank, the logged frames move on by one")
        notes = f.summary() if f else "Not in the log: only the roll's own details" if blank else "No frame: nothing is filled in"
        if f and f.gps:
            notes += f"  ·  {f.gps}"
        self.table.item(self._rows[r], 4).setText(notes)

    def _count(self):
        mapping = self.mapping()
        used = [n for n in mapping.values() if n]
        double = len(used) - len(set(used))
        text = f"{len(used)} of {len(self.names)} scans paired with a frame."
        if double:
            text += f"  {double} frame{'s are' if double > 1 else ' is'} paired with more than one scan."
        left = [f"#{f.number}" for f in self.roll.frames if not f.blank and f.number not in self.skipped and f.number not in used]
        if left:
            text += f"  Without a scan: {', '.join(left[:8])}{' …' if len(left) > 8 else ''}"
        self.count.setText(text)

    # ----- result ----------------------------------------------------------------
    def mapping(self) -> dict[str, int]:
        """file name -> frame number (0: none)."""
        return {name: int(c.currentData() or 0) for name, c in zip(self.names, self.combos)}

    def state(self) -> dict:
        return {"mode": self.order.currentData(), "offset": self.offset.value(), "chosen": dict(self.chosen),
                "skipped": sorted(self.skipped), "unlogged": sorted(self.unlogged),
                "stock_id": self.stock.currentData() or "",
                "parts": [k for k, b in self.parts.items() if b.isChecked()], "replace": self.replace.isChecked()}
