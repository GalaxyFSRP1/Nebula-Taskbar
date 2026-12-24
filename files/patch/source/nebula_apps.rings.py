"""Where is my mouse? Rings that run to it, on every screen."""

from typing import Any

from PyQt6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PyQt6.QtGui import QColor, QCursor, QGuiApplication, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QWidget

from nebula_apps import win
from nebula_apps.look import look

SIDE = 460


class Rings(QWidget):
    now: "Rings | None" = None

    def __init__(self) -> None:
        super().__init__(None, win.TOOL | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Nebula rings")
        self.setFixedSize(SIDE, SIDE)
        self.share = 0.0
        self.run = QVariantAnimation(self)
        self.run.setDuration(1100)
        self.run.setStartValue(0.0)
        self.run.setEndValue(1.0)
        self.run.setEasingCurve(QEasingCurve.Type.InOutSine)
        self.run.valueChanged.connect(self._step)
        self.run.finished.connect(self._end)

    def come(self) -> None:
        self._follow()
        self.show()
        win.above_all(int(self.winId()))
        self.run.start()

    def _follow(self) -> None:
        spot = QCursor.pos()
        self.move(spot.x() - SIDE // 2, spot.y() - SIDE // 2)

    def _step(self, share: float) -> None:
        self.share = share
        self._follow()
        self.update()

    def _end(self) -> None:
        Rings.now = None
        self.close()
        self.deleteLater()

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        middle, most = QPointF(SIDE / 2, SIDE / 2), SIDE / 2 - 8
        shade, whole = QPainterPath(), 1 - self.share
        shade.addEllipse(middle, most, most)
        hole = QPainterPath()
        hole.addEllipse(middle, 26 + most * 0.5 * whole, 26 + most * 0.5 * whole)
        paint.fillPath(shade.subtracted(hole), QColor(3, 6, 18, round(120 * whole)))
        for i, name in enumerate(look.colors):
            far = 22 + (most - 26) * max(0.0, min(1.0, whole * 1.25 - i * 0.12))
            color = QColor(name)
            color.setAlpha(round(255 * min(1.0, 3 * whole + 0.05)))
            paint.setPen(QPen(color, 5 - i))
            paint.drawEllipse(QRectF(middle.x() - far, middle.y() - far, 2 * far, 2 * far))


def show() -> bool:
    """False where nobody can know it: a Wayland desktop doesn't tell."""
    if win.LINUX:
        from nebula_bar.desk import wayland

        if wayland():
            return False
    if Rings.now is None and QGuiApplication.screens():
        Rings.now = Rings()
        Rings.now.come()
    return True
