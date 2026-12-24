"""Colors: mix one, take one from the screen, find what goes with it, keep it, or make a theme of it."""

import colorsys
from typing import Any

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QApplication, QGridLayout, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from nebula_apps.look import NebulaWindow, art, button, label, look, read_json, toast, write_json

MOST = 40


def light(color: QColor) -> float:
    """How bright it is for an eye, the way the rules for readable websites count it."""
    parts = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (color.redF(), color.greenF(), color.blueF())]
    return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]


def contrast(first: QColor, second: QColor) -> float:
    a, b = sorted((light(first), light(second)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def turned(color: QColor, by: float, lighter: float = 0.0) -> QColor:
    h, l, s = colorsys.rgb_to_hls(color.redF(), color.greenF(), color.blueF())
    return QColor.fromRgbF(*(max(0.0, min(1.0, c)) for c in colorsys.hls_to_rgb((h + by) % 1, max(0.0, min(1.0, l + lighter)), s)))


def saved() -> list[str]:
    found = read_json(art("colors.json"), [])
    return [c for c in found if isinstance(c, str) and QColor(c).isValid()][:MOST] if isinstance(found, list) else []


class Square(QWidget):
    """How strong and how bright, for one hue. The strip under it is the hue."""

    picked = pyqtSignal(QColor)

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumSize(300, 270)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.h, self.s, self.v = 0.55, 0.8, 1.0
        self.job = ""

    def put(self, color: QColor) -> None:
        h, s, v, _ = color.getHsvF()
        if s and s > 0.001:
            self.h = max(0.0, h or 0.0)  # gray has no hue, so the last one stays
        self.s, self.v = s or 0.0, v or 0.0
        self.update()

    def rooms(self) -> tuple[QRectF, QRectF]:
        return QRectF(13, 13, self.width() - 26, self.height() - 62), QRectF(13, self.height() - 32, self.width() - 26, 18)

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        big, strip = self.rooms()
        shape = QPainterPath()
        shape.addRoundedRect(big, 11, 11)
        paint.fillPath(shape, QColor.fromHsvF(self.h % 1, 1, 1))
        across = QLinearGradient(big.topLeft(), big.topRight())
        across.setColorAt(0, QColor(255, 255, 255))
        across.setColorAt(1, QColor(255, 255, 255, 0))
        paint.fillPath(shape, across)
        down = QLinearGradient(big.topLeft(), big.bottomLeft())
        down.setColorAt(0, QColor(0, 0, 0, 0))
        down.setColorAt(1, QColor(0, 0, 0))
        paint.fillPath(shape, down)
        hues = QLinearGradient(strip.topLeft(), strip.topRight())
        for i in range(13):
            hues.setColorAt(i / 12, QColor.fromHsvF(i / 12 % 1, 1, 1))
        round_ = QPainterPath()
        round_.addRoundedRect(strip, 9, 9)
        paint.fillPath(round_, hues)
        for spot, color in ((QPointF(big.x() + self.s * big.width(), big.y() + (1 - self.v) * big.height()), QColor.fromHsvF(self.h % 1, self.s, self.v)), (QPointF(strip.x() + self.h * strip.width(), strip.center().y()), QColor.fromHsvF(self.h % 1, 1, 1))):
            paint.setPen(QPen(QColor(0, 0, 0, 120), 5))
            paint.setBrush(color)
            paint.drawEllipse(spot, 10, 10)
            paint.setPen(QPen(QColor("#ffffff"), 2.6))
            paint.drawEllipse(spot, 10, 10)

    def _take(self, spot: QPointF) -> None:
        big, strip = self.rooms()
        if self.job == "hue":
            self.h = max(0.0, min(0.999, (spot.x() - strip.x()) / strip.width()))
        else:
            self.s = max(0.0, min(1.0, (spot.x() - big.x()) / big.width()))
            self.v = 1 - max(0.0, min(1.0, (spot.y() - big.y()) / big.height()))
        self.update()
        self.picked.emit(QColor.fromHsvF(self.h, self.s, self.v))

    def mousePressEvent(self, a0: Any) -> None:
        self.job = "hue" if a0.position().y() > self.rooms()[0].bottom() + 6 else "square"
        self._take(a0.position())

    def mouseMoveEvent(self, a0: Any) -> None:
        if a0.buttons() & Qt.MouseButton.LeftButton:
            self._take(a0.position())


class Colors(NebulaWindow):
    app_name, app_code = "Colors", "\ue790"

    def __init__(self, rest: str = ""):
        super().__init__("Colors", (860, 660), (720, 560))
        self.color = QColor(look.colors[0])
        self.busy = False
        room = QHBoxLayout()
        room.setContentsMargins(14, 2, 14, 14)
        room.setSpacing(16)
        left = QVBoxLayout()
        left.setSpacing(8)
        self.square = Square()
        self.square.picked.connect(lambda c: self.put(c, False))
        left.addWidget(self.square, 1)
        row = QHBoxLayout()
        row.addWidget(button("From the screen", self._screen, "main", "Click any color you see"))
        row.addWidget(button("Keep it", self._keep))
        row.addWidget(button("Make it my theme", self._theme, "", "This color and the two after it in \"Next to it\""))
        row.addStretch(1)
        left.addLayout(row)
        room.addLayout(left, 3)
        right = QVBoxLayout()
        right.setSpacing(7)
        self.names: dict[str, QLineEdit] = {}
        grid = QGridLayout()
        grid.setSpacing(6)
        for i, name in enumerate(("HEX", "RGB", "HSL", "CMYK")):
            field = QLineEdit()
            field.setReadOnly(name not in ("HEX",))
            field.setAccessibleName(name)
            self.names[name] = field
            grid.addWidget(label(name, "dim"), i, 0)
            grid.addWidget(field, i, 1)
            grid.addWidget(button("Copy", lambda name=name: self._copy(self.names[name].text())), i, 2)
        self.names["HEX"].textEdited.connect(self._typed)
        right.addLayout(grid)
        self.read = label("", "dim", True)
        right.addWidget(self.read)
        self.lines: dict[str, list[Any]] = {}
        for title in ("Darker and lighter", "Next to it", "Across", "In threes"):
            right.addWidget(label(title, "h2"))
            line = QHBoxLayout()
            line.setSpacing(5)
            self.lines[title] = []
            for _ in range({"Darker and lighter": 7, "Next to it": 5, "Across": 4, "In threes": 3}[title]):
                dot = button("", lambda: None, "", "Click takes it")
                dot.setFixedHeight(30)
                line.addWidget(dot, 1)
                self.lines[title].append(dot)
            right.addLayout(line)
        right.addWidget(label("Kept. Right-click removes one", "h2"))
        self.shelf = QGridLayout()
        self.shelf.setSpacing(5)
        right.addLayout(self.shelf)
        right.addStretch(1)
        room.addLayout(right, 2)
        self.body.addLayout(room, 1)
        self._shelf()
        self.put(QColor(rest) if QColor(rest).isValid() else self.color)

    def go(self, rest: str) -> None:
        if QColor(rest).isValid():
            self.put(QColor(rest))

    def _well(self, dot: Any, color: QColor) -> None:
        dot.setStyleSheet(f"background: {color.name()}; border: 1px solid rgba(255,255,255,0.22); border-radius: 7px; padding: 0;")
        dot.setToolTip(color.name().upper())
        dot.clicked.disconnect()
        dot.clicked.connect(lambda _=False, color=color: self.put(color))

    def put(self, color: QColor, square: bool = True) -> None:
        self.color = QColor(color)
        if square:
            self.square.put(color)
        r, g, b, _ = color.getRgb()
        h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
        k = 1 - max(r, g, b) / 255
        inks = [0, 0, 0] if k >= 1 else [round((1 - c / 255 - k) / (1 - k) * 100) for c in (r, g, b)]
        if not self.busy:
            self.names["HEX"].setText(color.name().upper())
        self.names["RGB"].setText(f"rgb({r}, {g}, {b})")
        self.names["HSL"].setText(f"hsl({round(h * 360)}, {round(s * 100)}%, {round(l * 100)}%)")
        self.names["CMYK"].setText(f"{inks[0]}% {inks[1]}% {inks[2]}% {round(k * 100)}%")
        white, black = contrast(color, QColor("#ffffff")), contrast(color, QColor("#000000"))
        self.read.setText(f"White text on it: {white:.1f} to 1, {'good' if white >= 4.5 else 'only big letters' if white >= 3 else 'hard to read'}. Black text: {black:.1f} to 1, {'good' if black >= 4.5 else 'only big letters' if black >= 3 else 'hard to read'}.")
        near = [QColor.fromHslF(max(0.0, h) % 1, s, x) for x in (0.12, 0.25, 0.38, 0.5, 0.63, 0.77, 0.9)]
        sets = {
            "Darker and lighter": near,
            "Next to it": [turned(color, by) for by in (0, 0.08, 0.16, -0.08, -0.16)],
            "Across": [turned(color, 0.5), turned(color, 0.42), turned(color, 0.58), turned(color, 0.5, 0.15)],
            "In threes": [color, turned(color, 1 / 3), turned(color, 2 / 3)],
        }
        for title, colors in sets.items():
            for dot, one in zip(self.lines[title], colors):
                self._well(dot, one)

    def _typed(self, text: str) -> None:
        text = text.strip()
        color = QColor(text if text.startswith("#") or not all(c in "0123456789abcdefABCDEF" for c in text) else "#" + text)
        if color.isValid() and len(text) >= 3:
            self.busy = True
            self.put(color)
            self.busy = False

    def _copy(self, text: str) -> None:
        if board := QApplication.clipboard():
            board.setText(text)
        toast(self, "Copied")

    def _screen(self) -> None:
        from nebula_apps import capture

        self.showMinimized()

        def took(color: str) -> None:
            self.put(QColor(color))
            self.come()

        def back() -> None:
            """Esc picks nothing, and then this window has to come back too."""
            if capture.Session.now is not None:
                QTimer.singleShot(300, back)
            elif self.isMinimized():
                self.come()

        QTimer.singleShot(250, lambda: capture.start("color", took))
        QTimer.singleShot(1200, back)

    def _keep(self) -> None:
        name = self.color.name()
        write_json(art("colors.json"), [name, *(c for c in saved() if c != name)][:MOST])
        self._shelf()

    def _drop(self, name: str) -> None:
        write_json(art("colors.json"), [c for c in saved() if c != name])
        self._shelf()

    def _shelf(self) -> None:
        while item := self.shelf.takeAt(0):
            if widget := item.widget():
                widget.deleteLater()
        for i, name in enumerate(saved()):
            dot = button("", lambda: None, "", name.upper())
            dot.setFixedHeight(26)
            self._well(dot, QColor(name))
            dot.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            dot.customContextMenuRequested.connect(lambda _, name=name: self._drop(name))
            self.shelf.addWidget(dot, i // 8, i % 8)
        for column in range(8):
            self.shelf.setColumnStretch(column, 1)

    def _theme(self) -> None:
        from nebula_apps import themes

        colors = tuple(turned(self.color, by).name() for by in (0, 0.08, 0.16))
        look.follow = False  # the next wallpaper must not take it away again
        themes.use(colors, self)  # type: ignore[arg-type]
