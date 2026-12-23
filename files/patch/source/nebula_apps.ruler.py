"""The ruler: how big something on the screen is, in real pixels. It finds the edges around the mouse by itself, or drag a box."""

import logging
from typing import Any

from PyQt6.QtCore import QPoint, QPointF, QRect, QRectF, Qt
from PyQt6.QtGui import QColor, QCursor, QFont, QFontMetricsF, QImage, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import QApplication, QWidget

from nebula_apps import win
from nebula_apps.look import look

log = logging.getLogger("nebula")
_open: list["Ruler"] = []


def edges(image: QImage, x: int, y: int, much: int = 26) -> tuple[int, int, int, int]:
    """How many pixels of about the same color there are to the left, up, right and down, this one not counted."""
    wide, tall = image.width(), image.height()
    first = image.pixel(x, y)
    r, g, b = first >> 16 & 255, first >> 8 & 255, first & 255

    def same(px: int, py: int) -> bool:
        now = image.pixel(px, py)
        return abs((now >> 16 & 255) - r) + abs((now >> 8 & 255) - g) + abs((now & 255) - b) <= much

    left = right = up = down = 0
    while x - left - 1 >= 0 and same(x - left - 1, y):
        left += 1
    while x + right + 1 < wide and same(x + right + 1, y):
        right += 1
    while y - up - 1 >= 0 and same(x, y - up - 1):
        up += 1
    while y + down + 1 < tall and same(x, y + down + 1):
        down += 1
    return left, up, right, down


class Ruler(QWidget):
    """One screen, frozen."""

    def __init__(self, screen: Any, whole: QPixmap):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("NebulaMapper ruler")
        self.whole, self.image, self.dpr = whole, whole.toImage().convertToFormat(QImage.Format.Format_RGB32), whole.devicePixelRatio()
        self.setGeometry(screen.geometry())
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.at: QPoint | None = None  # in real pixels
        self.start: QPoint | None = None
        self.kept: list[QRect] = []
        self.text = ""

    def _real(self, spot: QPointF) -> QPoint:
        return QPoint(min(self.image.width() - 1, max(0, int(spot.x() * self.dpr))), min(self.image.height() - 1, max(0, int(spot.y() * self.dpr))))

    def _box(self) -> QRect:
        assert self.start is not None and self.at is not None
        return QRect(self.start, self.at).normalized()

    def mouseMoveEvent(self, a0: Any) -> None:
        self.at = self._real(a0.position())
        for one in _open:
            if one is not self and one.at is not None:
                one.at = None
                one.update()
        self.update()

    def mousePressEvent(self, a0: Any) -> None:
        if a0.button() == Qt.MouseButton.RightButton:
            close()
        elif a0.button() == Qt.MouseButton.LeftButton:
            self.start = self.at = self._real(a0.position())

    def mouseReleaseEvent(self, a0: Any) -> None:
        if a0.button() != Qt.MouseButton.LeftButton or self.start is None or self.at is None:
            return
        box = self._box()
        if box.width() > 3 or box.height() > 3:
            self.kept = [*self.kept[-11:], box]
        elif self.text and (board := QApplication.clipboard()):
            board.setText(self.text)
            close()
            from nebula_apps import hub

            hub.card.emit("Copied", self.text)
            return
        self.start = None
        self.update()

    def keyPressEvent(self, a0: Any) -> None:
        steps = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
        if a0.key() == Qt.Key.Key_Escape:
            close()
        elif a0.key() == Qt.Key.Key_Backspace and self.kept:
            self.kept.pop()
            self.update()
        elif a0.key() in steps and self.at is not None:
            x, y = steps[a0.key()]
            much = 10 if a0.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1
            self.at = QPoint(min(self.image.width() - 1, max(0, self.at.x() + x * much)), min(self.image.height() - 1, max(0, self.at.y() + y * much)))
            QCursor.setPos(self.mapToGlobal(QPoint(round((self.at.x() + 0.5) / self.dpr), round((self.at.y() + 0.5) / self.dpr))))
            self.update()

    def _label(self, paint: QPainter, spot: QPointF, text: str) -> None:
        letters = QFont("Nebula UI")
        letters.setPixelSize(14)
        letters.setBold(True)
        paint.setFont(letters)
        size = QFontMetricsF(letters).size(0, text)
        box = QRectF(spot.x(), spot.y(), size.width() + 20, 28)
        box.moveLeft(min(max(6, box.left()), self.width() - box.width() - 6))
        box.moveTop(min(max(6, box.top()), self.height() - box.height() - 6))
        paint.setPen(QPen(QColor(look.colors[0]), 1.2))
        paint.setBrush(QColor(5, 8, 22, 238))
        paint.drawRoundedRect(box, 9, 9)
        paint.setPen(QColor("#ffffff"))
        paint.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

    def _draw_box(self, paint: QPainter, box: QRect) -> None:
        room = QRectF(box.x() / self.dpr, box.y() / self.dpr, box.width() / self.dpr, box.height() / self.dpr)
        shade = QColor(look.colors[0])
        shade.setAlpha(40)
        paint.setPen(QPen(look.gradient(room.left(), room.top(), room.right() + 1, room.bottom() + 1), 1.6))
        paint.setBrush(shade)
        paint.drawRect(room)
        self._label(paint, QPointF(room.right() + 8, room.bottom() + 8), f"{box.width()} x {box.height()}")

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint.drawPixmap(0, 0, self.whole)
        for box in self.kept:
            self._draw_box(paint, box)
        if self.start is not None and self.at is not None and self.start != self.at:
            self._draw_box(paint, self._box())
        elif self.at is not None:
            x, y = self.at.x(), self.at.y()
            left, up, right, down = edges(self.image, x, y)
            cx, cy, d = (x + 0.5) / self.dpr, (y + 0.5) / self.dpr, self.dpr
            x1, x2, y1, y2 = (x - left) / d, (x + right + 1) / d, (y - up) / d, (y + down + 1) / d
            for wide, color in ((3.6, QColor(5, 8, 22, 200)), (1.6, QColor(look.colors[2]))):
                paint.setPen(QPen(color, wide))
                for a, b in (((x1, cy), (x2, cy)), ((cx, y1), (cx, y2)), ((x1, cy - 6), (x1, cy + 6)), ((x2, cy - 6), (x2, cy + 6)), ((cx - 6, y1), (cx + 6, y1)), ((cx - 6, y2), (cx + 6, y2))):
                    paint.drawLine(QPointF(*a), QPointF(*b))
            self.text = f"{left + right + 1} x {up + down + 1}"
            self._label(paint, QPointF(cx + 16, cy + 16), self.text)
        if self.at is not None and not self.kept and self.start is None:
            self._label(paint, QPointF(self.width() / 2 - 260, 24), "Click copies the size.  Drag measures a box.  Arrow keys move one pixel.  Esc closes.")


def close() -> None:
    for one in _open:
        one.close()
    _open.clear()


def toggle() -> None:
    if _open:
        close()
        return
    shots = [(screen, win.grab(screen)) for screen in QApplication.screens()]
    for screen, whole in shots:
        if not whole.isNull():
            _open.append(Ruler(screen, whole))
    if not _open:
        from nebula_apps import hub

        hub.card.emit("The screen can't be seen", win.NO_PICTURE)
        return
    for one in _open:
        one.showFullScreen() if win.LINUX else one.show()
        win.above_all(int(one.winId()))
    first = next((o for o in _open if o.geometry().contains(QCursor.pos())), _open[0])
    first.at = first._real(QPointF(first.mapFromGlobal(QCursor.pos())))
    first.activateWindow()
    first.setFocus()
    win.to_front(int(first.winId()))
