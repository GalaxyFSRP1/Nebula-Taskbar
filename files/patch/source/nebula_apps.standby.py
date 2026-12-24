"""What your screens show when you are away: a big clock, the weather, the music, and a sky that moves."""

import logging
import time
from typing import Any

from PyQt6.QtCore import QDateTime, QLocale, QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QCursor, QFont, QGuiApplication, QImage, QPainter, QPen, QPixmap, QRadialGradient
from PyQt6.QtWidgets import QWidget

from nebula_apps import sky, win
from nebula_apps.look import SOFT, look, when

log = logging.getLogger("nebula")
FACES = {"clock": "Big clock", "ring": "Ring", "words": "In words"}
ONES = ("twelve", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven")
PARTS = ("", "five past", "ten past", "quarter past", "twenty past", "twenty-five past", "half past", "twenty-five to", "twenty to", "quarter to", "ten to", "five to")


def after() -> int:
    """Minutes, or 0 when it never comes by itself."""
    return int(win.reg_get(win.OWN_KEY, "Standby", 0) or 0)


def face() -> str:
    now = str(win.reg_get(win.OWN_KEY, "StandbyFace", "clock"))
    return now if now in FACES else "clock"


def moves() -> str:
    now = str(win.reg_get(win.OWN_KEY, "StandbySky", "stars"))
    return now if now in sky.KINDS else ""


def in_words(hour: int, minute: int) -> str:
    five = (minute + 2) // 5
    hour += 1 if five > 6 else 0
    name = ONES[hour % 12]
    return f"It is {name} o'clock" if five in (0, 12) else f"It is {PARTS[five]} {name}"


def _twelve() -> bool:
    """As the clock on the bar does it."""
    from nebula_apps import choices

    return not choices.clock24()


class Screen(QWidget):
    def __init__(self, owner: "Standby", screen: Any, main: bool):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | win.TOOL | Qt.WindowType.WindowStaysOnTopHint)
        self.owner, self.main = owner, main
        self.setWindowTitle("Nebula standby")
        self.setCursor(Qt.CursorShape.BlankCursor)
        self.setMouseTracking(True)
        self.setGeometry(screen.geometry())
        self.back = self._paper()
        self.sky: Any = None
        if kind := moves():
            self.sky = sky.Sky(screen, kind, 1.0)
            self.sky.setParent(self, Qt.WindowType.Widget)
            self.sky.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            self.sky.setGeometry(self.rect())
            self.sky.lower()
            self.sky.show()
        self.front = Front(self)
        self.front.setGeometry(self.rect())

    def _paper(self) -> QPixmap:
        """Your wallpaper, dark and soft, so that the clock is what you see."""
        made = QPixmap(self.size())
        made.fill(QColor(4, 6, 16))
        image = QImage(win.wallpaper())
        paint = QPainter(made)
        paint.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if not image.isNull():
            small = image.scaled(max(2, self.width() // 26), max(2, self.height() // 26), Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
            fit = max(self.width() / small.width(), self.height() / small.height())
            wide, high = small.width() * fit, small.height() * fit
            paint.setOpacity(0.42)
            paint.drawImage(QRectF((self.width() - wide) / 2, (self.height() - high) / 2, wide, high), small)
            paint.setOpacity(1)
        shade = QRadialGradient(QPointF(self.width() / 2, self.height() / 2), max(self.width(), self.height()) * 0.62)
        shade.setColorAt(0, QColor(2, 4, 12, 60))
        shade.setColorAt(1, QColor(2, 4, 12, 225))
        paint.fillRect(self.rect(), shade)
        paint.end()
        return made

    def paintEvent(self, a0: Any) -> None:
        QPainter(self).drawPixmap(0, 0, self.back)

    def mouseMoveEvent(self, a0: Any) -> None:
        self.owner.moved()

    def mousePressEvent(self, a0: Any) -> None:
        self.owner.end()

    def wheelEvent(self, a0: Any) -> None:
        self.owner.end()

    def keyPressEvent(self, a0: Any) -> None:
        self.owner.end()

    def closeEvent(self, a0: Any) -> None:
        super().closeEvent(a0)
        self.owner.end()


class Front(QWidget):
    """The clock and what is under it. It wanders a little, so that nothing burns into the screen."""

    def __init__(self, over: Screen):
        super().__init__(over)
        self.over = over
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def _words(self, paint: QPainter, room: QRectF, text: str, size: float, color: Any = "#ffffff", display: bool = False, bold: bool = False) -> None:
        font = QFont("Nebula Display" if display else "Nebula UI")
        font.setPixelSize(max(8, round(size)))
        font.setBold(bold)
        paint.setFont(font)
        paint.setPen(QColor(color))
        paint.drawText(room, Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, text)

    def paintEvent(self, a0: Any) -> None:
        facts, now = self.over.owner.facts, QDateTime.currentDateTime()
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        unit = min(self.height(), self.width() * 0.62) / 100
        minute = now.time().hour() * 60 + now.time().minute()
        paint.translate((minute * 7 % 9 - 4) * unit * 0.7, (minute * 5 % 7 - 3) * unit * 0.7)
        middle, wide = QPointF(self.width() / 2, self.height() / 2), float(self.width())
        hour = now.time().hour()
        clock = f"{(hour % 12 or 12) if self.over.owner.twelve else f'{hour:02}'}:{now.time().minute():02}"
        kind = face()
        top = middle.y() - 25 * unit
        if kind == "words":
            self._words(paint, QRectF(wide * 0.1, top, wide * 0.8, 34 * unit), in_words(now.time().hour(), now.time().minute()), 11 * unit, display=True)
        else:
            if kind == "ring":
                far = 27 * unit
                centre = QPointF(middle.x(), middle.y() - 7 * unit)
                share = (now.time().second() + now.time().msec() / 1000) / 60
                paint.setBrush(Qt.BrushStyle.NoBrush)
                paint.setPen(QPen(QColor(255, 255, 255, 26), unit))
                paint.drawEllipse(centre, far, far)
                room = QRectF(centre.x() - far, centre.y() - far, 2 * far, 2 * far)
                paint.setPen(QPen(look.gradient(room.left(), room.top(), room.right(), room.bottom()), 1.4 * unit, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                paint.drawArc(room, 90 * 16, -round(360 * 16 * share))
                self._words(paint, room, clock, 16 * unit, display=True)
            else:
                self._words(paint, QRectF(0, top, wide, 32 * unit), clock, 31 * unit, display=True)
        under = middle.y() + (24 if kind == "ring" else 11) * unit
        self._words(paint, QRectF(0, under, wide, 6 * unit), QLocale.system().toString(now.date(), "dddd, d MMMM"), 3.8 * unit, "#dfe8fb")
        if not self.over.main:
            return
        rows = [facts[k] for k in ("weather", "music", "next") if facts.get(k)]
        for i, text in enumerate(rows):
            self._words(paint, QRectF(wide * 0.12, under + (8 + i * 5) * unit, wide * 0.76, 4.4 * unit), text, 3 * unit, SOFT)


class Standby:
    now: "Standby | None" = None

    def __init__(self) -> None:
        Standby.now = self
        self.over, self.since, self.spot = False, time.monotonic(), QCursor.pos()
        self.away = win.idle_seconds() > 0.5 or not win.LINUX  # some Linux desktops can't say it
        self.twelve = _twelve()
        self.facts: dict[str, str] = {}
        from nebula_apps.widgets import Player

        self.player = Player()
        self.player.want()
        self._ask()
        QTimer.singleShot(2500, self._ask)  # by then it knows what is playing
        main = QGuiApplication.primaryScreen()
        self.screens = [Screen(self, one, one is main) for one in QGuiApplication.screens()]
        for one in self.screens:
            one.showFullScreen() if win.LINUX else one.show()
            win.above_all(int(one.winId()))
        if self.screens:
            self.screens[0].activateWindow()
            self.screens[0].setFocus()
            win.to_front(int(self.screens[0].winId()))
        self.beat, self.count = QTimer(), 0
        self.beat.setInterval(sky.BEAT)
        self.beat.timeout.connect(self._step)
        self.beat.start()

    def _step(self) -> None:
        self.count += 1
        if self.count % 10 == 0 and win.idle_seconds() < 0.2 and time.monotonic() - self.since > 2 and self.away:
            self.end()  # another window got the key, but you are here again
            return
        if self.count % 40 == 0:
            self.player.want()
        for one in self.screens:
            if one.sky:
                one.sky.step()
        if self.count % (1 if face() == "ring" else 20) == 0:
            for one in self.screens:
                one.front.update()
        if self.count % 400 == 0:
            self._ask()

    def _ask(self) -> None:
        def work() -> None:
            made: dict[str, str] = {}
            for name, do in (("weather", _weather), ("music", _music), ("next", _next)):
                try:
                    made[name] = do()
                except Exception:
                    log.debug("Standby: no %s", name, exc_info=True)
            self.facts = made

        win.in_background(work)

    def moved(self) -> None:
        spot = QCursor.pos()
        if time.monotonic() - self.since < 0.9:
            self.spot = spot  # the hand is still on the mouse that started it
        elif (spot - self.spot).manhattanLength() > 12:
            self.end()

    def end(self) -> None:
        if self.over:
            return
        self.over = True
        self.beat.stop()
        for one in self.screens:
            one.close()
            one.deleteLater()
        Standby.now = None
        if time.monotonic() - self.since > 20 and win.reg_get(win.OWN_KEY, "StandbyLock", 0):
            win.lock()


def _weather() -> str:
    import json

    from core.widgets.services.open_meteo.icons import get_weather_icon

    with open(win.weather_file(), encoding="utf-8") as file:
        every = [v for v in json.load(file).values() if isinstance(v, dict) and v.get("cached_data")]
    one = max(every, key=lambda v: v.get("last_updated_ms") or 0)
    if time.time() - (one.get("last_updated_ms") or 0) / 1000 > 4 * 3600:
        return ""
    now = one["cached_data"]["current"]
    return f"{now['temperature_2m']:.0f}\u00b0   {get_weather_icon(int(now.get('weather_code') or 0), bool(now.get('is_day', 1)))[2]}   {one.get('name') or ''}"


def _music() -> str:
    now = Standby.now.player.now if Standby.now else {}
    title = now.get("title") if now.get("playing") else ""
    return f"\ue767  {title}" + (f"   {now['artist']}" if title and now.get("artist") else "") if title else ""


def _next() -> str:
    """What comes next: the first reminder or alarm of today."""
    from nebula_apps.extras import reminders

    first = next((r for r in reminders() if r["when"] > time.time()), None)
    if not first:
        return ""
    return f"\ue787  {when(first['when'])}   {first.get('text') or ''}" if first["when"] - time.time() < 24 * 3600 else ""


def show() -> None:
    if Standby.now is None:
        Standby()
    else:
        Standby.now.end()


def look_around() -> None:
    """Every 15 seconds: have you been away long enough? Never over a game or a film."""
    wait = after()
    if wait and Standby.now is None and win.idle_seconds() >= wait * 60 and not win.full_screen() and not win.reg_get(win.OWN_KEY, "Awake", 0):
        Standby()


def rows() -> list[Any]:
    from nebula_apps.pages import Row, _open

    def put(name: str) -> Any:
        return lambda v: win.reg_set(win.OWN_KEY, name, v)

    return [
        Row("When you are away", "A big clock with the weather and your music on every screen. Move the mouse and it is gone. Not over games and films, and not while the PC is kept awake.", "choice", after, put("Standby"), [("Never", 0), ("After 2 minutes", 2), ("After 5 minutes", 5), ("After 10 minutes", 10), ("After 20 minutes", 20)], "standby screensaver screen saver idle clock away ambient"),
        Row("The clock", "", "choice", face, put("StandbyFace"), [(name, kind) for kind, name in FACES.items()], "standby clock face"),
        Row("Behind it", "", "choice", lambda: moves() or "none", put("StandbySky"), [("Nothing", "none"), *((name, kind) for kind, name in sky.KINDS.items())], "standby stars snow rain"),
        Row("Lock the PC after it", "You need your password when you come back.", "switch", lambda: win.reg_get(win.OWN_KEY, "StandbyLock", 0) == 1, lambda on: win.reg_set(win.OWN_KEY, "StandbyLock", int(on)), words="standby lock password screensaver"),
        Row("Look at it now", "", "button", set=lambda: _open("do standby"), more="Show it", words="standby screensaver test"),
    ]
