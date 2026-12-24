"""How loud it is, in our look, above the bar for a moment."""

from typing import Any

from PyQt6.QtCore import QEasingCurve, QPropertyAnimation, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QGuiApplication, QCursor, QPainter
from PyQt6.QtWidgets import QWidget

from nebula_apps import win
from nebula_apps.look import TEXT, look, paint_back


class Level(QWidget):
    def __init__(self) -> None:
        super().__init__(None, win.TOOL | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Volume")
        self.setFixedSize(310, 58)
        self.value, self.shown, self.off = 0, 0.0, False
        self.sign, self.words = "", ""  # something else than how loud it is
        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(1500)
        self.wait.timeout.connect(self._away)
        self.slide = QTimer(self)
        self.slide.setInterval(15)
        self.slide.timeout.connect(self._step)
        self.fade = QPropertyAnimation(self, b"windowOpacity", self)
        self.fade.setDuration(180)
        self.fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.fade.finished.connect(lambda: self.hide() if self.windowOpacity() < 0.05 else None)

    def tell(self, value: int, off: bool, sign: str = "", words: str = "") -> None:
        self.value, self.off, self.sign, self.words = value, off, sign, words
        if not self.isVisible():
            self.shown = value
            screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
            if screen:
                room = screen.geometry()
                self.move(room.center().x() - self.width() // 2, room.bottom() - self.height() - 86)
            self.setWindowOpacity(0.0)
            self.show()
        win.above_all(int(self.winId()))
        self.fade.stop()
        self.fade.setStartValue(self.windowOpacity())
        self.fade.setEndValue(1.0)
        self.fade.start()
        self.slide.start()
        self.wait.start()
        self.update()

    def _step(self) -> None:
        self.shown += (self.value - self.shown) * 0.35
        if abs(self.value - self.shown) < 0.3:
            self.shown = self.value
            self.slide.stop()
        self.update()

    def _away(self) -> None:
        self.fade.stop()
        self.fade.setStartValue(self.windowOpacity())
        self.fade.setEndValue(0.0)
        self.fade.start()

    def paintEvent(self, a0: Any) -> None:
        paint_back(self, 0.93, 14, "panel-small.png")
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = QFont("Nebula UI")
        font.setPixelSize(22)
        paint.setFont(font)
        paint.setPen(QColor(TEXT))
        if self.words:
            if not self.off:  # a light behind the sign
                paint.setPen(Qt.PenStyle.NoPen)
                paint.setBrush(look.gradient(12, 12, 46, 46, 200))
                paint.drawRoundedRect(QRectF(12, 12, 34, 34), 10, 10)
                paint.setPen(QColor("#ffffff"))
            paint.drawText(QRectF(12, 12, 34, 34), Qt.AlignmentFlag.AlignCenter, self.sign)
            font.setPixelSize(16)
            font.setBold(True)
            paint.setFont(font)
            paint.setPen(QColor(TEXT))
            paint.drawText(QRectF(60, 0, 236, 58), Qt.AlignmentFlag.AlignVCenter, self.words)
            return
        paint.drawText(QRectF(14, 0, 30, 58), Qt.AlignmentFlag.AlignCenter, "\ue74f" if self.off or not self.value else "\ue767" if self.value > 40 else "\ue994")
        line = QRectF(56, 25, 186, 8)
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(QColor(150, 175, 230, 60))
        paint.drawRoundedRect(line, 4, 4)
        full = QRectF(line.x(), line.y(), line.width() * min(100.0, self.shown) / 100, line.height())
        if full.width() > 1:
            paint.setBrush(QColor(120, 130, 155) if self.off else look.gradient(line.left(), 0, line.right(), 0))
            paint.drawRoundedRect(full, 4, 4)
        font.setPixelSize(15)
        font.setBold(True)
        paint.setFont(font)
        paint.setPen(QColor(TEXT))
        paint.drawText(QRectF(246, 0, 54, 58), Qt.AlignmentFlag.AlignCenter, "Off" if self.off else f"{self.value}%")


_level: Level | None = None


def volume(what: str) -> None:
    """up, down, mute, or a number."""
    global _level
    from core.widgets.services.volume.service import AudioOutputService

    sound = AudioOutputService().get_volume_interface()
    if sound is None:
        return
    now, off = round(sound.GetMasterVolumeLevelScalar() * 100), bool(sound.GetMute())
    if what == "mute":
        off = not off
        sound.SetMute(off, None)
    else:
        new = now + 2 if what == "up" else now - 2 if what == "down" else int(what) if what.isdigit() else now
        now = min(100, max(0, new))
        sound.SetMasterVolumeLevelScalar(now / 100, None)
        if off and what != "down":
            off = False
            sound.SetMute(False, None)
    _level = _level or Level()
    _level.tell(now, off)


def lock(which: str) -> None:
    """Caps Lock or Num Lock was pressed."""
    global _level
    from core.utils.win32.bindings.user32 import user32

    on = bool(user32.GetKeyState(0x14 if which == "caps" else 0x90) & 1)
    _level = _level or Level()
    _level.tell(0, not on, "A" if which == "caps" else "1", ("Caps Lock" if which == "caps" else "Num Lock") + (" is on" if on else " is off"))
