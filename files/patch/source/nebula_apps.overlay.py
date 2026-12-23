"""The numbers of your PC in a corner, over a game. Clicks go right through it."""

import logging
from typing import Any

from PyQt6.QtCore import QLocale, QRectF, Qt, QTime, QTimer
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QPainter
from PyQt6.QtWidgets import QApplication, QWidget

from nebula_apps import win
from nebula_apps.look import look

log = logging.getLogger("nebula")

HOT, FULL = 84, 92  # from these on a number is red


class Overlay(QWidget):
    HIGH = 30

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.NoDropShadowWindowHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("NebulaMapper overlay")
        from nebula_apps import choices
        from nebula_apps.widgets import Numbers

        self.numbers = Numbers()
        self.metric = choices.metric()
        self.beat = 0
        self.timer = QTimer(self)
        self.timer.setInterval(2000)
        self.timer.timeout.connect(self.tick)

    def on(self) -> None:
        if not self.isVisible():
            self.tick()
            self.show()
            self.timer.start()

    def off(self) -> None:
        self.timer.stop()
        self.hide()

    def parts(self) -> list[tuple[str, str, bool]]:
        now = self.numbers.now
        made = []
        if "cpu" in now:
            made.append(("CPU", f"{now['cpu']:.0f}%", now["cpu"] >= FULL))
        if now.get("gpu") is not None:
            made.append(("GPU", f"{now['gpu']:.0f}%", False))  # a game that uses all of it is fine
            if now.get("heat"):
                made.append(("", f"{now['heat']:.0f}°C" if self.metric else f"{now['heat'] * 9 / 5 + 32:.0f}°F", now["heat"] >= HOT))
        if "memory" in now:
            made.append(("RAM", f"{now['memory']:.0f}%", now["memory"] >= FULL))
        if self.beat % 10 == 0:
            self.power = win.battery()
        if self.power:
            made.append(("BAT", f"{self.power[0]}%", self.power[0] <= 15 and not self.power[1]))
        made.append(("", QLocale.system().toString(QTime.currentTime(), QLocale.FormatType.ShortFormat), False))
        return made

    power: Any = None

    def _fonts(self) -> tuple[QFont, QFont]:
        made = []
        for size, bold in ((11, True), (14, True)):
            font = QFont()
            font.setFamilies(["Nebula UI", "Segoe UI"])
            font.setPixelSize(size)
            font.setBold(bold)
            made.append(font)
        return made[0], made[1]

    def tick(self) -> None:
        self.numbers.want()
        self.shown = self.parts()
        self.beat += 1
        small, big = (QFontMetricsF(f) for f in self._fonts())
        # Fixed places for the numbers, so that nothing jumps
        self.wides = [(small.horizontalAdvance(name) + 5 if name else 0.0, max(big.horizontalAdvance(said), big.horizontalAdvance("100%") if said.endswith("%") else 0.0)) for name, said, _ in self.shown]
        wide = round(sum(a + b for a, b in self.wides) + 14 * (len(self.wides) - 1) + 24)
        self.setFixedSize(wide, self.HIGH)
        self._place()
        self.update()
        if self.isVisible() and self.beat % 3 == 0:
            win.above_all(int(self.winId()))  # some games put themselves on top again

    def _place(self) -> None:
        name = win.screen_name(win.active_window())
        screens = QApplication.screens()
        screen = next((s for s in screens if s.name() == name), None) or QApplication.primaryScreen()
        if not screen:
            return
        room = screen.geometry()
        corner = str(win.reg_get(win.OWN_KEY, "OverlayCorner", "tl"))
        x = room.left() + 12 if "l" in corner[1:] else room.right() - 11 - self.width()
        y = room.top() + 12 if corner[:1] == "t" else room.bottom() - 11 - self.HIGH - (62 if corner[:1] == "b" and not win.full_screen() else 0)
        if (self.x(), self.y()) != (x, y):
            self.move(x, y)

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        room = QRectF(self.rect())
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(QColor(4, 7, 18, 175))
        paint.drawRoundedRect(room, 8, 8)
        paint.setBrush(look.gradient(0, 0, room.width(), 0))
        paint.drawRoundedRect(QRectF(10, room.height() - 3, room.width() - 20, 2), 1, 1)
        small, big = self._fonts()
        left = 12.0
        for (name, said, bad), (a, b) in zip(self.shown, self.wides):
            if name:
                paint.setFont(small)
                paint.setPen(QColor(look.colors[0]).lighter(130))
                paint.drawText(QRectF(left, 0, a + 2, self.HIGH - 2), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, name)
            paint.setFont(big)
            paint.setPen(QColor("#ff6b85" if bad else "#ffffff"))
            paint.drawText(QRectF(left + a, 0, b + 2, self.HIGH - 2), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, said)
            left += a + b + 14
