"""How loud or bright it is, the microphone, and the next song, in our look for a moment."""

from typing import Any

from PyQt6.QtCore import QEasingCurve, QPropertyAnimation, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QCursor, QFont, QGuiApplication, QPainter, QPainterPath
from PyQt6.QtWidgets import QWidget

from nebula_apps import win
from nebula_apps.look import SOFT, TEXT, look, paint_back


class Level(QWidget):
    def __init__(self) -> None:
        super().__init__(None, win.TOOL | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Volume")
        self.setFixedSize(310, 58)
        self.value, self.shown, self.off = 0, 0.0, False
        self.sign, self.words = "", ""  # something else than how loud it is
        self.light = False  # how bright it is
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

    def tell(self, value: int, off: bool, sign: str = "", words: str = "", light: bool = False) -> None:
        if light != self.light:
            self.shown = value
        self.value, self.off, self.sign, self.words, self.light = value, off, sign, words, light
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
        paint.drawText(QRectF(14, 0, 30, 58), Qt.AlignmentFlag.AlignCenter, "\ue706" if self.light else "\ue74f" if self.off or not self.value else "\ue767" if self.value > 40 else "\ue994")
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


_bright: dict[int, int] = {}  # what was asked for, because a screen with a cable takes a while


def brightness(what: str, tries: int = 0) -> None:
    """up, down, or a number, for every screen that lets us."""
    global _level
    from core.widgets.services.brightness.service import BrightnessService

    service = BrightnessService.instance()
    now = {screen: value for screen, _ in service.get_monitors() if (value := _bright.get(screen) or service.get_brightness(screen)) is not None}
    if not now:
        if tries < 8:
            QTimer.singleShot(400, lambda: brightness(what, tries + 1))  # it still looks which screens there are
        else:
            from nebula_apps import hub

            hub.card.emit("No screen to change", "Your screen does not let programs change how bright it is.")
        return
    for screen, value in now.items():
        new = min(100, max(1, value + 10 if what == "up" else value - 10 if what == "down" else int(what) if what.isdigit() else value))
        _bright[screen] = new
        service.set_brightness(screen, new)
    _forget.start(4000)
    _level = _level or Level()
    _level.tell(next(iter(_bright.values())), False, light=True)


class _Forget:
    """After a moment the screen knows it better than we do."""

    timer: QTimer | None = None

    def start(self, wait: int) -> None:
        if self.timer is None:
            self.timer = QTimer()
            self.timer.setSingleShot(True)
            self.timer.timeout.connect(_bright.clear)
        self.timer.start(wait)


_forget = _Forget()


def microphone(tries: int = 0) -> None:
    """Off or on, for every program at once."""
    global _level
    from core.widgets.services.microphone.service import AudioInputService

    from nebula_apps import hub

    mic = AudioInputService().get_microphone_interface()
    if mic is None:
        if tries < 4:
            QTimer.singleShot(400, lambda: microphone(tries + 1))
        else:
            hub.card.emit("No microphone", "None is connected.")
        return
    off = not mic.GetMute()
    mic.SetMute(off, None)
    _level = _level or Level()
    _level.tell(0, off, "\uf12e" if off else "\ue720", "Microphone is off" if off else "Microphone is on")


class Song(QWidget):
    """The next song, with its picture, for a few seconds."""

    def __init__(self) -> None:
        super().__init__(None, win.TOOL | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Next song")
        self.setFixedSize(360, 84)
        self.now: dict[str, Any] = {}
        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(4200)
        self.wait.timeout.connect(lambda: self._fade(0.0))
        self.fade = QPropertyAnimation(self, b"windowOpacity", self)
        self.fade.setDuration(260)
        self.fade.finished.connect(lambda: self.hide() if self.windowOpacity() < 0.05 else None)

    def _fade(self, to: float) -> None:
        self.fade.stop()
        self.fade.setStartValue(self.windowOpacity())
        self.fade.setEndValue(to)
        self.fade.start()

    def tell(self, now: dict[str, Any]) -> None:
        self.now = dict(now)
        if not self.isVisible():
            if screen := QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen():
                room = screen.availableGeometry()
                self.move(room.center().x() - self.width() // 2, room.top() + 26)
            self.setWindowOpacity(0.0)
            self.show()
        win.above_all(int(self.winId()))
        self._fade(1.0)
        self.wait.start()
        self.update()

    def paintEvent(self, a0: Any) -> None:
        paint_back(self, 0.93, 16, "panel-small.png")
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        room = QRectF(12, 12, 60, 60)
        shape = QPainterPath()
        shape.addRoundedRect(room, 10, 10)
        cover = self.now.get("cover")
        font = QFont("Nebula UI")
        if cover is not None and not cover.isNull():
            side = min(cover.width(), cover.height())
            paint.save()
            paint.setClipPath(shape)
            paint.drawImage(room, cover, QRectF((cover.width() - side) / 2, (cover.height() - side) / 2, side, side))
            paint.restore()
        else:
            paint.fillPath(shape, look.gradient(12, 12, 72, 72, 220))
            font.setPixelSize(24)
            paint.setFont(font)
            paint.setPen(QColor("#ffffff"))
            paint.drawText(room, Qt.AlignmentFlag.AlignCenter, "\ue767")
        for text, y, size, color, bold in ((self.now.get("title") or "", 18, 16, TEXT, True), (self.now.get("artist") or "", 43, 13, SOFT, False)):
            font.setPixelSize(size)
            font.setBold(bold)
            paint.setFont(font)
            paint.setPen(QColor(color))
            paint.drawText(QRectF(86, y, 258, 24), Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextSingleLine, paint.fontMetrics().elidedText(str(text), Qt.TextElideMode.ElideRight, 256))


class Songs:
    """Looks every two seconds what is playing, while the switch for it is on."""

    def __init__(self) -> None:
        self.player: Any = None
        self.last: Any = None
        self.song: Song | None = None

    def look(self) -> None:
        if not win.reg_get(win.OWN_KEY, "SongCard", 0):
            self.player = None
            return
        if self.player is None:
            from nebula_apps.widgets import Player

            self.player, self.last = Player(), None
        self.player.want()
        now = self.player.now
        song = (now.get("title"), now.get("artist"))
        if not now.get("playing") or not song[0] or song == self.last:
            return
        first, self.last = self.last is None, song
        if not first and not win.full_screen():  # what already played when it started is no news
            self.song = self.song or Song()
            self.song.tell(now)


def lock(which: str) -> None:
    """Caps Lock or Num Lock was pressed."""
    global _level
    from core.utils.win32.bindings.user32 import user32

    on = bool(user32.GetKeyState(0x14 if which == "caps" else 0x90) & 1)
    _level = _level or Level()
    _level.tell(0, not on, "A" if which == "caps" else "1", ("Caps Lock" if which == "caps" else "Num Lock") + (" is on" if on else " is off"))
