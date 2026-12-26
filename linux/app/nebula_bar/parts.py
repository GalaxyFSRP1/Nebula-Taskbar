"""What is on the bar: one small class for each part, with the names config.yaml and styles.css use."""

import logging
import os
import re
import time
from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import QPoint, QPointF, QRect, QRectF, QTimer, Qt
from PyQt6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMenu, QSizePolicy, QWidget

from nebula_apps import win
from nebula_apps.look import art, look, read_json, write_json
from nebula_bar import net, power, programs
from nebula_bar.desk import desk
from nebula_bar.facts import facts, speed
from nebula_bar.notices import notices
from nebula_bar.players import players
from nebula_bar.sound import Bands, ears, sound
from nebula_bar.tray import tray

log = logging.getLogger("nebula")


def named(widget: QWidget, words: str) -> QWidget:
    """The names styles.css knows it by."""
    widget.setProperty("class", words)
    return widget


def again(widget: QWidget, words: str) -> None:
    """Other names, and the look that goes with them."""
    if widget.property("class") != words:
        widget.setProperty("class", words)
        for one in (widget, *widget.findChildren(QWidget)):
            if style := one.style():
                style.unpolish(one)
                style.polish(one)
        widget.updateGeometry()


def row(widget: QWidget) -> QHBoxLayout:
    line = QHBoxLayout(widget)
    line.setContentsMargins(0, 0, 0, 0)
    line.setSpacing(0)
    return line


class Part(QFrame):
    """A piece of the bar. on_left, on_middle and on_right say what a click does."""

    names = ""

    def __init__(self, bar: Any, name: str, options: dict[str, Any]):
        super().__init__()
        self.bar, self.name, self.options = bar, name, options
        self.wants = True  # False: nothing to show now
        named(self, f"widget {self.names}")
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)
        self.line = row(self)
        self.box = named(QFrame(), "widget-container")
        self.inside = row(self.box)
        self.line.addWidget(self.box)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.build()

    def build(self) -> None: ...

    def icon(self, sign: str, more: str = "") -> QLabel:
        made = QLabel(sign)
        named(made, f"icon {more}".strip())
        made.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.inside.addWidget(made)
        return made

    def label(self, text: str = "", more: str = "", rich: bool = False) -> QLabel:
        made = QLabel(text)
        made.setTextFormat(Qt.TextFormat.RichText if rich else Qt.TextFormat.PlainText)
        named(made, f"label {more}".strip())
        self.inside.addWidget(made)
        return made

    def want(self, on: bool) -> None:
        if on != self.wants:
            self.wants = on
            self.bar.fit_soon()

    def open(self, what: str = "") -> None:
        from nebula_bar import popups

        popups.toggle(what or self.name, self)

    def on_left(self) -> None:
        self.open()

    def on_right(self) -> None:
        self.on_left()

    def on_middle(self) -> None: ...

    def on_wheel(self, steps: int) -> None: ...

    def mousePressEvent(self, a0: Any) -> None:
        a0.accept()

    def mouseReleaseEvent(self, a0: Any) -> None:
        if not self.rect().contains(a0.position().toPoint()):
            return
        call = {Qt.MouseButton.LeftButton: self.on_left, Qt.MouseButton.RightButton: self.on_right, Qt.MouseButton.MiddleButton: self.on_middle}.get(a0.button())
        if call:
            call()

    def wheelEvent(self, a0: Any) -> None:
        if steps := a0.angleDelta().y() or a0.angleDelta().x():
            self.on_wheel(1 if steps > 0 else -1)
        a0.accept()

    def close_part(self) -> None: ...


class Button(Part):
    """Only a sign."""

    def build(self) -> None:
        found = re.search(r">(.*?)<", str(self.options.get("label", "")))
        self.sign = self.icon(found[1] if found else "\ue734")


class Home(Button):
    names = "home-widget"


class Drawer(Button):
    names = "launchpad-widget"


class Search(Button):
    names = "quick-launch-widget"


class Windows(Button):
    names = "window-switcher-widget"


class Status(Part):
    """The heart. It beats faster when the computer works harder."""

    names = "status-widget"

    def build(self) -> None:
        self.setFixedWidth(36)
        self.box.hide()
        self._size, self._beat = 1.0, 0.0
        self.timer = QTimer(self)
        self.timer.setInterval(50)
        self.timer.timeout.connect(self._step)
        self._wait = QTimer(self)
        self._wait.setSingleShot(True)
        self._wait.timeout.connect(self.timer.start)
        self._wait.start(1500)

    def _step(self) -> None:
        self._beat += 0.05
        self._size = 1 + 0.14 * max(0.0, 1 - abs(self._beat - 0.15) / 0.15) + 0.08 * max(0.0, 1 - abs(self._beat - 0.42) / 0.12)
        self.update()
        if self._beat > 0.6:
            self.timer.stop()
            self._beat, self._size = 0.0, 1.0
            self._wait.start(8000 if facts().rest else round(2400 - 18 * facts().cpu))

    def on_right(self) -> None:
        self.open("shortcuts")

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.underMouse():
            paint.setPen(Qt.PenStyle.NoPen)
            paint.setBrush(QColor(120, 180, 255, 38))
            paint.drawRoundedRect(QRectF(1, self.height() / 2 - 17, 34, 34), 9, 9)
        paint.translate(self.width() / 2, self.height() / 2 + 1)
        paint.scale(self._size * 0.92, self._size * 0.92)
        heart = QPainterPath(QPointF(0, 9))
        heart.cubicTo(-13, 0, -11, -10, -5, -9.5)
        heart.cubicTo(-2, -9.3, -0.6, -7.5, 0, -6)
        heart.cubicTo(0.6, -7.5, 2, -9.3, 5, -9.5)
        heart.cubicTo(11, -10, 13, 0, 0, 9)
        shade = QLinearGradient(-10, -10, 10, 10)
        for at, color in zip((0, 0.5, 1), look.colors):
            shade.setColorAt(at, QColor(color))
        paint.fillPath(heart, shade)


class Desktops(Part):
    names = "windows-desktops"

    def __init__(self, bar: Any, name: str, options: dict[str, Any]):
        self.buttons: list[QLabel] = []
        super().__init__(bar, name, options)
        named(self, "windows-desktops")

    def build(self) -> None:
        desk().changed.connect(self.look)
        self.look()

    def look(self) -> None:
        here = desk()
        count = min(10, here.spaces)
        if count != len(self.buttons):
            while self.buttons:
                old = self.buttons.pop()
                self.inside.removeWidget(old)
                old.deleteLater()
            for number in range(1, count + 1):
                made = QLabel(str(number))
                made.setAlignment(Qt.AlignmentFlag.AlignCenter)
                made.setToolTip(f"Desktop {number}")
                self.inside.addWidget(made)
                self.buttons.append(made)
            self.bar.fit_soon()
        full = {w.desktop for w in here.windows}
        for number, one in enumerate(self.buttons, 1):
            again(one, "ws-btn" + (" active" if number == here.space else "") + (" populated" if number in full else ""))

    def mouseReleaseEvent(self, a0: Any) -> None:
        spot = a0.position().toPoint()
        for number, one in enumerate(self.buttons, 1):
            if QRect(one.mapTo(self, QPoint(0, 0)), one.size()).adjusted(0, -12, 0, 12).contains(spot):
                desk().go(number)

    def on_wheel(self, steps: int) -> None:
        here = desk()
        desk().go(min(here.spaces, max(1, here.space - steps)))


# ------------------------------------------------ the numbers


class Ring(QWidget):
    def __init__(self, size: int, thick: int = 3):
        super().__init__()
        self.setFixedSize(size, size)
        self.thick, self.share, self._now = thick, 0.0, 0.0
        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self._step)

    def set(self, share: float) -> None:
        self.share = min(1.0, max(0.0, share))
        if abs(self.share - self._now) > 0.004 and self.isVisible():
            self.timer.start()

    def _step(self) -> None:
        self._now += (self.share - self._now) * 0.25
        if abs(self.share - self._now) < 0.004:
            self._now = self.share
            self.timer.stop()
        self.update()

    def paintEvent(self, a0: Any) -> None:
        paint = QPainter(self)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        room = QRectF(self.rect()).adjusted(self.thick / 2 + 0.5, self.thick / 2 + 0.5, -self.thick / 2 - 0.5, -self.thick / 2 - 0.5)
        paint.setPen(QPen(QColor(120, 150, 215, 60), self.thick))
        paint.drawEllipse(room)
        shade = QLinearGradient(room.bottomLeft(), room.topRight())
        for at, color in zip((0, 0.5, 1), look.colors):
            shade.setColorAt(at, QColor(color))
        pen = QPen(shade, self.thick)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        paint.setPen(pen)
        paint.drawArc(room, 90 * 16, round(-360 * 16 * self._now))


class Number(Part):
    tag, limits = "", (60, 85)

    def build(self) -> None:
        bar = self.options.get("progress_bar") or {}
        self.ring = Ring(int(bar.get("size", 22)), int(bar.get("thickness", 3)))
        self.inside.addWidget(self.ring)
        self.label(self.tag, "tag")
        self.number = self.label("0%")
        facts().fresh.connect(self.look)
        self.look()

    def show_number(self, value: float, text: str = "") -> None:
        self.ring.set(value / 100)
        self.number.setText(text or f"{value:.0f}%")
        again(self.number, "label" + (" status-critical" if value >= self.limits[1] else " status-high" if value >= self.limits[0] else ""))

    def look(self) -> None: ...

    def on_right(self) -> None:
        from nebula_apps.hub import open_app

        open_app("tasks")


class Cpu(Number):
    names, tag = "cpu-widget", "CPU"

    def look(self) -> None:
        self.show_number(facts().cpu)


class Gpu(Number):
    names, tag, limits = "gpu-widget", "GPU", (60, 90)

    def look(self) -> None:
        self.want(facts().gpu is not None)
        if facts().gpu:
            self.show_number(facts().gpu.utilization)


class Memory(Number):
    names, tag, limits = "memory-widget", "RAM", (70, 88)

    def look(self) -> None:
        self.show_number(facts().memory)


class Drives(Number):
    names, tag, limits = "disk-widget", "DISK", (80, 92)
    free = False

    def look(self) -> None:
        free, total = facts().disk
        if total:
            used = 100 * (1 - free / total)
            self.show_number(used, f"{free / 1024**3:.0f}G" if self.free else "")

    def on_right(self) -> None:
        self.free = not self.free
        self.look()


class Traffic(Part):
    names = "traffic-widget"
    up = False

    def build(self) -> None:
        self.sign = self.icon("\ue74b")
        self.number = self.label("0 bps")
        facts().fresh.connect(self.look)

    def look(self) -> None:
        self.number.setText(speed(facts().up if self.up else facts().down))

    def on_right(self) -> None:
        self.up = not self.up
        self.sign.setText("\ue74a" if self.up else "\ue74b")
        self.look()


class Weather(Part):
    names = "open-meteo-widget"

    def build(self) -> None:
        from nebula_bar.weather import weather

        self.sign = self.icon("\ue753")
        self.number = self.label("Weather")
        self.air = weather()
        self.air.changed.connect(self.look)
        self.look()

    def look(self) -> None:
        now = self.air.now()
        if not now:
            self.number.setText("City?" if not self.air.place else "...")
            return
        name = self.air.kind()
        signs = self.options.get("icons") or {}
        self.sign.setText(str(signs.get(name) or signs.get("default") or "\ue753"))
        again(self.sign, f"icon {name}")
        self.number.setText(f"{now.get('temperature_2m', 0):.0f}°")


# ------------------------------------------------ the apps

_count_pins: list[str] | None = None


def pins() -> list[str]:
    global _count_pins
    if _count_pins is None:
        found = read_json(art("pins.json"), {}).get("pins")
        if isinstance(found, list):
            _count_pins = [str(p) for p in found]
        else:
            # The first time: a browser, files and a terminal, whatever there is of them
            there = programs.every()
            _count_pins = []
            for names in (("firefox", "org.mozilla.firefox", "firefox-esr", "firefox_firefox", "google-chrome", "chromium", "brave-browser"), ("nebula-files",), ("org.gnome.Nautilus", "org.kde.dolphin", "thunar", "nemo", "caja", "pcmanfm-qt"), ("org.gnome.Terminal", "org.gnome.Ptyxis", "org.gnome.Console", "org.kde.konsole", "xfce4-terminal", "mate-terminal", "qterminal", "kitty")):
                if name := next((n for n in names if n in there), None):
                    _count_pins.append(name)
    return _count_pins


def set_pins(new: list[str]) -> None:
    global _count_pins
    _count_pins = list(dict.fromkeys(new))
    write_json(art("pins.json"), {"pins": _count_pins})
    from nebula_bar import bar

    bar.each(lambda one: one.refresh_apps())


class App(QFrame):
    """One program: pinned, open or both."""

    def __init__(self, apps: "Apps", key: str):
        super().__init__()
        self.apps, self.key = apps, key
        self.program: programs.Program | None = None
        self.windows: list[Any] = []
        line = row(self)
        self.sign = QLabel()
        self.sign.setAlignment(Qt.AlignmentFlag.AlignCenter)
        named(self.sign, "app-icon")
        line.addWidget(self.sign, 1)
        self.number = named(QLabel(), "app-count")
        self.number.setAlignment(Qt.AlignmentFlag.AlignCenter)  # type: ignore[attr-defined]
        self.number.hide()
        line.addWidget(self.number)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pictured = ""
        self._from: QPoint | None = None
        self._dragged = False
        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(int((apps.options.get("preview") or {}).get("delay", 300)))
        self.wait.timeout.connect(self._preview)

    def set(self, program: Any, windows: list[Any]) -> None:
        self.program, self.windows = program, windows
        size, much = self.apps.size_, self.devicePixelRatioF()
        about = f"{program.icon if program else ''}|{windows[0].hwnd if windows and not program else ''}|{size}|{much}"
        if about != self._pictured:
            self._pictured = about
            icon = programs.icon_for(program) if program and program.icon else programs.icon_of(windows[0]) if windows else programs.icon_for(program, self.key)
            self.sign.setPixmap(programs.picture(icon, size, much))
        self.number.setVisible(len(windows) > 1)
        self.number.setText(str(len(windows)) if len(windows) < 10 else "9+")  # type: ignore[attr-defined]
        front = any(w.front for w in windows)
        words = "app-container" + (" grouped" if len(windows) > 1 else "")
        if any(w.wants for w in windows) and not front:
            words += " flashing"
        elif front:
            words += " foreground"
        elif windows:
            words += " minimized" if all(w.small for w in windows) else " running"
        again(self, words)
        self.setAccessibleName(self.title())

    def title(self) -> str:
        return self.program.name if self.program else (self.windows[0].title if self.windows else self.key)

    # ---- mouse

    def enterEvent(self, event: Any) -> None:
        if self.apps.bar.preview_open():
            self.wait.start(60)
        else:
            self.wait.start()

    def leaveEvent(self, a0: Any) -> None:
        self.wait.stop()
        self.apps.bar.preview_away()

    def _preview(self) -> None:
        if not self._from and self.underMouse():
            self.apps.bar.preview(self)

    def mousePressEvent(self, a0: Any) -> None:
        self._from, self._dragged = a0.position().toPoint(), False
        self.wait.stop()

    def mouseMoveEvent(self, a0: Any) -> None:
        if self._from is None or not a0.buttons() & Qt.MouseButton.LeftButton:
            return
        if (a0.position().toPoint() - self._from).manhattanLength() > 14:
            self._dragged = True
            self.apps.drag(self, self.mapTo(self.apps, a0.position().toPoint()).x())

    def mouseReleaseEvent(self, a0: Any) -> None:
        dragged, self._from = self._dragged, None
        if dragged:
            self.apps.dropped()
            return
        if not self.rect().contains(a0.position().toPoint()):
            return
        self.apps.bar.preview_close()
        if a0.button() == Qt.MouseButton.LeftButton:
            if a0.modifiers() & Qt.KeyboardModifier.ShiftModifier or not self.windows:
                self.start()
            elif len(self.windows) == 1:
                one = self.windows[0]
                desk().minimize(one.hwnd) if one.front and not one.small else desk().activate(one.hwnd)
            else:
                # The next one of them, or all as pictures
                front = next((i for i, w in enumerate(self.windows) if w.front), -1)
                desk().activate(self.windows[(front + 1) % len(self.windows)].hwnd)
        elif a0.button() == Qt.MouseButton.MiddleButton:
            self.start()
        elif a0.button() == Qt.MouseButton.RightButton:
            self._menu()

    def start(self) -> None:
        if self.program:
            programs.launch(self.program)
            self.apps.bounce(self)

    def wheelEvent(self, a0: Any) -> None:
        if len(self.windows) > 1:
            front = next((i for i, w in enumerate(self.windows) if w.front), 0)
            desk().activate(self.windows[(front + (-1 if a0.angleDelta().y() > 0 else 1)) % len(self.windows)].hwnd)

    def _menu(self) -> None:
        from nebula_apps.look import style

        menu = QMenu(self)
        menu.setStyleSheet(style())

        def add(text: str, call: Callable[[], Any]) -> None:
            menu.addAction(text).triggered.connect(lambda _=False: call())  # type: ignore[union-attr]

        program = self.program
        if program:
            for name, command in program.actions[:8]:
                add(name, lambda c=command: programs.launch(program, c))
            if program.actions:
                menu.addSeparator()
            add("Open another one" if self.windows else "Open", self.start)
            pinned = program.id in pins()
            add("Take off the bar" if pinned else "Keep on the bar", lambda: set_pins([p for p in pins() if p != program.id] if pinned else [*pins(), program.id]))
        if self.windows:
            menu.addSeparator()
            here = desk()
            one = next((w for w in self.windows if w.front), self.windows[0])
            add("Below other windows again" if one.above else "Keep above other windows", lambda: here.set_above(one.hwnd, not one.above))
            if here.spaces > 1:
                more = menu.addMenu("Move to desktop")
                for number in range(1, here.spaces + 1):
                    more.addAction(str(number)).triggered.connect(lambda _=False, n=number: [here.send(w.hwnd, n) for w in self.windows])  # type: ignore[union-attr]
            add("Minimize", lambda: [here.minimize(w.hwnd) for w in self.windows])
            add("Close" if len(self.windows) == 1 else f"Close all {len(self.windows)}", lambda: [here.close(w.hwnd) for w in self.windows])
        spot = self.mapToGlobal(QPoint(0, 0))
        self.apps.bar.menu_open = True
        menu.exec(QPoint(spot.x(), spot.y() - menu.sizeHint().height() - 10))
        self.apps.bar.menu_open = False
        menu.deleteLater()


class Apps(Part):
    names = "taskbar-widget"

    def __init__(self, bar: Any, name: str, options: dict[str, Any]):
        self.buttons: dict[str, App] = {}
        self.order: list[str] = []
        self.most = 99
        super().__init__(bar, name, options)
        named(self, "taskbar-widget")

    def build(self) -> None:
        self.size_ = int(self.options.get("icon_size", 27))
        self.more = QLabel()
        self.more.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.more.setToolTip("The rest of your windows")
        named(self.more, "app-container more")
        self.more.hide()
        self.inside.addWidget(self.more)
        self.more.mouseReleaseEvent = lambda _e: self.open("windows")  # type: ignore[method-assign,assignment]
        desk().changed.connect(self.look)
        self.look()

    @staticmethod
    def key_of(window: Any) -> tuple[str, Any]:
        program = programs.of_window(window)
        return (program.id if program else window.kind.lower() or f"#{window.hwnd}"), program

    def look(self) -> None:
        here = desk()
        groups: dict[str, tuple[Any, list[Any]]] = {}
        every = programs.every()
        for name in pins():
            if name in every:
                groups[name] = (every[name], [])
        seen: dict[str, tuple[Any, list[Any]]] = {}
        for window in (w for w in here.windows if not win.hidden(w)):
            if window.desktop and window.desktop != here.space and not window.wants:
                continue
            key, program = self.key_of(window)
            if key in groups:
                groups[key][1].append(window)
            else:
                seen.setdefault(key, (program, []))[1].append(window)
        self.order = [k for k in self.order if k in seen] + sorted((k for k in seen if k not in self.order), key=lambda k: min(w.hwnd for w in seen[k][1]))
        groups |= {k: seen[k] for k in self.order}
        for _, windows in groups.values():
            windows.sort(key=lambda w: w.hwnd)  # so that an icon always goes through them in the same order
        old = [k for k in self.buttons]
        for key in [k for k in old if k not in groups]:
            gone = self.buttons.pop(key)
            self.inside.removeWidget(gone)
            gone.hide()
            gone.deleteLater()
        names = list(groups)
        for place, key in enumerate(names):
            if key not in self.buttons:
                self.buttons[key] = App(self, key)
            one = self.buttons[key]
            if self.inside.indexOf(one) != place:
                self.inside.insertWidget(place, one)
            one.set(*groups[key])
        self.want(bool(groups))
        self._cut()
        if names != old:
            self.bar.fit_soon()

    def fit(self, wide: int) -> None:
        """As many as there is room for. The rest is one click away."""
        each = 42
        self.most = max(1, (wide - 16) // each)
        self._cut()

    def _cut(self) -> None:
        all_ = [self.inside.itemAt(i).widget() for i in range(self.inside.count())]  # type: ignore[union-attr]
        buttons = [b for b in all_ if isinstance(b, App)]
        weight = [54 if len(b.windows) > 1 else 40 for b in buttons]
        room, fits = self.most * 42, 0
        for i, one in enumerate(weight):
            room -= one + 2
            if room < (42 if i < len(weight) - 1 else 0):
                break
            fits += 1
        cut = fits < len(buttons)
        for i, one in enumerate(buttons):
            one.setVisible(not cut or i < fits)
        self.more.setVisible(cut)
        self.more.setText(f"+{len(buttons) - fits}")

    def ideal(self) -> int:
        return 16 + sum((56 if len(b.windows) > 1 else 42) for b in self.buttons.values())

    def bounce(self, app: App) -> None:
        """Something is starting."""
        spot = app.sign.contentsMargins()
        steps = [0, 3, 5, 6, 5, 3, 0, 2, 3, 2, 0]
        for i, up in enumerate(steps * 2):
            QTimer.singleShot(28 * i, lambda up=up: app.sign.setContentsMargins(spot.left(), 0, spot.right(), up * 2) if app.key in self.buttons else None)

    # ---- moving a pinned one

    def drag(self, app: App, x: int) -> None:
        buttons = [b for b in (self.inside.itemAt(i).widget() for i in range(self.inside.count())) if isinstance(b, App) and b.isVisible()]  # type: ignore[union-attr]
        place = sum(1 for b in buttons if b is not app and b.mapTo(self, QPoint(b.width() // 2, 0)).x() < x)
        if self.inside.indexOf(app) != place:
            self.inside.insertWidget(place, app)

    def dropped(self) -> None:
        keys = [b.key for b in (self.inside.itemAt(i).widget() for i in range(self.inside.count())) if isinstance(b, App)]  # type: ignore[union-attr]
        mine = pins()
        # What sits between the pinned ones is pinned now too
        last = max((i for i, k in enumerate(keys) if k in mine), default=-1)
        every = programs.every()
        self.order = [k for k in keys if k not in mine]
        set_pins([k for i, k in enumerate(keys) if k in every and (k in mine or i < last)])

    def on_wheel(self, steps: int) -> None: ...

    def mouseReleaseEvent(self, a0: Any) -> None:
        a0.ignore()


# ------------------------------------------------ music


class Visualizer(Part):
    names = "audio-visualizer-widget"

    def build(self) -> None:
        shape = self.options.get("bars") or {}
        self.count, self.wide, self.gap = int(shape.get("count", 12)), int(shape.get("width", 3)), int(shape.get("gap", 2))
        self.bands = Bands(self.count)
        self.bars = [0.0] * self.count
        self.canvas = QWidget()
        self.canvas.setFixedSize(self.count * (self.wide + self.gap), int(self.options.get("height", 20)))
        self.canvas.paintEvent = self._paint  # type: ignore[method-assign,assignment]
        self.inside.addWidget(self.canvas)
        self.on = False
        players().changed.connect(self.look)
        ears().frame.connect(self._frame)
        self.look()

    def look(self) -> None:
        self.want(bool(players().now.get("playing")))
        self._listen()

    def _listen(self) -> None:
        on = bool(players().now.get("playing")) and not facts().rest and self.isVisible()
        if on != self.on:
            self.on = on
            ears().want(on)

    def showEvent(self, a0: Any) -> None:
        self._listen()

    def hideEvent(self, a0: Any) -> None:
        self._listen()

    def _frame(self) -> None:
        if self.on:
            self.bars = self.bands.feed(ears().tones)
            self.canvas.update()

    def close_part(self) -> None:
        if self.on:
            self.on = False
            ears().want(False)

    def on_left(self) -> None:
        self.open("media")

    def _paint(self, _e: Any) -> None:
        paint = QPainter(self.canvas)
        paint.setRenderHint(QPainter.RenderHint.Antialiasing)
        wide, high = self.canvas.width(), self.canvas.height()
        paint.setPen(Qt.PenStyle.NoPen)
        shade = look.gradient(0, 0, wide, 0)
        kind = str(self.options.get("style", "bars"))
        step = self.wide + self.gap
        if kind == "waves":
            path = QPainterPath(QPointF(0, high / 2))
            for i, value in enumerate(self.bars):
                path.quadTo(QPointF(i * step, high / 2 - (1 if i % 2 else -1) * value * high / 2), QPointF((i + 0.5) * step, high / 2))
            path.lineTo(wide, high / 2)
            paint.strokePath(path, QPen(shade, 2))
            return
        paint.setBrush(shade)
        for i, value in enumerate(self.bars):
            tall = max(2.0, value * high)
            if kind == "dots":
                paint.drawEllipse(QPointF(i * step + self.wide / 2, high - self.wide / 2 - value * (high - self.wide)), self.wide / 2 + 0.3, self.wide / 2 + 0.3)
            else:
                paint.drawRoundedRect(QRectF(i * step, (high - tall) / 2, self.wide, tall), self.wide / 2, self.wide / 2)


class Media(Part):
    names = "media-widget"

    def build(self) -> None:
        self.back = QPixmap()
        self.more = False
        self.title = self.label("")
        self.buttons = []
        for sign, what in (("\ue892", "back"), ("\ue768", "play"), ("\ue893", "next")):
            made = named(QLabel(sign), "btn" + (" play" if what == "play" else ""))
            made.setAlignment(Qt.AlignmentFlag.AlignCenter)  # type: ignore[attr-defined]
            self.inside.addWidget(made)
            self.buttons.append((made, what))
        self.box.paintEvent = self._cover  # type: ignore[method-assign,assignment]
        players().changed.connect(self.look)
        self.look()

    def look(self) -> None:
        now = players().now
        self.want(bool(now.get("title")))
        if not now:
            return
        text = now["title"] if not self.more or not now["artist"] else f"{now['artist']}  -  {now['title']}"
        most = 28 if self.more else 20
        self.title.setText(text if len(text) <= most else text[: most - 1].rstrip() + "…")
        self.title.setToolTip("\n".join(t for t in (now["title"], now["artist"], now["album"]) if t))
        self.buttons[1][0].setText("\ue769" if now["playing"] else "\ue768")  # type: ignore[attr-defined]
        again(self.buttons[0][0], "btn" + ("" if now["can_back"] else " disabled"))
        again(self.buttons[2][0], "btn" + ("" if now["can_next"] else " disabled"))
        cover = now.get("cover")
        self.back = QPixmap.fromImage(cover) if cover is not None and not cover.isNull() else QPixmap()
        self.bar.fit_soon()
        self.box.update()

    def _cover(self, _e: Any) -> None:
        if self.back.isNull():
            return
        paint = QPainter(self.box)
        paint.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        room = QRectF(0, 0, self.title.width(), self.box.height())
        shape = QPainterPath()
        shape.addRoundedRect(room, 9, 9)
        paint.setClipPath(shape)
        high = self.back.width() * room.height() / max(1, room.width())
        paint.setOpacity(0.42)
        paint.drawPixmap(room, self.back, QRectF(0, (self.back.height() - high) / 2, self.back.width(), high))

    def mouseReleaseEvent(self, a0: Any) -> None:
        if a0.button() == Qt.MouseButton.LeftButton:
            for one, what in self.buttons:
                if QRect(one.mapTo(self, QPoint(0, 0)), one.size()).contains(a0.position().toPoint()):
                    players().do(what)
                    return
        super().mouseReleaseEvent(a0)

    def on_middle(self) -> None:
        players().do("play")

    def on_right(self) -> None:
        self.more = not self.more
        self.look()

    def on_wheel(self, steps: int) -> None:
        sound().step(2 * steps)


# ------------------------------------------------ tools


class Tool(Button):
    def __init__(self, bar: Any, name: str, options: dict[str, Any]):
        self.names = {"todo": "todo-widget", "notes": "notes-widget", "snip": "snip-widget", "wallpapers": "wallpapers-widget"}[name]
        super().__init__(bar, name, options)
        self.setToolTip({"todo": "To-do list", "notes": "Notes", "snip": "Screenshot", "wallpapers": "Wallpapers"}[name])

    def on_left(self) -> None:
        if self.name == "snip":
            from nebula_apps.hub import shot

            QTimer.singleShot(120, lambda: shot("area"))
        else:
            self.open()

    def on_middle(self) -> None:
        if self.name == "snip":
            from nebula_apps.hub import shot

            QTimer.singleShot(120, lambda: shot("text"))

    def on_right(self) -> None:
        if self.name == "snip":
            from nebula_apps.hub import open_app
            from nebula_apps.look import style

            menu = QMenu(self)
            menu.setStyleSheet(style())
            for text, what in (("A part, a window or everything", "shot"), ("The same part again", "shot again"), ("In 5 seconds", "shot wait 5"), ("The whole screen", "shot screen"), ("Copy text", "shot text"), ("Copy a color", "shot color"), ("Pin a part", "shot pin"), ("Record a GIF", "shot gif"), ("", ""), ("All screenshots", "gallery"), ("Which program takes them", "settings extras shotown")):
                if text:
                    menu.addAction(text).triggered.connect(lambda _=False, what=what: QTimer.singleShot(160, lambda: open_app(what)))  # type: ignore[union-attr]
                else:
                    menu.addSeparator()
            spot = self.mapToGlobal(self.rect().topLeft())
            self.bar.menu_open = True
            menu.exec(QPoint(spot.x(), spot.y() - menu.sizeHint().height() - 10))
            self.bar.menu_open = False
        else:
            self.open()


class Updates(Part):
    names = "update-check-widget"

    def build(self) -> None:
        self.sign = self.icon("\ue895")
        self.number = self.label("")
        self.want(False)
        self.found: tuple[list[str], str] = ([], "")
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.look)
        self.timer.start(4 * 3600_000)
        QTimer.singleShot(45_000, self.look)

    def look(self) -> None:
        def work() -> None:
            found = power.updates()
            from nebula_bar.desk import later

            later(0, lambda: self._got(found))

        win.in_background(work)

    def _got(self, found: tuple[list[str], str]) -> None:
        try:
            self.found = found
            self.number.setText(str(len(found[0])))
            self.want(bool(found[0]))
        except RuntimeError:
            pass  # the bar was made again meanwhile


class Focus(Part):
    names = "pomodoro-widget"

    def build(self) -> None:
        from nebula_bar.focus import focus

        self.sign = self.icon("\ue916", "paused")
        self.number = self.label("")
        self.number.hide()
        focus().changed.connect(self.look)
        self.look()

    def look(self) -> None:
        from nebula_bar.focus import focus

        now = focus()
        again(self.sign, "icon " + ("paused" if not now.running else now.kind))
        self.sign.setText("\ue916" if not now.started else "\uec32" if now.kind == "break" else "\ue916")
        shown = now.started
        if shown != (not self.number.isHidden()):
            self.number.setVisible(shown)
            self.bar.fit_soon()
        self.number.setText(f"{now.left // 60}:{now.left % 60:02d}")

    def on_middle(self) -> None:
        from nebula_bar.focus import focus

        focus().reset()

    def on_right(self) -> None:
        from nebula_bar.focus import focus

        focus().toggle()


class Bin(Part):
    names = "recycle-bin-widget"

    def build(self) -> None:
        self.sign = self.icon("\ue74d", "bin-empty")
        self.setToolTip("Trash. Right-click empties it")
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.look)
        self.timer.start(20_000)
        QTimer.singleShot(1500, self.look)

    def look(self) -> None:
        from nebula_bar import jobs

        again(self.sign, "icon bin-filled" if jobs.trash_count() else "icon bin-empty")

    def on_left(self) -> None:
        win.open_it("trash:///")

    def on_right(self) -> None:
        self.open()


# ------------------------------------------------ the right side


class Tray(Part):
    names = "systray"

    def __init__(self, bar: Any, name: str, options: dict[str, Any]):
        super().__init__(bar, name, options)
        named(self, "systray")

    def build(self) -> None:
        self.arrow = named(QLabel(str(self.options.get("label_collapsed", "\ue70e"))), "unpinned-visibility-btn")
        self.arrow.setAlignment(Qt.AlignmentFlag.AlignCenter)  # type: ignore[attr-defined]
        self.arrow.setToolTip("Running in the background")
        self.inside.addWidget(self.arrow)
        tray().changed.connect(self.look)
        self.look()

    def look(self) -> None:
        self.want(bool(tray().shown()))

    def on_right(self) -> None:
        self.open()


class Microphone(Part):
    names = "microphone-widget"

    def build(self) -> None:
        self.sign = self.icon("\ue720")
        sound().changed.connect(self.look)
        self.look()

    def look(self) -> None:
        now = sound()
        self.sign.setText("\uf12e" if now.mic_mute else "\ue720")
        again(self.sign, "icon " + ("no-device" if not now.mic else "muted" if now.mic_mute else ""))
        self.want(now.there and now.mic)

    def on_right(self) -> None:
        sound().flip_mic()


class Volume(Part):
    names = "volume-widget"

    def build(self) -> None:
        self.sign = self.icon("\ue767")
        self.number = self.label("0")
        sound().changed.connect(self.look)
        self.look()

    def look(self) -> None:
        now = sound()
        self.sign.setText("\ue74f" if now.mute else "\ue767")
        self.number.setText(str(now.level))
        self.want(now.there)

    def on_right(self) -> None:
        sound().flip_mute()

    def on_middle(self) -> None:
        sound().flip_mute()

    def on_wheel(self, steps: int) -> None:
        sound().step(2 * steps)


class Wifi(Part):
    names = "wifi-widget"

    def build(self) -> None:
        self.sign = self.icon("\ue839")
        self.number = self.label("")
        self.number.hide()
        self.name_on = False
        self.now: dict[str, Any] = {}
        from nebula_bar.watch import network

        self.watch = network()
        self.watch.changed.connect(self.look)
        self.look()

    def look(self) -> None:
        now = self.watch.now
        signs = self.options.get("wifi_icons") or ["\ue871", "\ue872", "\ue873", "\ue874", "\ue701"]
        kind = now.get("kind")
        self.sign.setText(signs[min(4, int(now.get("strength", 0)) // 20)] if kind == "wifi" else str(self.options.get("ethernet_icon", "\ue839")) if kind else "\ue774" if now else signs[0])
        self.sign.setToolTip(str(now.get("name") or "Not connected"))
        self.number.setText(str(now.get("name", "")))

    def on_right(self) -> None:
        self.number.setVisible(self.number.isHidden())
        self.bar.fit_soon()


class Bluetooth(Part):
    names = "bluetooth-widget"

    def build(self) -> None:
        self.sign = self.icon("\ue702")
        from nebula_bar.watch import bluetooth

        self.watch = bluetooth()
        self.watch.changed.connect(self.look)
        self.look()

    def look(self) -> None:
        now = self.watch.now
        on = now.get("on")
        again(self.sign, "icon " + ("bt-off" if not on else "bt-connected" if now.get("names") else ""))
        self.sign.setToolTip("\n".join(now.get("names") or []) or ("Bluetooth" if on else "Bluetooth is off"))
        self.want(on is not None)


class Pods(Part):
    names = "pods-widget"

    def build(self) -> None:
        from nebula_bar.pods import pods

        self.state = pods()
        ctl = self.options.get("ctl_path", self.options.get("ctlPath", ""))
        if ctl:
            self.state.ctl = str(ctl)
        self.sign = self.icon("\ue7f6")
        self.number = self.label("")
        self.state.changed.connect(self.look)
        self.look()

    def _hide_disconnected(self) -> bool:
        for key in ("hide_when_disconnected", "hideWhenDisconnected"):
            if key in self.options:
                value = self.options[key]
                if isinstance(value, str):
                    return value.strip().lower() not in ("false", "0", "no", "off")
                return bool(value)
        # The shared config.yaml must stay valid for YASB on Windows, so the Linux widget
        # also accepts an environment switch instead of a custom option.
        always = os.environ.get("NEBULA_PODS_ALWAYS_SHOW", "").strip().lower()
        if always in ("1", "true", "yes", "on"):
            return False
        return True

    def look(self) -> None:
        from nebula_apps import pods as model

        now = self.state
        self.sign.setText("\ue95b" if now.is_headset else "\ue7f6")
        again(self.sign, "icon " + ("pods-connected" if now.has_airpods else "pods-off"))
        level = now.bar_level() if now.has_airpods else None
        self.number.setText(f"{level}%" if level is not None else "")
        self.number.setVisible(level is not None)
        self.want((not self._hide_disconnected()) or now.has_airpods or now.has_battery)
        lines: list[str] = []
        if now.has_airpods:
            lines.append(now.model_name or now.device_name or "AirPods")
            mode = model.noise_mode_name(now.noise_mode)
            if mode != "Unknown":
                lines.append(f"Mode: {mode}")
            if now.is_headset:
                head = now.headset
                note = " · charging" if head.get("charging") else ""
                lines.append(f"Headphones: {model.level_text(int(head.get('level', model.LEVEL_UNKNOWN)))}{note}")
            else:
                for name, pod in (("Left", now.left), ("Right", now.right), ("Case", now.case_battery)):
                    if int(pod.get("level", model.LEVEL_UNKNOWN)) == model.LEVEL_UNKNOWN:
                        continue
                    note = " · charging" if pod.get("charging") else ""
                    if name != "Case" and pod.get("in_ear"):
                        note += " · in ear"
                    if name == "Case":
                        lid = model.lid_text(now.lid_state)
                        if lid:
                            note += f" · lid {lid.lower()}"
                    lines.append(f"{name}: {model.level_text(int(pod.get('level', model.LEVEL_UNKNOWN)))}{note}")
            lines.append("Click for controls · Right-click to cycle listening mode")
        elif now.daemon_reachable:
            if now.schema_unsupported:
                lines.append(now.last_error or "Unsupported librepods status schema")
            else:
                lines.append("AirPods are not connected")
                lines.append("Open the case or connect them to see battery")
        else:
            lines.append("librepods is not running")
            lines.append("Start the Omarchy AirPods daemon to see battery and controls")
        self.setToolTip("\n".join(lines))

    def close_part(self) -> None:
        from nebula_bar.popups import unhook

        unhook(self.state.changed, self.look)

    def on_left(self) -> None:
        self.open("pods")

    def on_right(self) -> None:
        self.state.cycle_noise_mode()

    def on_middle(self) -> None:
        self.state.refresh(force=True)

    def on_wheel(self, steps: int) -> None:
        from nebula_apps import pods as model

        if not self.state.has_airpods:
            return
        if self.state.supports_adaptive and self.state.noise_mode == model.NOISE_ADAPTIVE:
            self.state.set_adaptive(self.state.adaptive_noise_level + 5 * steps)
        else:
            self.state.step_noise_mode(steps)


class Battery(Part):
    names = "battery-widget"

    def build(self) -> None:
        self.sign = self.icon("\ue83f")
        self.number = self.label("")
        self.time = False
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.look)
        self.timer.start(15_000)
        self.look()

    def look(self) -> None:
        import psutil

        try:
            now = psutil.sensors_battery()
        except (OSError, AttributeError, RuntimeError):
            now = None
        self.want(now is not None)
        if now is None:
            return
        level = round(now.percent)
        kind = "charging" if now.power_plugged else "critical" if level <= 10 else "low" if level <= 25 else "medium" if level <= 60 else "high" if level <= 90 else "full"
        signs = self.options.get("status_icons") or {}
        self.sign.setText(str(signs.get("icon_" + kind) or "\ue83f"))
        again(self.sign, f"icon status-{kind}")
        left = now.secsleft
        text = f"{left // 3600}:{left % 3600 // 60:02d}" if isinstance(left, int) and 0 < left < 360_000 and not now.power_plugged else ""
        self.number.setText(text if self.time and text else f"{level}%")
        self.setToolTip(f"{text} hours left" if text else "Plugged in" if now.power_plugged else "")

    def on_left(self) -> None:
        self.open("control_center")

    def on_right(self) -> None:
        self.time = not self.time
        self.look()


class Bell(Part):
    names = "notification-widget"

    def build(self) -> None:
        self.sign = self.icon("\uea8f")
        self.quiet = False
        notices().changed.connect(self.look)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.ask)
        self.timer.start(20_000)
        self.look()
        self.ask()

    def ask(self) -> None:
        def work() -> None:
            quiet = power.quiet()
            from nebula_bar.desk import later

            later(0, lambda: self._got(quiet))

        win.in_background(work)

    def _got(self, quiet: bool) -> None:
        try:
            self.quiet = quiet
            self.look()
        except RuntimeError:
            pass

    def look(self) -> None:
        new = notices().new
        self.sign.setText("\ue7ed" if self.quiet else "\ue7e7" if new else "\uea8f")
        again(self.sign, "icon new-notification" if new and not self.quiet else "icon")
        self.setToolTip(f"{new} new" if new else "Notifications")


class Clock(Part):
    names = "clock-widget"

    def build(self) -> None:
        self.text = self.label("", rich=True)
        self.second = False
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.timeout.connect(self.look)
        self.look()

    def look(self) -> None:
        form = str(self.options.get("label_alt" if self.second else "label") or "{%I:%M %p}")

        def say(found: re.Match[str]) -> str:
            parts = re.split(r"(<[^>]+>|&\w+;)", found[1])
            return "".join(p if p.startswith(("<", "&")) else time.strftime(p) for p in parts if p)

        text = re.sub(r"\{(.*?)\}", say, form)
        text = re.sub(r"(?<=[>;\s])0(?=\d:\d\d(?::\d\d)? [AP]M)|^0(?=\d:\d\d(?::\d\d)? [AP]M)", "", text)
        color = look.colors[0]
        text = text.replace("#93a4c8", "#b9c4dc") if "font" in text else text
        del color
        if text != self.text.text():
            before = self.text.sizeHint().width()
            self.text.setText(text)
            if self.text.sizeHint().width() != before:
                self.bar.fit_soon()
        now = time.time()
        self.timer.start(max(20, round(1000 * (1 - now % 1))) if "%S" in form else max(50, round(1000 * (60 - now % 60)) + 15 if now % 60 < 59.99 else 50))

    def on_right(self) -> None:
        self.second = not self.second
        self.look()


class Center(Button):
    names = "control-center-widget"


# ------------------------------------------------ islands

KINDS: dict[str, type[Part]] = {
    "home": Home, "drawer": Drawer, "search": Search, "windows": Windows, "status": Status, "desktops": Desktops,
    "weather": Weather, "cpu": Cpu, "gpu": Gpu, "memory": Memory, "drives": Drives, "traffic": Traffic, "apps": Apps,
    "visualizer": Visualizer, "media": Media, "updates": Updates, "todo": Tool, "notes": Tool, "focus": Focus, "snip": Tool,
    "wallpapers": Tool, "bin": Bin, "systray": Tray, "microphone": Microphone, "wifi": Wifi, "bluetooth": Bluetooth,
    "pods": Pods, "volume": Volume, "battery": Battery, "notifications": Bell, "clock": Clock, "control_center": Center,
}  # fmt: skip


class Own(Part):
    """A button of your own: type yasb.custom.CustomWidget with an on_left like: exec firefox"""

    names = "custom-widget"

    def build(self) -> None:
        text = str(self.options.get("label", "?"))
        if self.options.get("class_name"):
            named(self, "widget " + str(self.options["class_name"]))
        for sign, words in re.findall(r"<span>(.*?)</span>|([^<]+)", text):
            if sign:
                self.icon(sign)
            elif words.strip():
                self.label(words.strip())
        if self.options.get("tooltip_label"):
            self.setToolTip(str(self.options["tooltip_label"]))

    def _do(self, which: str) -> None:
        command = str((self.options.get("callbacks") or {}).get(which) or "")
        if command.startswith("exec "):
            win.start_command(command[5:])

    def on_left(self) -> None:
        self._do("on_left")

    def on_middle(self) -> None:
        self._do("on_middle")

    def on_right(self) -> None:
        self._do("on_right")


class Island(QFrame):
    """Several parts on one piece of glass."""

    def __init__(self, bar: Any, options: dict[str, Any], parts: list[Part]):
        super().__init__()
        self.bar, self.parts = bar, parts
        named(self, str(options.get("class_name", "island")))
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        line = row(self)
        for part in parts:
            line.addWidget(part)


def make(bar: Any, name: str, widgets: dict[str, Any]) -> QWidget | None:
    """A part or an island, from config.yaml."""
    config = widgets.get(name)
    if not isinstance(config, dict):
        return None
    options = config.get("options") or {}
    if "Grouper" in str(config.get("type")):
        parts = [p for n in options.get("widgets") or [] if isinstance(p := make(bar, n, widgets), Part)]
        return Island(bar, options, parts) if parts else None
    kind = KINDS.get(name)
    if kind is None and "CustomWidget" in str(config.get("type")):
        kind = Own
    if kind is None:
        return None
    try:
        return kind(bar, name, options)
    except Exception:
        log.exception("%s is left out", name)
        return None



