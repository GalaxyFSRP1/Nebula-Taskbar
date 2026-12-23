"""Draw on the screen: to show somebody something, to circle a mistake, or as a board. The picture of the screen stands still meanwhile."""

import logging
import math
import os
import time
from typing import Any

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QCursor, QFont, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import QApplication, QWidget

from nebula_apps import win
from nebula_apps.look import look

log = logging.getLogger("nebula")
TOOLS = (("pen", "Pen", "P"), ("marker", "Marker", "M"), ("arrow", "Arrow", "A"), ("line", "Line", "L"), ("box", "Box", "B"), ("ring", "Circle", "O"))
JOBS = (("undo", "Undo"), ("empty", "Clear"), ("board", "Board"), ("copy", "Copy"), ("save", "Save"), ("close", "Close"))
_open: list["Sheet"] = []


class Hand:
    """What you draw with, the same on every screen."""

    tool, wide, color = "pen", 5, 0

    @staticmethod
    def colors() -> list[str]:
        return [look.colors[2], look.colors[0], look.colors[1], "#ffe14d", "#3ddc84", "#ffffff", "#05081a"]


class Sheet(QWidget):
    """One screen."""

    def __init__(self, screen: Any, whole: QPixmap):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | win.TOOL | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("NebulaMapper drawing")
        self.whole = whole
        self.setGeometry(screen.geometry())
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.done: list[tuple[str, str, int, list[QPointF]]] = []
        self.now: list[QPointF] = []
        self.board = 0  # 0: the screen, 1: dark, 2: light
        self.parts: list[tuple[QRectF, str, str]] = []

    # ---- the row of buttons at the top

    def _lay(self) -> None:
        self.parts, x = [], 0.0
        for number in range(len(Hand.colors())):
            self.parts.append((QRectF(x, 0, 30, 34), "color", str(number)))
            x += 32
        x += 10
        for kind, rows in (("tool", [(t[0], t[1]) for t in TOOLS]), ("job", list(JOBS))):
            for name, title in rows:
                wide = 20 + 8 * len(title)
                self.parts.append((QRectF(x, 0, wide, 34), kind, name))
                x += wide + 4
            x += 10
        left = max(8.0, (self.width() - x) / 2)
        self.parts = [(room.translated(left, 22), kind, name) for room, kind, name in self.parts]

    def resizeEvent(self, a0: Any) -> None:
        super().resizeEvent(a0)
        self._lay()

    def _bar(self, paint: QPainter) -> None:
        room = self.parts[0][0].united(self.parts[-1][0]).adjusted(-12, -8, 12, 8)
        paint.setPen(QPen(look.gradient(room.left(), room.top(), room.right(), room.bottom()), 1.4))
        paint.setBrush(QColor(5, 8, 22, 238))
        paint.drawRoundedRect(room, 14, 14)
        letters = QFont("Nebula UI")
        letters.setPixelSize(13)
        letters.setBold(True)
        paint.setFont(letters)
        titles = {n: t for n, t, *_ in TOOLS} | dict(JOBS)
        for spot, kind, name in self.parts:
            on = (kind == "tool" and name == Hand.tool) or (kind == "color" and int(name) == Hand.color) or (name == "board" and self.board > 0)
            if kind == "color":
                size = 11 if on else 8
                paint.setPen(QPen(QColor("#ffffff"), 2 if on else 0.6))
                paint.setBrush(QColor(Hand.colors()[int(name)]))
                paint.drawEllipse(spot.center(), size, size)
                continue
            if on:
                shade = QColor(look.colors[1])
                shade.setAlpha(150)
                paint.setPen(Qt.PenStyle.NoPen)
                paint.setBrush(shade)
                paint.drawRoundedRect(spot, 9, 9)
            paint.setPen(QColor("#ffffff"))
            paint.drawText(spot, Qt.AlignmentFlag.AlignCenter, titles[name])

    # ---- drawing

    def _one(self, paint: QPainter, tool: str, color: str, wide: int, spots: list[QPointF]) -> None:
        if not spots:
            return
        shade = QColor(color)
        if tool == "marker":
            shade.setAlpha(95)
            wide *= 4
        paint.setPen(QPen(shade, wide, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        paint.setBrush(Qt.BrushStyle.NoBrush)
        first, last = spots[0], spots[-1]
        if tool in ("pen", "marker"):
            if len(spots) == 1:
                paint.drawPoint(first)
                return
            path = QPainterPath(first)
            for a, b in zip(spots[1:], spots[2:], strict=False):  # round corners between the places the mouse told us
                path.quadTo(a, QPointF((a.x() + b.x()) / 2, (a.y() + b.y()) / 2))
            path.lineTo(last)
            paint.drawPath(path)
        elif tool == "box":
            paint.drawRoundedRect(QRectF(first, last).normalized(), 6, 6)
        elif tool == "ring":
            paint.drawEllipse(QRectF(first, last).normalized())
        else:
            paint.drawLine(first, last)
            if tool == "arrow" and first != last:
                way, long = math.atan2(last.y() - first.y(), last.x() - first.x()), 10 + wide * 3
                for turn in (2.6, -2.6):
                    paint.drawLine(last, QPointF(last.x() + long * math.cos(way + turn), last.y() + long * math.sin(way + turn)))

    def _draw(self, paint: QPainter) -> None:
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.board:
            paint.fillRect(self.rect(), QColor("#060a1c" if self.board == 1 else "#f7f7fb"))
        else:
            paint.drawPixmap(0, 0, self.whole)
        for one in self.done:
            self._one(paint, *one)
        if self.now:
            self._one(paint, Hand.tool, Hand.colors()[Hand.color], Hand.wide, self.now)

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        self._draw(paint)
        if not self.now:
            self._bar(paint)

    def mousePressEvent(self, a0: Any) -> None:
        spot = a0.position()
        if a0.button() == Qt.MouseButton.RightButton:
            self.job("undo")
            return
        if a0.button() != Qt.MouseButton.LeftButton:
            return
        for room, kind, name in self.parts:
            if room.contains(spot):
                if kind == "color":
                    Hand.color = int(name)
                elif kind == "tool":
                    Hand.tool = name
                else:
                    self.job(name)
                    return
                _all()
                return
        self.now = [spot]
        self.update()

    def mouseMoveEvent(self, a0: Any) -> None:
        if not self.now:
            return
        spot = a0.position()
        if Hand.tool in ("pen", "marker"):
            self.now.append(spot)
        else:
            if a0.modifiers() & Qt.KeyboardModifier.ShiftModifier:  # straight, or as wide as high
                x, y = spot.x() - self.now[0].x(), spot.y() - self.now[0].y()
                if Hand.tool in ("box", "ring"):
                    much = max(abs(x), abs(y))
                    x, y = math.copysign(much, x), math.copysign(much, y)
                else:
                    x, y = (x, 0) if abs(x) > abs(y) * 2 else (0, y) if abs(y) > abs(x) * 2 else (x, math.copysign(abs(x), y))
                spot = QPointF(self.now[0].x() + x, self.now[0].y() + y)
            self.now = [self.now[0], spot]
        self.update()

    def mouseReleaseEvent(self, a0: Any) -> None:
        if a0.button() == Qt.MouseButton.LeftButton and self.now:
            if Hand.tool in ("pen", "marker") or len(self.now) > 1:
                self.done.append((Hand.tool, Hand.colors()[Hand.color], Hand.wide, self.now))
            self.now = []
            self.update()

    def wheelEvent(self, a0: Any) -> None:
        Hand.wide = max(2, min(30, Hand.wide + (1 if a0.angleDelta().y() > 0 else -1)))
        self.update()

    # ---- the rest

    def picture(self) -> QPixmap:
        made = QPixmap(self.whole.size())
        made.setDevicePixelRatio(self.whole.devicePixelRatio())
        paint = QPainter(made)
        self._draw(paint)
        paint.end()
        return made

    def job(self, name: str) -> None:
        from nebula_apps import hub

        if name == "undo":
            if self.done:
                self.done.pop()
        elif name == "empty":
            self.done.clear()
        elif name == "board":
            self.board = (self.board + 1) % 3
        elif name == "copy":
            if board := QApplication.clipboard():
                board.setPixmap(self.picture())
            close()
            hub.card.emit("Copied", "With what you drew.")
            return
        elif name == "save":
            folder = os.path.join(win.known_folder("pictures") or os.path.expanduser("~"), "Screenshots")
            path = os.path.join(folder, time.strftime("Drawing %Y-%m-%d %H.%M.%S.png"))
            try:
                os.makedirs(folder, exist_ok=True)
                good = self.picture().save(path, "PNG")
            except OSError:
                good = False
            close()
            hub.card.emit("Saved" if good else "It could not be saved", path)
            return
        else:
            close()
            return
        self.update()

    def keyPressEvent(self, a0: Any) -> None:
        control = bool(a0.modifiers() & Qt.KeyboardModifier.ControlModifier)
        text = a0.text().lower()
        if a0.key() == Qt.Key.Key_Escape:
            close()
        elif control:
            job = {Qt.Key.Key_Z: "undo", Qt.Key.Key_C: "copy", Qt.Key.Key_S: "save"}.get(a0.key())
            if job:
                self.job(job)
        elif a0.key() == Qt.Key.Key_Delete:
            self.job("empty")
        elif text and text in "1234567":
            Hand.color = int(text) - 1
            _all()
        elif found := next((t[0] for t in TOOLS if t[2].lower() == text), ""):
            Hand.tool = found
            _all()


def _all() -> None:
    for one in _open:
        one.update()


def close() -> None:
    for one in _open:
        one.close()
    _open.clear()


def toggle() -> None:
    from nebula_apps import hub

    if _open:
        close()
        return
    for screen, whole in [(screen, win.grab(screen)) for screen in QApplication.screens()]:
        if not whole.isNull():
            _open.append(Sheet(screen, whole))
    if not _open:
        hub.card.emit("The screen can't be seen", win.NO_PICTURE)
        return
    for one in _open:
        one.showFullScreen() if win.LINUX else one.show()
        win.above_all(int(one.winId()))
    first = next((o for o in _open if o.geometry().contains(QCursor.pos())), _open[0])
    first.activateWindow()
    first.setFocus()
    win.to_front(int(first.winId()))
