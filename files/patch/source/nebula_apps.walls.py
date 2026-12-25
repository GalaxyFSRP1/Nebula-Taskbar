"""Makes wallpapers in your colors. Each one is new, because it starts from a number nobody picked."""

import math
import os
import random
import time
from typing import Any

from PyQt6.QtCore import QPointF, QRect, QRectF, Qt
from PyQt6.QtGui import QColor, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PyQt6.QtWidgets import QFileDialog, QHBoxLayout, QVBoxLayout, QWidget

from nebula_apps import win
from nebula_apps.look import Combo, NebulaWindow, Switch, art, button, label, look, mark, toast

KINDS = {"nebula": "Nebula", "aurora": "Aurora", "hills": "Hills", "planet": "Planet", "lines": "Lines", "soft": "Soft"}
Colors = tuple[str, str, str]
_DEEP = QImage.Format.Format_RGBA64_Premultiplied  # so that dark skies have no stripes


def _smooth(t: float) -> float:
    return t * t * (3 - 2 * t)


class Noise:
    """Soft hills of chance, between 0 and 1."""

    def __init__(self, chance: random.Random):
        self.spots = [chance.random() for _ in range(4096)]

    def at(self, x: float, y: float) -> float:
        left, top = math.floor(x), math.floor(y)
        a, b = _smooth(x - left), _smooth(y - top)
        spots = self.spots
        one, two = (left * 57 + top * 113) & 4095, (left * 57 + top * 113 + 113) & 4095
        up = spots[one] + (spots[(one + 57) & 4095] - spots[one]) * a
        down = spots[two] + (spots[(two + 57) & 4095] - spots[two]) * a
        return up + (down - up) * b

    def rough(self, x: float, y: float, many: int = 4) -> float:
        """Big hills with smaller ones on them."""
        found, strong, whole = 0.0, 0.5, 0.0
        for _ in range(many):
            found += self.at(x, y) * strong
            whole += strong
            x, y, strong = x * 2.03 + 17.1, y * 2.03 + 5.7, strong * 0.5
        return found / whole


def _rgb(color: str) -> tuple[int, int, int]:
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


def between(colors: Colors, share: float) -> tuple[float, float, float]:
    share = min(1.0, max(0.0, share)) * 2
    a, b = (_rgb(colors[0]), _rgb(colors[1])) if share < 1 else (_rgb(colors[1]), _rgb(colors[2]))
    share -= share >= 1
    return a[0] + (b[0] - a[0]) * share, a[1] + (b[1] - a[1]) * share, a[2] + (b[2] - a[2]) * share


def _night(color: str, light: float) -> QColor:
    r, g, b = _rgb(color)
    return QColor(round(r * light), round(g * light), round(b * light))


def _shine(color: tuple[float, float, float] | str, alpha: float) -> QColor:
    r, g, b = _rgb(color) if isinstance(color, str) else color
    return QColor(min(255, round(r)), min(255, round(g)), min(255, round(b)), min(255, max(0, round(alpha * 255))))


def _glow(paint: QPainter, x: float, y: float, far: float, color: tuple[float, float, float] | str, alpha: float, core: float = 0.0) -> None:
    light = QRadialGradient(QPointF(x, y), far)
    for step in range(9):  # falls like real light, not in a straight line
        t = step / 8
        light.setColorAt(core + (1 - core) * t, _shine(color, alpha * (1 - _smooth(t)) ** 1.6))
    paint.setPen(Qt.PenStyle.NoPen)
    paint.setBrush(light)
    paint.drawEllipse(QPointF(x, y), far, far)


def _clouds(noise: Noise, colors: Colors, wide: int, high: int, strong: float = 1.0) -> QImage:
    """Fog that was stirred. Worked out small, because it is soft anyway, and made bigger in steps."""
    small_wide = 200
    small_high = max(20, round(small_wide * high / wide))
    made = QImage(small_wide, small_high, QImage.Format.Format_RGB888)
    made.fill(0)
    data = bytearray()
    zoom = 3.0 / small_wide
    for y in range(small_high):
        for x in range(small_wide):
            a, b = x * zoom, y * zoom
            pull = noise.rough(a + 1.7, b + 9.2, 3)
            push = noise.rough(a + 8.3 + pull, b + 2.8 - pull, 3)
            fog = noise.rough(a + 2.2 * pull, b + 2.2 * push, 5)
            thick = max(0.0, (fog - 0.40) * 2.9)
            r, g, b_ = between(colors, 0.5 + (pull - 0.5) * 2.6 + (x / small_wide - 0.5) * 0.7)
            light = min(1.25, thick**1.7) * strong
            veins = max(0.0, 1 - abs(push - 0.5) * 9) * thick * 0.35 * strong
            data += bytes((min(255, int(6 + r * light + 255 * veins * light)), min(255, int(8 + g * light + 230 * veins * light)), min(255, int(18 + b_ * light + 255 * veins * light))))
    made = QImage(bytes(data), small_wide, small_high, small_wide * 3, QImage.Format.Format_RGB888).convertToFormat(_DEEP)
    while made.width() * 2 < wide:
        made = made.scaled(made.width() * 2, made.height() * 2, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    return made.scaled(wide, high, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)


def _stars(paint: QPainter, chance: random.Random, wide: int, high: int, many: int, colors: Colors, floor: float = 1.0) -> None:
    unit = high / 1080
    paint.setPen(Qt.PenStyle.NoPen)
    for _ in range(many):
        x, y = chance.random() * wide, chance.random() * high * floor
        big = chance.random() ** 9
        size = (0.55 + big * 2.1) * unit
        color = tuple(255 * 0.72 + c * 0.28 for c in between(colors, chance.random()))
        paint.setBrush(_shine(color, 0.25 + 0.7 * chance.random()))  # type: ignore[arg-type]
        paint.drawEllipse(QPointF(x, y), size, size)
        if big > 0.55:
            _glow(paint, x, y, size * 9, color, 0.35)  # type: ignore[arg-type]


def _sky(paint: QPainter, wide: int, high: int, top: QColor, low: QColor) -> None:
    fall = QLinearGradient(0, 0, 0, high)
    fall.setColorAt(0, top)
    fall.setColorAt(1, low)
    paint.fillRect(QRect(0, 0, wide, high), fall)


def _nebula(paint: QPainter, chance: random.Random, colors: Colors, wide: int, high: int) -> None:
    paint.drawImage(0, 0, _clouds(Noise(chance), colors, wide, high))
    paint.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
    for _ in range(3):
        _glow(paint, wide * chance.uniform(0.15, 0.85), high * chance.uniform(0.15, 0.85), high * chance.uniform(0.2, 0.45), between(colors, chance.random()), 0.20)
    _stars(paint, chance, wide, high, 520, colors)


def _aurora(paint: QPainter, chance: random.Random, colors: Colors, wide: int, high: int) -> None:
    noise = Noise(chance)
    _sky(paint, wide, high, _night(colors[1], 0.035), _night(colors[0], 0.14))
    _stars(paint, chance, wide, high, 380, colors, 0.75)
    paint.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
    step = max(1.0, wide / 640)
    for band in range(3):
        base, tall, turn = high * chance.uniform(0.50, 0.74), high * chance.uniform(0.35, 0.60), chance.random() * 9
        x = 0.0
        while x < wide:
            t = x / wide
            foot = base + (noise.rough(t * 2.2 + turn, band * 7.0, 3) - 0.5) * high * 0.5
            ray = noise.at(t * 60 + turn * 3, band * 3.0) * 0.6 + noise.at(t * 17 + turn, 50.0 + band) * 0.4
            strong = _smooth(min(1.0, max(0.0, noise.at(t * 3.1 + turn, 20.0 + band) * 1.7 - 0.35))) * (0.10 + 0.32 * ray)
            top = foot - tall * (0.55 + 0.6 * ray)
            light = QLinearGradient(0, foot + high * 0.03, 0, top)
            light.setColorAt(0, _shine(colors[0], 0))
            light.setColorAt(0.07, _shine(colors[0], strong))
            light.setColorAt(0.40, _shine(colors[1], strong * 0.55))
            light.setColorAt(0.75, _shine(colors[2], strong * 0.20))
            light.setColorAt(1, _shine(colors[2], 0))
            paint.fillRect(QRectF(x, top, step + 0.6, foot + high * 0.03 - top), light)
            x += step
    paint.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
    for far in range(2):
        _ridge(paint, noise, wide, high, 0.86 + far * 0.07, 0.10, 3.4 + far * 1.5, 70.0 + far * 9, _night(colors[0], 0.06 - far * 0.04))


def _ridge(paint: QPainter, noise: Noise, wide: int, high: int, at: float, tall: float, zoom: float, row: float, color: QColor | QLinearGradient) -> None:
    line = QPainterPath(QPointF(0, high))
    step = max(2.0, wide / 700)
    x = 0.0
    while x <= wide + step:
        line.lineTo(x, high * (at + (0.5 - noise.rough(x / wide * zoom + row, row, 5)) * 2 * tall))
        x += step
    line.lineTo(wide + step, high)
    line.closeSubpath()
    paint.setPen(Qt.PenStyle.NoPen)
    paint.setBrush(color)
    paint.drawPath(line)


def _hills(paint: QPainter, chance: random.Random, colors: Colors, wide: int, high: int) -> None:
    noise = Noise(chance)
    fall = QLinearGradient(0, 0, 0, high * 0.8)
    fall.setColorAt(0, _night(colors[0], 0.22))
    fall.setColorAt(0.5, _night(colors[1], 0.62))
    fall.setColorAt(1, _shine(colors[2], 1))
    paint.fillRect(QRect(0, 0, wide, high), fall)
    _stars(paint, chance, wide, high, 140, colors, 0.35)
    x, y, big = wide * chance.uniform(0.25, 0.75), high * chance.uniform(0.34, 0.5), high * chance.uniform(0.07, 0.12)
    _glow(paint, x, y, big * 5, tuple(c * 0.5 + 128 for c in _rgb(colors[2])), 0.55)  # type: ignore[arg-type]
    paint.setBrush(_shine(tuple(c * 0.25 + 191 for c in _rgb(colors[2])), 1))  # type: ignore[arg-type]
    paint.drawEllipse(QPointF(x, y), big, big)
    rows = 6
    for row in range(rows):
        t = row / (rows - 1)
        near = between((colors[2], colors[1], colors[0]), t)
        light = 0.72 * (1 - t) ** 1.5 + 0.035
        at = 0.56 + t * 0.36
        fog = QLinearGradient(0, high * (at - 0.12), 0, high * (at + 0.22))
        fog.setColorAt(0, _shine(tuple(c * light for c in near), 1))  # type: ignore[arg-type]
        fog.setColorAt(1, _shine(tuple(c * min(1.0, light * 1.5 + 0.05 * (1 - t)) for c in near), 1))  # type: ignore[arg-type]
        _ridge(paint, noise, wide, high, at, 0.17 - t * 0.05, 1.6 + t * 1.6, 30.0 + row * 11.3, fog)


def _planet(paint: QPainter, chance: random.Random, colors: Colors, wide: int, high: int) -> None:
    noise = Noise(chance)
    paint.drawImage(0, 0, _clouds(noise, colors, wide, high, 0.34))
    _stars(paint, chance, wide, high, 460, colors)
    big = high * chance.uniform(0.24, 0.34)
    x, y = wide * chance.choice((chance.uniform(0.26, 0.4), chance.uniform(0.6, 0.74))), high * chance.uniform(0.42, 0.58)
    lit = -1 if x > wide / 2 else 1  # the light comes from the middle of the screen
    _glow(paint, x + lit * big * 0.12, y - big * 0.08, big * 1.7, colors[0], 0.42, 0.5)
    lean = chance.uniform(-24, -10) * lit
    rings = [(0.012 + 0.03 * chance.random(), chance.uniform(0.25, 0.8)) for _ in range(12)] if chance.random() < 0.6 else []

    def ring(front: bool) -> None:
        paint.save()
        paint.translate(x, y)
        paint.rotate(lean)
        paint.setBrush(Qt.BrushStyle.NoBrush)
        far = 1.32
        for thick, strong in rings:
            far += thick + 0.022
            paint.setPen(QPen(_shine(between(colors, (far - 1.3) * 1.3), strong * 0.8), max(1.0, thick * big * 0.9), Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
            paint.drawArc(QRectF(-far * big, -far * big * 0.24, 2 * far * big, 2 * far * big * 0.24), 180 * 16 if front else 0, 180 * 16)
        paint.restore()

    ring(False)
    paint.save()
    ball = QPainterPath()
    ball.addEllipse(QPointF(x, y), big, big)
    paint.setClipPath(ball)
    paint.fillPath(ball, _night(colors[1], 0.55))
    paint.translate(x, y)
    paint.rotate(lean)
    stripe = -1.0
    while stripe < 1:  # bands of clouds, like on Jupiter
        thick = chance.uniform(0.03, 0.15)
        paint.fillRect(QRectF(-big, stripe * big, 2 * big, thick * big + 1), _shine(tuple(c * chance.uniform(0.55, 1.05) for c in between(colors, noise.at(stripe * 2.4 + 5, 3.0) * 1.3 - 0.15)), 0.75))  # type: ignore[arg-type]
        stripe += thick
    paint.restore()
    paint.save()
    paint.setClipPath(ball)
    dark = QRadialGradient(QPointF(x + lit * big * 0.5, y - big * 0.42), big * 1.75)
    dark.setColorAt(0, QColor(255, 255, 255, 60))
    dark.setColorAt(0.28, QColor(0, 0, 0, 0))
    dark.setColorAt(0.68, QColor(2, 3, 12, 190))
    dark.setColorAt(1, QColor(2, 3, 12, 250))
    paint.fillPath(ball, dark)
    paint.restore()
    ring(True)
    if chance.random() < 0.75:
        a, small = chance.uniform(0.6, 2.4), big * chance.uniform(0.07, 0.14)
        mx, my = x + lit * math.cos(a) * big * 2.1 + lit * big, y - math.sin(a) * big * 1.1
        moon = QRadialGradient(QPointF(mx + lit * small * 0.4, my - small * 0.4), small * 1.7)
        moon.setColorAt(0, _shine(tuple(c * 0.4 + 140 for c in _rgb(colors[2])), 1))  # type: ignore[arg-type]
        moon.setColorAt(1, QColor(4, 5, 16))
        paint.setPen(Qt.PenStyle.NoPen)
        paint.setBrush(moon)
        paint.drawEllipse(QPointF(mx, my), small, small)


def _lines(paint: QPainter, chance: random.Random, colors: Colors, wide: int, high: int) -> None:
    noise = Noise(chance)
    _sky(paint, wide, high, _night(colors[0], 0.05), _night(colors[2], 0.09))
    _glow(paint, wide * 0.5, high * 0.55, wide * 0.5, colors[1], 0.24)
    paint.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
    paint.setBrush(Qt.BrushStyle.NoBrush)
    many, step = 64, wide / 160
    tilt = chance.uniform(-0.25, 0.25)
    for i in range(many):
        t = i / (many - 1)
        line = QPainterPath()
        for k in range(162):
            x = k * step
            a = x / wide
            pinch = 0.12 + 0.88 * noise.at(a * 1.7 + 3, 4.0) ** 1.4
            y = high * (0.5 + tilt * (a - 0.5) + (noise.at(a * 1.5 + 9, 1.0) - 0.5) * 0.62 + (t - 0.5) * 1.25 * pinch + math.sin(a * 5 + t * 3) * 0.035)
            line.lineTo(x, y) if k else line.moveTo(x, y)
        r, g, b = between(colors, t)
        fade = QLinearGradient(0, 0, wide, 0)
        middle = 0.2 + 0.6 * noise.at(t * 5, 8.0)
        for at, strong in ((0, 0.22), (middle, 0.95), (1, 0.25)):
            fade.setColorAt(at, _shine((r, g, b), strong))
        paint.setPen(QPen(fade, 1.7 * high / 1080))
        paint.drawPath(line)


def _soft(paint: QPainter, chance: random.Random, colors: Colors, wide: int, high: int) -> None:
    paint.fillRect(QRect(0, 0, wide, high), _night(colors[1], 0.30))
    for i in range(9):
        color = between(colors, (i % 3) / 2 + chance.uniform(-0.12, 0.12))
        dim = chance.uniform(0.7, 1.12)
        _glow(paint, wide * chance.uniform(-0.05, 1.05), high * chance.uniform(-0.1, 1.1), wide * chance.uniform(0.24, 0.44), tuple(c * dim for c in color), 0.72)  # type: ignore[arg-type]
    _glow(paint, wide * chance.uniform(0.2, 0.8), high * chance.uniform(0.9, 1.2), wide * 0.45, _night(colors[0], 0.04).getRgb()[:3], 0.85)  # type: ignore[arg-type]


_DRAW = {"nebula": _nebula, "aurora": _aurora, "hills": _hills, "planet": _planet, "lines": _lines, "soft": _soft}


def make(kind: str, colors: Colors, number: int, wide: int, high: int) -> QImage:
    """The same number always gives the same picture, in every size."""
    chance = random.Random(f"{kind} {number}")
    image = QImage(wide, high, _DEEP)
    image.fill(QColor(4, 6, 15))
    paint = QPainter(image)
    paint.setRenderHint(QPainter.RenderHint.Antialiasing)
    paint.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    _DRAW.get(kind, _nebula)(paint, chance, colors, wide, high)
    paint.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
    # A little sand on it. Without it, a slow change from dark to darker shows steps on most screens
    sand = QImage(random.Random(1).randbytes(256 * 256), 256, 256, 256, QImage.Format.Format_Grayscale8).copy()
    paint.setOpacity(0.012)
    for y in range(0, high, 256):
        for x in range(0, wide, 256):
            paint.drawImage(x, y, sand)  # not as a QPixmap, because this runs behind the window
    paint.end()
    return image.convertToFormat(QImage.Format.Format_RGB32)


_kept: list[tuple[Any, QImage]] = []  # the last few small ones, so that going back and opening it again cost nothing


def small(kind: str, colors: Colors, number: int, wide: int, high: int) -> QImage:
    key = (kind, colors, number, wide, high)
    if found := next((image for k, image in _kept if k == key), None):
        return found
    image = make(*key)
    _kept[:] = [(key, image), *_kept][:6]
    return image


_last = [0]  # the number you saw last


def folder() -> str:
    made = os.path.join(win.known_folder("Pictures"), "Nebula wallpapers")
    os.makedirs(made, exist_ok=True)
    return made


def screen_size() -> tuple[int, int]:
    """In real pixels, of the biggest screen, and never more than 4K."""
    wide, high = 1920, 1080
    for screen in QGuiApplication.screens():
        size = screen.size() * screen.devicePixelRatio()
        if size.width() * size.height() > wide * high or size.height() > size.width():
            wide, high = size.width(), size.height()
    share = min(1.0, 3840 / max(wide, high))
    return round(wide * share), round(high * share)


def put(image: QImage) -> bool:
    """Makes it the wallpaper. Windows only looks again when the file has a new name, so there are two to take turns."""
    names = [art("wall-a.jpg"), art("wall-b.jpg")]
    path = names[os.path.normcase(win.wallpaper()) == os.path.normcase(names[0])]
    if not image.save(path, "JPG", 95):
        return False
    win.set_wallpaper(os.path.normpath(path))
    return True


def daily() -> bool:
    return win.reg_get(win.OWN_KEY, "WallDaily", 0) == 1


def new_day(size: tuple[int, int]) -> bool:
    """A new one for today, when that is switched on and today has none yet. Call it behind the window."""
    today = time.strftime("%Y%m%d")
    if not daily() or str(win.reg_get(win.OWN_KEY, "WallDay", "")) == today:
        return False
    win.reg_set(win.OWN_KEY, "WallDay", today)
    from nebula_apps import themes

    # When the wallpaper gives its colors to everything, new colors are what makes it a new day
    colors = themes.surprise() if look.follow else look.colors
    kind = str(win.reg_get(win.OWN_KEY, "WallKind", "") or "")
    return put(make(kind if kind in KINDS else random.choice(list(KINDS)), colors, int(today), *size))  # type: ignore[arg-type]


class View(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.image, self.busy = QImage(), False
        self.setMinimumHeight(240)

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if self.image.isNull():
            return
        size = self.image.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        room = QRectF((self.width() - size.width()) / 2, (self.height() - size.height()) / 2, size.width(), size.height())
        edge = QPainterPath()
        edge.addRoundedRect(room, 12, 12)
        paint.setClipPath(edge)
        paint.setOpacity(0.55 if self.busy else 1)
        paint.drawImage(room, self.image)
        paint.setClipping(False)
        paint.setOpacity(1)
        paint.setBrush(Qt.BrushStyle.NoBrush)
        paint.setPen(QPen(QColor(255, 255, 255, 40), 1))
        paint.drawPath(edge)


class Walls(NebulaWindow):
    app_name, app_code = "Wallpaper maker", "\ue91b"

    def __init__(self, rest: str = ""):
        super().__init__("Wallpaper maker", (980, 720), (720, 520))
        self.kind, self.number, self.colors, self.turn = "nebula", _last[0] or random.randrange(1_000_000), tuple(look.colors), 0
        self.before = ""
        self.back: list[tuple[str, int, Any]] = []
        room = QVBoxLayout()
        room.setContentsMargins(14, 2, 14, 14)
        room.setSpacing(10)
        top = QHBoxLayout()
        top.setSpacing(4)
        self.picks = {}
        for key, name in KINDS.items():
            self.picks[key] = button(name, lambda key=key: self.go(key), "nav")
            top.addWidget(self.picks[key])
        top.addStretch(1)
        from nebula_apps import themes

        self.themes = Combo()
        self.themes.setAccessibleName("Colors")
        self.themes.addItem("My colors", tuple(look.colors))
        for name, *colors in themes.THEMES:
            self.themes.addItem(name, tuple(colors))
        self.themes.activated.connect(lambda _: self.paint_with(self.themes.currentData()))
        top.addWidget(self.themes)
        top.addWidget(button("Surprise colors", lambda: self.paint_with(themes.surprise())))
        room.addLayout(top)
        self.view = View()
        room.addWidget(self.view, 1)
        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.last = button("\ue72b", self.one_back, "tool", "The one before (Left)")
        foot.addWidget(self.last)
        foot.addWidget(button("Another one", self.another, "", "Space"))
        foot.addSpacing(8)
        self.day = Switch(daily())
        self.day.setAccessibleName("A new one every day")
        self.day.changed.connect(self._daily)
        foot.addWidget(self.day)
        foot.addWidget(label("A new one every day"))
        foot.addStretch(1)
        self.undo = button("Put the old one back", self._undo)
        self.undo.hide()
        foot.addWidget(self.undo)
        foot.addWidget(button("Save", self._save, "", "Ctrl+S"))
        foot.addWidget(button("Use as wallpaper", self._use, "main"))
        room.addLayout(foot)
        self.body.addLayout(room, 1)
        self.go(rest or self.kind)

    def go(self, rest: str) -> None:
        self.kind = rest if rest in KINDS else self.kind
        for key, part in self.picks.items():
            mark(part, key == self.kind)
        if daily():
            win.reg_set(win.OWN_KEY, "WallKind", self.kind)
        self._draw()

    def paint_with(self, colors: Any) -> None:
        self.colors = tuple(colors)
        self._draw()

    def another(self) -> None:
        self.back = [*self.back, (self.kind, self.number, self.colors)][-40:]
        self.number = random.randrange(1_000_000)
        self._draw()

    def one_back(self) -> None:
        if self.back:
            kind, self.number, self.colors = self.back.pop()
            self.go(kind)

    def _draw(self) -> None:
        from nebula_apps.settings import Later

        self.turn += 1
        _last[0] = self.number
        turn, kind, colors, number = self.turn, self.kind, self.colors, self.number
        wide, high = screen_size()
        share = 1100 / max(wide, high)
        self.view.busy = True
        self.view.update()
        self.last.setEnabled(bool(self.back))

        def show(image: QImage) -> None:
            if turn == self.turn:
                self.view.image, self.view.busy = image, False
                self.view.update()

        Later(self, lambda: small(kind, colors, number, round(wide * share), round(high * share)), show)

    def _big(self, then: Any) -> None:
        from nebula_apps.settings import Later

        kind, colors, number, size = self.kind, self.colors, self.number, screen_size()
        toast(self, "One moment...")
        Later(self, lambda: then(make(kind, colors, number, *size)), lambda said: toast(self, said))

    def _use(self) -> None:
        now = win.wallpaper()
        if now and "wall-" not in os.path.basename(now):
            self.before = now
        self._big(lambda image: "It is your wallpaper now" if put(image) else "It could not be saved")
        self.undo.setVisible(bool(self.before))

    def _undo(self) -> None:
        if self.before and os.path.isfile(self.before):
            win.set_wallpaper(self.before)
            toast(self, "Your old wallpaper is back")
        self.undo.hide()

    def _save(self) -> None:
        try:
            start = folder()
        except OSError:
            start = win.known_folder("Pictures")
        path, _ = QFileDialog.getSaveFileName(self, "Save the picture", os.path.join(start, f"{KINDS[self.kind]} {self.number}.png"), "Pictures (*.png *.jpg)")
        if path:
            self._big(lambda image: "Saved" if image.save(path) else "It could not be saved there")

    def _daily(self, on: bool) -> None:
        win.reg_set(win.OWN_KEY, "WallDaily", int(on))
        if on:
            win.reg_set(win.OWN_KEY, "Slides", 0)  # one of the two is enough
            win.reg_set(win.OWN_KEY, "WallKind", self.kind)
            win.reg_set(win.OWN_KEY, "WallDay", time.strftime("%Y%m%d"))
            self._use()

    def keyPressEvent(self, a0: Any) -> None:
        if a0.key() == Qt.Key.Key_Space:
            self.another()
        elif a0.key() == Qt.Key.Key_Left:
            self.one_back()
        elif a0.key() == Qt.Key.Key_S and a0.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self._save()
        else:
            super().keyPressEvent(a0)
