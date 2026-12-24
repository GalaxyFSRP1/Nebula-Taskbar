"""Takes pictures of the screen: a part of it, a window or everything. Reads the text in it, pins it over your windows, or records it."""

import logging
import os
import queue
import tempfile
import threading
import time
import zlib
from collections.abc import Callable, Iterator
from typing import Any

from PyQt6.QtCore import QMimeData, QObject, QPoint, QPointF, QRect, QRectF, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QColor, QCursor, QImage, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PyQt6.QtWidgets import QApplication, QFrame, QHBoxLayout, QMenu, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import button, dark, label, look, mark, rgba, style

log = logging.getLogger("nebula")
MODES = ("area", "text", "gif", "pin", "screen", "again", "color")
# What you can draw with, right on the picture: name, sign, key
PENS = (("pen", "Pen", "P"), ("arrow", "Arrow", "A"), ("box", "Box", "B"), ("marker", "Marker", "M"), ("hide", "Hide", "H"), ("number", "1 2 3", "N"))
LONGEST, SPEED, WIDEST = 60, 12, 960  # of a recording: seconds, pictures a second, pixels


def say(title: str, text: str = "") -> None:
    from nebula_apps.hub import card

    card.emit(title, text)


def folder() -> str:
    path = os.path.join(win.known_folder("Pictures"), "Screenshots")
    os.makedirs(path, exist_ok=True)
    return path


def new_name(kind: str = "png") -> str:
    from nebula_apps.files import free_name

    return free_name(os.path.join(folder(), time.strftime("Screenshot %Y-%m-%d %H.%M.%S") + "." + kind))


def save(image: QImage) -> str:
    path = new_name()
    return path if image.save(path) else ""


def copy(image: QImage, path: str = "") -> None:
    data = QMimeData()
    data.setImageData(image)
    if path:
        data.setUrls([QUrl.fromLocalFile(path)])
    if board := QApplication.clipboard():
        board.setMimeData(data)


# ------------------------------------------------ the text in a picture


class _Words(QObject):
    found = pyqtSignal(object)


_reading: set[Any] = set()


def read_words(image: QImage, then: Callable[[str | None], None] | None = None) -> None:
    """Copies the text in a picture. Windows reads it on this PC, so nothing is sent anywhere."""
    say("Reading the text...")
    words = _Words()
    _reading.add(words)

    def give(text: str | None) -> None:
        _reading.discard(words)
        if then:
            then(text)
        elif text is None:
            say("This needs one more program", "Install tesseract-ocr with your package manager.") if win.LINUX else say("Windows can't read this", "Add a language with text recognition: Settings > Time and language.")
        elif not text:
            say("No text in it")
        else:
            if board := QApplication.clipboard():
                board.setText(text)
            lines = text.splitlines()
            say("The text is copied", "\n".join(lines[:4])[:220] + ("..." if len(lines) > 4 or len(text) > 220 else ""))

    words.found.connect(give)
    # Small letters are read better when they are bigger, but the reader has a largest size too
    grow = min(3.0, 2600 / max(1, image.width(), image.height()))
    if grow > 1.2:
        image = image.scaled(round(image.width() * grow), round(image.height() * grow), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)

    def work() -> None:
        handle, path = tempfile.mkstemp(".png", "nebula-")
        os.close(handle)
        text = None
        try:
            if image.save(path):
                text = win.read_text(path)
        finally:
            words.found.emit(text)
            try:
                os.remove(path)
            except OSError:
                pass

    win.in_background(work)


# ------------------------------------------------ choosing a part of the screen


class Mark:
    """One thing you drew on the picture, in the places of the screen."""

    __slots__ = ("kind", "color", "spots", "number")

    def __init__(self, kind: str, color: QColor, spot: QPointF, number: int = 0):
        self.kind, self.color, self.spots, self.number = kind, QColor(color), [spot], number

    def room(self) -> QRectF:
        return QRectF(self.spots[0], self.spots[-1]).normalized()

    def draw(self, paint: QPainter, image: QImage, dpr: float) -> None:
        first, last = self.spots[0], self.spots[-1]
        paint.setBrush(Qt.BrushStyle.NoBrush)
        if self.kind == "hide":
            room = self.room()
            part = QRect(round(room.x() * dpr), round(room.y() * dpr), round(room.width() * dpr), round(room.height() * dpr)).intersected(image.rect())
            if part.width() > 2 and part.height() > 2:
                few = image.copy(part).scaled(max(1, part.width() // 16), max(1, part.height() // 16), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
                paint.save()
                paint.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
                paint.drawImage(room, few)
                paint.restore()
            return
        if self.kind == "number":
            paint.setPen(QPen(QColor("#ffffff"), 1.6))
            paint.setBrush(self.color)
            paint.drawEllipse(first, 14, 14)
            letters = paint.font()
            letters.setFamilies(["Nebula UI", "Segoe UI"])
            letters.setPixelSize(15)
            letters.setBold(True)
            paint.setFont(letters)
            paint.setPen(QColor("#101420" if self.color.lightness() > 150 else "#ffffff"))
            paint.drawText(QRectF(first.x() - 14, first.y() - 14, 28, 28), Qt.AlignmentFlag.AlignCenter, str(self.number))
            return
        color = QColor(self.color)
        if self.kind == "marker":
            color.setAlpha(95)
        paint.setPen(QPen(color, 16 if self.kind == "marker" else 3.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        if self.kind == "box":
            paint.drawRoundedRect(self.room(), 5, 5)
        elif self.kind == "arrow":
            way = last - first
            far = (way.x() ** 2 + way.y() ** 2) ** 0.5
            if far < 3:
                return
            unit, tip = way / far, min(20.0, far * 0.5)
            side = QPointF(-unit.y(), unit.x())
            paint.drawLine(first, last - unit * tip * 0.7)
            paint.setBrush(color)
            paint.drawPolygon(QPolygonF([last, last - unit * tip + side * tip * 0.45, last - unit * tip - side * tip * 0.45]))
        else:
            path = QPainterPath(first)
            for spot in self.spots[1:]:
                path.lineTo(spot)
            if len(self.spots) == 1:
                path.lineTo(first + QPointF(0.1, 0))
            paint.drawPath(path)


class Shade(QWidget):
    """One screen, frozen. Drag for a part of it, click for a window. Then change its size, move it, or draw on it."""

    def __init__(self, session: "Session", screen: Any, whole: QPixmap, boxes: list[QRectF]):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | win.TOOL | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("NebulaMapper screenshot")
        self.setStyleSheet(style())
        self.session, self.whole, self.boxes = session, whole, boxes
        self.image = whole.toImage()
        self.dpr = whole.devicePixelRatio()
        self.setGeometry(screen.geometry())
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.room = QRectF()  # what is chosen
        self.done = False  # chosen, so the buttons are there
        self.at: QPointF | None = None
        self._from: QPointF | None = None
        self.marks: list[Mark] = []
        self.pen, self.ink, self.job = "", QColor("#ff2a4a"), ""  # job: new, move, mark, or the sides that are pulled, like lt
        self.tools = self._buttons()

    def _buttons(self) -> QFrame:
        made = QFrame(self)
        made.setObjectName("shot")
        r, g, b = dark(look.colors[0], 0.075)
        made.setStyleSheet(
            f"#shot {{ background: rgb({r}, {g}, {b}); border: 1px solid {look.colors[0]}; border-radius: 13px; }}"
            f"#ink {{ background: transparent; border: 1px solid transparent; border-radius: 8px; padding: 5px 11px; }} #ink:hover {{ background: {rgba(look.colors[0], 0.2)}; }}"
            f"#ink[on=\"yes\"] {{ background: {rgba(look.colors[0], 0.38)}; border-color: {look.colors[0]}; }}"
        )
        made.setCursor(Qt.CursorShape.ArrowCursor)
        both = QVBoxLayout(made)
        both.setContentsMargins(8, 8, 8, 8)
        both.setSpacing(6)
        row = QHBoxLayout()
        row.setSpacing(5)
        both.addLayout(row)
        for name, what, tip in (
            ("\ue8c8  Copy", "copy", "Enter"),
            ("\ue74e  Save", "save", "Ctrl+S.  Pictures > Screenshots"),
            ("\ue70f  Edit", "edit", "Draw on it, hide a part"),
            ("\ue8d2  Copy text", "text", "The words in it"),
            ("\ue718  Pin", "pin", "Keeps it above your windows"),
            ("\ue768  Record", "gif", "A GIF of this part, up to a minute"),
        ):
            row.addWidget(button(name, lambda what=what: self.session.finish(what, self), "main" if what == "copy" else "", tip))
        row.addWidget(button("\ue8bb", self.session.close, "tool", "Close"))
        line = QHBoxLayout()
        line.setSpacing(3)
        both.addLayout(line)
        self.pens = {}
        for kind, name, key in PENS:
            self.pens[kind] = button(name, lambda kind=kind: self.take_pen(kind), "ink", key)
            line.addWidget(self.pens[kind])
        line.addSpacing(6)
        self.inks = []
        for color in dict.fromkeys(("#ff2a4a", "#ffd02e", "#2ee07a", look.colors[0], "#ffffff", "#101420")):
            dot = button("", lambda color=color: self._dip(color), "", color)
            dot.setFixedSize(22, 22)
            self.inks.append((dot, color))
            line.addWidget(dot)
        line.addStretch(1)
        line.addWidget(button("Undo", self.undo, "ink", "Ctrl+Z"))
        self._dip(self.ink.name())
        made.adjustSize()
        made.hide()
        return made

    def _dip(self, color: str) -> None:
        self.ink = QColor(color)
        for dot, its in self.inks:
            dot.setStyleSheet(f"background: {its}; border: {'3px solid #ffffff' if its == color else '1px solid rgba(255,255,255,0.35)'}; border-radius: 11px; padding: 0;")

    def take_pen(self, kind: str) -> None:
        self.pen = "" if self.pen == kind else kind
        for name, one in self.pens.items():
            mark(one, name == self.pen)
        self.setFocus()

    def undo(self) -> None:
        if self.marks:
            self.marks.pop()
            self.update()

    # ---- mouse and keys

    def _window_at(self, spot: QPointF) -> QRectF:
        screen = QRectF(self.rect())
        found = next((box for box in self.boxes if box.contains(spot)), screen)
        return found.intersected(screen)

    def mousePressEvent(self, a0: Any) -> None:
        if a0.button() == Qt.MouseButton.RightButton:
            self.session.close()
            return
        if self.session.mode == "color":
            self.session.found_color(self.color_at(a0.position()).name())
            return
        spot = a0.position()
        self.session.only(self)
        self._from = self.at = spot
        self.job = self._job_at(spot) if self.done else "new"
        if self.job == "new":
            self.done, self.room = False, QRectF()
            self.marks.clear()
            self.tools.hide()
        elif self.job == "mark":
            self.marks.append(Mark(self.pen, self.ink, spot, 1 + sum(m.kind == "number" for m in self.marks)))
        else:
            self.tools.hide()
        self.update()

    def _job_at(self, spot: QPointF) -> str:
        """What the mouse would do here, once a part is chosen."""
        room, near = self.room, 9.0
        if room.adjusted(-near, -near, near, near).contains(spot):
            side = "l" if abs(spot.x() - room.left()) < near else "r" if abs(spot.x() - room.right()) < near else ""
            side += "t" if abs(spot.y() - room.top()) < near else "b" if abs(spot.y() - room.bottom()) < near else ""
            return side or ("mark" if self.pen else "move")
        return "new"

    def _hand(self, job: str) -> None:
        shapes = Qt.CursorShape
        self.setCursor(
            {"move": shapes.SizeAllCursor, "l": shapes.SizeHorCursor, "r": shapes.SizeHorCursor, "t": shapes.SizeVerCursor, "b": shapes.SizeVerCursor, "lt": shapes.SizeFDiagCursor, "rb": shapes.SizeFDiagCursor, "rt": shapes.SizeBDiagCursor, "lb": shapes.SizeBDiagCursor}.get(job, shapes.CrossCursor)
        )

    def mouseMoveEvent(self, a0: Any) -> None:
        last, self.at = self.at or a0.position(), a0.position()
        if self._from is None:
            self._hand(self._job_at(self.at) if self.done else "new")
        elif self.job == "mark":
            one = self.marks[-1]
            if one.kind in ("pen", "marker"):
                one.spots.append(self.at)
            elif one.kind == "number":
                one.spots = [self.at]
            else:
                one.spots = [one.spots[0], self.at]
        elif self.job == "move":
            by = self.at - last
            self.room.translate(by)
            whole = QRectF(self.rect())
            self.room.moveLeft(max(0.0, min(self.room.left(), whole.width() - self.room.width())))
            self.room.moveTop(max(0.0, min(self.room.top(), whole.height() - self.room.height())))
        elif self.job != "new":
            if "l" in self.job:
                self.room.setLeft(max(0.0, min(self.at.x(), self.room.right() - 8)))
            if "r" in self.job:
                self.room.setRight(min(float(self.width()), max(self.at.x(), self.room.left() + 8)))
            if "t" in self.job:
                self.room.setTop(max(0.0, min(self.at.y(), self.room.bottom() - 8)))
            if "b" in self.job:
                self.room.setBottom(min(float(self.height()), max(self.at.y(), self.room.top() + 8)))
        else:
            room = QRectF(self._from, self.at).normalized()
            self.room = room.intersected(QRectF(self.rect())) if room.width() + room.height() > 8 else QRectF()
        self.update()

    def mouseReleaseEvent(self, a0: Any) -> None:
        if self._from is None:
            return
        self._from = None
        if self.job != "new":
            self._place()
            self.update()
            return
        if self.room.width() < 5 or self.room.height() < 5:
            self.room = self._window_at(a0.position())
        self.choose()

    def mouseDoubleClickEvent(self, a0: Any) -> None:
        if self.pen and self.done:
            self.mousePressEvent(a0)
        elif self.session.mode != "color":
            self.session.finish("copy", self)

    def leaveEvent(self, a0: Any) -> None:
        if self._from is None:
            self.at = None
            self.update()

    def choose(self) -> None:
        self.done = True
        if self.session.mode in ("text", "gif", "pin"):
            self.session.finish(self.session.mode, self)
            return
        self._place()
        self.update()

    def _place(self) -> None:
        wide, high = self.tools.width(), self.tools.height()
        x = max(8.0, min(self.room.center().x() - wide / 2, self.width() - wide - 8))
        y = self.room.bottom() + 12
        if y + high > self.height() - 8:
            y = self.room.top() - high - 12
        if y < 8:  # as high as the screen, so it goes inside
            y = self.room.bottom() - high - 16
        self.tools.move(round(x), round(y))
        self.tools.show()
        self.tools.raise_()

    def keyPressEvent(self, a0: Any) -> None:
        key, extra = a0.key(), a0.modifiers()
        moves = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
        if key == Qt.Key.Key_Escape:
            self.session.close()
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            if self.done:
                self.session.finish("copy", self)
            else:
                self.session.only(self)
                self.room = QRectF(self.rect())
                self.choose()
        elif key == Qt.Key.Key_C:
            if self.done:
                self.session.finish("copy", self)
            elif self.at is not None:
                self.session.close()
                copied = self.color_at(self.at).name().upper()
                QApplication.clipboard().setText(copied)  # type: ignore[union-attr]
                say(copied, "This color is copied.")
        elif key == Qt.Key.Key_Z and self.done:
            self.undo()
        elif self.done and (pen := next((kind for kind, _, k in PENS if key == getattr(Qt.Key, "Key_" + k)), "")):
            self.take_pen(pen)
        elif key == Qt.Key.Key_R and not self.done and Session.last is not None:
            self.session.only(self)
            self.room = QRectF(Session.last[1]).intersected(QRectF(self.rect()))
            if not self.room.isEmpty():
                self.choose()
        elif key == Qt.Key.Key_S and self.done:
            self.session.finish("save", self)
        elif key == Qt.Key.Key_T and self.done:
            self.session.finish("text", self)
        elif key in moves and self.done:
            x, y = moves[key]
            if extra & Qt.KeyboardModifier.ShiftModifier:
                self.room.adjust(0, 0, x, y)
            else:
                self.room.translate(x, y)
            self.room = self.room.normalized().intersected(QRectF(self.rect()))
            self._place()
            self.update()

    # ---- what it looks like

    def color_at(self, spot: QPointF) -> QColor:
        x, y = int(spot.x() * self.dpr), int(spot.y() * self.dpr)
        return self.image.pixelColor(max(0, min(x, self.image.width() - 1)), max(0, min(y, self.image.height() - 1)))

    def pixels(self, room: QRectF | None = None) -> QRect:
        room = self.room if room is None else room
        left, top = round(room.left() * self.dpr), round(room.top() * self.dpr)
        return QRect(left, top, round(room.right() * self.dpr) - left, round(room.bottom() * self.dpr) - top).intersected(self.image.rect())

    def part(self) -> QImage:
        found = self.image.copy(self.pixels())
        found.setDevicePixelRatio(1)
        if self.marks:
            corner, paint = self.pixels().topLeft(), QPainter(found)
            paint.setRenderHint(QPainter.RenderHint.Antialiasing)
            paint.translate(-corner.x(), -corner.y())
            paint.scale(self.dpr, self.dpr)
            for one in self.marks:
                one.draw(paint, self.image, self.dpr)
            paint.end()
        return found

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.drawPixmap(0, 0, self.whole)
        room = self.room
        if room.isEmpty() and self.at is not None and not self.done and self._from is None and self.session.mode != "color":
            room = self._window_at(self.at)
        shade = QPainterPath()
        shade.addRect(QRectF(self.rect()))
        hole = QPainterPath()
        hole.addRect(room)
        paint.fillPath(shade.subtracted(hole) if not room.isEmpty() else shade, QColor(4, 6, 18, 120))
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not room.isEmpty():
            paint.setPen(QPen(look.gradient(room.left(), room.top(), room.right(), room.bottom()), 2))
            paint.drawRect(room.adjusted(1, 1, -1, -1))
            if self.done:
                paint.save()
                paint.setClipRect(room)
                for one in self.marks:
                    one.draw(paint, self.image, self.dpr)
                paint.restore()
                paint.setPen(QPen(QColor(look.colors[1]), 2))
                paint.setBrush(QColor("#ffffff"))
                middle = room.center()
                for spot in (room.topLeft(), room.topRight(), room.bottomLeft(), room.bottomRight(), QPointF(middle.x(), room.top()), QPointF(middle.x(), room.bottom()), QPointF(room.left(), middle.y()), QPointF(room.right(), middle.y())):
                    paint.drawEllipse(spot, 4.5, 4.5)
                paint.setBrush(Qt.BrushStyle.NoBrush)
            size = self.pixels(room)
            self._sign(paint, QPointF(room.left(), room.top() - 30 if room.top() > 34 else room.top() + 8), f"{size.width()} x {size.height()}")
        if self.at is not None and (not self.done or len(self.job) < 3 and self._from is not None):
            self._glass(paint, self.at)
        if not self.done and self._from is None:
            what = {"text": "Which text do you want to copy?", "gif": "Which part do you want to record?", "pin": "What do you want to pin?", "color": "Click the color you want"}.get(self.session.mode, "Drag for a part, click for a window, Enter for the whole screen" + (", R for the same part as before" if Session.last else ""))
            self._sign(paint, QPointF(self.width() / 2, 26), what + "     Esc closes", True)

    def _sign(self, paint: QPainter, spot: QPointF, words: str, middle: bool = False) -> None:
        letters = self.font()
        letters.setFamilies(["Nebula UI", "Segoe UI"])
        letters.setPixelSize(14 if middle else 12)
        letters.setBold(True)
        paint.setFont(letters)
        wide = paint.fontMetrics().horizontalAdvance(words) + (36 if middle else 18)
        room = QRectF(spot.x() - (wide / 2 if middle else 0), spot.y(), wide, 36 if middle else 23)
        paint.setPen(QPen(QColor(look.colors[0]), 1) if middle else Qt.PenStyle.NoPen)
        paint.setBrush(QColor(8, 12, 30, 225))
        paint.drawRoundedRect(room, 9 if middle else 6, 9 if middle else 6)
        paint.setPen(QColor("#ffffff"))
        paint.drawText(room, Qt.AlignmentFlag.AlignCenter, words)

    def _glass(self, paint: QPainter, spot: QPointF) -> None:
        """A magnifier next to the mouse, with the color under it."""
        cells, big = 15, 8
        x, y = int(spot.x() * self.dpr) - cells // 2, int(spot.y() * self.dpr) - cells // 2
        side = cells * big
        left = spot.x() + 22 if spot.x() + 26 + side < self.width() else spot.x() - 22 - side
        top = spot.y() + 22 if spot.y() + 52 + side < self.height() else spot.y() - 48 - side
        paint.save()
        paint.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(left, top, side, side + 26), 10, 10)
        paint.fillPath(shape, QColor(8, 12, 30))
        paint.setClipPath(shape)
        paint.drawImage(QRectF(left, top, side, side), self.image.copy(x, y, cells, cells))
        paint.setClipping(False)
        paint.setPen(QPen(QColor("#ffffff"), 1.4))
        paint.setBrush(Qt.BrushStyle.NoBrush)
        paint.drawRect(QRectF(left + cells // 2 * big, top + cells // 2 * big, big, big))
        paint.setPen(QPen(QColor(look.colors[0]), 1.4))
        paint.setBrush(Qt.BrushStyle.NoBrush)
        paint.drawPath(shape)
        color = self.color_at(spot)
        paint.setPen(QPen(QColor(255, 255, 255, 110), 1))
        paint.setBrush(color)
        paint.drawEllipse(QRectF(left + 9, top + side + 7, 12, 12))
        letters = self.font()
        letters.setFamilies(["Nebula UI", "Segoe UI"])
        letters.setPixelSize(12)
        paint.setFont(letters)
        paint.setPen(QColor("#ffffff"))
        paint.drawText(QRectF(left + 27, top + side, side - 30, 26), Qt.AlignmentFlag.AlignVCenter, color.name().upper() + "  \u00b7  C")
        paint.restore()


class Session:
    """One screenshot, over all screens."""

    now: "Session | None" = None
    last: tuple[str, QRectF] | None = None  # the screen and the part you took before

    def __init__(self, mode: str = "area", then: Callable[[str], Any] | None = None):
        if Session.now:
            Session.now.close()
        Session.now = self
        self.mode, self.then = mode if mode in MODES else "area", then
        self.shades: list[Shade] = []
        try:
            boxes = win.window_boxes()
        except Exception:
            log.warning("No windows to choose from", exc_info=True)
            boxes = []
        # All screens first, before anything of ours is on them
        shots = [(screen, win.grab(screen)) for screen in QApplication.screens()]
        for screen, whole in shots:
            if whole.isNull():
                continue
            corner, dpr = screen.geometry().topLeft(), whole.devicePixelRatio()
            # Windows counts in real pixels, but a screen starts at the same place for both
            mine = [QRectF((x - corner.x()) / dpr, (y - corner.y()) / dpr, w / dpr, h / dpr) for x, y, w, h in boxes]
            self.shades.append(Shade(self, screen, whole, mine))
        if not self.shades:
            Session.now = None
            say("The screen can't be seen", win.NO_PICTURE)
            return
        first = next((s for s in self.shades if s.geometry().contains(QCursor.pos())), self.shades[0])
        if self.mode == "screen":
            first.room = QRectF(first.rect())
            self.finish("both", first)
            return
        if self.mode == "again" and Session.last is not None:
            one = next((s for s, (screen, _) in zip(self.shades, shots) if screen.name() == Session.last[0]), first)
            one.room = QRectF(Session.last[1]).intersected(QRectF(one.rect()))
            self.finish("copy", one)
            return
        for shade in self.shades:
            shade.showFullScreen() if win.LINUX else shade.show()
            win.above_all(int(shade.winId()))
        first.activateWindow()
        first.setFocus()
        win.to_front(int(first.winId()))
        first.at = QPointF(first.mapFromGlobal(QCursor.pos()))
        first.update()

    def only(self, shade: Shade) -> None:
        """Only one screen can have the choice."""
        for other in self.shades:
            if other is not shade and (other.done or not other.room.isEmpty()):
                other.done, other.room = False, QRectF()
                other.marks.clear()
                other.tools.hide()
                other.update()

    def close(self) -> None:
        if Session.now is self:
            Session.now = None
        for shade in self.shades:
            shade.close()
        self.shades = []

    def found_color(self, color: str) -> None:
        self.close()
        if self.then:
            self.then(color)
        else:
            if board := QApplication.clipboard():
                board.setText(color.upper())
            say(color.upper(), "This color is copied.")

    def finish(self, what: str, shade: Shade) -> None:
        if shade.room.width() * shade.dpr < 2 or shade.room.height() * shade.dpr < 2:
            return
        image, room, corner, dpr = shade.part(), QRectF(shade.room), shade.pos(), shade.dpr
        if self.mode != "screen":
            screen = QApplication.screenAt(shade.geometry().center())
            Session.last = (screen.name() if screen else "", QRectF(room))
        self.close()
        if what == "copy":
            copy(image)
            from nebula_apps import snip

            if snip.wants("SnipCard"):
                snip.Shown(image).come()
            else:
                say("Copied", "Paste it anywhere with Ctrl+V.")
        elif what in ("save", "both"):
            path = save(image)
            if path and what == "both":
                copy(image, path)
            say("Saved" + (" and copied" if what == "both" else "") if path else "It could not be saved", os.path.basename(path) if path else folder())
        elif what == "edit":
            if path := save(image):
                from nebula_apps.hub import open_app

                open_app("pictures " + path)
        elif what == "text":
            read_words(image)
        elif what == "pin":
            pin(image, corner + room.topLeft().toPoint(), dpr)
        elif what == "gif":
            Recorder(QRectF(room.translated(QPointF(corner))).toRect())


# ------------------------------------------------ pinned over everything


_pins: list["Pin"] = []


def pin(image: QImage, spot: QPoint | None = None, dpr: float = 1.0) -> "Pin":
    made = Pin(image, dpr)
    if spot is None:
        spot = QCursor.pos() - QPoint(made.width() // 2, made.height() // 2)
    made.move(spot - QPoint(Pin.RIM, Pin.RIM))
    made.show()
    win.above_all(int(made.winId()))
    _pins.append(made)
    return made


class Pin(QWidget):
    """A picture that stays above your windows. The wheel makes it bigger, Ctrl and the wheel see-through."""

    RIM = 3

    def __init__(self, image: QImage, dpr: float):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | win.TOOL | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("NebulaMapper pin")
        self.image, self.shown = image, QPixmap.fromImage(image)
        self.start = 1 / max(1.0, dpr)
        self.zoom = 1.0
        self.over = False
        self._grab: QPoint | None = None
        self._from = QPoint()
        self.setCursor(Qt.CursorShape.SizeAllCursor)
        self.setToolTip("Drag it. The wheel makes it bigger, Ctrl and the wheel see-through. Double-click closes it.")
        self._fit()

    def _fit(self) -> None:
        self.setFixedSize(max(24, round(self.image.width() * self.start * self.zoom)) + 2 * self.RIM, max(24, round(self.image.height() * self.start * self.zoom)) + 2 * self.RIM)

    def wheelEvent(self, a0: Any) -> None:
        steps = a0.angleDelta().y() / 120 or a0.angleDelta().x() / 120
        if a0.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.setWindowOpacity(max(0.2, min(1.0, self.windowOpacity() + 0.1 * steps)))
            return
        middle = self.geometry().center()
        wide = self.image.width() * self.start
        self.zoom = max(60 / max(60.0, wide), min(6.0, self.zoom * 1.1**steps))
        self._fit()
        self.move(middle - QPoint(self.width() // 2, self.height() // 2))

    def mousePressEvent(self, a0: Any) -> None:
        if a0.button() == Qt.MouseButton.LeftButton:
            self._grab, self._from = a0.globalPosition().toPoint(), self.pos()

    def mouseMoveEvent(self, a0: Any) -> None:
        if self._grab is not None and a0.buttons() & Qt.MouseButton.LeftButton:
            self.move(self._from + a0.globalPosition().toPoint() - self._grab)

    def mouseReleaseEvent(self, a0: Any) -> None:
        self._grab = None

    def mouseDoubleClickEvent(self, a0: Any) -> None:
        self.close()

    def keyPressEvent(self, a0: Any) -> None:
        if a0.key() in (Qt.Key.Key_Escape, Qt.Key.Key_Delete):
            self.close()

    def enterEvent(self, event: Any) -> None:
        self.over = True
        self.update()

    def leaveEvent(self, a0: Any) -> None:
        self.over = False
        self.update()

    def _save(self) -> None:
        path = save(self.image)
        say("Saved" if path else "It could not be saved", os.path.basename(path))

    def contextMenuEvent(self, a0: Any) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(style())
        for name, action in (("Copy", lambda: copy(self.image)), ("Save", self._save), ("Copy the text in it", lambda: read_words(self.image)), ("Real size", self._real), ("Close", self.close), ("Close all pins", lambda: [p.close() for p in list(_pins)])):
            menu.addAction(name).triggered.connect(lambda _=False, action=action: action())  # type: ignore[union-attr]
        menu.exec(a0.globalPos())

    def _real(self) -> None:
        self.zoom = 1.0
        self.setWindowOpacity(1)
        self._fit()

    def closeEvent(self, a0: Any) -> None:
        if self in _pins:
            _pins.remove(self)
        super().closeEvent(a0)

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        rim = self.RIM
        room = QRectF(self.rect()).adjusted(rim, rim, -rim, -rim)
        shape = QPainterPath()
        shape.addRoundedRect(room, 5, 5)
        paint.setClipPath(shape)
        paint.drawPixmap(room, self.shown, QRectF(self.shown.rect()))
        paint.setClipping(False)
        paint.setPen(QPen(look.gradient(0, 0, self.width(), self.height(), 255 if self.over else 170), 2))
        paint.drawRoundedRect(room, 5, 5)


# ------------------------------------------------ a GIF of a part of the screen


class _Edge(QWidget):
    """The line around what is recorded. The mouse goes through it."""

    def __init__(self, room: QRect):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | win.TOOL | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setGeometry(room.adjusted(-4, -4, 4, 4))

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setPen(QPen(QColor(look.colors[2]), 3))
        paint.drawRect(QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5))


class Recorder(QWidget):
    now: "Recorder | None" = None
    ready = pyqtSignal(str)

    def __init__(self, room: QRect):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | win.TOOL | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        if Recorder.now:
            Recorder.now.stop()
        Recorder.now = self
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setStyleSheet(style())
        self.setWindowTitle("NebulaMapper recorder")
        self.screen_ = QApplication.screenAt(room.center()) or QApplication.primaryScreen()
        self.room = room.intersected(self.screen_.geometry()) if self.screen_ else room
        self.frames: list[tuple[bytes, bytes]] = []  # each with its own colors, squeezed
        self.size_ = (0, 0)
        self.times: list[float] = []
        self._todo: queue.Queue[QImage | None] = queue.Queue(6)
        self.ready.connect(self._done)
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 8, 8, 8)
        row.setSpacing(10)
        self.dot = label("\u25cf")
        self.dot.setStyleSheet(f"color: {look.colors[2]}; font-size: 16px;")
        row.addWidget(self.dot)
        self.clock = label("0:00", "title")
        self.clock.setMinimumWidth(38)
        row.addWidget(self.clock)
        self.end = button("Stop", self.stop, "main")
        row.addWidget(self.end)
        self.away = button("\ue8bb", self.forget, "tool", "Throw it away")
        row.addWidget(self.away)
        self.adjustSize()
        self.edge = _Edge(self.room)
        self.edge.show()
        self._place()
        self.show()
        for window in (self, self.edge):
            win.above_all(int(window.winId()))
            win.not_in_pictures(int(window.winId()))
        self._start = time.monotonic()
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(1000 // SPEED)
        self._timer.timeout.connect(self._shoot)
        self._thread = threading.Thread(target=self._squeeze, daemon=True)
        self._thread.start()
        self._timer.start()

    def _place(self) -> None:
        screen = self.screen_.availableGeometry() if self.screen_ else QRect(0, 0, 1920, 1040)
        x = max(screen.left() + 8, min(self.room.center().x() - self.width() // 2, screen.right() - self.width() - 8))
        y = self.room.bottom() + 12
        if y + self.height() > screen.bottom():
            y = self.room.top() - self.height() - 12
        if y < screen.top():
            y = screen.bottom() - self.height() - 12
        self.move(x, y)

    def _shoot(self) -> None:
        gone = time.monotonic() - self._start
        self.clock.setText(f"{int(gone) // 60}:{int(gone) % 60:02d}")
        self.dot.setVisible(int(gone * 2) % 2 == 0)
        if gone > LONGEST or not self.screen_:
            self.stop()
            return
        if self._todo.full():
            return  # a slow PC gets fewer pictures, not a longer film
        corner = self.room.topLeft() - self.screen_.geometry().topLeft()
        shot = win.grab_part(self.screen_, corner.x(), corner.y(), self.room.width(), self.room.height())
        if shot.isNull():
            return
        self._mouse(shot)
        self.times.append(gone)
        self._todo.put(shot.toImage())

    def _mouse(self, shot: QPixmap) -> None:
        """The mouse is not in a picture of the screen, so it is drawn on it."""
        spot = QCursor.pos() - self.room.topLeft()
        if not QRect(QPoint(), self.room.size()).contains(spot):
            return
        paint = QPainter(shot)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint.translate(QPointF(spot))
        paint.setPen(QPen(QColor("#10131f"), 1.2))
        paint.setBrush(QColor("#ffffff"))
        paint.drawPolygon(QPolygonF([QPointF(x, y) for x, y in ((0, 0), (0, 16), (4, 12.5), (6.6, 18.4), (9.2, 17.2), (6.7, 11.5), (11.8, 11.5))]))
        paint.end()

    def _squeeze(self) -> None:
        """Makes each picture small and gives it 255 colors, next to the recording, so that the end comes fast."""
        from PIL import Image

        while (shot := self._todo.get()) is not None:
            try:
                if shot.width() > WIDEST:
                    shot = shot.scaledToWidth(WIDEST, Qt.TransformationMode.SmoothTransformation)
                shot = shot.convertToFormat(QImage.Format.Format_RGB888)
                bits: Any = shot.constBits()
                bits.setsize(shot.sizeInBytes())
                size = (shot.width(), shot.height())
                picture = Image.frombuffer("RGB", size, bytes(bits), "raw", "RGB", shot.bytesPerLine(), 1)
                small = picture.quantize(255, Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
                self.size_ = size
                self.frames.append((zlib.compress(small.tobytes(), 1), bytes(small.getpalette() or b"")))
            except Exception:
                log.warning("One picture of the recording is lost", exc_info=True)
                self.frames.append((b"", b""))

    def _pictures(self) -> Iterator[Any]:
        from PIL import Image

        for data, colors in self.frames:
            if data:
                picture = Image.frombytes("P", self.size_, zlib.decompress(data))
                picture.putpalette(colors)
                yield picture

    def _off(self) -> None:
        self._timer.stop()
        self.edge.close()
        self._todo.put(None)
        if Recorder.now is self:
            Recorder.now = None

    def forget(self) -> None:
        self._off()
        self.close()
        self.deleteLater()

    def stop(self) -> None:
        if not self._timer.isActive():
            return
        length = time.monotonic() - self._start
        self._off()
        self.dot.hide()
        self.end.setEnabled(False)
        self.away.setEnabled(False)
        self.clock.setText("Saving...")
        self.adjustSize()
        path = new_name("gif")
        _reading.add(self)  # stays alive until it is saved

        def work() -> None:
            self._thread.join(60)
            made = ""
            try:
                every = self._pictures()
                first = next(every, None)
                if first is not None:
                    kept = [t for t, (data, _) in zip(self.times, self.frames) if data]
                    # How long each one stays, so that the film is as fast as it really was
                    stays = [max(20, round((b - a) * 100) * 10) for a, b in zip(kept, [*kept[1:], max(length, kept[-1] + 0.08)])]
                    first.save(path, save_all=True, append_images=every, duration=stays, loop=0, disposal=1)
                    made = path
            except Exception:
                log.warning("The recording could not be saved", exc_info=True)
            self.ready.emit(made)

        win.in_background(work)

    def _done(self, path: str) -> None:
        _reading.discard(self)
        self.close()
        self.deleteLater()
        self.frames = []
        if not path:
            say("The recording could not be saved")
            return
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(path)])
        if board := QApplication.clipboard():
            board.setMimeData(data)
        say("The GIF is saved and copied", f"{os.path.basename(path)}   {os.path.getsize(path) / 1e6:.1f} MB")

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint.setPen(QColor(look.colors[2]))
        paint.setBrush(QColor(*dark(look.colors[0], 0.075)))
        paint.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 11, 11)


class Count(QWidget):
    """Three, two, one: time to open a menu or put the mouse somewhere."""

    now: "Count | None" = None

    def __init__(self, seconds: int, then: Callable[[], Any]):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | win.TOOL | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Nebula countdown")
        self.setFixedSize(150, 150)
        self.whole, self.end, self.then = seconds, time.monotonic() + seconds, then
        if screen := QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen():
            self.move(screen.geometry().center() - QPoint(75, 75))
        self.beat = QTimer(self)
        self.beat.setInterval(30)
        self.beat.timeout.connect(self._step)
        self.beat.start()
        self.show()
        win.above_all(int(self.winId()))

    def _step(self) -> None:
        if time.monotonic() < self.end:
            self.update()
            return
        self.stop()
        QTimer.singleShot(120, self.then)  # it is gone from the screen by then

    def stop(self) -> None:
        self.beat.stop()
        self.close()
        self.deleteLater()
        Count.now = None

    def paintEvent(self, a0: Any) -> None:
        left = max(0.0, self.end - time.monotonic())
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(QColor(8, 12, 30, 225))
        paint.drawEllipse(QRectF(5, 5, 140, 140))
        paint.setPen(QPen(look.gradient(5, 5, 145, 145), 7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        paint.drawArc(QRectF(12, 12, 126, 126), 90 * 16, round(left / self.whole * 360 * 16))
        letters = self.font()
        letters.setFamilies(["Nebula Display"])
        letters.setPixelSize(62)
        paint.setFont(letters)
        paint.setPen(QColor("#ffffff"))
        paint.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, str(int(left) + 1))


def wait(seconds: int, then: Callable[[], Any]) -> None:
    """The same again stops it."""
    if Count.now is not None:
        Count.now.stop()
        return
    Count.now = Count(max(1, min(60, seconds)), then)


def start(mode: str = "area", then: Callable[[str], Any] | None = None) -> None:
    if mode == "gif" and Recorder.now:  # the same key ends it
        Recorder.now.stop()
        return
    # What was open to choose this, like the star menu, needs a moment to go away
    if mode == "again" and Session.last is None:
        mode = "area"  # there is nothing to do again yet
    QTimer.singleShot(180, lambda: Session(mode, then))
