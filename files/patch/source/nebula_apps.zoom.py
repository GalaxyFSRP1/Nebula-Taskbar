"""A magnifier: the screen stands still, the wheel makes it bigger around the mouse."""

from typing import Any

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QCursor, QPainter, QPixmap
from PyQt6.QtWidgets import QApplication, QWidget

from nebula_apps import win

_open: list["Zoom"] = []


class Zoom(QWidget):
    def __init__(self, screen: Any, whole: QPixmap):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | win.TOOL | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("NebulaMapper zoom")
        self.whole, self.much = whole, 1.0
        self.setGeometry(screen.geometry())
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.spot = QPointF(self.width() / 2, self.height() / 2)

    def part(self) -> QRectF:
        """Which part of the picture is shown. The point under the mouse stays under it."""
        wide, high = self.width() / self.much, self.height() / self.much
        return QRectF(self.spot.x() - self.spot.x() / self.much, self.spot.y() - self.spot.y() / self.much, wide, high)

    def wheelEvent(self, a0: Any) -> None:
        self.spot = a0.position()
        self.much = max(1.0, min(20.0, self.much * (1.25 if a0.angleDelta().y() > 0 else 0.8)))
        self.update()

    def mouseMoveEvent(self, a0: Any) -> None:
        self.spot = a0.position()
        self.update()

    def mousePressEvent(self, a0: Any) -> None:
        close()

    def keyPressEvent(self, a0: Any) -> None:
        if a0.key() in (Qt.Key.Key_Plus, Qt.Key.Key_Equal, Qt.Key.Key_Up):
            self.much = min(20.0, self.much * 1.25)
        elif a0.key() in (Qt.Key.Key_Minus, Qt.Key.Key_Down):
            self.much = max(1.0, self.much * 0.8)
        elif a0.key() == Qt.Key.Key_Escape:
            close()
            return
        self.update()

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, self.much < 4)  # single pixels stay sharp
        part, ratio = self.part(), self.whole.devicePixelRatio()
        paint.drawPixmap(QRectF(self.rect()), self.whole, QRectF(part.x() * ratio, part.y() * ratio, part.width() * ratio, part.height() * ratio))
        text = f"{self.much:.1f}x   The wheel makes it bigger or smaller. A click ends."
        room = QRectF(self.width() / 2 - 230, 20, 460, 34)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(QColor(5, 8, 22, 225))
        paint.drawRoundedRect(room, 10, 10)
        paint.setPen(QColor("#ffffff"))
        paint.drawText(room, Qt.AlignmentFlag.AlignCenter, text)


def close() -> None:
    for one in _open:
        one.close()
    _open.clear()


def toggle() -> None:
    from nebula_apps import hub

    if _open:
        close()
        return
    screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
    whole = win.grab(screen) if screen else QPixmap()
    if whole.isNull():
        hub.card.emit("The screen can't be seen", win.NO_PICTURE)
        return
    one = Zoom(screen, whole)
    one.much = 2.0
    one.spot = QPointF(QCursor.pos() - one.geometry().topLeft())
    _open.append(one)
    one.showFullScreen() if win.LINUX else one.show()
    win.above_all(int(one.winId()))
    one.activateWindow()
    one.setFocus()
    win.to_front(int(one.winId()))
