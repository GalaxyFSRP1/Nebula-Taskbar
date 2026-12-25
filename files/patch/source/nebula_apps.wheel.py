"""The wheel: eight things around your mouse. Hold the keys, move to one and let go, or click it."""

import logging
import math
import os
from typing import Any

from PyQt6.QtCore import QEasingCurve, QEvent, QFileInfo, QPointF, QRect, QRectF, Qt, QTimer, QVariantAnimation, pyqtSignal
from PyQt6.QtGui import QColor, QCursor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QRadialGradient, QRegion
from PyQt6.QtWidgets import QApplication, QFileIconProvider, QWidget

from nebula_apps import win
from nebula_apps.look import SOFT, TEXT, art, look, read_json, write_json

log = logging.getLogger("nebula")

# What a place on the wheel can do: name, sign, and what is asked of the hub
THINGS: dict[str, tuple[str, str]] = {
    "shot": ("Screenshot", "\ue722"),
    "shot text": ("Copy text", "\ue8d2"),
    "shot gif": ("Record a GIF", "\ue714"),
    "shot again": ("The same part again", "\ue72c"),
    "shot wait 5": ("Screenshot in 5 seconds", "\ue823"),
    "shot color": ("Copy a color", "\ue790"),
    "shot pin": ("Pin a part of the screen", "\ue718"),
    "gallery": ("All screenshots", "\ue8b9"),
    "games": ("Games", "\ue7fc"),
    "habits": ("Habits", "\ue73e"),
    "todo": ("To-do", "\ue9d5"),
    "learn": ("Learn", "\ue7c3"),
    "walls": ("Wallpaper maker", "\ue91b"),
    "plans": ("Plans", "\ue8a9"),
    "backup": ("Backup", "\ue74e"),
    "birthdays": ("Birthdays", "\ue77b"),
    "quick": ("Quick texts", "\ue8d2"),
    "connection": ("Connection", "\ue839"),
    "beats": ("Beats", "\uec4f"),
    "ideas": ("Ideas", "\uea80"),
    "pdf": ("PDF", "\uf16a"),
    "recipes": ("Recipes", "\uec32"),
    "tidy": ("Tidy", "\uec05"),
    "diary": ("Diary", "\ue70b"),
    "sounds": ("Mix calm sounds", "\ue767"),
    "convert": ("Change pictures", "\ue895"),
    "passwords": ("Passwords", "\ue72e"),
    "do read": ("Read copied text aloud", "\ue767"),
    "calculator pay": ("Share a bill", "\ue8ef"),
    "money": ("Money", "\ue94c"),
    "work": ("Work", "\ue823"),
    "do work": ("Work clock on or off", "\ue768"),
    "prices": ("Prices", "\ue9d2"),
    "compare": ("Compare texts", "\ue8c8"),
    "weather": ("Weather", "\ue706"),
    "news": ("News", "\ue8a5"),
    "layouts": ("Window layouts", "\ue8a9"),
    "do layout 1": ("Windows: halves", "\ue8a9"),
    "do layout 3": ("Windows: three", "\ue8a9"),
    "do layout 5": ("Windows: four", "\ue8a9"),
    "do layout 8": ("Windows: all of them", "\ue8a9"),
    "do layout back": ("Windows: as before", "\ue7a7"),
    "do standby": ("Standby screen", "\ue708"),
    "do mic": ("Microphone off or on", "\ue720"),
    "do bright up": ("Brighter", "\ue706"),
    "do bright down": ("Darker", "\ue706"),
    "calculator graph": ("Graphs", "\ue9d9"),
    "colors": ("Colors", "\ue790"),
    "twins": ("Duplicate files", "\ue8c8"),
    "do mouse": ("Find my mouse", "\ue962"),
    "speed": ("Speed test", "\ue9d9"),
    "clips": ("Clipboard", "\ue8c8"),
    "files": ("Files", "\ue8b7"),
    "notepad": ("Notepad", "\ue70b"),
    "calculator": ("Calculator", "\ue8ef"),
    "clock": ("Clock", "\ue823"),
    "shelf": ("Shelf", "\ue8b7"),
    "qr": ("QR code", "\ue8ea"),
    "phone": ("Phone", "\ue8ea"),
    "ruler": ("Ruler", "\ue70f"),
    "emoji": ("Emoji and signs", "\ue734"),
    "draw": ("Draw on the screen", "\ue70f"),
    "zoom": ("Zoom in", "\ue8a3"),
    "texts": ("Change copied text", "\ue8d2"),
    "apps": ("All our apps", "\ue71d"),
    "calendar": ("Calendar", "\ue787"),
    "notes": ("Notes", "\ue718"),
    "notes new": ("New note", "\ue718"),
    "paint": ("Paint", "\ue790"),
    "music": ("Music and films", "\ue767"),
    "recorder": ("Voice recorder", "\ue720"),
    "terminal": ("Terminal", "\ue756"),
    "space": ("What fills the drive", "\ue9d2"),
    "fonts": ("Fonts", "\ue8d2"),
    "runbox": ("Run", "\ue768"),
    "do volume up": ("Louder", "\ue767"),
    "do volume down": ("Quieter", "\ue994"),
    "do password": ("New password", "\ue72e"),
    "do calm": ("Calm sounds", "\ue767"),
    "pictures": ("Picture viewer", "\ue8b9"),
    "tasks": ("Task manager", "\ue9d9"),
    "settings": ("Settings", "\ue713"),
    "theme": ("Theme maker", "\ue790"),
    "settings screentime": ("Your time", "\ue9f9"),
    "do game": ("Game mode", "\ue7fc"),
    "do overlay": ("Numbers", "\uec4a"),
    "do cards": ("Desktop cards", "\ue7f9"),
    "do wallpaper": ("Next wallpaper", "\ue8b9"),
    "do colors": ("Surprise colors", "\ue790"),
    "do sky": ("Living wallpaper", "\ue706"),
    "do dark": ("Dark or light", "\ue708"),
    "do night": ("Night light", "\ue793"),
    "do quiet": ("Do not disturb", "\ue7ed"),
    "do wificode": ("Wi-Fi code", "\ue8ea"),
    "do awake": ("Keep awake", "\ue945"),
    "key play": ("Play or pause", "\ue768"),
    "key next": ("Next song", "\ue893"),
    "key back": ("Song before", "\ue892"),
    "key mute": ("Sound on or off", "\ue767"),
    "key desktop": ("Show the desktop", "\ue7f4"),
    "lock": ("Lock the PC", "\ue72e"),
}
START = ["shot", "clips", "key play", "files", "do game", "settings", "key mute", "notepad"]
PLACES = 8
KEYS = {"key play": (0xB3,), "key next": (0xB0,), "key back": (0xB1,), "key mute": (0xAD,), "key desktop": (0x5B, 0x44)}

IN, OUT = 74.0, 196.0  # of the ring
SIDE = 440


def read() -> list[str]:
    saved = read_json(art("wheel.json"), [])
    places = [str(p) for p in saved] if isinstance(saved, list) else []
    return [places[i] if i < len(places) and places[i] and facts(places[i])[0] else START[i] for i in range(PLACES)]


def write(places: list[str]) -> None:
    write_json(art("wheel.json"), places)


def facts(what: str) -> tuple[str, str]:
    """Name and sign. A program or a page on the internet has the word open in front, a routine and a setup too."""
    if what in THINGS:
        return THINGS[what]
    kind, _, rest = what.partition(" ")
    rest = rest.strip()
    if kind == "open" and rest:
        if "://" in rest:
            return rest.split("://", 1)[1].removeprefix("www.").rstrip("/")[:26], "\ue774"
        return os.path.splitext(os.path.basename(rest.replace("\\", "/").rstrip("/")))[0][:26] or rest, "\ue8a7"
    if kind == "routine" and rest:
        return rest, "\ue916"
    if kind == "setup" and rest:
        return rest, "\ue74e"
    return "", ""


def run(what: str) -> None:
    from nebula_apps import hub, routines

    if what in KEYS:
        win.tap(*KEYS[what])
    elif what == "lock":
        win.lock()
    elif what.startswith("open "):
        path = os.path.expandvars(what[5:])
        routines.act("open", f'"{path}"' if os.path.exists(path) else what[5:])
    elif what.startswith("setup "):
        routines.act("setup", what[6:])
    elif what.startswith("routine "):
        hub.do(what)
    else:
        hub.open_app(what)


_icons: dict[str, Any] = {}


def _picture(what: str) -> Any:
    """The icon of a program of your own, or None."""
    if not what.startswith("open ") or "://" in what:
        return None
    if what not in _icons:
        icon = QFileIconProvider().icon(QFileInfo(os.path.expandvars(what[5:])))
        _icons[what] = icon.pixmap(40, 40) if os.path.exists(os.path.expandvars(what[5:])) and not icon.isNull() else None
    return _icons[what]


def _font(size: float, bold: bool = False) -> QFont:
    made = QFont()
    made.setFamilies(["Nebula UI", "Segoe Fluent Icons", "Segoe UI"])
    made.setPixelSize(max(1, round(size)))
    made.setBold(bold)
    return made


def place_at(spot: QPointF, middle: QPointF) -> int:
    """Which one is there, counted from the top and to the right. -1 in the middle."""
    x, y = spot.x() - middle.x(), spot.y() - middle.y()
    if math.hypot(x, y) < IN * 0.55:
        return -1
    turn = math.degrees(math.atan2(x, -y)) % 360
    return int((turn + 180 / PLACES) // (360 / PLACES)) % PLACES


def _wedge(middle: QPointF, index: int, inner: float, outer: float) -> QPainterPath:
    step = 360 / PLACES
    start = 90 - index * step + step / 2  # Qt counts from three o'clock and to the left
    big = QRectF(middle.x() - outer, middle.y() - outer, 2 * outer, 2 * outer)
    small = QRectF(middle.x() - inner, middle.y() - inner, 2 * inner, 2 * inner)
    gap = 1.1
    path = QPainterPath()
    path.arcMoveTo(big, start - gap)
    path.arcTo(big, start - gap, -(step - 2 * gap))
    path.arcTo(small, start - step + gap * outer / inner, step - 2 * gap * outer / inner)
    path.closeSubpath()
    return path


def draw(paint: QPainter, middle: QPointF, places: list[str], over: int, grown: float = 1.0, words: str = "") -> None:
    paint.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    paint.save()
    paint.translate(middle)
    paint.scale(0.8 + 0.2 * grown, 0.8 + 0.2 * grown)
    zero = QPointF(0, 0)
    for index, what in enumerate(places):
        chosen = index == over
        shape = _wedge(zero, index, IN, OUT + (9 if chosen else 0))
        paint.setPen(QPen(look.gradient(-OUT, -OUT, OUT, OUT, 255 if chosen else 120), 1.5))
        if chosen:
            paint.setBrush(look.gradient(-OUT, -OUT, OUT, OUT, 225))
        else:
            back = QRadialGradient(zero, OUT)
            back.setColorAt(0.3, QColor(6, 10, 28, 236))
            back.setColorAt(1, QColor(10, 16, 42, 226))
            paint.setBrush(back)
        paint.drawPath(shape)
        turn = math.radians(index * 360 / PLACES)
        far = (IN + OUT) / 2 + (4 if chosen else 0)
        spot = QPointF(math.sin(turn) * far, -math.cos(turn) * far)
        name, sign = facts(what)
        if picture := _picture(what):
            paint.drawPixmap(QRectF(spot.x() - 15, spot.y() - 26, 30, 30), picture, QRectF(picture.rect()))
        else:
            paint.setFont(_font(24))
            paint.setPen(QColor("#ffffff") if chosen else QColor(look.colors[0]).lighter(125))
            paint.drawText(QRectF(spot.x() - 24, spot.y() - 28, 48, 34), Qt.AlignmentFlag.AlignCenter, sign)
        letters = _font(11, chosen)
        measure = QFontMetricsF(letters)
        paint.setFont(letters)
        paint.setPen(QColor(TEXT))
        for i, line in enumerate(_two(name, measure, 80)):
            paint.drawText(QRectF(spot.x() - 48, spot.y() + 9 + i * 13, 96, 14), Qt.AlignmentFlag.AlignCenter, line)
    paint.setPen(QPen(look.gradient(-IN, -IN, IN, IN, 200), 1.5))
    paint.setBrush(QColor(5, 8, 22, 240))
    paint.drawEllipse(zero, IN - 7, IN - 7)
    name = facts(places[over])[0] if 0 <= over < len(places) else words
    letters = _font(13, True)
    lines = _two(name, QFontMetricsF(letters), 104)
    paint.setFont(letters)
    paint.setPen(QColor("#ffffff") if over >= 0 else QColor(SOFT))
    for i, line in enumerate(lines):
        paint.drawText(QRectF(-54, -9 * len(lines) + i * 18, 108, 18), Qt.AlignmentFlag.AlignCenter, line)
    paint.restore()


def _two(name: str, measure: QFontMetricsF, room: float) -> list[str]:
    """One line, or two when it is long."""
    if measure.horizontalAdvance(name) <= room or " " not in name:
        return [measure.elidedText(name, Qt.TextElideMode.ElideRight, room)]
    parts = name.split(" ")
    best = min(range(1, len(parts)), key=lambda i: max(measure.horizontalAdvance(" ".join(parts[:i])), measure.horizontalAdvance(" ".join(parts[i:]))))
    return [measure.elidedText(" ".join(p), Qt.TextElideMode.ElideRight, room) for p in (parts[:best], parts[best:])]


class Wheel(QWidget):
    now: "Wheel | None" = None

    def __init__(self) -> None:
        super().__init__(None, win.TOOL | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.NoDropShadowWindowHint)
        Wheel.now = self
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setMouseTracking(True)
        self.setWindowTitle("Wheel")
        self.setFixedSize(SIDE, SIDE)
        if win.LINUX and not win.clear():
            self.setMask(QRegion(QRect(SIDE // 2 - int(OUT) - 1, SIDE // 2 - int(OUT) - 1, 2 * int(OUT) + 3, 2 * int(OUT) + 3), QRegion.RegionType.Ellipse))
        self.places = read()
        self.back = win.active_window()
        self.over = -1
        self.held = win.held()  # opened with the keys and they are still down: letting go is a choice too
        self.spot = QCursor.pos()
        screen = QApplication.screenAt(self.spot) or QApplication.primaryScreen()
        room = screen.geometry() if screen else self.rect()
        half = SIDE // 2
        x = max(room.left() + half, min(self.spot.x(), room.right() - half))
        y = max(room.top() + half, min(self.spot.y(), room.bottom() - half))
        self.move(x - half, y - half)
        self.grown = 0.0
        self.film = QVariantAnimation(self)
        self.film.setDuration(130)
        self.film.setStartValue(0.0)
        self.film.setEndValue(1.0)
        self.film.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.film.valueChanged.connect(self._grow)
        self.look_ = QTimer(self)
        self.look_.setInterval(25)
        self.look_.timeout.connect(self._look)

    def _grow(self, value: float) -> None:
        self.grown = value
        self.setWindowOpacity(min(1.0, 0.3 + value))
        self.update()

    def come(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()
        win.to_front(int(self.winId()))
        self.film.start()
        self.look_.start()

    def _look(self) -> None:
        """The mouse counts outside the ring too, so that a quick move in one direction is enough."""
        spot = QCursor.pos()
        moved = (spot - self.spot).manhattanLength() > 12
        over = place_at(QPointF(self.mapFromGlobal(spot)), QPointF(SIDE / 2, SIDE / 2)) if moved else self.over
        if over != self.over:
            self.over = over
            self.update()
        if self.held and not win.held():
            self.held = False
            if moved and self.over >= 0:
                self.pick(self.over)

    def pick(self, index: int) -> None:
        what = self.places[index]
        back = self.back
        self.close()
        if what in KEYS or what.startswith(("shot", "clips")):
            # These are about the window you were in
            if back:
                win.to_front(back)
        QTimer.singleShot(90, lambda: run(what))

    def mousePressEvent(self, a0: Any) -> None:
        spot = a0.position()
        middle = QPointF(SIDE / 2, SIDE / 2)
        far = math.hypot(spot.x() - middle.x(), spot.y() - middle.y())
        index = place_at(spot, middle)
        if a0.button() == Qt.MouseButton.RightButton:
            from nebula_apps import hub

            self.close()
            hub.open_app("settings wheel")
        elif index >= 0 and IN - 7 < far < OUT + 10:
            self.pick(index)
        else:
            self.close()

    def keyPressEvent(self, a0: Any) -> None:
        key = a0.key()
        if key == Qt.Key.Key_Escape:
            self.close()
        elif Qt.Key.Key_1 <= key <= Qt.Key.Key_8:
            self.pick(key - Qt.Key.Key_1)
        elif key in (Qt.Key.Key_Right, Qt.Key.Key_Down, Qt.Key.Key_Left, Qt.Key.Key_Up):
            step = 1 if key in (Qt.Key.Key_Right, Qt.Key.Key_Down) else -1
            self.over = (self.over + step) % PLACES if self.over >= 0 else 0
            self.spot = QCursor.pos()  # the mouse counts again when it moves
            self.update()
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space) and self.over >= 0:
            self.pick(self.over)

    def changeEvent(self, a0: Any) -> None:
        super().changeEvent(a0)
        if a0.type() == QEvent.Type.ActivationChange and self.isVisible() and not self.isActiveWindow() and self.grown > 0.5:
            QTimer.singleShot(0, self._gone)

    def _gone(self) -> None:
        try:
            if not self.isActiveWindow():
                self.close()
        except RuntimeError:
            pass

    def closeEvent(self, a0: Any) -> None:
        self.look_.stop()
        if Wheel.now is self:
            Wheel.now = None
        super().closeEvent(a0)

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        draw(paint, QPointF(SIDE / 2, SIDE / 2), self.places, self.over, self.grown, "Pick one")
        paint.end()


def toggle() -> None:
    if Wheel.now:
        Wheel.now.close()
    else:
        Wheel().come()


class WheelView(QWidget):
    """The wheel in Settings. Click a place to change it."""

    picked = pyqtSignal(int)

    def __init__(self, places: list[str], at: int):
        super().__init__()
        self.places, self.at, self.over = places, at, -1
        self.setFixedHeight(410)
        self.setMouseTracking(True)
        self.setAccessibleName("The wheel")

    def _place(self, spot: QPointF) -> int:
        middle = QPointF(self.width() / 2, self.height() / 2)
        far = math.hypot(spot.x() - middle.x(), spot.y() - middle.y())
        return place_at(spot, middle) if IN - 7 < far < OUT + 9 else -1

    def mouseMoveEvent(self, a0: Any) -> None:
        self.over = self._place(a0.position())
        self.setCursor(Qt.CursorShape.PointingHandCursor if self.over >= 0 else Qt.CursorShape.ArrowCursor)

    def mousePressEvent(self, a0: Any) -> None:
        index = self._place(a0.position())
        if index >= 0:
            self.picked.emit(index)

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        draw(paint, QPointF(self.width() / 2, self.height() / 2), self.places, self.at)
        paint.end()
