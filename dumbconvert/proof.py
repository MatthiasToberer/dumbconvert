"""Proof sheets: the finished picture beside the film negative it came from.

Two kinds, both painted with Qt:
  * a graphic for sharing (4:5, square or 9:16): the picture, its negative, the phone's picture of the
    scene when the roll has one, and the details you choose;
  * a certificate to hand over with a print: an A4 PDF of two pages, the picture with its details and
    room for a signature, then the negative and the phone's picture as evidence.
The pictures say in their corner what they are; the negative needs no label. Nothing here verifies
anything, and the certificate says so. The window is in proof_dialog.py.
"""

from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QMarginsF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPageLayout, QPageSize, QPainter, QPdfWriter, QPen, QTransform

KINDS = {"graphic": "Graphic to share (JPEG)", "certificate": "Certificate (PDF, 2 pages A4)"}
FORMATS = {"4:5": (1080, 1350), "1:1": (1080, 1080), "9:16": (1080, 1920)}
SCALE = 2                       # a graphic is written at twice these pixels
A4 = (1240.0, 1754.0)           # the certificate's own units: 150 to the inch
FIELDS = {"camera": "Camera", "lens": "Lens", "film": "Film", "exposure": "Exposure", "filters": "Filters",
          "taken": "Taken", "place": "Place", "gps": "Coordinates", "frame": "Roll and frame", "edge": "Film edge",
          "development": "Development", "scan": "Scanned with"}
FROM_NEGATIVE, FROM_PHONE = "From the negative", "Phone photo"
LIGHT_TABLE, SCAN = "light table", "scan"       # where the negative's picture comes from
STATEMENT = ("The picture was made from the film negative shown on page 2. This certificate is the photographer's own "
             "statement; it was not verified by a third party.")


@dataclass
class ProofOptions:
    """What is remembered from one proof sheet to the next."""
    kind: str = "graphic"
    format: str = "4:5"
    data: bool = True
    dark: bool = True
    phone: bool = True
    negative: str = LIGHT_TABLE
    graphic_fields: list = field(default_factory=lambda: ["camera", "lens", "film", "exposure"])
    certificate_fields: list = field(default_factory=lambda: [k for k in FIELDS if k != "gps"])   # where exactly: asked for
    photographer: str = ""
    contact: str = ""
    files: bool = True          # also save the finished picture and the negative as files of their own
    reveal: bool = True

    @property
    def fields(self) -> list:
        return self.graphic_fields if self.kind == "graphic" else self.certificate_fields


@dataclass
class Proof:
    """One picture's evidence and what is written about it."""
    picture: QImage
    negative: QImage
    source: str = SCAN                # what `negative` is: LIGHT_TABLE or SCAN
    phone: QImage | None = None
    values: dict = field(default_factory=dict)       # FIELDS key -> text
    title: str = ""
    print: str = ""
    edition: str = ""
    buyer: str = ""
    note: str = ""
    mono: bool = False                # black-and-white film: its negative is shown in neutral grey

    @property
    def shown_negative(self) -> QImage:
        """The negative as the sheet shows it. A photo of B&W film takes on the light's colour (a light table
        is often blue), which says nothing about the film. `negative` itself stays as it was photographed."""
        return self.negative.convertToFormat(QImage.Format_Grayscale8) if self.mono else self.negative


def upright(data: bytes | None, turns_left: int = 0) -> QImage | None:
    img = QImage()
    if not data or not img.loadFromData(data):
        return None
    return img.transformed(QTransform().rotate(-90 * turns_left)) if turns_left % 4 else img


def rows(proof: Proof, keys) -> list[tuple[str, str]]:
    return [(label, proof.values[k]) for k, label in FIELDS.items() if k in keys and proof.values.get(k)]


# ----- painting ----------------------------------------------------------------
def _font(px: float, bold: bool = False) -> QFont:
    f = QFont()
    f.setPixelSize(round(px))
    f.setWeight(QFont.DemiBold if bold else QFont.Normal)
    return f


def _line(p: QPainter, rect: QRectF, text: str, px: float, colour, bold=False, align=Qt.AlignLeft) -> float:
    """One line of text at the top of `rect`, cut short with an ellipsis; returns its height."""
    p.setFont(_font(px, bold))
    p.setPen(QColor(colour))
    m = QFontMetricsF(p.font())
    p.drawText(QRectF(rect.x(), rect.y(), rect.width(), m.height()), align | Qt.AlignVCenter | Qt.TextSingleLine,
               m.elidedText(text, Qt.ElideRight, rect.width()))
    return m.height()


def _wrapped(p: QPainter, rect: QRectF, text: str, px: float, colour, lines: int = 3) -> float:
    """Up to `lines` lines of text; the last one is cut short when there is more. Returns the height."""
    m = QFontMetricsF(_font(px))
    out, words = [], text.split()
    while words and len(out) < lines:
        line = words.pop(0)
        while words and m.horizontalAdvance(f"{line} {words[0]}") <= rect.width():
            line += " " + words.pop(0)
        out.append(line)
    if words:
        out[-1] += " " + " ".join(words)
    y = rect.y()
    for line in out:
        y += _line(p, QRectF(rect.x(), y, rect.width(), 0), line, px, colour)
    return y - rect.y()


def _ratio(img: QImage) -> float:
    return img.width() / max(img.height(), 1)


def _fit(img: QImage, box: QRectF) -> QRectF:
    """The largest rectangle of the picture's shape in the middle of `box`."""
    r = _ratio(img)
    w = min(box.width(), box.height() * r)
    return QRectF(box.center().x() - w / 2, box.center().y() - w / r / 2, w, w / r)


def _picture(p: QPainter, img: QImage, rect: QRectF, label: str = "", px: float = 17, edge: str = ""):
    """The picture, scaled down smoothly first (a painter alone skips pixels), its label in the lower right corner."""
    device = p.deviceTransform().mapRect(rect).size()
    if device.width() < img.width() * 0.9:
        img = img.scaled(max(round(device.width()), 1), max(round(device.height()), 1),
                         Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    p.drawImage(rect, img)
    if edge:
        p.setPen(QPen(QColor(edge), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRect(rect)
    if label:
        m = QFontMetricsF(_font(px, True))
        w, h = m.horizontalAdvance(label) + px * 1.2, m.height() + px * 0.5
        if w + px > rect.width():
            return
        box = QRectF(rect.right() - w - px * 0.6, rect.bottom() - h - px * 0.6, w, h)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 140))
        p.drawRoundedRect(box, h / 4, h / 4)
        p.setFont(_font(px, True))
        p.setPen(QColor(255, 255, 255, 235))
        p.drawText(box, Qt.AlignCenter, label)


def arrange(box: QRectF, picture: QImage, small: list[QImage], gap: float) -> tuple[QRectF, list[QRectF]]:
    """Where the picture and the small ones beside it go: in a row below it or in a column at its right,
    whichever leaves the picture larger; the whole block in the middle of `box`."""
    if not small:
        return _fit(picture, box), []
    big, ratios = _ratio(picture), [_ratio(s) for s in small]

    h = min((box.width() - gap * (len(small) - 1)) / sum(ratios), box.height() * 0.32)
    w = min(box.width(), (box.height() - h - gap) * big)
    top = box.center().y() - (w / big + gap + h) / 2
    below = (QRectF(box.center().x() - w / 2, top, w, w / big), [])
    x = box.center().x() - (h * sum(ratios) + gap * (len(small) - 1)) / 2
    for r in ratios:
        below[1].append(QRectF(x, top + w / big + gap, h * r, h))
        x += h * r + gap

    c = min(box.width() * 0.34, (box.height() - gap * (len(small) - 1)) / sum(1 / r for r in ratios))
    w2 = min(box.width() - c - gap, box.height() * big)
    left = box.center().x() - (w2 + gap + c) / 2
    beside = (QRectF(left, box.center().y() - w2 / big / 2, w2, w2 / big), [])
    y = box.center().y() - (sum(c / r for r in ratios) + gap * (len(small) - 1)) / 2
    for r in ratios:
        beside[1].append(QRectF(left + w2 + gap, y, c, c / r))
        y += c / r + gap
    return beside if w2 > w else below


def _table(p: QPainter | None, x: float, y: float, width: float, items, columns: int, px: float, muted, ink) -> float:
    """Label over value, in columns; returns its height. Without a painter it is only measured."""
    step = px * 3.0
    if p is not None:
        w = (width - px * 1.5 * (columns - 1)) / columns
        for i, (label, value) in enumerate(items):
            cell = QRectF(x + (i % columns) * (w + px * 1.5), y + (i // columns) * step, w, step)
            h = _line(p, cell, label, px * 0.78, muted)
            _line(p, cell.adjusted(0, h, 0, 0), value, px, ink)
    return -(-len(items) // columns) * step


def paint_graphic(p: QPainter, proof: Proof, o: ProofOptions):
    w, h = FORMATS[o.format]
    ink, muted, paper = ("#f1efe9", "#96938b", "#141414") if o.dark else ("#1b1b1b", "#77746d", "#f5f3ee")
    p.fillRect(QRectF(0, 0, w, h), QColor(paper))
    side, top = 48.0, 150.0 if o.format == "9:16" else 48.0      # a story's edges lie under the app's own buttons
    items = rows(proof, o.graphic_fields) if o.data else []
    below = _table(None, 0, 0, 0, items, 2, 25, muted, ink)
    head = 58 if proof.title else 0
    foot = 34.0
    text = head + below + foot + (18 if items else 0)
    small = [proof.shown_negative] + ([proof.phone] if o.phone and proof.phone else [])
    area = QRectF(side, top, w - 2 * side, h - 2 * top - text - 30)
    big, places = arrange(area, proof.picture, small, 16)
    _picture(p, proof.picture, big, FROM_NEGATIVE)
    _picture(p, small[0], places[0])
    if len(places) > 1:
        _picture(p, proof.phone, places[1], FROM_PHONE, 14)
    y = h - top - text
    if proof.title:
        _line(p, QRectF(side, y, w - 2 * side, 0), proof.title, 38, ink, bold=True)
        y += head
    y += _table(p, side, y, w - 2 * side, items, 2, 25, muted, ink) + (18 if items else 0)
    half = (w - 2 * side) / 2
    _line(p, QRectF(side, y, half, 0), "  ·  ".join(x for x in (o.photographer, o.contact) if x), 21, ink)
    _line(p, QRectF(side + half, y, half, 0), "Shot on film", 21, muted, align=Qt.AlignRight)


def paint_certificate(p: QPainter, proof: Proof, o: ProofOptions, page: int):
    w, h = A4
    ink, muted, rule = "#1b1b1b", "#6d6a64", "#c9c5bc"
    p.fillRect(QRectF(0, 0, w, h), QColor("#ffffff"))
    side = 110.0
    width = w - 2 * side
    y = 96.0
    by = "  ·  ".join(x for x in (o.photographer, o.contact) if x)
    y += _line(p, QRectF(side, y, width, 0), "Certificate of film origin" if page == 1 else "Evidence", 24, muted) + 6
    y += _line(p, QRectF(side, y, width, 0), proof.title or proof.values.get("frame") or "Untitled", 44, ink, bold=True)
    if by:
        y += _line(p, QRectF(side, y, width, 0), by, 24, ink)
    y += 28
    foot = h - 80
    _line(p, QRectF(side, foot, width, 0), f"Page {page} of 2", 17, muted, align=Qt.AlignRight)

    if page == 1:
        items = rows(proof, o.certificate_fields)
        items += [(k, v) for k, v in (("Print", proof.print), ("Edition", proof.edition), ("Made for", proof.buyer)) if v]
        table = _table(None, 0, 0, 0, items, 2, 23, muted, ink)
        note = 110 if proof.note else 0
        sign = foot - 70                                         # the lines to sign on
        text = sign - 190 - note - table                         # where the table starts
        box = QRectF(side, y, width, text - 34 - y)
        _picture(p, proof.picture, _fit(proof.picture, box), FROM_NEGATIVE, 16)
        _table(p, side, text, width, items, 2, 23, muted, ink)
        if proof.note:
            _wrapped(p, QRectF(side, text + table + 4, width, 0), proof.note, 22, ink)
        _wrapped(p, QRectF(side, sign - 170, width, 0), STATEMENT, 20, muted)
        half = (width - 60) / 2
        for i, label in enumerate(("Place, date", "Photographer's signature")):
            x = side + i * (half + 60)
            p.setPen(QPen(QColor(ink), 1.5))
            p.drawLine(QRectF(x, sign, half, 0).topLeft(), QRectF(x, sign, half, 0).topRight())
            _line(p, QRectF(x, sign + 6, half, 0), label, 18, muted)
        return

    how = "Not inverted, shown in grey." if proof.mono else "Not inverted."
    shots = [(proof.shown_negative, f"The negative, photographed after development. {how}"
              if proof.source == LIGHT_TABLE else f"The negative, as the camera or scanner saw it. {how}", "")]
    if o.phone and proof.phone:
        shots.append((proof.phone, "The scene, photographed with the phone when the frame was exposed.", FROM_PHONE))
    edge = proof.values.get("edge")
    if edge:
        shots[0] = (shots[0][0], f"{shots[0][1]} On the film's edge: {edge}.", "")
    room = (foot - 40 - y - 70 * len(shots)) / len(shots)
    for img, caption, label in shots:
        place = _fit(img, QRectF(side, y, width, room))
        place.moveTop(y)
        _picture(p, img, place, label, 16, edge=rule)
        y += place.height() + 12
        y += _wrapped(p, QRectF(side, y, width, 0), caption, 20, muted, 2) + 30


# ----- writing -----------------------------------------------------------------
def _painter(device) -> QPainter:
    p = QPainter(device)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
    return p


def pages(proof: Proof, o: ProofOptions, scale: float = SCALE) -> list[QImage]:
    """The sheet as pictures: the graphic, or the certificate's two pages."""
    size = FORMATS[o.format] if o.kind == "graphic" else A4
    out = []
    for page in (1,) if o.kind == "graphic" else (1, 2):
        img = QImage(max(round(size[0] * scale), 1), max(round(size[1] * scale), 1), QImage.Format_RGB32)
        p = _painter(img)
        p.scale(scale, scale)
        paint_graphic(p, proof, o) if o.kind == "graphic" else paint_certificate(p, proof, o, page)
        p.end()
        out.append(img)
    return out


def write(proof: Proof, o: ProofOptions, path: Path) -> Path:
    """Save the sheet: a JPEG for the graphic, a PDF for the certificate."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if o.kind == "graphic":
        if not pages(proof, o)[0].save(str(path), "JPG", 93):
            raise OSError(f"{path.name} could not be written")
        return path
    pdf = QPdfWriter(str(path))
    pdf.setTitle(" – ".join(x for x in ("Certificate of film origin", proof.title) if x))
    pdf.setCreator("DumbConvert")
    pdf.setResolution(300)
    pdf.setPageLayout(QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Portrait, QMarginsF(0, 0, 0, 0)))
    p = QPainter()
    if not p.begin(pdf):
        raise OSError(f"{path.name} could not be written")
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    p.scale(pdf.width() / A4[0], pdf.height() / A4[1])
    paint_certificate(p, proof, o, 1)
    pdf.newPage()
    paint_certificate(p, proof, o, 2)
    p.end()
    return path
