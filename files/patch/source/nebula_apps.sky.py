"""A wallpaper that lives: stars, snow, rain and more, between your wallpaper and your windows. Off until you want it."""

import logging
import math
import random
from typing import Any

from PyQt6.QtCore import QObject, QPointF, QRect, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QGuiApplication, QLinearGradient, QPainter, QPen, QRadialGradient, QRegion
from PyQt6.QtWidgets import QWidget

from nebula_apps import win
from nebula_apps.look import look

log = logging.getLogger("nebula")
KINDS = {"stars": "Stars", "snow": "Snow", "fireflies": "Fireflies", "rain": "Rain", "bubbles": "Bubbles", "embers": "Embers", "petals": "Petals", "meteors": "Shooting stars"}
COUNT = {"stars": 75, "snow": 60, "fireflies": 24, "rain": 55, "bubbles": 20, "embers": 38, "petals": 30, "meteors": 6}
MANY = {"few": 0.5, "some": 1.0, "many": 1.9}
BEAT = 50  # milliseconds between two pictures


def there() -> bool:
    if not win.LINUX:
        return True
    from nebula_bar.desk import wayland

    return not wayland() and win.clear()  # without a compositor it would be black


def kind() -> str:
    now = str(win.reg_get(win.OWN_KEY, "Sky", "") or "")
    return now if now in KINDS else ""


def put(what: str) -> None:
    win.reg_set(win.OWN_KEY, "Sky", what)


def much() -> str:
    now = str(win.reg_get(win.OWN_KEY, "SkyMany", "some"))
    return now if now in MANY else "some"


class Dot:
    __slots__ = ("x", "y", "size", "speed", "phase", "color", "way")

    def __init__(self, wide: int, high: int, what: str):
        self.x, self.y = random.uniform(0, wide), random.uniform(0, high)
        self.phase, self.color, self.way = random.uniform(0, 6.28), random.randrange(3), random.uniform(0, 6.28)
        self.size = {"stars": random.choice((0.9, 1.1, 1.4, 2.1)), "snow": random.uniform(1.4, 3.6), "fireflies": random.uniform(1.6, 2.8), "rain": random.uniform(9, 20), "bubbles": random.uniform(5, 17), "embers": random.uniform(1.0, 2.6), "petals": random.uniform(4, 8), "meteors": random.uniform(70, 170)}[what]
        self.speed = {"stars": random.uniform(0.02, 0.07), "snow": self.size * 0.42, "fireflies": random.uniform(0.25, 0.7), "rain": self.size * 1.15, "bubbles": 0.35 + 7 / self.size * 0.5, "embers": random.uniform(0.7, 2.0), "petals": random.uniform(0.7, 1.7), "meteors": random.uniform(11, 21)}[what]


class Sky(QWidget):
    """One screen of it. Clicks go through it to the desktop."""

    def __init__(self, screen: Any, what: str, share: float):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnBottomHint | Qt.WindowType.WindowTransparentForInput | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("Nebula sky")
        self.setGeometry(screen.geometry())
        self.what, self.time = what, 0.0
        room = self.width() * self.height() / (1920 * 1080)
        self.dots = [Dot(self.width(), self.height(), what) for _ in range(round(COUNT[what] * share * min(2.0, room)))]
        self.fall: list[float] | None = None  # a shooting star: x, y, direction, how far, how long
        self.rest = random.uniform(6, 16)
        self.covered = False

    def _box(self, dot: Dot) -> QRect:
        if self.what == "rain":  # a thin line that leans a little
            return QRectF(dot.x - dot.size * 0.16 - 2, dot.y - dot.size - 2, dot.size * 0.16 + 4, dot.size + 4).toAlignedRect()
        if self.what == "meteors":
            return QRectF(dot.x - 4, dot.y - dot.size * 0.62 - 4, dot.size * 0.79 + 8, dot.size * 0.62 + 8).toAlignedRect()
        far = dot.size * {"fireflies": 7, "embers": 4, "bubbles": 1.1, "petals": 1.2}.get(self.what, 1.6) + 2
        return QRectF(dot.x - far, dot.y - far, 2 * far, 2 * far).toAlignedRect()

    def _tail(self) -> tuple[QPointF, QPointF]:
        x, y, way, far, _ = self.fall or [0, 0, 0, 0, 1]
        head = QPointF(x + math.cos(way) * far, y + math.sin(way) * far)
        back = min(far, 170)
        return head, QPointF(head.x() - math.cos(way) * back, head.y() - math.sin(way) * back)

    def step(self) -> None:
        self.time += BEAT / 1000
        dirty = QRegion()
        for dot in self.dots:
            if self.what == "stars":
                before = math.sin(dot.phase)
                dot.phase += dot.speed
                if abs(before) > 0.985:
                    continue  # it hardly changes now, so there is nothing to draw
                dirty += self._box(dot)
                continue
            dirty += self._box(dot)
            if self.what == "snow":
                dot.phase += 0.03
                dot.y += dot.speed
                dot.x += math.sin(dot.phase) * 0.35
                if dot.y > self.height() + 6:
                    dot.y, dot.x = -6, random.uniform(0, self.width())
            elif self.what == "rain":
                dot.y += dot.speed
                dot.x -= dot.speed * 0.16
                if dot.y > self.height() + dot.size:
                    dot.y, dot.x = -4, random.uniform(0, self.width() * 1.12)
            elif self.what in ("bubbles", "embers"):
                dot.phase += 0.045 if self.what == "bubbles" else 0.09
                dot.y -= dot.speed
                dot.x += math.sin(dot.phase * 0.7 + dot.way) * (0.3 if self.what == "bubbles" else 0.55)
                if dot.y < -dot.size * 2:
                    dot.y, dot.x = self.height() + dot.size, random.uniform(0, self.width())
            elif self.what == "petals":
                dot.phase += 0.045
                dot.way += 0.02 * math.sin(dot.phase * 0.6)
                dot.y += dot.speed
                dot.x += math.sin(dot.phase) * 0.9 - 0.35
                if dot.y > self.height() + dot.size * 2:
                    dot.y, dot.x = -dot.size * 2, random.uniform(0, self.width() * 1.1)
            elif self.what == "meteors":
                dot.x -= dot.speed * 0.79
                dot.y += dot.speed * 0.62
                if dot.y - dot.size > self.height() or dot.x + dot.size < 0:
                    dot.x, dot.y = random.uniform(0.2, 1.5) * self.width(), -random.uniform(20, 900)  # some take a while to come
            else:
                dot.phase += 0.055
                dot.way += random.uniform(-0.16, 0.16)
                dot.x = (dot.x + math.cos(dot.way) * dot.speed) % self.width()
                dot.y = (dot.y + math.sin(dot.way) * dot.speed) % self.height()
            dirty += self._box(dot)
        if self.what == "stars":
            if self.fall is None:
                self.rest -= BEAT / 1000
                if self.rest <= 0:
                    self.fall = [random.uniform(0.1, 0.8) * self.width(), random.uniform(0.02, 0.4) * self.height(), random.uniform(0.25, 0.7), 0.0, random.uniform(320, 620)]
            else:
                dirty += self._around()
                self.fall[3] += 26
                if self.fall[3] > self.fall[4] + 170:
                    self.fall, self.rest = None, random.uniform(9, 26)
                else:
                    dirty += self._around()
        self.update(dirty)

    def _around(self) -> QRect:
        head, tail = self._tail()
        return QRectF(head, tail).normalized().adjusted(-6, -6, 6, 6).toAlignedRect()

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint.setPen(Qt.PenStyle.NoPen)
        mine = a0.region()
        colors = [QColor(c).lighter(150) for c in look.colors]
        for dot in self.dots:
            if not mine.intersects(self._box(dot)):
                continue
            spot = QPointF(dot.x, dot.y)
            light = 0.5 + 0.5 * math.sin(dot.phase)
            if self.what == "fireflies":
                glow = QRadialGradient(spot, dot.size * 7)
                color = QColor(colors[dot.color])
                color.setAlphaF(0.55 * light)
                glow.setColorAt(0, color)
                color.setAlphaF(0.0)
                glow.setColorAt(1, color)
                paint.setBrush(glow)
                paint.drawEllipse(spot, dot.size * 7, dot.size * 7)
                paint.setBrush(QColor(255, 255, 240, round(230 * light)))
                paint.drawEllipse(spot, dot.size * 0.7, dot.size * 0.7)
            elif self.what == "rain":
                color = QColor(colors[dot.color])
                color.setAlpha(round(40 + 5 * dot.size))
                paint.setPen(QPen(color, 1.3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                paint.drawLine(spot, QPointF(dot.x + dot.size * -0.16 + dot.size * 0.32, dot.y - dot.size))
                paint.setPen(Qt.PenStyle.NoPen)
            elif self.what == "bubbles":
                color = QColor(colors[dot.color])
                color.setAlpha(26)
                paint.setBrush(color)
                color.setAlpha(120)
                paint.setPen(QPen(color, 1.3))
                paint.drawEllipse(spot, dot.size, dot.size)
                paint.setPen(Qt.PenStyle.NoPen)
                paint.setBrush(QColor(255, 255, 255, 130))
                paint.drawEllipse(QPointF(dot.x - dot.size * 0.36, dot.y - dot.size * 0.4), dot.size * 0.15, dot.size * 0.15)
            elif self.what == "petals":
                color = QColor(colors[dot.color])
                color.setAlpha(150)
                paint.save()
                paint.translate(spot)
                paint.rotate(math.degrees(dot.way) + 40 * math.sin(dot.phase))
                paint.scale(1, 0.35 + 0.3 * light)  # it turns in the air
                paint.setBrush(color)
                paint.drawEllipse(QPointF(0, 0), dot.size, dot.size * 0.62)
                paint.setBrush(QColor(255, 255, 255, 70))
                paint.drawEllipse(QPointF(-dot.size * 0.25, 0), dot.size * 0.5, dot.size * 0.26)
                paint.restore()
            elif self.what == "meteors":
                tail = QPointF(dot.x + dot.size * 0.79, dot.y - dot.size * 0.62)
                line = QLinearGradient(spot, tail)
                line.setColorAt(0, QColor(255, 255, 255, 230))
                color = QColor(colors[dot.color])
                color.setAlpha(130)
                line.setColorAt(0.18, color)
                color.setAlpha(0)
                line.setColorAt(1, color)
                paint.setPen(QPen(line, 2.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                paint.drawLine(spot, tail)
                paint.setPen(Qt.PenStyle.NoPen)
            elif self.what == "embers":
                high = max(0.0, min(1.0, dot.y / max(1, self.height())))  # they go out on their way up
                glow = QRadialGradient(spot, dot.size * 4)
                color = QColor(colors[dot.color])
                color.setAlphaF(0.5 * high * (0.55 + 0.45 * light))
                glow.setColorAt(0, color)
                color.setAlphaF(0.0)
                glow.setColorAt(1, color)
                paint.setBrush(glow)
                paint.drawEllipse(spot, dot.size * 4, dot.size * 4)
                paint.setBrush(QColor(255, 240, 220, round(220 * high * (0.5 + 0.5 * light))))
                paint.drawEllipse(spot, dot.size * 0.6, dot.size * 0.6)
            else:
                color = QColor(255, 255, 255) if self.what == "snow" or dot.color == 0 else QColor(colors[dot.color])
                color.setAlpha(round(60 + 60 * dot.size / 3.6) if self.what == "snow" else round(40 + 200 * light))
                paint.setBrush(color)
                paint.drawEllipse(spot, dot.size, dot.size)
        if self.fall is not None:
            head, tail = self._tail()
            share = max(0.0, min(1.0, (self.fall[4] + 170 - self.fall[3]) / 200))
            line = QLinearGradient(head, tail)
            line.setColorAt(0, QColor(255, 255, 255, round(240 * share)))
            line.setColorAt(1, QColor(255, 255, 255, 0))
            paint.setPen(QPen(line, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            paint.drawLine(head, tail)


class Skies(QObject):
    """All screens. It rests when nobody can see it, during games, and on battery."""

    said = pyqtSignal(object)
    now: "Skies | None" = None

    def __init__(self) -> None:
        super().__init__()
        Skies.now = self
        self.list: list[Sky] = []
        self.stamp: Any = None
        self.busy = False
        self.beat = QTimer(self)
        self.beat.setInterval(BEAT)
        self.beat.timeout.connect(self._step)
        self.said.connect(self._rest)

    def look(self) -> None:
        """Every two seconds: is it wanted, are the screens the same, can it be seen."""
        what = kind() if there() else ""
        screens = [(s.name(), s.geometry()) for s in QGuiApplication.screens()]
        stamp = (what, much(), str(screens)) if what else None
        if stamp != self.stamp:
            self.stamp = stamp
            self.close()
            for screen in QGuiApplication.screens() if what else []:
                one = Sky(screen, what, MANY[much()])
                self.list.append(one)
                one.show()
                win.put_on_desktop(int(one.winId()))
            if self.list:
                self.beat.start()
        if not self.list or self.busy:
            return
        for one in self.list:
            if not win.on_desktop(int(one.winId())):
                win.put_on_desktop(int(one.winId()))  # Explorer started again
        self.busy = True
        rooms = [(one.x(), one.y(), round(one.width() * one.devicePixelRatioF()), round(one.height() * one.devicePixelRatioF())) for one in self.list]

        def work() -> None:
            rest = [True] * len(rooms)
            try:
                power = win.battery()
                if not win.full_screen() and not (power and not power[1]):
                    rest = [not win.desk_seen(*room) for room in rooms]
            except Exception:
                log.debug("The sky could not look around", exc_info=True)
            self.said.emit(rest)

        win.in_background(work)

    def _rest(self, rest: list[bool]) -> None:
        self.busy = False
        for one, covered in zip(self.list, rest):
            one.covered = covered
        if self.list and not all(rest):
            if not self.beat.isActive():
                self.beat.start()
        else:
            self.beat.stop()

    def _step(self) -> None:
        for one in self.list:
            if not one.covered:
                one.step()

    def close(self) -> None:
        self.beat.stop()
        for one in self.list:
            one.close()
            one.deleteLater()
        self.list = []


def rows() -> list[Any]:
    from nebula_apps.pages import Row

    return [
        Row("Living wallpaper", "It moves between your wallpaper and your windows, in your colors. It rests during games, on battery and when a window covers it.", "choice", kind, lambda v: put(str(v)), [("Off", ""), *((name, key) for key, name in KINDS.items())], "live animated wallpaper stars snow fireflies particles"),
        Row("How much of it", "", "choice", much, lambda v: win.reg_set(win.OWN_KEY, "SkyMany", str(v)), [("A little", "few"), ("Normal", "some"), ("A lot", "many")], "live wallpaper stars snow"),
    ]
